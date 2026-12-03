# Chat startup on a physical Pixel 8 running Android 16

The original Exact release showed matching messages 116.5 ms earlier than the patched Nitro UI release and reached half contrast 67 ms earlier. In the independent same-APK splash comparison, immediate exit brought Nitro to half contrast a median 118.5 ms earlier across eight matched pairs.

## Three-app reproduction

Each Pixel 8 entry is the median of ten process-cold starts per app per cohort (30 unrecorded launches and 30 filmed launches). Optical times start at the first recorded departure from Home. The last column transcribes the [published Pixel 8a results](../messages-on-screen.txt), which used the original Nitro UI 0.2.1 build.

| App | Android initial display, unrecorded | First matching messages | Readable messages | Published Pixel 8a drawn / readable |
|---|---:|---:|---:|---:|
| Exact, original release | 110 ms | 67 ms | 116.5 ms | 83 / 107 ms |
| Nitro UI 0.3.0, immediate exit | 146 ms | 183.5 ms | 183.5 ms | 225 / 283 ms |
| React Native, original release | 139 ms | 334 ms | 334 ms | 312 / 312 ms |

In 10/10 patched Nitro recordings the title, first matching messages and readable messages appeared in the same frame. The first filmed launch of each app is included. Recording granularity and other device activity can move an individual result by one or more refreshes.

Across the same ten films per app, the mean readability gap was 68.6 ms. Device-clock alignment places 30.8 ms of it between Home departure and Android’s initial-display event, and 37.8 ms between that event and readable messages. These are elapsed intervals. The first filmed Nitro launch took 268 ms. Excluding the first filmed launch of *each* app changes its readability median from 183.5 to 183 ms, Exact from 116.5 to 116 ms, and React Native remains at 334 ms. This checks sensitivity to the first trial. The films alone cannot identify a shader-cache miss.

[Thirty filmed launches](filmed.csv) · [Thirty unrecorded launches](unrecorded.csv)

## What the camera measures

Each film starts on Home. Time zero is the first recorded frame whose mean pixel difference from Home exceeds the benchmark threshold. “Drawn” is the first frame where the settled message pattern matches across the message region or either half of it (normalized correlation ≥0.75). Individual bubbles can appear earlier. “Readable” requires that match at ≥50% of settled contrast. One recorded frame can satisfy both. Android's initial-display time starts at the launch intent and ends at the first app frame. It has a different clock origin and can describe an empty window.

The Google-hosted physical Pixel 8 (shiba) ran Android 16, build BP4A.260205.001, at 1080 × 2400 and 420 dpi, with all three Android animation scales at 1×. Android Studio's live mirror was hidden and its screen-sharing virtual display disappeared while ADB remained connected. The filmed cohort used Android's on-device screen recorder at native resolution and 30 Mbit/s.

Each release launch used force-stop, Home, a three-second settle and an explicit activity start. App order reversed each round. The unrecorded cohort ran first. The filmed cohort used the repository's 1.5-second recorder lead-in and 3.5-second post-launch hold. Every included launch reported COLD. Process-cold starts can retain filesystem and graphics caches across launches. We completed transfer and optical analysis on the host. For most films the transfer ran during the next Home settle, after the recorded launch had ended. We scored the films with the repository's Android Home-departure and message-pattern functions. The branch uses the original RN and Exact apps and Nitro UI 0.3.0 with the default immediate splash exit. Pixel ART reported speed-profile / install-dm for RN and Nitro and verify / install for Exact. This matches the published Pixel 8a installation modes.

## Isolating Android's splash exit

Eight matched rounds used the same APK for both exit modes of each app. We alternated app and exit-mode order, retained the full bubble UI, and gave each app one launch and 4.5 seconds to persist caches before scoring. Exact defaults to immediate removal and its splashfade intent extra enables the platform exit. The diagnostic Nitro 0.3.0 APK defaults to the platform exit and its quickexit extra enables immediate removal. All eight enabled Nitro launches logged the callback. Exact has no callback instrumentation. Every median below covers eight launches per arm.

| Pixel 8 endpoint | Nitro platform | Nitro immediate | Exact platform | Exact immediate |
|---|---:|---:|---:|---:|
| Android initial display from intent, filmed | 136.5 ms | 141 ms | 108 ms | 104 ms |
| First matching messages from Home | 235.5 ms | 166.5 ms | 75 ms | 75 ms |
| Readable messages from Home | 285 ms | 166.5 ms | 251 ms | 116.5 ms |
| Android initial-display event to readable messages | 231.8 ms | 114 ms | 225.7 ms | 91.8 ms |

Within rounds Nitro gained a median 69 ms to first matching messages and 118.5 ms to readability (range 86–134 ms). Every pair favored immediate exit on both optical endpoints. Android initial display was a median 2.5 ms later with immediate exit. Title-to-matching-messages took 49 ms with the platform exit and zero with immediate exit, measured within each recording. In all eight immediate launches title, matching messages and readability first registered in the same recorded frame. Readability followed the removal callback by 35–53 ms. The callback and Android initial-display events were aligned with the film's embedded per-frame device timestamps. Exact had a 134 ms paired readability gain and a zero median paired difference in first matching messages.

