"""
Builds one narrated explainer video per lesson (1.3-2 minutes each).

    pip install sherpa-onnx pillow numpy          # + ffmpeg on PATH
    # voice model (offline neural TTS, ~65 MB, one-off download):
    #   https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-lessac-medium.tar.bz2
    python scripts/generate_lesson_videos.py --model-dir /path/to/vits-piper-en_US-lessac-medium
    python scripts/generate_lesson_videos.py --model-dir ... --slugs python-loops,ds-trees   # only some
    python scripts/generate_lesson_videos.py --manifest-only                                 # refresh durations

Output: frontend/public/videos/<slug>.mp4  and  app/video_manifest.json (slug -> seconds).
Edit scripts/video_scripts.py to change what a video says, then re-run.
"""
import argparse, json, subprocess, sys, tempfile, wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT_DIR = ROOT / "frontend" / "public" / "videos"
MANIFEST = ROOT / "backend" / "app" / "video_manifest.json"
sys.path.insert(0, str(HERE))
from video_scripts import SCRIPTS  # noqa: E402

W, H = 1280, 720
NAVY, NAVY_D, TEAL, ORANGE = (16, 42, 86), (8, 22, 48), (20, 184, 166), (247, 148, 60)
WHITE, SOFT, CODEBG = (255, 255, 255), (190, 205, 235), (9, 19, 44)
DJV = "/usr/share/fonts/truetype/dejavu/"


def font(name, size):
    for base in (DJV, "/usr/share/fonts/truetype/freefont/", ""):
        try:
            return ImageFont.truetype(base + name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def gradient():
    top, bot = np.array(NAVY, float), np.array(NAVY_D, float)
    arr = np.zeros((H, W, 3), np.uint8)
    for y in range(H):
        arr[y, :, :] = (top + (bot - top) * (y / H)).astype(np.uint8)
    return Image.fromarray(arr)


BG = None


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render(spec, course, title, idx, total, shown_lines, is_title=False):
    global BG
    BG = BG or gradient()
    img = BG.copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 78], fill=NAVY_D)
    d.text((48, 20), "PathWise", font=font("DejaVuSans-Bold.ttf", 34), fill=TEAL)
    cf = font("DejaVuSans.ttf", 24)
    d.text((W - 48 - d.textlength(course, font=cf), 28), course, font=cf, fill=SOFT)

    if is_title:
        tf = font("DejaVuSans-Bold.ttf", 76)
        for i, ln in enumerate(wrap(d, spec["h"], tf, W - 160)):
            d.text((80, 200 + i * 92), ln, font=tf, fill=WHITE)
        d.rectangle([80, 400, 300, 408], fill=ORANGE)
        y = 440
        for ln in spec["lines"]:
            d.text((80, y), ln, font=font("DejaVuSans.ttf", 38), fill=SOFT)
            y += 58
    else:
        d.text((64, 100), title.upper(), font=font("DejaVuSans-Bold.ttf", 22), fill=TEAL)
        hf = font("DejaVuSans-Bold.ttf", 56)
        d.text((64, 140), spec["h"], font=hf, fill=WHITE)
        d.rectangle([64, 222, 64 + 160, 228], fill=ORANGE)
        code, lines = spec["code"], spec["lines"]
        area_top = 262

        def draw_code(x0, x1, y0, y1):
            d.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=CODEBG, outline=TEAL, width=3)
            size = 32
            while size > 18:
                f = font("DejaVuSansMono.ttf", size)
                if max(d.textlength(l, font=f) for l in code) <= (x1 - x0 - 56) and len(code) * (size + 14) <= (y1 - y0 - 40):
                    break
                size -= 2
            f = font("DejaVuSansMono.ttf", size)
            y = y0 + 26
            for l in code:
                col = (140, 160, 200) if l.strip().startswith("#") else (230, 240, 255)
                d.text((x0 + 28, y), l, font=f, fill=col)
                y += size + 14

        def draw_bullets(x0, x1, y0, size):
            f = font("DejaVuSans.ttf", size)
            y = y0
            for ln in shown_lines:
                d.ellipse([x0, y + size * 0.45, x0 + 14, y + size * 0.45 + 14], fill=ORANGE)
                for wl in wrap(d, ln, f, x1 - x0 - 36):
                    d.text((x0 + 34, y), wl, font=f, fill=WHITE)
                    y += int(size * 1.35)
                y += int(size * 0.55)

        if lines and code:
            draw_bullets(64, 590, area_top + 10, 32)
            draw_code(640, W - 56, area_top, 640)
        elif lines:
            draw_bullets(64, W - 80, area_top + 20, 42)
        elif code:
            draw_code(140, W - 140, area_top, 650)

    for i in range(total):  # progress dots
        x = 64 + i * 26
        d.ellipse([x, H - 44, x + 14, H - 30], fill=TEAL if i <= idx else (50, 72, 116))
    nf = font("DejaVuSans.ttf", 22)
    msg = "Watch the full video to unlock the quiz"
    d.text((W - 48 - d.textlength(msg, font=nf), H - 48), msg, font=nf, fill=SOFT)
    return img


