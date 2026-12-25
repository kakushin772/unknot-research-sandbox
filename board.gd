extends Node3D

const Rope = preload("res://rope.gd")
const Diagram = preload("res://projection.gd")
const CENTER := Vector2(830,360)
const PALE := Color("#e5f3f1")
const MUTED := Color("#a3bcc5")
const MINT := Color("#74ebc9")

const DRIVER_DEVICE := 8501
var automatic := false
var camera := Camera3D.new()
var rope
var python: String
var layout := {}
var editor := TextEdit.new()
var message := Label.new()
var stats := Label.new()
var redraw: Button
var retry: Button
var submit: Button
var examples: Array[Button] = []
var buttons: Array[Button] = []
var column := VBoxContainer.new()
var busy := false
var ppm := 22.0
var fit_scale := 22.0
var focus := Vector2.ZERO
var seed_edit := LineEdit.new()
var steps := SpinBox.new()
var maximum := SpinBox.new()
var family := OptionButton.new()
var show_ids := CheckBox.new()
var markers := Node2D.new()
var loading := false
var last_load_ok := false
var seed_rng := RandomNumberGenerator.new()

func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	if args.is_empty() or Engine.get_version_info().hex >> 8 != 0x0403 or not ClassDB.class_exists("JoltPinJoint3D"):
		printerr("Use Play Free Mode Sandbox.cmd with Godot 4.3 and Jolt.")
		get_tree().quit(2)
		return
	automatic = args.size() > 1
	python = args[0]
	seed_rng.randomize()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	add_child(camera)
	camera.make_current()
	var floor_body := StaticBody3D.new()
	var collider := CollisionShape3D.new()
	var slab := BoxShape3D.new()
	slab.size = Vector3(240,240,1)
	collider.shape = slab
	floor_body.add_child(collider)
	floor_body.position.z = -0.5
	add_child(floor_body)
	ui()
	if args.has("--walk-check") or args.has("--stress"):
		await get_tree().process_frame
		var survey = load("res://walk_check.gd").new()
		await survey.run(self,args.has("--stress"))
	elif args.has("--experiment") or args.has("--benchmark"):
		await get_tree().process_frame
		var driver = load("res://experiment.gd").new()
		await driver.run(self,args.has("--benchmark"))
	elif args.has("--check") or args.has("--check-window"):
		await get_tree().process_frame
		var suite = load("res://check.gd").new()
		await suite.run(self,args.has("--check-window"))
	else:
		await generate("example",5)

func style(bg: Color, radius := 8) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = bg
	box.set_corner_radius_all(radius)
	box.set_content_margin_all(9)
	return box

func label(title: String, pixels: int, color := PALE) -> Label:
	var item := Label.new()
	item.text = title
	item.add_theme_font_size_override("font_size",pixels)
	item.add_theme_color_override("font_color",color)
	column.add_child(item)
	return item

func button(parent: Container, title: String, handler: Callable, primary := false) -> Button:
	var b := Button.new()
	b.text = title
	b.custom_minimum_size.y = 40
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.focus_mode = Control.FOCUS_NONE
	var bg := MINT if primary else Color("#263f50")
	b.add_theme_stylebox_override("normal",style(bg))
	b.add_theme_stylebox_override("hover",style(bg.lightened(0.12)))
	b.add_theme_stylebox_override("pressed",style(bg.darkened(0.1)))
	b.add_theme_stylebox_override("disabled",style(Color("#20313e")))
	for state in ["font_color","font_pressed_color","font_hover_color"]:
		b.add_theme_color_override(state, Color("#102630") if primary else PALE)
	parent.add_child(b)
	b.pressed.connect(handler)
	buttons.append(b)
	return b

