extends CanvasLayer

# Playback reads snapshots only. The live rope stays in its paused Jolt world.
signal closed

const Tape = preload("res://tape.gd")
const MINT := Color("#74ebc9")
const PALE := Color("#e5f3f1")
const MUTED := Color("#a3bcc5")
const INK := Color("#091a24")
const RATES := [0.25, 0.5, 1.0, 2.0, 4.0]

var board
var tape = Tape.new()
var frame := 0
var playing := false
var sample := {}
var speed := 1.0
var timeline := HSlider.new()
var list := ItemList.new()

var _mesh := MultiMesh.new()
var _view := MultiMeshInstance3D.new()
var _markers := Node2D.new()
var _was_paused := false
var _live_visible := false
var _ids_visible := false
var _camera_size := 0.0
var _camera_pose := Transform3D.IDENTITY
var _fraction := 0.0
var _hz := 60
var _override_ids := false
var _event_frames := PackedInt32Array()
var _events := {}

var _library: Label
var _info: Label
var _action: Label
var _counts: Label
var _event: Label
var _time: Label
var _frame_number: Label
var _notice: Label
var _ids := CheckBox.new()
var _play: Button
var _previous: Button
var _next: Button
var _slower: Button
var _faster: Button
var _rate: Label
var _prior_event: Button
var _next_event: Button
var _export: Button


func setup(board_node) -> void:
	board = board_node
	process_mode = Node.PROCESS_MODE_ALWAYS
	layer = 10
	hide()
	_mesh.transform_format = MultiMesh.TRANSFORM_3D
	_view.multimesh = _mesh
	_view.hide()
	add_child(_view)
	add_child(_markers)
	_markers.draw.connect(_draw_ids)
	_build_panel()


func _text(parent: Container, value: String, pixels: int, color := PALE) -> Label:
	var label := Label.new()
	label.text = value
	label.clip_text = true
	label.mouse_filter = Control.MOUSE_FILTER_PASS
	label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label.add_theme_font_size_override("font_size", pixels)
	label.add_theme_color_override("font_color", color)
	parent.add_child(label)
	return label


func _row(parent: Container) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	parent.add_child(row)
	return row


func _button(parent: Container, caption: String, hint: String, callback: Callable, primary := false) -> Button:
	var button := Button.new()
	button.text = caption
	button.tooltip_text = hint
	button.focus_mode = Control.FOCUS_NONE
	button.custom_minimum_size.y = 34
	button.add_theme_font_size_override("font_size", 14)
	var base := MINT if primary else Color("#263f50")
	for state in ["normal", "hover", "pressed", "disabled"]:
		var color := base
		if state == "hover": color = base.lightened(0.12)
		if state == "pressed": color = base.darkened(0.12)
		if state == "disabled": color = Color("#20313e")
		var box: StyleBoxFlat = board.style(color, 6)
		box.set_content_margin_all(6)
		button.add_theme_stylebox_override(state, box)
	for key in ["font_color", "font_pressed_color", "font_hover_color"]:
		button.add_theme_color_override(key, INK if primary else PALE)
	button.pressed.connect(callback)
	parent.add_child(button)
	return button


