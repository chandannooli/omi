import re
import os
import io
import logging
from typing import Optional, Dict, List, Any
from datetime import datetime, timezone
import numpy as np
import torch
from pyannote.audio import Model, Inference
from pinecone import Pinecone, ServerlessSpec
from pydub import AudioSegment

logger = logging.getLogger(__name__)

# Language-specific patterns for speaker identification from text
# Each pattern should have a capture group for the name.
# The name is expected to be the last capture group.
SPEAKER_IDENTIFICATION_PATTERNS = {
    'bg': [  # Bulgarian
        r"\b(Аз съм|аз съм|Казвам се|казвам се|Името ми е|името ми е)\s+([А-Я][а-я]*)\b",
    ],
    'ca': [  # Catalan
        r"\b(Sóc|sóc|Em dic|em dic|El meu nom és|el meu nom és)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'zh': [  # Chinese
        r"(我是|我叫|我的名字是)\s*([\u4e00-\u9fa5]+)",
    ],
    'cs': [  # Czech
        r"\b(Jsem|jsem|Jmenuji se|jmenuji se)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'da': [  # Danish
        r"\b(Jeg er|jeg er|Jeg hedder|jeg hedder|Mit navn er|mit navn er)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'de': [  # German
        r"\b(ich bin|Ich bin|ich heiße|Ich heiße|mein Name ist|Mein Name ist)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'el': [  # Greek
        r"\b(Είμαι|είμαι|Με λένε|με λένε|Το όνομά μου είναι|το όνομά μου είναι)\s+([\u0370-\u03ff\u1f00-\u1fff]+)\b",
    ],
    'en': [  # English
        r"\b(I am|I'm|i am|i'm|My name is|my name is)\s+([A-Z][a-zA-Z]*)\b",
        r"\b([A-Z][a-zA-Z]*)\s+is my name\b",
    ],
    'es': [  # Spanish
        r"\b(soy|Soy|me llamo|Me llamo|mi nombre es|Mi nombre es)\s+([A-Z][a-zA-Z]*)\b",
        r"\b([A-Z][a-zA-Z]*)\s+es mi nombre\b",
    ],
    'et': [  # Estonian
        r"\b(Ma olen|ma olen|Minu nimi on|minu nimi on)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'fi': [  # Finnish
        r"\b(Olen|olen|Minun nimeni on|minun nimeni on)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'fr': [  # French
        r"\b(je suis|Je suis|je m'appelle|Je m'appelle|mon nom est|Mon nom est)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'hi': [  # Hindi
        r"(मैं हूँ|मेरा नाम है)\s+([\u0900-\u097F]+)",
    ],
    'hu': [  # Hungarian
        r"\b(Én vagyok|én vagyok|A nevem|a nevem)\s+([A-Z][a-zA-Z]*)\b",
        r"\b([A-Z][a-zA-Z]*)\s+vagyok\b",
    ],
    'id': [  # Indonesian
        r"\b(Saya|saya|Nama saya|nama saya)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'it': [  # Italian
        r"\b(Sono|sono|Mi chiamo|mi chiamo|Il mio nome è|il mio nome è)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'ja': [  # Japanese
        r"(私は|わたしは|私の名前は|わたしのなまえは)\s*([\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF]+)",
    ],
    'ko': [  # Korean
        r"(저는|제 이름은)\s*([\uac00-\ud7a3]+)",
    ],
    'lt': [  # Lithuanian
        r"\b(Aš esu|aš esu|Mano vardas yra|mano vardas yra)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'lv': [  # Latvian
        r"\b(Es esmu|es esmu|Mans vārds ir|mans vārds ir)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'ms': [  # Malay
        r"\b(Saya|saya|Nama saya|nama saya)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'nl': [  # Dutch / Flemish
        r"\b(Ik ben|ik ben|Mijn naam is|mijn naam is|Ik heet|ik heet)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'no': [  # Norwegian
        r"\b(Jeg er|jeg er|Jeg heter|jeg heter|Navnet mitt er|navnet mitt er)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'pl': [  # Polish
        r"\b(Jestem|jestem|Nazywam się|nazywam się|Mam na imię|mam na imię)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'pt': [  # Portuguese
        r"\b(Eu sou|eu sou|Chamo-me|chamo-me|O meu nome é|o meu nome é)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'ro': [  # Romanian
        r"\b(Sunt|sunt|Mă numesc|mă numesc|Numele meu este|numele meu este)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'ru': [  # Russian
        r"\b(Я|я|Меня зовут|меня зовут|Моё имя|моё имя)\s+([А-Я][а-я]*)\b",
    ],
    'sk': [  # Slovak
        r"\b(Som|som|Volám sa|volám sa)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'sv': [  # Swedish
        r"\b(Jag är|jag är|Jag heter|jag heter|Mitt namn är|mitt namn är)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'th': [  # Thai
        r"(ผมชื่อ|ฉันชื่อ|ผมคือ|ฉันคือ)\s*([\u0e00-\u0e7f]+)",
    ],
    'tr': [  # Turkish
        r"\b(Benim adım|benim adım)\s+([A-Z][a-zA-Z]*)\b",
    ],
    'uk': [  # Ukrainian
        r"\b(Я|я|Мене звати|мене звати|Моє ім'я|моє ім'я)\s+([А-ЯІЇЄҐ][а-яіїєґ]*)\b",
    ],
    'vi': [  # Vietnamese
        r"\b(Tôi là|tôi là|Tên tôi là|tên tôi là)\s+([A-Z][a-zA-Z]*)\b",
    ],
}

