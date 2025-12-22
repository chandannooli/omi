"""
Unit tests for speaker identification service.
"""

import os
import unittest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

from utils.speaker_identification import (
    SpeakerIdentificationService,
    get_speaker_service,
    identify_speakers_from_segments,
    detect_speaker_from_text
)


class TestSpeakerIdentificationService(unittest.TestCase):
    """Test cases for SpeakerIdentificationService."""

    def setUp(self):
        """Set up test fixtures."""
        # Mock environment variables
        os.environ['ENABLE_SPEAKER_IDENTIFICATION'] = 'false'  # Disabled by default for tests
        os.environ['PINECONE_API_KEY'] = 'test-api-key'
        os.environ['SPEAKER_SIMILARITY_THRESHOLD'] = '0.85'

    def test_service_disabled_by_default(self):
        """Test that service is disabled when flag is not set."""
        service = SpeakerIdentificationService()
        self.assertFalse(service.enabled)

    def test_service_initialization_without_api_key(self):
        """Test that service fails gracefully without API key."""
        os.environ['ENABLE_SPEAKER_IDENTIFICATION'] = 'true'
        del os.environ['PINECONE_API_KEY']

        service = SpeakerIdentificationService()
        self.assertFalse(service.enabled)  # Should disable on init failure

    @patch('utils.speaker_identification.Model')
    @patch('utils.speaker_identification.Pinecone')
    def test_extract_embedding_when_disabled(self, mock_pinecone, mock_model):
        """Test that extract_embedding returns None when service is disabled."""
        service = SpeakerIdentificationService()
        result = service.extract_embedding(b'fake_audio_data')
        self.assertIsNone(result)

    @patch('utils.speaker_identification.Model')
    @patch('utils.speaker_identification.Pinecone')
    def test_enroll_speaker_when_disabled(self, mock_pinecone, mock_model):
        """Test that enroll_speaker returns None when service is disabled."""
        service = SpeakerIdentificationService()
        result = service.enroll_speaker('user123', 'John Doe', b'fake_audio_data')
        self.assertIsNone(result)

    @patch('utils.speaker_identification.Model')
    @patch('utils.speaker_identification.Pinecone')
    def test_identify_speaker_when_disabled(self, mock_pinecone, mock_model):
        """Test that identify_speaker returns empty list when service is disabled."""
        service = SpeakerIdentificationService()
        result = service.identify_speaker('user123', b'fake_audio_data')
        self.assertEqual(result, [])

    def test_singleton_pattern(self):
        """Test that get_speaker_service returns the same instance."""
        service1 = get_speaker_service()
        service2 = get_speaker_service()
        self.assertIs(service1, service2)


class TestDetectSpeakerFromText(unittest.TestCase):
    """Test cases for text-based speaker detection."""

    def test_detect_english_speaker(self):
        """Test detecting speaker name from English text."""
        text = "Hi, I'm John and I love coding."
        result = detect_speaker_from_text(text)
        self.assertEqual(result, "John")

    def test_detect_my_name_is_pattern(self):
        """Test 'My name is' pattern."""
        text = "Hello everyone, my name is Sarah."
        result = detect_speaker_from_text(text)
        self.assertEqual(result, "Sarah")

    def test_detect_spanish_speaker(self):
        """Test detecting speaker from Spanish text."""
        text = "Hola, me llamo Carlos."
        result = detect_speaker_from_text(text)
        self.assertEqual(result, "Carlos")

    def test_no_speaker_detected(self):
        """Test when no speaker pattern is found."""
        text = "This is just a regular conversation."
        result = detect_speaker_from_text(text)
        self.assertIsNone(result)

    def test_short_name_rejected(self):
        """Test that names shorter than 2 characters are rejected."""
        text = "I'm A."
        result = detect_speaker_from_text(text)
        self.assertIsNone(result)


