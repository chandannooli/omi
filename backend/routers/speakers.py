"""
Speaker enrollment and management endpoints.

Provides API endpoints for enrolling speakers and managing speaker profiles
using voice embeddings for identification across conversations.
"""

import os
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, UploadFile, Depends, HTTPException, File, Form
from pydantic import BaseModel

from utils.other import endpoints as auth
from utils.speaker_identification import get_speaker_service
from database import conversations as conversation_db
from database import speaker_shares as speaker_shares_db
from database import users as user_db
from database._client import db
from utils.other.storage import get_conversation_recording_if_exists

logger = logging.getLogger(__name__)

router = APIRouter()


# ==================================================================================
# Response Models
# ==================================================================================


class EnrollSpeakerResponse(BaseModel):
    """Response model for speaker enrollment."""
    speaker_id: str
    speaker_name: str
    user_id: str
    message: str


class SpeakerIdentificationResponse(BaseModel):
    """Response model for speaker identification."""
    speaker_id: Optional[str]
    speaker_name: Optional[str]
    similarity_score: Optional[float]
    identified: bool


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None


class LabelSpeakerRequest(BaseModel):
    """Request model for labeling a speaker in a conversation."""
    speaker_id: int
    speaker_name: str
    learn_voice: bool = True


class LabelSpeakerResponse(BaseModel):
    """Response model for speaker labeling."""
    conversation_id: str
    speaker_id: int
    speaker_name: str
    segments_updated: int
    enrolled_speaker_id: Optional[str] = None
    message: str


class ShareSpeakerRequest(BaseModel):
    """Request model for sharing a speaker profile."""
    speaker_id: str
    speaker_name: str
    shared_with_uid: str


class ShareSpeakerResponse(BaseModel):
    """Response model for speaker profile sharing."""
    share_id: str
    speaker_id: str
    speaker_name: str
    shared_with_uid: str
    message: str


class SharedSpeaker(BaseModel):
    """Model for a shared speaker profile."""
    share_id: str
    owner_uid: str
    speaker_id: str
    speaker_name: str


class ShareListItem(BaseModel):
    """Model for a share list item."""
    share_id: str
    speaker_id: str
    speaker_name: str
    shared_with_uid: str
    revoked: bool


class EnrollPersonResponse(BaseModel):
    """Response model for person-linked speaker enrollment."""
    success: bool
    person_id: str
    speaker_id: str
    name: str
    is_new_person: bool
    message: str


class UnenrollSpeakerResponse(BaseModel):
    """Response model for speaker unenrollment."""
    success: bool
    person_id: str
    speaker_id: str
    message: str


# ==================================================================================
# Helper Functions
# ==================================================================================


def validate_audio_file(file: UploadFile) -> bytes:
    """
    Validate and read audio file.

    Args:
        file: Uploaded audio file

    Returns:
        Audio data as bytes

    Raises:
        HTTPException: If file is invalid or too small
    """
    allowed_types = ['audio/wav', 'audio/mpeg', 'audio/mp3', 'audio/x-wav', 'audio/wave']

    if file.content_type and file.content_type not in allowed_types:
        # Also check file extension as fallback
        filename = file.filename or ""
        if not any(filename.lower().endswith(ext) for ext in ['.wav', '.mp3', '.mpeg']):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid audio type: {file.content_type}. Supported: WAV, MP3"
            )

    # Read audio data
    file.file.seek(0)  # Reset file pointer
    audio_data = file.file.read()

    if len(audio_data) < 1000:  # Minimum ~1KB
        raise HTTPException(
            status_code=400,
            detail="Audio file too small. Please provide at least 3 seconds of clear speech."
        )

    return audio_data


# ==================================================================================
# Speaker Enrollment Endpoints
# ==================================================================================


