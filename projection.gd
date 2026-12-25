extends RefCounted

# Project the closed chain in PD coordinates. A half-open segment owns
# its start vertex, including a crossing exactly on the closing joint.
static func crossings(bodies: Array) -> Array:
	var p := PackedVector2Array()
	var heights := PackedFloat64Array()
	for body in bodies:
		var v: Vector3 = body.position
		p.append(Vector2(v.x, -v.y))
		heights.append(v.z)
	var pairs := []
	var n := p.size()
	var order := PackedVector2Array()
	for i in n:
		order.append(Vector2(minf(p[i].x,p[(i+1)%n].x), i))
	order.sort()
	for k in n:
		var i := int(order[k].y)
		var a := p[i]
		var b := p[(i+1)%n]
		var right := maxf(a.x,b.x)
		for l in range(k+1,n):
			if order[l].x > right: break
			var j := int(order[l].y)
			if absi(j-i) == 1 or absi(j-i) == n-1: continue
			var c := p[j]
			var d := p[(j+1)%n]
			if maxf(c.y,d.y) < minf(a.y,b.y) or minf(c.y,d.y) > maxf(a.y,b.y): continue
			pairs.append(Vector2i(i, j))
	return intersect(p, heights, pairs)

static func projected(points: PackedVector3Array, pairs: Array) -> Array:
	var p := PackedVector2Array()
	var heights := PackedFloat64Array()
	for v in points:
		p.append(Vector2(v.x, -v.y))
		heights.append(v.z)
	return intersect(p, heights, pairs)

static func intersect(p: PackedVector2Array, heights: PackedFloat64Array, pairs: Array) -> Array:
	var n := p.size()
	var hits := []
	for pair: Vector2i in pairs:
		var i := pair.x
		var j := pair.y
		var a := p[i]
		var b := p[(i+1)%n]
		var c := p[j]
		var d := p[(j+1)%n]
		var ux: float = b.x-a.x
		var uy: float = b.y-a.y
		# Vector2.cross rounds intermediate differences to float32. Near
		# a shared endpoint this can drop a hit for one tick and retire
		# its ID. Classify both ends in scalar double precision instead.
		var vx: float = d.x-c.x
		var vy: float = d.y-c.y
		var det := ux*vy-uy*vx
		if absf(det) < 0.00001: continue
		var ta := (a.x-c.x)*vy-(a.y-c.y)*vx
		var tb := (b.x-c.x)*vy-(b.y-c.y)*vx
		if tb == 0 or ta*tb > 0: continue
		var sc := (c.x-a.x)*uy-(c.y-a.y)*ux
		var sd := (d.x-a.x)*uy-(d.y-a.y)*ux
		if sd == 0 or sc*sd > 0: continue
		var t := ta/(ta-tb)
		var s := sc/(sc-sd)
		var h := lerpf(heights[i],heights[(i+1)%n],t) - lerpf(heights[j],heights[(j+1)%n],s)
		var hit := {"xy": a.lerp(b,t), "a": i+t, "b": j+s, "gap": h, "turn": signf(det)}
		if j < i:
			hit.merge({"a": j+s, "b": i+t, "gap": -h, "turn": -signf(det)},true)
		hits.append(hit)
	hits.sort_custom(func(a,b): return a.a < b.a)
	return hits

static func distance_on_ring(a: float, b: float, n: int) -> float:
	var delta := absf(a-b)
	return minf(delta,n-delta)

# Match material coordinates before looking at depth. A crossing straddling
# the closing joint may exchange the order of its two segment indices.
static func alignment(x: Dictionary, y: Dictionary, n: int, radius: float) -> int:
	var direct := distance_on_ring(x.a,y.a,n) <= radius and distance_on_ring(x.b,y.b,n) <= radius
	var reverse := distance_on_ring(x.a,y.b,n) <= radius and distance_on_ring(x.b,y.a,n) <= radius
	if direct == reverse: return 0
	return 1 if direct else -1

static func mark_initial(hits: Array, anchors: Array, n: int) -> bool:
	if hits.size() != anchors.size(): return false
	var used := {}
	for h in hits:
		var under: float = h.a if h.gap < 0 else h.b
		var over: float = h.b if h.gap < 0 else h.a
		for row in anchors.size():
			if distance_on_ring(under,anchors[row][0],n) < 0.02 and distance_on_ring(over,anchors[row][1],n) < 0.02:
				h.id = row
		if not h.has("id") or used.has(h.id): return false
		used[h.id] = true
	return true

# Each aligned endpoint moves by at most radius along the material ring.
# Their sum modulo n moves by at most twice that, including when the two
# endpoints exchange order at the seam. Bucket width exceeds this bound.
static func material_index(hits: Array, n: int) -> Array:
	var bins := maxi(1, floori(n/5.0))
	var index := []
	for i in bins: index.append([])
	for h in hits:
		var b := floori((h.a+h.b)*bins/n) % bins
		index[b].append(h)
		if bins > 1: index[(b+1)%bins].append(h)
		if bins > 2: index[(b+bins-1)%bins].append(h)
	return index

# New projected intersections during drag get fresh IDs. Never give a
# surviving row to two candidates, or guess between two possible parents.
static func track(before: Array, after: Array, n: int, next: int) -> int:
	var used := {}
	var index := material_index(before, n)
	for y in after:
		if absf(y.gap) < 0.25: return -1
		for x in index[floori((y.a+y.b)*index.size()/n) % index.size()]:
			var direction := alignment(x,y,n,1.25)
			if direction == 0 or x.turn != direction*y.turn: continue
			if y.has("id") or used.has(x.id) or x.gap*y.gap*direction <= 0: return -1
			y.id = x.id
			used[x.id] = true
		if not y.has("id"):
			y.id = next
			next += 1
	return next

