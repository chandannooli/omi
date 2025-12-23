#!/usr/bin/env python3
"""
Reset speaker enrollment status for a person to allow re-enrollment.

Usage:
    python3 reset_enrollment.py --person-id <person_id> --uid <uid>
"""

import argparse
import os
import sys

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from google.cloud import firestore

def reset_enrollment(person_id: str, uid: str):
    """Reset speaker enrollment status for a person"""
    
    db = firestore.Client()
    person_ref = db.collection('users').document(uid).collection('people').document(person_id)
    
    # Check if person exists
    person_doc = person_ref.get()
    if not person_doc.exists:
        print(f"❌ Person {person_id} not found for user {uid}")
        return False
    
    person_data = person_doc.to_dict()
    print(f"Found person: {person_data.get('name', 'Unknown')} ({person_id})")
    print(f"Current speaker_enrolled: {person_data.get('speaker_enrolled', False)}")
    print(f"Current speaker_id: {person_data.get('speaker_id', None)}")
    
    # Update to reset enrollment
    person_ref.update({
        'speaker_id': None,
        'speaker_enrolled': False
    })
    
    print(f"✅ Reset enrollment status for {person_data.get('name', 'Unknown')}")
    print(f"   You can now re-enroll this person")
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reset speaker enrollment status")
    parser.add_argument("--person-id", required=True, help="Person ID")
    parser.add_argument("--uid", required=True, help="User ID")
    
    args = parser.parse_args()
    
    success = reset_enrollment(args.person_id, args.uid)
    sys.exit(0 if success else 1)

