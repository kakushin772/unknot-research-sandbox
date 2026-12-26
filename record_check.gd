extends RefCounted

# The player rerun calls only the board's game handlers. Never dispatch
# imported events to arbitrary UI controls, the OS or the editor.
const Tape = preload("res://tape.gd")
var board
var driver = preload("res://experiment.gd").new()
var failed := false
var live := []

func expect(ok: bool, message: String) -> bool:
	if not ok:
		printerr("RECORDER FAIL ",message)
		failed = true
	return ok

func die(detail: String) -> void:
	printerr("RECORDING FAILED ",detail)
	board.get_tree().quit(1)

func replay_input(item: Dictionary) -> bool:
	match item.get("op",""):
		"release":
			board.release_drag()
		"labels":
			if not item.show is bool: return false
			board.show_ids.button_pressed = item.show
		"move", "press":
			var p := Vector2(item.x,item.y)
			if not p.is_finite(): return false
			if item.op == "move":
				var motion := InputEventMouseMotion.new()
				motion.position = p
				board._unhandled_input(motion)
			else:
				if int(item.button) not in [1,2,3,4,5]: return false
				var click := InputEventMouseButton.new()
				click.button_index = int(item.button)
				click.pressed = true
				click.position = p
				board._unhandled_input(click)
		_: return false
	return true

func resimulate(owner, key: String) -> void:
	board = owner
	var chain := OS.get_environment("KNOT_TAPE_CHAIN")
	var keys := (chain if not chain.is_empty() else key).split(",")
	if keys.is_empty() or keys.size() > 128 or keys[0] != key:
		die("Invalid player volume list.")
		return
	var tape = Tape.new()
	if not tape.open(key):
		die(tape.error)
		return
	var meta: Dictionary = tape.meta
	if meta.source != "player" or not meta.initial or not int(meta.get("warmup",0)) in range(1,181):
		die("Fresh rerun requires a settled player start.")
		return
	board.replay_header = meta
	board.show_ids.button_pressed = tape.read(0).show_ids
	board.editor.text = JSON.stringify(meta.pd,"",true,true)
	await board.generate("import")
	if not board.last_load_ok:
		die(board.message.text)
		return
	# A cut recaptures the last accepted pose immediately at frame zero.
	# Process both boundary event lists in order without another physics tick.
	# Keep this board and its recorder alive, including any held/pending action.
	for part in keys.size():
		if part > 0:
			if not tape.open(keys[part]):
				die(tape.error)
				return
			if tape.meta.get("previous") != keys[part-1] or tape.meta.initial or tape.meta.source != "player":
				die("Unexpected player volume. Use --watch on an individual clip.")
				return
		var cursor := 0
		for f in tape.frame_count:
			while cursor < tape.events.size() and int(tape.events[cursor].frame) == f:
				var item: Dictionary = tape.events[cursor]
				if item.kind == "input" and not replay_input(item):
					die("Unexpected player input.")
					return
				if item.kind == "release_delta":
					var encoded: String = item.get("dt64","")
					var bytes := encoded.hex_decode()
					if bytes.size() != 8 or not board.apply_release_delta(bytes.decode_double(0)):
						die("Unexpected release clock sample.")
						return
				cursor += 1
			if f+1 < tape.frame_count: await board.get_tree().process_frame
		var more := part+1 < keys.size()
		if (cursor != tape.events.size() or more != (tape.meta.get("end_reason") == "segment")
				or board.recorder.saved.size() != part + int(more)):
			die("Replay volume boundaries differ. Use --watch for the original samples.")
			return
	if not board.recorder.finish("resimulation") or board.recorder.saved.size() != keys.size():
		die("Could not finalize the rerun.")
		return
	print("RESIMULATED ", " ".join(PackedStringArray(board.recorder.saved)))
	board.get_tree().quit(0)

func remember() -> void:
	var r = board.rope
	live.append({"points":r.positions(),"hits":r.hits.duplicate(true),"held":r.held,
		"swaps":r.swaps,"swapping":r.swapping,"clear_ticks":r.clear_ticks,
		"guard_rejections":r.violations,"ppm":board.ppm,"focus":board.focus,
		"show_ids":board.show_ids.button_pressed})

func click(p: Vector2, button: MouseButton = MOUSE_BUTTON_LEFT) -> void:
	driver.mouse(p,button,true)
	driver.mouse(p,button,false)

