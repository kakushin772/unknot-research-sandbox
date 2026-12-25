# R5 acceptance on Windows x64

25 December 2026 · Godot 4.3 Mono 77dcf97d8 · Godot Jolt 0.13.0-stable
at 60 Hz · Python 3.12.14 with the six pinned packages.

All inputs were synthetic. The launcher ran from independent clean copies
of the indexed source. No model service, human gameplay data or private
diagrams were used. See the [method](METHOD.md#native-recordings) and
[distribution review](AUDIT.md).

## Native recordings

The recording review produced 15 distinct clips in a fresh library.
Three agent trials and five player clips survived restarts. The other
seven clips came from fresh input reruns. The driver supplied player
input to a rendered game window. The agent used the local JSON interface.

| Initial trial | Physics samples including frame 0 | Maximum center error |
| --- | ---: | ---: |
| Agent, three crossings and a rejected target | 147 | 0 |
| Agent, 32 certified moves then play | 147 | 0 |
| Agent, 64 crossings and an occluded target | 147 | 0 |
| Player, Swap, drag, miss, zoom and labels | 125 | 0 |
| Player, retry and invalid import before idle close | 1,809 | 0 |
| Player, four certified moves with seed 7 | 14 | 0 |
| Player, 64 crossings after switching diagrams | 54 | 0 |
| **Total** | **2,443** | **0** |

Two distinct checks passed.

- **Reading stored observations.** All 125 decoded samples in the
  three-crossing window matched the corresponding live dictionaries
  exactly. The check included bodies, crossings, counters, interaction,
  camera and label settings. It exercised pause and resume, both step
  directions, endpoint clamping, 0.25× through 4× and a timeline drag
  to frame 90. The live rope stayed frozen while browsing. Switching
  clips with different rope lengths and loading an agent clip worked.
- **Running the inputs again.** New Jolt simulations reproduced all
  2,443 samples within a 0.02 world-unit tolerance without feeding back
  stored body positions. The comparator also checked signed crossing
  identities, held bodies, guard stops, action results and counters.
  A separate normal launch started the five-crossing board. Closing
  its window saved 201 samples. Opening it via `--watch` created no
  duplicate. Its fresh rerun also measured zero error.

The remaining player clip was a five-frame continuation made
with the Save button after leaving the library. It exported all nine
files. The launcher declined to treat it as a complete initial trial.
For the 125-sample clip, two exports created separate directories with
byte-identical contents. The four CSV tables had 125 frame rows, 9,750
body rows, 375 crossing rows and 30 event rows. Event payloads matched
the JSONL data and metadata matched the original actions and metrics.

A separate 64-row agent trial used seed 7 and 24 waits of 300 ticks
with 180 rest ticks each. At the 192 MiB threshold the recorder split
into 11,420 and 102 samples. The independent reader validated both
streams. The second volume linked to the first and its opening sample
matched the previous final state. Removing that repeated boundary
left 11,521 samples for 11,520 ticks.

### Failures found and corrected

After switching diagrams, a 64-row trial differed from a fresh start
by 0.06401558 world units at frame 0. Each layout now gets a fresh
physics space, so earlier body allocation order does not affect the new
trial. The old render scenario stays alive through the viewport change.
The original world is restored on exit. The repeated window test closed
cleanly and the 64-row comparison returned zero error.

An invalid PD can reset the live idle timer without changing the rope.
A fresh simulation now follows the recorded length instead of applying
another idle cutoff. Changed engine builds, altered result details and
out-of-range event frames now fail validation or comparison.

## Regression coverage

- 50 Python tests passed, including cases for damaged streams,
  recomputed digests, mismatched engine versions, altered results, CSV
  escaping and independent signed projection checks.
- The headless and rendered suites each made 20 consecutive switches,
  including returns from 64 to three crossings. Both rejected injected
  mid-tick collapses at 10 and 64 with zero rollback displacement.
  Fast drags, single crossing Swaps, retry, zoomed picking and seam
  checks passed.
- 30 original episodes and 31 action-boundary replays passed the
  independent audit. Every boundary comparison reported zero position
  error. The trials included R1, R2 and R3 round trips, a 32-step
  certified walk and the 64-row hidden-body rejection.
- The extended physics runs passed all 128 seeded small cases and all
  76 large cases. These covered every size 25–64 plus 36 walks. The
  largest accepted chain had 1,264 bodies. These two sweeps ran on
  the build immediately before the final recorder metadata, validation
  and idle-close changes. They ran with recording disabled. The rope,
  board, layout and guard code matched the final build.

The current resource budget is 64 PD rows and 1,280 linked bodies.
The 64-row example uses 1,166. This budget belongs to the layout and
physics implementation. It does not describe Spherogram's mathematical
limits. An awkward smaller input can still fail to fit. A reduced
diagram at the cap can have no allowed next move. These interaction tests
measure playability. They do not evaluate knot-solving performance.

For the previous sampling and diversity study, see
`git show 67f7f12:ACCEPTANCE.md`. The sampling distribution remains
bounded and nonuniform. A walk certificate covers the diagram before
a player Swap. A Swap can change the knot type.

## Recording during real-time play

The final run used the OpenGL compatibility renderer, an NVIDIA
GeForce RTX 4060 Laptop GPU, driver 592.00, VSync and a 1280×720
window. Recording remained on. Idle and drag samples each span
three seconds after warmup, excluding startup and settling. Physics
Hz is measured against wall time. No drag triggered the guard.

| Rows | Idle FPS | Idle p95 ms | Drag FPS | Drag p95 ms | Drag Hz |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 143.3 | 8.72 | 143.8 | 8.73 | 59.9 |
| 5 | 143.3 | 9.23 | 143.4 | 9.39 | 59.9 |
| 10 | 141.9 | 9.93 | 142.0 | 10.04 | 60.0 |
| 13 | 143.2 | 11.52 | 144.2 | 11.62 | 59.9 |
| 17 | 143.2 | 11.15 | 144.0 | 10.49 | 60.2 |
| 24 | 143.8 | 12.63 | 143.7 | 12.37 | 60.2 |
| 32 | 142.7 | 14.72 | 143.1 | 14.34 | 59.9 |
| 48 | 141.9 | 16.49 | 142.4 | 15.71 | 60.2 |
| 56 | 135.1 | 17.66 | 134.4 | 17.64 | 60.2 |
| 63 | 144.3 | 14.73 | 141.8 | 16.11 | 60.1 |
| 64 | 118.1 | 19.40 | 125.3 | 19.11 | 59.8 |

All 11 real-time drag recordings were run again in fresh physics
spaces with zero maximum position error across 4,611 samples.
The independent reader also verified all 30 agent recordings in the
full review (2,556 samples). Together with the seven recording trials and the normal launch, the
19 fresh reruns covered 7,255 physics samples. Some scenarios repeat.

These are local measurements. In an earlier run with multiple Godot
stress jobs on the same host, 56- and 64-row dragging fell to 8.3 and
7.0 FPS respectively. Both slow recordings reproduced with zero error
over 551 and 538 samples, including their actual 92- and 96-tick
warmups. The final benchmark ran after the other Godot jobs finished.
Do not assume real-time throughput under concurrent load.

## Reproduce

Use the [Windows setup](README.md) and a separate checkout for synthetic
clips. Run each command after the preceding process exits.

```powershell
python -B review_recordings.py
python -B review.py --window
& '.\Play Free Mode Sandbox.cmd' --walk-check
& '.\Play Free Mode Sandbox.cmd' --stress
```

To repeat the real-time comparisons, start with an empty test library
and run `review.py --window` on its own. Then use the following loop
before launching another session. The list is captured once so the
new comparison recordings cannot enter the same loop.

```powershell
$game = '.\Play Free Mode Sandbox.cmd'
$clips = & $game --recordings | ConvertFrom-Json
foreach ($clip in $clips) {
    if ($clip.source -eq 'player') { & $game --resimulate $clip.id }
    else { & $game --inspect $clip.id }
    if ($LASTEXITCODE -ne 0) { throw $clip.id }
}
```

The tested recording and full review source fingerprint was
`f8543e88f259f850d532ed792790361c0dfd090875df7086fd8f0714b3a246da`.
`protocol.runtime()` excludes documentation, JSON fixtures and unit tests.
Keep configs, versions and recording IDs with any reported results.

## Scope

Use the saved samples to review what actually happened. A fresh
simulation requires a complete initial clip and matching versions.
Hardware, scheduling and build differences can affect reproducibility.
Checksums detect corruption but do not authenticate authorship.
The tests did not force a disk-full condition or a crash.
Swept checks cover the sampled centerlines and their linear
interpolation. They cannot certify every solver substep or
every possible drag. Recordings remain local and are excluded from
source packages.
