#!/usr/bin/env python3
"""
Manual script to download pyannote/embedding model.
Run this separately when you have time to fix permissions.

Usage:
    python scripts/download_pyannote_model.py
"""

import os
import sys

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Set cache directories BEFORE any imports
backend_dir = os.path.dirname(os.path.dirname(__file__))
cache_base = os.path.join(backend_dir, '.cache')
hf_cache = os.path.join(cache_base, 'huggingface')
torch_cache = os.path.join(cache_base, 'torch')

os.makedirs(hf_cache, exist_ok=True)
os.makedirs(torch_cache, exist_ok=True)

os.environ['HF_HOME'] = hf_cache
os.environ['TRANSFORMERS_CACHE'] = hf_cache
os.environ['TORCH_HOME'] = torch_cache
os.environ['XDG_CACHE_HOME'] = cache_base

# Now import
from dotenv import load_dotenv
load_dotenv(os.path.join(backend_dir, '.env'))

import huggingface_hub
from pyannote.audio import Model

def main():
    print("=" * 60)
    print("Downloading pyannote/embedding model")
    print("=" * 60)
    
    # Get token
    hf_token = os.getenv('HUGGINGFACE_TOKEN')
    if not hf_token:
        print("❌ ERROR: HUGGINGFACE_TOKEN not set in .env")
        print("   Set it with: export HUGGINGFACE_TOKEN='your-token'")
        return False
    print(f"Using token: {hf_token[:10]}...")
    print(f"Cache directory: {hf_cache}")
    print()
    
    # Set token in environment for huggingface_hub
    os.environ['HUGGINGFACE_TOKEN'] = hf_token
    os.environ['HF_TOKEN'] = hf_token
    
    try:
        # Login to HuggingFace
        print("Authenticating with HuggingFace...")
        huggingface_hub.login(token=hf_token, add_to_git_credential=False)
        print("✅ Authentication successful")
        print()
        
        print("Downloading model (this may take a few minutes)...")
        model = None
        error_msg = None
        
        # Try both token parameter names for compatibility
        try:
            model = Model.from_pretrained(
                "pyannote/embedding",
                token=hf_token
            )
        except Exception as e1:
            error_msg = str(e1)
            print(f"First attempt failed: {error_msg}")
            print(f"Trying with use_auth_token parameter...")
            try:
                model = Model.from_pretrained(
                    "pyannote/embedding",
                    use_auth_token=hf_token
                )
            except Exception as e2:
                error_msg = str(e2)
                print(f"Second attempt also failed: {error_msg}")
                # Don't raise yet - check if model is None below
        
        # Verify model actually loaded
        if model is None:
            print("\n❌ Model is None after download attempt")
            if error_msg:
                print(f"Error: {error_msg}")
            print("\n🔧 Troubleshooting steps:")
            print("1. Visit https://huggingface.co/pyannote/embedding")
            print("2. Click 'Agree and access repository' to accept the model agreement")
            print("3. Make sure your token has 'Read' permission")
            print("4. Try running this script again")
            return False
            
        # Check if model has required attributes
        if not hasattr(model, 'device'):
            print("❌ Model missing required attributes")
            return False
            
        print("✅ Model downloaded and loaded successfully!")
        print(f"Model location: {hf_cache}")
        print(f"Model type: {type(model)}")
        return True
    except Exception as e:
        print(f"\n❌ Failed to download model: {e}")
        print()
        print("Troubleshooting:")
        print("1. Check internet connection")
        print("2. Verify token is valid: https://huggingface.co/settings/tokens")
        print("3. Accept model agreement: https://huggingface.co/pyannote/embedding")
        print("4. Try logging in: huggingface-cli login")
        print("5. Check cache permissions")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

