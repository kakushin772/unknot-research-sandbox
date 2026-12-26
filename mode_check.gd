extends RefCounted

const DRAFT_MARKER := "synthetic-unsaved-pd"

# Exercise a failed seal without filling a disk or damaging a real tape.
class FailedSeal:
	var frame_count := 1
	var error := "Synthetic seal failure."
	func finish(_extra: Dictionary) -> bool: return false
	func close() -> void: pass

func fail(board, why: String) -> void:
	printerr("MODE_SWITCH_FAIL ",why)
	board.get_tree().quit(1)

func check_recording_failure(board) -> bool:
	if not board.recorder.finish("save"): return false
	board.recorder.writer = FailedSeal.new()
	board.change_preset()
	if board.busy or not board.restart_prompt or not board.restart_prompt.visible: return false
	if not board.get_tree().paused or not board.restart_prompt.dialog_text.contains("not saved"): return false
	board.restart_prompt.canceled.emit()
	if board.busy or board.get_tree().paused or board.recorder.last_error.is_empty(): return false
	board.open_library()
	if not board.theater.visible: return false
	board.theater.hide_library()
	if board.recorder.last_error.is_empty() or not board.message.text.contains("not saved"): return false
	if board.save_button.disabled or board.save_button.text != "Retry REC": return false
	board.save_button.pressed.emit()
	if board.recorder.writer == null or not board.recorder.last_error.is_empty(): return false
	var previous := str(board.editor.text)
	board.editor.text = DRAFT_MARKER
	board.change_preset()
	if board.busy or not board.restart_prompt.visible: return false
	board.restart_prompt.canceled.emit()
	if board.editor.text != DRAFT_MARKER or board.recorder.writer == null or board.get_tree().paused: return false
	board.editor.text = previous
	return true

func check_panel_restart(board, reset: bool) -> bool:
	var panel = board.physics_panel
	board.editor.text = DRAFT_MARKER
	if reset:
		if not board.recorder.finish("save"): return false
		board.recorder.writer = FailedSeal.new()
		if board.recorder.finish("mode"): return false
		panel.fields.gravity.value = 8
	var prior := float(panel.fields.gravity.value)
	if not (panel.reset_preset() if reset else panel.apply()): return false
	if board.busy or not board.restart_prompt or not board.restart_prompt.visible: return false
	if not board.restart_prompt.dialog_text.contains("unimported"): return false
	if reset and not board.restart_prompt.dialog_text.contains("not saved"): return false
	board.restart_prompt.canceled.emit()
	if board.busy or not board.get_tree().paused or not panel.visible: return false
	if panel.fields.gravity.value != prior or board.editor.text != DRAFT_MARKER: return false
	if not (panel.reset_preset() if reset else panel.apply()): return false
	board.restart_prompt.confirmed.emit()
	var data := FileAccess.get_file_as_string(OS.get_environment("KNOT_HANDOFF"))
	return board.busy and not data.is_empty() and not data.contains(DRAFT_MARKER)