# Check all (multi lang)
patterns_to_check = []
for lang_patterns in SPEAKER_IDENTIFICATION_PATTERNS.values():
    patterns_to_check.extend(lang_patterns)


def detect_speaker_from_text(text: str) -> Optional[str]:
    for pattern in patterns_to_check:
        match = re.search(pattern, text)
        if match:
            name = match.groups()[-1]
            if name and len(name) >= 2:
                return name.capitalize()
    return None


# ==================================================================================
# Speaker Identification Service using Pyannote embeddings and Pinecone
# ==================================================================================


class SpeakerIdentificationService:
    """
    Service for speaker enrollment and identification using voice embeddings.

    Uses Pyannote.audio for extracting speaker embeddings and Pinecone for
    vector similarity search to identify speakers across conversations.
    """

    def __init__(self):
        """Initialize the speaker identification service."""
        self.enabled = os.getenv('ENABLE_SPEAKER_IDENTIFICATION', 'false').lower() == 'true'
        self.pinecone_api_key = os.getenv('PINECONE_API_KEY')
        self.pinecone_environment = os.getenv('PINECONE_ENVIRONMENT', 'us-east-1')
        self.index_name = 'speaker-embeddings'
        self.embedding_dim = 512
        self.similarity_threshold = float(os.getenv('SPEAKER_SIMILARITY_THRESHOLD', '0.85'))

        self._model = None
        self._inference = None
        self._pinecone_client = None
        self._index = None

        if self.enabled:
            try:
                self._initialize()
            except Exception as e:
                logger.error(f"Failed to initialize speaker identification service: {e}")
                self.enabled = False

    def _initialize(self):
        """Initialize Pyannote model and Pinecone client."""
        # Initialize Pyannote model for speaker embeddings
        logger.info("Initializing Pyannote speaker embedding model...")
        self._model = Model.from_pretrained(
            "pyannote/embedding",
            use_auth_token=os.getenv('HUGGINGFACE_TOKEN')
        )
        self._inference = Inference(self._model, window="whole")

        # Move to GPU if available
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self._inference.to(device)
        logger.info(f"Pyannote model loaded on {device}")

        # Initialize Pinecone
        if not self.pinecone_api_key:
            raise ValueError("PINECONE_API_KEY environment variable is required")

        logger.info("Initializing Pinecone client...")
        self._pinecone_client = Pinecone(api_key=self.pinecone_api_key)

        # Create index if it doesn't exist
        existing_indexes = [idx.name for idx in self._pinecone_client.list_indexes()]
        if self.index_name not in existing_indexes:
            logger.info(f"Creating Pinecone index: {self.index_name}")
            self._pinecone_client.create_index(
                name=self.index_name,
                dimension=self.embedding_dim,
                metric='cosine',
                spec=ServerlessSpec(
                    cloud='aws',
                    region=self.pinecone_environment
                )
            )

        self._index = self._pinecone_client.Index(self.index_name)
        logger.info("Speaker identification service initialized successfully")

    def extract_embedding(self, audio_data: bytes, sample_rate: int = 16000) -> Optional[np.ndarray]:
        """
        Extract speaker embedding from audio data.

        Args:
            audio_data: Raw audio bytes (WAV format)
            sample_rate: Audio sample rate in Hz

        Returns:
            numpy array of shape (512,) containing the speaker embedding,
            or None if extraction fails
        """
        if not self.enabled or self._inference is None:
            return None

        try:
            # Convert bytes to AudioSegment
            audio = AudioSegment.from_file(io.BytesIO(audio_data), format="wav")

            # Ensure correct sample rate
            if audio.frame_rate != sample_rate:
                audio = audio.set_frame_rate(sample_rate)

            # Convert to mono if stereo
            if audio.channels > 1:
                audio = audio.set_channels(1)

            # Convert to numpy array (float32, normalized to [-1, 1])
            samples = np.array(audio.get_array_of_samples(), dtype=np.float32)
            samples = samples / (2 ** (8 * audio.sample_width - 1))

            # Extract embedding
            with torch.no_grad():
                embedding = self._inference({'waveform': torch.from_numpy(samples).unsqueeze(0),
                                            'sample_rate': sample_rate})

            # Convert to numpy and normalize
            embedding_np = embedding.cpu().numpy().flatten()
            embedding_np = embedding_np / np.linalg.norm(embedding_np)

            return embedding_np

        except Exception as e:
            logger.error(f"Failed to extract speaker embedding: {e}")
            return None

    def enroll_speaker(
        self,
        user_id: str,
        speaker_name: str,
        audio_data: bytes,
        speaker_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Enroll a speaker by storing their voice embedding.

        Args:
            user_id: User ID who owns this speaker profile
            speaker_name: Name to associate with this speaker
            audio_data: Audio sample of the speaker (WAV format)
            speaker_id: Optional custom speaker ID (UUID generated if not provided)

        Returns:
            speaker_id if successful, None otherwise
        """
        if not self.enabled or self._index is None:
            logger.warning("Speaker identification is not enabled")
            return None

        try:
            # Extract embedding
            embedding = self.extract_embedding(audio_data)
            if embedding is None:
                logger.error("Failed to extract embedding for enrollment")
                return None

            # Generate speaker ID if not provided
            if speaker_id is None:
                import uuid
                speaker_id = str(uuid.uuid4())

            # Prepare metadata
            metadata = {
                'speaker_id': speaker_id,
                'speaker_name': speaker_name,
                'user_id': user_id,
                'created_at': datetime.now(timezone.utc).isoformat()
            }

            # Store in Pinecone (use user_id as namespace for isolation)
            self._index.upsert(
                vectors=[(speaker_id, embedding.tolist(), metadata)],
                namespace=user_id
            )

            logger.info(f"Successfully enrolled speaker: {speaker_name} ({speaker_id}) for user {user_id}")
            return speaker_id

        except Exception as e:
            logger.error(f"Failed to enroll speaker: {e}")
            return None

    def identify_speaker(
        self,
        user_id: str,
        audio_data: bytes,
        top_k: int = 1,
        include_shared: bool = True,
        cached_shared_speakers: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Identify a speaker from audio data.

        Args:
            user_id: User ID to search within
            audio_data: Audio sample to identify (WAV format)
            top_k: Number of top matches to return
            include_shared: Whether to include shared speaker profiles
            cached_shared_speakers: Optional cached list of shared speakers to avoid DB queries

        Returns:
            List of dicts with keys: speaker_id, speaker_name, similarity_score
            Empty list if no matches above threshold
        """
        if not self.enabled or self._index is None:
            return []

        try:
            # Extract embedding
            embedding = self.extract_embedding(audio_data)
            if embedding is None:
                logger.error("Failed to extract embedding for identification")
                return []

            all_matches = []

            # Query user's own namespace
            results = self._index.query(
                vector=embedding.tolist(),
                top_k=top_k,
                namespace=user_id,
                include_metadata=True
            )

            for match in results.matches:
                if match.score >= self.similarity_threshold:
                    all_matches.append({
                        'speaker_id': match.metadata.get('speaker_id'),
                        'speaker_name': match.metadata.get('speaker_name'),
                        'similarity_score': float(match.score),
                        'is_shared': False
                    })

            # Query shared speaker profiles if enabled
            if include_shared:
                try:
                    # Use cached list if provided, otherwise fetch from DB
                    if cached_shared_speakers is not None:
                        shared_speakers = cached_shared_speakers
                        logger.debug(f"Using cached shared speakers list ({len(shared_speakers)} speakers) for user {user_id}")
                    else:
                        from database import speaker_shares as speaker_shares_db
                        shared_speakers = speaker_shares_db.get_shared_speakers(user_id)
                        logger.debug(f"Fetched {len(shared_speakers)} shared speakers from DB for user {user_id}")

                    # Query each shared speaker's namespace
                    for shared in shared_speakers:
                        owner_uid = shared['owner_uid']
                        speaker_id = shared['speaker_id']
                        speaker_name = shared.get('speaker_name', 'Unknown')
                        
                        shared_results = self._index.query(
                            vector=embedding.tolist(),
                            top_k=top_k,
                            namespace=owner_uid,
                            include_metadata=True,
                            filter={'speaker_id': speaker_id}
                        )

                        for match in shared_results.matches:
                            if match.score >= self.similarity_threshold:
                                match_data = {
                                    'speaker_id': match.metadata.get('speaker_id'),
                                    'speaker_name': match.metadata.get('speaker_name'),
                                    'similarity_score': float(match.score),
                                    'is_shared': True,
                                    'owner_uid': owner_uid
                                }
                                all_matches.append(match_data)
                                
                                # Enhanced logging for shared speaker matches
                                logger.info(
                                    f"Shared speaker match found: speaker_id={speaker_id}, "
                                    f"speaker_name='{speaker_name}', owner_uid={owner_uid}, "
                                    f"similarity_score={match.score:.3f}, user_id={user_id}"
                                )

                except Exception as e:
                    logger.error(f"Failed to query shared speakers: {e}", exc_info=True)
                    # Continue without shared speakers

            # Sort by similarity score and take top_k
            all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            matches = all_matches[:top_k]

            if matches:
                match_type = "shared" if matches[0].get('is_shared', False) else "own"
                logger.info(
                    f"Identified {len(matches)} speaker(s) for user {user_id} "
                    f"(best match: {match_type}, score: {matches[0]['similarity_score']:.3f})"
                )
            else:
                logger.info(f"No speakers matched above threshold {self.similarity_threshold} for user {user_id}")

            return matches

        except Exception as e:
            logger.error(f"Failed to identify speaker: {e}", exc_info=True)
            return []

    def identify_speakers_batch(
        self,
        user_id: str,
        audio_data_list: List[bytes],
        top_k: int = 1,
        include_shared: bool = True,
        cached_shared_speakers: Optional[List[Dict[str, Any]]] = None
    ) -> List[List[Dict[str, Any]]]:
        """
        Identify speakers from multiple audio samples in batch.
        
        This method is more efficient than calling identify_speaker multiple times
        as it batches Pinecone queries.

        Args:
            user_id: User ID to search within
            audio_data_list: List of audio samples to identify (WAV format)
            top_k: Number of top matches to return per sample
            include_shared: Whether to include shared speaker profiles
            cached_shared_speakers: Optional cached list of shared speakers

        Returns:
            List of match lists, one per audio sample
        """
        if not self.enabled or self._index is None:
            return [[] for _ in audio_data_list]

        if not audio_data_list:
            return []

        try:
            # Extract embeddings for all audio samples
            embeddings = []
            valid_indices = []
            for i, audio_data in enumerate(audio_data_list):
                embedding = self.extract_embedding(audio_data)
                if embedding is not None:
                    embeddings.append(embedding)
                    valid_indices.append(i)
                else:
                    logger.warning(f"Failed to extract embedding for audio sample {i}")

            if not embeddings:
                logger.error("Failed to extract any embeddings from batch")
                return [[] for _ in audio_data_list]

            # Prepare results list
            all_results = [[] for _ in audio_data_list]

            # Batch query user's own namespace for all embeddings
            if embeddings:
                # Pinecone doesn't support true batch queries, but we can parallelize
                # For now, we'll process them sequentially but more efficiently
                # by reusing the shared speakers list
                for idx, embedding in enumerate(embeddings):
                    original_idx = valid_indices[idx]
                    all_matches = []

                    # Query user's own namespace
                    results = self._index.query(
                        vector=embedding.tolist(),
                        top_k=top_k,
                        namespace=user_id,
                        include_metadata=True
                    )

                    for match in results.matches:
                        if match.score >= self.similarity_threshold:
                            all_matches.append({
                                'speaker_id': match.metadata.get('speaker_id'),
                                'speaker_name': match.metadata.get('speaker_name'),
                                'similarity_score': float(match.score),
                                'is_shared': False
                            })

                    # Query shared speaker profiles if enabled
                    if include_shared:
                        try:
                            # Use cached list if provided
                            if cached_shared_speakers is not None:
                                shared_speakers = cached_shared_speakers
                            else:
                                from database import speaker_shares as speaker_shares_db
                                shared_speakers = speaker_shares_db.get_shared_speakers(user_id)

                            # Query each shared speaker's namespace
                            for shared in shared_speakers:
                                owner_uid = shared['owner_uid']
                                speaker_id = shared['speaker_id']
                                speaker_name = shared.get('speaker_name', 'Unknown')
                                
                                shared_results = self._index.query(
                                    vector=embedding.tolist(),
                                    top_k=top_k,
                                    namespace=owner_uid,
                                    include_metadata=True,
                                    filter={'speaker_id': speaker_id}
                                )

                                for match in shared_results.matches:
                                    if match.score >= self.similarity_threshold:
                                        match_data = {
                                            'speaker_id': match.metadata.get('speaker_id'),
                                            'speaker_name': match.metadata.get('speaker_name'),
                                            'similarity_score': float(match.score),
                                            'is_shared': True,
                                            'owner_uid': owner_uid
                                        }
                                        all_matches.append(match_data)
                                        
                                        # Enhanced logging for shared speaker matches in batch
                                        logger.info(
                                            f"Batch: Shared speaker match found: speaker_id={speaker_id}, "
                                            f"speaker_name='{speaker_name}', owner_uid={owner_uid}, "
                                            f"similarity_score={match.score:.3f}, user_id={user_id}, "
                                            f"sample_index={original_idx}"
                                        )

                        except Exception as e:
                            logger.error(f"Failed to query shared speakers in batch: {e}", exc_info=True)

                    # Sort by similarity score and take top_k
                    all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
                    matches = all_matches[:top_k]
                    all_results[original_idx] = matches

            logger.info(
                f"Batch identification completed: {len(valid_indices)}/{len(audio_data_list)} samples processed "
                f"for user {user_id}"
            )

            return all_results

        except Exception as e:
            logger.error(f"Failed to identify speakers in batch: {e}", exc_info=True)
            return [[] for _ in audio_data_list]

    def delete_speaker(self, user_id: str, speaker_id: str) -> bool:
        """
        Delete an enrolled speaker.

        Args:
            user_id: User ID
            speaker_id: Speaker ID to delete

        Returns:
            True if successful, False otherwise
        """
        if not self.enabled or self._index is None:
            return False

        try:
            self._index.delete(
                ids=[speaker_id],
                namespace=user_id
            )
            logger.info(f"Deleted speaker {speaker_id} for user {user_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete speaker: {e}")
            return False

    def auto_learn_from_segments(
        self,
        user_id: str,
        speaker_name: str,
        audio_file_path: str,
        segments: List[Dict[str, Any]]
    ) -> Optional[str]:
        """
        Auto-learn speaker from conversation segments.

        Extracts audio from 3-5 segments, averages embeddings, enrolls in Pinecone.

        Args:
            user_id: User ID
            speaker_name: Name to associate with speaker
            audio_file_path: Path to full conversation audio (WAV format)
            segments: List of segments with 'start', 'end' fields

        Returns:
            speaker_id if successful, None otherwise
        """
        if not self.enabled or self._inference is None:
            logger.warning("Speaker identification is not enabled")
            return None

        try:
            # Load full audio file
            full_audio = AudioSegment.from_wav(audio_file_path)

            # Limit to 3-5 segments for averaging
            sample_segments = segments[:min(5, len(segments))]
            if len(sample_segments) < 1:
                logger.error("No segments provided for auto-learning")
                return None

            logger.info(f"Auto-learning from {len(sample_segments)} segments")

            # Extract embeddings from each segment
            embeddings = []
            for segment in sample_segments:
                # Extract audio slice
                start_ms = int(segment['start'] * 1000)
                end_ms = int(segment['end'] * 1000)
                segment_audio = full_audio[start_ms:end_ms]

                # Convert to WAV bytes
                buffer = io.BytesIO()
                segment_audio.export(buffer, format='wav')
                audio_bytes = buffer.getvalue()

                # Extract embedding
                embedding = self.extract_embedding(audio_bytes)
                if embedding is not None:
                    embeddings.append(embedding)

            if len(embeddings) == 0:
                logger.error("Failed to extract any embeddings from segments")
                return None

            # Average embeddings
            averaged_embedding = np.mean(embeddings, axis=0)
            # Re-normalize after averaging
            averaged_embedding = averaged_embedding / np.linalg.norm(averaged_embedding)

            # Generate speaker ID
            import uuid
            speaker_id = str(uuid.uuid4())

            # Prepare metadata
            metadata = {
                'speaker_id': speaker_id,
                'speaker_name': speaker_name,
                'user_id': user_id,
                'created_at': datetime.now(timezone.utc).isoformat(),
                'auto_learned': True  # Mark as auto-learned
            }

            # Store in Pinecone
            self._index.upsert(
                vectors=[(speaker_id, averaged_embedding.tolist(), metadata)],
                namespace=user_id
            )

            logger.info(f"Successfully auto-learned speaker: {speaker_name} ({speaker_id}) "
                       f"from {len(embeddings)} segments for user {user_id}")
            return speaker_id

        except Exception as e:
            logger.error(f"Failed to auto-learn speaker: {e}", exc_info=True)
            return None


# Global singleton instance
_speaker_service: Optional[SpeakerIdentificationService] = None


def get_speaker_service() -> SpeakerIdentificationService:
    """Get or create the global speaker identification service instance."""
    global _speaker_service
    if _speaker_service is None:
        _speaker_service = SpeakerIdentificationService()
    return _speaker_service


# ==================================================================================
# Helper functions for segment-based speaker identification
# ==================================================================================


def identify_speakers_from_segments(
    uid: str,
    audio_file_path: str,
    segments: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    Identify speakers in audio segments using voice embeddings.

    This function:
    1. Extracts audio for each speaker segment from the full audio file
    2. Uses voice embeddings to identify the speaker
    3. Returns updated segments with speaker_name field

    Args:
        uid: User ID
        audio_file_path: Path to the full conversation audio file (WAV format)
        segments: List of transcript segments with 'start', 'end', 'speaker' fields

    Returns:
        List of dicts with identification results for each segment
        Format: [{'is_user': bool, 'person_id': str, 'speaker_name': str}, ...]
    """
    speaker_service = get_speaker_service()

    # If service not enabled, return default
    if not speaker_service.enabled:
        return [{'is_user': False, 'person_id': None, 'speaker_name': None} for _ in segments]

    try:
        from pydub import AudioSegment
        import io

        # Load full audio file
        full_audio = AudioSegment.from_wav(audio_file_path)

        results = []
        speaker_cache = {}  # Cache identifications per speaker_id to reduce API calls
        unknown_counter = {}  # Track unknown speakers per conversation

        for segment in segments:
            # Extract audio for this segment
            start_ms = int(segment['start'] * 1000)
            end_ms = int(segment['end'] * 1000)
            segment_audio = full_audio[start_ms:end_ms]

            # Convert to WAV bytes
            buffer = io.BytesIO()
            segment_audio.export(buffer, format='wav')
            audio_bytes = buffer.getvalue()

            speaker_id = segment.get('speaker', 'SPEAKER_00')

            # Check cache first
            if speaker_id in speaker_cache:
                results.append(speaker_cache[speaker_id].copy())
                continue

            # Identify speaker using embeddings
            matches = speaker_service.identify_speaker(
                user_id=uid,
                audio_data=audio_bytes,
                top_k=1
            )

            if matches and len(matches) > 0:
                match = matches[0]
                result = {
                    'is_user': False,  # You could determine this based on speaker_name
                    'person_id': match['speaker_id'],
                    'speaker_name': match['speaker_name']
                }
            else:
                # No match found - assign Unknown_N label
                if speaker_id not in unknown_counter:
                    unknown_counter[speaker_id] = len(unknown_counter)

                result = {
                    'is_user': False,
                    'person_id': None,
                    'speaker_name': f"Unknown_{unknown_counter[speaker_id]}"
                }

            # Cache the result for this speaker_id
            speaker_cache[speaker_id] = result
            results.append(result.copy())

        logger.info(f"Identified speakers for {len(segments)} segments. "
                   f"Unique speakers: {len(speaker_cache)}, "
                   f"Unknown speakers: {len(unknown_counter)}")

        return results

    except Exception as e:
        logger.error(f"Error identifying speakers from segments: {e}", exc_info=True)
        # Return default on error
        return [{'is_user': False, 'person_id': None, 'speaker_name': None} for _ in segments]
