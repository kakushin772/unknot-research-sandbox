extends "res://rope.gd"

# Gameplay observes the projection without imposing research invariants.
# The optional R6 path still uses the shared swept transaction guard.
signal releasing_body(rope)
signal released_body(rope)
signal applying_damping(rope, delta: float)
signal applied_damping(rope)

var guarded := false
var motion = preload("res://gameplay_motion.gd").new()
var bottom := -1
var front := -1
var contact := Vector2.ZERO
var phase := 0
var confirmed := 0
var wait_until := 0.0
var locked := false

func _ready() -> void:
	guarded = int(params.guard_rollback) == 1
	# Main in the reference only caches neighbors connected by Joint3D.
	# This extension's JoltJoint3D is a separate hierarchy on Godot 4.3.
	motion.use_neighbors = guarded or ClassDB.is_parent_class("JoltPinJoint3D","Joint3D")
	motion.setup(params)

func grab(index: int, point: Vector2) -> void:
	motion.grab()
	if guarded:
		super.grab(index,point)
		return
	if swapping or held >= 0: return
	target = point
	held = index
	last_ok = false

func move_held() -> void:
	motion.drag(bodies,held,Vector3(target.x,-target.y,params.grab_ceiling),1.0/params.hz)

func release() -> void:
	if held < 0: return
	releasing_body.emit(self)
	motion.release(bodies,held)
	if not guarded: observe_pose()
	held = -1
	released_body.emit(self)

func damping_active() -> bool:
	return held < 0 and not swapping and motion.releasing()

func render_release(delta: float) -> void:
	if not damping_active(): return
	applying_damping.emit(self,delta)
	motion.settle(bodies,delta)
	applied_damping.emit(self)
	if not motion.releasing(): finish(true,"Drag settled.")

func interrupt_release() -> void:
	if damping_active():
		finish(true,"Drag released before next grab.")

func finish(ok: bool, detail: String) -> void:
	motion.grab()
	super.finish(ok,detail)

func can_clear() -> bool:
	if not hits.is_empty() or held >= 0 or swapping or motion.releasing(): return false
	for b in bodies:
		if absf(b.position.z-params.clear_center_z) > params.clear_tolerance: return false
	return true

func solve_tick() -> void:
	if guarded:
		super.solve_tick()
		return
	if swapping:
		stable_swap_step()
	else:
		if held < 0: constrain_free_nodes()
		observe_pose()
		clear_ticks = clear_ticks+1 if can_clear() else 0
		if held >= 0: move_held()

func observe_pose() -> void:
	var points := positions()
	if points == previous: return
	var current := Diagram.crossings(bodies)
	next_id = Diagram.observe(hits,current,bodies.size(),next_id)
	hits = current
	previous = points
	update_mesh()

# Stable has a per-node displacement cap outside grabs and swaps. These
# local corrections do not restore a checkpoint or end a drag.
func constrain_free_nodes() -> void:
	var dt: float = 1.0/params.hz
	var limit := float(params.stable_frame_limit)
	for i in bodies.size():
		var b := bodies[i]
		var offset := b.position-previous[i]
		if offset.length_squared() <= limit*limit: continue
		b.position = previous[i]+offset.normalized()*limit
		b.linear_velocity = (b.position-previous[i])/dt
	if not motion.use_neighbors: return
	for pass_index in int(params.stable_stretch_passes):
		for i in bodies.size():
			var a := bodies[i]
			var b := bodies[(i+1)%bodies.size()]
			var offset := b.position-a.position
			var excess: float = offset.length()-params.stable_link_limit
			if excess <= 0.0: continue
			var correction := offset.normalized()*(excess*0.5)
			a.position += correction
			b.position -= correction
			a.linear_velocity = a.linear_velocity.move_toward(correction/dt,params.stable_stretch_speed)
			b.linear_velocity = b.linear_velocity.move_toward(-correction/dt,params.stable_stretch_speed)

# A single separating plane can be too conservative for rotating links.
# Prove both halves independently. Never waive a failed leaf interval.
func certify(now: PackedVector3Array, pairs: Array) -> String:
	var issue := super.certify(now,pairs)
	if not swapping or issue.is_empty(): return issue
	if not halves(previous,now,int(params.subdivisions)): return issue
	pairs.clear()
	return Sweep.check(now,now,pairs)

func halves(a: PackedVector3Array,b: PackedVector3Array,levels: int) -> bool:
	if levels <= 0: return false
	var mid := PackedVector3Array()
	mid.resize(a.size())
	for i in a.size(): mid[i] = a[i].lerp(b[i],0.5)
	if not Sweep.check(a,mid).is_empty() and not halves(a,mid,levels-1): return false
	return Sweep.check(mid,b).is_empty() or halves(mid,b,levels-1)

func limit_link() -> float:
	# The official hold briefly stretches both pins of the raised point.
	# Enforce the regular bound again before an action is accepted.
	return float(params.swap_hold_z)+params.radius if swapping else float(params.guard_max_link)

func step_deadline() -> void:
	# Only a guarded Swap has a physics-tick deadline in Gameplay.
	if locked:
		if deadline == 1 and max_link() >= params.guard_max_link:
			finish(false,"Stable Swap did not settle.")
		else:
			super.step_deadline()
		return
	phase += 1
	var elapsed: float = phase/params.hz
	var h := local_hit(hits,contact)
	if h.is_empty() or h.id != last_target:
		finish(false,"Stable Swap lost its crossing.")
		return
	contact = h.xy
	var gap: float = h.gap if Diagram.distance_on_ring(h.a,bottom,bodies.size()) <= 1.0 else -h.gap
	confirmed = confirmed + 1 if gap >= params.swap_clearance else 0
	if elapsed + 0.00001 >= params.swap_min_seconds and confirmed >= int(params.swap_confirm_frames):
		for b in bodies:
			b.linear_velocity = Vector3.ZERO
			b.angular_velocity = Vector3.ZERO
		locked = true
		return
	if elapsed + 0.00001 >= wait_until:
		if wait_until + 0.00001 >= params.swap_max_seconds:
			finish(false,"Stable Swap confirmation timed out.")
			return
		wait_until = minf(wait_until + params.swap_extend_seconds,params.swap_max_seconds)
	if not lift(false): finish(false,"Unsafe Stable hold.")

func local_hit(rows: Array, pos: Vector2) -> Dictionary:
	var found := {}
	var n := bodies.size()
	for h in rows:
		if pos.distance_to(h.xy) > params.swap_max_travel: continue
		var ab := Diagram.distance_on_ring(h.a,front,n) <= 1.0 and Diagram.distance_on_ring(h.b,bottom,n) <= 1.0
		var ba := Diagram.distance_on_ring(h.a,bottom,n) <= 1.0 and Diagram.distance_on_ring(h.b,front,n) <= 1.0
		if not ab and not ba: continue
		if not found.is_empty(): return {}
		found = h
	return found

func try_swap(pos: Vector2, _tolerance: float) -> void:
	if not checkpoint.is_empty(): return
	last_target = -1
	var ray_start := Vector3(pos.x,-pos.y,40.0)
	var ray := PhysicsRayQueryParameters3D.create(ray_start,ray_start+Vector3(0,0,-80))
	var space := get_world_3d().direct_space_state
	var hit := space.intersect_ray(ray)
	front = bodies.find(hit.collider) if hit.get("collider") is RigidBody3D else -1
	if front < 0:
		finish(false,"No front strand.")
		return
	var n := bodies.size()
	ray.exclude = [bodies[front].get_rid(),bodies[front-1].get_rid(),bodies[(front+1)%n].get_rid()]
	hit = space.intersect_ray(ray)
	bottom = bodies.find(hit.collider) if hit.get("collider") is RigidBody3D else -1
	if bottom < 0 or Diagram.distance_on_ring(front,bottom,n) <= 2.0:
		finish(false,"No separate lower strand.")
		return
	var a := bodies[front].position
	var b := bodies[bottom].position
	if a.distance_to(b) >= params.swap_max_distance or a.z-b.z <= params.swap_min_gap:
		finish(false,"Strands outside Stable contact range.")
		return
	if not guarded:
		begin_stable_swap(pos)
		return
	var h := local_hit(hits,pos)
	if h.is_empty():
		finish(false,"Select one local crossing.")
		return
	var gap: float = h.gap if Diagram.distance_on_ring(h.a,front,n) <= 1.0 else -h.gap
	if gap < params.swap_clearance:
		finish(false,"Insufficient depth.")
		return
	target = pos
	contact = h.xy
	last_target = h.id
	selected = hits.find(h)
	motion.grab()
	checkpoint = snapshot()
	last_ok = false
	swapping = true
	locked = false
	phase = 1
	confirmed = 0
	wait_until = params.swap_min_seconds
	deadline = int(params.swap_settle_ticks)
	if not lift(true): finish(false,"Unsafe Stable lift.")

