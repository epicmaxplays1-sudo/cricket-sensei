#!/usr/bin/env python3
"""
🏏 CRICKET SENSEI - Discord Bot Hosting Panel
A professional, fully functional hosting panel for Python Discord bots.
Private panel - no authentication required (admin only via secret URL).
"""

import os
import sys
import json
import time
import psutil
import shutil
import zipfile
import subprocess
import threading
import re
from datetime import datetime, timedelta
from pathlib import Path
from queue import Queue, Empty

from flask import Flask, render_template, request, jsonify, send_file, Response
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename

# ─── Configuration ──────────────────────────────────────────────────────────
SECRET_PATH = os.environ.get('SECRET_PATH', 'secret-admin-path-12345')
WORKSPACE_DIR = Path(os.environ.get('WORKSPACE_DIR', 'bot_workspace'))
WORKSPACE_DIR.mkdir(exist_ok=True)

MAX_RAM_GB = float(os.environ.get('MAX_RAM_GB', '2'))
MAX_DISK_GB = float(os.environ.get('MAX_DISK_GB', '10'))

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('FLASK_SECRET', 'cricket-sensei-secret-key-2026')
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB max upload

socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# ─── Bot Process State ──────────────────────────────────────────────────────
class BotManager:
    def __init__(self):
        self.process = None
        self.pid = None
        self.start_time = None
        self.status = 'offline'
        self.console_queue = Queue()
        self.console_history = []
        self.max_history = 5000
        self.auto_restart = False
        self.python_version = 'python3'
        self.command_count = 0
        self.last_command_time = time.time()
        self.env_vars = {}
        self._load_env()

    def _load_env(self):
        env_file = WORKSPACE_DIR / '.env'
        if env_file.exists():
            with open(env_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, val = line.split('=', 1)
                        self.env_vars[key] = val

    def _save_env(self):
        env_file = WORKSPACE_DIR / '.env'
        with open(env_file, 'w') as f:
            for key, val in self.env_vars.items():
                f.write(f"{key}={val}\n")

    def _read_output(self, pipe, stream_type):
        """Read subprocess output in real-time and push to queue."""
        try:
            for line in iter(pipe.readline, b''):
                if line:
                    text = line.decode('utf-8', errors='replace').rstrip()
                    timestamp = datetime.now().strftime('%H:%M:%S')
                    entry = {
                        'timestamp': timestamp,
                        'type': stream_type,
                        'text': text
                    }
                    self.console_queue.put(entry)
                    self.console_history.append(entry)
                    if len(self.console_history) > self.max_history:
                        self.console_history.pop(0)

                    # Emit to all connected clients
                    socketio.emit('console_output', entry, namespace='/')
        except Exception as e:
            print(f"Output reader error: {e}")
        finally:
            pipe.close()

    def start(self):
        if self.process and self.process.poll() is None:
            return {'success': False, 'error': 'Bot is already running'}

        main_file = WORKSPACE_DIR / 'main.py'
        if not main_file.exists():
            return {'success': False, 'error': 'main.py not found. Please upload bot files first.'}

        env = os.environ.copy()
        env.update(self.env_vars)

        try:
            self.process = subprocess.Popen(
                [self.python_version, str(main_file)],
                cwd=str(WORKSPACE_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE,
                env=env,
                bufsize=1,
                universal_newlines=False
            )
            self.pid = self.process.pid
            self.start_time = time.time()
            self.status = 'online'

            # Start output readers
            threading.Thread(target=self._read_output, args=(self.process.stdout, 'stdout'), daemon=True).start()
            threading.Thread(target=self._read_output, args=(self.process.stderr, 'stderr'), daemon=True).start()

            # Start monitor thread
            threading.Thread(target=self._monitor_process, daemon=True).start()

            return {'success': True, 'pid': self.pid, 'message': 'Bot started successfully'}
        except Exception as e:
            self.status = 'error'
            return {'success': False, 'error': str(e)}

    def stop(self):
        if not self.process:
            return {'success': False, 'error': 'No bot process running'}

        try:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

            self.status = 'offline'
            self.pid = None
            self.start_time = None
            return {'success': True, 'message': 'Bot stopped successfully'}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def restart(self):
        self.stop()
        time.sleep(1)
        return self.start()

    def _monitor_process(self):
        """Monitor bot process and handle auto-restart."""
        while self.process:
            ret = self.process.poll()
            if ret is not None:
                timestamp = datetime.now().strftime('%H:%M:%S')
                entry = {
                    'timestamp': timestamp,
                    'type': 'system',
                    'text': f'Process exited with code {ret}'
                }
                self.console_queue.put(entry)
                self.console_history.append(entry)
                socketio.emit('console_output', entry, namespace='/')

                self.status = 'offline' if ret == 0 else 'error'
                self.pid = None
                self.start_time = None

                if self.auto_restart and ret != 0:
                    time.sleep(3)
                    self.start()
                break
            time.sleep(1)

    def get_stats(self):
        if self.process and self.pid:
            try:
                proc = psutil.Process(self.pid)
                mem = proc.memory_info()
                cpu = proc.cpu_percent(interval=0.1)
                return {
                    'pid': self.pid,
                    'status': self.status,
                    'ram_mb': round(mem.rss / 1024 / 1024, 2),
                    'cpu_percent': round(cpu, 1),
                    'uptime': self._format_uptime(),
                    'command_rate': self._get_command_rate()
                }
            except psutil.NoSuchProcess:
                return {'status': 'offline', 'error': 'Process not found'}
        return {'status': self.status, 'uptime': '00:00:00'}

    def _format_uptime(self):
        if not self.start_time:
            return '00:00:00'
        elapsed = int(time.time() - self.start_time)
        hours = elapsed // 3600
        minutes = (elapsed % 3600) // 60
        seconds = elapsed % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def _get_command_rate(self):
        now = time.time()
        if now - self.last_command_time > 60:
            self.command_count = 0
            self.last_command_time = now
        return self.command_count

    def send_command(self, command):
        if self.process and self.process.stdin:
            try:
                self.process.stdin.write((command + '\n').encode())
                self.process.stdin.flush()
                return {'success': True}
            except Exception as e:
                return {'success': False, 'error': str(e)}
        return {'success': False, 'error': 'No running process'}

bot_manager = BotManager()

# ─── System Resource Monitor ────────────────────────────────────────────────
def get_system_resources():
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(str(WORKSPACE_DIR))
    cpu = psutil.cpu_percent(interval=0.1)

    return {
        'ram': {
            'used_gb': round(mem.used / 1024**3, 2),
            'total_gb': round(mem.total / 1024**3, 2),
            'percent': mem.percent,
            'available_gb': round(mem.available / 1024**3, 2)
        },
        'disk': {
            'used_gb': round(disk.used / 1024**3, 2),
            'total_gb': round(disk.total / 1024**3, 2),
            'free_gb': round(disk.free / 1024**3, 2),
            'percent': disk.percent
        },
        'cpu': {
            'percent': round(cpu, 1),
            'cores': psutil.cpu_count()
        },
        'bot': bot_manager.get_stats()
    }

# ─── Routes ─────────────────────────────────────────────────────────────────
@app.route(f'/{SECRET_PATH}')
def panel():
    return render_template('panel.html', secret_path=SECRET_PATH)

@app.route(f'/{SECRET_PATH}/api/status')
def api_status():
    return jsonify(get_system_resources())

@app.route(f'/{SECRET_PATH}/api/files', methods=['GET'])
def list_files():
    path = request.args.get('path', '')
    target = WORKSPACE_DIR / path if path else WORKSPACE_DIR

    if not str(target).startswith(str(WORKSPACE_DIR)):
        return jsonify({'error': 'Access denied'}), 403

    try:
        items = []
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            stat = item.stat()
            items.append({
                'name': item.name,
                'type': 'directory' if item.is_dir() else 'file',
                'size': stat.st_size if item.is_file() else None,
                'modified': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
                'path': str(item.relative_to(WORKSPACE_DIR))
            })
        return jsonify({'items': items, 'current_path': path})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/files/read', methods=['GET'])
def read_file():
    path = request.args.get('path', '')
    target = WORKSPACE_DIR / path

    if not str(target).startswith(str(WORKSPACE_DIR)):
        return jsonify({'error': 'Access denied'}), 403

    try:
        content = target.read_text(encoding='utf-8')
        return jsonify({'content': content, 'name': target.name})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/files/save', methods=['POST'])
def save_file():
    data = request.json
    path = data.get('path', '')
    content = data.get('content', '')
    target = WORKSPACE_DIR / path

    if not str(target).startswith(str(WORKSPACE_DIR)):
        return jsonify({'error': 'Access denied'}), 403

    try:
        target.write_text(content, encoding='utf-8')
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/files/delete', methods=['POST'])
def delete_file():
    path = request.json.get('path', '')
    target = WORKSPACE_DIR / path

    if not str(target).startswith(str(WORKSPACE_DIR)):
        return jsonify({'error': 'Access denied'}), 403

    try:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/files/upload', methods=['POST'])
def upload_file():
    path = request.form.get('path', '')
    target_dir = WORKSPACE_DIR / path if path else WORKSPACE_DIR

    if not str(target_dir).startswith(str(WORKSPACE_DIR)):
        return jsonify({'error': 'Access denied'}), 403

    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    filename = secure_filename(file.filename)
    target_path = target_dir / filename

    try:
        file.save(str(target_path))

        # Auto-extract zip files
        if filename.endswith('.zip'):
            extract_dir = target_dir / filename[:-4]
            with zipfile.ZipFile(target_path, 'r') as z:
                z.extractall(extract_dir)
            target_path.unlink()  # Remove zip after extraction
            return jsonify({'success': True, 'message': f'Extracted {filename}'})

        return jsonify({'success': True, 'filename': filename})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/files/mkdir', methods=['POST'])
def create_folder():
    path = request.json.get('path', '')
    name = request.json.get('name', '')
    target = WORKSPACE_DIR / path / name if path else WORKSPACE_DIR / name

    if not str(target).startswith(str(WORKSPACE_DIR)):
        return jsonify({'error': 'Access denied'}), 403

    try:
        target.mkdir(parents=True, exist_ok=True)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/bot/start', methods=['POST'])
def bot_start():
    return jsonify(bot_manager.start())

@app.route(f'/{SECRET_PATH}/api/bot/stop', methods=['POST'])
def bot_stop():
    return jsonify(bot_manager.stop())

@app.route(f'/{SECRET_PATH}/api/bot/restart', methods=['POST'])
def bot_restart():
    return jsonify(bot_manager.restart())

@app.route(f'/{SECRET_PATH}/api/bot/command', methods=['POST'])
def bot_command():
    cmd = request.json.get('command', '')
    return jsonify(bot_manager.send_command(cmd))

@app.route(f'/{SECRET_PATH}/api/bot/settings', methods=['GET', 'POST'])
def bot_settings():
    if request.method == 'GET':
        return jsonify({
            'auto_restart': bot_manager.auto_restart,
            'python_version': bot_manager.python_version,
            'env_vars': bot_manager.env_vars
        })
    else:
        data = request.json
        bot_manager.auto_restart = data.get('auto_restart', bot_manager.auto_restart)
        bot_manager.python_version = data.get('python_version', bot_manager.python_version)
        if 'env_vars' in data:
            bot_manager.env_vars = data['env_vars']
            bot_manager._save_env()
        return jsonify({'success': True})

@app.route(f'/{SECRET_PATH}/api/install', methods=['POST'])
def install_requirements():
    req_file = WORKSPACE_DIR / 'requirements.txt'
    if not req_file.exists():
        return jsonify({'error': 'requirements.txt not found'}), 404

    try:
        result = subprocess.run(
            [bot_manager.python_version, '-m', 'pip', 'install', '-r', str(req_file)],
            capture_output=True,
            text=True,
            cwd=str(WORKSPACE_DIR),
            timeout=300
        )
        return jsonify({
            'success': result.returncode == 0,
            'output': result.stdout,
            'error': result.stderr
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/console/history')
def console_history():
    return jsonify({'history': bot_manager.console_history[-1000:]})

@app.route(f'/{SECRET_PATH}/api/console/clear', methods=['POST'])
def clear_console():
    bot_manager.console_history.clear()
    return jsonify({'success': True})

@app.route(f'/{SECRET_PATH}/api/backup', methods=['POST'])
def create_backup():
    try:
        backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        backup_path = WORKSPACE_DIR.parent / backup_name

        with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for file_path in WORKSPACE_DIR.rglob('*'):
                if file_path.is_file():
                    zf.write(file_path, file_path.relative_to(WORKSPACE_DIR))

        return send_file(str(backup_path), as_attachment=True, download_name=backup_name)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route(f'/{SECRET_PATH}/api/download/logs')
def download_logs():
    try:
        log_content = '\n'.join([
            f"[{e['timestamp']}] [{e['type'].upper()}] {e['text']}"
            for e in bot_manager.console_history
        ])

        return Response(
            log_content,
            mimetype='text/plain',
            headers={'Content-Disposition': 'attachment; filename=bot_logs.txt'}
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ─── WebSocket Events ───────────────────────────────────────────────────────
@socketio.on('connect')
def handle_connect():
    emit('connected', {'status': 'connected to Cricket Sensei Panel'})

@socketio.on('disconnect')
def handle_disconnect():
    pass

# ─── Resource Monitor Thread ────────────────────────────────────────────────
def resource_monitor():
    while True:
        try:
            resources = get_system_resources()
            socketio.emit('resource_update', resources, namespace='/')
        except Exception as e:
            print(f"Resource monitor error: {e}")
        time.sleep(2)

# Start resource monitor
threading.Thread(target=resource_monitor, daemon=True).start()

# ─── Main ───────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print(f"🏏 CRICKET SENSEI Panel starting...")
    print(f"Access URL: http://localhost:5000/{SECRET_PATH}")
    print(f"Workspace: {WORKSPACE_DIR.absolute()}")
    socketio.run(app, host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
