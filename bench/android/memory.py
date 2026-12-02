#!/usr/bin/env python3
"""Android memory at rest for the RN and NitroUI chat apps, over adb. Added for the Android run.

Each run, per app, interleaved (the order flips every round):
  am force-stop <pkg>; HOME; wait 3 s; am start -W -n <pkg>/<activity>; no input at all;
  `dumpsys meminfo <pkg>` every 10 s, from 10 s to 60 s after the launch returns; am force-stop <pkg>.
The app keeps receiving one message per second, as on the iPhone. The 60 s sample is the headline.
Usage: memory.py --runs 3 --out results/memory.csv
"""
import argparse, csv, json, re, statistics, subprocess, time
import device

APPS = {"rn": "com.magrinj.rn/.MainActivity", "exact": "fr.magrin.chatbench/dev.exact.app.MainActivity",
        "nitro": "com.example.chat/.MainActivity"}
SAMPLES = [10, 20, 30, 40, 50, 60]
SUMMARY = ["Java Heap", "Native Heap", "Code", "Stack", "Graphics", "Private Other", "System", "Unknown"]


def adb(*args):
    return subprocess.run(["adb", *args], capture_output=True, text=True, check=True).stdout


def meminfo(pkg):
    out = adb("shell", "dumpsys", "meminfo", pkg)
    r = {}
    m = re.search(r"TOTAL PSS:\s+(\d+)\s+TOTAL RSS:\s+(\d+)\s+TOTAL SWAP PSS:\s+(\d+)", out)
    r["pss_kb"], r["rss_kb"], r["swap_pss_kb"] = (int(x) for x in m.groups())
    # App Summary rows can leave either column empty ("Unknown:" has only Rss), so read numbers by column:
    # a number that ends left of the middle of the "Pss(KB)" and "Rss(KB)" headers is Pss, otherwise Rss.
    head = re.search(r"^(.*)Pss\(KB\)(.*)Rss\(KB\)", out, re.M)
    mid = (len(head[1]) + 7 + len(head[1]) + 7 + len(head[2]) + 7) // 2
    for name in SUMMARY:
        line = re.search(rf"^\s*{name}:.*$", out, re.M)
        if line:
            key = name.lower().replace(" ", "_")
            for num in re.finditer(r"\d+", line[0]):
                r[key + ("_pss_kb" if num.end() <= mid else "_rss_kb")] = int(num[0])
    m = re.search(r"^\s*TOTAL\s+(\d+)\s+(\d+)\s+(\d+)", out, re.M)  # Pss Total, Private Dirty, Private Clean
    r["private_dirty_kb"] = int(m[2])
    return r, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--apps", default="rn,exact,nitro")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    apps = a.apps.split(",")
    rows = []
    snap = {"before": device.snapshot()}
    keys = ["app", "run", "t_s", "at", "pss_kb", "rss_kb", "swap_pss_kb", "private_dirty_kb"] + \
        [n.lower().replace(" ", "_") + s for n in SUMMARY for s in ("_pss_kb", "_rss_kb")]
    fh = open(a.out, "w", newline="")  # one line per sample, written as it happens
    w = csv.DictWriter(fh, keys, extrasaction="ignore")
    w.writeheader()
    for run in range(1, a.runs + 1):
        for app in (apps if run % 2 else apps[::-1]):
            comp = APPS[app]
            pkg = comp.split("/")[0]
            adb("shell", "am", "force-stop", pkg)
            adb("shell", "input", "keyevent", "KEYCODE_HOME")
            time.sleep(3)
            launch = adb("shell", "am", "start", "-W", "-n", comp)
            assert "LaunchState: COLD" in launch, launch
            t0 = time.monotonic()
            for s in SAMPLES:
                time.sleep(max(0.0, t0 + s - time.monotonic()))
                r, raw = meminfo(pkg)
                r.update(app=app, run=run, t_s=s, at=time.strftime("%H:%M:%S"))
                rows.append(r)
                w.writerow(r)
                fh.flush()
                print(json.dumps(r), flush=True)
            with open(f"{a.out[:-4]}-{app}-{run}.txt", "w") as rawfh:
                rawfh.write(raw)  # the full 60 s dumpsys output
            adb("shell", "am", "force-stop", pkg)
    fh.close()
    snap["after"] = device.snapshot()
    with open(a.out[:-4] + ".device.json", "w") as f:
        json.dump(snap, f, indent=1)
    for app in apps:
        for k in ("pss_kb", "rss_kb"):
            v = [r[k] for r in rows if r["app"] == app and r["t_s"] == 60]
            print(f"{app:6s} {k} at 60 s: median {statistics.median(v) / 1024:.1f} MB  range "
                  f"{min(v) / 1024:.1f}-{max(v) / 1024:.1f}  n={len(v)}")


if __name__ == "__main__":
    main()
