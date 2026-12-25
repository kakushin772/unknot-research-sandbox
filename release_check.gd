extends RefCounted

# Rendered viewport regression. The oracle sees the input and output of
# the controller separately from any solver impulses between callbacks.
var board
var driver = preload("res://experiment.gd").new()
var audit = preload("res://release_oracle.gd").new()
var failed := false
var calls := 0
var assisted := 0
var elapsed := 0.0
var previous_draw := -1
var first_tick := 0

func expect(ok: bool, message: String) -> void:
	if ok: return
	failed = true
	printerr("RELEASE FAIL ",message)

func sample(rope, delta: float) -> void:
	var draw := Engine.get_process_frames()
	expect(not Engine.is_in_physics_frame(),"damping in physics callback")
	expect(draw != previous_draw and delta == board.get_process_delta_time(),"wrong render delta")
	previous_draw = draw
	calls += 1
	elapsed += delta
	if rope.motion._assist_left > 0.0: assisted += 1

func edge_point() -> Vector2:
	var edge: RigidBody3D = board.rope.bodies[0]
	for b in board.rope.bodies:
		if b.position.x > edge.position.x: edge = b
	return board.camera.unproject_position(edge.position)

func move(p: Vector2) -> void:
	var e := InputEventMouseMotion.new()
	e.device = board.DRIVER_DEVICE
	e.button_mask = MOUSE_BUTTON_MASK_LEFT
	e.position = p
	board.get_viewport().push_input(e,true)

func pull() -> int:
	var p := edge_point()
	driver.mouse(p,MOUSE_BUTTON_LEFT,true)
	var index: int = board.rope.held
	expect(index >= 0,"could not grab")
	if index < 0: return -1
	first_tick = Engine.get_physics_frames()
	var dy: float = board.ppm * (3.5 if p.y < board.CENTER.y else -3.5)
	var goal := p + Vector2(0,dy)
	for i in 600:
		var age := Engine.get_physics_frames()-first_tick
		if age >= 60: break
		move(p.lerp(goal,minf(1.0,(age+1.0)/30.0)))
		await driver.tick(1)
	expect(board.rope.held == index and board.rope.bodies[index].position.z > 2.0,"lost hold or no lift")
	calls = 0
	assisted = 0
	elapsed = 0.0
	first_tick = Engine.get_physics_frames()
	driver.mouse(goal,MOUSE_BUTTON_LEFT,false)
	expect(board.busy and board.rope.damping_active(),"release not armed on mouse-up")
	return index

func wait_done() -> void:
	for i in 600:
		if not board.busy: break
		await driver.tick(1)
	expect(not board.busy and board.rope.last_ok and not board.rope.damping_active(),"release timeout")
	expect(board.rope.violations == 0 and board.rope.held == -1,"release motion rejected")

func run(owner) -> void:
	board = owner
	driver.board = board
	for rows in [3,5,10,13]:
		await board.generate("example",rows)
		if not board.last_load_ok:
			expect(false,"scenario load failed")
			break
		var rope = board.rope
		rope.releasing_body.connect(audit.before_release)
		rope.released_body.connect(audit.after_release)
		rope.applying_damping.connect(audit.before_delta)
		rope.applying_damping.connect(sample)
		rope.applied_damping.connect(audit.after_delta)
		await driver.tick(5)
		var index := await pull()
		if index < 0: break
		var lift: Vector3 = rope.bodies[index].position
		var miss := Vector2(412,40)
		expect(board.pick(miss) == -1,"expected empty background")
		driver.mouse(miss,MOUSE_BUTTON_LEFT,true)
		driver.mouse(miss,MOUSE_BUTTON_LEFT,false)
		expect(board.busy and rope.damping_active(),"empty click shortened release")
		var draw := Engine.get_process_frames()
		await wait_done()
		var frames := Engine.get_process_frames()-draw
		var dropped: float = lift.z - rope.bodies[index].position.z
		expect(calls == frames and elapsed >= 0.499999 and elapsed <= 0.65 and assisted >= 1,"incorrect render cadence")
		expect(dropped > 0.1,"no downward motion")
		print("RELEASE_ROWS ",rows," rendered=",calls," assisted=",assisted," ticks=",Engine.get_physics_frames()-first_tick," elapsed=",elapsed," drop=",dropped)
		if rows == 5:
			await driver.tick(5)
			if (await pull()) < 0: break
			await driver.tick(2)
			var point := edge_point()
			var prior: int = audit.samples
			driver.mouse(point,MOUSE_BUTTON_LEFT,true)
			expect(board.busy and rope.damping_active(),"regrab preempted previous render")
			await driver.tick(1)
			expect(not board.busy and rope.held >= 0 and audit.samples == prior+1 and not rope.motion.releasing(),"pending regrab order")
			move(point+Vector2(0,20))
			await driver.tick(4)
			expect(audit.samples == prior+1,"stale damping after regrab")
			driver.mouse(point,MOUSE_BUTTON_LEFT,false)
			await wait_done()
			expect(board.recorder.actions.size() == 3,"regrab overwrote preceding action")
			print("REGRAB ordered=",not failed," actions=",board.recorder.actions.size())
		await driver.tick(4)
		expect(board.recorder.finish("release_check"),"recording failed")
		if board.recorder.saved.is_empty(): break
		print("RELEASE_CLIP ",rows," ",board.recorder.saved[-1])
	expect(audit.releases == 6 and not audit.failed and audit.samples > 0,"motion formula mismatch")
	print("RELEASE_ORACLE count=",audit.releases," samples=",audit.samples," worst=",audit.worst)
	if not failed: print("RELEASE_CHECK ok")
	board.get_tree().quit(int(failed))
