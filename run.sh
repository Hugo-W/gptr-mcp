#!/bin/bash

# Setup script for GPT Researcher MCP Server using uv with mcpo proxy and OpenAI API support

# Check if uv is installed
if ! command -v uv &> /dev/null; then
    echo "uv is not installed. Please install uv first."
    echo "You can install it with: curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi

# Determine which servers to run
RUN_MCP=${RUN_MCP:-true}
RUN_MCPO=${RUN_MCPO:-true}
RUN_OPENAI_API=${RUN_OPENAI_API:-false}

echo "Setting up GPT Researcher servers..."

# Create virtual environment using uv if it doesn't exist
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment with uv..."
    uv venv .venv
fi

# Install dependencies using uv
if [ ! -f ".venv/installed" ]; then
    echo "Installing dependencies with uv..."
    source .venv/bin/activate
    uv pip install -r requirements.txt
    touch .venv/installed
else
    source .venv/bin/activate
fi

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "Creating .env file from example..."
    cp .env.example .env
    echo "Please edit .env file and add your API keys before running the server."
    exit 1
fi

# Set default ports
MCP_PORT=${MCP_PORT:-8000}
MCPO_PORT=${MCPO_PORT:-8001}
OPENAI_API_PORT=${OPENAI_API_PORT:-8002}

# Start MCP server in background if enabled
if [ "$RUN_MCP" = true ]; then
    echo "Starting GPT Researcher MCP Server on port $MCP_PORT..."
    export MCP_PORT
    uv run python server.py &
    MCP_PID=$!
    
    # Wait a bit for MCP server to start
    sleep 3
    
    # Check if MCP server started successfully
    if ! kill -0 $MCP_PID 2>/dev/null; then
        echo "Failed to start MCP server"
        exit 1
    fi
fi

# Start mcpo proxy if enabled
if [ "$RUN_MCPO" = true ]; then
    echo "Starting mcpo proxy on port $MCPO_PORT..."
    echo "OpenAPI schema will be available at http://localhost:$MCPO_PORT/docs"
    uv run mcpo --mcp-url http://localhost:$MCP_PORT --port $MCPO_PORT &
    MCPO_PID=$!
fi

# Start OpenAI API server if enabled
if [ "$RUN_OPENAI_API" = true ]; then
    echo "Starting GPTResearcher OpenAI API server on port $OPENAI_API_PORT..."
    echo "OpenAI-compatible API will be available at http://localhost:$OPENAI_API_PORT/v1/chat/completions"
    echo "OpenAPI docs available at http://localhost:$OPENAI_API_PORT/docs"
    export OPENAI_API_PORT
    uv run python openai_api_server.py &
    OPENAI_API_PID=$!
fi

# Cleanup on exit
trap "kill $MCP_PID $MCPO_PID $OPENAI_API_PID 2>/dev/null" EXIT

# Wait for all servers
echo "All servers started successfully!"
echo "Services:"
if [ "$RUN_MCP" = true ]; then echo "  - MCP Server: http://localhost:$MCP_PORT"; fi
if [ "$RUN_MCPO" = true ]; then echo "  - MCPO Proxy: http://localhost:$MCPO_PORT/docs"; fi
if [ "$RUN_OPENAI_API" = true ]; then echo "  - OpenAI API: http://localhost:$OPENAI_API_PORT/docs"; fi

# Keep the script running
while true; do
    sleep 60
done