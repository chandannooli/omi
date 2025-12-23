"""
Test script for speaker enrollment flow

Usage:
    python tests/test_speaker_enrollment.py --audio path/to/sample.wav --name "Rupak"

    Or with existing person:
    python tests/test_speaker_enrollment.py --audio sample.wav --name "Rupak" --person-id abc123
"""

import argparse
import requests
import os
import sys

# Configuration
BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
AUTH_TOKEN = os.getenv("TEST_AUTH_TOKEN")  # Get from Firebase auth


def test_enroll_person(audio_path: str, name: str, person_id: str = None):
    """Test the enroll-person endpoint"""

    print(f"\n{'='*50}")
    print(f"Testing Speaker Enrollment")
    print(f"{'='*50}")
    print(f"Audio: {audio_path}")
    print(f"Name: {name}")
    print(f"Person ID: {person_id or 'New person'}")

    if not os.path.exists(audio_path):
        print(f"❌ ERROR: Audio file not found: {audio_path}")
        return None

    if not AUTH_TOKEN:
        print(f"❌ ERROR: TEST_AUTH_TOKEN environment variable not set")
        print(f"   Set it with: export TEST_AUTH_TOKEN='your-firebase-token'")
        return None

    # 1. Prepare request
    url = f"{BASE_URL}/v1/speakers/enroll-person"
    headers = {"Authorization": f"Bearer {AUTH_TOKEN}"}

    with open(audio_path, 'rb') as f:
        files = {'audio_file': (os.path.basename(audio_path), f, 'audio/wav')}
        data = {'name': name}
        if person_id:
            data['person_id'] = person_id

        # 2. Make request
        print(f"\nPOST {url}")
        try:
            response = requests.post(url, headers=headers, files=files, data=data)
        except requests.exceptions.ConnectionError:
            print(f"❌ ERROR: Could not connect to {BASE_URL}")
            print(f"   Is the backend server running?")
            return None

    # 3. Check response
    print(f"Status: {response.status_code}")

    try:
        result = response.json()
        print(f"Response: {result}")
    except:
        print(f"Response (raw): {response.text}")
        return None

    if response.status_code == 201:
        print(f"\n✅ SUCCESS!")
        print(f"   Person ID: {result['person_id']}")
        print(f"   Speaker ID: {result['speaker_id']}")
        print(f"   New Person: {result['is_new_person']}")
        print(f"   Message: {result['message']}")
        return result
    elif response.status_code == 409:
        # Profile already exists - extract person_id from error message
        print(f"\n⚠️ Profile already exists!")
        if 'detail' in result:
            print(f"   Message: {result['detail']}")
            # Try to extract person_id from error message
            import re
            match = re.search(r"person_id '([^']+)'", result['detail'])
            if match:
                person_id = match.group(1)
                print(f"   Found existing Person ID: {person_id}")
                # Return a mock result so test can continue
                return {
                    'person_id': person_id,
                    'speaker_id': 'existing',  # We don't know speaker_id from error
                    'is_new_person': False,
                    'message': result['detail']
                }
        print(f"   Profile is already enrolled - skipping enrollment test")
        return {'already_exists': True}
    else:
        print(f"\n❌ FAILED!")
        if 'detail' in result:
            print(f"   Error: {result['detail']}")
        return None


def test_verify_firestore(person_id: str, uid: str, expected_speaker_id: str):
    """Verify Firestore was updated correctly"""
    print(f"\n{'='*50}")
    print(f"Verifying Firestore Person Record")
    print(f"{'='*50}")

    # Direct Firestore check (requires firebase-admin initialized)
    try:
        from google.cloud import firestore
        db = firestore.Client()

        doc = db.collection('users').document(uid).collection('people').document(person_id).get()

        if doc.exists:
            data = doc.to_dict()
            print(f"✅ Person found in Firestore")
            print(f"   Name: {data.get('name')}")
            print(f"   Speaker ID: {data.get('speaker_id')}")
            print(f"   Enrolled: {data.get('speaker_enrolled')}")
            print(f"   Enrollment Method: {data.get('enrollment_method')}")
            print(f"   Enrollment Date: {data.get('enrollment_date')}")

            if data.get('speaker_id') == expected_speaker_id:
                print(f"✅ Speaker ID matches - Firestore link verified!")
                return True
            else:
                print(f"❌ Speaker ID mismatch:")
                print(f"   Expected: {expected_speaker_id}")
                print(f"   Got: {data.get('speaker_id')}")
                return False
        else:
            print(f"❌ Person {person_id} not found in Firestore")
            return False
    except ImportError:
        print(f"⚠️ google-cloud-firestore not installed")
        print(f"   Install with: pip install google-cloud-firestore")
        print(f"   Manual check: Firebase Console > Firestore > users > {uid} > people > {person_id}")
        return None
    except Exception as e:
        print(f"⚠️ Could not verify Firestore: {e}")
        print(f"   Manual check: Firebase Console > Firestore > users > {uid} > people > {person_id}")
        return None


