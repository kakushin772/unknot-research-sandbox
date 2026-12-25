extends RefCounted

# A tape stores the observed Godot world in closed-chain order. The header
# and all payloads use little endian. No Variant or Resource deserialization.
const ROOT := "res://recordings"
const SCHEMA := "knot-tape/1"
const HEADER := 56
const HIT_BYTES := 56
const MAX_BODIES := 1280
const MAX_HITS := 1280
const MIB := 1024 * 1024
const MAX_VOLUME := 256 * MIB
const MAX_META := 2 * MIB
const MAX_EVENTS := 16 * MIB
const RESERVE := 1024 * MIB
const FRAME_FILE := "frames.bin"
const EVENT_FILE := "events.jsonl"

var error := ""
var id := ""
var meta := {}
var frame_count := 0
var events := []
var event_bytes: int:
	get: return _log.get_position() if _log else 0
var _body_count := 0
var _event_count := 0
var _last_event := 0
var _folder := ""
var _drive: DirAccess
var _frames: FileAccess
var _log: FileAccess
var _offsets := PackedInt32Array()
var _source := ""
var _created := ""

func close() -> void:
	if _frames: _frames.close()
	if _log: _log.close()
	_frames = null
	_log = null
	_offsets.clear()

func _reset() -> void:
	close()
	error = ""
	id = ""
	meta = {}
	events = []
	frame_count = 0
	_event_count = 0
	_last_event = 0
	_body_count = 0

func _fail(detail: String) -> bool:
	error = detail
	close()
	return false

static func _key_ok(key: String) -> bool:
	if key.is_empty() or key.length() > 80: return false
	var lower := key.to_lower()
	if lower in ["exports", "con", "prn", "aux", "nul"]: return false
	if lower.length() == 4 and lower.left(3) in ["com", "lpt"] and lower.right(1).is_valid_int():
		return false
	for i in key.length():
		var c := key.unicode_at(i)
		if not (c == 45 or c == 95 or (48 <= c and c <= 57) or
				(65 <= c and c <= 90) or (97 <= c and c <= 122)):
			return false
	return true

static func _integer(v, low: int, high: int) -> bool:
	return (v is int or v is float) and v >= low and v <= high and int(v) == v

func _event_ok(item) -> bool:
	return item is Dictionary and item.get("kind") is String and not item.kind.is_empty() \
			and item.kind.length() <= 128 and _integer(item.get("frame"), _last_event, frame_count)

static func _linked(path: String) -> bool:
	var parent := DirAccess.open(path.get_base_dir())
	return not parent or parent.is_link(path)

static func _write(f: FileAccess, data: PackedByteArray) -> bool:
	var end := f.get_position() + data.size()
	f.store_buffer(data)
	return f.get_error() == OK and f.get_position() == end

func _store(name: String, data: PackedByteArray) -> bool:
	var path := _folder.path_join(name)
	if _linked(path) or FileAccess.file_exists(path): return false
	var f := FileAccess.open(path, FileAccess.WRITE)
	if not f: return false
	var ok := _write(f, data)
	f.flush()
	ok = ok and f.get_error() == OK
	f.close()
	return ok

func _room(size: int) -> bool:
	var reserve := MAX_META + 65
	if _frames.get_position() + _log.get_position() + size + reserve > MAX_VOLUME:
		return _fail("Recording reached the 256 MiB volume limit.")
	if _drive.get_space_left() < RESERVE + size + reserve:
		return _fail("Recording stopped to preserve 1 GiB of free space.")
	return true

