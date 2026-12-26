extends CanvasLayer

# Work only on a draft. The board owns the recording and the solver restart.
signal closed

const MINT := Color("#74ebc9")
const PALE := Color("#e5f3f1")
const MUTED := Color("#a3bcc5")
const INK := Color("#091a24")
const GOLD := Color("#ffd686")
const ERROR_COLOR := Color("#ffada9")

var board
var fields := {}
var config_name := LineEdit.new()
var notice: Label
var rollback: CheckButton

var _mode: String
var _schema: Dictionary
var _defaults: Dictionary
var _draft := {}
var _typing := {}
var _tabs := {}
var _pages := {}
var _labels := {}
var _draft_label: Label
var _hint: Label
var _scroll := ScrollContainer.new()
var _was_paused := false


func setup(board_node) -> void:
	board = board_node
	process_mode = Node.PROCESS_MODE_ALWAYS
	layer = 11
	hide()
	_mode = board.physics_profile.mode
	_schema = JSON.parse_string(FileAccess.get_file_as_string("res://physics_schema.json"))[_mode]
	_defaults = JSON.parse_string(FileAccess.get_file_as_string("res://profiles.json"))[_mode]
	_build()


func open_panel() -> void:
	if visible or (board.theater and board.theater.visible): return
	_was_paused = get_tree().paused
	get_viewport().gui_release_focus()
	get_tree().paused = true
	show()
	_fill(board.physics_profile.parameters)
	_select_group("Rope")
	_message("Edit a draft or load a saved configuration. The live board is paused.")


func hide_panel() -> void:
	if not visible: return
	get_viewport().gui_release_focus()
	hide()
	get_tree().paused = _was_paused
	closed.emit()


func _input(event: InputEvent) -> void:
	if board.restart_prompt and board.restart_prompt.visible: return
	if visible and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE:
		get_viewport().set_input_as_handled()
		hide_panel()


func _text(parent: Container, caption: String, pixels := 15, tint := PALE, width := 0) -> Label:
	var label := Label.new()
	label.text = caption
	label.clip_text = true
	label.custom_minimum_size.x = width
	if width == 0: label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label.add_theme_font_size_override("font_size", pixels)
	label.add_theme_color_override("font_color", tint)
	parent.add_child(label)
	return label


func _row(parent: Container) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	parent.add_child(row)
	return row


func _button(parent: Container, caption: String, hint: String, callback: Callable, primary := false) -> Button:
	var button := Button.new()
	button.text = caption
	button.tooltip_text = hint
	button.custom_minimum_size.y = 34
	button.add_theme_font_size_override("font_size", 15)
	var base := MINT if primary else Color("#263f50")
	for state in ["normal", "hover", "pressed"]:
		var color := base
		if state == "hover": color = base.lightened(0.12)
		if state == "pressed": color = base.darkened(0.12) if primary else Color("#285a5d")
		var box: StyleBoxFlat = board.style(color, 6)
		box.set_content_margin_all(6)
		button.add_theme_stylebox_override(state, box)
	for key in ["font_color", "font_pressed_color", "font_hover_color", "font_focus_color"]:
		button.add_theme_color_override(key, INK if primary else PALE)
	button.pressed.connect(callback)
	parent.add_child(button)
	return button


func _build() -> void:
	var shade := ColorRect.new()
	shade.color = Color("#030e17c9")
	shade.size = Vector2(1280, 720)
	add_child(shade)
	var panel := PanelContainer.new()
	panel.position = Vector2(88, 18)
	panel.size = Vector2(1104, 684)
	var box: StyleBoxFlat = board.style(Color("#132530"), 12)
	box.set_content_margin_all(22)
	panel.add_theme_stylebox_override("panel", box)
	add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 8)
	panel.add_child(column)
	var header := _row(column)
	_text(header, "Advanced Physics", 27)
	var current := "Custom" if board.physics_profile.custom else "Preset"
	var badge := _text(header, "%s   /   %s" % [_mode.capitalize(), current], 17, MINT)
	badge.tooltip_text = "Active profile   " + str(board.physics_profile.sha256)
	badge.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_button(header, "Close (Esc)", "Discard draft edits and resume the board", hide_panel)
	var summary := _row(column)
	var algorithm := "Research · strict collision checks and rollback"
	if _mode == "gameplay": algorithm = "Gameplay · " + ("R6 rollback on" if board.physics_profile.parameters.guard_rollback else "Stable drag · extra rollback off")
	_text(summary, algorithm + "   ·   u = world unit", 15, MUTED)
	_draft_label = _text(summary, "", 15, MINT, 270)
	_draft_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	var tabs := _row(column)
	for key in _schema:
		var group: String = _schema[key].group
		if _tabs.has(group): continue
		var tab := _button(tabs, group, "Edit " + group.to_lower() + " settings", _select_group.bind(group))
		tab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tab.toggle_mode = true
		tab.add_theme_color_override("font_pressed_color", MINT)
		tab.add_theme_color_override("font_hover_pressed_color", MINT)
		if group == "Safety": tab.add_theme_color_override("font_color", GOLD)
		_tabs[group] = tab
	_hint = _text(column, "", 14, GOLD)
	var headings := _row(column)
	_text(headings, "PARAMETER", 13, MUTED)
	_text(headings, "VALUE", 13, MUTED, 175)
	_text(headings, "UNIT", 13, MUTED, 150)
	_text(headings, "ALLOWED RANGE", 13, MUTED, 170)
	_text(headings, "PRESET", 13, MUTED, 135)
	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_scroll.follow_focus = true
	column.add_child(_scroll)
	var pages := VBoxContainer.new()
	pages.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_scroll.add_child(pages)
	for group in _tabs:
		var page := VBoxContainer.new()
		page.add_theme_constant_override("separation", 5)
		pages.add_child(page)
		_pages[group] = page
	for key in _schema:
		_add_field(key, _schema[key])
	column.add_child(HSeparator.new())
	var files := _row(column)
	_text(files, "physics_configs/", 16, MUTED, 137)
	config_name.placeholder_text = "File name, e.g. trial_01"
	config_name.tooltip_text = "Use 1–48 letters, digits, _ or -. The .json extension is optional."
	config_name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	config_name.add_theme_stylebox_override("normal", board.style(INK, 5))
	files.add_child(config_name)
	_button(files, "Save JSON", "Save the draft under a new name", save_config)
	_button(files, "Load JSON", "Replace this draft with a saved configuration", load_config)
	notice = _text(column, "", 15)
	var actions := _row(column)
	_text(actions, "Apply or reset ends this recording and restarts the original diagram.", 15, GOLD)
	_button(actions, "Reset preset", "Restore all preset values and restart now", reset_preset)
	_button(actions, "Apply & restart", "Start the same diagram with these settings", apply, true)


