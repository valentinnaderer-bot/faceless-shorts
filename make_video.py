#!/usr/bin/env python3
"""Build a faceless 9:16 Short from a script JSON.

Usage: python3 make_video.py scripts/black-holes.json

Script JSON:
{
  "format": "short" | "long",   (short = 9:16 <60s, long = 16:9 for 10+ min; default short)
  "title": "...", "description": "...", "tags": ["space"],
  "pronounce": {"written": "spoken respelling"} (optional, fixes mispronounced words),
  "scenes": [{"text": "Narration sentence.", "query": "black hole simulation", "query2": "optional fallback",
               "media": "image" | "video" (optional; default = Pexels video if key, else NASA photo with slow zoom;
               "video" also allows NASA video, which often has talking heads/captions -- check the result)}, ...]
  Use visual queries (animation, simulation, ISS, nebula, galaxy) -- NASA also holds talks/press events.
  Env SEED=<anything> picks different footage for the same script.
}

Visuals (best first): Pexels video (only with PEXELS_API_KEY) -> NASA Image & Video Library video (no key)
-> Pexels/NASA photo with Ken-Burns zoom -> generated starfield. NASA media: credit NASA in description.
Voice: Piper (offline). Captions: ASS karaoke (current word highlighted), burned in.
Audio: narration + quiet generated ambient pad.
"""
import colorsys, hashlib, json, os, random, re, subprocess, sys, wave
from pathlib import Path

ROOT = Path(__file__).parent
VOICE = ROOT / "voices" / "en_US-ryan-high.onnx"
W, H, FPS = 1080, 1920, 30
ORIENT = "portrait"
LENGTH = 1.0  # Piper speech pace (>1 = slower)
CAPTION = (84, 2, 3)  # fontsize, ASS alignment, words per caption
CAP_MARGIN_V = 560  # keeps captions clear of the YouTube UI (short only)
CA = "/root/.ccr/ca-bundle.crt"
USED = set()


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-800:]}")


KOKORO_MODEL = ROOT / "voices" / "kokoro-v1.0.onnx"
KOKORO_VOICES = ROOT / "voices" / "voices-v1.0.bin"
KOKORO_VOICE = os.environ.get("KOKORO_VOICE", "am_michael")
KOKORO_SPEED = float(os.environ.get("KOKORO_SPEED", "1.0"))
_kokoro = None
PRONOUNCE = {}  # filled from the script JSON: {"written": "spoken"}


# Phrases the voice reads badly -> natural wording (applied to narration AND captions).
REWRITES = {
    r"\bMars years\b": "Martian years",
    r"\bMars year\b": "Martian year",
    r"\bMars days\b": "Martian days",
    r"\bMars day\b": "Martian day",
}


def rewrite(text):
    for pat, rep in REWRITES.items():
        text = re.sub(pat, rep, text)
    return text


def _spoken(text):
    for k, v in PRONOUNCE.items():
        text = re.sub(r"\b%s\b" % re.escape(k), v, text)
    return text


def tts(text, out):
    """Narration. Kokoro (natural) when its model files exist, else Piper."""
    global _kokoro
    text = _spoken(text)
    if KOKORO_MODEL.exists() and KOKORO_VOICES.exists() and not os.environ.get("USE_PIPER"):
        import soundfile as sf
        if _kokoro is None:
            from kokoro_onnx import Kokoro
            _kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
        samples, sr = _kokoro.create(text, voice=KOKORO_VOICE, speed=KOKORO_SPEED, lang="en-us")
        sf.write(str(out), samples, sr)
        return len(samples) / sr
    subprocess.run(["python3", "-m", "piper", "-m", str(VOICE), "-f", str(out), "--length-scale", str(LENGTH), "--", text],
                   check=True, capture_output=True)
    with wave.open(str(out)) as w:
        return w.getnframes() / w.getframerate()


def _get(url, **kw):
    import requests
    return requests.get(url, timeout=30, verify=CA if os.path.exists(CA) else True, **kw)


