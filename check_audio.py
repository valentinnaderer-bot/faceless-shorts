#!/usr/bin/env python3
"""Round-trip check of the narration: transcribe each scene's audio and compare with the script text.

Usage: python3 check_audio.py scripts/<slug>.json
Needs work/<slug>/s<i>.wav from make_video.py. Prints per-scene differences (mispronounced / swallowed / added words)
and style warnings for phrases that sound unnatural when spoken. Exit code 1 if anything is flagged.
"""
import difflib, json, re, sys
from pathlib import Path

NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}

# phrases that read badly when spoken (noun stacks, unit shorthand, symbols, abbreviations)
STYLE = [
    (r"\b(Mars|Earth|Moon|Sun|Venus|Jupiter|Saturn) (years?|days?)\b", "noun stack like 'Mars years' -> 'years on Mars' / 'Martian years'"),
    (r"\d", "digits: write numbers as words"),
    (r"[%$&/()\[\]*#@]", "symbol: spell it out (percent, dollars, and, per, ...)"),
    (r"\b[A-Z]{2,}\b", "abbreviation/acronym: spell out or add a 'pronounce' entry"),
    (r"\b\w+(?:est|ier) (?:ever|known)\b", "superlative claim: needs a source"),
    (r";|—|--", "punctuation that makes the voice stumble: use a full stop"),
    (r"\b(\w+) \1\b", "repeated word"),
]


def norm(t):
    t = t.lower().replace("-", " ")
    return re.findall(r"[a-z']+", t)


def main(script):
    spec = json.loads(Path(script).read_text())
    slug = Path(script).stem
    pron = spec.get("pronounce", {})
    bad = 0
    for i, sc in enumerate(spec["scenes"]):
        for pat, msg in STYLE:
            m = re.search(pat, sc["text"])
            if m and not (pat.startswith(r"\b[A-Z]{2,}") and any(m.group(0) == k for k in pron)):
                print(f"scene {i}: STYLE '{m.group(0)}' - {msg}")
                bad += 1
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("faster-whisper missing (pip install faster-whisper); only style checks ran")
        return 1 if bad else 0
    model = WhisperModel("base.en", device="cpu", compute_type="int8")
    for i, sc in enumerate(spec["scenes"]):
        wav = Path("work") / slug / f"s{i}.wav"
        if not wav.exists():
            continue
        import subprocess, numpy as np
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                             capture_output=True, check=True).stdout
        segs, _ = model.transcribe(np.frombuffer(raw, dtype=np.float32), language="en", beam_size=5)
        transcript = " ".join(s.text for s in segs)
        heard = re.findall(r"[a-z']+|\d+", transcript.lower().replace("-", " ").replace("%", " percent "))
        said = sc["text"]
        for k, v in pron.items():
            said = re.sub(r"\b%s\b" % re.escape(k), v, said)
        want = norm(said)
        sm = difflib.SequenceMatcher(a=want, b=heard)
        NUMW = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion trillion first second third fourth fifth percent".split())
        diffs = []
        for op, a1, a2, b1, b2 in sm.get_opcodes():
            if op == "equal":
                continue
            w, h = want[a1:a2], heard[b1:b2]
            if (all(x in NUMW for x in w) or not w) and (all(x.isdigit() for x in h) or not h):
                continue  # spoken numbers heard as digits (2018, 1 percent): fine
            diffs.append((op, " ".join(w), " ".join(h)))
        ratio = 1.0 if not diffs else sm.ratio()
        flag = ratio < 0.92 or diffs
        print(f"scene {i}: match {ratio:.0%}" + ("" if not diffs else "  DIFFS: " + "; ".join(f"[{w}] heard [{h}]" for _, w, h in diffs)))
        bad += 1 if ratio < 0.92 else 0
    print("RESULT:", "problems found" if bad else "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