func _add_field(key: String, rule: Dictionary) -> void:
	var row := _row(_pages[rule.group])
	var label := _text(row, rule.label, 16)
	label.tooltip_text = key
	_labels[key] = label
	var spin := SpinBox.new()
	spin.custom_minimum_size = Vector2(175, 32)
	spin.min_value = rule.min
	spin.max_value = rule.max
	# Reject bad entries on commit, instead of silently clamping or rounding them.
	spin.allow_lesser = true
	spin.allow_greater = true
	spin.step = 0.000001
	if "custom_arrow_step" in spin: spin.set("custom_arrow_step", rule.step)
	else: spin.step = rule.step
	var edit := spin.get_line_edit()
	edit.add_theme_stylebox_override("normal", board.style(INK, 5))
	edit.add_theme_font_size_override("font_size", 15)
	edit.tooltip_text = key + "   /   Step " + _num(rule.step)
	row.add_child(spin)
	fields[key] = spin
	if key == "guard_rollback":
		spin.hide()
		rollback = CheckButton.new()
		rollback.custom_minimum_size = Vector2(175,34)
		rollback.tooltip_text = "On restores the R6 full-drag rollback and guarded Swap."
		rollback.toggled.connect(func(on: bool): spin.value = 1 if on else 0)
		row.add_child(rollback)
	spin.value_changed.connect(_changed.bind(key))
	edit.text_changed.connect(_typed.bind(key))
	edit.focus_exited.connect(_commit.bind(key), CONNECT_DEFERRED)
	edit.text_submitted.connect(func(_text_value: String): _commit.call_deferred(key))
	_text(row, rule.unit, 15, MUTED, 150)
	_text(row, _range_text(rule), 15, MUTED, 170)
	_text(row, _num(_defaults[key]), 15, PALE, 135)


func _select_group(group: String) -> void:
	for title in _tabs:
		_tabs[title].set_pressed_no_signal(title == group)
		_pages[title].visible = title == group
	_scroll.scroll_vertical = 0
	_hint.text = "Mint labels mark changes from the preset."
	if group == "Safety":
		_hint.text = "Research always enforces sweep, one flip and rollback. Velocity 0 restores motion, 1 stops it."
		if _mode == "gameplay": _hint.text = "Off keeps Stable drag and failed Swap recovery. On restores R6 rollback and guarded Swap. CCD stays on."
	if group == "Solver":
		_hint.text = "Pin iterations below the world count may have no effect. Higher values can reduce frame rate."
	if group == "Rope":
		_hint.text = "Spacing scales the initial layout. Radius changes collisions only. Some diagrams may fail the safety check."


func _num(value: float) -> String:
	return String.num(value, 12)


func _range_text(rule: Dictionary) -> String:
	return _num(rule.min) + " – " + _num(rule.max)


func _valid(key: String, value: float) -> bool:
	var rule: Dictionary = _schema[key]
	return is_finite(value) and value >= rule.min and value <= rule.max and (rule.step < 1 or value == floorf(value))


func _fill(values: Dictionary) -> void:
	_typing.clear()
	for key in fields:
		_draft[key] = values.get(key, _defaults[key])
		_display(key)
	_refresh()


