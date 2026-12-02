#!/bin/zsh
# The whole Android run on one phone, three apps (added; not part of the original benchmark). Usage:
#   ANDROID_SERIAL=<adb serial> ./run.sh
# 1. installs the three release APKs fresh: React Native and Nitro UI with their baseline profiles (.dm), as Android
#    Studio does; Exact as its build writes it (no profile: its app is Rust, native code), and prints ART's state
# 2. reads Settings > Apps > <app> > Storage & cache for each app (storage.sh), before any launch
# 3. Do Not Disturb on for the runs (restored to its previous state at the end)
# 4. launch.py: 10 cold starts per app, no recording (Android's first-frame time)
# 5. launch.py --record: 10 more, filmed with screenrecord at full resolution (messages on screen; footage)
# 6. memory.py: 3 runs per app, dumpsys meminfo every 10 s up to 60 s
cd "${0:A:h}"
: ${ANDROID_SERIAL:?set ANDROID_SERIAL to the phone (adb devices)}
root=../..
out=results; videos=${VIDEOS:-../runs/pixel-8a-launches}; mkdir -p $out $videos  # bench/runs is gitignored
rn=$root/rn/android/app/build/outputs/apk/release
nitro=$root/nitro-ui/android/app/build/outputs/apk/release
exact=$root/exact-app/target/android/app/outputs/apk/release
pkgs=(com.magrinj.rn fr.magrin.chatbench com.example.chat)
for p in $pkgs; do adb uninstall $p > /dev/null 2>&1; done
adb install-multiple $rn/app-release.apk $rn/baselineProfiles/0/app-release.dm || exit 1
adb install $exact/app-release.apk || exit 1
adb install-multiple $nitro/app-release.apk $nitro/baselineProfiles/0/app-release.dm || exit 1
adb shell dumpsys package dexopt | grep -A3 -E "\[(com.magrinj.rn|fr.magrin.chatbench|com.example.chat)\]" | tee $out/dexopt.txt
for p in $pkgs; do ./storage.sh $p $out/storage-$p.xml | tee $out/storage-$p.txt; done
zen=$(adb shell settings get global zen_mode)
adb shell cmd notification set_dnd on
trap "adb shell cmd notification set_dnd $([[ $zen == 0 ]] && echo off || echo on)" EXIT
python3 launch.py --runs 10 --out $out/cold-first-frame.csv || exit 1
python3 launch.py --runs 10 --record --out $out/cold-video.csv --videos $videos || exit 1
python3 memory.py --runs 3 --out $out/memory.csv || exit 1
adb shell dumpsys package dexopt | grep -A3 -E "\[(com.magrinj.rn|fr.magrin.chatbench|com.example.chat)\]" > $out/dexopt-after.txt
