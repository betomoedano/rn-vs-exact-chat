#!/usr/bin/env python3
"""When are the messages on screen? The first frame of a recorded launch that shows the chat's messages in place,
whatever opacity the OS is fading the window in at. Added for Beto's runs (iPhone Duo and Pixel 8a); reads both
recorders.

Why not analyze_launch2.py's "visible" (50 % of the settled screen's edge energy): edge energy counts contrast. iOS
fades a launching window in from its launch screen, and Android fades its splash out over the app. An app that draws
its messages early, under that fade, crosses 50 % late; an app that draws them after the fade, on a plain white
window, crosses it at once. That rewards drawing late. And "first frame" metrics count a blank window.

The measure: does the frame show the settled screen's messages, at any size, position or contrast? A map of where
the text is (|frame - 9x9 blur|, blurred again over 15 px) is matched against the same map of the settled screen's
message area (x 5-75 %, y 20-80 %), shrunk from 100 % to 60 % in 2.5 % steps and slid over the whole frame (iOS zooms
a launching window in from its icon, so messages can show small and off-centre). The top half and the bottom half of
that area are matched on their own too, since a screen can fill a few rows at a time (Android's splash exit reveals
the app from the top down). The score is the best normalized correlation of the three: it ignores brightness and
contrast, so messages fading in score like settled ones. Thirds were tried and dropped: the Pixel's Home screen icon
grid scored up to 0.70 against a third. Over the 60 launches (30 per phone), every frame without messages (Home
screens, blank windows, splash screens, an empty list) scored 0.66 or less, and the first frame with messages 0.94
or more, except Nitro UI on the Pixel, whose rows were still being revealed (0.77 or more). Threshold: 0.75. Where it matches, the
frame's contrast is also taken, as a share of the settled screen's. Two times per launch:
    drawn     first frame after the launch starts that scores 0.75 or more: at least half of the screen's messages
              are in the frame, at any contrast. The app's own time: when it put them on screen.
    readable  first such frame where they also have half the settled screen's contrast: what a person sees. iOS
              cross-fades an app's first frame in from its launch screen over about 100 ms, so an app whose first
              frame already holds the messages shows them faint (2-10 % contrast) before they are readable; an app
              that draws them in a later frame shows them at once, at full contrast.
Settled screen: the first 200 ms, once content shows, over which plain edge energy stays within 1 % (as launch.py),
before the first incoming message changes it.

Usage:
  messages_on_screen.py ios runs/duo/video-rn-1 [...]           screenrec .mov + .csv pairs (testLaunchForVideo)
  messages_on_screen.py android runs/pixel-8a-launches/rn-01 [...]  launch.py --record .mp4 + .json pairs
  --sheet out.png   the frame before, the drawn frame and the readable frame of every launch, to check by eye
  --json out.json   every launch's result
"""
import argparse, csv, json, re, subprocess, sys
import numpy as np
from PIL import Image
from scipy.signal import fftconvolve

W = 270  # analysed width; height keeps the recording's aspect


def probe(path):
    w, h = subprocess.run(["ffprobe", "-v", "quiet", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")[:2]
    return int(w), int(h)


def frames(path, windows):
    """Every frame the recorder wrote inside the windows [(a, b)], in seconds of the file, each with the time ffmpeg
    gives that very frame (showinfo), so a frame on a window's edge cannot shift the others."""
    w, h = probe(path)
    H = round(W * h / w / 2) * 2
    sel = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in windows)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "info", "-i", path, "-vf",
                        f"select='{sel}',scale={W}:{H},showinfo", "-fps_mode", "passthrough", "-f", "rawvideo",
                        "-pix_fmt", "gray", "-"], capture_output=True)
    times = [float(x) for x in re.findall(rb"pts_time:\s*([0-9.]+)", r.stderr)]
    fr = np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W).astype(np.float32)
    if len(times) != len(fr):
        sys.exit(f"{path}: {len(fr)} frames but {len(times)} times")
    return np.array(times), fr


