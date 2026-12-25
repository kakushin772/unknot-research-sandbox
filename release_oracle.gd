extends RefCounted

# Test-only observer for generated Gameplay scenes, using the default release
# settings and a board whose front is z = 0. No calls to the motion law.
const DAMPING_TIME := 0.5
const ASSIST_TIME := 0.15
const SPEED_EPS := 0.00002
const CLOCK_EPS := 1.0e-12

var failed := false
var samples := 0
var releases := 0
var worst := 0.0

var _v := PackedVector3Array()
var _w := PackedVector3Array()
var _source := -1
var _damping_time := 0.0
var _assist_time := 0.0
var _pending := ""

func _fail(detail: String) -> void:
	if not failed:
		printerr("RELEASE_ORACLE releases=", releases, " samples=", samples, " ", detail)
	failed = true

func before_release(rope) -> void:
	if not _pending.is_empty():
		_fail("Unpaired release callback.")
		return
	_source = rope.held
	var bodies: Array = rope.bodies
	if _source < 0 or _source >= bodies.size():
		_fail("No valid held body at release.")
		return
	_pending = "release"
	_damping_time = DAMPING_TIME
	_assist_time = ASSIST_TIME
	_v.resize(bodies.size())
	_w.resize(bodies.size())
	for i in bodies.size():
		var body: RigidBody3D = bodies[i]
		var v := body.linear_velocity
		var speed := v.length()
		if i == _source:
			_v[i] = Vector3.ZERO
			_w[i] = Vector3.ZERO
		else:
			_v[i] = v * (14.0 / speed) if speed > 14.0 else v
			_w[i] = body.angular_velocity * 0.2

func after_release(rope) -> void:
	_compare(rope, "release")
	releases += 1

func _target_z(body: RigidBody3D, dt: float) -> float:
	# The sphere's support along world +Z is r * |basis^T * e_z|.
	# Generated colliders do not have stable node names.
	for child in body.get_children():
		var collider := child as CollisionShape3D
		if collider == null or collider.disabled:
			continue
		var sphere := collider.shape as SphereShape3D
		if sphere == null:
			continue
		var local_normal := collider.global_transform.basis.transposed() * Vector3.BACK
		var support := sphere.radius * local_normal.length() + 0.1
		var height := maxf(0.0, body.global_position.z - support)
		# Fold the remaining-time fade into the target before dividing.
		# The one-step descent bound applies even on a partial final tick.
		return -height * minf(2.0, _assist_time / dt) / ASSIST_TIME
	_fail("Missing source sphere.")
	return 0.0

func before_delta(rope, delta: float) -> void:
	var bodies: Array = rope.bodies
	if not _pending.is_empty() or _source < 0 or bodies.size() != _v.size():
		_fail("Unexpected settle callback or changed body count.")
		return
	if not is_finite(delta) or delta < 0.0:
		_fail("Invalid settle delta.")
		return
	_pending = "settle"
	var scale := exp(log(0.2) * minf(_damping_time, delta))
	var assist := _assist_time > 0.0 and delta > 0.0
	var aim := _target_z(bodies[_source], delta) if assist else 0.0
	var step := 300.0 * delta
	# The solver can change any velocity between calls. Sample fresh inputs.
	# With no cached neighbors, only the released body receives Z assistance.
	for i in bodies.size():
		var body: RigidBody3D = bodies[i]
		var v := body.linear_velocity
		var z := v.z
		if assist and i == _source:
			z = clampf(aim, v.z - step, v.z + step)
		_v[i] = Vector3(v.x * scale, v.y * scale, z)
		_w[i] = body.angular_velocity * scale
	# Repeated double subtraction intentionally preserves positive residuals.
	_damping_time = maxf(_damping_time - delta, 0.0)
	_assist_time = maxf(_assist_time - delta, 0.0)

func after_delta(rope) -> void:
	_compare(rope, "settle")
	samples += 1

func _compare(rope, phase: String) -> void:
	var bodies: Array = rope.bodies
	if _pending != phase or bodies.size() != _v.size():
		_fail("Mismatched callback after " + phase)
		return
	_pending = ""
	var source := _source if _assist_time > 0.0 else -1
	var actual: int = rope.motion._released
	if actual != source:
		_fail("%s source=%d expected=%d" % [phase, actual, source])
	var damping: float = rope.motion._damping_left
	var assist: float = rope.motion._assist_left
	var clock_error := maxf(absf(damping - _damping_time), absf(assist - _assist_time))
	if (not is_finite(damping) or not is_finite(assist) or clock_error > CLOCK_EPS
			or (damping > 0.0) != (_damping_time > 0.0) or (assist > 0.0) != (_assist_time > 0.0)
			or damping < 0.0 or assist < 0.0):
		_fail("%s clocks=%s expected=%s" % [phase, [damping, assist], [_damping_time, _assist_time]])
	worst = maxf(worst, clock_error)
	for i in bodies.size():
		var body: RigidBody3D = bodies[i]
		var dv := body.linear_velocity.distance_to(_v[i])
		var dw := body.angular_velocity.distance_to(_w[i])
		var error := maxf(dv, dw)
		worst = maxf(worst, error)
		if not is_finite(dv) or not is_finite(dw) or error > SPEED_EPS:
			_fail("%s body=%d linear=%s expected=%s angular=%s expected=%s" %
				[phase, i, body.linear_velocity, _v[i], body.angular_velocity, _w[i]])