def test_verify_pinecone(speaker_id: str, user_id: str, expected_person_id: str):
    """Verify Pinecone has correct metadata"""
    print(f"\n{'='*50}")
    print(f"Verifying Pinecone Speaker Record")
    print(f"{'='*50}")

    try:
        from pinecone import Pinecone

        pinecone_api_key = os.getenv("PINECONE_API_KEY")
        pinecone_index_name = os.getenv("PINECONE_INDEX_NAME", "omitest")

        if not pinecone_api_key:
            print(f"⚠️ PINECONE_API_KEY not set")
            return None

        pc = Pinecone(api_key=pinecone_api_key)
        index = pc.Index(pinecone_index_name)

        # Fetch the vector
        result = index.fetch(ids=[speaker_id], namespace=user_id)

        if speaker_id in result.vectors:
            vector_data = result.vectors[speaker_id]
            metadata = vector_data.metadata if hasattr(vector_data, 'metadata') else {}

            print(f"✅ Speaker found in Pinecone")
            print(f"   Speaker Name: {metadata.get('speaker_name')}")
            print(f"   Person ID: {metadata.get('person_id')}")
            print(f"   User ID: {metadata.get('user_id')}")
            print(f"   Enrollment Method: {metadata.get('enrollment_method')}")
            print(f"   Sample Count: {metadata.get('sample_count')}")
            print(f"   Created At: {metadata.get('created_at')}")

            if metadata.get('person_id') == expected_person_id:
                print(f"✅ Person ID matches - bidirectional link verified!")
                return True
            else:
                print(f"❌ Person ID mismatch:")
                print(f"   Expected: {expected_person_id}")
                print(f"   Got: {metadata.get('person_id')}")
                return False
        else:
            print(f"❌ Speaker {speaker_id} not found in Pinecone")
            print(f"   Namespace: {user_id}")
            return False
    except ImportError:
        print(f"⚠️ pinecone-client not installed")
        print(f"   Install with: pip install pinecone-client")
        print(f"   Manual check: Pinecone console > query speaker_id={speaker_id}")
        return None
    except Exception as e:
        print(f"⚠️ Could not verify Pinecone: {e}")
        print(f"   Manual check: Pinecone console > namespace={user_id} > id={speaker_id}")
        return None


def test_identify_speaker(audio_path: str, expected_name: str):
    """Test that enrolled speaker can be identified"""

    print(f"\n{'='*50}")
    print(f"Testing Speaker Identification")
    print(f"{'='*50}")

    url = f"{BASE_URL}/v1/speakers/identify"
    headers = {"Authorization": f"Bearer {AUTH_TOKEN}"}

    with open(audio_path, 'rb') as f:
        files = {'file': (os.path.basename(audio_path), f, 'audio/wav')}

        try:
            response = requests.post(url, headers=headers, files=files)
        except requests.exceptions.ConnectionError:
            print(f"❌ ERROR: Could not connect to {BASE_URL}")
            return None

    print(f"Status: {response.status_code}")

    try:
        result = response.json()
    except:
        print(f"Response (raw): {response.text}")
        return None

    print(f"Response: {result}")

    if response.status_code == 200:
        identified_name = result.get('speaker_name', 'Unknown')
        similarity_score = result.get('similarity_score')

        print(f"\n   Identified: {identified_name}")
        if similarity_score:
            print(f"   Similarity: {similarity_score:.3f}")

        if identified_name == expected_name:
            print(f"✅ Correctly identified as '{expected_name}'!")
            return True
        else:
            print(f"❌ Expected '{expected_name}', got '{identified_name}'")
            return False
    else:
        print(f"❌ Identification failed")
        return False


def test_get_enrolled_people():
    """Test getting list of enrolled people"""
    print(f"\n{'='*50}")
    print(f"Getting Enrolled People")
    print(f"{'='*50}")

    url = f"{BASE_URL}/v1/people"  # Adjust endpoint if different
    headers = {"Authorization": f"Bearer {AUTH_TOKEN}"}

    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            people = response.json()
            print(f"✅ Found {len(people)} people")
            for person in people:
                if person.get('speaker_enrolled'):
                    print(f"   - {person.get('name')}: speaker_id={person.get('speaker_id')}")
        else:
            print(f"⚠️ Endpoint may not exist yet: {url}")
    except:
        print(f"⚠️ Could not fetch people list")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test speaker enrollment endpoints")
    parser.add_argument("--audio", required=True, help="Path to audio file (WAV format)")
    parser.add_argument("--name", required=True, help="Speaker name")
    parser.add_argument("--person-id", help="Existing person ID (optional)")
    parser.add_argument("--uid", help="User ID for Firestore/Pinecone verification (optional)")
    parser.add_argument("--verify", action="store_true", help="Verify Firestore/Pinecone after enrollment")
    parser.add_argument("--identify", action="store_true", help="Test identification after enrollment")
    parser.add_argument("--identify-only", action="store_true", help="Skip enrollment, only test identification")

    args = parser.parse_args()

    print(f"\n{'#'*50}")
    print(f"# Speaker Enrollment Test Suite")
    print(f"{'#'*50}")
    print(f"Base URL: {BASE_URL}")
    print(f"Auth Token: {'Set' if AUTH_TOKEN else 'NOT SET'}")

    # Run enrollment test (unless identify-only)
    if args.identify_only:
        print(f"\n⏭️  Skipping enrollment (--identify-only mode)")
        result = None
        person_id = None
        speaker_id = None
    else:
        result = test_enroll_person(args.audio, args.name, args.person_id)

        if not result:
            print(f"\n❌ Enrollment test failed. Stopping.")
            sys.exit(1)

        person_id = result.get('person_id')
        speaker_id = result.get('speaker_id')

    # Verify if requested
    if args.verify and args.uid:
        test_verify_firestore(person_id, args.uid, speaker_id)
        test_verify_pinecone(speaker_id, args.uid, person_id)
    elif args.verify:
        print(f"\n⚠️ --uid required for verification. Skipping database checks.")

    # Test identification if requested
    if args.identify or args.identify_only:
        test_identify_speaker(args.audio, args.name)

    print(f"\n{'#'*50}")
    print(f"# Test Suite Complete")
    print(f"{'#'*50}\n")
