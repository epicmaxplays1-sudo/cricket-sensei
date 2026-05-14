#!/bin/bash
# Cricket Sensei Bot Hosting Panel - Start Script

echo "🏏 Starting Cricket Sensei Hosting Panel..."

# Install dependencies if needed
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate
pip install -r requirements.txt

# Set default environment variables
export SECRET_PATH=${SECRET_PATH:-"secret-admin-path-12345"}
export WORKSPACE_DIR=${WORKSPACE_DIR:-"bot_workspace"}
export PORT=${PORT:-5000}

echo "Panel URL: http://localhost:$PORT/$SECRET_PATH"
echo "Workspace: $WORKSPACE_DIR"

# Start the panel
python app.py