func _build_panel() -> void:
	var panel := PanelContainer.new()
	panel.size = Vector2(380, 720)
	var box: StyleBoxFlat = board.style(Color("#132530"), 0)
	box.set_content_margin_all(20)
	panel.add_theme_stylebox_override("panel", box)
	add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 8)
	panel.add_child(column)
	var header := _row(column)
	_text(header, "Recordings", 27)
	_button(header, "Back to game", "Resume the live board (Esc)", hide_library)
	_library = _text(column, "", 13, MINT)
	list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	list.custom_minimum_size.y = 110
	list.add_theme_stylebox_override("panel", board.style(INK))
	list.add_theme_constant_override("v_separation", 11)
	list.add_theme_font_size_override("font_size", 14)
	list.add_theme_color_override("font_color", PALE)
	list.add_theme_color_override("font_selected_color", MINT)
	list.item_selected.connect(_choose)
	list.item_activated.connect(_activate)
	column.add_child(list)
	_info = _text(column, "", 13, MUTED)
	column.add_child(HSeparator.new())
	var status := _row(column)
	_action = _text(status, "", 19, MINT)
	_ids.text = "Row IDs"
	_ids.focus_mode = Control.FOCUS_NONE
	_ids.tooltip_text = "Toggle crossing labels (I)"
	_ids.toggled.connect(_toggle_ids)
	status.add_child(_ids)
	_counts = _text(column, "", 14)
	var events := _row(column)
	_event = _text(events, "", 14, MUTED)
	_prior_event = _button(events, "Prev", "Previous event (Page Up)", _jump.bind(-1))
	_next_event = _button(events, "Next", "Next event (Page Down)", _jump.bind(1))
	var clock := _row(column)
	_time = _text(clock, "", 14)
	_frame_number = _text(clock, "", 14, MUTED)
	_frame_number.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	timeline.step = 1.0
	timeline.custom_minimum_size.y = 24
	timeline.focus_mode = Control.FOCUS_NONE
	timeline.drag_started.connect(set_playing.bind(false))
	timeline.value_changed.connect(func(value: float): seek(int(value)))
	column.add_child(timeline)
	var transport := _row(column)
	_previous = _button(transport, "−1 frame", "Step back (Left)", step.bind(-1))
	_play = _button(transport, "Play", "Play or pause (Space)", _toggle_play, true)
	_play.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_next = _button(transport, "+1 frame", "Step forward (Right)", step.bind(1))
	var tools := _row(column)
	_slower = _button(tools, "−", "Slower (−)", _change_rate.bind(-1))
	_rate = _text(tools, "1×", 16)
	_rate.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_faster = _button(tools, "+", "Faster (+)", _change_rate.bind(1))
	_slower.custom_minimum_size.x = 38
	_faster.custom_minimum_size.x = 38
	_export = _button(tools, "Export data", "Export this recording locally (E)", export_current)
	_export.custom_minimum_size.x = 142
	_notice = _text(column, "", 13, MUTED)
	_notice.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_notice.custom_minimum_size.y = 40
	_notice.max_lines_visible = 2


func _mode_name(meta: Dictionary) -> String:
	var preset = meta.get("physics_profile")
	if preset is Dictionary:
		var tag := str(preset.get("mode","?")).capitalize()
		if meta.get("runtime",{}).get("source_sha256") == "248a12de65ad635bbb41fe35f27378a55d10185a5c9e95f91273f34355e5e1bd":
			return tag + (" R6*" if preset.get("custom",false) else " R6")
		if preset.get("mode") == "gameplay": tag = "Guarded" if preset.get("parameters",{}).get("guard_rollback",0) else "Stable"
		return tag + (" Custom" if preset.get("custom",false) else "")
	if meta.get("runtime",{}) is Dictionary and meta.get("runtime",{}).get("source_sha256") == "f8543e88f259f850d532ed792790361c0dfd090875df7086fd8f0714b3a246da":
		return "Research R5"
	return "Unknown"

func show_library(key: String = "") -> void:
	if not visible:
		_was_paused = get_tree().paused
		_camera_pose = board.camera.transform
		_camera_size = board.camera.size
		_ids_visible = board.markers.visible
		_live_visible = is_instance_valid(board.rope) and board.rope.visible
		if is_instance_valid(board.rope):
			board.rope.hide()
			# Share the existing capsule resource, never the physics bodies.
			_mesh.mesh = board.rope.mesh.mesh
		if _mesh.mesh == null:
			# A saved session is still viewable when the initial PD failed to load.
			var tube := CapsuleMesh.new()
			tube.radius = 0.52
			tube.height = 2.06
			tube.radial_segments = 16
			tube.rings = 6
			var material := ShaderMaterial.new()
			material.shader = preload("res://cord.gdshader")
			tube.material = material
			_mesh.mesh = tube
		board.markers.hide()
		get_viewport().gui_release_focus()
		get_tree().paused = true
		show()
	_clear()
	list.clear()
	for meta in tape.catalog():
		var utc := str(meta.created_utc).replace("T", " ").left(19)
		var source := str(meta.source).capitalize()
		var duration := _clock(int(meta.frame_count)-1, int(meta.hz))
		var i := list.add_item("%s  %s  %s  %s" % [utc.substr(11), source, _mode_name(meta), duration])
		list.set_item_metadata(i, str(meta.id))
		list.set_item_tooltip(i, "%s UTC   /   %s" % [utc, meta.id] + "\n" + str(meta.get("physics_profile",{}).get("sha256","R5")))
	_library.text = "LOCAL LIBRARY    /    %d    ·    UTC" % list.item_count
	if not key.is_empty():
		select_recording(key)
	elif list.item_count:
		_choose(0)
	else:
		_action.text = "No recordings yet"
		_message("Return to the game and record a session to review it here.")


