"""Turn a day file and its script into a narrated 1080p video.

  python video/render.py 2026-12-30 out          writes video.mp4, thumbnail.png and description.txt
  options: --data FOLDER  --silent (no voice, for checking the pictures)  --label TEXT

Each spoken line is one beat. The voice sets the length of the beat, the page draws it, and only the
short movement at its start is captured frame by frame, which keeps a five-minute video quick to make.
"""
import argparse
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
FPS, MOVE, RATE, GAP = 30, 18, 24000, 0.32
MAX_MB = 9.5            # small enough to hand to a browser upload


def speakable(s):
    def cash(m):
        whole, cents, unit = m[1].replace(",", ""), m[2], m[3]
        if unit:
            return f"{whole}{'.' + cents if cents else ''} {unit} dollars"
        return f"{whole} dollar{'' if whole == '1' else 's'}" + (f" and {int(cents)} cents" if cents and int(cents) else "")
    s = re.sub(r"\$([\d,]*\d)(?:\.(\d+))?(?: (million|billion|trillion))?", cash, s)
    s = re.sub(r"(\d),(?=\d{3})", r"\1", s)
    s = re.sub(r"(?<![\w])[-−](?=\d)", "minus ", s)
    s = re.sub(r"(?<![\w])\+(?=\d)", "plus ", s)
    return s.replace("%", " percent").replace("S&P", "S and P").replace("&", " and ").replace("VIX", "vix")


def fish(text):
    """One line in the owner's own voice, from Fish Audio."""
    body = {"text": speakable(text), "reference_id": os.environ["FISH_VOICE_ID"], "format": "pcm", "sample_rate": RATE, "language": "en", "latency": "normal", "temperature": 0.6}
    req = urllib.request.Request("https://api.fish.audio/v1/tts", json.dumps(body).encode(), {
        "Authorization": "Bearer " + os.environ["FISH_API_KEY"], "Content-Type": "application/json", "model": os.environ.get("FISH_MODEL") or "s3-pro-free"})
    for n in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                a = np.frombuffer(r.read(), "<i2").astype(np.float32) / 32768
            if len(a) / RATE < len(text.split()) * 0.15:
                raise ValueError("Fish Audio sent back a clip that is too short.")
            return np.concatenate([a, np.zeros(int(RATE * GAP), np.float32)])
        except urllib.error.HTTPError as e:
            if n == 4 or e.code in (400, 401, 402, 403, 404):
                raise RuntimeError(f"Fish Audio answered {e.code}.") from None      # never print the request, it holds the key
        except (urllib.error.URLError, TimeoutError, ValueError):
            if n == 4:
                raise
        time.sleep(4 * (n + 1))


def voice(lines, silent):
    """Returns the clips and whose voice they are: anjan, stock or silent."""
    if silent:
        return [np.zeros(int(RATE * (len(t.split()) / 2.55 + GAP)), np.float32) for t in lines], "silent"
    if os.environ.get("FISH_API_KEY") and os.environ.get("FISH_VOICE_ID"):
        try:
            with ThreadPoolExecutor(3) as pool:
                return list(pool.map(fish, lines)), "anjan"
        except Exception as e:
            print(f"::warning::{e} Using the stock voice for the whole video instead.")
    else:
        print("::warning::No Fish Audio key is set, so this video uses the stock voice.")
    from kokoro_onnx import Kokoro
    k = Kokoro(str(HERE / "models/kokoro-v1.0.int8.onnx"), str(HERE / "models/voices-v1.0.bin"))
    out = []
    for t in lines:
        a, rate = k.create(speakable(t), voice="am_michael", speed=1.0, lang="en-us")
        assert rate == RATE
        out.append(np.concatenate([a.astype(np.float32), np.zeros(int(RATE * GAP), np.float32)]))
    return out, "stock"


def shoot(args):
    """Draw some scenes in one browser. Returns the beats whose content does not fit."""
    from playwright.sync_api import sync_playwright
    payload, scenes, work = args
    bad = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1920, "height": 1080})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((HERE / "scenes.html").resolve().as_uri())
        page.evaluate("j => load(j)", payload)
        page.evaluate("Promise.all([...[400,600,700].map(w => document.fonts.load(w + ' 40px \"IBM Plex Sans\"')), ...pictures])")
        for si in scenes:
            for bi in range(len(payload["scenes"][si]["say"])):
                for f in range(1, MOVE + 1):
                    over = page.evaluate("([s,b,p]) => go(s,b,p)", [si, bi, f / MOVE])
                    page.screenshot(path=str(work / f"{si:02d}-{bi:02d}-{f:02d}.jpg"), type="jpeg", quality=93)
                if over:
                    bad.append((si, bi))
        b.close()
    if errors:
        raise RuntimeError(errors[0])
    return bad