def band_measures(f):
    H, Wd = f.shape
    band = f[int(H * 0.25):int(H * 0.75), int(Wd * 0.15):int(Wd * 0.85)]
    k = 9
    c = np.cumsum(np.cumsum(np.pad(band, ((k // 2 + 1, k // 2), (k // 2 + 1, k // 2)), mode="edge"), 0), 1)
    blur = (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)
    e = float(np.abs(band - blur).mean())
    lo, hi = np.percentile(band, [2, 98])
    return e, e / max(float(hi - lo), 20.0)


def box(a, k):
    c = np.cumsum(np.cumsum(np.pad(a, ((k // 2 + 1, k // 2), (k // 2 + 1, k // 2)), mode="edge"), 0), 1)
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def edge_map(f):
    """Where the text is: |frame - 9x9 blur|, blurred again over 15 px, at half the analysed size."""
    return box(np.abs(f - box(f, 9)), 15)[::2, ::2]


SCALES = np.arange(1.0, 0.599, -0.025)  # iOS zooms the window in from the icon: messages can show at a smaller size
BANDS = [(0, 1), (0, 0.5), (0.5, 1)]  # the whole message area, its top half, its bottom half
THRESHOLD = 0.75


def templates(ref):
    """The settled screen's message area (x 5-75 %: the iPhone Duo's status cluster sits right of it; y 20-80 %), at
    every scale, zero-mean and unit norm."""
    out = []
    H, Wd = ref.shape
    for k in SCALES:
        h, w = round(H * k), round(Wd * k)
        m = edge_map(np.asarray(Image.fromarray(ref).resize((w, h), Image.BILINEAR), np.float32))
        mh, mw = m.shape
        area = m[int(mh * 0.2):int(mh * 0.8), int(mw * 0.05):int(mw * 0.75)]
        bands = []
        for b in BANDS:  # rows can appear a few at a time
            t = area[int(area.shape[0] * b[0]):int(area.shape[0] * b[1])]
            t = t - t.mean()
            norm = max(float(np.sqrt((t * t).sum())), 1e-9)
            bands.append((t / norm, norm / np.sqrt(t.size)))  # unit template, and the settled screen's own contrast
        out.append(bands)
    return out


def ncc(A, A2, t, sigma):
    """Best normalized correlation of template t anywhere in A, and A's contrast there as a share of sigma."""
    if t.shape[0] > A.shape[0] or t.shape[1] > A.shape[1]:
        return 0.0, 0.0
    n = t.size
    ones = np.ones_like(t)
    num = fftconvolve(A, t[::-1, ::-1], mode="valid")
    s1 = fftconvolve(A, ones, mode="valid")
    s2 = fftconvolve(A2, ones, mode="valid")
    var = np.maximum(s2 - s1 * s1 / n, 0)
    ok = var > n * 0.15 ** 2  # a flat window (blank screen) has nothing to correlate
    if not ok.any():
        return 0.0, 0.0
    c = np.where(ok, num / np.sqrt(np.maximum(var, 1e-9)), -1)
    k = np.unravel_index(int(c.argmax()), c.shape)
    return float(c[k]), float(np.sqrt(var[k] / n) / sigma)


def best_match(f, temps):
    """For the whole message area and for each half of it: the highest normalized correlation at any scale and
    place (contrast does not matter), and the frame's contrast there, as a share of the settled screen's."""
    A = edge_map(f)
    A2 = A * A
    best = [(0.0, 0.0)] * len(BANDS)
    for bands in temps:
        for j, (t, sigma) in enumerate(bands):
            r = ncc(A, A2, t, sigma)
            if r[0] > best[j][0]:
                best[j] = r
    return best


def analyse(t, fr, t0, still=0.2, tol=0.01):
    e = np.array([band_measures(f)[0] for f in fr])
    after = t >= t0
    peak = float(e[after & (t <= t0 + 2.5)].max())
    i_ref = None  # settled screen: as launch.py, on plain edge energy
    for i in np.where(after)[0]:
        if e[i] < 0.5 * peak:
            continue
        win = (t >= t[i]) & (t <= t[i] + still)
        if e[win].max() - e[win].min() <= tol * e[i]:
            i_ref = i
            break
    if i_ref is None:
        return None
    temps = templates(fr[i_ref].astype(np.uint8))
    idx = [i for i in np.where(after)[0] if t[i] <= t[i_ref]]
    # a frame holds messages when the whole area, or either half of it, scores THRESHOLD or more; its contrast is that
    # of the best-scoring of those
    r, rng, part = np.zeros(len(fr)), np.zeros(len(fr)), np.zeros(len(fr))
    for i in idx:
        m = best_match(fr[i], temps)
        j = max(range(len(m)), key=lambda j: m[j][0])
        r[i], rng[i], part[i] = m[j][0], m[j][1], j
    on = next((i for i in idx if r[i] >= THRESHOLD), None)
    rd = next((i for i in idx if r[i] >= THRESHOLD and rng[i] >= 0.5), None)
    if on is None or rd is None:
        return None
    ms = lambda i: round((t[i] - t0) * 1000)
    return {"t0": float(t0), "drawn_ms": ms(on), "readable_ms": ms(rd), "settled_ms": ms(i_ref), "max_score_before": round(float(max([r[i] for i in idx if i < on], default=0)), 2),
            "drawn_contrast": round(float(rng[on]), 2), "readable_contrast": round(float(rng[rd]), 2),
            "frame_before": fr[on - 1] if on > 0 else None, "frame_on": fr[on], "frame_readable": fr[rd],
            "curve": [[round(float(a - t0) * 1000), round(float(x), 2), round(float(g), 2), int(p)]
                      for a, x, g, p in zip(t, r, rng, part) if t0 - 0.05 <= a <= t[i_ref]]}


def ios_launches(base):
    """analyze_launch2.py's launch finder: the first frame that leaves a still Home screen held 1.5 s or more."""
    rows = [(float(r["t"]), float(r["green"]), float(r["diff"])) for r in csv.DictReader(open(base + ".csv"))]
    start, out, i = rows[0][0], [], 0
    while i < len(rows):
        j = i
        while j < len(rows) and rows[j][2] < 2 and rows[j][1] < 0.003:
            j += 1
        if j >= len(rows):
            break
        if j > i and rows[j - 1][0] - rows[i][0] >= 1.5:
            out.append(rows[j][0] - start)
            while j < len(rows) and rows[j][0] - start < out[-1] + 3:
                j += 1
        i = j + 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["ios", "android"])
    ap.add_argument("bases", nargs="+")
    ap.add_argument("--sheet")
    ap.add_argument("--json")
    a = ap.parse_args()
    results, tiles = [], []
    for base in a.bases:
        if a.kind == "ios":
            t0s = ios_launches(base)
            t, fr = frames(base + ".mov", [(x - 0.1, x + 1.8) for x in t0s])
            per = [analyse(t[(t >= x - 0.1) & (t <= x + 1.8)], fr[(t >= x - 0.1) & (t <= x + 1.8)], x) for x in t0s]
        else:
            t0 = json.load(open(base + ".json"))["t0_s"]
            t, fr = frames(base + ".mp4", [(0, 99)])
            per = [analyse(t, fr, t0)]
        for k, r in enumerate(per):
            name = f"{base.split('/')[-1]}" + (f" L{k + 1}" if a.kind == "ios" else "")
            if r is None:
                print(f"{name}: no messages found")
                results.append({"launch": name, "drawn_ms": None, "readable_ms": None})
                continue
            print(f"{name}: messages drawn at {r['drawn_ms']} ms ({r['drawn_contrast']:.0%} contrast), readable at "
                  f"{r['readable_ms']} ms ({r['readable_contrast']:.0%}), settled {r['settled_ms']} ms")
            tiles.append((name, r))
            results.append({"launch": name, **{x: r[x] for x in ("drawn_ms", "readable_ms", "settled_ms", "max_score_before", "drawn_contrast",
                                                                  "readable_contrast", "curve")}})
    by = {}
    for r in results:
        parts = r["launch"].split()[0].split("-")
        by.setdefault(parts[1] if parts[0] == "video" else parts[0], []).append(r)
    for app, rs in by.items():
        for k in ("drawn_ms", "readable_ms"):
            v = [r[k] for r in rs if r[k] is not None]
            if v:
                print(f"{app:6s} {k[:-3]:8s}  median {float(np.median(v)):.0f} ms  range {min(v)}-{max(v)}  n={len(v)}  {v}")
    if a.json:
        json.dump(results, open(a.json, "w"), indent=0)
    if a.sheet and tiles:
        from PIL import Image, ImageDraw
        th = 200
        tw = round(th * tiles[0][1]["frame_on"].shape[1] / tiles[0][1]["frame_on"].shape[0])
        cols = 5
        rows = (len(tiles) + cols - 1) // cols
        S = Image.new("L", (cols * (3 * tw + 12), rows * (th + 18)), 255)
        d = ImageDraw.Draw(S)
        for n, (name, r) in enumerate(tiles):
            x, y = (n % cols) * (3 * tw + 12), (n // cols) * (th + 18)
            for j, f in enumerate([r["frame_before"], r["frame_on"], r["frame_readable"]]):
                if f is not None:
                    S.paste(Image.fromarray(f.astype(np.uint8)).resize((tw, th)), (x + j * tw, y + 16))
            d.text((x + 2, y + 2), f"{name}  before | drawn {r['drawn_ms']} | readable {r['readable_ms']} ms", fill=0)
        S.save(a.sheet)


if __name__ == "__main__":
    main()