func hide_library() -> void:
	if not visible: return
	_clear()
	hide()
	board.camera.transform = _camera_pose
	board.camera.size = _camera_size
	board.markers.visible = _ids_visible
	if is_instance_valid(board.rope): board.rope.visible = _live_visible
	get_tree().paused = _was_paused
	closed.emit()


func _clear() -> void:
	playing = false
	frame = 0
	_fraction = 0.0
	sample = {}
	_override_ids = false
	_ids.set_pressed_no_signal(false)
	_event_frames.clear()
	_events.clear()
	_view.hide()
	_markers.queue_redraw()
	tape.close()
	timeline.set_value_no_signal(0)
	for label in [_info, _counts, _event, _time, _frame_number, _notice]:
		label.text = ""
		label.tooltip_text = ""
	_action.text = "Select a recording"
	_controls()


func _choose(i: int) -> void:
	select_recording(str(list.get_item_metadata(i)))


func _activate(i: int) -> void:
	if str(list.get_item_metadata(i)) != tape.id: _choose(i)
	set_playing(true)


func select_recording(key: String) -> bool:
	if not visible: return false
	_clear()
	list.deselect_all()
	for i in list.item_count:
		if str(list.get_item_metadata(i)) == key:
			list.select(i)
			list.ensure_current_is_visible()
			break
	if not tape.open(key):
		_message(tape.error, true)
		return false
	_hz = int(tape.meta.hz)
	timeline.max_value = maxi(1, tape.frame_count - 1)
	# Keep navigation useful even when every pointer move was recorded.
	for event in tape.events:
		if event.kind == "release_delta": continue
		if event.kind == "input" and event.get("op") in ["motion", "move"]: continue
		var at := int(event.frame)
		if at >= tape.frame_count: continue
		if not _events.has(at): _event_frames.append(at)
		if event.kind == "result" or _events.get(at, {}).get("kind") != "result": _events[at] = event
	_event_frames.sort()
	var seed_text := "—"
	var seed_value = tape.meta.get("seed")
	if seed_value is int or seed_value is float:
		if seed_value >= 0 and seed_value < 4294967296 and int(seed_value) == seed_value:
			seed_text = str(int(seed_value))
	var rows := "— rows"
	if tape.meta.get("pd") is Array: rows = _quantity(tape.meta.pd.size(), "row")
	_info.text = "%s  ·  %s  ·  %d Hz  ·  Seed %s" % [
		rows, _quantity(int(tape.meta.body_count), "body", "bodies"), _hz, seed_text]
	_info.tooltip_text = _mode_name(tape.meta) + " / " + key
	if tape.meta.get("moves") is Array:
		var moves := PackedStringArray()
		for move in tape.meta.moves:
			if move is String: moves.append(move.left(12))
			if moves.size() == 32: break
		if not moves.is_empty(): _info.tooltip_text += "\n" + " ".join(moves)
	_message("Space   Play / pause      ← →   Step one frame\nShift + ← →   Skip one second      Esc   Return")
	return _present(0)


func _message(text: String, failed := false) -> void:
	_notice.text = text
	_notice.tooltip_text = text
	_notice.add_theme_color_override("font_color", Color("#ffb69d") if failed else MUTED)


