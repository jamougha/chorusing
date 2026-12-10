"""Generate the reference clips from items.json.

For each item and voice:
1. Fetch it from ElevenLabs (eleven_v4, mp3_44100_128). The raw response is cached in
   raw/<hash>.mp3, so re-running spends no credits for items already fetched.
2. Trim with the same rule the page uses for your takes: 10 ms frames, threshold =
   max(noise floor + 9 dB, peak - 42 dB), keep 100 ms before and 150 ms after.
3. Set active speech to about -20 dBFS (peak at most -1 dBFS), add 10 ms fades, and
   write clips/<Voice>_<NN>.mp3 (mono, 44.1 kHz, 96 kbps).
Then write manifest.json, which build.py reads.

The API key is read from ELEVENLABS_API_KEY and is only needed for items not yet in raw/.
Usage: python3 gen_audio.py
"""
import hashlib, json, os, pathlib, subprocess, sys, time

import numpy as np

ROOT = pathlib.Path(__file__).parent
MODEL = "eleven_v4"
FMT = "mp3_44100_128"
VOICES = {"Martin": "6xftrpatV0jGmFHxDjUv", "Eva": "RgXx32WYOGrd7gFNifSf"}
SR = 44100


def raw_path(vid, text):
    h = hashlib.sha256(f"{MODEL}|{FMT}|{vid}|{text}".encode()).hexdigest()[:16]
    return ROOT / "raw" / f"{h}.mp3"


def fetch(text, vid, dest):
    import requests
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit(f"{text!r} isn't cached in raw/: set ELEVENLABS_API_KEY to fetch it")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format={FMT}"
    body = {"text": text, "model_id": MODEL, "language_code": "es"}
    for attempt in range(3):
        r = requests.post(url, json=body, headers={"xi-api-key": key, "accept": "audio/mpeg"}, timeout=60)
        if r.status_code == 200:
            dest.write_bytes(r.content); return
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(3 * (attempt + 1)); continue
        sys.exit(f"ElevenLabs HTTP {r.status_code} for {text!r}: {r.text[:400]}")


def pcm(p):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                       capture_output=True, check=True).stdout
    return np.frombuffer(b, np.int16).astype(np.float32) / 32768


def process(raw, out):
    x = pcm(raw); n = 441; f = len(x) // n
    db = 20 * np.log10(np.sqrt((x[:f * n].reshape(f, n) ** 2).mean(1)) + 1e-9)
    nf = np.sort(db)[int(len(db) * 0.1)]
    th = max(nf + 9, db.max() - 42)
    on = np.where(db > th)[0]
    a = max(0, (on[0] - 10) * n); b = min(len(x), (on[-1] + 15) * n)
    y = x[a:b].copy()
    act = db[on[0]:on[-1] + 1]; act = act[act > db.max() - 30]
    g = min(10 ** (-20 / 20) / 10 ** (np.mean(act) / 20), 10 ** (-1 / 20) / np.abs(y).max())
    y *= g
    fade = int(0.01 * SR); y[:fade] *= np.linspace(0, 1, fade); y[-fade:] *= np.linspace(1, 0, fade)
    pcm16 = (np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-c:a", "libmp3lame", "-b:a", "96k", str(out)], input=pcm16, check=True)
    return {"file": out.name, "raw_s": round(len(x) / SR, 2), "trimmed_s": round(len(y) / SR, 2),
            "cut_ms": [round(a / SR * 1000), round((len(x) - b) / SR * 1000)]}


def main():
    items = json.loads((ROOT / "items.json").read_text(encoding="utf-8"))
    (ROOT / "raw").mkdir(exist_ok=True); (ROOT / "clips").mkdir(exist_ok=True)
    manifest = []
    for i, it in enumerate(items):
        entry = {**it, "clips": {}}
        for vname, vid in VOICES.items():
            raw = raw_path(vid, it["text"])
            if not raw.exists():
                fetch(it["text"], vid, raw)
            entry["clips"][vname] = process(raw, ROOT / "clips" / f"{vname}_{i:02d}.mp3")
        manifest.append(entry)
        print(f"{i:02d} {it['text'][:40]:40} " + "  ".join(f"{v} {c['trimmed_s']}s" for v, c in entry["clips"].items()))
    (ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