func run(owner) -> void:
	board = owner
	driver.board = board
	await board.generate("example",3)
	if not board.last_load_ok or board.recorder.writer == null:
		die(board.message.text)
		return
	remember()
	board.rope.sampled.connect(remember)
	var swapped: Dictionary = await driver.perform({"op":"swap","id":0})
	expect(swapped.ok and board.rope.swaps == 1,"player Swap")
	var moved: Dictionary = await driver.perform({"op":"drag","body":5,"delta":[0.8,0.25],"ticks":20})
	expect(moved.ok,"visible player drag and release")
	click(Vector2(416,48),MOUSE_BUTTON_RIGHT)
	expect(not board.rope.last_ok and board.rope.swaps == 1,"missed target recorded")
	click(Vector2(850,360),MOUSE_BUTTON_WHEEL_UP)
	board.show_ids.button_pressed = true
	await driver.tick(5)
	click(Vector2(850,360),MOUSE_BUTTON_MIDDLE)
	await driver.tick(3)
	var end_pose: PackedVector3Array = board.rope.positions()
	var count: int = live.size()
	var ui = board.theater
	click(board.library_button.get_global_rect().get_center())
	await driver.tick(2)
	if not expect(ui.visible and board.get_tree().paused and board.recorder.saved.size() == 1,"open recordings and seal live clip"):
		die(board.recorder.last_error)
		return
	var key: String = board.recorder.saved[0]
	if not expect(ui.select_recording(key),"select just-saved clip"):
		die(key)
		return
	var independent = Tape.new()
	if not independent.open(key):
		die(independent.error)
		return
	expect(independent.frame_count == count,"one frame per checked tick")
	for i in count:
		var actual: Dictionary = independent.read(i)
		if not expect(actual == live[i],"exact decoded state %d" % i): break
	expect(independent.meta.actions.size() == 3,"three player attempts")
	ui.set_playing(false)
	ui.seek(0)
	ui.step(-1)
	expect(ui.frame == 0,"clamped backward")
	click(ui._next.get_global_rect().get_center())
	expect(ui.frame == 1 and ui.sample == live[1],"single step")
	ui.seek(count-1)
	ui.step(1)
	expect(ui.frame == count-1 and ui.sample == live[-1],"last frame")
	click(ui._previous.get_global_rect().get_center())
	expect(ui.frame == count-2,"reverse step")
	ui.seek(0)
	for rate in [0.25,0.5,1.0,2.0,4.0]:
		ui.set_speed(rate)
		click(ui._play.get_global_rect().get_center())
		expect(ui.playing,"play button")
		var start: int = ui.frame
		await driver.tick(6)
		click(ui._play.get_global_rect().get_center())
		expect(not ui.playing,"pause button")
		expect(absf(float(ui.frame-start)-6.0*rate) <= 1.0,"playback rate %s" % rate)
	var paused: int = ui.frame
	await driver.tick(5)
	expect(ui.frame == paused and board.rope.positions() == end_pose,"freeze timeline and live physics")
	var rect: Rect2 = ui.timeline.get_global_rect()
	var a := rect.position + rect.size*Vector2(0.22,0.5)
	var b := rect.position + rect.size*Vector2(0.72,0.5)
	driver.mouse(a,MOUSE_BUTTON_LEFT,true)
	var motion := InputEventMouseMotion.new()
	motion.device = board.DRIVER_DEVICE
	motion.position = b
	motion.relative = b-a
	motion.button_mask = MOUSE_BUTTON_MASK_LEFT
	board.get_viewport().push_input(motion,true)
	driver.mouse(b,MOUSE_BUTTON_LEFT,false)
	await driver.tick(2)
	expect(ui.frame > count*0.6 and ui.frame < count*0.84 and ui.sample == live[ui.frame],"drag timeline to a recorded sample")
	print("PLAYER_CLIP ",key," exact_frames=",count," scrub=",ui.frame)
	await RenderingServer.frame_post_draw
	board.get_viewport().get_texture().get_image().save_png("res://.godot/recordings-view.png")
	var output: String = ui.export_current()
	expect(not output.is_empty(),"export from viewer")
	ui.hide_library()
	expect(not board.get_tree().paused and board.rope.positions() == end_pose,"restore live board without mutating bodies")
	board.rope.sampled.disconnect(remember)
	click(Vector2(850,360),MOUSE_BUTTON_WHEEL_UP)
	await driver.tick(4)
	click(board.save_button.get_global_rect().get_center())
	expect(board.recorder.saved.size() == 2 and board.recorder.saved[-1] != key,"save independent continuation")
	await board.reset()
	await driver.tick(7)
	board.editor.text = "[invalid]"
	await board.generate("import")
	expect(not board.last_load_ok and board.recorder.writer != null,"invalid import preserves recording")
	await driver.tick(1801)
	expect(board.recorder.writer == null and board.recorder.saved.size() == 3,"idle finalization")
	await board.generate("redraw",7,{"steps":4,"max_crossings":64})
	if not expect(board.last_load_ok and board.layout.moves.size() == 4,"player seeded redraw"):
		die(board.message.text)
		return
	await driver.tick(12)
	await board.generate("example",64)
	expect(board.last_load_ok and board.recorder.saved.size() == 4,"retry and switch auto-save")
	await driver.tick(5)
	var large_action: Dictionary = await driver.perform({"op":"swap","id":0})
	expect(large_action.ok,"large player Swap")
	board.open_library()
	if not expect(board.recorder.saved.size() == 5 and ui.list.item_count >= 5,"persistent multi-clip library"):
		die(board.recorder.last_error)
		return
	expect(ui.select_recording(board.recorder.saved[-1]) and ui.sample.points.size() == board.rope.bodies.size(),"open large clip")
	expect(ui.select_recording(key) and ui.sample == live[0],"seek between different chain lengths")
	var agent := OS.get_environment("KNOT_TEST_AGENT")
	if not agent.is_empty():
		expect(ui.select_recording(agent) and ui.tape.meta.source == "agent","native agent playback")
		ui.seek(ui.tape.frame_count-1)
		expect(ui.sample.swaps == 1,"recorded agent outcome")
		print("AGENT_VIEW frames=",ui.tape.frame_count," swaps=",ui.sample.swaps)
	ui.hide_library()
	expect(board.recorder.last_error.is_empty(),"recording IO")
	if failed:
		die("See checks above.")
		return
	print("RECORDER_RESULT ok")
	board.get_tree().quit(0)
