"""
End-to-end test for speaker identification system

Test Flow:
1. Clean start - no enrolled speakers
2. Manual enrollment of Speaker A
3. Verify Speaker A can be identified
4. Start conversation - verify preloading works
5. Simulate "My name is B" detection - verify auto-learning
6. Verify Speaker B can be identified
7. Verify caching works within conversation
8. Clean up test data

Usage:
    # With pytest (if installed):
    pytest tests/test_e2e_speaker_identification.py -v
    
    # Without pytest (standalone):
    python tests/test_e2e_speaker_identification.py
    
    # Or with real audio:
    python tests/test_e2e_speaker_identification.py --audio-a speaker_a.wav --audio-b speaker_b.wav
"""

import asyncio
import os
import uuid
import io
import sys
from typing import Optional
from fastapi import UploadFile

# Add backend directory to Python path for imports (same pattern as reset_enrollment.py)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Try to import pytest, but make it optional
try:
    import pytest
    HAS_PYTEST = True
except ImportError:
    HAS_PYTEST = False
    # Create a minimal pytest-like interface for standalone execution
    class MockPytest:
        @staticmethod
        def fixture(**kwargs):
            def decorator(func):
                return func
            return decorator
        
        @staticmethod
        def mark(**kwargs):
            class Mark:
                pass
            return Mark
        
        @staticmethod
        def main(args):
            print("Running tests without pytest...")
            return 0
        
        @staticmethod
        def skip(reason):
            """Skip test with reason"""
            raise Exception(f"SKIP: {reason}")
    
    pytest = MockPytest()

# Test configuration
TEST_USER_ID = f"test_user_{uuid.uuid4().hex[:8]}"
SPEAKER_A_NAME = "TestSpeakerA"
SPEAKER_B_NAME = "TestSpeakerB"