# Observation never writes to bodies. Keep a material ID only for a unique
# correspondence in both directions, including when its signed depth changes.
# Ambiguous projections retire their old IDs without cancelling the gesture.
static func observe(before: Array, after: Array, n: int, next: int) -> int:
	var index := material_index(before,n)
	var counts := {}
	for y in after:
		var matches := 0
		for x in index[floori((y.a+y.b)*index.size()/n) % index.size()]:
			var direction := alignment(x,y,n,1.25)
			if direction == 0 or x.turn != direction*y.turn: continue
			counts[x.id] = counts.get(x.id,0)+1
			y.id = x.id
			matches += 1
		if matches != 1: y.erase("id")
	for y in after:
		if not y.has("id") or counts[y.id] != 1:
			y.id = next
			next += 1
	return next

static func one_flip(before: Array, after: Array, selected: int, n: int) -> bool:
	if before.size() != after.size() or selected < 0 or selected >= before.size(): return false
	var used := {}
	var index := material_index(after, n)
	for i in before.size():
		var x: Dictionary = before[i]
		var found := false
		for y in index[floori((x.a+x.b)*index.size()/n) % index.size()]:
			if x.xy.distance_to(y.xy) > 2.0: continue
			var direction := alignment(x,y,n,2.2)
			if direction == 0: continue
			if found or used.has(y.a) or x.turn != direction*y.turn: return false
			if absf(x.gap) < 0.5 or absf(y.gap) < 0.5: return false
			if (x.gap*y.gap*direction < 0) != (i == selected): return false
			if x.has("id") and y.get("id",x.id) != x.id: return false
			found = true
			used[y.a] = true
		if not found: return false
	return true

# Independent signed traversal check for a freshly imported or retried PD.
static func matches(pd: Array, hits: Array, n: int, row_ids: Array = []) -> bool:
	if hits.size() != pd.size(): return false
	if hits.is_empty(): return row_ids.is_empty()
	var ports := {}
	for i in pd.size():
		for j in 4:
			var label = pd[i][j]
			if not ports.has(label): ports[label] = []
			ports[label].append(Vector2i(i,j))
	var visits := []
	for i in hits.size():
		var h: Dictionary = hits[i]
		if absf(h.gap) < 0.5: return false
		for side in ["a","b"]:
			var t: float = h[side]
			visits.append([t if t < n-1.5 else t-n, i, (side == "a") == (h.gap > 0)])
	visits.sort_custom(func(a,b): return a[0] < b[0])
	var here := Vector2i.ZERO
	var pairs := {}
	var under := {}
	var over := {}
	for visit in visits:
		if pairs.get(here.x, visit[1]) != visit[1]: return false
		pairs[here.x] = visit[1]
		if (here.y % 2 == 1) != visit[2]: return false
		if visit[2]: over[here.x] = here.y
		else: under[here.x] = here.y
		var out := Vector2i(here.x,(here.y+2)%4)
		var edge: Array = ports[pd[out.x][out.y]]
		here = edge[1] if edge[0] == out else edge[0]
	if here != Vector2i.ZERO or under.size() != pd.size() or over.size() != pd.size(): return false
	for row in pairs:
		var h: Dictionary = hits[pairs[row]]
		var expected: int = row if row_ids.is_empty() else row_ids[row]
		if h.has("id") and h.id != expected:
			printerr("PD row ",row," tracked as ",h.id," material=",h.a,",",h.b)
			return false
		var turn: float = -h.turn if h.gap > 0 else h.turn
		if (posmod(over[row]-under[row],4) == 1) != (turn > 0): return false
	return true

# Swap keeps the entire XY projection fixed. A regular crossing therefore
# has a linear height gap whose endpoints one_flip checks. For parallel
# edges omitted by the determinant cutoff, reject overlapping swept boxes.
static func vertical_safe(before: PackedVector3Array, after: PackedVector3Array) -> bool:
	var n := before.size()
	if n != after.size(): return false
	for i in n:
		var k := (i+1)%n
		var a := before[i]
		var b := before[k]
		if a.x != after[i].x or a.y != after[i].y: return false
		if a.z == after[i].z and b.z == after[k].z: continue
		var u := Vector2(b.x-a.x,b.y-a.y)
		if u.length_squared() < 0.000001: return false
		var low := a.min(b).min(after[i]).min(after[k])
		var high := a.max(b).max(after[i]).max(after[k])
		for j in n:
			if i == j: continue
			var l := (j+1)%n
			var c := before[j]
			var d := before[l]
			if minf(c.x,d.x) > high.x or maxf(c.x,d.x) < low.x: continue
			if minf(c.y,d.y) > high.y or maxf(c.y,d.y) < low.y: continue
			var v := Vector2(d.x-c.x,d.y-c.y)
			if absf(u.cross(v)) >= 0.00001: continue
			if k == j or l == i:
				if u.dot(v) <= 0: return false
				continue
			var bottom := minf(minf(c.z,d.z),minf(after[j].z,after[l].z))
			var top := maxf(maxf(c.z,d.z),maxf(after[j].z,after[l].z))
			if bottom <= high.z and top >= low.z: return false
	return true