@router.post('/v1/speakers/enroll', response_model=EnrollSpeakerResponse, tags=['speakers'])
async def enroll_speaker(
    speaker_name: str = Form(..., description="Name of the speaker to enroll"),
    file: UploadFile = File(..., description="Audio file containing speaker's voice (WAV format)"),
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Enroll a new speaker for voice identification.

    This endpoint accepts an audio sample of a speaker and stores their voice embedding
    for future identification. The audio should be:
    - WAV format
    - At least 3 seconds long
    - Clear speech sample
    - 16kHz sample rate (recommended)

    Args:
        speaker_name: Name to associate with this speaker
        file: Audio file (WAV format)
        uid: User ID (automatically extracted from authentication)

    Returns:
        EnrollSpeakerResponse with speaker_id and confirmation message

    Raises:
        HTTPException: If speaker identification is disabled, audio is invalid,
                      or enrollment fails
    """
    speaker_service = get_speaker_service()

    # Check if service is enabled
    if not speaker_service.enabled:
        raise HTTPException(
            status_code=503,
            detail="Speaker identification service is not enabled. "
                   "Please set ENABLE_SPEAKER_IDENTIFICATION=true in environment variables."
        )

    try:
        # Validate file type
        filename = file.filename or ""
        if not filename.endswith('.wav'):
            raise HTTPException(
                status_code=400,
                detail="Invalid file format. Only WAV files are supported."
            )

        # Read audio data
        audio_data = await file.read()

        if len(audio_data) == 0:
            raise HTTPException(status_code=400, detail="Audio file is empty")

        # Validate audio duration (at least 3 seconds recommended)
        # This is a basic check - the service will do more thorough validation
        if len(audio_data) < 48000:  # Rough estimate for 3 seconds at 16kHz mono
            logger.warning(f"Audio sample may be too short for user {uid}")

        # Enroll the speaker
        speaker_id = speaker_service.enroll_speaker(
            user_id=uid,
            speaker_name=speaker_name,
            audio_data=audio_data
        )

        if speaker_id is None:
            raise HTTPException(
                status_code=500,
                detail="Failed to enroll speaker. Please check audio quality and try again."
            )

        logger.info(f"Successfully enrolled speaker '{speaker_name}' ({speaker_id}) for user {uid}")

        return EnrollSpeakerResponse(
            speaker_id=speaker_id,
            speaker_name=speaker_name,
            user_id=uid,
            message=f"Successfully enrolled speaker '{speaker_name}'"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error enrolling speaker: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error during speaker enrollment: {str(e)}"
        )


@router.post('/v1/speakers/enroll-person', response_model=EnrollPersonResponse, status_code=201, tags=['speakers'])
async def enroll_person_speaker(
    name: str = Form(..., description="Name of the person/speaker"),
    audio_file: UploadFile = File(..., description="Audio file containing speaker's voice (WAV/MP3)"),
    person_id: Optional[str] = Form(None, description="Optional: Link to existing person ID"),
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Enroll speaker voice and link to Firestore person.

    This endpoint creates or links a voice profile to a person record:
    1. If person_id provided: Links voice to that person
    2. If no person_id: Creates new person or finds existing by name
    3. Enrolls voice in Pinecone with person_id
    4. Updates person record with speaker_id

    Flow:
    - Validates audio file format and size
    - Checks for existing enrollment conflicts
    - Enrolls voice profile in Pinecone
    - Links to person in Firestore
    - Returns both person_id and speaker_id

    Args:
        name: Name of the speaker/person
        audio_file: Audio file (WAV/MP3 format, 3+ seconds recommended)
        person_id: Optional existing person ID to link to
        uid: User ID (automatically extracted from authentication)

    Returns:
        EnrollPersonResponse with person_id, speaker_id, and success confirmation

    Raises:
        HTTPException:
            - 400: Invalid audio format or missing name
            - 404: person_id provided but not found
            - 409: Person already has enrolled voice profile
            - 503: Speaker identification service disabled
            - 500: Enrollment failed
    """
    speaker_service = get_speaker_service()

    # Check if service is enabled
    if not speaker_service.enabled:
        raise HTTPException(
            status_code=503,
            detail="Speaker identification service is not enabled. "
                   "Please set ENABLE_SPEAKER_IDENTIFICATION=true in environment variables."
        )

    try:
        # Validate audio file
        audio_data = validate_audio_file(audio_file)

        person = None
        is_new_person = False

        # Step 1: Handle person record
        if person_id:
            # Person ID provided - verify it exists
            person = user_db.get_person(uid, person_id)
            if not person:
                raise HTTPException(
                    status_code=404,
                    detail=f"Person with ID '{person_id}' not found"
                )

            # Check if already enrolled - allow re-enrollment if person_id explicitly provided
            if person.get('speaker_enrolled'):
                # If person_id was explicitly provided, allow re-enrollment (overwrite)
                logger.info(f"Person '{person.get('name')}' already enrolled. Re-enrolling with new embeddings...")
                # Delete old speaker from Pinecone if exists
                old_speaker_id = person.get('speaker_id')
                if old_speaker_id:
                    try:
                        speaker_service.delete_speaker(uid, old_speaker_id)
                        logger.info(f"Deleted old speaker profile {old_speaker_id}")
                    except Exception as e:
                        logger.warning(f"Could not delete old speaker profile: {e}")
                # Continue to re-enroll
        else:
            # No person_id provided - check if person with name exists
            person = user_db.get_person_by_name(uid, name)

            if person:
                # Person exists
                person_id = person['id']

                # Check if already enrolled
                if person.get('speaker_enrolled'):
                    raise HTTPException(
                        status_code=409,
                        detail=f"Person '{name}' already has an enrolled voice profile. "
                               f"Use person_id '{person_id}' or unenroll first."
                    )
            else:
                # Create new person
                person_id = str(uuid.uuid4())
                person_data = {
                    'id': person_id,
                    'name': name
                }
                person = user_db.create_person(uid, person_data)
                is_new_person = True
                logger.info(f"Created new person '{name}' ({person_id}) for user {uid}")

        # Ensure person_id is set (should always be true by this point)
        if not person_id:
            raise HTTPException(
                status_code=500,
                detail="Internal error: person_id not set"
            )

        # Step 2: Enroll voice in Pinecone
        speaker_id = speaker_service.enroll_speaker(
            user_id=uid,
            speaker_name=name,
            audio_data=audio_data,
            person_id=person_id,
            enrollment_method='manual'
        )

        if not speaker_id:
            # Check backend logs for the actual error
            logger.error("Speaker enrollment returned None - check logs for details")
            raise HTTPException(
                status_code=500,
                detail="Failed to enroll voice profile. Check backend logs for details. Common issues: PINECONE_API_KEY missing, audio format issues, or embedding extraction failed."
            )

        logger.info(f"Successfully enrolled speaker '{name}' ({speaker_id}) for user {uid}")

        # Step 3: Update person with speaker_id
        success = user_db.update_person_speaker_profile(
            uid=uid,
            person_id=person_id,
            speaker_id=speaker_id,
            enrollment_method='manual'
        )

        if not success:
            # Rollback: Try to delete the speaker from Pinecone
            logger.error(f"Failed to update person {person_id} with speaker_id. Attempting rollback.")
            try:
                speaker_service.delete_speaker(uid, speaker_id)
                logger.info(f"Rolled back speaker enrollment {speaker_id}")
            except Exception as rollback_error:
                logger.error(f"Rollback failed: {rollback_error}. Orphaned speaker_id: {speaker_id}")

            raise HTTPException(
                status_code=500,
                detail=f"Failed to link voice profile to person. speaker_id {speaker_id} may need cleanup."
            )

        logger.info(f"Successfully linked speaker {speaker_id} to person {person_id}")

        return EnrollPersonResponse(
            success=True,
            person_id=person_id,
            speaker_id=speaker_id,
            name=name,
            is_new_person=is_new_person,
            message=f"Voice profile created and linked to {'new' if is_new_person else 'existing'} person '{name}'"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error enrolling person-speaker: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error during person-speaker enrollment: {str(e)}"
        )


@router.post('/v1/speakers/identify', response_model=SpeakerIdentificationResponse, tags=['speakers'])
async def identify_speaker(
    file: UploadFile = File(..., description="Audio file to identify speaker from (WAV format)"),
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Identify a speaker from an audio sample.

    This endpoint accepts an audio sample and attempts to identify the speaker
    by comparing the voice embedding against enrolled speakers.

    Args:
        file: Audio file (WAV format)
        uid: User ID (automatically extracted from authentication)

    Returns:
        SpeakerIdentificationResponse with identified speaker info or Unknown status

    Raises:
        HTTPException: If speaker identification is disabled or identification fails
    """
    speaker_service = get_speaker_service()

    # Check if service is enabled
    if not speaker_service.enabled:
        raise HTTPException(
            status_code=503,
            detail="Speaker identification service is not enabled."
        )

    try:
        # Validate file type
        filename = file.filename or ""
        if not filename.endswith('.wav'):
            raise HTTPException(
                status_code=400,
                detail="Invalid file format. Only WAV files are supported."
            )

        # Read audio data
        audio_data = await file.read()

        if len(audio_data) == 0:
            raise HTTPException(status_code=400, detail="Audio file is empty")

        # Identify the speaker
        matches = speaker_service.identify_speaker(
            user_id=uid,
            audio_data=audio_data,
            top_k=1
        )

        if matches and len(matches) > 0:
            match = matches[0]
            return SpeakerIdentificationResponse(
                speaker_id=match['speaker_id'],
                speaker_name=match['speaker_name'],
                similarity_score=match['similarity_score'],
                identified=True
            )
        else:
            return SpeakerIdentificationResponse(
                speaker_id=None,
                speaker_name="Unknown",
                similarity_score=None,
                identified=False
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error identifying speaker: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error during speaker identification: {str(e)}"
        )


@router.delete('/v1/speakers/{speaker_id}', response_model=UnenrollSpeakerResponse, tags=['speakers'])
async def delete_speaker(
    speaker_id: str,
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Remove speaker voice profile while keeping person record.

    This endpoint:
    1. Deletes the voice embedding from Pinecone
    2. Updates the person record to remove speaker link
    3. Keeps the person record for future re-enrollment

    Use cases:
    - Remove voice profile but keep person in contacts
    - Re-enroll with better audio sample
    - Revoke voice access

    Args:
        speaker_id: ID of the speaker to delete
        uid: User ID (automatically extracted from authentication)

    Returns:
        UnenrollSpeakerResponse with person_id and speaker_id

    Raises:
        HTTPException:
            - 404: Speaker not found or person not found
            - 503: Speaker identification service disabled
            - 500: Deletion failed
    """
    speaker_service = get_speaker_service()

    if not speaker_service.enabled:
        raise HTTPException(
            status_code=503,
            detail="Speaker identification service is not enabled."
        )

    try:
        # Find the person associated with this speaker
        person = user_db.get_person_by_speaker_id(uid, speaker_id)

        if not person:
            logger.warning(f"Speaker {speaker_id} not linked to any person for user {uid}")
            # Still try to delete from Pinecone in case of orphaned record
            speaker_service.delete_speaker(uid, speaker_id)
            raise HTTPException(
                status_code=404,
                detail=f"Speaker {speaker_id} not found or not linked to a person"
            )

        person_id = person['id']
        person_name = person.get('name', 'Unknown')

        # Delete speaker from Pinecone
        success = speaker_service.delete_speaker(uid, speaker_id)

        if not success:
            raise HTTPException(
                status_code=500,
                detail="Failed to delete speaker from voice database"
            )

        logger.info(f"Deleted speaker {speaker_id} from Pinecone for user {uid}")

        # Update person record to remove speaker link
        person_ref = db.collection('users').document(uid).collection('people').document(person_id)
        person_ref.update({
            'speaker_id': None,
            'speaker_enrolled': False
            # Keep enrollment_method and enrollment_date for history
        })

        logger.info(f"Updated person {person_id} to remove speaker link")

        return UnenrollSpeakerResponse(
            success=True,
            person_id=person_id,
            speaker_id=speaker_id,
            message=f"Voice profile removed for '{person_name}'. Person record retained."
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting speaker: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.get('/v1/speakers/status', tags=['speakers'])
async def get_speaker_identification_status(uid: str = Depends(auth.get_current_user_uid)):
    """
    Get the status of the speaker identification service.

    Returns:
        Service status information
    """
    speaker_service = get_speaker_service()

    return {
        'enabled': speaker_service.enabled,
        'threshold': speaker_service.similarity_threshold if speaker_service.enabled else None,
        'user_id': uid
    }


@router.post('/v1/conversations/{conversation_id}/label-speaker', response_model=LabelSpeakerResponse, tags=['speakers'])
async def label_speaker_in_conversation(
    conversation_id: str,
    request: LabelSpeakerRequest,
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Label a speaker in a conversation and optionally auto-learn their voice.

    When a user manually labels a speaker (e.g., "SPEAKER_00" -> "Alice"), this endpoint:
    1. Updates all segments with that speaker_id to show the new speaker_name
    2. Optionally auto-enrolls the speaker using voice embeddings from 3-5 segments

    Args:
        conversation_id: ID of the conversation to update
        request: LabelSpeakerRequest with speaker_id, speaker_name, and learn_voice flag
        uid: User ID (automatically extracted from authentication)

    Returns:
        LabelSpeakerResponse with update summary

    Raises:
        HTTPException: If conversation not found, audio missing, or update fails
    """
    speaker_service = get_speaker_service()

    # Check if service is enabled (only needed if learn_voice is True)
    if request.learn_voice and not speaker_service.enabled:
        raise HTTPException(
            status_code=503,
            detail="Speaker identification service is not enabled. "
                   "Cannot auto-learn voice. Set learn_voice=false to only update labels."
        )

    try:
        # Get the conversation
        conversation = conversation_db.get_conversation(uid, conversation_id)
        if not conversation:
            raise HTTPException(
                status_code=404,
                detail=f"Conversation {conversation_id} not found"
            )

        # Get transcript segments
        segments = conversation.get('transcript_segments', [])
        if not segments:
            raise HTTPException(
                status_code=400,
                detail="Conversation has no transcript segments"
            )

        # Filter segments for this speaker
        speaker_segments = [s for s in segments if s.get('speaker_id') == request.speaker_id]
        if not speaker_segments:
            raise HTTPException(
                status_code=400,
                detail=f"No segments found for speaker_id {request.speaker_id}"
            )

        logger.info(f"Found {len(speaker_segments)} segments for speaker_id {request.speaker_id}")

        enrolled_speaker_id = None

        # Auto-learn voice if requested
        if request.learn_voice:
            # Get conversation audio file
            audio_file_path = get_conversation_recording_if_exists(uid, conversation_id)
            if not audio_file_path:
                raise HTTPException(
                    status_code=404,
                    detail=f"Audio file not found for conversation {conversation_id}. "
                           "Cannot auto-learn voice. Set learn_voice=false to only update labels."
                )

            # Auto-learn from segments
            enrolled_speaker_id = speaker_service.auto_learn_from_segments(
                user_id=uid,
                speaker_name=request.speaker_name,
                audio_file_path=audio_file_path,
                segments=speaker_segments
            )

            if not enrolled_speaker_id:
                logger.warning(f"Failed to auto-learn speaker {request.speaker_name}, "
                             "but will still update segment labels")

            # Clean up temporary audio file
            if audio_file_path and os.path.exists(audio_file_path):
                try:
                    os.remove(audio_file_path)
                except Exception as e:
                    logger.error(f"Failed to remove temp file {audio_file_path}: {e}")

        # Update all segments with the new speaker_name
        segments_updated = 0
        for segment in segments:
            if segment.get('speaker_id') == request.speaker_id:
                segment['speaker_name'] = request.speaker_name
                if enrolled_speaker_id:
                    segment['person_id'] = enrolled_speaker_id
                segments_updated += 1

        # Save updated segments back to database
        conversation_db.update_conversation_segments(
            uid=uid,
            conversation_id=conversation_id,
            segments=segments
        )

        logger.info(f"Updated {segments_updated} segments for speaker {request.speaker_name} "
                   f"in conversation {conversation_id}")

        message = f"Successfully labeled {segments_updated} segments as '{request.speaker_name}'"
        if enrolled_speaker_id:
            message += f" and enrolled voice profile ({enrolled_speaker_id})"

        return LabelSpeakerResponse(
            conversation_id=conversation_id,
            speaker_id=request.speaker_id,
            speaker_name=request.speaker_name,
            segments_updated=segments_updated,
            enrolled_speaker_id=enrolled_speaker_id,
            message=message
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error labeling speaker in conversation: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


# ==================================================================================
# Speaker Profile Sharing Endpoints
# ==================================================================================


@router.post('/v1/speakers/share', response_model=ShareSpeakerResponse, tags=['speakers'])
async def share_speaker_profile(
    request: ShareSpeakerRequest,
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Share a speaker profile with another user.

    This allows User A to share their enrolled speaker profile with User B,
    so User B can identify User A's speakers in their conversations.

    Args:
        request: ShareSpeakerRequest with speaker_id, speaker_name, shared_with_uid
        uid: User ID (automatically extracted from authentication)

    Returns:
        ShareSpeakerResponse with share_id and confirmation

    Raises:
        HTTPException: If share creation fails or already exists
    """
    try:
        # Check if share already exists
        existing_share = speaker_shares_db.get_share_by_speaker(
            owner_uid=uid,
            speaker_id=request.speaker_id,
            shared_with_uid=request.shared_with_uid
        )

        if existing_share:
            raise HTTPException(
                status_code=400,
                detail=f"Speaker {request.speaker_id} is already shared with user {request.shared_with_uid}"
            )

        # Create the share
        share_id = speaker_shares_db.create_share(
            owner_uid=uid,
            speaker_id=request.speaker_id,
            speaker_name=request.speaker_name,
            shared_with_uid=request.shared_with_uid
        )

        logger.info(f"User {uid} shared speaker {request.speaker_id} with user {request.shared_with_uid}")

        return ShareSpeakerResponse(
            share_id=share_id,
            speaker_id=request.speaker_id,
            speaker_name=request.speaker_name,
            shared_with_uid=request.shared_with_uid,
            message=f"Successfully shared speaker '{request.speaker_name}' with user {request.shared_with_uid}"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sharing speaker profile: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.get('/v1/speakers/shared', response_model=list[SharedSpeaker], tags=['speakers'])
async def get_shared_speakers(uid: str = Depends(auth.get_current_user_uid)):
    """
    Get all speaker profiles shared with the current user.

    Returns:
        List of shared speaker profiles
    """
    try:
        shared_speakers = speaker_shares_db.get_shared_speakers(uid)

        return [
            SharedSpeaker(
                share_id=s['share_id'],
                owner_uid=s['owner_uid'],
                speaker_id=s['speaker_id'],
                speaker_name=s['speaker_name']
            )
            for s in shared_speakers
        ]

    except Exception as e:
        logger.error(f"Error getting shared speakers: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.delete('/v1/speakers/share/{share_id}', tags=['speakers'])
async def revoke_speaker_share(
    share_id: str,
    uid: str = Depends(auth.get_current_user_uid)
):
    """
    Revoke a speaker profile share.

    Args:
        share_id: Share ID to revoke
        uid: User ID (automatically extracted from authentication)

    Returns:
        Success message

    Raises:
        HTTPException: If share not found or not owned by user
    """
    try:
        success = speaker_shares_db.revoke_share(uid, share_id)

        if not success:
            raise HTTPException(
                status_code=404,
                detail=f"Share {share_id} not found or not owned by user"
            )

        logger.info(f"User {uid} revoked share {share_id}")

        return {"message": f"Successfully revoked share {share_id}"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error revoking share: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.get('/v1/speakers/shares', response_model=list[ShareListItem], tags=['speakers'])
async def list_my_shares(uid: str = Depends(auth.get_current_user_uid)):
    """
    List all shares created by the current user.

    Returns:
        List of shares with details
    """
    try:
        shares = speaker_shares_db.list_shares_by_owner(uid)

        return [
            ShareListItem(
                share_id=s['share_id'],
                speaker_id=s['speaker_id'],
                speaker_name=s['speaker_name'],
                shared_with_uid=s['shared_with_uid'],
                revoked=s['revoked']
            )
            for s in shares
        ]

    except Exception as e:
        logger.error(f"Error listing shares: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )
