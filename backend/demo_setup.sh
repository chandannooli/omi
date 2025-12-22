#!/bin/bash

# OMI Speaker Identification Demo Setup Script
# This script sets up and runs the complete demo environment

set -e

echo "🚀 OMI Speaker Identification Demo Setup"
echo "========================================"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if we're in the backend directory
if [ ! -f "main.py" ]; then
    print_error "Please run this script from the backend directory"
    exit 1
fi

print_status "Checking environment setup..."

# Check if .env file exists and has required variables
if [ ! -f ".env" ]; then
    print_error ".env file not found. Please copy .env.template to .env and configure it."
    exit 1
fi

# Check critical environment variables
check_env_var() {
    local var_name=$1
    local var_value=$(grep "^${var_name}=" .env | cut -d'=' -f2- | tr -d '"')
    
    if [ -z "$var_value" ] || [ "$var_value" = "" ]; then
        print_error "Environment variable $var_name is not set in .env file"
        return 1
    else
        print_success "$var_name is configured"
        return 0
    fi
}

print_status "Checking required environment variables..."

# Check critical variables
ENV_OK=true

if ! check_env_var "HUGGINGFACE_TOKEN"; then ENV_OK=false; fi
if ! check_env_var "PINECONE_API_KEY"; then ENV_OK=false; fi
if ! check_env_var "PINECONE_INDEX_NAME"; then ENV_OK=false; fi
if ! check_env_var "DEEPGRAM_API_KEY"; then ENV_OK=false; fi
if ! check_env_var "OPENAI_API_KEY"; then ENV_OK=false; fi

# Check if speaker identification is enabled
SPEAKER_ID_ENABLED=$(grep "^ENABLE_SPEAKER_IDENTIFICATION=" .env | cut -d'=' -f2 | tr -d '"')
if [ "$SPEAKER_ID_ENABLED" != "true" ]; then
    print_error "ENABLE_SPEAKER_IDENTIFICATION is not set to 'true' in .env file"
    ENV_OK=false
else
    print_success "Speaker identification is enabled"
fi

if [ "$ENV_OK" = false ]; then
    print_error "Please fix the environment configuration before continuing"
    exit 1
fi

print_status "Environment configuration looks good!"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    print_status "Creating Python virtual environment..."
    python3 -m venv venv
    print_success "Virtual environment created"
fi

print_status "Activating virtual environment..."
source venv/bin/activate

# Install/upgrade dependencies
print_status "Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

print_success "Dependencies installed successfully"

# Check if Google Cloud credentials are set up
print_status "Checking Google Cloud authentication..."
if ! gcloud auth application-default print-access-token &>/dev/null; then
    print_warning "Google Cloud authentication not found"
    print_status "Please run the following commands to authenticate:"
    echo "  gcloud auth login"
    echo "  gcloud config set project YOUR_PROJECT_ID"
    echo "  gcloud auth application-default login --project YOUR_PROJECT_ID"
    echo ""
    read -p "Press Enter after completing authentication, or 'q' to quit: " response
    if [ "$response" = "q" ]; then
        exit 1
    fi
fi

# Test Google Cloud connection
if gcloud auth application-default print-access-token &>/dev/null; then
    print_success "Google Cloud authentication is working"
else
    print_error "Google Cloud authentication failed. Please check your setup."
    exit 1
fi

# Check if ngrok is available for external access
if command -v ngrok &> /dev/null; then
    print_success "ngrok is available for external access"
    NGROK_AVAILABLE=true
else
    print_warning "ngrok not found. You'll need to install it for external access."
    NGROK_AVAILABLE=false
fi

# Create test audio files for demo
print_status "Creating test audio files..."
python3 -c "
import numpy as np
from scipy.io import wavfile
import os

def create_test_audio(filename, frequency, duration=3.0):
    sample_rate = 16000
    t = np.linspace(0, duration, int(sample_rate * duration), False)
    audio = np.sin(2 * np.pi * frequency * t) * 0.3
    audio = (audio * 32767).astype(np.int16)
    wavfile.write(filename, sample_rate, audio)

# Create different test voices
create_test_audio('test_voice_alice.wav', 440)  # A4 note
create_test_audio('test_voice_bob.wav', 523)    # C5 note
create_test_audio('test_voice_charlie.wav', 659) # E5 note

