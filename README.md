# 🏏 Cricket Sensei - Discord Bot Hosting Panel

A professional, fully functional hosting panel for Python Discord bots.

## Features

- **Real-time Console**: Live WebSocket streaming of bot logs with color-coded output
- **File Manager**: Upload, edit, delete files with in-browser code editor
- **Bot Controls**: Start, stop, restart with auto-restart on crash
- **Resource Monitoring**: Live RAM, CPU, disk usage with charts
- **Database Viewer**: Edit JSON files directly in browser
- **Environment Management**: Edit .env file from web UI
- **Backup & Restore**: One-click backup and restore
- **Private Panel**: No login required, protected by secret URL path

## Quick Start

### Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run the panel
python app.py
```

Access at: `http://localhost:5000/secret-admin-path-12345`

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SECRET_PATH` | Secret URL path for panel access | `secret-admin-path-12345` |
| `WORKSPACE_DIR` | Directory for bot files | `bot_workspace` |
| `MAX_RAM_GB` | Max RAM display limit | `2` |
| `MAX_DISK_GB` | Max disk display limit | `10` |
| `PORT` | Server port | `5000` |
| `FLASK_SECRET` | Flask secret key | `cricket-sensei-secret-key-2026` |

### Deployment

#### Railway
1. Connect your GitHub repo to Railway
2. Set environment variables in Railway dashboard
3. Deploy automatically

#### Render
1. Create a new Web Service
2. Connect your repository
3. Set start command: `python app.py`

#### Self-hosted VPS
```bash
git clone <your-repo>
cd cricket_sensei_panel
pip install -r requirements.txt
python app.py
```

## Usage

1. Open the panel URL with your secret path
2. Upload your bot files (main.py, requirements.txt, etc.)
3. Click "INSTALL DEPS" to install requirements
4. Edit .env file to add your Discord token
5. Click "START BOT" to launch your bot
6. Monitor logs in real-time in the Console tab

## Security

- **No authentication**: Private panel for single admin use
- **Secret URL path**: Only accessible via your unique secret path
- **Directory restriction**: All file operations restricted to workspace directory
- **CSRF disabled**: For ease of use in private environments

## Tech Stack

- **Backend**: Python Flask + SocketIO
- **Frontend**: Vanilla JS + Chart.js
- **Process Management**: subprocess + psutil
- **Real-time**: WebSocket via Flask-SocketIO