func run(board) -> void:
	var pass_id := int(OS.get_environment("KNOT_RETURN"))
	var driver = preload("res://experiment.gd").new()
	driver.board = board
	if not board.last_load_ok or pass_id > 6 or board.gameplay != (pass_id in [0,4,5,6]):
		fail(board,"starting diagram or profile")
		return
	if pass_id == 0:
		await board.generate("redraw",7,{"steps":4,"max_crossings":64})
	if not board.last_load_ok or board.layout.seed != 7 or board.layout.moves.size() != 4:
		fail(board,"lost walk")
		return
	await driver.tick(4)
	print("MODE_SWITCH ",pass_id," ",board.physics_profile.mode," ",board.layout.row_ids," ",board.layout.moves)
	await RenderingServer.frame_post_draw
	board.get_viewport().get_texture().get_image().save_png("res://.godot/mode-%d.png" % pass_id)
	var custom := pass_id in [2,5]
	if board.physics_profile.custom != custom:
		fail(board,"lost custom indicator")
		return
	if board.gameplay and board.rope.guarded != custom:
		fail(board,"extra rollback setting")
		return
	if pass_id == 0:
		if not check_recording_failure(board):
			fail(board,"recording failure, retry or draft cancellation")
			return
		board.seed_edit.text = "000007"
		board.steps.value = 6
		board.maximum.value = 58
		board.family.select(2)
	elif board.seed_edit.text != "000007" or board.steps.value != 6 or board.maximum.value != 58 or board.family.selected != 2:
		fail(board,"lost walk controls")
		return
	if pass_id in [0,3]:
		if pass_id == 3: board.editor.text = DRAFT_MARKER
		var xy: Vector2 = board.switch_mode.get_global_rect().get_center()
		driver.mouse(xy,MOUSE_BUTTON_LEFT,true)
		driver.mouse(xy,MOUSE_BUTTON_LEFT,false)
		if pass_id == 3:
			if board.busy or not board.restart_prompt or not board.restart_prompt.visible:
				fail(board,"missing draft discard prompt")
				return
			board.restart_prompt.confirmed.emit()
			if FileAccess.get_file_as_string(OS.get_environment("KNOT_HANDOFF")).contains(DRAFT_MARKER):
				fail(board,"unsaved editor text reached the handoff file")
				return
		if not board.busy: fail(board,"switch button did not launch a new session")
		return
	if pass_id < 6:
		if custom:
			var p: Dictionary = board.physics_profile.parameters
			if p.gravity != 6 or p.drag_speed != 3 or p.guard_max_link != 1.6 or p.rollback_stop != 1 or p.world_position_iterations != 17:
				fail(board,"custom parameters lost")
				return
			var body: int = driver.observe().available.drag[0]
			var moved: Dictionary = await driver.perform({"op":"drag","body":body,"delta":[0.6,0.2],"ticks":36})
			if not moved.ok:
				fail(board,"custom player drag: "+moved.reason)
				return
		var xy: Vector2 = board.advanced.get_global_rect().get_center()
		driver.mouse(xy,MOUSE_BUTTON_LEFT,true)
		driver.mouse(xy,MOUSE_BUTTON_LEFT,false)
		var panel = board.physics_panel
		if not panel.visible or not board.get_tree().paused:
			fail(board,"advanced button or pause")
			return
		if pass_id == 2:
			if not check_panel_restart(board,true): fail(board,"reset preset warning or cancellation")
			return
		if custom:
			if not panel.reset_preset(): fail(board,panel.notice.text)
			return
		panel.fields.gravity.value = 99.0
		if panel.apply() or board.busy:
			fail(board,"out of range applied")
			return
		panel.fields.gravity.value = 6.0
		panel.fields.drag_speed.value = 3.0
		if board.gameplay:
			panel._select_group("Safety")
			await RenderingServer.frame_post_draw
			board.get_viewport().get_texture().get_image().save_png("res://.godot/rollback-off.png")
			var pick: Vector2 = panel.rollback.get_global_rect().get_center()
			driver.mouse(pick,MOUSE_BUTTON_LEFT,true)
			driver.mouse(pick,MOUSE_BUTTON_LEFT,false)
			if not panel.rollback.button_pressed or not panel.fields.guard_max_link.editable:
				fail(board,"toggle R6 rollback")
				return
			panel._select_group("Rope")
		panel.fields.guard_max_link.value = 1.6
		panel.fields.rollback_stop.value = 1
		panel.fields.world_position_iterations.value = 17
		var name := "accept_%d" % OS.get_process_id()
		if not panel.save_config(name) or panel.save_config(name):
			fail(board,"save or overwrite: "+panel.notice.text)
			return
		panel.fields.gravity.value = 12.0
		if not panel.load_config(name+".json") or panel.fields.gravity.value != 6.0:
			fail(board,"load: "+panel.notice.text)
			return
		await RenderingServer.frame_post_draw
		board.get_viewport().get_texture().get_image().save_png("res://.godot/advanced-%d.png" % pass_id)
		panel._select_group("Safety")
		await RenderingServer.frame_post_draw
		board.get_viewport().get_texture().get_image().save_png("res://.godot/safety-%d.png" % pass_id)
		if pass_id == 1:
			if not check_panel_restart(board,false): fail(board,"apply warning or cancellation")
			return
		if not panel.apply(): fail(board,panel.notice.text)
		return
	board.open_library()
	if board.theater.list.item_count < 4:
		fail(board,"lost recordings")
		return
	var legacy := OS.get_environment("KNOT_TEST_R5")
	if not legacy.is_empty():
		var ui = board.theater
		if not ui.select_recording(legacy) or ui._mode_name(ui.tape.meta) != "Research R5":
			fail(board,"R5 label and playback")
			return
		ui.seek(ui.tape.frame_count-1)
		if ui.frame != 146 or ui.sample.swaps != 1:
			fail(board,"legacy outcome")
			return
		print("LEGACY_VIEW 147 samples 1 swap")
	await RenderingServer.frame_post_draw
	board.get_viewport().get_texture().get_image().save_png("res://.godot/library.png")
	board.theater.hide_library()
	print("RESTART_RECOVERY ok seal_failure retry keep_editing discard_draft walk_controls")
	print("MODE_SWITCH_RESULT ok")
	board.get_tree().quit(0)
