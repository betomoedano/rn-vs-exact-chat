#!/usr/bin/env python3
"""Android cold starts for the RN and NitroUI chat apps, over adb. Added for the Android run.

Each run, per app, interleaved (the order flips every round):
  am force-stop <pkg>; HOME; wait SETTLE s; am start -W -n <pkg>/<activity>; wait HOLD s; am force-stop <pkg>
`am start -W` prints LaunchState (must be COLD) and TotalTime: from the launch intent to the app's first frame
(Android's "time to initial display", the same number as logcat's "Displayed").

With --record, the run is also filmed with `adb shell screenrecord`, and times are read from the video
with analyze_launch2.py's method (bench/), adapted to Android: see content() below.
Usage: launch.py --runs 10 [--record] --out results/cold.csv
"""
import argparse, csv, json, os, re, statistics, subprocess, sys, time
import numpy as np
import device

APPS = {"rn": "com.magrinj.rn/.MainActivity", "exact": "fr.magrin.chatbench/dev.exact.app.MainActivity",
        "nitro": "com.example.chat/.MainActivity"}
SETTLE, HOLD = 3.0, 3.5
SW, SH = device.screen()          # physical screen, e.g. 1080x2400
REC = f"{SW}x{SH}"                # recorded at the full screen size, for footage too
BITRATE = "30000000"              # 30 Mbit/s
W = 270                           # analysed at a quarter of the width, same aspect
H = round(W * SH / SW / 2) * 2


def adb(*args, check=True):
    return subprocess.run(["adb", *args], capture_output=True, text=True, check=check).stdout


def am_start(component):
    out = adb("shell", "am", "start", "-W", "-n", component)
    vals = dict(re.findall(r"^(\w+): (.+)$", out, re.M))
    return {"launch_state": vals.get("LaunchState"), "total_ms": int(vals["TotalTime"]), "wait_ms": int(vals["WaitTime"])}


