#!/usr/bin/env python3
"""
Simple script to enroll Alexis speaker profile
"""

import requests
import sys
import os

# Configuration
API_URL = 'http://localhost:8000'
USER_ID = 'test-user-123'
ADMIN_KEY = '123'
NAME = 'Alexis'
AUDIO_FILE = 'tests/Alexis-Sample.wav'

def enroll_speaker(name, audio_file):
    """Enroll a speaker using the API"""
    print(f'🎤 Enrolling speaker: {name}')
    print(f'   Audio file: {audio_file}')

    # Check if file exists
    if not os.path.exists(audio_file):
        print(f'❌ Error: Audio file not found: {audio_file}')
        return False

    # Prepare request
    with open(audio_file, 'rb') as f:
        files = {'audio_file': (os.path.basename(audio_file), f, 'audio/wav')}
        data = {'name': name}
        # Use ADMIN_KEY auth: ADMIN_KEY + user_id
        headers = {'Authorization': f'{ADMIN_KEY}{USER_ID}'}

        try:
            response = requests.post(
                f'{API_URL}/v1/speakers/enroll-person',
                files=files,
                data=data,
                headers=headers,
                timeout=30
            )

            if response.status_code == 201:
                result = response.json()
                print(f'✅ Successfully enrolled {name}!')
                print(f'   Person ID: {result["person_id"]}')
                print(f'   Speaker ID: {result["speaker_id"]}')
                print(f'   New person: {result["is_new_person"]}')
                return True
            else:
                print(f'❌ Enrollment failed: HTTP {response.status_code}')
                print(f'   Error: {response.text}')
                return False

        except requests.exceptions.ConnectionError:
            print('❌ Error: Could not connect to API server')
            print(f'   Make sure the server is running at {API_URL}')
            return False
        except Exception as e:
            print(f'❌ Error: {e}')
            return False

if __name__ == '__main__':
    success = enroll_speaker(NAME, AUDIO_FILE)
    sys.exit(0 if success else 1)