class TestSpeakerIdentificationE2E:
    """End-to-end tests for speaker identification"""
    
    def __init__(self):
        """Initialize test environment"""
        self.user_id = TEST_USER_ID
        self.created_person_ids = []
        self.created_speaker_ids = []
    
    def setup(self):
        """Setup test environment"""
        self.user_id = TEST_USER_ID
        self.created_person_ids = []
        self.created_speaker_ids = []
    
    def teardown(self):
        """Cleanup test data"""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # If loop is already running, create a task
                asyncio.create_task(self.cleanup_test_data())
            else:
                loop.run_until_complete(self.cleanup_test_data())
        except RuntimeError:
            # No event loop, create new one
            asyncio.run(self.cleanup_test_data())
    
    if HAS_PYTEST:
        @pytest.fixture(autouse=True)
        def setup_and_teardown(self):
            """Setup test environment and cleanup after (pytest version)"""
            self.setup()
            yield
            self.teardown()
    
    async def cleanup_test_data(self):
        """Remove all test data from Firestore and Pinecone"""
        from database.users import delete_person
        from utils.speaker_identification import get_speaker_service
        
        speaker_service = get_speaker_service()
        
        for person_id in self.created_person_ids:
            try:
                delete_person(self.user_id, person_id)
            except Exception as e:
                print(f"Error deleting person {person_id}: {e}")
        
        for speaker_id in self.created_speaker_ids:
            try:
                speaker_service.delete_speaker(self.user_id, speaker_id)
            except Exception as e:
                print(f"Error deleting speaker {speaker_id}: {e}")
    
    # ========== TEST CASES ==========
    
    def _get_sample_audio_a(self):
        """Get sample audio A"""
        return get_sample_audio_a()
    
    def _get_sample_audio_b(self):
        """Get sample audio B"""
        return get_sample_audio_b()
    
    if HAS_PYTEST:
        @pytest.mark.asyncio
        async def test_01_manual_enrollment(self, sample_audio_a: bytes):
            await self._test_01_manual_enrollment(sample_audio_a)
    
    async def _test_01_manual_enrollment(self, sample_audio_a: bytes):
        """Test manual enrollment creates linked profiles"""
        from routers.speakers import enroll_person_speaker
        from database.users import get_person
        
        # Create UploadFile from bytes
        audio_file = UploadFile(
            filename="test_audio_a.wav",
            file=io.BytesIO(sample_audio_a)
        )
        
        # Mock the auth dependency - we'll need to bypass it
        # For testing, we'll call the internal logic directly
        from utils.speaker_identification import get_speaker_service
        from database.users import get_person_by_name, create_person
        from datetime import datetime
        import uuid as uuid_lib
        
        speaker_service = get_speaker_service()
        if not speaker_service.enabled:
            if HAS_PYTEST:
                pytest.skip("Speaker identification service is not enabled")
            else:
                print("⚠️  Speaker identification service is not enabled, skipping test")
                return
        
        # Check if person exists
        person = get_person_by_name(self.user_id, SPEAKER_A_NAME)
        person_id = None
        
        if person:
            person_id = person['id']
            if person.get('speaker_enrolled'):
                if HAS_PYTEST:
                    pytest.skip(f"Person {SPEAKER_A_NAME} already enrolled")
                else:
                    print(f"⚠️  Person {SPEAKER_A_NAME} already enrolled, skipping enrollment test")
                    return
        else:
            # Create new person
            person_id = str(uuid_lib.uuid4())
            person_data = {
                'id': person_id,
                'name': SPEAKER_A_NAME,
                'created_at': datetime.utcnow().isoformat(),
                'updated_at': datetime.utcnow().isoformat()
            }
            create_person(self.user_id, person_data)
        
        # Enroll speaker
        speaker_id = speaker_service.enroll_speaker(
            user_id=self.user_id,
            speaker_name=SPEAKER_A_NAME,
            audio_data=sample_audio_a,
            person_id=person_id,
            enrollment_method='manual'
        )
        
        assert speaker_id is not None
        
        # Update person with speaker_id
        from database.users import update_person_speaker_profile
        update_person_speaker_profile(
            uid=self.user_id,
            person_id=person_id,
            speaker_id=speaker_id,
            enrollment_method='manual'
        )
        
        self.created_person_ids.append(person_id)
        self.created_speaker_ids.append(speaker_id)
        
        # Verify Firestore
        person = get_person(self.user_id, person_id)
        assert person is not None
        assert person.get('speaker_enrolled') == True
        assert person.get('speaker_id') == speaker_id
    
    if HAS_PYTEST:
        @pytest.mark.asyncio
        async def test_02_speaker_identification(self, sample_audio_a: bytes):
            await self._test_02_speaker_identification(sample_audio_a)
    
    async def _test_02_speaker_identification(self, sample_audio_a: bytes):
        """Test enrolled speaker can be identified"""
        # First enroll
        await self._test_01_manual_enrollment(sample_audio_a)
        
        # Then identify
        from utils.speaker_identification import get_speaker_service
        speaker_service = get_speaker_service()
        
        results = speaker_service.identify_speaker(
            user_id=self.user_id,
            audio_data=sample_audio_a,
            top_k=1
        )
        
        assert results is not None
        assert len(results) > 0
        match = results[0]
        assert match['speaker_name'] == SPEAKER_A_NAME
        assert match['similarity_score'] >= 0.85
    
    if HAS_PYTEST:
        @pytest.mark.asyncio
        async def test_03_preload_speakers(self, sample_audio_a: bytes):
            await self._test_03_preload_speakers(sample_audio_a)
    
    async def _test_03_preload_speakers(self, sample_audio_a: bytes):
        """Test preloading works at conversation start"""
        # Enroll speaker first
        await self._test_01_manual_enrollment(sample_audio_a)
        
        # Test preloading
        from routers.transcribe import preload_enrolled_speakers
        preloaded = await preload_enrolled_speakers(self.user_id, limit=10)
        
        assert len(preloaded) >= 1
        # Find our test speaker
        found = False
        for speaker_id, info in preloaded.items():
            if info['name'] == SPEAKER_A_NAME:
                found = True
                assert 'embedding' in info
                assert len(info['embedding']) > 0
                assert 'person_id' in info
        assert found, f"Speaker {SPEAKER_A_NAME} not found in preloaded speakers"
    
    if HAS_PYTEST:
        @pytest.mark.asyncio
        async def test_04_auto_learn_from_text(self, sample_audio_b: bytes):
            await self._test_04_auto_learn_from_text(sample_audio_b)
    
    async def _test_04_auto_learn_from_text(self, sample_audio_b: bytes):
        """Test auto-learning when text detection triggers"""
        from utils.auto_learn_speaker import auto_learn_from_segment
        
        result = auto_learn_from_segment(
            uid=self.user_id,
            detected_name=SPEAKER_B_NAME,
            audio_data=sample_audio_b,
            conversation_id="test_conv_123"
        )
        
        assert result.success == True
        assert result.person_id is not None
        assert result.speaker_id is not None
        assert result.is_new_person == True
        
        self.created_person_ids.append(result.person_id)
        self.created_speaker_ids.append(result.speaker_id)
        
        # Verify can be identified
        from utils.speaker_identification import get_speaker_service
        speaker_service = get_speaker_service()
        identify_results = speaker_service.identify_speaker(
            self.user_id, sample_audio_b
        )
        assert identify_results is not None
        assert len(identify_results) > 0
        assert identify_results[0]['speaker_name'] == SPEAKER_B_NAME
    
    if HAS_PYTEST:
        @pytest.mark.asyncio
        async def test_05_preloaded_identification(self, sample_audio_a: bytes):
            await self._test_05_preloaded_identification(sample_audio_a)
    
    async def _test_05_preloaded_identification(self, sample_audio_a: bytes):
        """Test identification using preloaded speakers"""
        # Enroll speaker first
        await self._test_01_manual_enrollment(sample_audio_a)
        
        # Preload speakers
        from routers.transcribe import preload_enrolled_speakers, identify_with_preloaded
        from utils.speaker_identification import get_speaker_service
        
        preloaded = await preload_enrolled_speakers(self.user_id, limit=10)
        assert len(preloaded) > 0
        
        # Extract embedding from test audio
        speaker_service = get_speaker_service()
        audio_embedding = speaker_service.extract_embedding(sample_audio_a)
        assert audio_embedding is not None
        
        # Identify using preloaded
        match = identify_with_preloaded(
            preloaded_speakers=preloaded,
            audio_embedding=audio_embedding.tolist(),
            threshold=0.85
        )
        
        assert match is not None
        assert match['name'] == SPEAKER_A_NAME
        assert match['confidence'] >= 0.85
    
    if HAS_PYTEST:
        @pytest.mark.asyncio
        async def test_06_skip_already_enrolled(self, sample_audio_a: bytes):
            await self._test_06_skip_already_enrolled(sample_audio_a)
    
    async def _test_06_skip_already_enrolled(self, sample_audio_a: bytes):
        """Test that auto-learn skips already enrolled speakers"""
        # First enrollment
        await self._test_01_manual_enrollment(sample_audio_a)
        
        # Try auto-learn same name
        from utils.auto_learn_speaker import auto_learn_from_segment
        result = auto_learn_from_segment(
            uid=self.user_id,
            detected_name=SPEAKER_A_NAME,
            audio_data=sample_audio_a,
            conversation_id="test_conv"
        )
        
        # Should succeed but indicate already enrolled
        assert result.success == True
        assert result.error == "Already enrolled"
        # Should return existing person_id and speaker_id
        assert result.person_id is not None
        assert result.speaker_id is not None


