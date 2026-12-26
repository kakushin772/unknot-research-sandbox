# Reproducible trials · free-mode/1

## Study design

Use one configuration per episode. The public interface accepts an
ordered list of actions of any length from zero to 64. To inspect a state
before choosing the next action, replay the prefix and read the last
snapshot. No policy, planner, learning algorithm or model is required.
Treat the runtime source hash, physics mode, revision and complete
parameter fingerprint as part of the experimental condition. Group
results by those values. Keep this branch separate from v1.0.0 and earlier
trials even if the measured positions happen to agree.
For paired comparisons hold the input PD, seed, redraw flag, action
budget, rest interval and runtime fixed. Report rejected attempts and
verification failures alongside successes. Do not pool failed layouts
with unsolved episodes.

Edit a copy of [example.json](example.json). The launcher rejects unknown
fields, duplicate keys, malformed actions and out-of-range values before
starting an experiment. PD geometry is validated in the game.

| Config field | Meaning |
| --- | --- |
| `protocol` | Literal `free-mode/1` |
| `example` or `pd` | Choose an example (3, 5, 10, 13, 16 through 64) or a string containing a JSON PD or PD[X[…]] |
| `physics_mode` | `gameplay` (default) or `research`. Set explicitly for comparisons |
| `physics_overrides` | Optional sparse object of [numeric edits](PARAMETERS.md) for this mode |
| `seed` | Required unsigned 32-bit integer. Used only when redraw is true |
| `redraw` | Optional boolean, default false. Apply a certified Spherogram walk to the source |
| `walk` | Optional settings object, allowed only with redraw enabled |
| `rest` | Extra physics ticks after each accepted action, 0–180, default 0 |
| `actions` | Ordered array. Zero actions records the settled initial state |

| Action | Execution |
| --- | --- |
| `{"op":"swap","id":0}` | Right-click the current projection of that zero-based crossing ID |
| `{"op":"drag","body":5,"delta":[1,0],"ticks":20}` | Pick the visible body center, move the cursor linearly by the given world displacement, then release |
| `{"op":"wait","ticks":30}` | Advance the real solver without input |

Durations range from 1 to 300 ticks. Each displacement component is
bounded by ±50. Positive x is right and positive y is down. A drag must
stay inside the play area. An unavailable ID, hidden body, missed click,
ambiguous crossing or failed physical transaction is a rejected attempt.
A request never directly sets a solved state or increments the Swap count.

### Reproducing the runtime

For `--run`, an explicit `--mode` fills in a missing `physics_mode`.
If both are present they must agree. Supply `--physics FILE` instead
to deliberately replace the experiment's physics settings. A replay
uses the mode and full profile from its own trace or recording.

Archive the commit ID, original JSON, seed, trace and local environment
details for each study. Hashing uses the ordered 43-file manifest
`protocol.RUNTIME_FILES` with normalized line endings. Additional files
such as local analysis scripts do not participate. Include new runtime
inputs in this manifest when modifying the sandbox.

Normally the two runtimes must match exactly. The only forward exception
is from the published v1.0.0 source fingerprint to the specific candidate
hash in [runtime_compat.json](runtime_compat.json). The entry names the
proposed patch version. It does not indicate a published release. The
launcher recomputes the local hash and checks the Python version, packages
and Jolt version. The engine, physics profile and results must still pass
the normal comparison. A local hash is a reproducibility check, not proof
of authorship. Use a trusted checkout and retain the originals.

## Reidemeister walks

[walk.json](walk.json) gives a full example. A walk accepts exactly the
requested number of steps or fails. The default draws four steps. Shorter
paths never silently replace a longer request.

| Field | Default | Constraint |
| --- | ---: | --- |
| `steps` | 4 | 1–32 accepted moves |
| `min_crossings` | 0 | 0–64, including the source |
| `max_crossings` | 64 | 1–64, including all intermediates |
| `attempts` | 16 | 1–48 total path attempts from the source with one seeded RNG stream |
| `weights` | mixed | A nonempty subset of the five keys below with finite weights 0–10000 and at least one positive weight |

Default weights are `{"R1+":2,"R1-":3,"R2+":4,"R2-":4,"R3":6}`.
An explicit weights object replaces the defaults. Missing or zero weights
disable that family. For example `{"steps":1,"weights":{"R2-":1}}`
requires a single removable bigon. R3 is its own inverse on the matching
triangle. The new triangle may have different port and row indices.
A second random R3 may choose another location.

