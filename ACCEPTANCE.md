# Windows x64 acceptance · research candidate R4

Validated on 25 December 2026. Godot 4.3 Mono 77dcf97d8, Godot
Jolt 0.13.0-stable at 60 Hz, Python 3.12.14 and six pinned packages.
[Distribution review](AUDIT.md) and [notices](THIRD_PARTY_NOTICES.md)
cover a separate decision. These results concern the tested source and host.

## What the 64-row budget means

The former limit of 24 was a layout and solver budget of 480 linked
rigid bodies. The generator now accepts single-component PDs up to 64
rows with up to 1,280 bodies. The generated 64-row example uses 1,166.
The budget limits resource use and keeps the tested chain within the
play area. It is not a mathematical limit of Spherogram. A smaller but
awkward input can still exceed the geometric limits.

Large layouts can use an outer-face construction. A spatial filter
reduces unnecessary segment checks. The game shares swept XY bounds
between collision and intersection checks and narrows the search for
matching crossing IDs along the closed rope. The game continues to check
motion at the configured physics tick rate. The player can zoom around the
cursor and return to the fitted view.

## Certified randomization

We used the same four-step mixed policy, seeds 0–7 and generated examples
22, 23 and 24 in R3.1 and R4, with the default cap of each version.
R3.1 produced 8/24 accepted layouts. Its 23-row cases exhausted the
layout budget and the 24-row source had no legal move. R4 produced
24/24 accepted layouts on their first attempts. This comparison includes
the larger allowed path range. It does not isolate any single optimization.

| Sources | Seeds per source | Accepted layouts | Move certificates | Sum of within-source signed keys |
| --- | ---: | ---: | ---: | ---: |
| 3, 5, 10, 13 | 32 | 128/128 | 512 | 125 |
| 22, 23, 24 | 8 | 24/24 | 96 | 24 |
| 25, 32, 40, 47, 48, 56, 60, 62, 63 | 4 | 36/36 | 144 | 34 |

Each grid starts with seed 0. Every result matched a second draw, then
the surveys matched in separate Python processes, including the digests
of coordinates, anchors, moves, certificates, surviving IDs and attempt
counts. Repetitions are possible. Four seeds at 63 rows produced two
signed keys. The keys describe diagrams within a source knot. They do
not count distinct knots.

[walk.json](walk.json) requests 32 certified moves from three crossings
and covers all five move families. [walk24.json](walk24.json) requests
one insertion from 23. [walk64.json](walk64.json) requests one from 63.
Only the starting and final diagrams enter the physics scene. The walk
certificate ends before any player Swap, which can change knot type.

## Game and replay evidence

All three launcher suites returned zero. A clean checkout ran the
Windows entry point for the full review. Separate checkouts ran the
long grids. The test data were synthetic.

- 41 Python tests passed. Cases include malformed and oversized PDs,
  forged move evidence, chirality, exact survivor mappings, geometric
  comparisons against exhaustive checks and cap behavior.
- The headless and rendered checks each switched examples 20 times.
  The sequence included returning from 64 to three rows. Both checks
  exercised zoomed picking and Swap, inspected pin disposal, tested
  fast drags and blocked an injected mid-tick collapse at 10 and 64
  rows with zero rollback displacement. Seam and double-crossing
  tests passed. R1, R2 and R3 round trips recovered signed keys.
- The original 128 seeded endpoints passed live Swap and drag trials.
  A single Jolt job-queue warning appeared during the three-row group
  while other reviews were running. No trial failed. Separate cold
  starts for seeds 24–31 repeated the redraw and 90 waiting ticks
  without a warning or guard rejection. This narrow rerun did not
  repeat the entire simultaneous workload.
- The large stress suite passed 76/76 trials. Each integer size 25–64
  was loaded, plus the 36 seeded walks in the final grid row above.
  They used 52 path attempts. Each trial required a confirmed single
  Swap, visible drag, measurable displacement, release and settling.
  The largest accepted chain used 1,264 bodies at source 62, seed 2.
- 30 original episodes and 31 native replays passed independent audit.
  The extra replay rendered the trefoil. Maximum position error at
  recorded boundaries was 0.00000000 for all 31, below the 0.02 world
  unit tolerance. No saved solver state was injected. The 64-row
  example confirmed one Swap, rejected a now-hidden body, dragged a
  visible body and waited. These are interaction tests, not solutions.

## Rendered performance

The original 24-row game could not open these large fixtures. After
raising the budgets and before changing the per-tick checks, an exploratory
run measured 57.6 FPS dragging 48 rows and 5.3 FPS dragging 64. Each value
is one local window sample. Hardware, load and scheduling affect the result.

The final run used OpenGL compatibility, NVIDIA GeForce RTX 4060 Laptop GPU,
driver 592.00, 1280×720 with VSync. Each idle and active interval lasted
three seconds after warmup, without a fixed rendering speed. Times exclude
generation, startup and release settling. The last column counts physics
ticks per wall-clock second while dragging.

| Rows | Idle FPS | Idle p95 ms | Drag FPS | Drag p95 ms | Drag Hz |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 143.3 | 8.20 | 144.2 | 8.40 | 59.9 |
| 5 | 143.3 | 8.57 | 144.1 | 8.58 | 59.9 |
| 10 | 144.1 | 9.04 | 142.1 | 9.01 | 59.9 |
| 13 | 142.9 | 10.40 | 143.5 | 10.25 | 59.6 |
| 17 | 143.1 | 9.95 | 143.6 | 9.86 | 60.2 |
| 24 | 143.3 | 11.79 | 139.8 | 12.13 | 59.9 |
| 32 | 141.6 | 13.44 | 143.7 | 13.83 | 59.9 |
| 48 | 133.0 | 17.50 | 135.1 | 18.02 | 60.2 |
| 56 | 137.5 | 17.46 | 131.0 | 18.40 | 60.3 |
| 63 | 143.3 | 16.88 | 141.9 | 15.91 | 59.9 |
| 64 | 103.2 | 21.02 | 125.6 | 18.83 | 59.9 |

## Reproduce

Use the [setup](README.md) and run one command at a time in the prepared
Python environment. The grid checks can take several minutes.

```powershell
python -B router/survey.py
python -B router/survey.py --large
python -B review.py --window
& '.\Play Free Mode Sandbox.cmd' --walk-check
& '.\Play Free Mode Sandbox.cmd' --stress
```

The `protocol.runtime()` fingerprint of the tested source is
`bab604e534a6fce16191d0e8a9d21ec68120000858bc2e8068f1107f41689ac3`.
It excludes documentation, JSON fixtures and unit tests. Use the same
versions and configurations for comparisons.

## Limitations

A capped, reduced alternating diagram may have no admissible move.
For example, the generated 64-row source has no step within that cap.
A failed request retains the playable diagram. Sampling is bounded and
nonuniform. The collision checks concern sampled centerlines and their
linear interpolation. They cannot certify unobserved solver substeps,
all possible inputs or bit-identical execution on different hardware.
See [experimental method](METHOD.md).
