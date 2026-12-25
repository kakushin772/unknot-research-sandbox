# Gameplay and the 1.2.1 Stable reference

The Gameplay preset adapts the **Stable** selection in Unknot 1.2.1
to a closed ring generated from a planar diagram. The reference was
the developer's 1.2.1 source. The tests ran the standalone sandbox on
generated diagrams. No commercial project files, executable, levels
or assets are required. The tests do not establish identical behavior
in every distributed build of the game.

## Physics and dragging

The two sandbox presets run physics at 60 Hz with at most eight physics
steps per rendered frame. The reference requests separate-thread physics.
The tested Jolt extension ignores that request. The sandbox leaves the
option off. See [profiles.json](profiles.json) for all fixed and adjustable
settings, including the parameters of the separate Research solver.

Gameplay uses unit mass, radius 0.75, continuous collision detection,
gravity 9.8 along negative Z, no additional body damping and 80% position
correction. Position and velocity iterations are 20 and 10 for the world,
4 and 2 for pins. The generated floor surface is at Z = 0. The normal
grab plane is at Z = 8.627282. The sandbox fits an orthographic camera
to the routed PD and excludes level-specific offsets and overrides.

[Drag control](gameplay_motion.gd) ramps acceleration over 0.25 seconds,
caps it at 220 world units/s² and varies the speed cap from 1 to 52
world units/s. The cached drag command is independent of collision
response. While the rope is free, the [Gameplay controller](gameplay_rope.gd)
limits each node's movement to four world units per physics step.
Default Gameplay observes crossing changes without restoring the start of a drag.

The reference caches neighbors discovered through Godot's `Joint3D`.
In the tested Godot 4.3 extension, `JoltPinJoint3D` derives from
`JoltJoint3D` and fails the `Joint3D` type check. The default controller
reproduces that empty neighbor cache. The actual Jolt pins remain active.
The Swap controller also has the ordered ring for locating the two arcs.
Optional guarded Gameplay uses explicit ring neighbors.

## Release on the render clock

On mouse-up the selected body's linear and angular velocities go to zero.
Other bodies have their speed limited to 14 world units/s and retain
20% of angular velocity. Each subsequent render callback uses its
actual time interval. Physics sampling stays at 60 Hz.

- Multiply XY and angular velocity by `0.2 ^ min(delta, remaining_damping)`
  over a 0.5 s damping window.
- Assist descent for 0.15 s. The target accounts for the collision
  sphere's rotated support plus 0.1 world units above the board.
  The last assisted frame uses the whole delta for the acceleration
  budget of 300 world units/s². A positive floating-point remainder
  can produce a final partial update.
- A valid new grab during damping follows the previous release update.
  Clicking empty space leaves damping active. Reruns read each recorded
  render interval in order. See [recording clocks](METHOD.md#observation-and-clocks).

The sandbox picks directly on the initial press and releases on focus
loss. It does not emulate title-screen interactions, an empty release,
overlapping completion timers or all level-specific input rules.

## Swap and completion

Two ray casts select non-neighboring bodies with center separation
below 1.7 and depth difference above 1. Stable checks both incident
segments on each arc before moving the lower body. An endpoint alone
does not count. Confirmation requires both a hold of at least 0.08 s
and three consecutive physics samples with sufficient reversed depth.
The count can start during the minimum hold. Extensions stop at 0.32 s.
Success increments the counter and clears velocities. A lost or timed-out
contact restores the pre-Swap pose and clears velocities.

**Extra rollback (R6)** adds support to the lower strand on the first
lift, swept motion checks, a single depth reversal and a settling check
before counting the exchange. It also enables full-drag checkpoints.
Research retains its separate R5 controls and mandatory protection.

The sandbox adapts the reference's height check. Gameplay requires a
released, settled ring, an empty projection and all centers within 0.5
of floor-relative Z = 0.627282. Research uses 30 consecutive unheld
ticks without projected crossings. Compare completion rates separately.

[Acceptance results](ACCEPTANCE.md) · [Protocol and limits](METHOD.md)