func begin(info: Dictionary) -> bool:
	_reset()
	if not info.get("source") in ["player", "agent"]:
		return _fail("Expected a player or agent recording.")
	if Engine.physics_ticks_per_second != 60:
		return _fail("Recording requires 60 Hz physics.")
	_source = info.source
	meta = info.duplicate(true)
	var root := ProjectSettings.globalize_path(ROOT)
	if _linked(root): return _fail("Cannot use a linked recordings directory.")
	var parent := DirAccess.open(root.get_base_dir())
	if not parent or parent.get_space_left() < RESERVE + MAX_META + MIB:
		return _fail("Need at least 1 GiB free plus space for the recording.")
	if not parent.dir_exists(root) and DirAccess.make_dir_absolute(root) != OK:
		return _fail("Cannot create the recordings directory.")
	_drive = DirAccess.open(root)
	if not _drive: return _fail("Cannot open the recordings directory.")
	var ignore := root.path_join(".gdignore")
	if _linked(ignore): return _fail("Unsafe .gdignore path.")
	if not FileAccess.file_exists(ignore):
		var marker := FileAccess.open(ignore, FileAccess.WRITE)
		if not marker: return _fail("Cannot create recordings/.gdignore.")
		marker.close()
	var now := Time.get_unix_time_from_system()
	_created = Time.get_datetime_string_from_unix_time(int(now)) + "Z"
	id = _created.replace("-", "").replace(":", "").trim_suffix("Z") + "_%03d_" % (int(now * 1000) % 1000)
	id += Crypto.new().generate_random_bytes(6).hex_encode()
	if _drive.make_dir(id) != OK: return _fail("Cannot create a new recording folder.")
	_folder = root.path_join(id)
	if _linked(_folder): return _fail("Cannot write to a linked recording folder.")
	_frames = FileAccess.open(_folder.path_join(FRAME_FILE), FileAccess.WRITE)
	_log = FileAccess.open(_folder.path_join(EVENT_FILE), FileAccess.WRITE)
	if not _frames or not _log: return _fail("Cannot create the recording streams.")
	return true

func capture(board) -> bool:
	if not _log: return _fail("No recording in progress.")
	var rope = board.rope
	var points: PackedVector3Array = rope.positions()
	var hits: Array = rope.hits
	if frame_count == 0: _body_count = points.size()
	if _body_count < 3 or _body_count > MAX_BODIES or points.size() != _body_count or hits.size() > MAX_HITS:
		return _fail("Body count changed or recording geometry is out of bounds.")
	var size := HEADER + _body_count * 12 + hits.size() * HIT_BYTES
	if not _room(size): return false
	var data := PackedByteArray()
	data.resize(HEADER)
	data.encode_u32(0, frame_count)
	data.encode_s32(4, rope.held)
	data.encode_u32(8, rope.swaps)
	data.encode_u32(12, rope.clear_ticks)
	data.encode_u32(16, rope.violations)
	data.encode_u32(20, hits.size())
	data.encode_double(24, board.ppm)
	data.encode_double(32, board.focus.x)
	data.encode_double(40, board.focus.y)
	data.encode_u32(48, int(rope.swapping))
	data.encode_u32(52, int(board.show_ids.button_pressed))
	data.append_array(points.to_byte_array())
	if data.size() != HEADER + _body_count * 12:
		return _fail("Recording requires a single-precision Godot build.")
	for h in hits:
		data.append_array(PackedFloat64Array([h.id, h.a, h.b, h.gap, h.turn, h.xy.x, h.xy.y]).to_byte_array())
	if data.size() != size or not _write(_frames, data):
		return _fail("Could not write frame %d." % frame_count)
	frame_count += 1
	return true

func event(item: Dictionary) -> bool:
	if not _log: return _fail("No recording in progress.")
	if not _event_ok(item): return _fail("Invalid event frame or kind.")
	var data := (JSON.stringify(item, "", true, true) + "\n").to_utf8_buffer()
	if data.size() > MIB + 1 or _log.get_position() + data.size() > MAX_EVENTS:
		return _fail("Recording event limit exceeded.")
	if not _room(data.size()): return false
	if not _write(_log, data): return _fail("Could not write the recording event.")
	_last_event = int(item.frame)
	_event_count += 1
	return true

func finish(extra: Dictionary) -> bool:
	if not _log or frame_count == 0: return _fail("Recording has no frames.")
	if not _room(0): return false
	var streams := {}
	for f in [_frames, _log]:
		f.flush()
		if f.get_error() != OK: return _fail("Could not flush the recording.")
		var path: String = f.get_path()
		var size: int = f.get_position()
		f.close()
		var check := FileAccess.open(path, FileAccess.READ)
		if not check or check.get_length() != size: return _fail("Recording write was incomplete.")
		check.close()
		var digest := FileAccess.get_sha256(path)
		if digest.length() != 64: return _fail("Could not checksum the recording.")
		streams[path.get_file()] = digest
	_log = null
	_frames = null
	meta.merge(extra, true)
	meta.merge({"schema":SCHEMA, "id":id, "source":_source, "created_utc":_created, "hz":60,
			"body_count":_body_count, "frame_count":frame_count, "event_count":_event_count,
			"sha256":streams}, true)
	var text := JSON.stringify(meta, "", true, true)
	var data := text.to_utf8_buffer()
	if data.size() > MAX_META: return _fail("Recording metadata exceeds 2 MiB.")
	# Unfinished folders never have a complete manifest. Hashes detect damage,
	# not authorship. A writer with access to every file can replace them all.
	if not _store("meta.sha256", (text.sha256_text() + "\n").to_utf8_buffer()) or not _store("meta.json", data):
		return _fail("Cannot seal the recording manifest.")
	return true

func _manifest(key: String) -> Dictionary:
	if not _key_ok(key): return {}
	var root := ProjectSettings.globalize_path(ROOT)
	var folder := root.path_join(key)
	if _linked(root) or _linked(folder) or not DirAccess.dir_exists_absolute(folder): return {}
	for name in ["meta.json", "meta.sha256", FRAME_FILE, EVENT_FILE]:
		var path := folder.path_join(name)
		if _linked(path) or not FileAccess.file_exists(path): return {}
	var checksum := FileAccess.open(folder.path_join("meta.sha256"), FileAccess.READ)
	var manifest := FileAccess.open(folder.path_join("meta.json"), FileAccess.READ)
	if not checksum or not manifest or checksum.get_length() != 65 or manifest.get_length() > MAX_META: return {}
	var text := manifest.get_as_text()
	if FileAccess.get_sha256(manifest.get_path()) + "\n" != checksum.get_as_text(): return {}
	var json := JSON.new()
	if json.parse(text) != OK or not json.data is Dictionary: return {}
	var data: Dictionary = json.data
	if data.get("schema") != SCHEMA or data.get("id") != key or data.get("hz") != 60: return {}
	if not data.get("source") in ["player", "agent"] or not data.get("created_utc") is String: return {}
	if data.created_utc.length() != 20 or not data.created_utc.ends_with("Z"): return {}
	if not _integer(data.get("body_count"), 3, MAX_BODIES): return {}
	if not _integer(data.get("frame_count"), 1, MAX_VOLUME): return {}
	if not _integer(data.get("event_count"), 0, MAX_EVENTS): return {}
	if data.frame_count * (HEADER + 12 * data.body_count) > MAX_VOLUME: return {}
	if not data.get("sha256") is Dictionary: return {}
	for name in [FRAME_FILE, EVENT_FILE]:
		var digest = data.sha256.get(name)
		if not digest is String or digest.length() != 64 or not digest.is_valid_hex_number(false): return {}
	return data

func catalog() -> Array[Dictionary]:
	var entries: Array[Dictionary] = []
	var root := ProjectSettings.globalize_path(ROOT)
	if _linked(root) or not DirAccess.dir_exists_absolute(root): return entries
	for key in DirAccess.get_directories_at(root):
		var data := _manifest(key)
		if not data.is_empty(): entries.append(data)
	entries.sort_custom(func(a, b):
		if a.created_utc == b.created_utc: return a.id > b.id
		return a.created_utc > b.created_utc)
	return entries

func _header_ok(data: PackedByteArray, index: int) -> bool:
	if data.size() < HEADER or data.decode_u32(0) != index: return false
	var held := data.decode_s32(4)
	if held < -1 or held >= _body_count or data.decode_u32(20) > MAX_HITS: return false
	for at in [24, 32, 40]:
		var value := data.decode_double(at)
		if not is_finite(value) or absf(value) > 1e6: return false
	return data.decode_double(24) > 0 and data.decode_u32(48) <= 1 and data.decode_u32(52) <= 1

