"""
Database operations for speaker profile sharing.

Manages sharing of speaker voice profiles between users.
"""

import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from google.cloud import firestore
from google.cloud.firestore_v1 import FieldFilter

from ._client import db

speaker_shares_collection = 'speaker_shares'


def create_share(
    owner_uid: str,
    speaker_id: str,
    speaker_name: str,
    shared_with_uid: str
) -> str:
    """
    Create a speaker profile share.

    Args:
        owner_uid: User ID who owns the speaker profile
        speaker_id: Speaker ID to share
        speaker_name: Name of the speaker
        shared_with_uid: User ID to share with

    Returns:
        Share ID
    """
    share_id = str(uuid.uuid4())

    share_data = {
        'share_id': share_id,
        'owner_uid': owner_uid,
        'speaker_id': speaker_id,
        'speaker_name': speaker_name,
        'shared_with_uid': shared_with_uid,
        'created_at': datetime.now(timezone.utc),
        'revoked': False
    }

    db.collection(speaker_shares_collection).document(share_id).set(share_data)
    return share_id


def get_shared_speakers(uid: str) -> List[Dict[str, Any]]:
    """
    Get all speaker profiles shared with a user.

    Args:
        uid: User ID to get shared speakers for

    Returns:
        List of shared speaker profiles with owner_uid and speaker_id
    """
    shares_ref = db.collection(speaker_shares_collection)
    query = shares_ref.where(filter=FieldFilter('shared_with_uid', '==', uid)).where(
        filter=FieldFilter('revoked', '==', False)
    )

    shared_speakers = []
    for doc in query.stream():
        share_data = doc.to_dict()
        shared_speakers.append({
            'share_id': share_data.get('share_id'),
            'owner_uid': share_data.get('owner_uid'),
            'speaker_id': share_data.get('speaker_id'),
            'speaker_name': share_data.get('speaker_name'),
            'created_at': share_data.get('created_at')
        })

    return shared_speakers


def revoke_share(owner_uid: str, share_id: str) -> bool:
    """
    Revoke a speaker profile share.

    Args:
        owner_uid: User ID who owns the speaker profile
        share_id: Share ID to revoke

    Returns:
        True if revoked, False if not found or not owned
    """
    share_ref = db.collection(speaker_shares_collection).document(share_id)
    share_doc = share_ref.get()

    if not share_doc.exists:
        return False

    share_data = share_doc.to_dict()
    if share_data.get('owner_uid') != owner_uid:
        return False

    share_ref.update({'revoked': True, 'revoked_at': datetime.now(timezone.utc)})
    return True


def list_shares_by_owner(owner_uid: str) -> List[Dict[str, Any]]:
    """
    List all shares created by a user.

    Args:
        owner_uid: User ID who owns the speaker profiles

    Returns:
        List of shares with share_id, speaker_id, shared_with_uid, etc.
    """
    shares_ref = db.collection(speaker_shares_collection)
    query = shares_ref.where(filter=FieldFilter('owner_uid', '==', owner_uid))

    shares = []
    for doc in query.stream():
        share_data = doc.to_dict()
        shares.append({
            'share_id': share_data.get('share_id'),
            'speaker_id': share_data.get('speaker_id'),
            'speaker_name': share_data.get('speaker_name'),
            'shared_with_uid': share_data.get('shared_with_uid'),
            'created_at': share_data.get('created_at'),
            'revoked': share_data.get('revoked', False)
        })

    return shares


def get_share_by_speaker(owner_uid: str, speaker_id: str, shared_with_uid: str) -> Optional[Dict[str, Any]]:
    """
    Get a specific share by owner, speaker, and shared_with user.

    Args:
        owner_uid: User ID who owns the speaker profile
        speaker_id: Speaker ID
        shared_with_uid: User ID who the speaker is shared with

    Returns:
        Share data if found, None otherwise
    """
    shares_ref = db.collection(speaker_shares_collection)
    query = (shares_ref
             .where(filter=FieldFilter('owner_uid', '==', owner_uid))
             .where(filter=FieldFilter('speaker_id', '==', speaker_id))
             .where(filter=FieldFilter('shared_with_uid', '==', shared_with_uid))
             .where(filter=FieldFilter('revoked', '==', False)))

    for doc in query.stream():
        return doc.to_dict()

    return None