# ========== FIXTURES ==========

def get_sample_audio_a() -> bytes:
    """Sample audio for Speaker A"""
    audio_path = os.getenv("TEST_AUDIO_A", "tests/Chandan_sample.wav")
    if os.path.exists(audio_path):
        with open(audio_path, 'rb') as f:
            return f.read()
    else:
        # Generate synthetic audio for testing
        return generate_test_audio()

def get_sample_audio_b() -> bytes:
    """Sample audio for Speaker B"""
    audio_path = os.getenv("TEST_AUDIO_B", "tests/Rupak_sample.wav")
    if os.path.exists(audio_path):
        with open(audio_path, 'rb') as f:
            return f.read()
    else:
        return generate_test_audio()

def generate_test_audio() -> bytes:
    """Generate synthetic test audio"""
    # Use pydub to generate test audio
    try:
        from pydub import AudioSegment
        import numpy as np
        
        # Generate 3 seconds of sine wave at 440Hz (A note) at 16kHz
        sample_rate = 16000
        duration = 3  # seconds
        frequency = 440  # Hz
        
        # Generate samples
        t = np.linspace(0, duration, int(sample_rate * duration), False)
        samples = np.sin(2 * np.pi * frequency * t)
        
        # Convert to 16-bit PCM
        samples_int16 = (samples * 32767).astype(np.int16)
        
        # Create AudioSegment
        audio = AudioSegment(
            samples_int16.tobytes(),
            frame_rate=sample_rate,
            channels=1,
            sample_width=2
        )
        
        # Export to WAV bytes
        buffer = io.BytesIO()
        audio.export(buffer, format='wav')
        return buffer.getvalue()
        
    except ImportError:
        # Fallback: generate minimal WAV file
        import wave
        import struct
        import random
        
        # Generate 2 seconds of random audio at 16kHz
        sample_rate = 16000
        duration = 2
        samples = [random.randint(-32768, 32767) for _ in range(sample_rate * duration)]
        
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(struct.pack(f'{len(samples)}h', *samples))
        
        return buffer.getvalue()


