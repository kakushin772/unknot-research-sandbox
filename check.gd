extends RefCounted

const Diagram = preload("res://projection.gd")
var board
var failures := 0

func expect(ok: bool, reason: String) -> void:
	if not ok:
		failures += 1
		printerr("FAIL ",reason)

func settle(ticks := 90) -> void:
	for i in ticks: await board.get_tree().physics_frame
	await board.get_tree().process_frame

func press(button: Button) -> void:
	expect(not button.disabled, "enabled action " + button.text)
	button.pressed.emit()
	await wait_idle()

func wait_idle() -> void:
	for i in 300:
		if not board.busy: return
		await board.get_tree().process_frame
	expect(false,"operation timed out")

func inspect_rope(stage: String) -> Array:
	var rope = board.rope
	var chain: Array = rope.bodies
	var ok: bool = chain.size() == rope.pins.size() and chain.size() > 0
	for i in chain.size():
		var p = rope.pins[i]
		ok = ok and p.get_class() == "JoltPinJoint3D" and p.get_node(p.node_a) == chain[i] and p.get_node(p.node_b) == chain[(i+1)%chain.size()]
		var screen: Vector2 = board.camera.unproject_position(chain[i].position)
		ok = ok and Rect2(380,0,900,720).has_point(screen)
	var hits := Diagram.crossings(chain)
	var signed_ok: bool = Diagram.matches(board.layout.pd,rope.hits,chain.size(),board.layout.row_ids) and rope.violations == 0
	print(stage," bodies=",chain.size()," pin_loop_in_view=",ok," max_link=",rope.max_link()," crossings=",hits.size()," directed=",signed_ok)
	expect(Diagram.matches(board.layout.pd,hits,chain.size()),stage + " full projection vs sweep")
	expect(signed_ok and ok and rope.max_link()<1.65, stage + " signed projection and live chain")
	return hits

func mouse(xy: Vector2, button: MouseButton, down: bool) -> void:
	var event := InputEventMouseButton.new()
	event.device = board.DRIVER_DEVICE
	event.position = xy
	event.button_index = button
	event.pressed = down
	board.get_viewport().push_input(event,true)

func exercise(hits: Array) -> void:
	var rope = board.rope
	if hits.is_empty(): return
	var pos: Vector2 = board.CENTER + hits[0].xy * board.ppm
	mouse(pos,MOUSE_BUTTON_RIGHT,true)
	mouse(pos,MOUSE_BUTTON_RIGHT,false)
	await wait_idle()
	await settle(45)
	var after := Diagram.crossings(rope.bodies)
	var changed := Diagram.one_flip(hits,after,0,rope.bodies.size())
	print("SWAP one_signed_flip=",changed," counter=",rope.swaps," max_link=",rope.max_link())
	expect(changed and rope.swaps == 1 and rope.max_link()<1.65,"one live crossing swapped: " + board.message.text)
	var edge: RigidBody3D = rope.bodies[0]
	for body in rope.bodies:
		if body.position.x > edge.position.x: edge = body
	pos = board.camera.unproject_position(edge.position)
	mouse(pos,MOUSE_BUTTON_LEFT,true)
	expect(rope.held >= 0,"grab through viewport")
	if rope.held < 0: return
	var held: RigidBody3D = rope.bodies[rope.held]
	var start := held.position
	for i in range(1,21):
		var motion := InputEventMouseMotion.new()
		motion.device = board.DRIVER_DEVICE
		motion.position = pos+Vector2(i*1.6,0)
		motion.button_mask = MOUSE_BUTTON_MASK_LEFT
		board.get_viewport().push_input(motion,true)
		await board.get_tree().process_frame
	mouse(pos+Vector2(32,0),MOUSE_BUTTON_LEFT,false)
	var travel := held.position.distance_to(start)
	print("DRAG dx=",held.position.x-start.x," xyz=",travel," released=",rope.held < 0)
	# Stable spends the first quarter second accelerating towards a high
	# target. Keep the original R5 test, and measure both over a longer pull.
	expect((travel > 0.01 if board.gameplay else held.position.x-start.x > 0.3) and rope.held < 0,"short drag displacement and release")
	await wait_idle()
	expect(rope.last_ok and rope.violations == 0,"drag settled without penetration")
	await sustained(5.0)

