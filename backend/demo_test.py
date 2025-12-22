#!/usr/bin/env python3
"""
Demo test script for Speaker Identification System
Tests the complete flow: enrollment, identification, and sharing
"""

import os
import sys
import time
import requests
import json
from pathlib import Path

# Configuration
BASE_URL = "http://localhost:8000"
TEST_USER_1 = "test_user_1"
TEST_USER_2 = "test_user_2"

def test_service_status():
    """Test if the speaker identification service is enabled"""
    print("🔍 Testing service status...")
    
    response = requests.get(f"{BASE_URL}/v1/speakers/status", 
                          headers={"Authorization": f"Bearer {TEST_USER_1}"})
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Service enabled: {data['enabled']}")
        print(f"   Threshold: {data.get('threshold', 'N/A')}")
        return data['enabled']
    else:
        print(f"❌ Service status check failed: {response.status_code}")
        print(f"   Response: {response.text}")
        return False

def create_test_audio():
    """Create a simple test WAV file"""
    print("🎵 Creating test audio file...")
    
    try:
        import numpy as np
        from scipy.io import wavfile
        
        # Generate a simple sine wave (440Hz for 3 seconds)
        sample_rate = 16000
        duration = 3.0
        frequency = 440
        
        t = np.linspace(0, duration, int(sample_rate * duration), False)
        audio = np.sin(2 * np.pi * frequency * t) * 0.3
        audio = (audio * 32767).astype(np.int16)
        
        test_file = "test_speaker.wav"
        wavfile.write(test_file, sample_rate, audio)
        print(f"✅ Created test audio: {test_file}")
        return test_file
        
    except ImportError:
        print("❌ scipy not available, creating dummy file")
        # Create a minimal WAV file header for testing
        test_file = "test_speaker.wav"
        with open(test_file, "wb") as f:
            # Minimal WAV header (44 bytes) + some dummy data
            f.write(b'RIFF')
            f.write((48000).to_bytes(4, 'little'))  # File size
            f.write(b'WAVE')
            f.write(b'fmt ')
            f.write((16).to_bytes(4, 'little'))     # Format chunk size
            f.write((1).to_bytes(2, 'little'))      # Audio format (PCM)
            f.write((1).to_bytes(2, 'little'))      # Channels
            f.write((16000).to_bytes(4, 'little'))  # Sample rate
            f.write((32000).to_bytes(4, 'little'))  # Byte rate
            f.write((2).to_bytes(2, 'little'))      # Block align
            f.write((16).to_bytes(2, 'little'))     # Bits per sample
            f.write(b'data')
            f.write((48000-44).to_bytes(4, 'little'))  # Data size
            # Add 3 seconds of dummy audio data
            f.write(b'\x00' * (48000-44))
        return test_file

def test_speaker_enrollment():
    """Test speaker enrollment"""
    print("👤 Testing speaker enrollment...")
    
    audio_file = create_test_audio()
    
    try:
        with open(audio_file, 'rb') as f:
            files = {'file': ('test_speaker.wav', f, 'audio/wav')}
            data = {'speaker_name': 'John Doe'}
            
            response = requests.post(
                f"{BASE_URL}/v1/speakers/enroll",
                files=files,
                data=data,
                headers={"Authorization": f"Bearer {TEST_USER_1}"}
            )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Speaker enrolled successfully!")
            print(f"   Speaker ID: {result['speaker_id']}")
            print(f"   Speaker Name: {result['speaker_name']}")
            return result['speaker_id']
        else:
            print(f"❌ Enrollment failed: {response.status_code}")
            print(f"   Response: {response.text}")
            return None
            
    finally:
        # Clean up test file
        if os.path.exists(audio_file):
            os.remove(audio_file)

def test_speaker_identification():
    """Test speaker identification"""
    print("🔍 Testing speaker identification...")
    
    audio_file = create_test_audio()
    
    try:
        with open(audio_file, 'rb') as f:
            files = {'file': ('test_identify.wav', f, 'audio/wav')}
            
            response = requests.post(
                f"{BASE_URL}/v1/speakers/identify",
                files=files,
                headers={"Authorization": f"Bearer {TEST_USER_1}"}
            )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Identification completed!")
            print(f"   Identified: {result['identified']}")
            if result['identified']:
                print(f"   Speaker: {result['speaker_name']}")
                print(f"   Similarity: {result['similarity_score']:.3f}")
            return result
        else:
            print(f"❌ Identification failed: {response.status_code}")
            print(f"   Response: {response.text}")
            return None
            
    finally:
        if os.path.exists(audio_file):
            os.remove(audio_file)

def test_speaker_sharing(speaker_id):
    """Test speaker profile sharing"""
    print("🤝 Testing speaker profile sharing...")
    
    # Share speaker profile
    share_data = {
        "speaker_id": speaker_id,
        "speaker_name": "John Doe",
        "shared_with_uid": TEST_USER_2
    }
    
    response = requests.post(
        f"{BASE_URL}/v1/speakers/share",
        json=share_data,
        headers={"Authorization": f"Bearer {TEST_USER_1}"}
    )
    
    if response.status_code == 200:
        result = response.json()
        print(f"✅ Speaker shared successfully!")
        print(f"   Share ID: {result['share_id']}")
        return result['share_id']
    else:
        print(f"❌ Sharing failed: {response.status_code}")
        print(f"   Response: {response.text}")
        return None

def test_shared_speakers():
    """Test getting shared speakers"""
    print("📋 Testing shared speakers list...")
    
    response = requests.get(
        f"{BASE_URL}/v1/speakers/shared",
        headers={"Authorization": f"Bearer {TEST_USER_2}"}
    )
    
    if response.status_code == 200:
        result = response.json()
        print(f"✅ Retrieved {len(result)} shared speakers")
        for speaker in result:
            print(f"   - {speaker['speaker_name']} (from {speaker['owner_uid']})")
        return result
    else:
        print(f"❌ Failed to get shared speakers: {response.status_code}")
        print(f"   Response: {response.text}")
        return None

def main():
    """Run the complete demo test"""
    print("🚀 Starting Speaker Identification Demo Test")
    print("=" * 50)
    
    # Test 1: Service Status
    if not test_service_status():
        print("❌ Service not enabled. Please check your .env configuration.")
        return False
    
    print()
    
    # Test 2: Speaker Enrollment
    speaker_id = test_speaker_enrollment()
    if not speaker_id:
        print("❌ Enrollment failed. Cannot continue with demo.")
        return False
    
    print()
    
    # Test 3: Speaker Identification
    identification_result = test_speaker_identification()
    if not identification_result:
        print("❌ Identification failed.")
        return False
    
    print()
    
    # Test 4: Speaker Sharing
    share_id = test_speaker_sharing(speaker_id)
    if not share_id:
        print("❌ Sharing failed.")
        return False
    
    print()
    
    # Test 5: Shared Speakers List
    shared_speakers = test_shared_speakers()
    if shared_speakers is None:
        print("❌ Failed to retrieve shared speakers.")
        return False
    
    print()
    print("🎉 All tests completed successfully!")
    print("=" * 50)
    print("✅ Speaker Identification System is working correctly!")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)