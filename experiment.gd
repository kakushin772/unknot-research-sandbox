extends RefCounted

# Actions go through the same viewport picking, button and solver paths as
# mouse input. The launcher has already checked the bounded protocol.
var board
var healthy := true

func tick(count: int) -> void:
	for i in count: await board.get_tree().process_frame

func mouse(p: Vector2, button: MouseButton, down: bool) -> void:
	var event := InputEventMouseButton.new()
	event.device = board.DRIVER_DEVICE
	event.button_index = button
	event.pressed = down
	event.position = p
	board.get_viewport().push_input(event,true)

func observe() -> Dictionary:
	var rope = board.rope
	var bodies := []
	var crossings := []
	var grabbable := []
	var targets := []
	for b in rope.bodies:
		var point: Vector2 = board.camera.unproject_position(b.position)
		if Rect2(394,18,868,684).has_point(point) and board.pick(point) == bodies.size():
			grabbable.append(bodies.size())
		var v: Vector3 = b.position
		bodies.append([v.x,-v.y,v.z])
	for h in rope.hits:
		if Rect2(380,0,900,720).has_point(board.CENTER + h.xy*board.ppm):
			targets.append(h.id)
		crossings.append({"id":h.id,"a":h.a,"b":h.b,"turn":h.turn,"gap":h.gap})
	return {"bodies":bodies,"crossings":crossings,"swaps":rope.swaps,
		"clear_ticks":rope.clear_ticks,"guard_rejections":rope.violations,
		"pixels_per_unit":board.ppm,
		"available":{"drag":grabbable,"swap":targets,"wait":true}}

func perform(action: Dictionary) -> Dictionary:
	var rope = board.rope
	if action.op == "wait":
		var before: int = rope.violations
		await tick(int(action.ticks))
		healthy = before == rope.violations
		return {"ok":healthy,"reason":"Waited." if healthy else rope.reason}
	if action.op == "swap":
		var found := false
		for h in rope.hits:
			if h.id != int(action.id): continue
			var point: Vector2 = board.CENTER + h.xy*board.ppm
			if not Rect2(380,0,900,720).has_point(point): break
			found = true
			rope.last_ok = false
			rope.reason = "Missed crossing."
			mouse(point,MOUSE_BUTTON_RIGHT,true)
			mouse(point,MOUSE_BUTTON_RIGHT,false)
			break
		if not found: return {"ok":false,"reason":"No visible crossing with that ID."}
	elif action.op == "drag":
		var index := int(action.body)
		if index >= rope.bodies.size(): return {"ok":false,"reason":"Unknown body."}
		var p: Vector2 = board.camera.unproject_position(rope.bodies[index].position)
		var offset: Vector2 = Vector2(action.delta[0],action.delta[1])*float(board.ppm)
		var inside := Rect2(394,18,868,684)
		if not inside.has_point(p) or not inside.has_point(p+offset):
			return {"ok":false,"reason":"Drag outside play area."}
		mouse(p,MOUSE_BUTTON_LEFT,true)
		if rope.held != index:
			if rope.held >= 0: rope.finish(false,"Occluded body.")
			mouse(p,MOUSE_BUTTON_LEFT,false)
			return {"ok":false,"reason":"Body hidden or missed."}
		for i in int(action.ticks):
			var move := InputEventMouseMotion.new()
			move.device = board.DRIVER_DEVICE
			move.position = p + offset*((i+1.0)/action.ticks)
			move.button_mask = MOUSE_BUTTON_MASK_LEFT
			board.get_viewport().push_input(move,true)
			await tick(1)
			if rope.held < 0: break
		mouse(p+offset,MOUSE_BUTTON_LEFT,false)
	for i in 100:
		if not board.busy: return {"ok":rope.last_ok,"reason":rope.reason}
		await tick(1)
	healthy = false
	return {"ok":false,"reason":"Action timed out."}

func fail(detail: String) -> void:
	printerr("EXPERIMENT FAILED ",detail)
	board.get_tree().quit(1)