func open(key: String) -> bool:
	_reset()
	meta = _manifest(key)
	if meta.is_empty():
		return _fail("Invalid recording ID, incomplete manifest or metadata checksum mismatch.")
	id = key
	_folder = ProjectSettings.globalize_path(ROOT).path_join(key)
	_body_count = int(meta.body_count)
	frame_count = int(meta.frame_count)
	_event_count = int(meta.event_count)
	_frames = FileAccess.open(_folder.path_join(FRAME_FILE), FileAccess.READ)
	var log_file := FileAccess.open(_folder.path_join(EVENT_FILE), FileAccess.READ)
	if not _frames or not log_file: return _fail("Cannot read recording streams.")
	var length := _frames.get_length()
	var log_length := log_file.get_length()
	if length > MAX_VOLUME or log_length > MAX_EVENTS or length + log_length + MAX_META + 65 > MAX_VOLUME:
		return _fail("Recording exceeds size limits.")
	if frame_count * (HEADER + _body_count * 12) > length:
		return _fail("Recording is missing frame data.")
	for name in [FRAME_FILE, EVENT_FILE]:
		if FileAccess.get_sha256(_folder.path_join(name)) != meta.sha256[name]:
			return _fail("Recording checksum mismatch for " + name)
	while log_file.get_position() < log_length:
		var start := log_file.get_position()
		var line := log_file.get_line()
		var bytes := log_file.get_position() - start
		if bytes <= 0 or bytes > MIB + 1 or bytes != line.to_utf8_buffer().size() + 1:
			return _fail("Invalid recording event length.")
		var json := JSON.new()
		if json.parse(line) != OK or not _event_ok(json.data):
			return _fail("Invalid recording event at line %d." % (events.size() + 1))
		_last_event = int(json.data.frame)
		events.append(json.data)
	log_file.close()
	if events.size() != _event_count: return _fail("Recording event count mismatch.")
	# Build an index once. Variable hit counts make frames different lengths.
	for i in frame_count:
		var start := _frames.get_position()
		var head := _frames.get_buffer(HEADER)
		if not _header_ok(head, i): return _fail("Invalid recording header at frame %d." % i)
		var end := start + HEADER + _body_count * 12 + head.decode_u32(20) * HIT_BYTES
		if end > length: return _fail("Truncated recording at frame %d." % i)
		_offsets.append(start)
		_frames.seek(end)
	if _frames.get_position() != length: return _fail("Unexpected trailing frame data.")
	_offsets.append(length)
	return true

func read(index: int) -> Dictionary:
	if not _frames or _log or index < 0 or index >= frame_count:
		error = "Recording not open or frame out of range."
		return {}
	var size := _offsets[index + 1] - _offsets[index]
	_frames.seek(_offsets[index])
	var data := _frames.get_buffer(size)
	var end := HEADER + _body_count * 12
	if data.size() != size or not _header_ok(data, index) or end + data.decode_u32(20) * HIT_BYTES != size:
		_fail("Frame data changed or became unreadable.")
		return {}
	var points := PackedVector3Array()
	points.resize(_body_count)
	for i in _body_count:
		var at := HEADER + i * 12
		var p := Vector3(data.decode_float(at), data.decode_float(at + 4), data.decode_float(at + 8))
		if not p.is_finite() or p.length_squared() > 1e12:
			_fail("Invalid recording position at frame %d." % index)
			return {}
		points[i] = p
	var hits: Array[Dictionary] = []
	var used := {}
	for at in range(end, size, HIT_BYTES):
		var tag := data.decode_double(at)
		var a := data.decode_double(at + 8)
		var b := data.decode_double(at + 16)
		var gap := data.decode_double(at + 24)
		var turn := data.decode_double(at + 32)
		var xy := Vector2(data.decode_double(at + 40), data.decode_double(at + 48))
		if not _integer(tag, 0, 9007199254740991) or used.has(tag) or not (0 <= a and a < b and b < _body_count) \
				or not is_finite(gap) or absf(turn) != 1.0 or not xy.is_finite() or xy.length_squared() > 1e12:
			_fail("Invalid recording crossing at frame %d." % index)
			return {}
		used[tag] = true
		hits.append({"id":int(tag), "a":a, "b":b, "gap":gap, "turn":turn, "xy":xy})
	error = ""
	return {"points":points, "hits":hits, "held":data.decode_s32(4), "swaps":data.decode_u32(8),
			"clear_ticks":data.decode_u32(12), "guard_rejections":data.decode_u32(16),
			"ppm":data.decode_double(24), "focus":Vector2(data.decode_double(32), data.decode_double(40)),
			"swapping":data.decode_u32(48) == 1, "show_ids":data.decode_u32(52) == 1}
