#!/bin/zsh
# The iPhone Duo run (added; not part of the original benchmark). The three apps, signed under another team
# (dev.cwb.chatbench.*), measured with this folder's own tools, as warm.sh and idle.sh do for the iPhone 17 Pro:
#   launch  Apple's launch metric (first frame), 10 launches per app, one test run each
#   video   recorded launches over USB (screenrec + analyze_launch2.py): 2 recordings x 5 launches per app
#   idle    65 s under Instruments' Activity Monitor (idle.py: physical footprint), 3 runs per app
# Apps alternate, and their order flips every round. Usage: DEVICE=<udid> ./duo.sh [launch|video|idle|all]
cd "${0:A:h}"
dev=${DEVICE:?set DEVICE to the iPhone UDID (xcrun devicectl list devices)}
typeset -A BID NAME
BID=(rn dev.cwb.chatbench.rn exact dev.cwb.chatbench.exact nitro dev.cwb.chatbench.nitro)
NAME=(rn Chat exact WhatsApp nitro Chat)  # process names, for idle.py (Nitro UI's is "Chat" too)
out=runs/duo; mkdir -p $out
t() { (cd ui && env TEST_RUNNER_BENCH_APP=$1 TEST_RUNNER_BENCH_BUNDLE=$BID[$1] TEST_RUNNER_ITER=$2 xcodebuild -project Bench.xcodeproj \
  -scheme Bench -destination id=$dev -derivedDataPath build test-without-building -only-testing:BenchUITests/BenchTests/$3 \
  -resultBundlePath ../$out/$4.xcresult 2>&1) | grep -E "measured|error:|BENCH" ; }
order() { (( $1 % 2 )) && echo rn exact nitro || echo nitro exact rn; }
step=${1:-all}
if [[ $step == all || $step == launch ]]; then
  rm -rf $out/ff-*.xcresult(N)
  for a in $(order 1); do echo "== launch metric $a"; t $a 10 testLaunchFirstFrame ff-$a; done
fi
if [[ $step == all || $step == video ]]; then
  # The capture device can deliver no frames on its first use: a throwaway 5 s recording wakes it up.
  ./screenrec $out/warmup.mov $out/warmup.csv 5 > /dev/null 2>&1
  for r in 1 2; do for a in $(order $r); do
    [[ -n $ONLY && " $ONLY " != *" $a-$r "* ]] && continue  # ONLY="rn-1 exact-1" redoes just those recordings
    echo "== video $a round $r"
    rm -rf $out/video-$a-$r.xcresult
    ./screenrec $out/video-$a-$r.mov $out/video-$a-$r.csv 90 > $out/video-$a-$r.log 2>&1 &
    sleep 3; t $a 5 testLaunchForVideo video-$a-$r; wait
    python3 analyze_launch2.py $out/video-$a-$r
  done; done
fi
if [[ $step == all || $step == idle ]]; then
  for r in 1 2 3; do for a in $(order $r); do
    echo "== idle $a round $r"
    rm -rf $out/idle-$a-$r.trace
    # proof the app was still on screen near the end (Auto-Lock would background it): a screenshot at ~60 s
    (sleep 62; xcrun devicectl device capture screenshot --device $dev --destination $out/idle-$a-$r-60s.png > /dev/null 2>&1) &
    xcrun xctrace record --template 'Activity Monitor' --device $dev --output $out/idle-$a-$r.trace --time-limit 65s --launch -- $BID[$a] > /dev/null
    wait
    python3 idle.py $out/idle-$a-$r.trace $NAME[$a]
  done; done
fi
