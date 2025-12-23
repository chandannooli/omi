# HuggingFace Token Setup Guide

## Required Permissions

For downloading models (like `pyannote/embedding`), you only need:
- **Read** access (not write)
- The model agreement must be accepted on the HuggingFace website

## Step-by-Step: Create New Token

### 1. Go to HuggingFace Settings
Visit: https://huggingface.co/settings/tokens

### 2. Create New Token
1. Click **"New token"** button
2. Give it a name: `omi-speaker-identification` (or any name you like)
3. **Select "Read" permission** (this is enough for downloading models)
4. Click **"Generate token"**

### 4. Copy the Token
- Copy the token immediately (you won't see it again!)
- It will look like: `hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`

### 5. Accept Model Agreement
1. Visit: https://huggingface.co/pyannote/embedding
2. Make sure you're logged in
3. Click **"Agree and access repository"** or **"Accept"**
4. You should see: "You have been granted access to this model"

### 6. Update Your .env File
Add or update in `backend/.env`:
```bash
HUGGINGFACE_TOKEN=hf_your_new_token_here
```

### 7. Restart Backend
Restart your backend server to pick up the new token.

## Verify Token Works

Test the token:
```bash
python3 -c "
from huggingface_hub import whoami
import os
os.environ['HF_TOKEN'] = 'hf_your_new_token_here'
print(whoami())
"
```

Should print your HuggingFace username.

## Troubleshooting

### Token Not Working?
- Make sure you accepted the model agreement at https://huggingface.co/pyannote/embedding
- Check token hasn't expired
- Verify token has at least "Read" permission

### Still Getting Permission Errors?
- The cache directory issue is separate - we fixed that by using a custom cache dir
- Token permissions are for accessing HuggingFace Hub, not file system permissions

### Network Errors?
- Check internet connection
- Try accessing https://huggingface.co in browser
- Check if behind corporate firewall/proxy

