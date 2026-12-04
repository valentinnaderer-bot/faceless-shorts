#!/usr/bin/env bash
# Rebuild the pipeline environment in a fresh container. Run from the project dir.
set -e
pip install -q piper-tts pillow requests
mkdir -p voices out scripts work
B=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high
[ -f voices/en_US-ryan-high.onnx ] || curl -sSfL -o voices/en_US-ryan-high.onnx $B/en_US-ryan-high.onnx
[ -f voices/en_US-ryan-high.onnx.json ] || curl -sSfL -o voices/en_US-ryan-high.onnx.json $B/en_US-ryan-high.onnx.json
which ffmpeg >/dev/null || { echo "ffmpeg missing"; exit 1; }
echo "setup ok"