def pexels_video(query, out, min_dur):
    """Download a portrait/landscape stock video for the query. Returns True on success."""
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return False
    try:
        r = _get("https://api.pexels.com/videos/search",
                 params={"query": query, "orientation": ORIENT, "size": "medium", "per_page": 20},
                 headers={"Authorization": key})
        vids = [v for v in r.json().get("videos", []) if v["id"] not in USED and v.get("duration", 0) >= min(min_dur, 4)]
        random.shuffle(vids)
        for v in vids[:5]:
            files = [f for f in v["video_files"] if f.get("file_type") == "video/mp4" and f.get("height") and f.get("width")]
            # right orientation, at least HD, as small as possible above that
            ok = [f for f in files if (f["height"] > f["width"]) == (ORIENT == "portrait") and min(f["width"], f["height"]) >= 720]
            if not ok:
                continue
            f = min(ok, key=lambda f: f["width"] * f["height"])
            data = _get(f["link"]).content
            if len(data) < 50_000:
                continue
            out.write_bytes(data)
            USED.add(v["id"])
            return True
    except Exception as e:
        print("pexels video failed:", e)
    return False


def pexels_image(query, out):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return False
    try:
        r = _get("https://api.pexels.com/v1/search",
                 params={"query": query, "orientation": ORIENT, "per_page": 15}, headers={"Authorization": key})
        photos = [p for p in r.json().get("photos", []) if ("p", p["id"]) not in USED]
        if not photos:
            return False
        p = random.choice(photos[:8])
        out.write_bytes(_get(p["src"]["large2x" if ORIENT == "portrait" else "large2x"]).content)
        USED.add(("p", p["id"]))
        return True
    except Exception as e:
        print("pexels photo failed:", e)
        return False


BAD = re.compile(r"briefing|press|conference|interview|panel|speaks|speech|remarks|hearing|sworn|ceremony|tour|lecture|"
                 r"town hall|what is|we asked|expert|episode|live|webinar|q&a|tutorial|training|how to|announce|"
                 r"administrator|director|astronaut .*(talk|answers)|reporter|news|promo|trailer|credits", re.I)


IMG_BAD = re.compile(r"\b(map|maps|diagram|chart|graph|plot|annotated|labeled|labelled|infographic|topograph\w*|elevation|mola|"
                     r"data|trajectory|route|path|traverse|logo|poster|slide|presentation|figure|schematic|"
                     r"mosaic|panel|portrait|crew|team|group|poster|signature|patch|emblem|illustration|artist)\b", re.I)


def _nasa_assets(query, media_type):
    """Search the NASA Image and Video Library (no key needed). Yields collection URLs."""
    r = _get("https://images-api.nasa.gov/search", params={"q": query, "media_type": media_type})
    items = r.json().get("collection", {}).get("items", [])[:15]
    random.shuffle(items)
    for it in items:
        nid = it["data"][0]["nasa_id"]
        meta = it["data"][0]
        text = meta.get("title", "") + " " + " ".join(meta.get("keywords", []) or [])
        if ("n", nid) in USED or BAD.search(text):
            continue
        if media_type == "image" and IMG_BAD.search(meta.get("title", "") + " " + (meta.get("description", "") or "")[:300]):
            continue
        yield nid, it["href"]


def _pick(urls, prefs):
    for pref in prefs:
        for u in urls:
            if u.lower().endswith(pref):
                return u.replace(" ", "%20")
    return None


def nasa_video(query, out, min_dur):
    try:
        for nid, href in _nasa_assets(query, "video"):
            urls = _get(href.replace(" ", "%20")).json()
            u = _pick(urls, ["~medium.mp4", "~mobile.mp4", "~large.mp4"])
            if not u:
                continue
            head = _get(u, stream=True)
            size = int(head.headers.get("content-length", 0))
            head.close()
            if size < 200_000 or size > 90_000_000:
                continue
            out.write_bytes(_get(u).content)
            USED.add(("n", nid))
            return True
    except Exception as e:
        print("nasa video failed:", e)
    return False


