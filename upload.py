#!/usr/bin/env python3
"""Upload out/<slug>.mp4 to YouTube via the Data API v3 (resumable upload).

Needs env vars: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
(OAuth scope: https://www.googleapis.com/auth/youtube.upload).
Usage: python3 upload.py out/black-holes.json [--public]
Unverified API projects force uploads to private; verify the project to publish.
"""
import json, os, sys
from pathlib import Path
import requests

CA = "/root/.ccr/ca-bundle.crt"
VERIFY = CA if os.path.exists(CA) else True


def token():
    if os.environ.get("YT_ACCESS_TOKEN"):
        return os.environ["YT_ACCESS_TOKEN"]
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"},
        timeout=30, verify=VERIFY)
    r.raise_for_status()
    return r.json()["access_token"]


def main(meta_path, public):
    meta = json.loads(Path(meta_path).read_text())
    body = {"snippet": {"title": meta["title"], "description": meta["description"],
                        "tags": meta["tags"], "categoryId": "27"},
            "status": {"privacyStatus": "public" if public else "private",
                       "selfDeclaredMadeForKids": False}}
    auth = {"Authorization": f"Bearer {token()}"}
    data = Path(meta["video"]).read_bytes()
    init = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={**auth, "Content-Type": "application/json", "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(len(data))},
        json=body, timeout=30, verify=VERIFY)
    init.raise_for_status()
    up = requests.put(init.headers["Location"], data=data, headers={"Content-Type": "video/mp4"},
                      timeout=600, verify=VERIFY)
    up.raise_for_status()
    vid = up.json()["id"]
    print("uploaded https://youtube.com/watch?v=" + vid)


if __name__ == "__main__":
    main(sys.argv[1], "--public" in sys.argv)
