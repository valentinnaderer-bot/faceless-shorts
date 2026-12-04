#!/usr/bin/env python3
"""Contact sheet of NASA image candidates so a human/agent can pick the best photo.

Usage: python3 find_images.py "query" [N=12]   -> writes work/sheet_<query>.png and prints index/nasa_id/title.
Then put the chosen id into the scene:  {"text": "...", "nasa_id": "PIA12345"}
"""
import io, os, re, sys, random
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).parent))
from make_video import BAD, IMG_BAD, CA  # noqa

VERIFY = CA if os.path.exists(CA) else True


def main(query, n=12):
    from PIL import Image, ImageDraw
    r = requests.get("https://images-api.nasa.gov/search", params={"q": query, "media_type": "image"}, timeout=30, verify=VERIFY)
    items = r.json()["collection"]["items"]
    rows = []
    for it in items:
        m = it["data"][0]
        if BAD.search(m.get("title", "")) or IMG_BAD.search(m.get("title", "") + " " + (m.get("description", "") or "")[:300]):
            continue
        thumb = next((l["href"] for l in it.get("links", []) if l.get("render") == "image"), None)
        if thumb:
            rows.append((m["nasa_id"], m.get("title", ""), thumb))
        if len(rows) >= n:
            break
    cols, tw, th = 4, 270, 270
    sheet = Image.new("RGB", (cols * tw, ((len(rows) + cols - 1) // cols) * th), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    for i, (nid, title, thumb) in enumerate(rows):
        try:
            im = Image.open(io.BytesIO(requests.get(thumb.replace(" ", "%20"), timeout=30, verify=VERIFY).content)).convert("RGB")
            im.thumbnail((tw - 6, th - 6))
            x, y = (i % cols) * tw + 3, (i // cols) * th + 3
            sheet.paste(im, (x, y))
            d.rectangle([x, y, x + 34, y + 26], fill=(0, 0, 0))
            d.text((x + 6, y + 6), str(i), fill=(255, 255, 0))
        except Exception as e:
            print("thumb failed", nid, e)
        print(i, nid, "|", title[:80])
    out = Path("work"); out.mkdir(exist_ok=True)
    path = out / ("sheet_" + re.sub(r"\W+", "_", query)[:40] + ".png")
    sheet.save(path)
    print("SHEET:", path)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12)
