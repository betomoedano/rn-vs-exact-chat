#!/usr/bin/env python3
"""Footage for the edit, from the launch recordings: one clip per launch, the untouched recordings, and each app's
median launch side by side. Added for Beto's runs. Reads messages_on_screen.py's results for the timings.

  footage/
    README.md                              what each file is, with every launch's time
    <device>/<app>/launch-NN.<ext>         1 s before the launch starts to 3 s after, the phone's own resolution,
                                           constant frame rate (60 fps iPhone, 120 fps Pixel), H.264 CRF 12
    <device>/full-recordings/              the recordings as made (variable frame rate), renamed
    side-by-side/<device>-median-launch.mov          React Native | Exact | Nitro UI, each app's median launch,
                                                     started together 0.5 s before the launch, 3840x2160, 60 fps,
                                                     ProRes 4444 with a transparent background
    side-by-side/<device>-median-launch-preview.mp4  the same on a dark background with the apps' names, H.264

Usage: footage.py --out ../footage      (README.md there lists every clip with its times)
"""
import argparse, json, os, shutil, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from messages_on_screen import ios_launches  # noqa: E402

APPS = [("rn", "react-native", "React Native"), ("exact", "exact", "Exact"), ("nitro", "nitro-ui", "Nitro UI")]
FONT = "/System/Library/Fonts/SFNS.ttf"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"failed: {' '.join(cmd)}\n{r.stderr[-2000:]}")


def cfr(seek, start, dur, fps):
    """Filter for a constant-frame-rate cut of [start, start + dur] from a variable-frame-rate recording opened at
    `seek`. screenrecord writes no frame while the screen is still, so the cut is made after fps= has filled every
    gap with the frame on screen; seeking into a gap and starting there would drop the still Home screen and shift
    the clip's timing. The last frame is held to the end."""
    return (f"fps={fps},trim=start={start - seek:.4f}:duration={dur:.4f},setpts=PTS-STARTPTS,"
            f"tpad=stop_mode=clone:stop_duration={dur:.4f}")


def seek_for(start):
    return max(start - 3.0, 0.0)  # well before the cut, so a frame is on screen at its start


def clip(src, start, dur, fps, dst):
    seek = seek_for(start)
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seek:.3f}", "-i", src, "-map", "0:v:0", "-vf", cfr(seek, start, dur, fps),
         "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", "-an", dst])