func sustained(distance: float) -> void:
	var rope = board.rope
	var edge: RigidBody3D = rope.bodies[0]
	for body in rope.bodies:
		if body.position.x > edge.position.x: edge = body
	var pos: Vector2 = board.camera.unproject_position(edge.position)
	var before: PackedVector3Array = rope.positions()
	var prior: int = rope.violations
	var count: int = rope.swaps
	mouse(pos,MOUSE_BUTTON_LEFT,true)
	expect(rope.held >= 0,"sustained drag through viewport")
	if rope.held < 0: return
	var held: RigidBody3D = rope.bodies[rope.held]
	var start := held.position
	var delta := Vector2(0,distance if pos.y < board.CENTER.y else -distance)
	var pull := InputEventMouseMotion.new()
	pull.device = board.DRIVER_DEVICE
	pull.button_mask = MOUSE_BUTTON_MASK_LEFT
	for i in range(1,61):
		pull.position = pos + delta*board.ppm*minf(i/30.0,1.0)
		board.get_viewport().push_input(pull,true)
		await board.get_tree().process_frame
		if rope.held < 0: break
	if board.gameplay and not rope.guarded:
		expect(rope.held >= 0 and rope.checkpoint.is_empty() and rope.violations == prior,"Stable kept hold through final motion")
	var lifted := held.position
	mouse(pull.position,MOUSE_BUTTON_LEFT,false)
	await wait_idle()
	var lateral := absf(lifted.y-start.y)
	print("PULL dy=",lateral," dz=",lifted.z-start.z," rebound=",lifted.distance_to(held.position)," result=",rope.reason)
	# The wide arc can move two projected crossings into an ambiguous
	# neighborhood. Verify the exact rollback, then require a real pull.
	if distance == 5.0 and not rope.last_ok:
		var drift := 0.0
		for i in before.size():
			drift = maxf(drift,before[i].distance_to(rope.bodies[i].position))
		print("PULL rejected drift=",drift," swaps=",rope.swaps)
		expect(rope.violations == prior+1 and rope.swaps == count and drift < 0.001 and rope.reason.contains("Ambiguous"),"wide pull restored state")
		await sustained(3.0)
		return
	expect(lateral > 0.3 and rope.held < 0 and rope.last_ok and rope.violations == prior,"sustained pull and settle")

func adversarial_drag() -> void:
	# A large, abrupt mouse move towards the opposite edge. A blocked
	# motion must restore the checkpoint, including the Swap budget.
	var rope = board.rope
	var outer: RigidBody3D = rope.bodies[0]
	for b in rope.bodies:
		if b.position.x > outer.position.x: outer = b
	var start: Vector2 = board.camera.unproject_position(outer.position)
	var before: PackedVector3Array = rope.positions()
	var count: int = rope.swaps
	mouse(start,MOUSE_BUTTON_LEFT,true)
	expect(rope.held >= 0,"stress grab")
	if rope.held < 0: return
	var dragged: int = rope.held
	var neighbor: int = (dragged+1)%before.size()
	var rejected: int = rope.violations
	var peak := 0.0
	var propagated := 0.0
	var move := InputEventMouseMotion.new()
	move.device = board.DRIVER_DEVICE
	move.position = Vector2(400,360)
	move.button_mask = MOUSE_BUTTON_MASK_LEFT
	board.get_viewport().push_input(move,true)
	for i in 120:
		await board.get_tree().process_frame
		peak = maxf(peak,before[dragged].distance_to(rope.bodies[dragged].position))
		propagated = maxf(propagated,before[neighbor].distance_to(rope.bodies[neighbor].position))
		if rope.held < 0: break
	mouse(move.position,MOUSE_BUTTON_LEFT,false)
	await wait_idle()
	var drift := 0.0
	for i in before.size():
		drift = maxf(drift,before[i].distance_to(rope.bodies[i].position))
	print("STRESS accepted=",rope.last_ok," guard=",rope.violations," peak=",peak," neighbor=",propagated," displacement=",drift," result=",rope.reason)
	expect(peak > 0.3 and propagated > 0.1,"stress propagated motion to neighboring body")
	expect(rope.swaps == count and rope.max_link() < 1.65,"stress kept budget and links")
	expect((rope.last_ok and rope.violations == rejected and drift > 1.0) or (not rope.last_ok and rope.violations == rejected+1 and rope.reason != "" and drift < 0.05),"stress safe path or rollback")