# Pytest fixtures (only if pytest is available)
if HAS_PYTEST:
    @pytest.fixture
    def sample_audio_a() -> bytes:
        return get_sample_audio_a()
    
    @pytest.fixture
    def sample_audio_b() -> bytes:
        return get_sample_audio_b()


async def run_all_tests():
    """Run all tests without pytest"""
    print("=" * 60)
    print("Running End-to-End Speaker Identification Tests")
    print("=" * 60)
    
    test_instance = TestSpeakerIdentificationE2E()
    test_instance.setup()
    
    try:
        sample_a = get_sample_audio_a()
        sample_b = get_sample_audio_b()
        
        print("\n[1/6] Testing manual enrollment...")
        try:
            await test_instance._test_01_manual_enrollment(sample_a)
            print("✅ Manual enrollment test passed")
        except Exception as e:
            if "SKIP" in str(e):
                print(f"⏭️  {e}")
            else:
                raise
        
        print("\n[2/6] Testing speaker identification...")
        try:
            await test_instance._test_02_speaker_identification(sample_a)
            print("✅ Speaker identification test passed")
        except Exception as e:
            if "SKIP" in str(e):
                print(f"⏭️  {e}")
            else:
                raise
        
        print("\n[3/6] Testing preload speakers...")
        try:
            await test_instance._test_03_preload_speakers(sample_a)
            print("✅ Preload speakers test passed")
        except Exception as e:
            if "SKIP" in str(e):
                print(f"⏭️  {e}")
            else:
                raise
        
        print("\n[4/6] Testing auto-learn from text...")
        try:
            await test_instance._test_04_auto_learn_from_text(sample_b)
            print("✅ Auto-learn from text test passed")
        except Exception as e:
            if "SKIP" in str(e):
                print(f"⏭️  {e}")
            else:
                raise
        
        print("\n[5/6] Testing preloaded identification...")
        try:
            await test_instance._test_05_preloaded_identification(sample_a)
            print("✅ Preloaded identification test passed")
        except Exception as e:
            if "SKIP" in str(e):
                print(f"⏭️  {e}")
            else:
                raise
        
        print("\n[6/6] Testing skip already enrolled...")
        try:
            await test_instance._test_06_skip_already_enrolled(sample_a)
            print("✅ Skip already enrolled test passed")
        except Exception as e:
            if "SKIP" in str(e):
                print(f"⏭️  {e}")
            else:
                raise
        
        print("\n" + "=" * 60)
        print("✅ All tests passed!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        test_instance.teardown()


if __name__ == "__main__":
    if HAS_PYTEST:
        # Use pytest if available
        pytest.main([__file__, "-v"])
    else:
        # Run standalone
        asyncio.run(run_all_tests())

