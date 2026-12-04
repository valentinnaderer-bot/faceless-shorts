#!/usr/bin/env bash
# Rebuild the pipeline environment in a fresh container. Run from the project dir.
set -e
pip install -q kokoro-onnx soundfile pillow requests piper-tts faster-whisper
mkdir -p voices out scripts work
# Natural narration voice (Kokoro, am_michael)
K=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
[ -f voices/kokoro-v1.0.onnx ] || curl -sSfL --retry 3 -o voices/kokoro-v1.0.onnx $K/kokoro-v1.0.onnx
[ -f voices/voices-v1.0.bin ] || curl -sSfL --retry 3 -o voices/voices-v1.0.bin $K/voices-v1.0.bin
# Fallback voice (Piper)
B=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high
[ -f voices/en_US-ryan-high.onnx ] || curl -sSfL --retry 3 -o voices/en_US-ryan-high.onnx $B/en_US-ryan-high.onnx
[ -f voices/en_US-ryan-high.onnx.json ] || curl -sSfL --retry 3 -o voices/en_US-ryan-high.onnx.json $B/en_US-ryan-high.onnx.json
which ffmpeg >/dev/null || { echo "ffmpeg missing"; exit 1; }
echo "setup ok"
