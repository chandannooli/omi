#!/usr/bin/env python3
"""
Delete Pinecone index (to recreate with correct dimensions).

This deletes the entire index. The backend will recreate it automatically
with the correct dimensions (192 for SpeechBrain).

Usage:
    python scripts/delete_pinecone_index.py
"""

import os
import sys
from dotenv import load_dotenv

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Load .env
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
if os.path.exists(env_path):
    load_dotenv(env_path)

from pinecone import Pinecone

def main():
    print("=" * 60)
    print("Delete Pinecone Speaker Embeddings Index")
    print("=" * 60)
    
    api_key = os.getenv('PINECONE_API_KEY')
    index_name = os.getenv('PINECONE_INDEX_NAME', 'speaker-embeddings')
    
    if not api_key:
        print("❌ ERROR: PINECONE_API_KEY not set in .env")
        return False
    
    print(f"Index name: {index_name}")
    print()
    print("⚠️  WARNING: This will DELETE the entire index!")
    print("   All speaker embeddings will be lost.")
    print("   The backend will recreate it with 192 dimensions (SpeechBrain)")
    print()
    
    response = input("Type 'DELETE' to confirm: ")
    if response != 'DELETE':
        print("❌ Cancelled")
        return False
    
    try:
        # Initialize Pinecone
        pc = Pinecone(api_key=api_key)
        
        # Check if index exists
        existing_indexes = [idx.name for idx in pc.list_indexes()]
        if index_name not in existing_indexes:
            print(f"✅ Index '{index_name}' does not exist (nothing to delete)")
            return True
        
        print(f"\nDeleting index: {index_name}...")
        pc.delete_index(index_name)
        print(f"✅ Successfully deleted index: {index_name}")
        print("\n💡 Restart your backend - it will create a new index with 192 dimensions")
        return True
            
    except Exception as e:
        print(f"❌ Failed to delete index: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