print('Created test audio files: test_voice_alice.wav, test_voice_bob.wav, test_voice_charlie.wav')
" 2>/dev/null || print_warning "Could not create test audio files (scipy not available)"

# Start the backend server
print_status "Starting the backend server..."

# Kill any existing server on port 8000
if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null ; then
    print_warning "Port 8000 is already in use. Killing existing process..."
    kill $(lsof -t -i:8000) 2>/dev/null || true
    sleep 2
fi

# Start server in background
print_status "Launching FastAPI server..."
uvicorn main:app --reload --env-file .env --host 0.0.0.0 --port 8000 &
SERVER_PID=$!

# Wait for server to start
print_status "Waiting for server to start..."
sleep 5

# Check if server is running
if curl -s http://localhost:8000/docs > /dev/null; then
    print_success "Backend server is running on http://localhost:8000"
    print_success "API documentation available at http://localhost:8000/docs"
else
    print_error "Failed to start backend server"
    kill $SERVER_PID 2>/dev/null || true
    exit 1
fi

# Start ngrok if available
if [ "$NGROK_AVAILABLE" = true ]; then
    print_status "Starting ngrok tunnel..."
    ngrok http 8000 --log=stdout > ngrok.log 2>&1 &
    NGROK_PID=$!
    sleep 3
    
    # Get ngrok URL
    NGROK_URL=$(curl -s http://localhost:4040/api/tunnels | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    print(data['tunnels'][0]['public_url'])
except:
    print('http://localhost:8000')
" 2>/dev/null || echo "http://localhost:8000")
    
    if [[ $NGROK_URL == https://* ]]; then
        print_success "ngrok tunnel active: $NGROK_URL"
        echo "NGROK_URL=$NGROK_URL" >> .env.demo
    else
        print_warning "ngrok tunnel failed, using localhost"
        NGROK_URL="http://localhost:8000"
    fi
else
    NGROK_URL="http://localhost:8000"
fi

# Run the demo test
print_status "Running demo tests..."
python3 demo_test.py

# Display demo information
echo ""
echo "🎉 Demo Setup Complete!"
echo "======================"
echo ""
echo "Backend Server: http://localhost:8000"
echo "API Documentation: http://localhost:8000/docs"
if [[ $NGROK_URL == https://* ]]; then
    echo "External Access: $NGROK_URL"
fi
echo ""
echo "📋 Demo Endpoints:"
echo "  POST /v1/speakers/enroll - Enroll a new speaker"
echo "  POST /v1/speakers/identify - Identify a speaker"
echo "  POST /v1/speakers/share - Share speaker profile"
echo "  GET  /v1/speakers/shared - Get shared speakers"
echo "  GET  /v1/speakers/status - Check service status"
echo ""
echo "🎵 Test Audio Files:"
echo "  test_voice_alice.wav - Test voice for Alice"
echo "  test_voice_bob.wav - Test voice for Bob"
echo "  test_voice_charlie.wav - Test voice for Charlie"
echo ""
echo "🔧 Manual Testing:"
echo "  1. Open http://localhost:8000/docs in your browser"
echo "  2. Use the interactive API documentation to test endpoints"
echo "  3. Upload test audio files to enroll speakers"
echo "  4. Test identification with the same or different audio"
echo ""
echo "📱 App Integration:"
echo "  Set BASE_API_URL in your app to: $NGROK_URL"
echo ""
echo "🛑 To stop the demo:"
echo "  Press Ctrl+C or run: kill $SERVER_PID"
if [ "$NGROK_AVAILABLE" = true ] && [ ! -z "$NGROK_PID" ]; then
    echo "  To stop ngrok: kill $NGROK_PID"
fi
echo ""

# Keep the script running
print_status "Demo is ready! Press Ctrl+C to stop..."

# Trap Ctrl+C to clean up
cleanup() {
    print_status "Shutting down demo..."
    kill $SERVER_PID 2>/dev/null || true
    if [ "$NGROK_AVAILABLE" = true ] && [ ! -z "$NGROK_PID" ]; then
        kill $NGROK_PID 2>/dev/null || true
    fi
    
    # Clean up test files
    rm -f test_voice_*.wav ngrok.log .env.demo 2>/dev/null || true
    
    print_success "Demo stopped. Goodbye!"
    exit 0
}

trap cleanup SIGINT SIGTERM

# Wait for user to stop
while true; do
    sleep 1
done