def _score_image(path):
    """Higher = better background. Rejects black bars/maps, too-dark, low-res, flat images."""
    from PIL import Image, ImageFilter, ImageStat
    try:
        im = Image.open(path)
        im.load()
    except Exception:
        return -999
    w, h = im.size
    if min(w, h) < 600:
        return -999
    scale = max(W / w, H / h)  # how much we must enlarge to fill the frame
    score = 40 - 45 * max(0, scale - 1.0)  # penalise upscaling blur
    g = im.convert("L")
    th = g.resize((256, max(1, int(256 * h / w))))
    tw, thh = th.size
    m = ImageStat.Stat(th).mean[0]
    if m < 22:
        score -= 35
    elif m > 238:
        score -= 25
    # flat black bands anywhere (map projections, mosaic gaps): run of >=6% of rows/cols that are pure black
    import numpy as np
    a = np.asarray(th, dtype=float)
    for axis in (1, 0):
        flat = (a.mean(axis=axis) < 4) & (a.std(axis=axis) < 3)
        run = best_run = 0
        for v in flat:
            run = run + 1 if v else 0
            best_run = max(best_run, run)
        if best_run >= 0.06 * len(flat):
            score -= 80
            break
    # black bars / empty borders (map projections, mosaics)
    strip = max(2, int(0.04 * min(tw, thh)))
    for box in [(0, 0, tw, strip), (0, thh - strip, tw, thh), (0, 0, strip, thh), (tw - strip, 0, tw, thh)]:
        st = ImageStat.Stat(th.crop(box))
        if st.mean[0] < 6 and st.stddev[0] < 4:
            score -= 80
    # black wedges anywhere (mosaic gaps): large share of pure-black pixels outside a star field
    hist = th.histogram()
    if sum(hist[:4]) / (tw * thh) > 0.45 and m > 12:
        score -= 20
    edge = ImageStat.Stat(th.filter(ImageFilter.FIND_EDGES)).mean[0]
    score += min(edge, 25)
    r, gg, b = [ImageStat.Stat(c).stddev[0] for c in im.convert("RGB").resize((128, 128)).split()]
    score += min((abs(r - gg) + abs(gg - b) + abs(r - b)) + (r + gg + b) / 6, 40) * 0.5
    # aspect: prefer portrait-friendly crops
    aspect = w / h
    score += 8 if aspect <= 0.9 else (3 if aspect <= 1.4 else -6)
    return score


def nasa_by_id(nid, out):
    """Download a specific NASA image by id (chosen after looking at a contact sheet)."""
    try:
        urls = _get(f"https://images-api.nasa.gov/asset/{nid.replace(' ', '%20')}").json()["collection"]["items"]
        urls = [i["href"] for i in urls]
        for pref in ("~orig.jpg", "~large.jpg", "~medium.jpg"):
            u = _pick(urls, [pref])
            if not u:
                continue
            head = _get(u, stream=True)
            size = int(head.headers.get("content-length", 0))
            head.close()
            if 80_000 < size < 25_000_000:
                out.write_bytes(_get(u).content)
                USED.add(("n", nid))
                print(f"  nasa image {nid}: pinned")
                return True
    except Exception as e:
        print("nasa_by_id failed:", e)
    return False


def nasa_image(query, out, tries=8):
    """Download several candidate NASA photos, score them, keep the best one."""
    best, best_score = None, -999
    try:
        n = 0
        for nid, href in _nasa_assets(query, "image"):
            if n >= tries:
                break
            urls = _get(href.replace(" ", "%20")).json()
            cands = [_pick(urls, [pref]) for pref in ("~orig.jpg", "~large.jpg", "~medium.jpg")]
            cands = [c for c in cands if c]
            if not cands:
                continue
            u = None
            for c in cands:
                head = _get(c, stream=True)
                size = int(head.headers.get("content-length", 0))
                head.close()
                if 80_000 < size < 25_000_000:
                    u = c
                    break
            if not u:
                continue
            tmp = out.with_suffix(".cand.jpg")
            tmp.write_bytes(_get(u).content)
            n += 1
            sc = _score_image(tmp)
            if sc > best_score:
                best_score, best = sc, (nid, tmp.read_bytes())
            if sc >= 62:
                break
        if best and best_score > 0:
            out.write_bytes(best[1])
            USED.add(("n", best[0]))
            print(f"  nasa image '{query}': score {best_score:.0f}")
            return True
        print(f"  nasa image '{query}': no good candidate (best {best_score:.0f})")
    except Exception as e:
        print("nasa image failed:", e)
    return False