func _quantity(count: int, unit: String, plural := "") -> String:
	if plural.is_empty(): plural = unit + "s"
	return "%d %s" % [count, unit if count == 1 else plural]


func _clock(index: int, hz: int) -> String:
	var cs := int(maxi(0, index) * 100.0 / maxi(1, hz))
	return "%02d:%02d.%02d" % [int(cs/6000.0), int(cs/100.0)%60, cs%100]


func _controls() -> void:
	var active := not sample.is_empty()
	var last: int = tape.frame_count - 1 if active else 0
	_play.disabled = last <= 0
	_play.text = "Pause" if playing else ("Replay" if active and frame == last else "Play")
	_previous.disabled = frame <= 0
	_next.disabled = frame >= last
	timeline.editable = last > 0
	timeline.set_value_no_signal(frame)
	_slower.disabled = not active or speed <= RATES.front()
	_faster.disabled = not active or speed >= RATES.back()
	_export.disabled = not active
	_ids.disabled = not active
	_prior_event.disabled = _event_frames.is_empty() or frame <= _event_frames[0]
	_next_event.disabled = _event_frames.is_empty() or frame >= _event_frames[-1]


func _present(i: int) -> bool:
	var data: Dictionary = tape.read(i)
	if data.is_empty():
		var reason: String = tape.error
		_clear()
		_message(reason, true)
		return false
	sample = data
	frame = i
	var points: PackedVector3Array = sample.points
	if _mesh.instance_count != points.size(): _mesh.instance_count = points.size()
	if DisplayServer.get_name() != "headless":
		for j in points.size():
			var a := points[j]
			var b := points[(j+1)%points.size()]
			if a == b:
				_clear()
				_message("Collapsed link at frame %d." % i, true)
				return false
			var basis := Basis(Quaternion(Vector3.UP, (b-a).normalized()))
			basis.y *= (a.distance_to(b)+1.04)/2.06
			_mesh.set_instance_transform(j, Transform3D(basis,(a+b)*0.5))
	_view.show()
	board.camera.size = 720.0 / sample.ppm
	board.camera.position = Vector3(sample.focus.x + (640.0-board.CENTER.x)/sample.ppm, -sample.focus.y, 40)
	if not _override_ids: _ids.set_pressed_no_signal(sample.show_ids)
	_markers.queue_redraw()
	_time.text = "%s / %s" % [_clock(frame, _hz), _clock(tape.frame_count-1, _hz)]
	_frame_number.text = "F %d / %d" % [frame, tape.frame_count-1]
	_action.text = "Playing" if playing else "Paused"
	if sample.swapping: _action.text += "   /   Swap"
	elif sample.held >= 0: _action.text += "   /   Drag %d" % sample.held
	elif sample.clear_ticks >= int(tape.meta.get("physics_profile",{}).get("parameters",{}).get("clear_ticks",30)): _action.text += "   /   Clear"
	_counts.text = "%s    ·    %s    ·    %d guard stops" % [
		_quantity(sample.hits.size(), "crossing"), _quantity(sample.swaps, "swap"), sample.guard_rejections]
	var index := _event_frames.bsearch(frame, false)-1
	_event.text = "No prior event"
	_event.tooltip_text = ""
	if index >= 0:
		var at := _event_frames[index]
		var event: Dictionary = _events[at]
		var op := str(event.get("op", event.kind)).left(32).capitalize()
		if event.kind == "result" and event.get("ok") is bool:
			op += " accepted" if event.ok else " rejected"
		_event.text = "F %d   %s" % [at, op]
		_event.tooltip_text = str(event.get("reason", _event.text)).left(240)
	_controls()
	return true


func _toggle_ids(_on: bool) -> void:
	_override_ids = true
	_markers.queue_redraw()


