import re
import os
import io
import logging
from typing import Optional, Dict, List, Any
from datetime import datetime, timezone
import numpy as np
import torch
from pinecone import Pinecone, ServerlessSpec
from pydub import AudioSegment

# Initialize logger first
logger = logging.getLogger(__name__)

# Use SpeechBrain for speaker embeddings (no gated access required)
try:
    from speechbrain.inference.speaker import SpeakerRecognition
    import torchaudio
    SPEECHBRAIN_AVAILABLE = True
except ImportError:
    SPEECHBRAIN_AVAILABLE = False
    logger.error("SpeechBrain not available. Install with: pip install speechbrain")

# Try to load .env if not already loaded
try:
    from dotenv import load_dotenv
    # Load .env from backend directory
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
    if os.path.exists(env_path):
        load_dotenv(env_path)
except ImportError:
    pass  # dotenv not available, assume env vars are set elsewhere

# Set cache directories EARLY (before any imports that might use them)
backend_dir = os.path.dirname(os.path.dirname(__file__))
cache_base = os.path.join(backend_dir, '.cache')
hf_cache = os.path.join(cache_base, 'huggingface')
torch_cache = os.path.join(cache_base, 'torch')

os.makedirs(hf_cache, exist_ok=True)
os.makedirs(torch_cache, exist_ok=True)

