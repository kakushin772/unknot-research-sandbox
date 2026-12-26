# Unknot Research Sandbox · v1.0.1

**Windows installation fix.** If v1.0.0 rejected the standard Godot Jolt
ZIP, use [v1.0.1](https://github.com/kakushin772/unknot-research-sandbox/releases/tag/v1.0.1)
in a fresh folder. Keep the original ZIP intact. No physics settings or game
rules changed.

Import a planar diagram (PD), drag a closed rope and swap a crossing.
Use a seed to generate another diagram of the same knot with Spherogram.
Record a session, inspect it frame by frame or rerun the inputs in a fresh
Godot Jolt simulation. A deliberate Swap can change the knot type.

**Gameplay is the default.** Choose **To Research** on the board for
strict protection. Both presets support PD import, seeded walks, local
experiments, recording and export.

| Preset | Drag and release | Swap and validation |
| --- | --- | --- |
| **Gameplay** (default) | Stable controls. Damping follows render time. An ambiguous projection does not rewind an entire drag. | Local depth confirmation. Failed exchanges restore the pre-Swap pose. Validation is observational. |
| **Research** | R5 strict controls. Motion checks can reject a drag and restore its starting pose. | A Swap must reverse exactly one selected crossing and survive settling. Validation is strict. |

Jolt collisions and continuous collision detection stay on in both presets.
Use Research for studies that depend on the motion checks. Report the
mode, parameter fingerprint and runtime with results. The two presets
also use different completion criteria.

[Acceptance results](ACCEPTANCE.md) · [Experiment protocol](METHOD.md) ·
[Physics parameters](PARAMETERS.md) · [Stable comparison](STABLE_SOURCE.md)

## Run on Windows x64

Open PowerShell in a **new empty folder** with a short path, for example
`C:\UnknotLab` if writable. Run each block in order in the same window.
The first setup needs internet access. Keep at least 1 GiB free on the
system and project drives after setup. The game runs offline.

### 1. Download the release, engine and extension

This downloads the [sandbox source](https://github.com/kakushin772/unknot-research-sandbox/archive/refs/tags/v1.0.1.zip),
[Godot 4.3 .NET for Windows x64](https://godotengine.org/download/archive/4.3-stable/)
and [Godot Jolt 0.13.0 standard ZIP](https://github.com/godot-jolt/godot-jolt/releases/download/v0.13.0-stable/godot-jolt_v0.13.0-stable.zip).
Under Jolt **Assets** use `godot-jolt_v0.13.0-stable.zip` (26,935,876 bytes).
Skip `Source code`, `_double` and `_symbols`. **Leave Jolt zipped.**
Only the sandbox and Godot archives are expanded here.

```powershell
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = $PWD.Path
$repo = 'https://github.com/kakushin772/unknot-research-sandbox'
$engine = 'Godot_v4.3-stable_mono_win64'
$upstream = 'https://github.com/godotengine/godot/releases/download/4.3-stable'
$jolt = 'godot-jolt_v0.13.0-stable.zip'
Invoke-WebRequest -UseBasicParsing "$repo/archive/refs/tags/v1.0.1.zip" -OutFile sandbox.zip
Invoke-WebRequest -UseBasicParsing "$upstream/$engine.zip" -OutFile "$engine.zip"
Invoke-WebRequest -UseBasicParsing "$upstream/SHA512-SUMS.txt" -OutFile SHA512-SUMS.txt
Invoke-WebRequest -UseBasicParsing 'https://github.com/godot-jolt/godot-jolt/releases/download/v0.13.0-stable/godot-jolt_v0.13.0-stable.zip' -OutFile $jolt
$sum = @(Get-Content SHA512-SUMS.txt | Where-Object { $_.EndsWith("$engine.zip") })
if ($sum.Count -ne 1 -or (Get-FileHash "$engine.zip" -Algorithm SHA512).Hash -ne ($sum[0] -split '\s+')[0]) { throw 'Godot checksum mismatch' }
if ((Get-FileHash $jolt -Algorithm SHA256).Hash -ne '6f23fe9137065ae75e29c934c857cfb3fb3c8b42b45884a4f3482ef69ce2b626') { throw 'Jolt checksum mismatch' }
Expand-Archive .\sandbox.zip -DestinationPath .\source
Expand-Archive "$engine.zip" -DestinationPath $engine
```

### 2. Get Python 3.12 x64

With [uv](https://docs.astral.sh/uv/getting-started/installation/) available,
use this block to install a private Python copy. If [Python 3.12 x64](https://www.python.org/downloads/windows/) is already
installed, skip this block and set `$python` to its `python.exe` path.
With the Windows Python launcher, use `$python = py -3.12 -c "import sys; print(sys.executable)"`.
Use the same Python patch version when reproducing a trial.

```powershell
$env:UV_PYTHON_INSTALL_DIR = Join-Path $root 'Python'
uv python install 3.12 --no-bin --no-registry --no-cache --no-config
if ($LASTEXITCODE) { throw 'Python download failed' }
$python = uv python find 3.12 --managed-python --no-config --offline
if ($LASTEXITCODE) { throw 'Python 3.12 unavailable' }
```

### 3. Install the six pinned packages

```powershell
Set-Location (Get-ChildItem -Directory .\source).FullName
& $python -m venv .venv
if ($LASTEXITCODE) { throw 'Could not create .venv' }
$py = '.\.venv\Scripts\python.exe'
& $py -m pip --isolated install --no-cache-dir --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE) { throw 'Package installation failed' }
& $py -m pip check
if ($LASTEXITCODE) { throw 'Check the installed dependencies' }
```

### 4. Start the sandbox

```powershell
$env:KNOT_PYTHON = $null
$env:GODOT43 = Join-Path $root "$engine\$engine\${engine}_console.exe"
$env:JOLT_ZIP = Join-Path $root $jolt
$game = '.\Play Free Mode Sandbox.cmd'
& $game
```

The launcher verifies the Jolt ZIP, installs only the extension descriptor,
the Windows editor DLL and two license files, then opens **Gameplay**.
Close the game before running another command. For a quick check, run
`& $game --run gameplay.json` followed by `& $game --verify .godot\run.json`.
Expect `AUDIT passed` twice and `REPLAY max_position_error` on the second run.

**Later launches.** Open PowerShell in the original setup folder and run
the block below. The paths are scoped to that PowerShell session.

```powershell
$root = $PWD.Path
$engine = 'Godot_v4.3-stable_mono_win64'
$jolt = 'godot-jolt_v0.13.0-stable.zip'
Set-Location (Get-ChildItem -Directory .\source).FullName
$env:KNOT_PYTHON = $null
$env:GODOT43 = Join-Path $root "$engine\$engine\${engine}_console.exe"
$env:JOLT_ZIP = Join-Path $root $jolt
$game = '.\Play Free Mode Sandbox.cmd'
& $game
```

**Troubleshooting.** A missing ZIP means the path in `JOLT_ZIP` is wrong.
For an unexpected SHA-256, download the standard asset above again and
check the file with `Get-FileHash $env:JOLT_ZIP -Algorithm SHA256`.
If local extension files differ, use a fresh folder. The launcher will not
overwrite them. Existing installations using the older verified archive
can keep it. Double-clicking the launcher uses its default Downloads paths
unless the environment variables are already set.

**Upgrading experiments.** Keep previous checkouts and original recordings.
This installer change updates the runtime source fingerprint. Use the
original checkout and dependencies for input reruns of v1.0.0 trials.
Start new trials with v1.0.1. See [acceptance results](ACCEPTANCE.md).

## Choose physics

Use **To Research** or **To Gameplay** to switch presets. Switching
finishes the recording and restarts the same starting diagram in a new
process. The PD, row IDs, seed and walk certificate carry over. Any
manual moves and Swaps reset.

In **Advanced Physics**, edit the rope, solver, drag, Swap or safety
settings. Choose **Apply & restart** to run the edited configuration.
**Reset preset** immediately restores the current mode's defaults.
**Esc** discards the draft. **Save JSON** and **Load JSON** use
`physics_configs/`. See [units and bounds](PARAMETERS.md).

For optional rollback in Gameplay, turn on **Safety → Extra rollback
(R6)** and apply the change. This selects guarded Gameplay with a
different Swap controller. Research always retains its own protection.

```powershell
$game = '.\Play Free Mode Sandbox.cmd'
& $game --mode research
& $game --mode gameplay
```

Run one command at a time. To launch a saved draft named `trial_01`, use
`& $game --physics physics_configs\trial_01.json`. Place the same option
before `--run example.json` to replace the experiment's physics settings.

## Explore a diagram

Choose a generated braid closure from the examples (3 to 64 crossings).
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

## Native recordings

Play normally or supply actions with `--run`. Both paths automatically save
60 Hz recordings in **recordings/** inside the project. Keep that folder
private. In the viewer, **Stable** and **Guarded** identify Gameplay
sessions. **Research** identifies the strict preset. Edited configurations
are marked **Custom**. Gameplay also records the order and exact timing of
release updates, which can occur several times between physics ticks.

Use `--inspect ID` to check `legacy_version` for older clips. R5, R6 and
R7 clips can be viewed and exported. An input rerun requires the matching
runtime. The [R5 source](https://github.com/kakushin772/unknot-research-sandbox/tree/470c24fd3f7b87135ac7ad92310a70c1b6518aa5)
remains available for R5 runs. Each checkout has its own recording folder.

A clip includes the diagram, inputs and rope motion. It does not
capture the desktop, microphone or camera. No model or network is involved.

- **Save** shows the running time and closes a clip immediately. A successful
  load, retry, opening **Recordings**, normal exit or 30 seconds of idle
  time also closes it. After a manual save, idle cutoff or return to play,
  the next pointer action starts a separate continuation.
- Open **Recordings** to pause the live board. Select a timestamped
  **Player** or **Agent** entry. Double-click to play. Drag the timeline
  to inspect any recorded physics tick. **Back to game** restores the
  paused rope and camera.
- **Export data** validates the clip and creates nine research files under
  **recordings/exports/**. Existing files are never overwritten. See
  [the recording specification](METHOD.md#native-recordings) for units,
  privacy, volume limits and the distinction between viewing and rerunning.

| Control | Effect |
| --- | --- |
| Space | Play or pause |
| Left / Right | Step one physics tick in either direction |
| Shift + Left / Right | Move one second |
| Home / End | First or last frame |
| Page Up / Page Down | Previous or next recorded event |
| Minus / Equals | Change rate through 0.25×, 0.5×, 1×, 2× and 4× |
| Up / Down | Switch clips |
| I / E / Esc | Toggle crossing IDs, export data or return to play |

## Record and reproduce an experiment

Use [gameplay.json](gameplay.json) for Gameplay or
[example.json](example.json) for Research. Both request the same actions.
Set `physics_mode` explicitly in your JSON. The launcher uses Gameplay if
the field is missing. The walk examples explicitly use Research.

```powershell
& '.\Play Free Mode Sandbox.cmd' --run walk.json
& '.\Play Free Mode Sandbox.cmd' --verify .godot\run.json
& '.\Play Free Mode Sandbox.cmd' --replay .godot\run.json
```

Every `--run` also writes permanent clip IDs to the trace. To inspect the
first clip from this example, use the following commands in PowerShell.

```powershell
$game = '.\Play Free Mode Sandbox.cmd'
$clip = (Get-Content -Raw .godot\run.json | ConvertFrom-Json).recording_ids[0]
& $game --recordings
& $game --inspect $clip
& $game --watch $clip
& $game --export $clip
& $game --resimulate $clip
```

Close the viewer window before continuing. `--watch` reads the saved frames.
`--resimulate` executes the inputs in a fresh solver and compares **all**
physics samples. It requires the matching runtime and a complete clip
from the settled starting PD. It writes a new local recording. An agent
rerun also replaces the current scratch trace. Export and viewing remain
available for continuation clips. A trace created with an earlier version
of the sandbox needs the matching source revision to rerun.

[walk.json](walk.json) performs a 32-step certified walk, then requests a
Swap, drag and wait. [example.json](example.json) skips the walk and
includes a deliberately missing target. Use the same commands for either.
`--verify` reruns inputs headlessly. `--replay` renders the same trial.
The [64-row example](walk64.json) intentionally tries one occluded center before
performing a visible drag. Both verification modes independently audit the snapshots and compare a fresh Jolt run.
Require exit code 0 and `AUDIT passed`. Files under .godot are private and
reused. Run one process per checkout. Keep traces you need elsewhere.
There are no model calls, strategy rules, commercial levels or uploads.

## Validate locally

Use a separate checkout for the synthetic tests. They create local
recordings, screenshots and experiment traces. Run from the project root
after setup.

```powershell
$py = '.\.venv\Scripts\python.exe'
$game = '.\Play Free Mode Sandbox.cmd'
& $py -B -m unittest discover -s router -v
& $game --switch-check
& $game --mode gameplay --check-window
& $game --mode research --check-window
& $game --release-check live
& $py -B review_recordings.py --mode gameplay
& $py -B review_recordings.py --mode research
```

Free play and experiments without a mode default to Gameplay. For
compatibility, the bare `--check`, `--check-window`, `--record-check` and
`--benchmark` commands default to Research. The `--walk-check` and
`--stress` suites always use Research.

For the controlled drag tests, playback checks and frame-rate commands,
see [how to reproduce the results](ACCEPTANCE.md#reproduce). Use
`--walk-check` for the 128-seed survey or `--stress` for sizes 25 to 64
and 36 seeded large walks. See the [methods](METHOD.md) for sampling
limits and validation details.

## License

The original code, documentation and synthetic examples in this repository
are free software under the [GNU General Public License](LICENSE), version 3
or, at your option, any later version. They are distributed without warranty.

SPDX-License-Identifier: GPL-3.0-or-later

[Distribution scope](AUDIT.md) covers the source and external dependencies.
[REUSE.toml](REUSE.toml) identifies the covered files. The upstream texts
in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) retain their respective
terms. Install external dependencies separately. Do not include local
traces, inputs, caches or engine files when sharing research examples.
