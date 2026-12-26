# Unknot Research Sandbox acceptance

## Compatibility checks

26 December 2026 JST · development branch · Windows x64 · Godot 4.3
Mono 77dcf97d8 · Jolt 0.13.0-stable · Python 3.12.14.

Baseline [v1.0.0](https://github.com/kakushin772/unknot-research-sandbox/releases/tag/v1.0.0)
is commit `1644015446f4aa514f38697f18340f694b127e33`.
Candidate runtime SHA-256
`a006dcf22a78d5dce5abe1fb61844e3e37cb5ee1b9c4d9e672d9a9b65de247b3`.
All inputs and recordings were synthetic. Each game check used
`Play Free Mode Sandbox.cmd`. The solver scripts, physics presets, profile
schema, engine settings and experiment driver match the baseline.

| Test | Evidence on this machine |
| --- | --- |
| Offline checks | 86 unit tests and 23 independent motion inspector checks passed. |
| Existing experiments | Both v1.0.0 traces from `gameplay.json` and `example.json` verified with maximum center error 0.00000000. |
| Existing recordings | Two Agent clips from those runs and four Player clips from the old `--drag-check` at 3, 5, 10 and 13 crossings reproduced every sample with maximum center error 0.00000000. |
| Window close | Two synthetic prefixes from a v1.0.0 recording ended during a drag and a Swap. Both the old launcher and the candidate reproduced them with zero measured error. No final outcome was added. |
| Live release | At 3, 5, 10 and 13 crossings the release oracle checked 362 updates over six releases, including re-grab. Maximum deviation was zero. All four clips reproduced with zero measured center error. |
| Experiment options | Both opposing flag/file combinations failed without replacing the previous trace. Matching pairs ran. An unlabelled config selected Gameplay by default and Research when requested. |
| Mode changes | Seven sessions retained the seeded walk, row IDs and valid walk controls. Tests covered failed saves, a persistent warning after leaving the library, starting a new recording, cancelling a restart, discarding unimported PD edits, applying a custom profile and resetting it. |
| Free play | Both windowed suites passed, with 20 consecutive diagram switches per mode through 64 crossings. Two injected discontinuities per preset confirmed the expected difference. Research rolled back exactly. Default Gameplay did not rewind the drag. |
| Recording tools | Both viewer suites passed, including scrubbing, export and duplicate export. Each checked 15 recordings and seven full reruns with zero measured center error. |
| Default 192 MiB cut | 64 crossings, 1,166 bodies, 12,000 ticks. Each Agent trial produced 11,420 and 582 frames including the repeated boundary. Gameplay on the candidate and Research on the preceding development build (`5db81111…8274a` runtime) both reran with zero maximum error. Only `recording.py` changed in the runtime after that Research run, to support interrupted player actions. The final comparator also rechecked both Research streams with zero measured error. |
| Forced cuts in isolated copies | With a 100 KiB frame threshold, Player clips at 3, 5, 10 and 13 crossings replayed across 5, 7, 10 and 17 volumes. With a 32 KiB threshold the two Agent examples replayed across 3 and 6 volumes. Maximum center error was zero. |

### Reproduce the compatibility checks

Use separate test checkouts with the same launcher dependencies. Run the
[offline and game checks](#reproduce) in the candidate. In the clean
v1.0.0 checkout run each of `--run gameplay.json`, `--run example.json`
and `--drag-check`. Keep each scratch trace before the next experiment.
Copy only the synthetic clip directories named by `ARCHIVED` and
`PULL_CLIP` into the candidate's ignored `recordings/` directory. Run
`--verify` on both original traces and `--resimulate` on the six IDs.
For a negative check use `--mode research --run gameplay.json` and
expect an error before the game boots.

For a long trial repeat the following with a clean test checkout.
It writes two sets of local volumes and can take several minutes.
For the strict preset use `physics_mode='research'` in a separate copy.
Keep ample space beyond the launcher's 1 GiB floor.

```powershell
$game = '.\Play Free Mode Sandbox.cmd'
$py = '.\.venv\Scripts\python.exe'
New-Item -ItemType Directory -Path .godot -Force | Out-Null
& $py -B -c "import json; open('.godot/long.json','x').write(json.dumps(dict(protocol='free-mode/1', example=64, physics_mode='gameplay', seed=22, actions=[dict(op='wait',ticks=300)]*40)))"
if ($LASTEXITCODE) { throw 'Could not create a new test file' }
& $game --run .godot\long.json
if ($LASTEXITCODE) { throw 'Long run failed' }
$ids = (Get-Content -Raw .godot\run.json | ConvertFrom-Json).recording_ids
if ($ids.Count -lt 2) { throw 'Expected an automatic cut' }
& $game --resimulate $ids[-1]
```

For forced Player cuts use a disposable copy only. Change
`VOLUME_BYTES` in `recorder.gd` to `100 * 1024` **before** generating and
replaying its clips. Run `--drag-check` and use the last ID for each
diagram. This changes the runtime fingerprint. Never mix those clips
with the primary trial. For short Agent runs use another copy with
`32 * 1024` and run the two example experiments followed by
`--resimulate` on each final ID. The 87-frame Gameplay example fits
in a single volume at 100 KiB.

### Scope

Save failures were injected in the game test. No disk was filled.
The two interrupted gestures were generated by truncating synthetic
records at complete samples and sealing test metadata. No real user
session or OS crash was involved. A fresh recording cannot recover
unwritten data. A manual save or idle stop followed by new input is
a separate continuation and can be watched or exported individually.
Full reruns require all linked volumes, matching dependencies and a
compatible runtime. See [limits](METHOD.md#validation-and-export).
The long tests use waits to exercise automatic cuts. They do not measure
interactive performance at 64 crossings. These checks do not establish
identical results on other hardware.
The following historical results belong to the tagged release.

---

## v1.0.0 acceptance report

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