# Set environment variables for all cache locations (must be before any torch/hf imports)
os.environ['HF_HOME'] = hf_cache
os.environ['TRANSFORMERS_CACHE'] = hf_cache
os.environ['TORCH_HOME'] = torch_cache
os.environ['XDG_CACHE_HOME'] = cache_base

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
    'en': [  # English - case insensitive for names, supports Unicode names
        r"\b(?:I am|I'm|i am|i'm|My name is|my name is)\s+(\w{2,})\b",
        r"\b(\w{2,})\s+is my name\b",
        # Handle "I'm called X" and "call me X"
        r"\b(?:I'm called|i'm called|call me|Call me)\s+(\w{2,})\b",
        # Handle greetings like "Hi, I'm X" or "Hello, my name is X"
        r"\b(?:Hi,?\s*I'm|Hello,?\s*I'm|Hey,?\s*I'm)\s+(\w{2,})\b",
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
    # First try language-specific patterns
    for pattern in patterns_to_check:
        match = re.search(pattern, text, re.UNICODE)
        if match:
            name = match.groups()[-1]
            if name and len(name) >= 2:
                # Capitalize only if it's ASCII, otherwise return as-is
                if name.isascii():
                    return name.capitalize()
                return name

    # Fallback: catch-all pattern for "My name is X" with ANY Unicode name
    # This handles code-switching like "My name is मधु"
    fallback_patterns = [
        r"(?:my name is|My name is|i am|I am|i'm|I'm)\s+(\S+)",
        r"(?:मेरा नाम है|मैं हूँ)\s+(\S+)",  # Hindi
    ]
    for pattern in fallback_patterns:
        match = re.search(pattern, text, re.UNICODE | re.IGNORECASE)
        if match:
            name = match.group(1).strip('.,!?')
            # Filter out common non-name words (adjectives, adverbs, verbs, etc.)
            non_names = {
                'the', 'a', 'an', 'is', 'are', 'was', 'and', 'or', 'not', 'here', 'there', 'going', 'to',
                'very', 'so', 'really', 'quite', 'just', 'excited', 'happy', 'glad', 'pleased', 'nice',
                'good', 'great', 'fine', 'okay', 'well', 'sure', 'yes', 'no', 'maybe', 'also', 'too',
                'from', 'with', 'about', 'like', 'such', 'being', 'having', 'doing', 'going', 'coming'
            }
            if name.lower() not in non_names and len(name) >= 2:
                # For ASCII names, require first letter to be uppercase (proper noun)
                if name.isascii():
                    if name[0].isupper():
                        return name
                else:
                    # Non-ASCII names (Unicode) are returned as-is
                    return name

    return None


# ==================================================================================
# Speaker Identification Service using SpeechBrain embeddings and Pinecone
# ==================================================================================


class SpeakerIdentificationService:
    """
    Service for speaker enrollment and identification using voice embeddings.

    Uses SpeechBrain for extracting speaker embeddings and Pinecone for
    vector similarity search to identify speakers across conversations.
    """

    def __init__(self):
        """Initialize the speaker identification service."""
        # Hardcoded to true for now - can be overridden with env var
        env_enabled = os.getenv('ENABLE_SPEAKER_IDENTIFICATION', 'true').lower() == 'true'
        self.enabled = True  # Hardcoded to always enable
        if not env_enabled:
            logger.warning("ENABLE_SPEAKER_IDENTIFICATION is false in env, but hardcoded to True")
        # Try to load .env again to ensure it's loaded (with override to force reload)
        try:
            from dotenv import load_dotenv
            env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
            logger.info(f"Loading .env from: {env_path}")
            if os.path.exists(env_path):
                load_dotenv(env_path, override=True)  # Use override=True to force reload
                logger.info("✅ .env file loaded")
            else:
                logger.warning(f"⚠️ .env file not found at: {env_path}")
        except Exception as e:
            logger.error(f"Failed to load .env: {e}")
        
        self.pinecone_api_key = os.getenv('PINECONE_API_KEY')
        if self.pinecone_api_key:
            logger.info(f"PINECONE_API_KEY found: {self.pinecone_api_key[:10]}... (length: {len(self.pinecone_api_key)})")
        else:
            logger.error("PINECONE_API_KEY not set - Pinecone operations will fail")
            logger.error(f"All env vars: {list(os.environ.keys())[:20]}...")  # Show first 20 for debugging
        self.pinecone_environment = os.getenv('PINECONE_ENVIRONMENT', 'us-east-1')
        # IMPORTANT: Speaker embeddings use PINECONE_INDEX_NAME (192-dim from SpeechBrain)
        # Conversation/memory embeddings use PINECONE_CONVERSATIONS_INDEX_NAME (3072-dim from OpenAI)
        self.index_name = os.getenv('PINECONE_INDEX_NAME', 'speaker-embeddings')
        # SpeechBrain ECAPA-TDNN produces 192-dimensional embeddings
        self.embedding_dim = 192
        self.similarity_threshold = float(os.getenv('SPEAKER_SIMILARITY_THRESHOLD', '0.85'))

        self._speechbrain_model = None  # SpeechBrain speaker recognition model
        self._pinecone_client = None
        self._index = None

        if self.enabled:
            try:
                self._initialize()
                logger.info("✅ Speaker identification service initialized successfully")
            except Exception as e:
                logger.error(f"❌ Failed to initialize speaker identification service: {e}")
                logger.warning("⚠️ Voice-based identification will be disabled, but text-based detection will still work")
                logger.warning("⚠️ You can still enroll speakers using text detection, but voice matching won't work")
                import traceback
                logger.error(f"Full traceback: {traceback.format_exc()}")
                # Keep enabled=True - text-based detection will still work
                # Voice embeddings just won't be available

    def _initialize(self):
        """Initialize SpeechBrain model and Pinecone client."""
        # Initialize SpeechBrain model for speaker embeddings (no gated access required)
        logger.info("Initializing SpeechBrain speaker recognition model...")
        
        if not SPEECHBRAIN_AVAILABLE:
            raise ValueError("SpeechBrain is not available. Install with: pip install speechbrain")
        
        try:
            logger.info("Loading SpeechBrain speaker recognition model (no gated access required)...")
            self._speechbrain_model = SpeakerRecognition.from_hparams(
                source="speechbrain/spkrec-ecapa-voxceleb",
                savedir=os.path.join(cache_base, "speechbrain_spkrec")
            )
            logger.info("✅ SpeechBrain model loaded successfully!")
        except Exception as e:
            logger.error(f"❌ Failed to load SpeechBrain model: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise ValueError(f"Failed to load SpeechBrain model: {e}")

        # Initialize Pinecone - use hardcoded key if env var not set
        if not self.pinecone_api_key:
            # TODO: Replace with your actual Pinecone API key
            logger.warning("PINECONE_API_KEY not in env, using hardcoded fallback")
            # self.pinecone_api_key = "your-pinecone-key-here"  # Uncomment and add your key
        
        if not self.pinecone_api_key:
            logger.error("PINECONE_API_KEY not found in environment!")
            logger.error(f"Available env vars with 'PINECONE': {[k for k in os.environ.keys() if 'PINECONE' in k.upper()]}")
            # Last attempt: try loading .env directly
            logger.warning("Attempting to reload .env file...")
            try:
                from dotenv import load_dotenv
                env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
                logger.info(f"Loading .env from: {env_path}")
                if os.path.exists(env_path):
                    load_dotenv(env_path, override=True)
                    self.pinecone_api_key = os.getenv('PINECONE_API_KEY')
                    if self.pinecone_api_key:
                        logger.info(f"✅ PINECONE_API_KEY loaded after retry: {self.pinecone_api_key[:10]}...")
                    else:
                        logger.error("PINECONE_API_KEY still not found after reloading .env")
                        raise ValueError("PINECONE_API_KEY environment variable is required")
                else:
                    logger.error(f".env file not found at: {env_path}")
                    raise ValueError("PINECONE_API_KEY environment variable is required")
            except Exception as e:
                logger.error(f"Failed to load PINECONE_API_KEY: {e}")
                raise ValueError("PINECONE_API_KEY environment variable is required")

        logger.info(f"Initializing Pinecone client with key: {self.pinecone_api_key[:10]}...")
        try:
            self._pinecone_client = Pinecone(api_key=self.pinecone_api_key)
        except Exception as e:
            logger.error(f"Failed to initialize Pinecone client: {e}")
            raise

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
            numpy array containing the speaker embedding,
            or None if extraction fails
        """
        if not self.enabled:
            return None
        
        # Check if model is loaded
        if self._speechbrain_model is None:
            return None

        try:
            # Convert bytes to AudioSegment
            audio = AudioSegment.from_file(io.BytesIO(audio_data), format="wav")
            
            # Check audio duration (need at least 2-3 seconds for good embeddings)
            duration_seconds = len(audio) / 1000.0
            logger.info(f"Audio loaded: duration={duration_seconds:.2f}s, frame_rate={audio.frame_rate}Hz, channels={audio.channels}")
            
            if duration_seconds < 2.0:
                logger.warning(f"Audio is very short ({duration_seconds:.2f}s). At least 3-5 seconds recommended for good embeddings.")

            # Ensure correct sample rate
            if audio.frame_rate != sample_rate:
                logger.info(f"Resampling from {audio.frame_rate}Hz to {sample_rate}Hz")
                audio = audio.set_frame_rate(sample_rate)

            # Convert to mono if stereo
            if audio.channels > 1:
                logger.info(f"Converting from {audio.channels} channels to mono")
                audio = audio.set_channels(1)

            # Convert to numpy array (float32, normalized to [-1, 1])
            samples = np.array(audio.get_array_of_samples(), dtype=np.float32)
            samples = samples / (2 ** (8 * audio.sample_width - 1))

            # Extract embedding using SpeechBrain
            with torch.no_grad():
                waveform = torch.from_numpy(samples).unsqueeze(0)  # Add batch dimension
                embedding = self._speechbrain_model.encode_batch(waveform)
                embedding_np = embedding.squeeze().cpu().numpy()
            
            # Log embedding dimension for debugging
            actual_dim = embedding_np.shape[0] if len(embedding_np.shape) == 1 else embedding_np.shape[-1]
            logger.info(f"Extracted embedding dimension: {actual_dim}, expected: {self.embedding_dim}")
            
            if actual_dim != self.embedding_dim:
                logger.warning(f"⚠️ Embedding dimension mismatch! Got {actual_dim}, expected {self.embedding_dim}")

            # Normalize embedding
            embedding_np = embedding_np / np.linalg.norm(embedding_np)

            return embedding_np

        except Exception as e:
            logger.error(f"Failed to extract speaker embedding: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return None

    def enroll_speaker(
        self,
        user_id: str,
        speaker_name: str,
        audio_data: bytes,
        speaker_id: Optional[str] = None,
        person_id: Optional[str] = None,
        enrollment_method: str = 'manual'
    ) -> Optional[str]:
        """
        Enroll a speaker by storing their voice embedding.

        Args:
            user_id: User ID who owns this speaker profile
            speaker_name: Name to associate with this speaker
            audio_data: Audio sample of the speaker (WAV format)
            speaker_id: Optional custom speaker ID (UUID generated if not provided)
            person_id: Optional Firestore person ID to link this speaker to
            enrollment_method: How the speaker was enrolled ('manual' | 'auto_text' | 'auto_label')

        Returns:
            speaker_id if successful, None otherwise
        """
        if not self.enabled:
            logger.warning("Speaker identification is not enabled")
            return None
        
        # If model/index not available, still create speaker_id for person linking
        # (voice matching won't work, but person profile will be created)
        if self._index is None or self._speechbrain_model is None:
            logger.warning("⚠️ Voice model/index not available - creating speaker profile without voice embedding")
            logger.warning("⚠️ Person profile will be created and linked, but voice matching will not work")
            logger.warning("💡 This is OK for testing - you can fix model download later")
            
            # Still generate speaker_id for linking to person
            if speaker_id is None:
                import uuid
                speaker_id = str(uuid.uuid4())
            
            logger.info(f"✅ Created speaker profile '{speaker_name}' ({speaker_id}) without voice embedding")
            return speaker_id

        try:
            # Check audio data size
            audio_size_kb = len(audio_data) / 1024
            logger.info(f"Enrolling speaker '{speaker_name}': audio size={audio_size_kb:.2f} KB")
            
            # Extract embedding
            embedding = self.extract_embedding(audio_data)
            if embedding is None:
                logger.error("Failed to extract embedding for enrollment - check audio format and quality")
                logger.error(f"Audio data: {len(audio_data)} bytes, expected WAV format, 16kHz, mono, at least 3 seconds")
                return None
            
            logger.info(f"Successfully extracted embedding: shape={embedding.shape}, norm={np.linalg.norm(embedding):.4f}")

            # Generate speaker ID if not provided
            if speaker_id is None:
                import uuid
                speaker_id = str(uuid.uuid4())

            # Prepare metadata with new fields
            metadata = {
                'speaker_id': speaker_id,
                'speaker_name': speaker_name,
                'person_id': person_id,  # NEW: Link to Firestore person
                'user_id': user_id,
                'enrollment_method': enrollment_method,  # NEW: How enrolled
                'sample_count': 1,  # NEW: Number of voice samples
                'created_at': datetime.now(timezone.utc).isoformat()
            }

            # Store in Pinecone (use user_id as namespace for isolation)
            self._index.upsert(
                vectors=[(speaker_id, embedding.tolist(), metadata)],
                namespace=user_id
            )

            logger.info(
                f"Successfully enrolled speaker: {speaker_name} ({speaker_id}) for user {user_id}, "
                f"person_id={person_id}, method={enrollment_method}"
            )
            return speaker_id

        except Exception as e:
            logger.error(f"Failed to enroll speaker: {e}", exc_info=True)
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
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

    def get_speaker_embedding(
        self,
        user_id: str,
        speaker_id: str
    ) -> Optional[List[float]]:
        """
        Fetch embedding vector for a speaker from Pinecone.
        
        Args:
            user_id: User ID (namespace)
            speaker_id: Speaker ID to fetch
            
        Returns:
            Embedding vector as list of floats, or None if not found
        """
        if not self.enabled or self._index is None:
            return None
        
        try:
            result = self._index.fetch(
                ids=[speaker_id],
                namespace=user_id
            )
            if result and speaker_id in result.vectors:
                return result.vectors[speaker_id].values
            return None
        except Exception as e:
            logger.error(f"Failed to fetch embedding for speaker {speaker_id}: {e}")
            return None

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

    def get_speaker_by_person_id(
        self,
        user_id: str,
        person_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Find speaker profile by Firestore person_id.

        Args:
            user_id: User ID (Pinecone namespace)
            person_id: Firestore person ID

        Returns:
            Speaker metadata dict or None if not found
        """
        if not self.enabled or self._index is None:
            return None

        try:
            # Query Pinecone by metadata filter
            results = self._index.query(
                vector=[0.0] * self.embedding_dim,  # Dummy vector for metadata-only query
                top_k=1,
                namespace=user_id,
                filter={'person_id': person_id},
                include_metadata=True
            )

            if results.matches and len(results.matches) > 0:
                match = results.matches[0]
                return {
                    'speaker_id': match.metadata.get('speaker_id'),
                    'speaker_name': match.metadata.get('speaker_name'),
                    'person_id': match.metadata.get('person_id'),
                    'enrollment_method': match.metadata.get('enrollment_method'),
                    'sample_count': match.metadata.get('sample_count', 1),
                    'created_at': match.metadata.get('created_at')
                }

            return None

        except Exception as e:
            logger.error(f"Failed to get speaker by person_id: {e}", exc_info=True)
            return None

    def increment_sample_count(
        self,
        user_id: str,
        speaker_id: str
    ) -> bool:
        """
        Increment the sample_count for a speaker after adding more voice samples.

        Args:
            user_id: User ID (Pinecone namespace)
            speaker_id: Speaker ID to update

        Returns:
            True if successful, False otherwise
        """
        if not self.enabled or self._index is None:
            return False

        try:
            # Fetch current metadata
            results = self._index.fetch(
                ids=[speaker_id],
                namespace=user_id
            )

            if not hasattr(results, 'vectors') or speaker_id not in results.vectors:
                logger.warning(f"Speaker {speaker_id} not found for sample count increment")
                return False

            vector_data = results.vectors[speaker_id]
            current_metadata = vector_data.metadata if hasattr(vector_data, 'metadata') else {}

            # Get current count and ensure it's an integer
            current_count = current_metadata.get('sample_count', 1)
            if not isinstance(current_count, int):
                current_count = 1

            # Update metadata with incremented count
            updated_metadata = dict(current_metadata) if current_metadata else {}
            updated_metadata['sample_count'] = current_count + 1

            # Update in Pinecone
            self._index.update(
                id=speaker_id,
                set_metadata=updated_metadata,
                namespace=user_id
            )

            logger.info(f"Incremented sample count for speaker {speaker_id}: {current_count} -> {current_count + 1}")
            return True

        except Exception as e:
            logger.error(f"Failed to increment sample count: {e}", exc_info=True)
            return False

    def auto_learn_from_segments(
        self,
        user_id: str,
        speaker_name: str,
        audio_file_path: str,
        segments: List[Dict[str, Any]],
        person_id: Optional[str] = None,
        enrollment_method: str = 'auto_label'
    ) -> Optional[str]:
        """
        Auto-learn speaker from conversation segments.

        Extracts audio from 3-5 segments, averages embeddings, enrolls in Pinecone.

        Args:
            user_id: User ID
            speaker_name: Name to associate with speaker
            audio_file_path: Path to full conversation audio (WAV format)
            segments: List of segments with 'start', 'end' fields
            person_id: Optional Firestore person ID to link
            enrollment_method: How enrolled ('auto_text' | 'auto_label')

        Returns:
            speaker_id if successful, None otherwise
        """
        if not self.enabled or self._speechbrain_model is None:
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

            logger.info(f"Auto-learning from {len(sample_segments)} segments for {speaker_name}")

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

            # Prepare metadata with new schema
            metadata = {
                'speaker_id': speaker_id,
                'speaker_name': speaker_name,
                'person_id': person_id,  # NEW: Link to Firestore
                'user_id': user_id,
                'enrollment_method': enrollment_method,  # NEW: 'auto_text' or 'auto_label'
                'sample_count': len(embeddings),  # NEW: Number of samples used
                'created_at': datetime.now(timezone.utc).isoformat()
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
