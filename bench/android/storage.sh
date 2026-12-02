#!/bin/sh
# Usage: storage.sh <package> <out.xml>. Opens Settings > Apps > <package> > Storage & cache and dumps the screen text.
adb shell am force-stop com.android.settings
adb shell am start -W -a android.settings.APPLICATION_DETAILS_SETTINGS -d package:$1 >/dev/null
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
adb pull /sdcard/ui.xml "$2.info.xml" >/dev/null 2>&1
B=$(python3 -c "
import re,sys
x=open('$2.info.xml').read()
m=re.search(r'text=\"Storage &amp; cache\"[^>]*bounds=\"\[(\d+),(\d+)\]\[(\d+),(\d+)\]\"',x)
print((int(m[1])+int(m[3]))//2,(int(m[2])+int(m[4]))//2)")
adb shell input tap $B
sleep 4  # sizes are computed after the screen opens ("Calculating…")
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
adb pull /sdcard/ui.xml "$2" >/dev/null 2>&1
python3 -c "
import re
x=open('$2').read()
print([t for t in re.findall(r'text=\"([^\"]+)\"',x)])"
adb shell am force-stop com.android.settings
adb shell input keyevent KEYCODE_HOME
