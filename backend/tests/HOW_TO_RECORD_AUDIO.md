# How to Record Audio for Speaker Enrollment

## Quick Options (macOS)

### Option 1: QuickTime Player (Easiest)
1. Open **QuickTime Player** (built-in macOS app)
2. Go to **File → New Audio Recording**
3. Click the red record button
4. Speak clearly for **at least 3-5 seconds**
5. Click stop
6. Go to **File → Export As → Audio Only**
7. Save as **WAV format** (or convert MP4 to WAV)

### Option 2: Terminal with `rec` (SoX)
```bash
# Install SoX if not installed
brew install sox

# Record 5 seconds of audio at 16kHz mono
rec -r 16000 -c 1 -t wav speaker_sample.wav trim 0 5

# Or record until you press Ctrl+C
rec -r 16000 -c 1 -t wav speaker_sample.wav
```

### Option 3: Terminal with `ffmpeg`
```bash
# Install ffmpeg if not installed
brew install ffmpeg

# Record 5 seconds at 16kHz mono
ffmpeg -f avfoundation -i ":0" -ar 16000 -ac 1 -t 5 speaker_sample.wav

# Or record until you press 'q'
ffmpeg -f avfoundation -i ":0" -ar 16000 -ac 1 speaker_sample.wav
```

### Option 4: Python Script (Automated)
Create a simple Python script to record:

```python
import sounddevice as sd
import soundfile as sf
import numpy as np

# Record settings
sample_rate = 16000
duration = 5  # seconds
channels = 1

print("Recording... Speak now!")
audio = sd.rec(int(duration * sample_rate), 
               samplerate=sample_rate, 
               channels=channels, 
               dtype='int16')
sd.wait()  # Wait until recording is finished

# Save as WAV
sf.write('speaker_sample.wav', audio, sample_rate)
print("Saved to speaker_sample.wav")
```

**Install dependencies:**
```bash
pip install sounddevice soundfile numpy
```

### Option 5: Online Tools
- Use online voice recorders (search "online voice recorder")
- Export as WAV format
- Make sure it's at least 3 seconds

### Option 6: Use Your Phone
1. Record audio on your phone (Voice Memos app)
2. Transfer to your Mac
3. Convert to WAV if needed:
   ```bash
   ffmpeg -i recording.m4a -ar 16000 -ac 1 speaker_sample.wav
   ```

## Audio Requirements

- **Format**: WAV or MP3 (WAV preferred)
- **Duration**: At least 3 seconds (5+ seconds recommended)
- **Sample Rate**: 16kHz recommended (but will be auto-converted)
- **Channels**: Mono (1 channel) preferred
- **Quality**: Clear speech, minimal background noise

## Testing Your Recording

After recording, test it works:

```bash
# Check file info
file speaker_sample.wav

# Play it back (macOS)
afplay speaker_sample.wav

# Or with ffplay
ffplay speaker_sample.wav
```

## Quick Test Script

Save this as `record_speaker.py`:

```python
#!/usr/bin/env python3
"""Quick script to record speaker audio for enrollment"""

import sounddevice as sd
import soundfile as sf
import sys

def record_speaker(name: str, duration: int = 5):
    """Record speaker audio"""
    sample_rate = 16000
    channels = 1
    
    filename = f"{name.lower().replace(' ', '_')}_sample.wav"
    
    print(f"\n🎤 Recording {duration} seconds for '{name}'...")
    print("   Speak clearly now!")
    
    try:
        audio = sd.rec(
            int(duration * sample_rate),
            samplerate=sample_rate,
            channels=channels,
            dtype='int16'
        )
        sd.wait()
        
        sf.write(filename, audio, sample_rate)
        print(f"✅ Saved to: {filename}")
        print(f"\nNow enroll with:")
        print(f"python tests/test_speaker_enrollment.py --audio {filename} --name \"{name}\"")
        
        return filename
    except Exception as e:
        print(f"❌ Error: {e}")
        print("Install dependencies: pip install sounddevice soundfile")
        return None

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python record_speaker.py <speaker_name> [duration_seconds]")
        print("Example: python record_speaker.py \"John Doe\" 5")
        sys.exit(1)
    
    name = sys.argv[1]
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    
    record_speaker(name, duration)
```

**Usage:**
```bash
# Install dependencies
pip install sounddevice soundfile numpy

# Record 5 seconds
python record_speaker.py "John Doe" 5

# Record 10 seconds
python record_speaker.py "John Doe" 10
```

## Recommended Workflow

1. **Record** using QuickTime or terminal
2. **Test** playback to ensure quality
3. **Enroll** using the test script:
   ```bash
   python tests/test_speaker_enrollment.py \
     --audio speaker_sample.wav \
     --name "John Doe" \
     --verify \
     --identify
   ```

## Tips for Best Results

- **Quiet environment**: Minimize background noise
- **Clear speech**: Speak naturally and clearly
- **Distance**: Stay 6-12 inches from microphone
- **Multiple samples**: Record 3-5 seconds of continuous speech
- **Consistent conditions**: Use same mic/environment for enrollment and identification