def candles(data, day):
    """Real candles for the market and every trade, joined so that at most 80 fit on screen."""
    def read(name, since):
        p = data / f"candles/{name}.json"
        rows = [r for r in json.loads(p.read_text(encoding="utf8")) if r[0] >= since] if p.exists() else []
        k = -(-len(rows) // 80) or 1
        parts = [rows[i:i + k] for i in range(0, len(rows), k)]
        return [[g[0][0], g[0][1], max(r[2] for r in g), min(r[3] for r in g), g[-1][4], sum(r[5] for r in g)] for g in parts]
    dawn = lambda t: t - 6 * 3600           # early enough to include the opening bell, late enough to leave out the day before
    out = {t["id"]: read(f"trades/{t['id']}", dawn(t["bought"])) for t in day["sold"]}
    out |= {t["id"]: read(t["symbol"], dawn(t["bought"])) for t in day["positions"]}
    spx = next((i for i in day["market"].get("indexes", []) if i["symbol"] == "^GSPC"), None)
    if spx and spx["points"]:
        out["GSPC"] = [r[:5] for r in read("GSPC", spx["points"][0][0])]
    return {k: v for k, v in out.items() if len(v) > 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("date")
    ap.add_argument("out")
    ap.add_argument("--data", default=str(HERE.parent / "data"))
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    data, out = Path(a.data), Path(a.out)
    work = out / "frames"
    work.mkdir(parents=True, exist_ok=True)
    day = json.loads((data / f"days/{a.date}.json").read_text(encoding="utf8"))
    journal = json.loads((data / f"journal/{a.date}.json").read_text(encoding="utf8"))
    scenes = journal["scenes"]
    clips, whose = voice([t for s in scenes for t in s["say"]], a.silent)
    (out / "voice.txt").write_text(whose)
    clips = iter(clips)
    sound = [[next(clips) for _ in s["say"]] for s in scenes]
    total = sum(len(c) for s in sound for c in s)
    at, seen = [], 0
    for s in sound:
        at.append([])
        for c in s:
            at[-1].append(seen / total)
            seen += len(c)
    pcm = np.concatenate([c for s in sound for c in s])
    pcm = pcm * (0.89 / max(np.abs(pcm).max(), 1e-6)) if not a.silent else pcm
    with wave.open(str(out / "voice.wav"), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes((pcm * 32767).astype("<i2").tobytes())

    payload = {"scenes": scenes, "day": day, "candles": candles(data, day), "at": at, "label": a.label}
    order = sorted(range(len(scenes)), key=lambda i: -len(scenes[i]["say"]))
    with ThreadPoolExecutor(4) as pool:
        misfit = [x for r in pool.map(shoot, [(payload, order[k::4], work) for k in range(4) if order[k::4]]) for x in r]
    for si, bi in misfit:
        print(f"WARNING: scene {si + 1} ({scenes[si]['type']}) line {bi + 1} does not fit the screen.")

    listing, clock, frames_done = [], 0.0, 0
    for si, s in enumerate(sound):
        for bi, c in enumerate(s):
            clock += len(c) / RATE
            frames = round(clock * FPS) - frames_done      # whole frames, so sound and picture never drift
            frames_done += frames
            for f in range(1, MOVE + 1):
                n = 1 if f < MOVE else max(1, frames - MOVE + 1)
                listing += [f"file 'frames/{si:02d}-{bi:02d}-{f:02d}.jpg'", f"duration {n / FPS:.6f}"]
    (out / "frames.txt").write_text("\n".join(listing + [listing[-2]]))
    import imageio_ffmpeg
    for crf in (22, 27, 32):
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-i", "frames.txt", "-i", "voice.wav", "-vf", f"fps={FPS},format=yuv420p",
                        "-c:v", "libx264", "-preset", "medium", "-tune", "stillimage", "-crf", str(crf), "-c:a", "aac", "-b:a", "96k", "-ar", "48000", "-shortest", "-movflags", "+faststart", "video.mp4"], cwd=out, check=True)
        mb = (out / "video.mp4").stat().st_size / 1e6
        if mb <= MAX_MB:
            break
    (out / "thumbnail.png").write_bytes(b"")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", f"frames/00-{len(scenes[0]['say']) - 1:02d}-{MOVE}.jpg", "-vf", "crop=1920:880:0:0,pad=1920:1080:0:100:0x0f161e,scale=1280:720", "thumbnail.png"], cwd=out, check=True)

    secs = total / RATE
    stamp = lambda x: f"{int(x // 60)}:{int(x % 60):02d}"
    chapters = "\n".join(f"{stamp(t[0] * secs)} {s['headline']}" for t, s in zip(at, scenes))
    (out / "title.txt").write_text(journal["title"], encoding="utf8")
    (out / "description.txt").write_text(f"""{journal.get('summary') or scenes[0]['say'][0]}

Live account and every trade: https://anjan50.github.io/paper-bell/
Code and data: https://github.com/Anjan50/paper-bell

CHAPTERS
{chapters}

ABOUT
An AI starts with $100,000 of pretend money and trades S&P 500 stocks on real prices for 60 days, which is {day["of"]} trading days. Every order, reason and mistake is saved in public. The trades are simulated. The script is written with AI, and the narration uses {"an AI version of my voice" if whose == "anjan" else "an AI voice"}.

This is a learning project, not financial advice. Do not copy these trades. Past results do not predict future results.

#PaperTrading #StockMarket #LearnToTrade
""", encoding="utf8", newline="\n")
    print(f"{stamp(secs)} long, {mb:.1f} MB, {len(misfit)} lines that do not fit, voice: {whose}.")


if __name__ == "__main__":
    main()
