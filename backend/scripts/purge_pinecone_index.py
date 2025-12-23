#!/usr/bin/env python3
"""
Purge all vectors from Pinecone speaker-embeddings index.

This is useful when switching from Pyannote (512 dim) to SpeechBrain (192 dim)
or when you need to start fresh.

Usage:
    python scripts/purge_pinecone_index.py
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

from pinecone import Pinecone, ServerlessSpec

def main():
    print("=" * 60)
    print("Purging Pinecone Speaker Embeddings Index")
    print("=" * 60)
    
    api_key = os.getenv('PINECONE_API_KEY')
    index_name = os.getenv('PINECONE_INDEX_NAME', 'speaker-embeddings')
    environment = os.getenv('PINECONE_ENVIRONMENT', 'us-east-1')
    
    if not api_key:
        print("❌ ERROR: PINECONE_API_KEY not set in .env")
        return False
    
    print(f"Index name: {index_name}")
    print(f"Environment: {environment}")
    print()
    
    try:
        # Initialize Pinecone
        pc = Pinecone(api_key=api_key)
        
        # Get index
        try:
            index = pc.Index(index_name)
            print(f"✅ Connected to index: {index_name}")
        except Exception as e:
            print(f"❌ Failed to connect to index: {e}")
            print("   Index might not exist. You may need to create it first.")
            return False
        
        # Delete all vectors by deleting all namespaces
        print("\nFetching all namespaces...")
        try:
            # Get index stats to see namespaces
            stats = index.describe_index_stats()
            namespaces = stats.get('namespaces', {})
            
            if not namespaces:
                print("✅ Index is already empty")
                return True
            
            print(f"Found {len(namespaces)} namespace(s)")
            
            # Delete all vectors in each namespace
            for namespace in namespaces.keys():
                print(f"\nDeleting all vectors in namespace: {namespace}")
                try:
                    # Delete all vectors in this namespace
                    index.delete(delete_all=True, namespace=namespace)
                    print(f"✅ Deleted all vectors in namespace: {namespace}")
                except Exception as e:
                    print(f"⚠️ Error deleting namespace {namespace}: {e}")
            
            print("\n✅ Successfully purged all vectors from index")
            return True
            
        except Exception as e:
            print(f"❌ Error during purge: {e}")
            import traceback
            traceback.print_exc()
            return False
            
    except Exception as e:
        print(f"❌ Failed to initialize Pinecone: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

