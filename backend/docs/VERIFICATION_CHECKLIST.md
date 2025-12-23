# Speaker Identification System - Verification Checklist

## Pre-requisites
- [ ] Firebase/Firestore access configured
- [ ] Pinecone API key and index configured
- [ ] SpeechBrain model available (no gated access required)
- [ ] Test audio files available (2+ different speakers, 3+ seconds each)
- [ ] Backend server running on `http://localhost:8000`
- [ ] Authentication token available (`TEST_AUTH_TOKEN` or Firebase token)

## Phase 1: Schema Verification

### Firestore Person Schema
- [ ] Create a test person: `POST /v1/people` with just name
- [ ] Verify new fields exist with defaults:
  - [ ] `speaker_id: null` or not present
  - [ ] `speaker_enrolled: false`
  - [ ] `enrollment_method: null` or not present
  - [ ] `enrollment_date: null` or not present

### Pinecone Metadata
- [ ] After enrollment, query Pinecone directly to verify metadata:
  - [ ] `speaker_id` present
  - [ ] `speaker_name` present
  - [ ] `person_id` present (NEW - links to Firestore)
  - [ ] `user_id` present
  - [ ] `enrollment_method` present (NEW - 'manual' or 'auto_text')

## Phase 2: Manual Enrollment

### Enroll New Person
```bash
curl -X POST http://localhost:8000/v1/speakers/enroll-person \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=TestUser" \
  -F "audio_file=@test_audio.wav"
```

Expected Response:
```json
{
  "success": true,
  "person_id": "uuid-here",
  "speaker_id": "uuid-here",
  "name": "TestUser",
  "is_new_person": true,
  "message": "Voice profile created and linked to new person 'TestUser'"
}
```

- [ ] Returns 200 with `person_id` and `speaker_id`
- [ ] Firestore person updated with `speaker_id`
- [ ] Firestore person has `speaker_enrolled: true`
- [ ] Pinecone vector created with `person_id` in metadata
- [ ] Can query person by `speaker_id` in Firestore

### Enroll Existing Person
- [ ] First create person without enrollment (via `/v1/people` or Firestore)
- [ ] Then enroll with `person_id` parameter:
```bash
curl -X POST http://localhost:8000/v1/speakers/enroll-person \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=TestUser" \
  -F "person_id=existing-person-id" \
  -F "audio_file=@test_audio.wav"
```
- [ ] Verify links established correctly
- [ ] Person record shows `speaker_enrolled: true`

### Re-enrollment (Overwrite)
- [ ] Enroll a person first
- [ ] Re-enroll with same `person_id`:
```bash
curl -X POST http://localhost:8000/v1/speakers/enroll-person \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=TestUser" \
  -F "person_id=existing-person-id" \
  -F "audio_file=@new_audio.wav"
```
- [ ] Old speaker profile deleted from Pinecone
- [ ] New speaker profile created
- [ ] Person record updated with new `speaker_id`

### Error Cases
- [ ] Invalid audio format returns 400
- [ ] Missing name returns 400
- [ ] Non-existent `person_id` returns 404
- [ ] Already enrolled person (without `person_id`) returns 409
- [ ] Service disabled returns 503

## Phase 3: Speaker Identification

### Basic Identification
```bash
curl -X POST http://localhost:8000/v1/speakers/identify \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@test_audio.wav"
```

Expected Response:
```json
{
  "speaker_id": "uuid-here",
  "speaker_name": "TestUser",
  "similarity_score": 0.92,
  "identified": true
}
```

- [ ] Returns `speaker_name` matching enrolled person
- [ ] Confidence score (`similarity_score`) >= 0.85
- [ ] `person_id` can be retrieved from `speaker_id` via Firestore