func interrupted_sweep() -> void:
	# Controlled fault injection. Both endpoints have identical signed
	# projections, but halfway through the tick all XY coordinates coincide.
	var rope = board.rope
	var before: PackedVector3Array = rope.positions()
	var outer: RigidBody3D = rope.bodies[0]
	for b in rope.bodies:
		if b.position.x > outer.position.x: outer = b
	var p: Vector2 = board.camera.unproject_position(outer.position)
	mouse(p,MOUSE_BUTTON_LEFT,true)
	expect(rope.held >= 0,"fault injection grab")
	if rope.held < 0: return
	var rejected: int = rope.violations
	var swaps: int = rope.swaps
	await board.get_tree().physics_frame
	for i in before.size():
		var old := before[i]
		rope.bodies[i].position = Vector3(-old.x,-old.y,old.z)
	var valid_endpoint: bool = Diagram.matches(board.layout.pd,Diagram.crossings(rope.bodies),before.size()) and rope.max_link() < 1.65
	await board.get_tree().process_frame
	var drift := 0.0
	for i in before.size():
		drift = maxf(drift,before[i].distance_to(rope.bodies[i].position))
	print("INJECT valid_endpoint=",valid_endpoint," rejected=",rope.reason," rollback_error=",drift)
	if board.gameplay and not rope.guarded:
		expect(valid_endpoint and rope.held >= 0 and rope.violations == rejected and drift > 1.0,"no rewind after injected discontinuity")
		mouse(p,MOUSE_BUTTON_LEFT,false)
		await wait_idle()
		# Discard this artificial discontinuity before testing more interactions.
		await press(board.retry)
		return
	expect(valid_endpoint and rope.reason.begins_with("Unsafe") and rope.violations == rejected+1,"detect hidden mid-tick crossing")
	expect(not rope.last_ok and rope.held < 0 and rope.swaps == swaps and drift < 0.001,"roll back injected sweep")
	mouse(p,MOUSE_BUTTON_LEFT,false)

