extends RefCounted

# Control law for a closed ring of equal-radius rigid bodies. The caller
# supplies the world-space goal and runs collision/transaction checks.
static func defaults() -> Dictionary:
	return {
		"drag_acceleration": 220.0,
		"drag_speed": 52.0,
		"drag_min_speed": 1.0,
		"drag_full_speed_distance": 12.0,
		"drag_stop_distance": 0.5,
		"drag_ramp_seconds": 0.25,
		"drag_accel_distance": 5.0,
		"drag_min_accel_fraction": 0.2,
		"drag_vertical_fraction": 0.3,
		"neighbor_distance": 6.0,
		"neighbor_passes": 2,
		"other_speed": 52.0,
		"release_speed": 14.0,
		"release_spin_fraction": 0.2,
		"release_damping_seconds": 0.5,
		"release_retention": 0.2,
		"settle_seconds": 0.15,
		"settle_clearance": 0.1,
		"settle_near_weight": 0.65,
		"settle_far_weight": 0.35,
		"settle_acceleration": 300.0,
		"settle_descent_factor": 2.0,
	}

var use_neighbors := true
var _p: Dictionary
var _command := Vector3.ZERO
var _elapsed := 0.0
var _speed_cap := 0.0
var _released := -1
var _damping_left := 0.0
var _assist_left := 0.0

func setup(parameters: Dictionary) -> void:
	_p = parameters.duplicate()
	grab()

func grab() -> void:
	_command = Vector3.ZERO
	_elapsed = 0.0
	_speed_cap = _p.drag_speed
	_released = -1
	_damping_left = 0.0
	_assist_left = 0.0

func drag(bodies: Array, index: int, goal: Vector3, delta: float) -> void:
	if delta <= 0.0 or index < 0 or index >= bodies.size(): return
	var selected: RigidBody3D = bodies[index]
	var offset := goal - selected.position
	var length := offset.length()
	selected.sleeping = false
	if length <= _p.drag_stop_distance:
		_command = Vector3.ZERO
		selected.angular_velocity = Vector3.ZERO
	else:
		# Horizontal cursor distance determines the speed cap. Acceleration
		# and the no-overshoot test use all three coordinates.
		var planar := Vector2(offset.x, offset.y).length()
		var fraction := clampf(planar / _p.drag_full_speed_distance, 0.0, 1.0)
		_speed_cap = lerpf(minf(_p.drag_min_speed, _p.drag_speed), _p.drag_speed, fraction)
		var ramp := 1.0
		if _p.drag_ramp_seconds > 0.0:
			ramp = minf(1.0, _elapsed / _p.drag_ramp_seconds)
		_elapsed += delta
		var gain := clampf(length / _p.drag_accel_distance, _p.drag_min_accel_fraction, 1.0)
		var change: float = _p.drag_acceleration * ramp * gain * delta
		var desired := offset.normalized() * minf(_speed_cap, length / delta)
		# Keep the previous command separate from the solver's collision response.
		var diff := desired - _command
		var planar_change := Vector3(diff.x,diff.y,0.0)
		if planar_change.length() > 0.0001 and change > 0:
			_command += planar_change.normalized() * minf(planar_change.length(),change)
		var cap_z: float = change * _p.drag_vertical_fraction
		_command.z += clampf(diff.z,-cap_z,cap_z)
		if _command.length() > _speed_cap:
			_command = _command.normalized() * _speed_cap
		if offset.dot(offset - _command * delta) <= 0.0:
			_command = offset / delta
		# Project the proposed point into both neighbors' allowed spheres.
		# The first and last bodies are adjacent across the closing pin.
		var proposal := selected.position + _command * delta
		var left: RigidBody3D = bodies[posmod(index - 1, bodies.size())]
		var right: RigidBody3D = bodies[(index + 1) % bodies.size()]
		for pass_index in (int(_p.neighbor_passes) if use_neighbors else 0):
			for neighbor: RigidBody3D in [left,right]:
				var span := proposal - neighbor.position
				if span.length() > _p.neighbor_distance:
					proposal = neighbor.position + span.normalized() * float(_p.neighbor_distance)
		_command = (proposal - selected.position) / delta
	selected.linear_velocity = _command
	var cap := minf(_speed_cap, _p.other_speed)
	for body: RigidBody3D in bodies:
		if body != selected and body.linear_velocity.length_squared() > cap * cap:
			body.linear_velocity = body.linear_velocity.limit_length(cap)

func release(bodies: Array, index: int) -> void:
	if index < 0 or index >= bodies.size(): return
	_command = Vector3.ZERO
	_released = index
	_damping_left = _p.release_damping_seconds
	_assist_left = _p.settle_seconds
	for i in bodies.size():
		var body: RigidBody3D = bodies[i]
		if i == index:
			body.linear_velocity = Vector3.ZERO
			body.angular_velocity = Vector3.ZERO
		elif body.linear_velocity.length() > _p.release_speed:
			body.linear_velocity = body.linear_velocity.normalized() * float(_p.release_speed)
		body.angular_velocity *= _p.release_spin_fraction

func releasing() -> bool:
	return _damping_left > 0.0 or _assist_left > 0.0

# The generated board has an axis-aligned front at floor_z. Use the
# transformed collision sphere's support in that direction.
func support_z(source: RigidBody3D) -> float:
	var collider := source.get_child(0) as CollisionShape3D
	if not collider or not collider.shape is SphereShape3D:
		return source.global_position.z
	var axes := collider.global_transform.basis
	var scale_z := sqrt(pow(axes.x.z,2.0)+pow(axes.y.z,2.0)+pow(axes.z.z,2.0))
	return Vector3(0,0,_p.floor_z + collider.shape.radius * scale_z + _p.settle_clearance).z

# Once per rendered frame, after the physics steps for that frame.
# Keep the last partial interval for retention and use the entire render
# delta for the descent acceleration, even on the last assisted frame.
func settle(bodies: Array, delta: float) -> void:
	if delta <= 0.0 or not releasing(): return
	var retain := pow(_p.release_retention,minf(delta,_damping_left))
	var left := _assist_left
	_damping_left = maxf(0.0,_damping_left-delta)
	_assist_left = maxf(0.0,left-delta)
	var descent := 0.0
	var fade := 0.0
	if left > 0.0 and _released >= 0 and _released < bodies.size():
		var source: RigidBody3D = bodies[_released]
		var height := maxf(0.0,source.global_position.z-support_z(source))
		descent = -minf(height / delta,_p.settle_descent_factor * height / left)
		fade = clampf(left / _p.settle_seconds,0.0,1.0)
	for i in bodies.size():
		var body: RigidBody3D = bodies[i]
		var velocity := body.linear_velocity
		velocity.x *= retain
		velocity.y *= retain
		if left > 0.0 and _released >= 0:
			var d := absi(i - _released)
			d = mini(d, bodies.size() - d)
			var weight := 0.0
			match d:
				0: weight = 1.0
				1: weight = _p.settle_near_weight if use_neighbors else 0.0
				2: weight = _p.settle_far_weight if use_neighbors else 0.0
			if weight > 0.0:
				velocity.z = move_toward(velocity.z,descent * (weight*fade),_p.settle_acceleration * weight * delta)
		body.linear_velocity = velocity
		body.angular_velocity *= retain
	if _assist_left == 0.0: _released = -1