func _display(key: String) -> void:
	var spin: SpinBox = fields[key]
	if not ("custom_arrow_step" in spin):
		var step_size: float = _schema[key].step
		spin.step = step_size if is_equal_approx(snappedf(_draft[key] - spin.min_value, step_size), _draft[key] - spin.min_value) else 0.000001
	spin.set_value_no_signal(_draft[key])
	spin.get_line_edit().text = _typing.get(key, _num(_draft[key]))


func _typed(raw: String, key: String) -> void:
	# SpinBox accepts expressions. Keep the original text for strict validation.
	_typing[key] = raw


func _changed(value: float, key: String) -> void:
	if _typing.has(key): return
	_draft[key] = float(_num(value)) if is_finite(value) else value
	_refresh()


func _commit(key: String) -> void:
	if not _typing.has(key): return
	var raw: String = _typing[key].strip_edges()
	if raw.is_valid_float() and _valid(key, raw.to_float()):
		_draft[key] = raw.to_float()
		_typing.erase(key)
	_display(key)
	_refresh()


func _refresh() -> void:
	var count := 0
	var invalid := false
	var guard_edit := false
	for key in fields:
		var changed: bool = absf(_draft[key] - _defaults[key]) > 0.000000000001
		var bad := _typing.has(key) or not _valid(key, _draft[key])
		if changed: count += 1
		if changed and _schema[key].group == "Safety": guard_edit = true
		if bad: invalid = true
		_labels[key].add_theme_color_override("font_color", ERROR_COLOR if bad else (MINT if changed else PALE))
	_draft_label.text = "Draft   /   Preset" if count == 0 else "Draft   /   Custom   ·   %d edited" % count
	if rollback:
		var enabled := int(_draft.guard_rollback) == 1
		rollback.set_pressed_no_signal(enabled)
		rollback.text = "On · R6" if enabled else "Off · Stable"
		for key in ["guard_gap","guard_max_link","subdivisions","rollback_stop"]:
			fields[key].editable = enabled
			fields[key].get_parent().modulate = Color.WHITE if enabled else Color(1,1,1,0.46)
	_tabs.Safety.text = "Safety *" if guard_edit else "Safety"
	if guard_edit: _draft_label.text = "Custom   /   Safety changed"
	if invalid: _draft_label.text = "Draft   /   Check values"


func _validate() -> bool:
	for key in _typing.keys(): _commit(key)
	for key in fields:
		if _typing.has(key) or not _valid(key, _draft[key]):
			var rule: Dictionary = _schema[key]
			_select_group(rule.group)
			var kind := "an integer" if rule.step >= 1 else "a number"
			_message("%s requires %s in the range %s." % [rule.label, kind, _range_text(rule)], true)
			fields[key].get_line_edit().grab_focus()
			return false
	return true


func _overrides() -> Dictionary:
	var changes := {}
	for key in fields:
		if absf(_draft[key] - _defaults[key]) > 0.000000000001:
			changes[key] = int(_draft[key]) if _schema[key].step >= 1 else _draft[key]
	return changes


func _message(value: String, failed := false) -> void:
	notice.text = value
	notice.tooltip_text = value
	notice.add_theme_color_override("font_color", ERROR_COLOR if failed else MINT)


func _store(action: String, file_name: String) -> Dictionary:
	var key := config_name.text if file_name.is_empty() else file_name
	var valid_name := RegEx.new()
	valid_name.compile("^[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}([.]json)?$")
	if valid_name.search(key) == null:
		_message("Use a simple file name with letters, digits, _ or -.", true)
		return {}
	var args := PackedStringArray(["-I", "-B", ProjectSettings.globalize_path("res://config_store.py"), action, _mode, key])
	if action == "save":
		var payload := {"physics_mode": _mode, "physics_overrides": _overrides()}
		args.append(Marshalls.utf8_to_base64(JSON.stringify(payload, "", true, true)))
	var output := []
	var code := OS.execute(board.python, args, output)
	var result = JSON.parse_string("".join(output))
	if code != 0 or not result is Dictionary or result.get("physics_mode") != _mode or not result.get("physics_overrides") is Dictionary:
		var error := "Could not process this physics config."
		if result is Dictionary: error = str(result.get("error", error))
		_message(error, true)
		return {}
	config_name.text = key.trim_suffix(".json")
	return result


func save_config(file_name: String = "") -> bool:
	if not visible or not _validate() or _store("save", file_name).is_empty(): return false
	_message("Saved physics_configs/%s.json. The board is still paused." % config_name.text)
	return true


func load_config(file_name: String = "") -> bool:
	if not visible: return false
	var result := _store("load", file_name)
	if result.is_empty(): return false
	_fill(result.physics_overrides)
	_message("Loaded %s.json into the draft. Apply to restart with these values." % config_name.text)
	return true


func reset_preset() -> bool:
	if not visible: return false
	# Keep draft edits intact if the restart is cancelled.
	if board.apply_parameters({}): return true
	_message("Could not reset the preset. Check the diagram and local recording folder.",true)
	return false


func apply() -> bool:
	if not visible or not _validate(): return false
	if board.apply_parameters(_overrides()): return true
	_message("Could not apply the draft. Check the diagram and local recording folder.", true)
	return false
