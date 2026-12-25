extends Node3D

const Diagram = preload("res://projection.gd")
var params := {}
var bodies: Array[RigidBody3D] = []
var pins: Array = []
var mesh := MultiMesh.new()
var held := -1
var target := Vector2.ZERO
var swapping := false
var swaps := 0
const Sweep = preload("res://sweep.gd")
var hits := []
var next_id := 0
var clear_ticks := 0
var previous := PackedVector3Array()
var safe_pose: Array[Transform3D] = []
var deadline := 0
var selected := -1
var last_target := -1
var checkpoint := {}
var last_ok := false
var reason := ""
var violations := 0
signal finished(ok: bool, detail: String)
signal sampled

func build(points: Array, anchors: Array, row_ids: Array, cursor: int) -> bool:
	var sphere := SphereShape3D.new()
	sphere.radius = params.radius
	for sample in points:
		var body := RigidBody3D.new()
		var spacing := float(params.spacing_scale)
		body.position = Vector3(sample[0]*spacing,-sample[2]*spacing,sample[1]*spacing+float(params.radius)+float(params.spawn_lift))
		body.linear_damp = params.linear_damp
		body.angular_damp = params.angular_damp
		body.mass = params.mass
		body.collision_layer = int(params.body_layer)
		body.collision_mask = int(params.body_mask)
		body.continuous_cd = params.continuous_cd
		var collider := CollisionShape3D.new()
		collider.shape = sphere
		body.add_child(collider)
		add_child(body)
		bodies.append(body)
	# Analytic sine/cosine intersections can differ by a few ulps at zero.
	# Make both half-open visits own the identical projected vertex.
	for pair in anchors:
		var lower := bodies[int(pair[0])]
		var upper := bodies[int(pair[1])]
		var v := Vector3(lower.position.x,lower.position.y,upper.position.z)
		if upper.position.distance_to(v) > 0.00001: return false
		upper.position = v
	for i in bodies.size():
		var a := bodies[i]
		var b := bodies[(i+1)%bodies.size()]
		var pin = ClassDB.instantiate("JoltPinJoint3D")
		pin.position = (a.position+b.position)*0.5
		pin.solver_position_iterations = int(params.pin_positions)
		pin.solver_velocity_iterations = int(params.pin_velocities)
		add_child(pin)
		pin.node_a = pin.get_path_to(a)
		pin.node_b = pin.get_path_to(b)
		pins.append(pin)
	var tube := CapsuleMesh.new()
	tube.radius = 0.52
	tube.height = 2.06
	tube.radial_segments = 16
	tube.rings = 6
	var material := ShaderMaterial.new()
	material.shader = preload("res://cord.gdshader")
	tube.material = material
	mesh.transform_format = MultiMesh.TRANSFORM_3D
	mesh.mesh = tube
	mesh.instance_count = bodies.size()
	var renderer := MultiMeshInstance3D.new()
	renderer.multimesh = mesh
	add_child(renderer)
	update_mesh()
	remember_pose(positions())
	hits = Diagram.crossings(bodies)
	next_id = cursor
	if not Diagram.mark_initial(hits,anchors,bodies.size()): return false
	for h in hits: h.id = row_ids[h.id]
	return true

func update_mesh() -> void:
	if DisplayServer.get_name() == "headless": return
	for i in bodies.size():
		var a := bodies[i].position
		var b := bodies[(i+1)%bodies.size()].position
		var basis := Basis(Quaternion(Vector3.UP, (b-a).normalized()))
		basis.y *= (a.distance_to(b)+1.04)/2.06
		mesh.set_instance_transform(i, Transform3D(basis,(a+b)*0.5))

func max_link() -> float:
	var largest := 0.0
	for i in bodies.size():
		largest = maxf(largest,bodies[i].position.distance_to(bodies[(i+1)%bodies.size()].position))
	return largest

func positions() -> PackedVector3Array:
	var result := PackedVector3Array()
	for body in bodies: result.append(body.position)
	return result

func remember_pose(points: PackedVector3Array) -> void:
	previous = points
	safe_pose.resize(bodies.size())
	for i in bodies.size(): safe_pose[i] = bodies[i].transform

func snapshot() -> Dictionary:
	var state := []
	for b in bodies:
		state.append([b.transform,b.linear_velocity,b.angular_velocity,b.sleeping])
	return {"state":state,"hits":hits,"next_id":next_id,"clear_ticks":clear_ticks,"swaps":swaps}

func restore(saved: Dictionary) -> void:
	for i in bodies.size():
		var b := bodies[i]
		var state: Array = saved.state[i]
		b.transform = state[0]
		b.linear_velocity = state[1]
		b.angular_velocity = state[2]
		b.sleeping = state[3]
	hits = saved.hits
	next_id = saved.next_id
	clear_ticks = saved.clear_ticks
	swaps = saved.swaps
	remember_pose(positions())
	update_mesh()