The final benchmark APK installs the listener on the AndroidX SplashScreen in NitroActivity. The diagnostic APK installs a platform listener in MainActivity and logs its execution. On this API AndroidX 1.2.0 delegates registration and removal to the same platform methods. Both APKs contain the same release chat bytecode and drawables. The rebuilt Nitro runtime native binary differs, so the causal effect is estimated from the two modes of the same diagnostic binary. The three-app figures above separately measure the release branch itself.

[All 32 splash trials](splash-pairs.csv) · [Representative recording frames](nitro-splash-frames.png) · [First-frame runner](../../launch.py) · [Message detector](../../../messages_on_screen.py)

## Where the remaining time went on the Pixel 8

One additional unrecorded Perfetto trace per app followed the optical runs. All times in this table share the Android launch-intent clock. The first draw containing chat content was identified by RecyclerView binding real rows in Nitro and by the native canvas replay in Exact.

| Consecutive main-thread intervals | Exact | Patched Nitro | Extra time in Nitro |
|---|---:|---:|---:|
| Launch intent to first Android traversal | 93.9 ms | 106.6 ms | 12.7 ms |
| First traversal to first outer window draw | 4.6 ms | 42.4 ms | 37.7 ms |
| First outer draw to first outer draw containing the chat | 29.0 ms | 40.1 ms | 11.2 ms |
| **Launch intent to first draw containing the chat** | **127.5 ms** | **189.1 ms** | **61.6 ms** |

Android's first main-thread layout took 37.0 ms in Nitro and 0.07 ms in Exact. The Nitro layout contained exactly 170 non-overlapping Android StaticLayout construction slices totaling 9.5 ms. The benchmark measures 160 texts and ten photo captions on this width. This counts only the traced Android constructors. Later, the first populated RecyclerView layout took 17.3 ms, including 15.0 ms for 13 bind calls. The table counts only 11.2 ms of net extra time in that last interval because Exact also does work between those milestones.

Following the populated buffers to SurfaceFlinger's actual display frames gives 246.5 ms from launch intent for Nitro and 176.3 ms for Exact, a 70.2 ms difference in this trace pair. The ten-run optical readability gap was 67 ms. The different endpoints and independent launches limit the precision of that comparison.

Both warmed trace samples show platform graphics-pipeline creation and cache lookup. In the first 350 ms from intent, Nitro had 18 pipeline creates totaling 1.01 ms and Exact had 17 totaling 0.88 ms. The filmed cohort was collected separately. Per-launch shader hits or misses cannot be inferred from its video timing.

[Pixel trace measurements](pixel-traces.csv)

## What the two instrumented Samsung experiments explain

These probes used the original rich chat on the Galaxy S10 5G, Android 12 and Nitro UI 0.2.1. Different hardware, versions and timing endpoints prevent subtracting these phase durations from the Pixel's optical gap.

- Before any message rows, React mounted 29 native shell views. The ordinary root mount used 20.4 ms of main-thread CPU. Detailed instrumentation raised that to 23.2 ms and timed 11.7 ms in native view factories, including 3.5 ms for the list and 3.3 ms for the composer text input. Property updates took 2.2 ms and layout solving and application took 2.4 ms combined.
- Setting contentPadding posted the first native list update. The 200-row snapshot arrived in the same commit, before its layout effect. Moving the runnable to the front of the queue cut the median paired commit-to-handler interval by 15.7 ms and eliminated the standalone shell draw in 6/6 launches. In three filmed pairs the title appeared 68–83 ms later. Messages appeared 9 ms earlier, 16 ms later and 3 ms later respectively. This experiment preserved the original rich bubbles and all twelve row binds.
- In eight instrumented launches runtime construction took 14.0 ms median. Of this, Hermes VM creation took 8.0 ms, including 6.0 ms initializing the precompiled Hermes language builtins. The Java/native HybridData handoff accounted for another 2.6 ms of runtime construction.
- Executing the app bytecode took a separate 32.1 ms. This included 2.2 ms materializing the embedded transcript JSON string, 6.5 ms parsing it, and 15.4 ms measuring 160 message texts and ten photo captions before React mounted. Mapping the bytecode file took 0.04 ms in this instrumented path. The earlier APK-to-file copy is a separate operation. The Pixel 8's 1080 pixels at 420 dpi imply a width of 411.43 dp, which misses this benchmark's 402 dp precomputed text heights. The Samsung measurement gives the cost on that handset.

Exact's benchmark APK embeds a 202-record initial feed in the native render plan. It still decodes, lays out and draws those records at runtime. In the four earlier stock Galaxy traces, the native thread finished its first paint before starting the data worker. Nitro ships the fixture as a JSON string and materializes its initial feed on startup.

## Build identity

Benchmark source revision 35f15a629e582123502337e88e462a0822a97b4d derives from 2dbf0734d85eed768223c47e11b858444b585656. The Nitro 0.3.0 release APK SHA-256 is 64c277afc4e4bea7cf06d0def82965c59d7d830ba00a75cefb871719f0fff3e0. The independent framework branch hannojg/pixel-8-immediate-splash-exit contains the same Kotlin change at ceabfef. The measured APK was built from the benchmark branch and its Bun patch.

[Patch in the benchmark build](../../../../nitro-ui/patches/nitro-ui-runtime@0.3.0.patch)