### Cross-Speaker Test
- [ ] Enroll Speaker A with `alice_audio.wav`
- [ ] Enroll Speaker B with `bob_audio.wav` (different person)
- [ ] Test with Speaker A audio → returns "Speaker A" (or Alice's name)
- [ ] Test with Speaker B audio → returns "Speaker B" (or Bob's name)
- [ ] Test with unknown speaker → returns `identified: false` or no match

### Identification with Shared Speakers
- [ ] User A enrolls Speaker X
- [ ] User A shares Speaker X with User B
- [ ] User B identifies using Speaker X audio → returns Speaker X
- [ ] Verify `is_shared: true` in response metadata

## Phase 4: Auto-Learning

### Text Detection Trigger
- [ ] Start conversation (WebSocket `/v4/listen`)
- [ ] Send segment with text "My name is AutoTestUser"
- [ ] Verify in logs:
  - [ ] Text detection found "AutoTestUser"
  - [ ] Person created in Firestore
  - [ ] Speaker enrolled in Pinecone
  - [ ] Links established (`person_id` ↔ `speaker_id`)
- [ ] Verify can identify in subsequent segments:
  - [ ] Same speaker in next segment → identified as "AutoTestUser"
  - [ ] Check logs for "Auto-enrolled AutoTestUser from text detection"

### Skip Already Enrolled
- [ ] With enrolled speaker "Alice", send segment with "My name is Alice"
- [ ] Verify no duplicate enrollment:
  - [ ] Log shows "Already enrolled, skipping"
  - [ ] Original enrollment preserved
  - [ ] No new `speaker_id` created
  - [ ] Same `person_id` used

### Auto-Learn Audio Duration Check
- [ ] Send segment with "My name is ShortAudio" but audio < 2 seconds
- [ ] Verify auto-learn skipped:
  - [ ] Log shows "Audio too short"
  - [ ] No enrollment attempted

## Phase 5: Caching

### Conversation Cache
- [ ] Start conversation (WebSocket)
- [ ] Identify speaker in segment 1 (via voice or text)
- [ ] Same speaker in segment 2 (same `speaker_id` from STT)
- [ ] Verify: Segment 2 uses cache (check logs for "using cached" or no Pinecone query)
- [ ] Verify: Response time faster for segment 2

### Preloading
- [ ] Enroll 3+ speakers manually
- [ ] Start new conversation (WebSocket)
- [ ] Check logs for "Preloaded X speakers for user {uid}"
- [ ] First identification should be fast:
  - [ ] Check logs for "Matched speaker using preloaded cache"
  - [ ] No Pinecone query for enrolled speakers
  - [ ] Falls back to Pinecone only for new/unmatched speakers

### Preloaded vs Pinecone Fallback
- [ ] Preload enrolled speakers
- [ ] Identify with enrolled speaker → uses preloaded (fast)
- [ ] Identify with new speaker → falls back to Pinecone query
- [ ] Verify both work correctly

## Phase 6: Complete Flow Test

### End-to-End Scenario
1. [ ] Fresh user, no enrolled speakers
2. [ ] Manual enroll "Alice" with `alice_audio.wav`
   - [ ] Verify `person_id` and `speaker_id` returned
   - [ ] Verify Firestore person created
   - [ ] Verify Pinecone vector created
3. [ ] Start conversation (WebSocket)
   - [ ] Check logs: "Preloaded 1 speakers"
4. [ ] Segment from Alice → identified as "Alice"
   - [ ] Check logs: "Matched speaker using preloaded cache"
   - [ ] Response includes `person_id`
5. [ ] Segment with "My name is Bob" from `bob_audio.wav`
   - [ ] Check logs: "Auto-learning speaker: Bob"
   - [ ] Verify Bob auto-enrolled
   - [ ] Verify person created in Firestore
6. [ ] Later segment from Bob → identified as "Bob"
   - [ ] Uses conversation cache or preloaded
7. [ ] End conversation
8. [ ] Start NEW conversation
   - [ ] Check logs: "Preloaded 2 speakers" (Alice + Bob)
9. [ ] Segment from Bob → still identified as "Bob" (cross-convo persistence)
   - [ ] Uses preloaded cache
10. [ ] Segment from Alice → still identified as "Alice"
    - [ ] Uses preloaded cache

### Cross-Conversation Persistence
- [ ] Enroll speaker in Conversation 1
- [ ] End Conversation 1
- [ ] Start Conversation 2
- [ ] Same speaker speaks → identified correctly
- [ ] Verify preloading includes speaker from previous conversation

## Phase 7: Error Handling & Edge Cases

### Service Disabled
- [ ] Set `ENABLE_SPEAKER_IDENTIFICATION=false`
- [ ] Restart backend
- [ ] Enrollment returns 503
- [ ] Identification returns empty/disabled response
- [ ] Text detection still works (doesn't require service)

### Invalid Audio
- [ ] Too short audio (< 2 seconds) → handled gracefully
- [ ] Invalid format → returns 400
- [ ] Corrupted audio → handled gracefully

### Network Issues
- [ ] Pinecone unavailable → graceful degradation
- [ ] Firestore unavailable → enrollment fails gracefully
- [ ] Logs show clear error messages

## Phase 8: Performance

### Latency
- [ ] Preloaded identification: < 50ms
- [ ] Pinecone query: < 500ms
- [ ] Auto-learning: < 2s (background)
- [ ] Batch identification: < 1s per segment

### Throughput
- [ ] Can handle 10+ concurrent conversations
- [ ] Preloading doesn't block conversation start
- [ ] Cache reduces Pinecone queries by 80%+ for enrolled speakers

## Cleanup
- [ ] Delete test persons from Firestore:
```python
from database.users import delete_person
delete_person(uid, person_id)
```
- [ ] Delete test speakers from Pinecone:
```python
from utils.speaker_identification import get_speaker_service
speaker_service = get_speaker_service()
speaker_service.delete_speaker(uid, speaker_id)
```
- [ ] Remove test audio files
- [ ] Clear any test conversation data

## Sign-off
- [ ] All tests passing
- [ ] No errors in logs
- [ ] Performance targets met
- [ ] Documentation updated
- [ ] Ready for PR

---

## Quick Test Commands

### Manual Enrollment
```bash
# Set your auth token
export TOKEN="your-firebase-auth-token"

# Enroll a speaker
curl -X POST http://localhost:8000/v1/speakers/enroll-person \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=TestSpeaker" \
  -F "audio_file=@tests/Chandan_sample.wav"
```

### Identify Speaker
```bash
curl -X POST http://localhost:8000/v1/speakers/identify \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@tests/Chandan_sample.wav"
```

### Check Service Status
```bash
curl -X GET http://localhost:8000/v1/speakers/status \
  -H "Authorization: Bearer $TOKEN"
```

### Run E2E Tests
```bash
# With pytest
pytest backend/tests/test_e2e_speaker_identification.py -v

# Or directly
python backend/tests/test_e2e_speaker_identification.py
```

---

**Date:** ___________

**Tester:** ___________

**Notes:**
- Any issues encountered:
- Performance observations:
- Recommendations:

