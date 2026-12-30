extends Node3D

var state := {"scene":"menu", "version":"0.1.0", "paused":false, "seed":1}
var callbacks: Array = []
var web_bridge

func _ready() -> void:
	setup_web()
	publish()
	var args := OS.get_cmdline_user_args()
	var i := args.find("--ga-smoke")
	if i >= 0 and i + 1 < args.size():
		smoke.call_deferred(args[i+1])

func load_data(path: String) -> Variant:
	return JSON.parse_string(FileAccess.get_file_as_string("res://data/" + path))

func reset(seed_: int = 1) -> void:
	state.seed = seed_
	state.scene = "play"
	state.paused = false
	publish()

func pause() -> void:
	if state.scene == "play": state.paused = true
	publish()

func resume() -> void:
	state.paused = false
	publish()

func setup_web() -> void:
	if not OS.has_feature("web"): return
	JavaScriptBridge.eval("window.__GAME__={ready:false,state(){return JSON.parse(this.snapshot)}}", true)
	web_bridge = JavaScriptBridge.get_interface("window").__GAME__
	callbacks = [
		JavaScriptBridge.create_callback(func(_a): reset(state.seed)),
		JavaScriptBridge.create_callback(func(a): reset(int(a[0]) if a.size() else 1)),
		JavaScriptBridge.create_callback(func(_a): pause()),
		JavaScriptBridge.create_callback(func(_a): resume())]
	web_bridge.start = callbacks[0]
	web_bridge.reset = callbacks[1]
	web_bridge.pause = callbacks[2]
	web_bridge.resume = callbacks[3]

func publish() -> void:
	if OS.has_feature("web"):
		web_bridge.snapshot = JSON.stringify(state)
		web_bridge.scene = state.scene
		web_bridge.paused = state.paused
		web_bridge.version = state.version
		web_bridge.ready = true

func smoke(path: String) -> void:
	var checks := {}
	checks.ready = get_viewport().get_camera_3d() != null and state.scene == "menu"
	reset()
	checks.start = state.scene == "play"
	pause()
	checks.pause = state.paused
	resume()
	checks.resume = not state.paused
	reset(7)
	checks.reset = state.seed == 7 and not state.paused
	var ok := not checks.values().has(false)
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file:
		file.store_string(JSON.stringify({"ok":ok,"checks":checks}))
		file.close()
	else:
		ok = false
	get_tree().quit(0 if ok else 1)