func switch_examples() -> void:
	var counts := [3,5,10,13,17,24,25,32,40,48,56,64]
	var completed := 0
	for index in [5,0,2,1,3,0,4,2,5,0,6,7,8,9,10,11,0,11,1,0]:
		var old = board.rope
		var first = old.bodies[0]
		var last = old.pins[-1]
		var p: Vector2 = board.examples[index].get_global_rect().get_center()
		mouse(p,MOUSE_BUTTON_LEFT,true)
		mouse(p,MOUSE_BUTTON_LEFT,false)
		expect(board.busy and board.submit.disabled and board.retry.disabled,"switch input lock")
		await wait_idle()
		if not board.last_load_ok or board.layout.pd.size() != counts[index]:
			expect(false,"switch to %d failed: %s" % [counts[index],board.message.text])
			return
		var rope = board.rope
		expect(not is_instance_valid(old) and not is_instance_valid(first) and not is_instance_valid(last),"old bodies and joints released")
		expect(board.find_children("*","RigidBody3D",true,false).size() == rope.bodies.size(),"one active body chain")
		expect(rope.swaps == 0 and rope.held == -1 and rope.deadline == 0 and not rope.swapping,"clean action state")
		inspect_rope("SWITCH")
		if completed in [3,15]: await interrupted_sweep()
		if completed == 17:
			var point: Vector2 = board.CENTER + rope.hits[0].xy * board.ppm
			var old_scale: float = board.ppm
			mouse(point,MOUSE_BUTTON_WHEEL_UP,true)
			mouse(point,MOUSE_BUTTON_WHEEL_UP,false)
			expect(board.ppm > old_scale and ((point-board.CENTER)/board.ppm+board.focus).distance_to(rope.hits[0].xy) < 0.001,"zoom anchored at crossing")
			mouse(point,MOUSE_BUTTON_RIGHT,true)
			mouse(point,MOUSE_BUTTON_RIGHT,false)
			await wait_idle()
			expect(rope.swaps == 1 and rope.last_ok,"zoomed Swap")
			mouse(point,MOUSE_BUTTON_MIDDLE,true)
			mouse(point,MOUSE_BUTTON_MIDDLE,false)
			expect(board.ppm == old_scale and board.focus == Vector2.ZERO,"fit resets view")
			await adversarial_drag()
		completed += 1
	print("SWITCH_RESULT completed=",completed)

func near_vertex() -> void:
	# This crossing runs across x=0 by less than one float32 ULP at 1.
	# Rounding 1 - 1e-8 to 1 previously discarded the incoming segment.
	var last := []
	for dx in [-1.0e-8,0.0,1.0e-8]:
		var samples := []
		for v in [Vector3(-1,0,1),Vector3(0,0,1),Vector3(1,0,1),Vector3(dx,-1,0),Vector3(dx,1,0)]:
			samples.append({"position":v})
		var hits := Diagram.crossings(samples)
		expect(hits.size() == 1,"exactly one crossing near projected vertex")
		if hits.size() != 1: return
		if last.is_empty(): hits[0].id = 0
		else: expect(Diagram.track(last,hits,5,1) == 1 and hits[0].id == 0,"vertex preserves identity")
		last = hits

# Actual viewport presses and motion. No artificial discontinuity is ever
# inserted into a clip used to study normal or adversarial pulls.
func drag_review(owner) -> void:
	board = owner
	for index in 4:
		var n: int = [3,5,10,13][index]
		await press(board.examples[index])
		if not board.last_load_ok or board.recorder.writer == null:
			printerr("DRAG_CHECK could not load or record ",n)
			board.get_tree().quit(1)
			return
		var rope = board.rope
		# Match the pre-gesture timing of the signed viewport regression.
		# Let the failed import return without replacing the active chain.
		var initial := inspect_rope("PULL_START")
		board.editor.text = "[[1,2,3,4]]"
		await press(board.submit)
		expect(board.rope == rope and not board.last_load_ok,"invalid PD preserves current recording")
		board.editor.text = JSON.stringify(board.layout.pd)
		await exercise(initial)
		if board.gameplay and n == 10:
			expect(rope.violations == (1 if rope.guarded else 0),"10-row rollback regression")
		await adversarial_drag()
		if board.gameplay and not rope.guarded:
			expect(rope.last_ok and rope.violations == 0 and rope.swaps == 1,"Stable did not cancel a pull")
		await settle(40)
		if not board.recorder.finish("save"):
			printerr(board.recorder.last_error)
			board.get_tree().quit(1)
			return
		print("PULL_CLIP ",n," ",board.recorder.saved[-1]," guards=",rope.violations)
	if failures == 0: print("DRAG_CHECK ok")
	board.get_tree().quit(0 if failures == 0 else 1)

