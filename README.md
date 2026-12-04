# Faceless Shorts

Daily space & science YouTube Shorts: Piper TTS (offline) + ffmpeg + NASA images, uploaded as **private**.

- `make_video.py scripts/<slug>.json` builds `out/<slug>.mp4` (karaoke captions, ambient music, NASA photos with slow zoom).
- `upload.py out/<slug>.json` uploads privately (needs `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`).
- `topics.json` is the topic queue; the daily job picks `topics[(today - start_date) % len]`.
- `setup.sh` installs dependencies and the Piper voice.

No credentials live in this repo; they come from the environment.
