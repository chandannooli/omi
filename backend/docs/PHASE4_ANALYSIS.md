# Phase 4.1: Text Detection Flow Analysis

## Findings

### 1. Text Detection Location
**File:** `backend/routers/transcribe.py`  
**Line:** 1254-1266  
**Function:** Inside `stream_transcript_process()` async function

### 2. Current Code Block
```python
# Text-based detection for segments that still need identification
for segment in segments_needing_identification:
    if segment.id in suggested_segments:
        continue
    
    detected_name = detect_speaker_from_text(segment.text)
    if detected_name:
        person = user_db.get_person_by_name(uid, detected_name)
        person_id = person['id'] if person else ''
        _send_message_event(
            SpeakerLabelSuggestionEvent(
                speaker_id=segment.speaker_id,
                person_id=person_id,
                person_name=detected_name,
                segment_id=segment.id,
            )
        )
        suggested_segments.add(segment.id)
```

### 3. Available Variables at Detection Point

✅ **Available:**
- `uid` - User ID (available in outer scope)
- `segment.text` - Transcript text
- `segment.start` - Segment start time (float, seconds)
- `segment.end` - Segment end time (float, seconds)
- `segment.speaker_id` - Generic speaker ID (e.g., "SPEAKER_0")
- `segment.id` - Segment ID
- `current_conversation_id` - Available in outer scope (line 1170)
- `session_id` - Available in outer scope

⚠️ **Not directly available (but can be obtained):**
- `segment_audio` - Need to extract from audio file (see below)
- `audio_file_path` - Available via `get_conversation_recording_if_exists()` (line 1174)

### 4. Audio Extraction Pattern

The code already extracts segment audio for voice identification (lines 1172-1196):

```python
from utils.other.storage import get_conversation_recording_if_exists
from pydub import AudioSegment as PydubAudioSegment

audio_file_path = get_conversation_recording_if_exists(uid, current_conversation_id)

if audio_file_path:
    # Load full audio once
    full_audio = PydubAudioSegment.from_wav(audio_file_path)
    
    # Extract segment audio
    start_ms = int(segment.start * 1000)
    end_ms = int(segment.end * 1000)
    segment_audio = full_audio[start_ms:end_ms]
    
    # Convert to WAV bytes
    buffer = io.BytesIO()
    segment_audio.export(buffer, format='wav')
    audio_bytes = buffer.getvalue()
```

**Pattern:** Use the same approach for auto-learning - extract segment audio from the conversation recording file.

### 5. Context

- **WebSocket Handler:** `_listen()` function (line 147)
- **Processing Function:** `stream_transcript_process()` (nested async function)
- **Event System:** Uses `_send_message_event()` to send `SpeakerLabelSuggestionEvent`
- **Imports Needed:**
  - `from utils.auto_learn_speaker import auto_learn_from_segment, should_auto_learn`
  - `from utils.other.storage import get_conversation_recording_if_exists`
  - `from pydub import AudioSegment`
  - `import io`

### 6. Flow Summary

1. Segments are processed in batches (`conversation.transcript_segments[starts:ends]`)
2. Voice identification happens first (lines 1167-1247)
3. Text detection happens for remaining segments (lines 1249-1266)
4. Audio file is available via `get_conversation_recording_if_exists()`
5. Audio file is deleted after voice identification (line 1237-1240)

### 7. Integration Point

**Best location:** Right after text detection (line 1255), before sending the suggestion event.

**Approach:**
- Extract segment audio using the same pattern as voice identification
- Call `auto_learn_from_segment()` with the audio bytes
- Continue with existing suggestion event flow

### 8. Considerations

⚠️ **Audio File Lifecycle:**
- Audio file exists during the processing loop
- File is deleted after voice identification batch (line 1237)
- Need to extract segment audio BEFORE file deletion OR keep file until text detection completes

✅ **Solution:**
- Extract segment audio during text detection loop
- Use same `audio_file_path` if still available
- If file deleted, skip auto-learning (graceful degradation)