Each step enumerates Spherogram 2.4.1 strand handles, faces or ordered
triangles, sorts sites by row and port, chooses an available family by
weight, then shuffles its sites with a local seed. Above 24 rows,
R2+ shuffles eligible faces first, then visits ordered endpoint pairs
within each face in a lazy random permutation. This reduces the bias
toward a single large face. For ceilings above 24 the generator prunes
row counts that cannot satisfy the requested weights, bounds and
remaining number of moves. An explicit cap of 24 retains the earlier
small-diagram sampling policy. The worker calls
`reverse_type_I`, `reverse_type_II`, `reidemeister_I`,
`reidemeister_I_and_II` or `reidemeister_III` directly on a fresh copy.
If a simplifying primitive removes a different row or performs an RI
instead of RII the candidate is discarded. Temporary degree-two strands
supply handles on a crossing-free circle, or subdivide the exterior loops
of a two-crossing bigon. They add no crossings. `[]` denotes exactly one
circle. Empty links and multiple components are outside this protocol.

The walk excludes repeated signed signatures along a path. A dead end
restarts from the source. Only the final PD needs to fit the physical
layout. Intermediate steps are topological records, not solver frames.
After routing, the game checks the live projection and rejects an unsafe
initial state. It never runs a solver-assisted simplification to force a fit.
A high lower bound, tight cap or restricted weights can make a path
impossible. For example the alternating 64-row fixture is already at the
limit and has no distinct admissible move. The generator neither enumerates
all diagrams nor samples uniformly.

### Independent proof of each step

`certificate` contains the move, resulting PD and `survivors` for each
step. The latter maps each old row to its new zero-based row or null if
removed. `router/certificate.py` has no imports. It reconstructs a single
closed component, planar faces and a signed traversal on each side.
It checks the exact local change and every unaffected visit, allowing a
cyclic start or reversal of the entire component.

- R1 requires a monogon and both visits to the same crossing.
- R2 requires a bigon with opposite crossing signs. One arc passes over
  at both crossings and the other passes under at both.
- R3 requires a triangular face with a consistent top, middle and bottom,
  a corresponding triangle after the move and exactly three exchanged
  adjacent pairs. Crossing signs and over/under visits are preserved.