def gray_frames(path):
    """Every frame the recorder wrote (screenrecord only writes when the screen changes), with its time."""
    pts = subprocess.run(["ffprobe", "-v", "quiet", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.split()
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-vf", f"scale={W}:{H}", "-fps_mode", "passthrough",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)
    n = min(len(frames), len(pts))
    return np.array([float(t) for t in pts[:n]]), frames[:n]


def edge_energy(f):
    """analyze_launch2.py's measure: mean |frame - 9x9 box blur| over the transcript band (y 20-80 %)."""
    band = f[int(H * 0.2):int(H * 0.8)]
    k = 9
    c = np.cumsum(np.cumsum(np.pad(band, ((k // 2 + 1, k // 2), (k // 2 + 1, k // 2)), mode="edge"), 0), 1)
    blur = (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)
    return float(np.abs(band - blur).mean())


def content(path, still=0.2, tol=0.01):
    """t0 = first frame that differs from the still home screen (Android starts the launch transition).
    Reference = the settled chat before the first incoming message (one arrives ~0.9 s after the messages show,
    and each one moves this measure by up to 15 %): the median of the first `still`-second window, once content
    is on screen, over which edge energy stays within `tol`. (On the iPhone, the reference was fixed at t0+0.9 s.)
    visible  = first frame >= 50 % of the reference, after the home screen's own edges fade (< 25 %);
    complete = first frame >= 90 %. Same thresholds as the iPhone analysis (bench/analyze_launch2.py)."""
    t, fr = gray_frames(path)
    home = fr[0]
    moved = [i for i in range(1, len(fr)) if np.abs(fr[i] - home).mean() > 2.0]
    if not moved:
        return None
    i0 = moved[0]
    t0 = t[i0]
    e = np.array([edge_energy(f) for f in fr])
    peak = float(e[(t >= t0) & (t <= t0 + 3)].max())
    k0 = next((i for i in range(i0, len(e)) if e[i] < 0.25 * peak), i0)
    ref, settled = None, None
    for i in range(k0, len(e)):
        if e[i] < 0.5 * peak:
            continue
        win = e[(t >= t[i]) & (t <= t[i] + still)]
        if win.max() - win.min() <= tol * e[i]:
            ref, settled = float(np.median(win)), i
            break
    if ref is None:
        return None
    vis = next((i for i in range(k0, len(e)) if e[i] >= 0.5 * ref), None)
    com = next((i for i in range(k0, len(e)) if e[i] >= 0.9 * ref), None)
    ms = lambda i: None if i is None else round((t[i] - t0) * 1000)
    return {"t0_s": round(float(t0), 3), "visible_ms": ms(vis), "complete_ms": ms(com), "settled_ms": ms(settled),
            "ref_energy": round(ref, 3), "energy": [[round(float(a - t0), 3), round(float(b), 3)] for a, b in zip(t, e)]}


def one(app, record, workdir, run):
    comp = APPS[app]
    pkg = comp.split("/")[0]
    adb("shell", "am", "force-stop", pkg)
    adb("shell", "input", "keyevent", "KEYCODE_HOME")
    time.sleep(SETTLE)
    rec = None
    if record:
        adb("shell", "rm", "-f", "/sdcard/launch.mp4", check=False)
        rec = subprocess.Popen(["adb", "shell", "screenrecord", "--size", REC, "--bit-rate", BITRATE,
                                "/sdcard/launch.mp4"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)  # recorder running, home screen still
    r = am_start(comp)
    time.sleep(HOLD)
    if rec:
        adb("shell", "pkill", "-INT", "screenrecord", check=False)
        rec.wait(timeout=20)
        time.sleep(0.5)
        mp4 = os.path.join(workdir, f"{app}-{run:02d}.mp4")
        adb("pull", "/sdcard/launch.mp4", mp4)
        c = content(mp4)
        if c:
            with open(mp4[:-4] + ".json", "w") as fh:
                json.dump(c, fh)
            r.update({k: c[k] for k in ("visible_ms", "complete_ms", "settled_ms", "ref_energy")})
    adb("shell", "am", "force-stop", pkg)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--apps", default="rn,exact,nitro")
    ap.add_argument("--out", required=True)
    ap.add_argument("--videos", default=None, help="where to keep the recordings (default: next to --out)")
    a = ap.parse_args()
    apps = a.apps.split(",")
    workdir = a.videos or os.path.dirname(os.path.abspath(a.out))
    os.makedirs(workdir, exist_ok=True)
    rows = []
    keys = ["app", "run", "at", "launch_state", "total_ms", "wait_ms", "visible_ms", "complete_ms", "settled_ms",
            "ref_energy"]
    snap = {"before": device.snapshot(), "recording": f"{REC} at {BITRATE} bit/s" if a.record else None}
    print(json.dumps(snap["before"]), flush=True)
    with open(a.out, "w", newline="") as fh:  # one line per launch, written as it happens
        w = csv.DictWriter(fh, keys, extrasaction="ignore")
        w.writeheader()
        for run in range(1, a.runs + 1):
            order = apps if run % 2 else apps[::-1]
            for app in order:
                r = one(app, a.record, workdir, run)
                r.update(app=app, run=run, at=time.strftime("%H:%M:%S"))
                rows.append(r)
                w.writerow(r)
                fh.flush()
                print(json.dumps(r), flush=True)
    snap["after"] = device.snapshot()
    with open(a.out[:-4] + ".device.json", "w") as fh:
        json.dump(snap, fh, indent=1)
    for app in apps:
        for k in ("total_ms", "visible_ms", "complete_ms"):
            v = [r[k] for r in rows if r["app"] == app and r.get(k) is not None]
            if v:
                print(f"{app:6s} {k:12s} median {statistics.median(v):.0f}  range {min(v)}-{max(v)}  n={len(v)}  {v}")


if __name__ == "__main__":
    main()
