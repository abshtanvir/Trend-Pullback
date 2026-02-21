#!/bin/bash

# Start Backend (Docker)
echo "🚀 Starting Backend (Docker)..."
make up

# Wait for backend to be somewhat ready (optional, but good for UI to not fail immediately)
# echo "Waiting for Backend API..."
# sleep 5

# Start Frontend
echo "🚀 Starting Frontend (Next.js)..."
cd frontend
if [ ! -f .env.local ]; then
    echo "Creating .env.local..."
    cp .env.local.example .env.local
fi

# Install modules if missing
if [ ! -d node_modules ]; then
    echo "Installing frontend dependencies..."
    npm install
fi

echo "Opening http://localhost:3000"
npm run dev
