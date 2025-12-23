#!/bin/bash
# Quick script to record speaker audio for enrollment

SPEAKER_NAME="${1:-Speaker}"
DURATION="${2:-5}"
OUTPUT_FILE="${SPEAKER_NAME// /_}_sample.wav"

echo "🎤 Recording $DURATION seconds for '$SPEAKER_NAME'..."
echo "   Speak clearly now!"
echo ""

# Record using ffmpeg (macOS)
ffmpeg -f avfoundation -i ":0" -ar 16000 -ac 1 -t "$DURATION" "$OUTPUT_FILE" -y 2>/dev/null

if [ $? -eq 0 ]; then
    echo "✅ Saved to: $OUTPUT_FILE"
    echo ""
    echo "Now enroll with:"
    echo "python tests/test_speaker_enrollment.py --audio $OUTPUT_FILE --name \"$SPEAKER_NAME\""
else
    echo "❌ Recording failed. Make sure ffmpeg is installed: brew install ffmpeg"
    exit 1
fi