func lift(first: bool) -> bool:
	# Separate the horizontal approach from the sole permitted vertical flip.
	var body := bodies[bottom]
	body.position = Vector3(target.x,-target.y,body.position.z)
	var flat := positions()
	if not Sweep.check(previous,flat).is_empty(): return false
	var middle := Diagram.crossings(bodies)
	if Diagram.track(hits,middle,bodies.size(),next_id) != next_id or hits.size() != middle.size(): return false
	# The generated PD ring has short links. Raising only its lower bead
	# made the first solver step cross back through the upper strand.
	# Support two neighbors on each side on the initial lift only.
	if first:
		for offset in range(-int(params.support_depth),int(params.support_depth)+1):
			var low := bodies[posmod(bottom+offset,bodies.size())]
			var weight := 1.0-smoothstep(params.support_inner,params.support_outer,absf(offset))
			low.position.z = lerpf(low.position.z,float(params.support_z),weight)
	body.position.z = params.swap_hold_z
	var raised := positions()
	if not Diagram.vertical_safe(flat,raised): return false
	var expected := middle.duplicate(true)
	if first:
		for h in expected:
			if h.id == last_target: h.gap = -h.gap
	var current := Diagram.crossings(bodies)
	if Diagram.track(expected,current,bodies.size(),next_id) != next_id: return false
	if not Diagram.one_flip(checkpoint.hits,current,selected,bodies.size()): return false
	for i in [bottom-1,bottom,(bottom+1)%bodies.size()]:
		bodies[i].linear_velocity = Vector3.ZERO
		bodies[i].angular_velocity = Vector3.ZERO
	body.sleeping = false
	hits = current
	remember_pose(raised)
	update_mesh()
	return true

# Stable checks the two incident segments on each picked arc. Endpoints are
# excluded here, independently of the half-open scientific PD projection.
func stable_contact(anchor: Vector2) -> Dictionary:
	var current := {}
	var n := bodies.size()
	for i in [front-1,front]:
		var a := bodies[i].position
		var b := bodies[(i+1)%n].position
		var p := Vector2(a.x,-a.y)
		var r := Vector2(b.x,-b.y)-p
		for j in [bottom-1,bottom]:
			var c := bodies[j].position
			var d := bodies[(j+1)%n].position
			var q := Vector2(c.x,-c.y)
			var s := Vector2(d.x,-d.y)-q
			var det := r.x*s.y-r.y*s.x
			if absf(det) < 0.00001: continue
			var delta := q-p
			var t := (delta.x*s.y-delta.y*s.x)/det
			var u := (delta.x*r.y-delta.y*r.x)/det
			if minf(t,u) <= 0.00001 or maxf(t,u) >= 0.99999: continue
			var point := p+r*t
			if anchor.distance_to(point) > params.swap_max_travel: continue
			if not current.is_empty(): return {}
			current = {"xy":point,"gap":c.lerp(d,u).z-a.lerp(b,t).z}
	return current

func begin_stable_swap(pos: Vector2) -> void:
	var h := stable_contact(pos)
	if h.is_empty() or h.gap > -params.swap_clearance:
		finish(false,"No unique Stable contact.")
		return
	target = pos
	contact = h.xy
	var record := local_hit(hits,contact)
	last_target = record.get("id",-1)
	checkpoint = snapshot()
	swapping = true
	last_ok = false
	phase = 0
	confirmed = 0
	wait_until = params.swap_min_seconds
	motion.grab()

func end_stable_swap(ok: bool, detail: String) -> void:
	if not ok: restore(checkpoint)
	checkpoint = {}
	for body in bodies:
		body.linear_velocity = Vector3.ZERO
		body.angular_velocity = Vector3.ZERO
	if ok: swaps += 1
	observe_pose()
	finish(ok,detail)

func stable_swap_step() -> void:
	phase += 1
	var elapsed: float = phase/params.hz
	# Sample the last Jolt step before applying any new positional hold.
	var h := stable_contact(contact)
	if h.is_empty():
		end_stable_swap(false,"Stable Swap lost its contact. Swap restored.")
		return
	contact = h.xy
	confirmed = confirmed+1 if h.gap >= params.swap_clearance else 0
	if elapsed+0.00001 >= params.swap_min_seconds and confirmed >= int(params.swap_confirm_frames):
		end_stable_swap(true,"Stable Swap confirmed.")
		return
	if elapsed+0.00001 >= wait_until:
		if wait_until+0.00001 >= params.swap_max_seconds:
			end_stable_swap(false,"Stable Swap timed out. Swap restored.")
			return
		wait_until = minf(wait_until+params.swap_extend_seconds,params.swap_max_seconds)
	var b := bodies[bottom]
	b.position = Vector3(target.x,-target.y,params.swap_hold_z)
	b.sleeping = false
	b.linear_velocity = Vector3.ZERO
	b.angular_velocity = Vector3.ZERO
	if motion.use_neighbors:
		for i in [bottom-1,(bottom+1)%bodies.size()]:
			bodies[i].linear_velocity = Vector3.ZERO
			bodies[i].angular_velocity = Vector3.ZERO
	clear_ticks = 0
	observe_pose()
