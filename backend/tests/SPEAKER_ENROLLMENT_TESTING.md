# Speaker Enrollment Testing Guide

Complete guide for testing the speaker identification enrollment feature.

## Quick Start

### 1. Set Environment Variables

```bash
# Required for backend
export ENABLE_SPEAKER_IDENTIFICATION=true
export PINECONE_API_KEY=your_pinecone_key
export PINECONE_INDEX_NAME=omitest
export HUGGINGFACE_TOKEN=your_hf_token

# Required for testing
export TEST_AUTH_TOKEN=your_firebase_token
export API_BASE_URL=http://localhost:8000  # optional, defaults to localhost
```

### 2. Start Backend Server

```bash
cd /Users/chandannooli/Documents/dev/OMI/omi/backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Run Automated Test

```bash
# Basic enrollment test
python tests/test_speaker_enrollment.py \
  --audio path/to/sample.wav \
  --name "Rupak"

# With verification (requires --uid)
python tests/test_speaker_enrollment.py \
  --audio path/to/sample.wav \
  --name "Rupak" \
  --uid your-firebase-uid \
  --verify \
  --identify
```

---

## Testing Methods

### Method 1: Automated Python Script

**Advantages:**
- Comprehensive validation
- Can verify Firestore/Pinecone directly
- Includes identification test
- Saves results for debugging

**Usage:**
```bash
python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak" \
  --verify \
  --identify \
  --uid <your-user-id>
```

**Options:**
- `--audio PATH`: Path to WAV audio file (required)
- `--name NAME`: Speaker name (required)
- `--person-id ID`: Link to existing person (optional)
- `--uid UID`: User ID for database verification (optional)
- `--verify`: Verify Firestore and Pinecone after enrollment
- `--identify`: Test speaker identification after enrollment

### Method 2: Manual curl Commands

**Advantages:**
- Quick testing
- No additional dependencies
- Easy to modify
- Good for debugging API responses

**Usage:**
See [MANUAL_TEST_COMMANDS.md](./MANUAL_TEST_COMMANDS.md) for detailed curl examples.

Quick test:
```bash
export TOKEN="your-token"
curl -X POST "http://localhost:8000/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Rupak" \
  -F "audio_file=@sample.wav"
```

---

## Test Scenarios

### Scenario 1: New Person Enrollment

**Goal:** Create person and enroll voice

```bash
python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak"
```

**Expected:**
- ✅ Returns `person_id` and `speaker_id`
- ✅ `is_new_person: true`
- ✅ Firestore: person created with speaker_id
- ✅ Pinecone: speaker created with person_id

### Scenario 2: Existing Person Enrollment

**Goal:** Link voice to existing person

```bash
# First, get person_id from previous enrollment
PERSON_ID="person-uuid-from-previous-test"

python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak" \
  --person-id $PERSON_ID
```

**Expected:**
- ✅ Returns same `person_id`
- ✅ `is_new_person: false`
- ✅ Links to existing person

### Scenario 3: Duplicate Enrollment (409 Conflict)

**Goal:** Verify conflict detection

```bash
# Enroll same person twice
python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak"

# Try again (should fail)
python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak"
```

**Expected:**
- ❌ Second attempt returns 409 Conflict
- ✅ Error message includes existing speaker_id

### Scenario 4: Re-enrollment After Unenroll

**Goal:** Remove and re-add voice profile

```bash
# 1. Enroll
python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak"
# Note the speaker_id from response

# 2. Unenroll
curl -X DELETE "http://localhost:8000/v1/speakers/<speaker-id>" \
  -H "Authorization: Bearer $TOKEN"

# 3. Re-enroll with better audio
python tests/test_speaker_enrollment.py \
  --audio rupak_voice_better.wav \
  --name "Rupak"
```

**Expected:**
- ✅ Same person_id, new speaker_id
- ✅ Person record retained
- ✅ New voice profile created

### Scenario 5: Speaker Identification

**Goal:** Verify enrolled speaker can be identified

```bash
# 1. Enroll
python tests/test_speaker_enrollment.py \
  --audio rupak_voice.wav \
  --name "Rupak"

