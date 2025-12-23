"""
Auto-learn speaker voices from conversation segments

This module handles the automatic enrollment of speaker voice profiles
when names are detected in conversation text (e.g., "My name is Rupak").
"""

import logging
from typing import Optional, Tuple
from datetime import datetime, timezone
import uuid
import threading

from utils.speaker_identification import get_speaker_service
import database.users as user_db

logger = logging.getLogger(__name__)

# Prevent concurrent enrollments for same person
_enrollment_locks: dict = {}
_locks_lock = threading.Lock()


def _get_enrollment_lock(uid: str, name: str) -> threading.Lock:
    """Get or create a lock for enrolling a specific person"""
    key = f"{uid}:{name.lower()}"
    with _locks_lock:
        if key not in _enrollment_locks:
            _enrollment_locks[key] = threading.Lock()
        return _enrollment_locks[key]


class AutoLearnResult:
    """Result of auto-learning attempt"""
    def __init__(
        self,
        success: bool,
        person_id: Optional[str] = None,
        speaker_id: Optional[str] = None,
        is_new_person: bool = False,
        error: Optional[str] = None
    ):
        self.success = success
        self.person_id = person_id
        self.speaker_id = speaker_id
        self.is_new_person = is_new_person
        self.error = error


def auto_learn_from_segment(
    uid: str,
    detected_name: str,
    audio_data: bytes,
    conversation_id: Optional[str] = None,
    segment_start: Optional[float] = None,
    segment_end: Optional[float] = None
) -> AutoLearnResult:
    """
    Auto-learn a speaker's voice from a conversation segment
    
    This is called when text detection finds "My name is X" pattern.
    
    Args:
        uid: User ID
        detected_name: Name extracted from text (e.g., "Rupak")
        audio_data: Audio bytes for this segment (WAV format)
        conversation_id: Optional conversation ID for tracking
        segment_start: Optional segment start time (seconds)
        segment_end: Optional segment end time (seconds)
    
    Returns:
        AutoLearnResult with person_id and speaker_id if successful
    
    Flow:
        1. Check if person exists in Firestore
        2. If person exists AND speaker_enrolled=True, skip (already enrolled)
        3. If person exists but not enrolled, use existing person_id
        4. If person doesn't exist, create new person
        5. Enroll voice in Pinecone with person_id
        6. Update Firestore person with speaker_id
    """
    
    # Use lock to prevent concurrent enrollments for same person
    lock = _get_enrollment_lock(uid, detected_name)

    # Block and wait for any in-progress enrollment to complete (max 10 seconds)
    acquired = lock.acquire(blocking=True, timeout=10)
    if not acquired:
        logger.warning(f"Timeout waiting for enrollment lock for {detected_name}, skipping")
        return AutoLearnResult(
            success=False,
            error="Enrollment lock timeout"
        )

    try:
        logger.info(f"Auto-learning speaker: {detected_name} for user {uid}")

        # 1. Check for existing person (AFTER acquiring lock to avoid race conditions)
        person = user_db.get_person_by_name(uid, detected_name)
        is_new_person = False

        if person:
            person_id = person['id']

            # Already enrolled - skip
            if person.get('speaker_enrolled', False):
                logger.info(f"Person {detected_name} already enrolled, skipping auto-learn")
                return AutoLearnResult(
                    success=True,
                    person_id=person_id,
                    speaker_id=person.get('speaker_id'),
                    is_new_person=False,
                    error="Already enrolled"
                )
        else:
            # Double-check before creating (race condition protection)
            # Another thread might have created it between lock acquisition and this check
            person = user_db.get_person_by_name(uid, detected_name)
            if person:
                logger.info(f"Person {detected_name} was created by another thread, using existing")
                person_id = person['id']
                is_new_person = False
            else:
                # Create new person
                person_id = str(uuid.uuid4())
                user_db.create_person(uid, {
                    'id': person_id,
                    'name': detected_name,
                    'speaker_enrolled': False,
                    'created_at': datetime.now(timezone.utc)
                })
                is_new_person = True
                logger.info(f"Created new person: {detected_name} ({person_id})")
        
        # 2. Validate audio
        if not audio_data or len(audio_data) < 1000:
            return AutoLearnResult(
                success=False,
                person_id=person_id,
                error="Audio segment too short for enrollment"
            )
        
        # 3. Get speaker service and enroll voice in Pinecone
        speaker_service = get_speaker_service()
        if not speaker_service.enabled:
            return AutoLearnResult(
                success=False,
                person_id=person_id,
                error="Speaker identification service is not enabled"
            )
        
        speaker_id = speaker_service.enroll_speaker(
            user_id=uid,
            speaker_name=detected_name,
            audio_data=audio_data,
            person_id=person_id,
            enrollment_method='auto_text'
        )
        
        if not speaker_id:
            return AutoLearnResult(
                success=False,
                person_id=person_id,
                error="Failed to generate voice embedding"
            )
        
        # 4. Update Firestore with speaker link
        user_db.update_person_speaker_profile(
            uid=uid,
            person_id=person_id,
            speaker_id=speaker_id,
            enrollment_method='auto_text'
        )
        
        logger.info(f"✅ Auto-enrolled {detected_name}: person={person_id}, speaker={speaker_id}")
        
        return AutoLearnResult(
            success=True,
            person_id=person_id,
            speaker_id=speaker_id,
            is_new_person=is_new_person
        )
        
    except Exception as e:
        logger.error(f"Auto-learn failed for {detected_name}: {e}", exc_info=True)
        return AutoLearnResult(
            success=False,
            error=str(e)
        )
    finally:
        lock.release()


def should_auto_learn(
    uid: str,
    detected_name: str,
    audio_duration_seconds: float,
    min_duration: float = 2.0
) -> Tuple[bool, Optional[str]]:
    """
    Decide if we should auto-learn this speaker

    Args:
        uid: User ID
        detected_name: Detected speaker name
        audio_duration_seconds: Length of audio segment
        min_duration: Minimum seconds needed for good embedding

    Returns:
        (should_learn: bool, reason: str or None)
    """

    # Check audio duration
    if audio_duration_seconds < min_duration:
        return False, f"Audio too short ({audio_duration_seconds:.1f}s < {min_duration}s)"

    # Check if already enrolled
    # Note: This is a quick pre-check; the main enrollment function does a more thorough check with locking
    person = user_db.get_person_by_name(uid, detected_name)
    if person and person.get('speaker_enrolled'):
        return False, "Already enrolled"

    return True, None

