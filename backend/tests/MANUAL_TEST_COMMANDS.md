# Manual Testing Commands for Speaker Enrollment

Quick reference for testing speaker enrollment endpoints with curl.

## Prerequisites

```bash
# Set your auth token
export TOKEN="your-firebase-auth-token-here"

# Set base URL (default: localhost)
export BASE_URL="http://localhost:8000"
```

## 1. Enroll New Person

Enroll a speaker and create a new person record:

```bash
curl -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Rupak" \
  -F "audio_file=@path/to/rupak_voice.wav"
```

**Expected Response (201 Created):**
```json
{
  "success": true,
  "person_id": "person-uuid-123",
  "speaker_id": "speaker-uuid-456",
  "name": "Rupak",
  "is_new_person": true,
  "message": "Voice profile created and linked to new person 'Rupak'"
}
```

## 2. Enroll to Existing Person

Link a voice profile to an existing person:

```bash
curl -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Chandan" \
  -F "person_id=existing-person-uuid" \
  -F "audio_file=@chandan_voice.wav"
```

**Expected Response (201 Created):**
```json
{
  "success": true,
  "person_id": "existing-person-uuid",
  "speaker_id": "speaker-uuid-789",
  "name": "Chandan",
  "is_new_person": false,
  "message": "Voice profile created and linked to existing person 'Chandan'"
}
```

## 3. Test Speaker Identification

Identify a speaker from audio:

```bash
curl -X POST "$BASE_URL/v1/speakers/identify" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@test_audio.wav"
```

**Expected Response (200 OK):**
```json
{
  "speaker_id": "speaker-uuid-456",
  "speaker_name": "Rupak",
  "similarity_score": 0.92,
  "identified": true
}
```

## 4. Unenroll Speaker (Remove Voice Profile)

Remove a voice profile while keeping the person:

```bash
curl -X DELETE "$BASE_URL/v1/speakers/speaker-uuid-456" \
  -H "Authorization: Bearer $TOKEN"
```

**Expected Response (200 OK):**
```json
{
  "success": true,
  "person_id": "person-uuid-123",
  "speaker_id": "speaker-uuid-456",
  "message": "Voice profile removed for 'Rupak'. Person record retained."
}
```

## 5. Get Speaker Service Status

Check if speaker identification is enabled:

```bash
curl -X GET "$BASE_URL/v1/speakers/status" \
  -H "Authorization: Bearer $TOKEN"
```

**Expected Response (200 OK):**
```json
{
  "enabled": true,
  "threshold": 0.85,
  "user_id": "your-user-id"
}
```

---

## Error Scenarios

### 400 - Invalid Audio Format

```bash
curl -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Test" \
  -F "audio_file=@invalid.txt"
```

Response:
```json
{
  "detail": "Invalid audio type: text/plain. Supported: WAV, MP3"
}
```

### 409 - Person Already Enrolled

Trying to enroll when person already has a voice profile:

```bash
curl -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Rupak" \
  -F "audio_file=@sample.wav"
```

Response (if Rupak already enrolled):
```json
{
  "detail": "Person 'Rupak' already has an enrolled voice profile. Use person_id 'person-uuid-123' or unenroll first."
}
```

### 404 - Person Not Found

```bash
curl -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Test" \
  -F "person_id=non-existent-id" \
  -F "audio_file=@sample.wav"
```

Response:
```json
{
  "detail": "Person with ID 'non-existent-id' not found"
}
```

---

## Testing Workflow

### Full Flow Test

```bash
# 1. Enroll Rupak
RUPAK_RESULT=$(curl -s -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Rupak" \
  -F "audio_file=@rupak_voice.wav")

echo "Enrollment: $RUPAK_RESULT"

# Extract IDs (requires jq)
PERSON_ID=$(echo $RUPAK_RESULT | jq -r '.person_id')
SPEAKER_ID=$(echo $RUPAK_RESULT | jq -r '.speaker_id')

echo "Person ID: $PERSON_ID"
echo "Speaker ID: $SPEAKER_ID"

# 2. Test identification
curl -X POST "$BASE_URL/v1/speakers/identify" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@rupak_test.wav"

# 3. Unenroll
curl -X DELETE "$BASE_URL/v1/speakers/$SPEAKER_ID" \
  -H "Authorization: Bearer $TOKEN"

# 4. Re-enroll to same person
curl -X POST "$BASE_URL/v1/speakers/enroll-person" \
  -H "Authorization: Bearer $TOKEN" \
  -F "name=Rupak" \
  -F "person_id=$PERSON_ID" \
  -F "audio_file=@rupak_voice_2.wav"
```

---

## Notes

- **Audio Format**: WAV or MP3, at least 3 seconds of clear speech
- **Sample Rate**: 16kHz recommended for best results
- **File Size**: Minimum ~1KB, typical 3-10 seconds = 100KB-500KB
- **Auth Token**: Get from Firebase Authentication, valid for your user
- **Base URL**: Use `https://your-domain.com` for production

---

## Troubleshooting

### "Speaker identification service is not enabled" (503)

Set environment variable:
```bash
export ENABLE_SPEAKER_IDENTIFICATION=true
```

### "Failed to extract embedding" (500)

- Check audio quality (clear speech, no background noise)
- Ensure audio is at least 3 seconds
- Try different audio sample

### "Authorization failed" (401)

- Check your auth token is valid
- Token format: `Bearer <your-firebase-token>`
- Get fresh token from Firebase Auth

### Connection refused

- Ensure backend is running: `uvicorn main:app --reload`
- Check port: default is 8000
- Verify BASE_URL is correct
