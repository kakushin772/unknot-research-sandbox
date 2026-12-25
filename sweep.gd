extends RefCounted

# Each centre moves linearly between physics samples. Prove separation for
# this whole interval, including the closing link. A failed certificate can
# reject a near miss. This does not measure the rendered tube's thickness.
const EPS := 0.0001

static func check(previous: PackedVector3Array, current: PackedVector3Array, projected: Array = []) -> String:
	var n := previous.size()
	if n < 3 or current.size() != n:
		return "Invalid rope sample count."
	for i in n:
		if not previous[i].is_finite() or not current[i].is_finite():
			return "Non-finite rope position."

	var lo := PackedVector3Array()
	var hi := PackedVector3Array()
	var order := PackedVector2Array()
	lo.resize(n)
	hi.resize(n)
	order.resize(n)
	for i in n:
		var j := (i + 1) % n
		# Adjacent links share a vertex. Both directed links must advance
		# along one common axis throughout the tick, ruling out folds onto
		# each other and links collapsing between two valid endpoints.
		var u := previous[i] - previous[i - 1]
		var v := previous[j] - previous[i]
		var s := current[i] - current[i - 1]
		var t := current[j] - current[i]
		var axis := ((u + s).normalized() + (v + t).normalized()).normalized()
		if not (axis.dot(u) > EPS and axis.dot(v) > EPS and axis.dot(s) > EPS and axis.dot(t) > EPS):
			return "Unsafe fold or collapsed link at vertex %d." % i

		lo[i] = previous[i].min(previous[j]).min(current[i]).min(current[j])
		hi[i] = previous[i].max(previous[j]).max(current[i]).max(current[j])
		order[i] = Vector2(lo[i].x, i)

	# Native lexicographic sort, then only visit overlapping swept boxes.
	order.sort()
	for first in n:
		var i := int(order[first].y)
		var a := lo[i]
		var b := hi[i]
		for second in range(first + 1, n):
			if order[second].x > b.x + EPS:
				break
			var j := int(order[second].y)
			if absi(j - i) == 1 or absi(j - i) == n - 1:
				continue
			if lo[j].y > b.y + EPS or hi[j].y < a.y - EPS:
				continue
			# The same XY boxes also conservatively cover all current projected hits.
			projected.append(Vector2i(i, j))
			if lo[j].z > b.z + EPS or hi[j].z < a.z - EPS:
				continue
			var k := (i + 1) % n
			var l := (j + 1) % n
			# Closest points only suggest an axis. Test the actual projected
			# endpoint intervals at both times. Every endpoint difference
			# is linear in time, so strict separation holds between samples.
			var near_pair := Geometry3D.get_closest_points_between_segments(
				previous[i].lerp(current[i], 0.5), previous[k].lerp(current[k], 0.5),
				previous[j].lerp(current[j], 0.5), previous[l].lerp(current[l], 0.5))
			var normal := (near_pair[0] - near_pair[1]).normalized()
			if not (_separated(previous, i, k, j, l, normal) and _separated(current, i, k, j, l, normal)):
				return "Unsafe sweep between links %d and %d." % [i, j]
	return ""

static func _separated(p: PackedVector3Array, i: int, k: int, j: int, l: int, axis: Vector3) -> bool:
	var low := minf((p[i] - p[j]).dot(axis), (p[k] - p[j]).dot(axis))
	var high := maxf(0.0, (p[l] - p[j]).dot(axis))
	return low > high + EPS

static func self_test() -> bool:
	# The first link rises through an opposite link between samples.
	# Rotate the indices so that the same collision involves the seam.
	var loop := PackedVector3Array([
		Vector3(-1, 0, -1), Vector3(1, 0, -1), Vector3(0, -1, 0), Vector3(0, 1, 0)])
	for rotation in 2:
		var lifted := loop.duplicate()
		lifted[0].z = 1.0
		lifted[1].z = 1.0
		if rotation == 1:
			loop.push_back(loop[0])
			loop.remove_at(0)
			lifted.push_back(lifted[0])
			lifted.remove_at(0)
		if check(loop, loop) != "" or check(lifted, lifted) != "":
			return false
		if not check(loop, lifted).begins_with("Unsafe sweep"):
			return false

	# Two crossings in one tick, both away from the temporal midpoint.
	var bridge := PackedVector3Array([
		Vector3(-2, 0, -1), Vector3(2, 0, -1), Vector3(1, 1, 0),
		Vector3(1, -1, 0), Vector3(-1, -1, 0), Vector3(-1, 1, 0)])
	var moved := bridge.duplicate()
	moved[0].z = 0.5
	moved[1].z = 0.5
	if not check(bridge, moved).begins_with("Unsafe sweep"):
		return false
	for i in bridge.size():
		moved[i] = bridge[i] + Vector3(4, -2, 7)
	if check(bridge, moved) != "":
		return false
	moved[1] = moved[0]
	if check(bridge, moved) == "":
		return false
	moved[1] = Vector3.INF
	return check(bridge, moved) != ""
