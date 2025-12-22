# 🚀 Quick Start Guide - Speaker Identification

Get the speaker identification feature up and running in 5 minutes!

## ⚡ Quick Setup (5 Steps)

### Step 1: Get API Keys

```bash
# Pinecone (for vector storage)
# → Sign up at https://www.pinecone.io/
# → Create API key from dashboard

# HuggingFace (for Pyannote model)
# → Sign up at https://huggingface.co/
# → Accept license: https://huggingface.co/pyannote/embedding
# → Create token: https://huggingface.co/settings/tokens
```

### Step 2: Update .env File

```bash
cd /Users/chandannooli/Documents/dev/OMI/omi/backend

# Add these lines to your .env file:
echo "ENABLE_SPEAKER_IDENTIFICATION=true" >> .env
echo "PINECONE_API_KEY=your_pinecone_key_here" >> .env
echo "PINECONE_ENVIRONMENT=us-east-1" >> .env
echo "HUGGINGFACE_TOKEN=your_hf_token_here" >> .env
echo "SPEAKER_SIMILARITY_THRESHOLD=0.85" >> .env
```

### Step 3: Install Dependencies (Already Done!)

All dependencies are already in `requirements.txt`:
- ✅ pyannote.audio==3.3.1
- ✅ pinecone==7.3.0
- ✅ torch==2.4.0

No additional `pip install` needed!

### Step 4: Start Backend Server

```bash
# Activate virtual environment
source venv/bin/activate

# Start server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The Pinecone index will be created automatically on first use.

### Step 5: Test It!

```bash
# Check service status
curl http://localhost:8000/v1/speakers/status \
  -H "Authorization: Bearer YOUR_AUTH_TOKEN"

# Should return:
# {
#   "enabled": true,
#   "threshold": 0.85,
#   "user_id": "..."
# }
```

---

## 🎯 Usage Examples

### Enroll a Speaker

```bash
# Prepare a WAV file with speaker's voice (3-10 seconds, 16kHz recommended)
# Then enroll:

curl -X POST "http://localhost:8000/v1/speakers/enroll" \
  -H "Authorization: Bearer YOUR_AUTH_TOKEN" \
  -F "speaker_name=John Doe" \
  -F "file=@john_voice_sample.wav"

# Response:
# {
#   "speaker_id": "abc-123-def-456",
#   "speaker_name": "John Doe",
#   "user_id": "user_123",
#   "message": "Successfully enrolled speaker 'John Doe'"
# }
```

### Identify a Speaker

```bash
curl -X POST "http://localhost:8000/v1/speakers/identify" \
  -H "Authorization: Bearer YOUR_AUTH_TOKEN" \
  -F "file=@unknown_voice.wav"

# Response (if match found):
# {
#   "speaker_id": "abc-123-def-456",
#   "speaker_name": "John Doe",
#   "similarity_score": 0.92,
#   "identified": true
# }

# Response (if no match):
# {
#   "speaker_id": null,
#   "speaker_name": "Unknown",
#   "similarity_score": null,
#   "identified": false
# }
```

### Delete a Speaker

```bash
curl -X DELETE "http://localhost:8000/v1/speakers/abc-123-def-456" \
  -H "Authorization: Bearer YOUR_AUTH_TOKEN"

# Response:
# {
#   "message": "Successfully deleted speaker abc-123-def-456"
# }
```

---

## 🎤 Audio File Requirements

### For Best Results:

- **Format**: WAV (uncompressed)
- **Sample Rate**: 16kHz (recommended)
- **Channels**: Mono
- **Duration**:
  - Enrollment: 3-10 seconds of clear speech
  - Identification: 1+ seconds
- **Quality**: Clear speech, minimal background noise

### Quick Audio Conversion (if needed):

```bash
# Convert any audio to correct format using ffmpeg:
ffmpeg -i input.mp3 -ar 16000 -ac 1 output.wav
```

---

## 🔍 Troubleshooting

### Problem: "Speaker identification service is not enabled"

**Solution**:
```bash
# Check .env file has:
ENABLE_SPEAKER_IDENTIFICATION=true

# Restart server after changing .env
```

### Problem: "Failed to initialize speaker identification service"

**Possible causes**:
1. Missing HUGGINGFACE_TOKEN
2. Didn't accept Pyannote license
3. Missing PINECONE_API_KEY
4. Network connectivity issue

**Solution**:
```bash
# 1. Verify tokens are set:
cat .env | grep TOKEN

# 2. Accept license:
# Visit: https://huggingface.co/pyannote/embedding
# Click "Agree and access repository"

# 3. Check server logs for specific error
```

### Problem: Low identification accuracy

**Solutions**:
```bash
# 1. Use higher quality audio samples
# 2. Enroll with longer samples (5-10 seconds)
# 3. Lower the threshold (in .env):
SPEAKER_SIMILARITY_THRESHOLD=0.80

# 4. Re-enroll speakers with better audio
```

---

## 🧪 Testing

### Run Unit Tests

```bash
cd /Users/chandannooli/Documents/dev/OMI/omi/backend

# Run all speaker identification tests
python3 -m pytest tests/test_speaker_identification.py -v

# Expected output:
# ================ 15 passed in 0.45s ================
```

### Manual Testing Flow

```bash
# 1. Check status
curl http://localhost:8000/v1/speakers/status -H "Authorization: Bearer TOKEN"

# 2. Enroll yourself
curl -X POST http://localhost:8000/v1/speakers/enroll \
  -H "Authorization: Bearer TOKEN" \
  -F "speaker_name=Your Name" \
  -F "file=@your_voice.wav"

# 3. Test identification with another sample
curl -X POST http://localhost:8000/v1/speakers/identify \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@your_voice2.wav"

# Should identify you correctly!
```

---

## 📊 What Gets Fixed

### Issue #2623: 4-Speaker Problem
✅ **Fixed!** Even if Deepgram diarization returns SPEAKER_00, SPEAKER_01, SPEAKER_02, SPEAKER_03 for a 2-person conversation, the voice embeddings will correctly identify them as 2 unique speakers.

### Issue #2703: Speaker Persistence
✅ **Fixed!** Once you enroll "John Doe" with a voice sample, he'll be automatically identified as "John Doe" in all future conversations. No more SPEAKER_00/SPEAKER_01!

---

## 📚 Next Steps

1. **Read Full Setup Guide**: [SPEAKER_IDENTIFICATION_SETUP.md](SPEAKER_IDENTIFICATION_SETUP.md)
2. **Review Implementation**: [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md)
3. **Check Test Cases**: [tests/test_speaker_identification.py](tests/test_speaker_identification.py)

---

## 🎉 Success Checklist

- [ ] Got Pinecone API key
- [ ] Got HuggingFace token
- [ ] Accepted Pyannote license
- [ ] Updated .env file
- [ ] Started server successfully
- [ ] `/v1/speakers/status` returns `"enabled": true`
- [ ] Enrolled first speaker
- [ ] Successfully identified speaker
- [ ] Ran unit tests (15/15 passed)

**If all checked, you're ready to go! 🚀**

---

**Questions?** Check [SPEAKER_IDENTIFICATION_SETUP.md](SPEAKER_IDENTIFICATION_SETUP.md) for detailed troubleshooting.