func ui() -> void:
	var overlay := CanvasLayer.new()
	add_child(overlay)
	var panel := PanelContainer.new()
	panel.size = Vector2(380,720)
	var box := style(Color("#132530"),0)
	box.set_content_margin_all(22)
	panel.add_theme_stylebox_override("panel",box)
	overlay.add_child(panel)
	column.add_theme_constant_override("separation",6)
	panel.add_child(column)
	label("K N O T   /   S A N D B O X",13,MINT)
	label("Free Mode",32)
	label("Planar diagram   /   examples by crossing count",14)
	editor.placeholder_text = "Paste PD[X[…], …] or JSON"
	editor.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	editor.custom_minimum_size.y = 80
	editor.add_theme_stylebox_override("normal",style(Color("#091a24")))
	editor.add_theme_font_size_override("font_size",15)
	column.add_child(editor)
	submit = button(column,"Import PD",func(): generate("import"),true)
	for sizes in [[3,5,10,13,17,24], [25,32,40,48,56,64]]:
		var row := HBoxContainer.new()
		column.add_child(row)
		for n in sizes:
			var item := button(row,str(n),generate.bind("example",n))
			item.custom_minimum_size.y = 34
			examples.append(item)
	column.add_child(HSeparator.new())
	var controls := HBoxContainer.new()
	column.add_child(controls)
	seed_edit.placeholder_text = "Seed (blank = random)"
	seed_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	seed_edit.max_length = 16
	controls.add_child(seed_edit)
	show_ids.text = "Row IDs"
	controls.add_child(show_ids)
	var settings := HBoxContainer.new()
	column.add_child(settings)
	for field in [steps,maximum,family]:
		field.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		settings.add_child(field)
	steps.min_value = 1
	steps.max_value = 32
	steps.value = 4
	steps.prefix = "Steps"
	steps.tooltip_text = "Exact number of accepted Reidemeister moves"
	maximum.min_value = 1
	maximum.max_value = 64
	maximum.value = 64
	maximum.prefix = "Max"
	maximum.tooltip_text = "Upper bound including the initial diagram"
	for name in ["Mixed","R1+","R1-","R2+","R2-","R3"]:
		family.add_item(name)
	family.tooltip_text = "Mixed weights, or restrict every step to one move family"
	overlay.add_child(markers)
	markers.draw.connect(draw_ids)
	redraw = button(column,"Same Knot, New Diagram",new_diagram)
	retry = button(column,"Retry",reset)
	column.add_child(HSeparator.new())
	label("Drag to move    /    Right click to swap\nWheel to zoom    /    Middle click to fit",15,MUTED)
	column.add_child(stats)
	stats.modulate = MINT
	column.add_child(message)
	message.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	message.add_theme_font_size_override("font_size",14)
	message.modulate = MUTED
	refresh("Choose an example or paste a diagram.")

func new_diagram() -> void:
	var raw := seed_edit.text.strip_edges()
	var value := seed_rng.randi() if raw.is_empty() else raw.to_int()
	if not raw.is_empty() and (not raw.is_valid_int() or raw.length() > 10 or value < 0 or value > 4294967295):
		refresh("Use an integer seed from 0 through 4294967295.")
		return
	var spec := {"steps":int(steps.value), "max_crossings":int(maximum.value)}
	if family.selected > 0:
		var weights := {}
		weights[family.get_item_text(family.selected)] = 1
		spec.weights = weights
	generate("redraw",value,spec)

func _process(_delta: float) -> void:
	markers.queue_redraw()

func draw_ids() -> void:
	if not show_ids.button_pressed or not is_instance_valid(rope): return
	for h in rope.hits:
		var p: Vector2 = CENTER + (h.xy-focus)*ppm
		if not Rect2(396,26,850,680).has_point(p): continue
		var tag := p + Vector2(14,-16)
		markers.draw_line(p,tag,MINT,1.5,true)
		markers.draw_circle(tag,11,Color("#091a24"))
		markers.draw_string(ThemeDB.fallback_font,tag+Vector2(-10,5),str(h.id),HORIZONTAL_ALIGNMENT_CENTER,20,13,MINT)

func refresh(text: String) -> void:
	message.text = text
	for b in buttons: b.disabled = busy
	retry.disabled = busy or layout.is_empty()
	redraw.disabled = retry.disabled
	seed_edit.editable = not busy
	steps.editable = not busy
	maximum.editable = not busy
	family.disabled = busy
	editor.editable = not busy
	if is_instance_valid(rope):
		stats.text = "%d rows   /   Swaps %d" % [layout.pd.size(),rope.swaps]
		if layout.seed != null: stats.text += "   /   Seed %d" % int(layout.seed)

func generate(action: String, value := 0, settings := {}) -> void:
	if busy or (is_instance_valid(rope) and rope.held >= 0): return
	last_load_ok = false
	busy = true
	editor.release_focus()
	refresh("Checking the diagram…")
	await get_tree().process_frame
	var path := "user://request-%d.txt" % OS.get_process_id()
	var f := FileAccess.open(path,FileAccess.WRITE)
	if not f:
		busy = false
		refresh("Unable to open local input.")
		return
	if action == "redraw":
		var spec: Dictionary = settings.duplicate(true)
		for k in ["steps","min_crossings","max_crossings","attempts"]:
			if spec.has(k): spec[k] = int(spec[k])
		f.store_string(JSON.stringify({"pd":layout.pd,"walk":spec,"row_ids":layout.row_ids,
			"next_id":layout.next_id},"",true,true))
	else:
		f.store_string(editor.text)
	f.close()
	var worker := ProjectSettings.globalize_path("res://router/worker.py")
	var output := []
	var code := OS.execute(python,["-E","-s","-B",worker,ProjectSettings.globalize_path(path),action,str(value)],output)
	DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	var result = JSON.parse_string(output[0]) if code == 0 and not output.is_empty() else null
	if not result is Dictionary or result.has("error"):
		busy = false
		refresh(result.error if result is Dictionary else "Check your Python environment.")
		return
	for table in [result.pd,result.anchors]:
		for row in table:
			for i in row.size(): row[i] = int(row[i])
	for i in result.row_ids.size(): result.row_ids[i] = int(result.row_ids[i])
	result.next_id = int(result.next_id)
	result.attempt = int(result.attempt)
	var note := "Imported. Drag the rope or select a crossing."
	if action == "redraw":
		note = "%d verified moves   /   " % result.moves.size() + " ".join(result.moves.slice(0,7))
		if result.moves.size() > 7: note += " …"
	await spawn_rope(result,note)