def space_image(seed, out):
    """Generated starfield with soft nebula clouds (fallback visual)."""
    from PIL import Image, ImageDraw, ImageFilter
    rnd = random.Random(seed)
    w, h = W, H
    base = Image.new("RGB", (w, h), (4, 5, 14))
    neb = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(neb)
    hue = rnd.random()
    for _ in range(14):
        c = tuple(int(255 * v) for v in colorsys.hsv_to_rgb((hue + rnd.uniform(-0.12, 0.12)) % 1, rnd.uniform(0.6, 0.95), rnd.uniform(0.35, 0.7)))
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(w // 6, w // 2)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    neb = neb.filter(ImageFilter.GaussianBlur(w // 5))
    img = Image.blend(base, neb, 0.55)
    px = ImageDraw.Draw(img)
    for _ in range(900):
        x, y, b = rnd.randint(0, w - 1), rnd.randint(0, h - 1), rnd.randint(110, 255)
        s = rnd.choice([0, 0, 0, 1, 1, 2])
        px.ellipse([x - s, y - s, x + s, y + s], fill=(b, b, min(255, b + 20)))
    img.save(out, quality=92)


def ass_time(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(scenes_timing, path):
    long_form = H < W
    margin_v = 90 if long_form else CAP_MARGIN_V
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Outline,Shadow,Alignment,MarginL,MarginR,MarginV
Style: Default,DejaVu Sans,{CAPTION[0]},&H0000E0FF,&H00FFFFFF,&H00000000,&H90000000,1,7,3,{CAPTION[1]},70,70,{margin_v}

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = []
    for start, dur, text in scenes_timing:
        words = text.split()
        n = CAPTION[2]
        chunks = [words[i:i + n] for i in range(0, len(words), n)]
        total = sum(len(w) + 1 for w in words)
        t = start
        for ch in chunks:
            d = dur * sum(len(w) + 1 for w in ch) / total
            # karaoke: SecondaryColour (white) -> PrimaryColour (yellow) as each word is spoken
            ktext = "".join("{\\kf%d}%s " % (max(1, round(d * 100 * (len(w) + 1) / sum(len(x) + 1 for x in ch))), w.upper()) for w in ch)
            lines.append(f"Dialogue: 0,{ass_time(t)},{ass_time(t + d)},Default,,0,0,0,,{{\\fad(60,40)}}{ktext.strip()}")
            t += d
    path.write_text(head + "\n".join(lines) + "\n")


def make_music(total, out):
    """Quiet evolving ambient pad (A minor), generated with ffmpeg."""
    expr = ("0.05*sin(2*PI*110*t)+0.04*sin(2*PI*164.81*t+0.3*sin(2*PI*0.13*t))"
            "+0.035*sin(2*PI*220*t)+0.03*sin(2*PI*261.63*t+0.5*sin(2*PI*0.09*t))+0.02*sin(2*PI*329.63*t)")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={total:.1f}",
         "-af", f"lowpass=f=1200,tremolo=f=0.15:d=0.4,afade=t=in:d=2,afade=t=out:st={max(0, total - 3):.1f}:d=3,volume=0.8",
         "-c:a", "aac", str(out)])


