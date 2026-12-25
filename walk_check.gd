extends RefCounted

# Exercise the same seed grid as router/survey.py on the live board.
# Each trial starts from a clean example. There is no replay state injection.
var board
var driver
var failures := 0

func trial(size: int, seed_value: int) -> String:
	# A negative test seed measures the original fixture without a redraw.
	await board.generate("example",size)
	if not board.last_load_ok: return "source " + board.message.text
	if seed_value >= 0:
		await board.generate("redraw",seed_value,{"steps":4})
		if not board.last_load_ok: return "redraw " + board.message.text
	var rope = board.rope
	if board.layout.moves.size() != (4 if seed_value >= 0 else 0) or rope.violations != 0: return "walk or startup"
	var state: Dictionary = driver.observe()
	var swapped := false
	for id in state.available.swap:
		var swap: Dictionary = await driver.perform({"op":"swap","id":id})
		if swap.ok:
			swapped = true
			break
	if not swapped or rope.swaps != 1 or not driver.healthy: return "no playable Swap"
	state = driver.observe()
	var chosen := -1
	var farthest := -INF
	for i in state.available.drag:
		var x: float = state.bodies[i][0]
		if x > farthest:
			chosen = i
			farthest = x
	if chosen < 0: return "no visible grab point"
	var start: Vector3 = rope.bodies[chosen].position
	var drag: Dictionary = await driver.perform({"op":"drag","body":chosen,"delta":[-0.8,0.35],"ticks":20})
	if not drag.ok or not driver.healthy: return "drag " + drag.reason
	if start.distance_to(rope.bodies[chosen].position) <= 0.1: return "no displacement"
	if rope.swaps != 1 or rope.held != -1 or rope.max_link() >= 1.65: return "post-drag state"
	return ""

func large() -> void:
	var passed := 0
	var maximum := 0
	var attempts := 0
	var total := 0
	for size in range(25,65):
		var seeds := [-1]
		if size in [25,32,40,47,48,56,60,62,63]:
			seeds.append_array([0,1,2,3])
		for s in seeds:
			var start := Time.get_ticks_msec()
			var error := await trial(size,s)
			total += 1
			if not error.is_empty():
				printerr("STRESS FAIL source=",size," seed=",s," ",error)
				failures += 1
				continue
			passed += 1
			attempts += int(board.layout.attempt)
			maximum = maxi(maximum,board.rope.bodies.size())
			print("LARGE source=",size," seed=",s," rows=",board.layout.pd.size(),
				" bodies=",board.rope.bodies.size()," attempts=",board.layout.attempt,
				" elapsed_ms=",Time.get_ticks_msec()-start)
	print("STRESS_RESULT passed=",passed," total=",total," failures=",failures,
		" max_bodies=",maximum," path_attempts=",attempts)
	board.get_tree().quit(0 if failures == 0 and passed == 76 else 1)

func run(owner, stress := false) -> void:
	board = owner
	driver = preload("res://experiment.gd").new()
	driver.board = board
	if stress:
		await large()
		return
	var passed := 0
	for n in [3,5,10,13]:
		var accepted := 0
		var counts := {}
		for s in 32:
			var error := await trial(n,s)
			if not error.is_empty():
				printerr("WALK FAIL size=",n," seed=",s," ",error)
				failures += 1
			else:
				accepted += 1
				var rows: int = board.layout.pd.size()
				counts[rows] = counts.get(rows,0)+1
			if (s+1)%8 == 0: print("WALK progress=",n,"/",s+1," accepted=",accepted)
		passed += accepted
		print("WALK size=",n," passed=",accepted," rows=",counts)
	print("WALK_RESULT passed=",passed," failures=",failures)
	board.get_tree().quit(0 if failures == 0 and passed == 128 else 1)