def make_tts(model_dir):
    import sherpa_onnx
    m = Path(model_dir)
    onnx = next(m.glob("*.onnx"))
    cfg = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(onnx), tokens=str(m / "tokens.txt"), data_dir=str(m / "espeak-ng-data")),
            num_threads=2, provider="cpu"),
        max_num_sentences=2)
    return sherpa_onnx.OfflineTts(cfg)


def speak(tts, text, speed=0.97):
    a = tts.generate(text, sid=0, speed=speed)
    return np.array(a.samples, dtype=np.float32), a.sample_rate


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


def build(slug, tts):
    sc = SCRIPTS[slug]
    scenes = [{"h": sc["title"], "lines": [sc["course"], "Topic: " + sc["topic"]], "code": [],
               "say": f"{sc['title']}. {sc['course']}.", "title": True}] + sc["scenes"]
    total = len(scenes)
    tmp = Path(tempfile.mkdtemp(prefix=f"pw_{slug}_"))
    frames, audio_parts = [], []
    for i, s in enumerate(scenes):
        samples, sr = speak(tts, s["say"])
        pad = 0.7 if s.get("title") else 1.0
        dur = len(samples) / sr + pad
        audio_parts += [samples, np.zeros(int(sr * pad), np.float32)]
        n = len(s["lines"]) if not s.get("title") else 1
        if s.get("title") or n == 0:
            p = tmp / f"s{i}_0.png"
            render(s, sc["course"], sc["title"], i, total, s["lines"], bool(s.get("title"))).save(p)
            frames.append((p, dur))
        else:
            starts = [0.4 + k * (0.65 * dur) / n for k in range(n)]
            for k in range(n):
                p = tmp / f"s{i}_{k}.png"
                render(s, sc["course"], sc["title"], i, total, s["lines"][: k + 1]).save(p)
                end = starts[k + 1] if k + 1 < n else dur
                frames.append((p, end - (starts[k] if k else 0.0)))
    audio = np.concatenate(audio_parts)
    wav = tmp / "audio.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    listing = tmp / "frames.txt"
    with open(listing, "w") as f:
        for p, dur in frames:
            f.write(f"file '{p}'\nduration {max(dur, 0.05):.3f}\n")
        f.write(f"file '{frames[-1][0]}'\n")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{slug}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(wav),
                    "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "27", "-r", "10",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "72k", "-t", f"{len(audio) / sr:.2f}",
                    "-movflags", "+faststart", str(out)], check=True)
    secs = probe(out)
    print(f"{slug}: {secs:.1f}s  {out.stat().st_size / 1e6:.2f} MB", flush=True)
    return secs


def write_manifest():
    data = {p.stem: int(round(probe(p))) for p in sorted(OUT_DIR.glob("*.mp4"))}
    MANIFEST.write_text(json.dumps(data, indent=2))
    print("manifest:", len(data), "videos;", "shortest", min(data.values()), "s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir")
    ap.add_argument("--slugs")
    ap.add_argument("--manifest-only", action="store_true")
    a = ap.parse_args()
    if a.manifest_only:
        write_manifest(); sys.exit()
    if not a.model_dir:
        ap.error("--model-dir is required")
    tts = make_tts(a.model_dir)
    for slug in (a.slugs.split(",") if a.slugs else SCRIPTS):
        build(slug, tts)
    if not a.slugs:
        write_manifest()