def main(script_path):
    global W, H, ORIENT, CAPTION, LENGTH
    spec = json.loads(Path(script_path).read_text())
    PRONOUNCE.update(spec.get("pronounce", {}))
    for sc in spec["scenes"]:
        sc["text"] = rewrite(sc["text"])
    long_form = spec.get("format", "short") == "long"
    if long_form:
        W, H, ORIENT, CAPTION, LENGTH = 1920, 1080, "landscape", (54, 2, 6), 1.15
    slug = Path(script_path).stem
    work = ROOT / "work" / slug
    work.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    random.seed(slug + os.environ.get("SEED", ""))

    clips, timing, t = [], [], 0.0
    sources = {"video": 0, "photo": 0, "generated": 0}
    for i, sc in enumerate(spec["scenes"]):
        wav = work / f"s{i}.wav"
        dur = tts(sc["text"], wav) + 0.3
        frames = int(dur * FPS)
        q1 = sc.get("query", spec["title"])
        q2 = sc.get("query2")
        bg = work / f"s{i}_bg.mp4"
        img = work / f"s{i}.jpg"
        clip = work / f"s{i}.mp4"
        vf_common = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
        grade = "eq=brightness=-0.06:contrast=1.08:saturation=1.1,vignette=PI/5"
        # Stock video (Pexels) is the default when a key exists; NASA video only when a scene asks for
        # "media": "video" (NASA videos are often talks/logos/captioned). NASA photos are the default.
        mode = sc.get("media", "auto")
        got = mode != "image" and (pexels_video(q1, bg, dur) or (q2 and pexels_video(q2, bg, dur))
                                   or (mode == "video" and (nasa_video(q1, bg, dur) or (q2 and nasa_video(q2, bg, dur)))))
        if got:
            sources["video"] += 1
            total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(bg)],
                                         capture_output=True, text=True).stdout.strip() or 0)
            ss = random.uniform(0, max(0, total - dur - 0.5)) if total > dur + 1 else 0
            run(["ffmpeg", "-y", "-ss", f"{ss:.2f}", "-stream_loop", "-1", "-i", str(bg), "-i", str(wav),
                 "-vf", f"{vf_common},fps={FPS},{grade},format=yuv420p", "-map", "0:v", "-map", "1:a",
                 "-af", "apad", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                 "-c:a", "aac", "-ar", "44100", str(clip)])
        else:
            if (sc.get("nasa_id") and nasa_by_id(sc["nasa_id"], img)) or pexels_image(q1, img) or nasa_image(q1, img) or (q2 and nasa_image(q2, img)):
                sources["photo"] += 1
            else:
                sources["generated"] += 1
                space_image(hashlib.md5(f"{slug}{i}".encode()).hexdigest(), img)
            SC = 1.5 if long_form else 2
            direction = random.choice([("iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"), ("0", "0"), ("iw-iw/zoom", "ih-ih/zoom")])
            zoom = ("zoompan=z='min(zoom+0.0008,1.3)':d=%d:x='%s':y='%s':s=%dx%d:fps=%d"
                    % (frames, direction[0], direction[1], W, H, FPS))
            run(["ffmpeg", "-y", "-loop", "1", "-i", str(img), "-i", str(wav),
                 "-vf", f"scale={int(W*SC)}:{int(H*SC)}:force_original_aspect_ratio=increase,crop={int(W*SC)}:{int(H*SC)},{zoom},{grade},format=yuv420p",
                 "-af", "apad", "-t", f"{dur:.2f}", "-r", str(FPS),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-ar", "44100", str(clip)])
        clips.append(clip)
        timing.append((t, dur, sc["text"]))
        t += dur

    listing = work / "list.txt"
    listing.write_text("".join(f"file '{c}'\n" for c in clips))
    joined = work / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(joined)])

    ass = work / "captions.ass"
    build_ass(timing, ass)
    music = work / "music.m4a"
    make_music(t, music)
    final = out_dir / f"{slug}.mp4"
    run(["ffmpeg", "-y", "-i", str(joined), "-i", str(music),
         "-filter_complex", f"[0:v]ass={ass}[v];[1:a]volume=0.22[m];[0:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=9[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)])

    if long_form and t < 600:
        print(f"WARNING: long video is only {t:.0f}s, needs >= 600s (add narration, ~1700 words)")
    meta = {"title": spec["title"][:95], "description": spec.get("description", "") + ("" if long_form else "\n\n#Shorts"),
            "tags": spec.get("tags", []) + ([] if long_form else ["shorts"]), "video": str(final), "duration": round(t, 1), "format": "long" if long_form else "short"}
    (out_dir / f"{slug}.json").write_text(json.dumps(meta, indent=2))
    print(f"OK {final} ({t:.1f}s) visuals: {sources}")


if __name__ == "__main__":
    main(sys.argv[1])
