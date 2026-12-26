extends RefCounted

# A frame is sampled only after the live guard has accepted or rolled back
# the tick. Frame zero is the settled board, before the first action.
const Tape = preload("res://tape.gd")
const VOLUME_BYTES := 192 * 1024 * 1024
var board
var writer
var source := ""
var enabled := false
var last_error := ""
var saved := []
var actions := []
var config
var first_swaps := 0
var payload := 0
var pending := ""
var started := 0
var body := -1
var warmup := 90
var opened_at := 0
var idle := 0

func setup(owner, mode: String) -> void:
	board = owner
	source = mode
	enabled = not source.is_empty()

func problem(detail: String) -> void:
	if writer != null: writer.close()
	writer = null
	pending = ""
	last_error = detail
	printerr("RECORDING ERROR ",detail)
	board.record_status()

# A failed stream cannot be sealed again. Only an explicit retry starts
# a new continuation, so opening the library cannot hide a lost clip.
func retry_recording() -> bool:
	if not enabled or source != "player" or writer != null or last_error.is_empty(): return false
	last_error = ""
	return begin(false)

func begin(initial: bool, request = null) -> bool:
	if not enabled: return true
	if writer != null or not last_error.is_empty(): return false
	config = request
	var layout: Dictionary = board.layout
	var info := {"physics_profile":board.physics_profile,"source":source,"initial":initial,"warmup":warmup,
		"engine":Engine.get_version_info().string + "." + Engine.get_version_info().hash,
		"physics":PhysicsServer3D.get_class(),
		"runtime":JSON.parse_string(OS.get_environment("KNOT_RUNTIME")),
		"pd":layout.pd,"row_ids":layout.row_ids,"next_id":layout.next_id,
		"source_pd":layout.get("source_pd",layout.pd),"anchors":layout.anchors,
		"moves":layout.moves,"seed":layout.seed,"attempt":layout.attempt,
		"walk":layout.get("walk",null),"certificate":JSON.parse_string(layout.certificate),
		"config":request,"config_json":Marshalls.base64_to_utf8(OS.get_environment("FREE_MODE_CONFIG")) if source == "agent" else "",
		"previous":"" if initial or saved.is_empty() else saved[-1],
		"body_count":board.rope.bodies.size()}
	writer = Tape.new()
	if not writer.begin(info):
		problem(writer.error)
		return false
	actions = []
	idle = 0
	payload = 0
	opened_at = Time.get_ticks_msec()
	first_swaps = board.rope.swaps
	if not writer.capture(board):
		problem(writer.error)
		return false
	board.record_status()
	return true

func finish(reason: String) -> bool:
	if writer == null: return last_error.is_empty()
	var ticks: int = writer.frame_count - 1
	var stats := {"steps":actions.size(),"ticks":ticks,"simulation_s":float(ticks)/60,
		"swaps":board.rope.swaps-first_swaps,"completed":board.rope.completed()}
	if not writer.finish({"actions":actions,"metrics":stats,"end_reason":reason,"wall_ms":Time.get_ticks_msec()-opened_at}):
		problem(writer.error)
		return false
	saved.append(writer.id)
	print("RECORDING ",writer.id," ",writer.frame_count," frames ",reason)
	writer = null
	board.record_status()
	return true

func sample() -> void:
	if writer == null or board.loading: return
	if not writer.capture(board):
		problem(writer.error)
		return
	payload += 56 + board.rope.bodies.size()*12 + board.rope.hits.size()*56
	idle = idle+1 if not board.busy and board.rope.held < 0 else 0
	if writer.frame_count % 30 == 0: board.record_status()
	# Keep long real-time sessions bounded. Stop writing unattended idle
	# scenes, then record the next gameplay input from its current pose.
	# A rejected import can reset live idle time without changing the rope.
	# An input rerun has a known final tick. Never truncate it on idle.
	if source == "player" and board.replay_header.is_empty() and idle >= 1800:
		finish("idle")
	elif payload >= VOLUME_BYTES or writer.event_bytes >= 12 * 1024 * 1024 or actions.size() >= 4096:
		if finish("segment"):
			started = 0
			begin(false,config)

func note(item: Dictionary, completed_tick := false) -> void:
	if writer == null: return
	item.frame = writer.frame_count - 1 + int(completed_tick)
	if not writer.event(item):
		problem(writer.error)

func input(op: String, pos := Vector2.ZERO, button := 0) -> void:
	if not enabled: return
	if source == "player" and writer == null: begin(false)
	idle = 0
	note({"kind":"input","op":op,"x":pos.x,"y":pos.y,"button":button})
	if source == "player" and op == "press" and writer != null:
		started = writer.frame_count-1
		body = -1
		if button == MOUSE_BUTTON_RIGHT: pending = "swap"
		if button == MOUSE_BUTTON_LEFT: pending = "drag"

func result(op: String, ok: bool, reason: String, tick := false, request := {}) -> void:
	if writer == null: return
	var step := {"op":op,"ok":ok,"reason":reason,"frame":writer.frame_count-1+int(tick)}
	if source == "player":
		step.start_frame = started
		if op == "drag": step.body = body
		if op == "swap": step.id = board.rope.last_target
	else:
		step.request = request
	actions.append(step)
	note(step.merged({"kind":"result"}),tick)

func settled(ok: bool, reason: String) -> void:
	if source != "player" or pending.is_empty(): return
	result(pending,ok,reason,Engine.is_in_physics_frame())
	pending = ""