The verifier checks insertions by the inverse deletion criterion. It runs
during generation and again on the saved path, independently of the
Spherogram generator. A chain of these local moves is the evidence of
knot equivalence. Swaps after the walk are game actions and may change the
knot. See also [Ganzell et al., Reidemeister Moves in Gauss Diagrams](https://arxiv.org/abs/2005.12957)
for the signed traversal perspective.

Run `.\.venv\Scripts\python.exe -B router/survey.py` from the repository root to measure
pre-solver diversity for seeds 0 through 31. Add `--large` for the
grid in [router/survey.py](router/survey.py). Each accepted case is
generated twice. Repeat the command in another process and compare the printed
SHA-256 summaries, which cover complete accepted results in seed order. The signed key removes cyclic
start, traversal direction, crossing names and arc labels. It retains visit
order, depth and relative crossing rotation. This counts distinct diagram
signatures within a single knot type, not distinct knots. It does not
measure coverage of all equivalent diagrams. Record repeated signatures
when weighting a sample by seed, or deduplicate explicitly and report
that decision.

## Initial conditions and observations

The game builds a closed ring of radius-0.75 spheres with continuous
collision detection and Jolt pin joints. Both presets run at 60 Hz with
gravity toward negative z. Gameplay uses body damping 0, gravity 9.8,
pin iterations 4/2 and position correction 80%. Research uses body
damping 2, gravity 14, pin iterations 6/3 and correction 20%. Gravity and
body properties can be overridden. See [parameter details](PARAMETERS.md). The body budgets for 0–10, 11–15, 16–24 and
25–64 crossings are 146, 320, 480 and 1280. Routing checks spacing, clearance,
orientation and height. The large two-lap projection uses a compact
annular curve. Large graphs with a usable perimeter can also use an
outer-face layout. Orthogonal routing remains a fallback. Every route
must pass the same checks before being sent to the solver. The game checks the signed
projection after a target of 90 startup ticks. The final wait for a render
callback can add physics ticks at low frame rates. Use the stored `warmup`
count for the actual trial.
`anchors[row]` holds the original under and over body indices.
`row_ids[row]` maps the final PD row to its persistent crossing ID.
`next_id` is the first unused ID. Deleted IDs are never recycled on that
path. Reimport creates new IDs starting at zero. Arc labels may change.
`attempt` records the successful proposal number or zero without a walk. During play
IDs follow material coordinates around the ring, including the seam.
A vanished projection loses its ID. Newly detected crossings receive
increasing IDs. Treat ID continuity across a singular projection or rapid
motion as a local geometric estimate. Ambiguous matches can reject a
step under protection. Default Gameplay instead retires uncertain IDs.

`.godot/run.json` contains schema, normalized config, Python and package
versions, source fingerprint, engine, physics backend, tick rate, source
and resulting PDs, moves, anchors, initial state, steps and metrics.
Each state gives ordered centers `[x,y,z]` with z toward the viewer, live
crossings, swaps, clear ticks, guard rejections and pixels per unit.
`available.drag` lists center-pickable bodies, `available.swap` lists
on-screen IDs and `available.wait` permits waiting. Candidates can still
fail physical checks. At the initial fit, the screen origin for world (0,0) is (830,360) at
1280×720. For a crossing, `a<b` are fractional body indices, `gap` is
height at a minus height at b, and `turn` is the sign of the projected
edge determinant. Positive gap means a lies above b. The sign of
`gap * turn` survives exchanging a and b across the seam.

## Outcomes and limits

Each step records its action, actual success, reason, elapsed physics
ticks and observed final state. Research includes 48 settling ticks
after a release or exchange. Gameplay applies damping for 0.5 s of
render time with a 0.15 s descent assist. The elapsed tick count depends
on the intervening renders and their position relative to mouse-up.
The Agent driver fixes rendering at 60 Hz. Its time base is reproducible
but can differ from a player's display.
Stable counts the Swap when the local controller confirms it. The optional
R6 guard requires another 30 ticks before the exchange is accepted. A player can regrab during release.
Steps count all attempts. Swaps count confirmed exchanges.
Research requires 30 consecutive unheld ticks without projected crossings
for `completed`. Gameplay requires a clear projection, no hold or active Swap,
a finished release and every center within 0.5 of floor-relative z = 0.627282.
Neither criterion classifies the knot. `simulation_s` uses action ticks divided by
60. `wall_ms` times the action loop only, excluding initial routing and
startup. Fixed-speed replay timing cannot establish interactive FPS.
`--benchmark` renders at 1280×720 with the current display's VSync.
It samples each example for three seconds idle and three seconds while
dragging the outer strand through a vertical sinusoid of amplitude 18 px in Research. In Gameplay the amplitude is two
world units. Use `--mode gameplay --paired-benchmark` and its research
counterpart for the same two-unit amplitude on 3, 5, 10 and 13 crossings.
Each interval reports average FPS and the nearest-rank 95th percentile
frame time. Routing, warmup and final settling are excluded. It checks
actual displacement, release, settling and guard rejections.

### Stable observations

Gameplay defaults to `physics_overrides.guard_rollback = 0`. Body motion
drives the observations. Ambiguous correspondences retire the ID and
allocate new ones without moving or releasing any body. Jolt, continuous
collision detection and the Stable velocity limits stay on. A failed
Swap is a separate operation and restores its own checkpoint.

The launcher labels this condition `observational`. Initial PD and
signed geometry, coordinates, projected intersections, outcomes, counts,
metadata, checksums and fresh rerun comparisons are still validated.
Subsequent observations do not certify single-flip transitions or
knot conservation. Zero guard rejections is expected with the guard off.
Keep this condition separate in analysis. The exported frame table,
trajectory and metadata carry the validation level.

After a run, `.\.venv\Scripts\python.exe -B inspect_motion.py ID` independently tests the
linear interpolation of nonadjacent centerlines between sampled frames.
It isolates the roots of the coplanarity polynomial, then checks segment
intersection. Inspect the JSON counts and first implicated frame and
edge pair. Ordinary motion, entry into a Swap, its settling and rollback
are separate. Tangencies and ambiguous contacts are reported separately.
This diagnostic does not change the simulation or certify inaccessible
Jolt substeps. Run `--inspect ID` separately to validate each projection.

### Protected motion

Research always enforces these checks. Gameplay opts in with
`"physics_overrides":{"guard_rollback":1}`. Both use strict validation.
For each changed physics sample the sweep check seeks a separating axis for each
potentially overlapping pair of nonadjacent links over the entire linear
interpolation. Its XY bounds also filter projected intersection pairs.
The sum of two material coordinates modulo the ring length indexes
candidate crossing matches. Neighboring buckets include both endpoints
of any valid correspondence, even at the seam. The exact direction,
distance and height checks still decide the result. Adjacent links must avoid collapse or folding back.
A Swap alone may change heights discontinuously. Gameplay separately
checks the small XY approach before elevation. During the vertical
exchange XY stays fixed and
exactly the selected depth order must reverse immediately and remain
reversed through settling. A failed transaction restores body transforms,
velocities, sleep flags and crossing metadata. A Custom rollback can
also stop the restored velocities. Gameplay permits a larger temporary
link bound during Swap, then checks the regular limit before accepting. The checks can reject near
misses. They cover sampled centerlines and their linear interpolation.
They cannot certify hidden Jolt substeps, tube surfaces or arbitrary
motions mathematically. Solver caches are not serialized.

The separate Python observer reconstructs intersections from centers,
checks PD visitation, signs, budgets and outcome counts. Strict validation
also enforces locality and signed crossing transitions.
Action-boundary snapshots alone cannot prove intermediate motion or dwell
time. Replay regenerates the trial through the viewport, checks versions
and compares each boundary, including signed IDs, actions, candidate sets
and tick counts. Maximum permitted center drift is 0.02 world units.
Wall time is excluded. Inspect `.godot/replay.json` on success. No
bit-identical or cross-platform physics guarantee is made. A failed
verification invalidates the trial for comparisons. Only use outputs
from the most recent successful command.

## Native recordings

The `physics_profile` object in a trial and a new tape carries the mode,
Custom flag, full parameters, revision and SHA-256 of the canonical mode
and parameters. Metadata inspection and export also expose the sparse
changes. Frame CSV and trajectory JSONL repeat mode, fingerprint and
Custom status. Do not infer a mode from a timestamp or frame count.

### Observation and clocks

Both live play and experiments using `--run` write the same
`knot-tape/1` format under `recordings/<id>/`. Agent denotes the local
experiment driver, whether a human or an external policy wrote the JSON.
Each ID includes UTC time and a random suffix independent of the walk
seed. Keep the folder name and all four files together.

Every installed layout gets a fresh Godot World3D and Jolt space.
This keeps recycled physics body indices from changing the settling
order after a retry or diagram switch. The recording saves the number
of actual warmup ticks, the Godot version and engine commit hash, and
a fingerprint of the sandbox runtime. Record the sandbox Git revision
separately when publishing results.

An initial clip starts at the accepted, settled position. Frame 0 is that
position. Each later frame is sampled at the end of one checked physics
tick, after any rollback. A continuation starts at the current pose and
uses frame 0 for that new origin. Its `previous` field links to the prior
local clip when available. A split repeats the boundary pose so a reader
can display either volume independently. Do not double-count that tick
when concatenating volumes. Frame time equals the frame index divided by
60. The wall clock includes local scheduling and recording work.
An input stamped at frame k is applied after observing k. Several inputs
can precede the next tick. A result is stamped at the observed boundary
where it completed. Failed actions are retained, including attempts with
no elapsed ticks.

- `meta.json` stores the version, source, runtime fingerprint, actual
  diagram, walk evidence, IDs and anchors, frame and event counts, action
  outcomes, per-volume metrics, termination reason and stream digests.
  The source PD and certificate refer to the last redraw. Repeated
  redraws are not combined into a single path back to the first import.
- `meta.sha256` contains the SHA-256 of the exact manifest bytes.
  `events.jsonl` stores in-game presses, pointer moves while dragging,
  releases, label toggles, experiment requests and results in sequence.
  Gameplay in v1.0.0 adds one `release_delta` per active render update. The
  `dt64` field contains eight little-endian bytes as 16 hex characters.
  In Python recover seconds with
  `struct.unpack("<d", bytes.fromhex(event["dt64"]))[0]`. Keep all
  events in stream order. Between two physics samples the count of
  render updates may be zero, one or more. The UI omits these updates
  from the previous/next event buttons. Both export formats retain them.
  A manifest appears only after both streams close. Abrupt interruption
  can leave an unfinished directory, which is excluded from the list.
  Checksums identify accidental changes. They do not authenticate origin.
- `frames.bin` uses a 56-byte little-endian header per sample. In Python
  its struct format is `<IiIIII3dII`. Fields in order are frame, held
  body (−1 for none), cumulative Swaps, clear ticks, guard rejections,
  hit count, pixels per unit, camera focus x and y, Swap in progress and
  row-label visibility. It is followed by body_count xyz triples as
  float32 in Godot world coordinates, then hit_count float64 records
  [id, a, b, gap, turn, x, y]. Bodies use positive y up in this file.
  Crossing and focus y increase downwards.

The reader builds a byte-offset index per clip. Playback uses a separate
mesh and camera view while the live tree is paused. Seeking does not run
the solver or blend neighboring samples. At high speed the display can
skip frames. Stepping while paused accesses each sample. A recording
represents the rope, crossings, camera and controls, not desktop pixels,
audio, solver caches or a resumable save game.

### Validation and export

`--inspect ID` checks the manifest, both streams, action outcomes, move
certificates and geometry at every frame. It projects centers using a
second implementation. A viewer loading a clip checks bounds, file
structure and digests. Use the independent inspector for scientific work.

`--resimulate ID` requires a [compatible runtime](#reproducing-the-runtime)
and a complete run from its settled initial state. For an agent, it executes
the original experiment JSON including its walk. For a player, it routes
the recorded starting PD, reuses its crossing labels, settles for the
recorded number of ticks, then supplies the recorded gameplay inputs.
Player reruns use recorded render deltas in event order and disable the
live release clock. Agent reruns use the original 60 Hz frame schedule.
For Gameplay, the comparator checks the input operation order, tick
indices and exact release delta bytes in addition to recorded states.
Neither path copies saved body positions into the solver. The comparator
checks engine builds, outcomes, signed IDs, material coordinates, held body, counters and
center positions at **every** tick. The per-center tolerance is 0.02
world units. Presentation choices and elapsed wall time are excluded.
The player rerun stops at the recorded final frame. UI-only attempts such
as invalid imports can reset the live idle timer without moving the rope.
A mismatch fails the command. Hardware or scheduling differences can
affect physics. Original samples remain the authoritative observations.

For an automatic split, specify the last volume. The validator follows
`previous` back to an initial clip. Each intermediate volume must end
with `segment`. It checks matching session metadata, actions, stream
digests and repeated boundary states. The solver continues across each
cut without an extra tick. Both the original and rerun must have the same
cuts. `REPLAY_VOLUMES` reports the volume count for a split run.
`FULL_FRAME_REPLAY` gives the two final IDs and maximum center error
over the whole run. The limit is 128 volumes and, for players, 999,000
ticks. Keep all four files in every original volume directory.

A sealed player clip that ends when the window closes mid-action can
reproduce the observed prefix. Both runs must end with the same pending
operation. No outcome is inferred. Incomplete agent requests, missing
volumes and manual saves followed by resumed input prevent a complete
rerun. Use
`--watch`, `--inspect` or `--export` on each intact volume separately.
A storage failure leaves a warning. **Retry REC** starts a new continuation
after storage is fixed. It cannot repair the failed stream.

The viewer's **Export data** button and `--export ID` use the same
validator and writer. Each export gets a fresh directory under
`recordings/exports/`. Use the JSON data for precise event payloads.
CSV text that could be interpreted as a spreadsheet formula is escaped.

| Output | Granularity |
| --- | --- |
| metadata.json | Recording provenance, units, counts and checksums |
| actions.json and metrics.json | Outcomes and aggregate measurements |
| frames.csv | One row per tick including camera and interaction state |
| bodies.csv | Frame, body index and xyz center |
| crossings.csv | Frame, persistent ID, material coordinates, signed gap, turn and xy |
| events.csv and events.jsonl | Inputs, render intervals, requests, outcomes and frame indices |
| trajectory.jsonl | Complete sample per line, including centers and crossings |

Exported body and crossing positions use x right, y down and z toward
the viewer. Units are world units unless specified. Raw Swap counters
are cumulative on the board. The clip metric counts only Swaps confirmed
during that clip. A guard rejection is distinct from an unavailable
target or missed click. Include all attempted actions when reporting
success rates.

### Storage and consent

The game automatically closes an idle player clip after 1,800 ticks.
Saving manually, opening the library or starting another layout also
finalizes the current clip. The next pointer action after a save starts
a continuation. At about 192 MiB of frame data, 12 MiB of events or
4,096 outcomes the recorder starts a new volume. Each volume has a hard
256 MiB budget. Preserve at least 1 GiB of free space. Exported text
can be much larger than the original. There is no automatic deletion.
Incomplete sessions and exported files remain local. Keep the entire
recordings directory out of source control and obtain consent before
sharing any derived data.
