#!/bin/bash

# Setup script for Bluesky Feed Generator
# This script sets up the development environment

set -e

echo "🚀 Setting up Bluesky Feed Generator"
echo "====================================="

# Check Python version
python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
echo "Python version: $python_version"

if ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"; then
    echo "❌ Python 3.9+ is required"
    exit 1
fi

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "⚡ Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "📋 Upgrading pip..."
pip install --upgrade pip

# Install requirements
echo "📦 Installing Python dependencies..."
pip install -r requirements.txt

# Download NLTK data
echo "📚 Downloading NLTK data..."
python -c "
import nltk
try:
    nltk.download('vader_lexicon', quiet=True)
    nltk.download('punkt', quiet=True)
    nltk.download('averaged_perceptron_tagger', quiet=True)
    print('✅ NLTK data downloaded')
except Exception as e:
    print(f'⚠️  NLTK download failed: {e}')
"

# Download spaCy model
echo "🧠 Downloading spaCy model..."
python -m spacy download en_core_web_sm || echo "⚠️  spaCy model download failed (optional)"

# Create .env file if it doesn't exist
if [ ! -f ".env" ]; then
    echo "⚙️  Creating .env file..."
    cp .env.example .env
    echo "✅ Created .env file from template"
fi

# Create data directory
mkdir -p data
mkdir -p logs

# Download zstd dictionary for JetStream compression
echo "📥 Downloading JetStream compression dictionary..."
if [ ! -f "zstd_dictionary" ]; then
    curl -s -o zstd_dictionary https://raw.githubusercontent.com/bluesky-social/jetstream/main/pkg/models/zstd_dictionary || \
    echo "⚠️  Could not download zstd dictionary (compression will use default)"
else
    echo "✅ zstd dictionary already exists"
fi

echo ""
echo "✅ Setup complete!"
echo ""
echo "Next steps:"
echo "1. Edit .env file with your configuration"
echo "2. Run the application: python main.py"
echo "3. Test the API: curl http://localhost:8080/health"
echo ""
echo "For development:"
echo "- Test API only: python main.py test-api"
echo "- Test NLP: python main.py test-nlp" 
echo "- Run tests: pytest tests/"
echo ""
echo "For production deployment:"
echo "- Use Docker: docker-compose up -d"
echo ""

# Make sure the script is executable
chmod +x setup.sh
