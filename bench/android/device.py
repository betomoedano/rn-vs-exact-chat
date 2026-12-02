"""What the measured device is, and its state, read over adb (set ANDROID_SERIAL when several are attached)."""
import re, subprocess, time


def sh(*args):
    return subprocess.run(["adb", "shell", *args], capture_output=True, text=True, check=True).stdout.strip()


def screen():
    """Physical screen size in pixels, e.g. (1080, 2400)."""
    w, h = re.search(r"Physical size: (\d+)x(\d+)", sh("wm", "size")).groups()
    return int(w), int(h)


def snapshot():
    """Model, build and the state that weighs on timings: battery, temperature, thermal status."""
    prop = lambda p: sh("getprop", p)
    battery = sh("dumpsys", "battery")
    thermal = re.search(r"Thermal Status: (\d+)", sh("dumpsys", "thermalservice"))
    return {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": prop("ro.product.model"), "device": prop("ro.product.device"), "soc": prop("ro.soc.model"),
        "android": prop("ro.build.version.release"), "sdk": prop("ro.build.version.sdk"), "build": prop("ro.build.id"),
        "emulator": prop("ro.kernel.qemu") == "1",
        "battery_level": int(re.search(r"^\s*level: (\d+)", battery, re.M)[1]),
        "battery_temp_c": int(re.search(r"temperature: (\d+)", battery)[1]) / 10,
        "charging": "AC powered: true" in battery or "USB powered: true" in battery,
        "thermal_status": int(thermal[1]) if thermal else None,
        "zen_mode": sh("settings", "get", "global", "zen_mode"),
        "uptime": sh("uptime"),
    }