func finish(ok: bool, detail: String) -> void:
	if not ok and not checkpoint.is_empty():
		restore(checkpoint)
		if int(params.rollback_stop) == 1:
			for body in bodies:
				body.linear_velocity = Vector3.ZERO
				body.angular_velocity = Vector3.ZERO
	held = -1
	deadline = 0
	swapping = false
	checkpoint = {}
	last_ok = ok
	reason = detail
	finished.emit(ok,detail)

func grab(index: int, point: Vector2) -> void:
	if not checkpoint.is_empty(): return
	checkpoint = snapshot()
	target = point
	held = index
	last_ok = false

func release() -> void:
	if held < 0: return
	held = -1
	deadline = int(params.release_ticks)

func completed() -> bool:
	return clear_ticks >= int(params.clear_ticks)

func can_clear() -> bool:
	return hits.is_empty() and held < 0

func move_held() -> void:
	var b := bodies[held]
	var goal := Vector3(target.x,-target.y,params.grab_ceiling)
	b.linear_velocity = ((goal-b.position)*float(params.drag_gain)).limit_length(params.drag_speed)

func limit_link() -> float:
	return params.guard_max_link

func step_deadline() -> void:
	deadline -= 1
	if deadline == 0:
		if swapping: swaps += 1
		finish(true,"Swap confirmed." if swapping else "Drag settled.")

func _physics_process(_delta: float) -> void:
	solve_tick()
	sampled.emit()

func certify(now: PackedVector3Array, pairs: Array) -> String:
	return Sweep.check(previous,now,pairs)

func solve_tick() -> void:
	var now := positions()
	var pairs := []
	var changed := previous != now
	var error := certify(now,pairs) if changed else ""
	if changed and error.is_empty():
		var limit := limit_link()
		for i in now.size():
			if now[i].distance_to(now[i-1]) >= limit:
				error = "Overstretched link."
				break
	var current := Diagram.projected(now,pairs) if changed and error.is_empty() else hits
	var upcoming := Diagram.track(hits,current,bodies.size(),next_id) if changed and error.is_empty() else next_id
	if upcoming < 0: error = "Ambiguous crossing or unexpected depth reversal."
	if params.guard_gap > 0.25 and error.is_empty():
		for crossing in current:
			if absf(crossing.gap) < params.guard_gap:
				error = "Crossing below configured depth gap."
				break
	if swapping and error.is_empty() and not Diagram.one_flip(checkpoint.hits,current,selected,bodies.size()):
		error = "Swap affected another crossing or lost its target."
	if not error.is_empty():
		violations += 1
		if checkpoint.is_empty():
			# The idle solver can move too. Restore the last checked pose.
			for i in bodies.size():
				bodies[i].transform = safe_pose[i]
				bodies[i].linear_velocity = Vector3.ZERO
				bodies[i].angular_velocity = Vector3.ZERO
		finish(false,error)
		update_mesh()
		return
	if changed:
		remember_pose(now)
		update_mesh()
	hits = current
	next_id = upcoming
	clear_ticks = clear_ticks+1 if can_clear() else 0
	if held >= 0:
		move_held()
	elif deadline > 0:
		step_deadline()

# At the only permitted discontinuity XY stays fixed. Exactly one signed
# crossing must reverse immediately and remain reversed throughout settling.
func try_swap(pos: Vector2, tolerance: float) -> void:
	if not checkpoint.is_empty(): return
	selected = -1
	last_target = -1
	var best := tolerance
	var second := INF
	for i in hits.size():
		var distance := pos.distance_to(hits[i].xy)
		if distance < best:
			if selected >= 0: second = best
			best = distance
			selected = i
		else:
			second = minf(second,distance)
	if selected < 0 or second-best < params.swap_ambiguity:
		finish(false,"Select one unambiguous crossing.")
		return
	checkpoint = snapshot()
	swapping = true
	last_ok = false
	var h: Dictionary = hits[selected]
	last_target = h.id
	for i in bodies.size():
		var da := Diagram.distance_on_ring(h.a,i,bodies.size())
		var db := Diagram.distance_on_ring(h.b,i,bodies.size())
		var weight := 1.0-smoothstep(params.swap_full_weight,params.swap_radius,minf(da,db))
		if weight == 0: continue
		var b := bodies[i]
		b.sleeping = false
		b.linear_velocity = Vector3.ZERO
		b.angular_velocity = Vector3.ZERO
		var lift: bool = (da > db) == (h.gap > 0)
		b.position.z = lerpf(b.position.z, params.swap_upper_z if lift else params.swap_lower_z, weight)
	var raised := Diagram.crossings(bodies)
	if not Diagram.vertical_safe(previous,positions()) or not Diagram.one_flip(hits,raised,selected,bodies.size()):
		finish(false,"Unsafe Swap. Original state restored.")
		return
	for i in raised.size(): raised[i].id = hits[i].id
	hits = raised
	update_mesh()
	previous = positions()
	deadline = int(params.swap_settle_ticks)