func reset() -> void:
	if not busy and not layout.is_empty() and rope.held < 0:
		busy = true
		await spawn_rope(layout,"Starting diagram restored.")

func spawn_rope(result: Dictionary, note: String) -> void:
	var old := layout
	var old_violations: int = rope.violations if is_instance_valid(rope) else 0
	var state: Dictionary = rope.snapshot() if is_instance_valid(rope) else {}
	last_load_ok = false
	loading = true
	refresh("Checking settled crossings…")
	var valid := install(result)
	if valid:
		for i in 90: await get_tree().physics_frame
		await get_tree().process_frame
		valid = rope.violations == 0 and Diagram.matches(layout.pd,rope.hits,rope.bodies.size(),layout.row_ids)
	if not valid:
		printerr("Signed check failed rows=",layout.pd.size()," projected=",rope.hits.size()," guard=",rope.violations," ",rope.reason)
		if old.is_empty():
			rope.free()
			layout = {}
		else:
			install(old)
			rope.restore(state)
			rope.violations = old_violations
		note = "Layout failed the signed physics check. Try a different diagram."
	else:
		editor.text = JSON.stringify(layout.pd)
		last_load_ok = true
	loading = false
	busy = false
	refresh(note)

func install(result: Dictionary) -> bool:
	layout = result
	if is_instance_valid(rope): rope.free()
	rope = Rope.new()
	add_child(rope)
	var ok: bool = rope.build(layout.points,layout.anchors,layout.row_ids,layout.next_id)
	rope.finished.connect(on_finished)
	var extent := Vector2(12,10)
	for v in layout.points:
		extent.x = maxf(extent.x,absf(v[0]))
		extent.y = maxf(extent.y,absf(v[2]))
	fit_scale = minf(399.0/(extent.x+2),320.0/(extent.y+2))
	set_view(fit_scale, CENTER)
	return ok

func set_view(scale_factor: float, cursor: Vector2) -> void:
	var next := clampf(scale_factor,fit_scale,fit_scale*6.0)
	focus += (cursor-CENTER)*(1.0/ppm - 1.0/next)
	if next <= fit_scale: focus = Vector2.ZERO
	ppm = next
	camera.size = 720.0/ppm
	camera.position = Vector3(focus.x+(640.0-CENTER.x)/ppm,-focus.y,40)

func on_finished(_ok: bool, detail: String) -> void:
	if loading: return
	busy = false
	refresh(detail)

func release_drag() -> void:
	if is_instance_valid(rope) and rope.held >= 0:
		busy = true
		refresh("Settling…")
		rope.release()

func pick(pos: Vector2) -> int:
	var start := camera.project_ray_origin(pos)
	var ray := PhysicsRayQueryParameters3D.create(start,start+Vector3(0,0,-80))
	var hit := get_world_3d().direct_space_state.intersect_ray(ray)
	return rope.bodies.find(hit.get("collider"))

func _unhandled_input(event: InputEvent) -> void:
	if busy or not is_instance_valid(rope) or not event is InputEventMouse: return
	var pos: Vector2 = event.position
	if event is InputEventMouseMotion:
		if rope.held >= 0:
			rope.target = focus + (pos.clamp(Vector2(394,18),Vector2(1262,702))-CENTER)/ppm
		return
	if not event is InputEventMouseButton or not event.pressed: return
	if rope.held >= 0: return
	if event.button_index == MOUSE_BUTTON_WHEEL_UP:
		set_view(ppm*1.3,pos)
	elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
		set_view(ppm/1.3,pos)
	elif event.button_index == MOUSE_BUTTON_MIDDLE:
		set_view(fit_scale,CENTER)
	elif event.button_index == MOUSE_BUTTON_RIGHT:
		busy = true
		refresh("Checking swap…")
		rope.try_swap(focus+(pos-CENTER)/ppm,maxf(0.8,16.0/ppm))
	elif event.button_index == MOUSE_BUTTON_LEFT:
		var index := pick(pos)
		if index >= 0:
			rope.grab(index,focus+(pos-CENTER)/ppm)

func _input(event: InputEvent) -> void:
	if automatic and event.device != DRIVER_DEVICE:
		get_viewport().set_input_as_handled()
		return
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and not event.pressed:
		release_drag()

func _notification(what: int) -> void:
	if not automatic and what == NOTIFICATION_WM_WINDOW_FOCUS_OUT and is_instance_valid(rope):
		release_drag()