func _draw_ids() -> void:
	if not visible or sample.is_empty() or not _ids.button_pressed: return
	for hit in sample.hits:
		var p: Vector2 = board.CENTER + (hit.xy-sample.focus)*sample.ppm
		if not Rect2(396,26,850,680).has_point(p): continue
		var tag := p + Vector2(14,-16)
		_markers.draw_line(p,tag,MINT,1.5,true)
		_markers.draw_circle(tag,11,INK)
		_markers.draw_string(ThemeDB.fallback_font,tag+Vector2(-10,5),str(hit.id),HORIZONTAL_ALIGNMENT_CENTER,20,13,MINT)


func seek(i: int) -> void:
	if sample.is_empty(): return
	playing = false
	_fraction = 0.0
	_present(clampi(i, 0, tape.frame_count-1))


func step(amount: int) -> void:
	seek(frame + amount)


func _jump(direction: int) -> void:
	var index := _event_frames.bsearch(frame, direction < 0)
	if direction < 0: index -= 1
	if index >= 0 and index < _event_frames.size(): seek(_event_frames[index])


func set_speed(rate: float) -> void:
	if not is_finite(rate): return
	speed = clampf(rate, RATES.front(), RATES.back())
	_rate.text = String.num(speed, 2) + "×"
	_controls()


func _change_rate(direction: int) -> void:
	for value in RATES:
		if direction > 0 and value > speed:
			set_speed(value)
			return
	for i in range(RATES.size()-1, -1, -1):
		if direction < 0 and RATES[i] < speed:
			set_speed(RATES[i])
			return


func _toggle_play() -> void:
	set_playing(not playing)


func set_playing(on: bool) -> void:
	if sample.is_empty() or tape.frame_count < 2: return
	playing = on
	_fraction = 0.0
	_present(0 if on and frame == tape.frame_count-1 else frame)


func _process(delta: float) -> void:
	if not visible or not playing: return
	_fraction += delta * _hz * speed
	var amount := int(_fraction)
	if amount < 1: return
	_fraction -= amount
	var target := mini(frame + amount, tape.frame_count-1)
	if target == tape.frame_count-1: playing = false
	_present(target)


func export_current() -> String:
	if sample.is_empty(): return ""
	set_playing(false)
	var script := ProjectSettings.globalize_path("res://recording.py")
	var output := []
	var status := OS.execute(board.python, ["-I","-B",script,"--export",tape.id], output, true)
	var response := "\n".join(output).strip_edges()

	if status != 0 or response.is_empty():
		_message(response if not response.is_empty() else "Could not export this recording.", true)
		return ""
	_message("Saved to " + ProjectSettings.localize_path(response))
	_notice.tooltip_text = response
	return response


func _input(event: InputEvent) -> void:
	if not visible: return
	if board.automatic and event.device != board.DRIVER_DEVICE:
		get_viewport().set_input_as_handled()
		return
	if not event is InputEventKey or not event.pressed: return
	if event.alt_pressed or event.ctrl_pressed or event.meta_pressed: return
	if event.echo and event.keycode not in [KEY_LEFT,KEY_RIGHT,KEY_UP,KEY_DOWN]: return
	match event.keycode:
		KEY_ESCAPE: hide_library()
		KEY_SPACE: _toggle_play()
		KEY_LEFT, KEY_RIGHT:
			step((-1 if event.keycode == KEY_LEFT else 1) * (_hz if event.shift_pressed else 1))
		KEY_UP, KEY_DOWN:
			if list.item_count:
				var indices := list.get_selected_items()
				var index := 0 if indices.is_empty() else indices[0]
				_choose(clampi(index+(-1 if event.keycode == KEY_UP else 1),0,list.item_count-1))
		KEY_HOME: seek(0)
		KEY_END: seek(tape.frame_count-1)
		KEY_PAGEUP: _jump(-1)
		KEY_PAGEDOWN: _jump(1)
		KEY_MINUS: _change_rate(-1)
		KEY_PLUS, KEY_EQUAL: _change_rate(1)
		KEY_I:
			if not sample.is_empty(): _ids.button_pressed = not _ids.button_pressed
		KEY_E: export_current()
		_: return
	get_viewport().set_input_as_handled()
