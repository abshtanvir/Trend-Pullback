#!/bin/bash
set -e

echo "🚀 Starting Native Setup for Crypto Bot..."

# 1. Install Homebrew if not installed
if ! command -v brew &> /dev/null && [ ! -f "/opt/homebrew/bin/brew" ] && [ ! -f "/usr/local/bin/brew" ]; then
    echo "📦 Installing Homebrew (this requires your Mac password)..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi

# Attach Brew to PATH for the rest of this script
if [ -d "/opt/homebrew/bin" ]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
elif [ -d "/usr/local/bin" ]; then
    eval "$(/usr/local/bin/brew shellenv)"
fi

# 2. Install PostgreSQL and Redis
echo "🐘 Installing PostgreSQL 15 & Redis..."
brew install postgresql@15 redis

# Link postgres 15 (so `psql` command works)
brew link --force postgresql@15 

# Start services
echo "⚡ Starting background services..."
brew services start postgresql@15
brew services start redis
sleep 3 # Wait for services to boot

# 3. Setup TradingBot Database
echo "🗄️ Setting up PostgreSQL database..."
createdb tradingbot || echo "Database 'tradingbot' already exists or could not be created."
psql postgres -c "CREATE USER postgres WITH PASSWORD 'postgres' SUPERUSER;" || echo "User 'postgres' already exists."

# 4. Install Python and Poetry
echo "🐍 Installing Python 3.12..."
brew install python@3.12

if ! command -v poetry &> /dev/null && [ ! -f "$HOME/.local/bin/poetry" ]; then
    echo "📦 Installing Poetry..."
    curl -sSL https://install.python-poetry.org | python3 -
fi

export PATH="$HOME/.local/bin:$PATH"

# 5. Install dependencies
echo "📚 Installing Python project dependencies..."
poetry env use $(brew --prefix python@3.12)/bin/python3
poetry install

echo ""
echo "✅ Setup Complete!"
echo "Your native environment is ready. Return to the chat to launch the application!"
