# Advanced Physics

The panel and launcher read [physics_schema.json](physics_schema.json)
and [profiles.json](profiles.json). All edits are drafts until applied.
A change writes the current recording and restarts the original diagram
with a fresh Jolt space. Keep one game running per checkout. The launcher
creates a temporary `override.cfg` and refuses to replace an existing one.
If power loss leaves one behind, inspect it with all sessions closed
or start from a fresh checkout.

Gameplay uses a fixed `release_clock` of `render_delta`. Its release speed
limit applies once on mouse-up. Retention is the fraction of horizontal
and angular velocity retained per second during the 0.5 s damping window.
The 0.15 s assist acts along negative Z toward the board's safe surface.
For a comparison across frame rates, keep the physics preset fixed and
record each release interval. Research keeps its original tick schedule.

A saved JSON file contains exactly two keys. Use the same fields at
the top level of a `free-mode/1` experiment. For example, the following
settings reduce gravity and limit drag speed.

```json
{
  "physics_mode": "gameplay",
  "physics_overrides": {"gravity": 6, "drag_speed": 3}
}
```

Use `{}` as the overrides object for a preset. Values equal to defaults
are removed. Fields are numbers, with integers required when the step
is at least one. Step is the arrow increment, not a quantization rule for
decimal inputs. The launcher normalizes floating changes to 12 decimal
places. It rejects unknown fields, fixed parameters, wrong-mode fields,
non-finite values and out-of-bounds settings. An external file passed to
`--physics` replaces both mode and overrides in the input experiment.
Saved files are local, with no automatic overwrites or startup loading.

## Reading the settings

- One **u** is a world-space unit. Velocities use u/s and gravity u/s².
  The coordinate system and 60 Hz physics clock stay fixed. Startup
  targets 90 physics ticks. See the recorded `warmup` for the actual count.
  Spacing scales routed displacements in all three axes before the
  floor offset, without changing the node count. Radius changes the
  collision sphere. The drawn tube keeps its original thickness.
- Mass is uniform. Uniform scaling or settings below a solver's effective
  iteration count can leave a trajectory unchanged. On the tested chain,
  pin position count 8 produced no measurable change with world count
  20. Count 28 did. High iteration counts can reduce frame rate.
- Gameplay accelerates toward a velocity target, then assists descent.
  Research multiplies the displacement by a gain and caps the resulting
  speed. The two drag laws do not have interchangeable gains. Gameplay
  uses a two-ray contact test and a confirmed hold. Research selects by
  projected distance with a minimum world-space tolerance of 0.8.
- Gameplay's **Extra rollback (R6)** switch sets `guard_rollback`. With
  0, dragging has no rollback checkpoint and only a failed Stable Swap
  restores a pose. With 1, a failed guard restores the start of the
  gesture. The optional mode uses the R6 neighbor assistance, supported
  lift and post-Swap settling. Select **Apply & restart** to change modes.
  Research always uses the strict path and rejects this field.
- Stable ignores the other Safety fields during live motion. Initial
  geometry validation still checks the configured link and gap limits.
  In protected modes bounds can tighten. `rollback_stop` set to 1 stops motion on restoration.
  Gameplay sweep refinement subdivides an inconclusive hold interval.
  Continuous collision detection stays on in all modes.
- Every run records a versioned full profile, including fixed values.
  The SHA-256 covers compact sorted UTF-8 JSON of mode and parameters
  before conversion to engine floats. Preserve the separate runtime
  source hash as well. Use [the method](METHOD.md) for comparisons.

## Gameplay · 30 controls