func run(owner, benchmark: bool) -> void:
	board = owner
	if benchmark:
		await measure()
		return
	var cfg: Dictionary = JSON.parse_string(Marshalls.base64_to_utf8(OS.get_environment("FREE_MODE_CONFIG")))
	if cfg.has("example"):
		await board.generate("example",int(cfg.example))
	else:
		board.editor.text = cfg.pd
		await board.generate("import")
	if not board.last_load_ok:
		fail(board.message.text)
		return
	var source: Array = board.layout.pd
	if cfg.redraw:
		await board.generate("redraw",int(cfg.seed),cfg.walk)
		if not board.last_load_ok:
			fail(board.message.text)
			return
	if not board.recorder.begin(true,cfg):
		fail(board.recorder.last_error)
		return
	var report := {"physics_profile":board.physics_profile,"engine":Engine.get_version_info().string,"physics":PhysicsServer3D.get_class(),
		"hz":Engine.physics_ticks_per_second,"source_pd":source,"pd":board.layout.pd,
		"anchors":board.layout.anchors,"moves":board.layout.moves,"attempt":board.layout.attempt,
		"row_ids":board.layout.row_ids,"next_id":board.layout.next_id,
		"certificate":board.layout.certificate,"initial":observe(),"steps":[]}
	var timer := Time.get_ticks_usec()
	var start := Engine.get_physics_frames()
	for request in cfg.actions:
		var frame := Engine.get_physics_frames()
		board.recorder.note({"kind":"request","action":request})
		var result := await perform(request)
		if not healthy:
			fail(result.reason)
			return
		if result.ok and cfg.rest > 0:
			var before: int = board.rope.violations
			await tick(int(cfg.rest))
			if before != board.rope.violations:
				fail("Guard rejected motion during rest.")
				return
		result.ticks = Engine.get_physics_frames()-frame
		board.recorder.result(request.op,result.ok,result.reason,false,request)
		result.state = observe()
		report.steps.append(result)
	var ticks := Engine.get_physics_frames()-start
	report.metrics = {"steps":report.steps.size(),"swaps":board.rope.swaps,
		"completed":board.rope.completed(),"ticks":ticks,
		"simulation_s":float(ticks)/report.hz,"wall_ms":(Time.get_ticks_usec()-timer)/1000.0}
	if not board.recorder.finish("experiment"):
		fail(board.recorder.last_error)
		return
	report.recording_ids = board.recorder.saved
	var file := FileAccess.open("res://.godot/native.json",FileAccess.WRITE)
	if not file:
		fail("Cannot write native trace.")
		return
	file.store_string(JSON.stringify(report,"",true,true))
	file.close()
	print("EXPERIMENT_RESULT ",JSON.stringify(report.metrics))
	board.get_tree().quit(0)

func measure() -> void:
	print("DISPLAY gpu=",RenderingServer.get_video_adapter_name()," vsync=",DisplayServer.window_get_vsync_mode())
	var paired := OS.get_environment("KNOT_PAIRED") == "1"
	var examples := [3,5,10,13] if paired else [3,5,10,13,17,24,32,48,56,63,64]
	for n in examples:
		await board.generate("example",n)
		if not board.last_load_ok:
			fail(board.message.text)
			return
		await tick(20)
		for active in [false,true]:
			var rope = board.rope
			var edge: RigidBody3D = rope.bodies[0]
			for b in rope.bodies:
				if b.position.x > edge.position.x: edge = b
			var p: Vector2 = board.camera.unproject_position(edge.position)
			var anchor := edge.position
			var peak := 0.0
			if active:
				mouse(p,MOUSE_BUTTON_LEFT,true)
				if rope.held < 0:
					fail("Benchmark could not pick a strand.")
					return
			var amplitude: float = 2.0*board.ppm if paired or board.gameplay else 18.0
			var frames := 0
			var start := Time.get_ticks_usec()
			var last := start
			var first_tick := Engine.get_physics_frames()
			var durations := PackedInt64Array()
			while last-start < 3000000:
				if active:
					var move := InputEventMouseMotion.new()
					move.device = board.DRIVER_DEVICE
					move.button_mask = MOUSE_BUTTON_MASK_LEFT
					move.position = p+Vector2(0,amplitude*sin(TAU*(last-start)/1500000.0))
					board.get_viewport().push_input(move,true)
				await tick(1)
				var now := Time.get_ticks_usec()
				durations.append(now-last)
				last = now
				frames += 1
				peak = maxf(peak,anchor.distance_to(edge.position))
			durations.sort()
			var hz := (Engine.get_physics_frames()-first_tick)*1000000.0/(last-start)
			print("LIVE n=%d active=%s frames=%d fps=%.1f p95_ms=%.2f peak=%.3f rejections=%d physics_hz=%.1f" % [
				n,str(active),frames,frames*1000000.0/(last-start),durations[ceili(frames*0.95)-1]/1000.0,peak,rope.violations,hz])
			if active:
				mouse(p,MOUSE_BUTTON_LEFT,false)
				for i in 180:
					if not board.busy: break
					await board.get_tree().physics_frame
				if board.busy or not rope.last_ok or peak < 0.2:
					fail("Benchmark drag failed to move or settle. " + rope.reason)
					return
			if rope.violations > 0:
				fail("Guard rejected benchmark motion.")
				return
	print("BENCHMARK_RESULT ok")
	board.get_tree().quit(0)
