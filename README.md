# Unknot Research Sandbox

Import a planar knot diagram, generate an equivalent diagram through
seeded Reidemeister moves and test physical actions on a closed rope.
The generator certifies each step. A later player Swap can change the
knot type. Reproduce a trial from its inputs and check the signed
projection, body positions and action outcomes.

This standalone Windows x64 project uses Godot 4.3, Godot Jolt and a local Python process. No account,
server, game installation, imported artwork, level pack or editor import
is required. The source release contains the free-mode experiment,
basic rope physics and Swap. It excludes commercial levels and assets,
store integrations, online services and player data.
See [distribution review](AUDIT.md), [experimental method](METHOD.md),
[dependency notices](THIRD_PARTY_NOTICES.md) and
[acceptance evidence](ACCEPTANCE.md).

## Run on Windows x64

1. Install Python 3.12 x64. From this directory, prepare an environment
   with the tested versions. This setup step needs a package source.

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Get [Godot 4.3 stable](https://godotengine.org/download/archive/4.3-stable/)
   x64 and [Godot Jolt 0.13.0-stable](https://github.com/godot-jolt/godot-jolt/releases/tag/v0.13.0-stable).
   Keep the Jolt ZIP intact. Use the engine console executable. Example
   settings in a PowerShell session with the files in Downloads follow.

   ```powershell
   $env:GODOT43 = "$HOME\Downloads\Godot_v4.3-stable_mono_win64\Godot_v4.3-stable_mono_win64\Godot_v4.3-stable_mono_win64_console.exe"
   $env:JOLT_ZIP = "$HOME\Downloads\godot-jolt_v0.13.0-stable.zip"
   & '.\Play Free Mode Sandbox.cmd'
   ```

   These are the default locations for the tested build. Double-click
   **Play Free Mode Sandbox.cmd** if using those locations. Set
   `KNOT_PYTHON` to override the Python executable. The launcher otherwise
   checks .venv, a sibling FreeModeRuntime environment, then python on PATH.
   The launcher also recognizes godot43.exe on PATH.

3. Keep at least 1 GiB free on the system and project drives. This
   launcher guard also applies to engine tests. Setup unpacks four
   verified Jolt files under ignored addons and registers the extension in
   .godot. No bulk import runs. Use the launcher on first boot.

## Explore a diagram

Choose a generated braid closure from the two rows of examples (3–64).
Use the wheel over the rope to zoom around the pointer. Middle-click
fits the entire diagram back into the play area. To enter a
single planar closed component, paste JSON rows or the following trefoil,
then click **Import PD**.

```text
PD[X[1,5,2,4],X[5,3,0,2],X[3,1,4,0]]
```

`[]` means one simple circle. Rows are cyclic. Ports 0 and 2 pass under 1 and 3. Each arc label occurs
twice and must be a nonnegative integer below 2^53. Select **Row IDs** to
follow crossings from zero. Left-drag a visible strand and release to
settle. Right-click one crossing to request a Swap. Only a confirmed local
depth reversal increments the counter.

**Retry** rebuilds the current starting diagram. **Same Knot, New Diagram**
runs Spherogram on that starting PD, discarding play edits on success.
Choose a seed from 0 through 4294967295 or leave it blank. **Steps**
requests exactly 1–32 moves. **Max** caps the entire path at up to 64
crossings. Choose **Mixed** or a single family. **R1+** and **R2+**
insert a curl or a pair. **R1-** and **R2-** remove one. **R3** slides a
strand across a crossing in either direction. For a quick round trip,
start at 3, enter seed 5, set Steps to 1 and use R2+ followed by R2-.
Try [walk24.json](walk24.json) for 23 → 24 or
[walk64.json](walk64.json) for 63 → 64. A reduced alternating example
at the cap can have no legal next move. For a large mixed walk, start
from 48, use seed 0 and request four steps with Max 64.

Restore the same source, settings and seed to repeat a draw. Existing
crossings retain their IDs even when rows move. Reimport starts a fresh
numbering. Sampling is bounded and nonuniform. The UI may pause while
routing. A valid diagram can have no permitted move or no safe layout.
At the cap try a reduction or R3 if available.

## Record and reproduce an experiment

```powershell
& '.\Play Free Mode Sandbox.cmd' --run walk.json
& '.\Play Free Mode Sandbox.cmd' --verify .godot\run.json
& '.\Play Free Mode Sandbox.cmd' --replay .godot\run.json
```

[walk.json](walk.json) performs a 32-step certified walk, then requests a
Swap, drag and wait. [example.json](example.json) skips the walk and
includes a deliberately missing target. Use the same commands for either.
`--verify` reruns inputs headlessly. `--replay` renders the same trial.
The 64-row example intentionally tries one occluded center before
performing a visible drag. Both verification modes independently audit the snapshots and compare a fresh Jolt run.
Require exit code 0 and `AUDIT passed`. Files under .godot are private and
reused. Run one process per checkout. Keep traces you need elsewhere.
There are no model calls, strategy rules, commercial levels or uploads.

## Validate locally

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s router -v
.\.venv\Scripts\python.exe -B review.py --window
```

The second command includes the first suite, twenty consecutive switches,
fast drags, a controlled mid-tick collision, native action and redraw
replays, bidirectional move round trips,
and rendered idle and dragging frame-rate samples. For the longer live
128-seed survey run the launcher with `--walk-check` or add `--survey` to
review.py. The separate `--stress` option checks each size 25–64 and
36 seeded large walks with real physics. Use `python -B router/survey.py`
and `python -B router/survey.py --large` for pre-solver diversity.
Omit `--window` for headless review. To isolate one stage, pass `--check`,
`--check-window` or `--benchmark` to the launcher. The rendered check saves
synthetic screenshots under .godot. Check .godot/session.log for the last
engine run. The manual `--check` also accepts a local `KNOT_CHECK_FILE` of
one to four JSON PD strings. Use synthetic inputs only. review.py clears
that override for its child processes.

## License

The original code, documentation and synthetic examples in this repository
are free software under the [GNU General Public License](LICENSE), version 3
or, at your option, any later version. They are distributed without warranty.

SPDX-License-Identifier: GPL-3.0-or-later

[REUSE.toml](REUSE.toml) identifies the covered files. The upstream texts
in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) retain their respective
terms. Install external dependencies separately. Do not include local
traces, inputs, caches or engine files when sharing research examples.