# 2. Identify using different audio sample
python tests/test_speaker_enrollment.py \
  --audio rupak_test.wav \
  --name "Rupak" \
  --identify
```

**Expected:**
- ✅ Identifies as "Rupak"
- ✅ Similarity score >= 0.85 (threshold)

---

## Verification Checklist

After enrollment, verify:

### Firestore Check
```python
# In Python shell or script
from google.cloud import firestore
db = firestore.Client()

person = db.collection('users').document(uid)\
  .collection('people').document(person_id).get()

assert person.exists
assert person.get('speaker_id') == expected_speaker_id
assert person.get('speaker_enrolled') == True
assert person.get('enrollment_method') == 'manual'
```

### Pinecone Check
```python
from pinecone import Pinecone
pc = Pinecone(api_key=PINECONE_API_KEY)
index = pc.Index(PINECONE_INDEX_NAME)

result = index.fetch(ids=[speaker_id], namespace=user_id)
metadata = result.vectors[speaker_id].metadata

assert metadata['person_id'] == expected_person_id
assert metadata['speaker_name'] == expected_name
assert metadata['enrollment_method'] == 'manual'
assert metadata['sample_count'] == 1
```

### API Response Check
```bash
# Enrollment response
{
  "success": true,                    # ✅
  "person_id": "uuid",                # ✅ Valid UUID
  "speaker_id": "uuid",               # ✅ Valid UUID
  "name": "Rupak",                    # ✅ Matches input
  "is_new_person": true/false,        # ✅ Correct
  "message": "Voice profile created..." # ✅ Clear message
}

# Identification response
{
  "speaker_id": "uuid",               # ✅ Matches enrollment
  "speaker_name": "Rupak",            # ✅ Correct name
  "similarity_score": 0.92,           # ✅ >= threshold
  "identified": true                  # ✅ True
}
```

---

## Common Issues

### Issue: "Speaker identification service is not enabled" (503)

**Solution:**
```bash
export ENABLE_SPEAKER_IDENTIFICATION=true
# Restart backend
```

### Issue: "Failed to extract embedding" (500)

**Possible Causes:**
- Audio too short (< 3 seconds)
- Audio quality poor
- Wrong format

**Solution:**
- Use WAV format, 16kHz, clear speech
- At least 3-5 seconds of speaking
- Minimal background noise

### Issue: Identification returns wrong person

**Possible Causes:**
- Similarity score below threshold
- Similar voices enrolled
- Poor audio quality

**Solution:**
- Re-enroll with clearer audio
- Increase sample_count by re-enrolling
- Adjust SPEAKER_SIMILARITY_THRESHOLD

### Issue: Firestore/Pinecone verification fails

**Possible Causes:**
- Wrong user_id
- Permissions issue
- Environment variables not set

**Solution:**
```bash
# Check credentials
export GOOGLE_APPLICATION_CREDENTIALS=path/to/service-account.json
export PINECONE_API_KEY=your_key

# Verify user ID
echo $TEST_UID
```

---

## Audio File Requirements

### Format
- **Preferred:** WAV (16kHz, mono)
- **Supported:** MP3, WAV
- **Codec:** PCM, AAC

### Quality
- **Duration:** 3-10 seconds (optimal)
- **Content:** Clear speech, single speaker
- **Background:** Minimal noise
- **Volume:** Normal speaking volume

### Sample Audio
For testing, you can:
1. Record using your device
2. Use existing conversation clips
3. Generate with text-to-speech (not recommended for production)

---

## Next Steps

After successful manual testing:

1. ✅ Commit all changes
2. ✅ Test with real user audio (Rupak, Chandan)
3. ✅ Implement auto-learning from text detection
4. ✅ Integrate into `/listen` endpoint
5. ✅ Add conversation-level caching
6. ✅ Test cross-conversation persistence

---

## Support

If tests fail:
1. Check backend logs: `tail -f backend.log`
2. Verify environment variables
3. Check Firestore/Pinecone dashboards
4. Review error responses for details