class TestIdentifySpeakersFromSegments(unittest.TestCase):
    """Test cases for segment-based speaker identification."""

    @patch('utils.speaker_identification.get_speaker_service')
    def test_identify_when_service_disabled(self, mock_get_service):
        """Test that function returns defaults when service is disabled."""
        mock_service = Mock()
        mock_service.enabled = False
        mock_get_service.return_value = mock_service

        segments = [
            {'start': 0.0, 'end': 2.0, 'speaker': 'SPEAKER_00', 'text': 'Hello'},
            {'start': 2.0, 'end': 4.0, 'speaker': 'SPEAKER_01', 'text': 'Hi there'}
        ]

        results = identify_speakers_from_segments('user123', 'fake_path.wav', segments)

        self.assertEqual(len(results), 2)
        for result in results:
            self.assertFalse(result['is_user'])
            self.assertIsNone(result['person_id'])
            self.assertIsNone(result['speaker_name'])

    @patch('utils.speaker_identification.get_speaker_service')
    @patch('utils.speaker_identification.AudioSegment')
    def test_identify_with_mock_service(self, mock_audio_segment, mock_get_service):
        """Test speaker identification with mocked service."""
        # Mock the service
        mock_service = Mock()
        mock_service.enabled = True
        mock_service.identify_speaker.return_value = [
            {
                'speaker_id': 'spk123',
                'speaker_name': 'John Doe',
                'similarity_score': 0.92
            }
        ]
        mock_get_service.return_value = mock_service

        # Mock AudioSegment
        mock_audio = Mock()
        mock_audio.__getitem__ = Mock(return_value=mock_audio)
        mock_audio.export = Mock()
        mock_audio_segment.from_wav.return_value = mock_audio

        segments = [
            {'start': 0.0, 'end': 2.0, 'speaker': 'SPEAKER_00', 'text': 'Hello'}
        ]

        results = identify_speakers_from_segments('user123', 'fake_path.wav', segments)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['speaker_name'], 'John Doe')
        self.assertEqual(results[0]['person_id'], 'spk123')

    @patch('utils.speaker_identification.get_speaker_service')
    @patch('utils.speaker_identification.AudioSegment')
    def test_identify_unknown_speaker(self, mock_audio_segment, mock_get_service):
        """Test handling of unknown speakers."""
        # Mock the service to return no matches
        mock_service = Mock()
        mock_service.enabled = True
        mock_service.identify_speaker.return_value = []
        mock_get_service.return_value = mock_service

        # Mock AudioSegment
        mock_audio = Mock()
        mock_audio.__getitem__ = Mock(return_value=mock_audio)
        mock_audio.export = Mock()
        mock_audio_segment.from_wav.return_value = mock_audio

        segments = [
            {'start': 0.0, 'end': 2.0, 'speaker': 'SPEAKER_00', 'text': 'Hello'},
            {'start': 2.0, 'end': 4.0, 'speaker': 'SPEAKER_01', 'text': 'Hi'}
        ]

        results = identify_speakers_from_segments('user123', 'fake_path.wav', segments)

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['speaker_name'], 'Unknown_0')
        self.assertEqual(results[1]['speaker_name'], 'Unknown_1')

    @patch('utils.speaker_identification.get_speaker_service')
    @patch('utils.speaker_identification.AudioSegment')
    def test_speaker_caching(self, mock_audio_segment, mock_get_service):
        """Test that same speaker_id uses cached result."""
        # Mock the service
        mock_service = Mock()
        mock_service.enabled = True
        mock_service.identify_speaker.return_value = [
            {
                'speaker_id': 'spk123',
                'speaker_name': 'John Doe',
                'similarity_score': 0.92
            }
        ]
        mock_get_service.return_value = mock_service

        # Mock AudioSegment
        mock_audio = Mock()
        mock_audio.__getitem__ = Mock(return_value=mock_audio)
        mock_audio.export = Mock()
        mock_audio_segment.from_wav.return_value = mock_audio

        # Same speaker for both segments
        segments = [
            {'start': 0.0, 'end': 2.0, 'speaker': 'SPEAKER_00', 'text': 'Hello'},
            {'start': 2.0, 'end': 4.0, 'speaker': 'SPEAKER_00', 'text': 'World'}
        ]

        results = identify_speakers_from_segments('user123', 'fake_path.wav', segments)

        # Should only call identify_speaker once due to caching
        self.assertEqual(mock_service.identify_speaker.call_count, 1)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['speaker_name'], 'John Doe')
        self.assertEqual(results[1]['speaker_name'], 'John Doe')


if __name__ == '__main__':
    unittest.main()