| Group | Key | Meaning | Unit | Range | Step | Default |
| --- | --- | --- | --- | --- | --- | --- |
| Rope | `gravity` | Gravity | u/s² | 2–24 | 0.1 | 9.8 |
| Rope | `mass` | Mass per node | kg | 0.5–2 | 0.05 | 1 |
| Rope | `radius` | Collision radius | u | 0.65–0.8 | 0.01 | 0.75 |
| Rope | `spacing_scale` | Node spacing | × layout | 0.94–1.08 | 0.01 | 1 |
| Rope | `linear_damp` | Linear damping | 1/s | 0–6 | 0.05 | 0 |
| Rope | `angular_damp` | Angular damping | 1/s | 0–6 | 0.05 | 0 |
| Solver | `pin_positions` | Pin position iterations | passes | 2–32 | 1 | 4 |
| Solver | `pin_velocities` | Pin velocity iterations | passes | 1–16 | 1 | 2 |
| Solver | `world_position_iterations` | World position | passes | 10–32 | 1 | 20 |
| Solver | `world_velocity_iterations` | World velocity | passes | 4–16 | 1 | 10 |
| Solver | `position_correction` | Position correction | % | 10–85 | 1 | 80 |
| Drag | `drag_speed` | Drag speed limit | u/s | 2–60 | 0.5 | 52 |
| Drag | `grab_ceiling` | Grab height | u | 1.6–9 | 0.05 | 8.627282 |
| Drag | `drag_acceleration` | Drag acceleration | u/s² | 60–320 | 1 | 220 |
| Drag | `drag_ramp_seconds` | Force ramp | s | 0.05–0.5 | 0.01 | 0.25 |
| Drag | `drag_min_speed` | Near speed | u/s | 0.2–2 | 0.1 | 1 |
| Drag | `drag_full_speed_distance` | Full-speed distance | u | 3–20 | 0.1 | 12 |
| Drag | `release_speed` | Release limit | u/s | 5–25 | 0.5 | 14 |
| Drag | `release_retention` | Release retention | fraction/s | 0.05–0.95 | 0.01 | 0.2 |
| Drag | `settle_acceleration` | Descent assist | u/s² | 100–400 | 5 | 300 |
| Swap | `swap_hold_z` | Lower strand lift | u | 4–9 | 0.05 | 8.627282 |
| Swap | `swap_max_distance` | Contact reach | u | 1.55–2.1 | 0.01 | 1.7 |
| Swap | `swap_confirm_frames` | Confirm reversal | ticks | 2–6 | 1 | 3 |
| Swap | `swap_clearance` | Depth clearance | u | 0.25–0.55 | 0.05 | 0.25 |
| Swap | `swap_max_travel` | Tracking radius | u | 0.5–2 | 0.1 | 2 |
| Safety | `guard_rollback` | Extra rollback (R6) | 0 off / 1 on | 0–1 | 1 | 0 |
| Safety | `guard_max_link` | Max link length | u | 1.3–1.65 | 0.01 | 1.65 |
| Safety | `guard_gap` | Min crossing depth | u | 0.25–0.5 | 0.01 | 0.25 |
| Safety | `rollback_stop` | Rollback velocity | 0 keep / 1 stop | 0–1 | 1 | 0 |
| Safety | `subdivisions` | Sweep refinement | levels | 0–6 | 1 | 5 |

## Research · 21 controls

| Group | Key | Meaning | Unit | Range | Step | Default |
| --- | --- | --- | --- | --- | --- | --- |
| Rope | `gravity` | Gravity | u/s² | 2–24 | 0.1 | 14 |
| Rope | `mass` | Mass per node | kg | 0.5–2 | 0.05 | 1 |
| Rope | `radius` | Collision radius | u | 0.65–0.8 | 0.01 | 0.75 |
| Rope | `spacing_scale` | Node spacing | × layout | 0.94–1.08 | 0.01 | 1 |
| Rope | `linear_damp` | Linear damping | 1/s | 0–6 | 0.05 | 2 |
| Rope | `angular_damp` | Angular damping | 1/s | 0–6 | 0.05 | 2 |
| Solver | `pin_positions` | Pin position iterations | passes | 2–32 | 1 | 6 |
| Solver | `pin_velocities` | Pin velocity iterations | passes | 1–16 | 1 | 3 |
| Solver | `world_position_iterations` | World position | passes | 10–32 | 1 | 20 |
| Solver | `world_velocity_iterations` | World velocity | passes | 4–16 | 1 | 10 |
| Solver | `position_correction` | Position correction | % | 10–85 | 1 | 20 |
| Drag | `drag_speed` | Drag speed limit | u/s | 2–60 | 0.5 | 10 |
| Drag | `grab_ceiling` | Grab height | u | 1.6–9 | 0.05 | 2.7 |
| Drag | `drag_gain` | Velocity gain | 1/s | 4–30 | 0.5 | 13 |
| Swap | `swap_upper_z` | Raised strand | u | 2.65–3.2 | 0.05 | 2.95 |
| Swap | `swap_radius` | Height falloff | nodes | 3–4 | 0.1 | 3.4 |
| Swap | `swap_click_pixels` | Click tolerance | px | 6–26 | 1 | 16 |
| Swap | `swap_ambiguity` | Second target margin | u | 0.1–0.5 | 0.01 | 0.15 |
| Safety | `guard_max_link` | Max link length | u | 1.3–1.65 | 0.01 | 1.65 |
| Safety | `guard_gap` | Min crossing depth | u | 0.25–0.5 | 0.01 | 0.25 |
| Safety | `rollback_stop` | Rollback velocity | 0 keep / 1 stop | 0–1 | 1 | 0 |