def label(text, path, w):
    im = Image.new("RGBA", (w, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, 64)
    tw = d.textlength(text, font=f)
    d.text(((w - tw) / 2, 20), text, font=f, fill=(255, 255, 255, 255))
    im.save(path)


def side_by_side(panels, fps, out_mov, out_mp4, tmp):
    """panels: [(src, t0, name)]. Each starts 0.5 s before its own launch; 2.5 s; fitted into 3840x2160."""
    W, H, gap, top = 3840, 2160, 60, 150
    w0, h0 = [int(x) for x in subprocess.run(["ffprobe", "-v", "quiet", "-select_streams", "v:0", "-show_entries",
              "stream=width,height", "-of", "csv=p=0", panels[0][0]], capture_output=True, text=True).stdout.strip().split(",")[:2]]
    ph = min(H - top - 60, int((W - 4 * gap) / 3 * h0 / w0))
    ph -= ph % 2
    pw = int(ph * w0 / h0)
    pw -= pw % 2
    x0 = (W - 3 * pw - 2 * gap) // 2
    for alpha, out in ((True, out_mov), (False, out_mp4)):
        args, fl = ["ffmpeg", "-v", "error", "-y"], []
        bg = "0x00000000" if alpha else "0x101114"
        args += ["-f", "lavfi", "-i", f"color=c={bg}:s={W}x{H}:r={fps}:d=2.5"]
        for k, (src, t0, name) in enumerate(panels):
            args += ["-ss", f"{seek_for(t0 - 0.5):.3f}", "-i", src]
        if not alpha:
            for k, (_, _, name) in enumerate(panels):
                png = os.path.join(tmp, f"label-{k}.png")
                label(name, png, pw)
                args += ["-i", png]
        fl.append("[0:v]format=yuva444p[c0]")
        for k in range(3):
            t0 = panels[k][1]
            fl.append(f"[{k + 1}:v]{cfr(seek_for(t0 - 0.5), t0 - 0.5, 2.5, fps)},scale={pw}:{ph},format=yuva444p[p{k}]")
        last = "c0"
        for k in range(3):
            fl.append(f"[{last}][p{k}]overlay=x={x0 + k * (pw + gap)}:y={top}:eof_action=repeat[c{k + 1}]")
            last = f"c{k + 1}"
        if not alpha:
            for k in range(3):
                fl.append(f"[{last}][{k + 4}:v]overlay=x={x0 + k * (pw + gap)}:y=20[l{k}]")
                last = f"l{k}"
        args += ["-filter_complex", ";".join(fl), "-map", f"[{last}]", "-t", "2.5", "-an"]
        if alpha:
            args += ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", out]
        else:
            args += ["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
        run(args)


def median_launch(items):
    """The launch whose drawn time is the median (for an even count, the lower of the middle two)."""
    s = sorted(items, key=lambda x: x[1])
    return s[(len(s) - 1) // 2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    tmp = os.path.join(out, ".tmp")
    os.makedirs(tmp, exist_ok=True)
    readme = ["# Launch footage", "",
              "Recordings of the chat app built three ways (React Native, Exact, Nitro UI), launched over and over on",
              "Beto's iPhone Duo and Pixel 8a, 2 December 2026. Benchmark: github.com/magrinj/rn-vs-exact-chat (Jérémy Magrin).",
              "Times are from bench/messages_on_screen.py, counted from the first frame that leaves the Home screen:",
              "  drawn     at least half of the screen's messages are in the frame, at any contrast (the app's own time)",
              "  readable  they also have half their final contrast (what a person sees; the OS fades launches in)", ""]

    # iPhone Duo: Jérémy's screenrec, 5 launches per recording, 2 recordings per app
    duo = json.load(open(os.path.join(HERE, "results/duo/messages-on-screen.json")))
    on = {r["launch"]: (r["drawn_ms"], r["readable_ms"]) for r in duo}
    readme += ["## iPhone Duo (iOS 27.3)", "",
               "Recorded over USB with bench/screenrec (AVFoundation, H.264, 1398x2034, up to 60 fps, variable).",
               "Each launch: app terminated, Home screen held 2.5 s, launched by XCUITest, then 4 s of the app.", ""]
    os.makedirs(os.path.join(out, "iphone-duo/full-recordings"), exist_ok=True)
    picks = {}
    for key, folder, name in APPS:
        os.makedirs(os.path.join(out, "iphone-duo", folder), exist_ok=True)
        n, rows = 0, []
        for r in (1, 2):
            base = os.path.join(HERE, f"runs/duo/video-{key}-{r}")
            shutil.copy2(base + ".mov", os.path.join(out, "iphone-duo/full-recordings", f"{folder}-round-{r}.mov"))
            for k, t0 in enumerate(ios_launches(base)):
                n += 1
                dst = os.path.join(out, "iphone-duo", folder, f"launch-{n:02d}.mov")
                clip(base + ".mov", t0 - 1.0, 4.0, 60, dst)
                dr, rd = on.get(f"video-{key}-{r} L{k + 1}", (None, None))
                rows.append((dst, dr, base + ".mov", t0))
                readme.append(f"- iphone-duo/{folder}/launch-{n:02d}.mov: launch starts at 1.000 s; messages drawn {dr} ms later,"
                              f" readable {rd} ms (from full-recordings/{folder}-round-{r}.mov at {t0:.3f} s)")
        picks[key] = median_launch([x for x in rows if x[1] is not None])
        print(f"iphone {name}: {n} clips; median launch {os.path.basename(picks[key][0])} ({picks[key][1]} ms)")
    readme.append("")
    os.makedirs(os.path.join(out, "side-by-side"), exist_ok=True)
    side_by_side([(picks[k][2], picks[k][3], name) for k, _, name in APPS], 60,
                 os.path.join(out, "side-by-side/iphone-duo-median-launch.mov"),
                 os.path.join(out, "side-by-side/iphone-duo-median-launch-preview.mp4"), tmp)
    readme += ["side-by-side/iphone-duo-median-launch.mov: React Native | Exact | Nitro UI, each app's middle launch by drawn time, the lower of the middle two of 10 ("
               + ", ".join(f"{name} {picks[k][1]} ms, {os.path.basename(picks[k][0])}" for k, _, name in APPS)
               + "), all starting 0.5 s before their launch.", ""]

    # Pixel 8a: launch.py --record, one recording per launch
    vids = os.path.join(HERE, "runs/pixel-8a-launches")
    pix_on = os.path.join(HERE, "android/results/messages-on-screen.json")
    if os.path.exists(pix_on):
        pon = {r["launch"]: (r["drawn_ms"], r["readable_ms"]) for r in json.load(open(pix_on))}
        readme += ["## Pixel 8a (Android 16)", "",
                   "Recorded on the phone with adb shell screenrecord at 1080x2400, 30 Mbit/s (variable frame rate, up to",
                   "120 fps). Each launch: am force-stop, Home, 3 s, recorder started 1.5 s before am start -W, 3.5 s of the app.",
                   "The three apps took turns, in a different order each round.", ""]
        os.makedirs(os.path.join(out, "pixel-8a/full-recordings"), exist_ok=True)
        picks = {}
        for key, folder, name in APPS:
            os.makedirs(os.path.join(out, "pixel-8a", folder), exist_ok=True)
            rows = []
            for n in range(1, 11):
                src = os.path.join(vids, f"{key}-{n:02d}.mp4")
                if not os.path.exists(src):
                    continue
                t0 = json.load(open(src[:-4] + ".json"))["t0_s"]
                shutil.copy2(src, os.path.join(out, "pixel-8a/full-recordings", f"{folder}-{n:02d}.mp4"))
                dst = os.path.join(out, "pixel-8a", folder, f"launch-{n:02d}.mp4")
                clip(src, t0 - 1.0, 4.0, 120, dst)
                dr, rd = pon.get(f"{key}-{n:02d}", (None, None))
                rows.append((dst, dr, src, t0))
                readme.append(f"- pixel-8a/{folder}/launch-{n:02d}.mp4: launch starts at 1.000 s; messages drawn {dr} ms later,"
                              f" readable {rd} ms")
            picks[key] = median_launch([x for x in rows if x[1] is not None])
            print(f"pixel {name}: {len(rows)} clips; median launch {os.path.basename(picks[key][0])} ({picks[key][1]} ms)")
        readme.append("")
        side_by_side([(picks[k][2], picks[k][3], name) for k, _, name in APPS], 60,
                     os.path.join(out, "side-by-side/pixel-8a-median-launch.mov"),
                     os.path.join(out, "side-by-side/pixel-8a-median-launch-preview.mp4"), tmp)
        readme += ["side-by-side/pixel-8a-median-launch.mov: React Native | Exact | Nitro UI, each app's middle launch by drawn time, the lower of the middle two of 10 ("
                   + ", ".join(f"{name} {picks[k][1]} ms, {os.path.basename(picks[k][0])}" for k, _, name in APPS)
                   + "), all starting 0.5 s before their launch.", ""]
    readme += ["Clips: H.264 CRF 12, constant frame rate. Side-by-side .mov: ProRes 4444 with alpha, 3840x2160, 60 fps.",
               "The full recordings keep the recorders' variable frame rate: a frame is written only when the screen changes."]
    open(os.path.join(out, "README.md"), "w").write("\n".join(readme) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
