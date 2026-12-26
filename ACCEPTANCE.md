# v1.0.1 Windows installation acceptance

26 December 2026 JST · Windows x64 · Godot 4.3 Mono 77dcf97d8 ·
Godot Jolt 0.13.0-stable · CPython 3.12.14 x64.

**Scope.** Installation hotfix based directly on v1.0.0
(`1644015446f4aa514f38697f18340f694b127e33`). The launcher is the only changed
runtime file. The experimental draft PR is excluded. No change to
solvers, profiles, PD generation, game controls or recording formats.

## Clean install and control

The control used a fresh GitHub download of the v1.0.0 source archive.
Godot and the standard Jolt ZIP came directly from GitHub Releases.
Godot passed the upstream SHA-512 check. The Jolt release ZIP matched the
[measured SHA-256](AUDIT.md#jolt-installation-correction). A new uv-managed
Python interpreter, local venv and uncached installation of all six pins
passed `pip check`. The test cleared interpreter overrides. No existing
project, extension directory, engine cache, tape or local layout was used.

The unmodified v1.0.0 launcher rejected that Jolt ZIP before boot.
Replacing only the launcher and adding its offline tests in the same
workspace gave the following results. All inputs were synthetic.

| Test | Result |
| --- | --- |
| First launch without arguments | Responsive Free Mode window, Gameplay, JoltPhysicsServer3D and five crossings. Normal window close saved a 135-frame Player clip. |
| Payload selection | Exactly four files installed. Missing paths and wrong archives were rejected without replacing the last trial. |
| Gameplay, Research and seeded walk | `gameplay.json`, `example.json` and `walk.json` passed independent audits and fresh trace verification. |
| Native replay | The Player clip and all three Agent clips resimulated with maximum center error 0.00000000 on this machine. |
| Both windowed game suites | Gameplay and Research each passed 20 consecutive diagram switches including 64 crossings. Both suites reported zero failures for PD, seeded redraw, retry, drag and Swap checks. |
| Offline tests | 75 unit tests including root and wrapped ZIP layouts, missing files, duplicate entries and unknown digests. All 23 motion inspector checks passed. |

Follow the [installation steps](README.md#run-on-windows-x64) in a new
directory. Use [local validation](README.md#validate-locally) to repeat
the checks. A real legacy ZIP was unavailable for this run. The old hash
is retained and its wrapped layout was tested with a synthetic archive.
Results cover one Windows machine. Input reruns still require matching
source and dependencies. Keep old checkouts for their original trials.

v1.0.1 runtime source SHA-256
`ff267692dff7c16b16288b5515a8995623e2442415aa071b1bb66eee6c0156d8`.

---

# v1.0.0 acceptance report

25 December 2026 JST · Windows x64 · Godot 4.3 Mono 77dcf97d8 · Jolt
0.13.0-stable · Python 3.12.14. All scenes, inputs and
recordings in these checks were generated for testing.

**Passed on the tested Windows system.** Gameplay starts by default,
with render-time release damping and no whole-drag rollback. Research
keeps the R5 motion checks, rollback and single-crossing Swap rule.
Both solvers run at 60 Hz. The evidence below applies to this build,
the listed fixtures and the recorded trajectories.

## Clean source check

The release check started with only the tracked source files, no engine
cache, extension directory or recordings. The launcher used separately
installed Python dependencies, Godot and the verified Jolt archive.

| Test | Result |
| --- | --- |
| Preset switching and JSON controls | Seven sessions starting in Gameplay. Both modes, custom settings, validation, reset and the rollback toggle passed. |
| Seeded redraw | The same four moves, seed 7 and 12 row IDs survived the switches. |
| Live release on 3, 5, 10 and 13 crossings | Six releases and 368 updates matched the velocity and timer check. All four clips reran with zero maximum center error. |
| Experiment verification | `gameplay.json` passed observational validation. `example.json` and `walk.json` passed strict validation. All three fresh runs matched the recorded step boundaries with zero maximum center error. |
| Automated checks | 72 unit tests and 23 motion-detector checks passed. |

The clean check repeated part of the validation below on the same runtime
source. Counts in the two sections are reported separately. The controls also passed a manual playtest. No player data is distributed.

## Controller comparison

The actual Windows launcher opened the game at 1280 × 720. A driver sent
mouse presses, motion and releases through the viewport on 3, 5, 10 and
13 crossings. Each pull lasted about one second at 60 physics ticks/s.
The 5-crossing case also released, grabbed again during damping and
released the new hold. An empty click left damping active. A valid new
grab received one last update from the previous release and no stale
updates during the new hold.

| Render schedule | Damping calls per full release | Assisted calls | All calls checked | Player clips rerun |
| --- | ---: | ---: | ---: | ---: |
| Fixed 30 | 16 | 5 | 83 | 4 |
| Fixed 60 | 31 | 10 | 158 | 4 |
| Fixed 144 | 73 | 22 | 368 | 4 |
| Live VSync | 73 | 22 | 368 | 4 |

The independent [controller check](release_oracle.gd) recomputed each
body's linear and angular velocity from its state immediately before
each update. It checked 24 releases and 977 render callbacks, including
source resets, 0.5 s damping, 0.15 s descent assistance, sphere support
and terminal time steps. Maximum measured velocity and timer discrepancy
was zero. The comparison uses the source mapping in
[STABLE_SOURCE.md](STABLE_SOURCE.md). It does not run a commercial build.

The original timer preserves small positive floating-point remainders.
A final callback can apply a nearly zero exponent. The assist still
uses the whole frame's acceleration budget when the timer is positive
at frame start. The observed callback counts reflect this behavior.
The live run recorded three distinct delta values. Up to three calls
occurred between adjacent physics samples. All 16 input reruns matched
the timing sequence and had **zero maximum center error**. Different
render schedules can produce different trajectories and completion ticks.

## Drag and guard regression

On each of the same four diagrams, the window tests performed one Swap,
a short drag, a sustained pull, then a fast cross-board pull. Both
default and guarded sessions were separately recorded and rerun.

| Rows | Default lateral travel | Lift | Rebound distance | Full-drag resets |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 3.698 | 5.117 | 2.654 | 0 |
| 5 | 3.763 | 5.194 | 2.559 | 0 |
| 10 | 3.572 | 5.095 | 1.913 | 0 |
| 13 | 3.774 | 4.926 | 3.058 | 0 |

Distances in world units refer to the sustained pull. Each new pull
starts from the preceding action's result. With the optional R6 guard,
the 10-crossing pull triggered one rollback with zero restoration error.
A shorter follow-up succeeded. All eight reruns passed the per-sample comparison with zero maximum
center error.

The [swept centerline check](inspect_motion.py) reported zero ordinary
crossings and zero uncertain contacts over 2,001 release-test intervals,
1,520 other default intervals and 1,584 guarded intervals. Eight
requested Swaps each had one reversal. The one guarded restoration was
classified separately. This test examines straight interpolation between
saved centerlines. It cannot exclude all contacts on tube surfaces or
within hidden solver substeps.

## Unchanged controls and recordings

- Research and Gameplay each completed 20 consecutive windowed diagram
  switches through 64 crossings. Invalid input, PD import, retry, seeded
  redraw and zoomed Swap passed. Research rejected two artificial
  discontinuities with zero restoration error. Default Gameplay did
  not rewind either fault. Injected faults were excluded from the motion
  audit.
- For `example.json`, the R7 and v1.0.0 Research runs had byte-identical
  frame and event streams, all 147 samples, action outcomes and metrics.
  The Research preset fingerprint stayed
  `e75d7cef4aa2c41ec2c52c814359c21d85d8c9e6c6a01434face1704aed1b879`.
  The Gameplay example changed from 86 to 87 samples with render timing.
  Both synthetic R7 clips passed inspection and export in v1.0.0. The launcher refused
  a rerun under a different release clock or runtime.
- The native playback review passed in each mode with 15 clips and seven
  full reruns per mode. All 14 had zero maximum center error. Scrubbing
  matched all 65 live Gameplay samples and 125 Research samples. Both
  modes passed pause, stepping, speed changes, Agent playback, 64-row
  playback, idle closure and repeated export.

## Live performance

The renderer used an RTX 4060 Laptop GPU at 1280 × 720 with VSync and
native recording enabled. A three-second vertical sinusoidal drag of
amplitude two world units followed three idle seconds per diagram.
Times exclude startup, routing and release. A separate recording review
ran on this machine during testing. All four benchmark clips independently
reran with zero maximum center error. This sample does not predict
throughput on a different machine or larger diagram.

| Rows | Drag FPS | p95 frame ms | Physics Hz |
| ---: | ---: | ---: | ---: |
| 3 | 144.3 | 8.77 | 60.0 |
| 5 | 144.1 | 9.25 | 59.9 |
| 10 | 144.0 | 9.35 | 60.5 |
| 13 | 143.6 | 10.86 | 60.1 |

## Reproduce

Follow the [launcher setup](README.md#run-on-windows-x64). Run one
command at a time in a separate test checkout. The commands create
synthetic recordings, test configurations and local traces.

```powershell
$game = '.\Play Free Mode Sandbox.cmd'
$py = '.\.venv\Scripts\python.exe'
& $py -B -m unittest discover -s router
& $py -B inspect_motion.py --self-test
& $game --switch-check
foreach ($config in 'gameplay.json','example.json','walk.json') {
    & $game --run $config
    & $game --verify .godot\run.json
}
foreach ($rate in '30','60','144','live') { & $game --release-check $rate }
& $game --drag-check
'{"physics_mode":"gameplay","physics_overrides":{"guard_rollback":1}}' | Set-Content .godot\guarded.json -Encoding ascii
& $game --physics .godot\guarded.json --drag-check
& $game --mode gameplay --check-window
& $game --mode research --check-window
& $game --mode gameplay --paired-benchmark
& $py -B review_recordings.py --mode gameplay
& $py -B review_recordings.py --mode research
```

For each `RELEASE_CLIP` or `PULL_CLIP` line, enter the printed ID from
the third column when prompted.

```powershell
$clip = Read-Host 'Recording ID'
& $game --inspect $clip
& $game --resimulate $clip
& $py -B inspect_motion.py $clip
```

Runtime source SHA-256
`ff05450353e6a2aa7591b10de6d06916fdc228cd07473584c841fc8f2ec109f2`.
Gameplay preset SHA-256
`339b973268bde06d36a0860f4930a2bf2fa172d3d85f9539ed47a49249c7464d`.
See [experiment methods](METHOD.md) for the event format and validation.