func run(owner, capture: bool) -> void:
	board = owner
	board.show_ids.button_pressed = capture
	near_vertex()
	print("ENGINE ",Engine.get_version_info().string," physics=",PhysicsServer3D.get_class())
	expect(preload("res://sweep.gd").self_test(),"linear sweep including seam and double crossing")
	var parallel := PackedVector3Array([Vector3(-1,0,1), Vector3(1,0,1), Vector3(2,1,0),
		Vector3(1,0,0), Vector3(-1,0,0), Vector3(-2,1,0)])
	var lowered := parallel.duplicate()
	lowered[0].z = -1
	lowered[1].z = -1
	expect(not Diagram.vertical_safe(parallel,lowered),"no Swap through a collinear segment")
	var cases := []
	var path := OS.get_environment("KNOT_CHECK_FILE") if not capture else ""
	if not path.is_empty():
		var inputs = JSON.parse_string(FileAccess.get_file_as_string(path))
		if not inputs is Array or inputs.size() < 1 or inputs.size() > 4:
			printerr("Expected 1 to 4 local test inputs.")
			board.get_tree().quit(2)
			return
		for text in inputs:
			if not text is String:
				printerr("A test case must be a JSON string.")
				board.get_tree().quit(2)
				return
		cases = inputs
	for index in (4 if cases.is_empty() else cases.size()):
		board.seed_edit.text = "22"
		if cases.is_empty():
			await press(board.examples[index])
			if board.layout.is_empty() or board.layout.pd.size() != [3,5,10,13][index]:
				expect(false,"example failed to load: " + board.message.text)
				continue
		else:
			board.editor.text = cases[index]
		var original = JSON.parse_string(board.editor.text)
		if not original is Array or original.is_empty() or original.size() > 64:
			expect(false,"expected a JSON PD with 1 to 64 rows")
			continue
		for row in original:
			if not row is Array or row.size() != 4:
				printerr("Expected four labels per crossing.")
				board.get_tree().quit(2)
				return
			for i in row.size():
				if typeof(row[i]) not in [TYPE_FLOAT,TYPE_INT] or row[i] < 0 or row[i] > 9007199254740991 or row[i] != int(row[i]):
					printerr("Invalid arc label.")
					board.get_tree().quit(2)
					return
				row[i] = int(row[i])
		var n: int = original.size()
		await press(board.submit)
		if not board.last_load_ok or board.layout.is_empty() or board.layout.pd != original or not board.message.text.begins_with("Imported"):
			expect(false,"PD round trip")
			continue
		var hits := inspect_rope("IMPORT")
		if capture:
			# Save the current draw. Advancing a process frame here would
			# change which solver tick receives the next input.
			await RenderingServer.frame_post_draw
			board.get_viewport().get_texture().get_image().save_png("res://.godot/example-%d.png" % n)
		var initial = board.rope
		var doubled := hits.duplicate(true)
		if doubled.size() >= 2:
			doubled[0].gap *= -1
			doubled[1].gap *= -1
			expect(not Diagram.one_flip(hits,doubled,0,initial.bodies.size()),"reject double flip")
		board.seed_edit.text = "4294967296"
		await press(board.redraw)
		expect(board.rope == initial and board.message.text.begins_with("Use an integer"),"invalid seed")
		board.seed_edit.text = "22"
		board.editor.text = "[[1,2,3,4]]"
		await press(board.submit)
		expect(board.rope == initial and board.layout.pd == original,"invalid input preserved rope")
		board.editor.text = JSON.stringify(original)
		await exercise(hits)
		await adversarial_drag()
		await press(board.retry)
		expect(not is_instance_valid(initial) and board.rope.swaps==0 and board.layout.pd==original,"retry")
		inspect_rope("RETRY")
		await press(board.redraw)
		expect(board.last_load_ok and board.layout.pd != original and not board.layout.moves.is_empty(),"different Spherogram diagram: " + board.message.text)
		print("REDRAW ",board.layout.moves)
		inspect_rope("VARIANT")
	if cases.is_empty() and is_instance_valid(board.rope): await switch_examples()
	print("FREE_MODE_RESULT failures=",failures)
	board.get_tree().quit(0 if failures == 0 else 1)
