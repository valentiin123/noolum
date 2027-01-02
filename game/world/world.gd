extends Node3D
## noolum: the open world. Desktop arguments after "--":
## --shots=DIR --views=a,b  renders stills of the listed viewpoints and quits.

const Stream := preload("res://world/stream.gd")
const Flora := preload("res://world/flora.gd")
const Daylight := preload("res://world/daylight.gd")
const Ambience := preload("res://world/ambience.gd")
const Hero := preload("res://world/hero.gd")
const Controls := preload("res://world/controls.gd")
const Hud := preload("res://world/hud.gd")

const GREAT_TREE := Vector2(-24.0, -46.0)

## Render scale, upscaled by MetalFX where the device has it.
const QUALITY := [
	{"name": "Éco (30 i/s)", "scale": 0.5, "msaa": Viewport.MSAA_DISABLED, "shadow": 40.0, "atlas": 1024, "mirror": false, "glow": false, "fps": 30, "grass": 12.0, "tree_near": 24.0, "tree_mid": 56.0},
	{"name": "Fluide", "scale": 0.5, "msaa": Viewport.MSAA_2X, "shadow": 45.0, "atlas": 2048, "mirror": true, "glow": false, "fps": 60, "grass": 13.0, "tree_near": 26.0, "tree_mid": 60.0},
	{"name": "Équilibré", "scale": 0.59, "msaa": Viewport.MSAA_2X, "shadow": 60.0, "atlas": 2048, "mirror": true, "glow": false, "fps": 60, "grass": 18.0, "tree_near": 36.0, "tree_mid": 72.0},
	{"name": "Beau", "scale": 0.67, "msaa": Viewport.MSAA_2X, "shadow": 80.0, "atlas": 2048, "mirror": true, "glow": true, "fps": 60, "grass": 20.0, "tree_near": 42.0, "tree_mid": 90.0},
	{"name": "Photo", "scale": 1.0, "msaa": Viewport.MSAA_4X, "shadow": 120.0, "atlas": 4096, "mirror": true, "glow": true, "fps": 60, "grass": 26.0, "tree_near": 56.0, "tree_mid": 120.0},
]

# name: hero x, z, camera yaw (deg), pitch (deg), distance, hour
const VIEWS := {
	"depart": [0.0, 0.0, -8.0, 9.0, 5.2, 8.3],
	"lac": [20.0, -14.0, -20.0, 12.0, 6.0, 17.6],
	"rive": [30.0, -17.5, 8.0, 14.0, 4.0, 10.0],
	"arbre": [-14.0, -31.0, 32.0, 2.0, 6.0, 17.2],
	"foret": [-66.0, -36.0, 75.0, 5.0, 4.5, 8.0],
	"heros": [3.0, -3.0, 178.0, 8.0, 1.9, 9.5],
	"crepuscule": [2.0, -10.0, -55.0, 7.0, 6.5, 19.0],
	"nuit": [14.0, -12.0, -25.0, 10.0, 5.5, 22.5],
	"vallee": [60.0, -240.0, -5.0, 6.0, 9.0, 15.5],
}

var _stream := Stream.new()
var _day := Daylight.new()
var _air := Ambience.new()
var _hero := Hero.new()
var _controls := Controls.new()
var _hud := Hud.new()
var _camera := Camera3D.new()
var _core: RefCounted
var _quality := 2
var _yaw := 0.0
var _pitch := 11.0
var _distance := 5.6
var _idle_look := 10.0
var _slow := 0.0
var _auto := true
var _great_tree: MeshInstance3D
var _veil := ColorRect.new()
var _veil_time := 0.0

func _ready() -> void:
	if ClassDB.class_exists(&"LueurCore"):
		_core = ClassDB.instantiate(&"LueurCore")
	if not ClassDB.class_exists(&"WorldGen"):
		var label := Label.new()
		label.text = "Extension Rust absente : le monde ne peut pas être construit."
		label.position = Vector2(60, 60)
		add_child(label)
		print("LUEUR_PROOF rust=MISSING")
		set_process(false)
		return
	_globals()
	add_child(_day)
	add_child(_stream)
	_stream.meshes = _build_meshes()
	_stream.terrain_material = _terrain_material()
	_stream.water_material = _water_material()
	add_child(_air)
	_air.water_material = _stream.water_material
	add_child(_hero)
	_hero.position = Vector3(0.0, _stream.height(0.0, 0.0), 0.0)
	_camera.far = 9000.0
	_camera.near = 0.15
	_camera.attributes = null
	add_child(_camera)
	var overlay := CanvasLayer.new()
	add_child(overlay)
	var vignette := ColorRect.new()
	vignette.set_anchors_preset(Control.PRESET_FULL_RECT)
	vignette.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vignette.material = Flora.shader_material("vignette")
	overlay.add_child(vignette)
	overlay.add_child(_controls)
	_veil.set_anchors_preset(Control.PRESET_FULL_RECT)
	_veil.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_veil.color = Color(0.090196, 0.078431, 0.188235)
	overlay.add_child(_veil)
	if ClassDB.class_exists(&"DeviceProbe"):
		_hud.probe = ClassDB.instantiate(&"DeviceProbe")
	add_child(_hud)
	_hud.quality_pressed.connect(func() -> void:
		_auto = false
		_set_quality((_quality + 1) % QUALITY.size()))
	_hud.hour_pressed.connect(func() -> void: _day.hour = fposmod(_day.hour + 3.0, 24.0))
	_great_tree = MeshInstance3D.new()
	_great_tree.mesh = _stream.meshes[Stream.Kind.TREES][0][0]
	_great_tree.position = Vector3(GREAT_TREE.x, _stream.height(GREAT_TREE.x, GREAT_TREE.y) - 0.3, GREAT_TREE.y)
	_great_tree.scale = Vector3(2.7, 2.5, 2.7)
	add_child(_great_tree)
	_stream.fixed_trunks.append(Vector3(GREAT_TREE.x, GREAT_TREE.y, 1.5))
	_set_quality(_quality)

	var shots := ""
	var views: PackedStringArray = VIEWS.keys()
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--shots="):
			shots = arg.get_slice("=", 1)
		elif arg.begins_with("--views="):
			views = arg.get_slice("=", 1).split(",")
	_place_camera(1.0)
	print("LUEUR_PROOF rust=OK target=%s" % _core.build_target())
	if not shots.is_empty():
		_render_stills(shots, views)

func _globals() -> void:
	var noise := FastNoiseLite.new()
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.012
	noise.fractal_octaves = 4
	var image := noise.get_seamless_image(512, 512)
	image.generate_mipmaps()
	RenderingServer.global_shader_parameter_set(&"noise_tex", ImageTexture.create_from_image(image))
	var wind := Vector2(0.86, 0.5).normalized()
	RenderingServer.global_shader_parameter_set(&"wind_dir", wind)
	RenderingServer.global_shader_parameter_set(&"wind_strength", 1.0)

func _terrain_material() -> ShaderMaterial:
	var params := {}
	for name: String in ["meadow", "forest", "rock", "sand", "snow"]:
		params[name + "_albedo"] = Flora.tex(name + "_albedo.jpg")
		params[name + "_normal"] = Flora.tex(name + "_normal.jpg")
	return Flora.shader_material("terrain", params)

func _water_material() -> ShaderMaterial:
	var noise := FastNoiseLite.new()
	noise.frequency = 0.022
	noise.fractal_octaves = 3
	var image := noise.get_seamless_image(512, 512)
	image.convert(Image.FORMAT_RGBA8)
	image.bump_map_to_normal_map(5.0)
	image.generate_mipmaps()
	return Flora.shader_material("water", {"wave_normal": ImageTexture.create_from_image(image)})

func _rock(model: String, target: int, radius: float) -> ArrayMesh:
	var path := "res://assets/world/models/%s/%s.gltf" % [model, model]
	var textures := Flora.model_textures(path)
	var material := Flora.shader_material("rock", {"albedo_tex": textures[0], "normal_tex": textures[1],
			"moss_albedo": Flora.tex("forest_albedo.jpg")})
	return Flora.model(path, target, radius, material)

func _build_meshes() -> Dictionary:
	var out := {}
	var grass := Flora.shader_material("grass", {"fade_out_start": 13.0, "fade_out_end": 21.0})
	var near := Flora.grass_clump(11, 2, 0.43, 0.023, 0.25, 1)
	near.surface_set_material(0, grass)
	out[Stream.Kind.GRASS_NEAR] = [near]
	var far_material := Flora.shader_material("grass", {"fade_in_start": 12.0, "fade_in_end": 21.0,
			"fade_out_start": 62.0, "fade_out_end": 82.0})
	var far := Flora.grass_clump(9, 1, 0.46, 0.055, 0.55, 2)
	far.surface_set_material(0, far_material)
	out[Stream.Kind.GRASS_FAR] = [far]
	var petals := Flora.shader_material("flower")
	var flowers := []
	for i in 4:
		var mesh := Flora.flower(i)
		mesh.surface_set_material(0, petals)
		flowers.append(mesh)
	out[Stream.Kind.FLOWERS] = flowers

	var trees := []
	var barks := ["bark_oak", "bark_pine", "bark_oak"]
	var cards := ["leaves_oak", "leaves_pine", "leaves_birch"]
	var leaf_tints := [Color(0.92, 1.0, 0.85), Color(0.85, 1.05, 1.0), Color(1.15, 1.12, 0.8)]
	var bark_tints := [Color(1.0, 0.95, 0.9), Color(0.95, 0.85, 0.8), Color(2.2, 2.15, 2.05)]
	for i in 3:
		var bark := Flora.shader_material("bark", {"albedo_tex": Flora.tex(barks[i] + "_albedo.jpg"),
				"normal_tex": Flora.tex(barks[i] + "_normal.jpg"), "tint": bark_tints[i]})
		var leaves := Flora.shader_material("foliage", {"leaves": Flora.tex(cards[i] + ".png"), "tint": leaf_tints[i]})
		var lods: Array = Flora.tree(i, bark, leaves)
		var far_tree := Flora.impostor(self, lods[0], Flora.tex(barks[i] + "_albedo.jpg"), Flora.tex(cards[i] + ".png"))
		trees.append([lods[0], lods[1], far_tree])
	out[Stream.Kind.TREES] = trees

	out[Stream.Kind.ROCKS] = [_rock("namaqualand_boulder_03", 700, 1.0), _rock("rock_09", 600, 1.0),
			_rock("rock_07", 500, 1.0), _rock("rock_07", 60, 1.0)]

	var fern_path := "res://assets/world/models/fern_02/fern_02.gltf"
	var fern_textures := Flora.model_textures(fern_path)
	var fern := Flora.shader_material("foliage", {"leaves": Flora.tex("fern.png"), "tint": Color(1.05, 1.1, 0.9), "sway": 0.5})
	var fern_mesh := Flora.model(fern_path, 500, 0.6, fern)
	var bush := Flora.bush(Flora.shader_material("foliage", {"leaves": Flora.tex("leaves_bush.png"),
			"tint": Color(0.75, 0.85, 0.7), "sway": 0.6}))
	var reeds := Flora.grass_clump(16, 4, 1.15, 0.03, 0.28, 5)
	reeds.surface_set_material(0, Flora.shader_material("grass", {"fade_out_start": 40.0, "fade_out_end": 54.0}))
	out[Stream.Kind.UNDERGROWTH] = [fern_mesh, bush, reeds]
	return out

func _set_quality(index: int) -> void:
	_quality = index
	var q: Dictionary = QUALITY[index]
	var view := get_viewport()
	var device := RenderingServer.get_rendering_device()
	var mode := Viewport.SCALING_3D_MODE_BILINEAR
	if q.scale < 1.0 and device and device.has_feature(RenderingDevice.SUPPORTS_METALFX_SPATIAL):
		mode = Viewport.SCALING_3D_MODE_METALFX_SPATIAL
	view.scaling_3d_mode = mode
	view.scaling_3d_scale = q.scale
	view.msaa_3d = q.msaa
	view.mesh_lod_threshold = 2.0
	RenderingServer.directional_shadow_atlas_set_size(q.atlas, true)
	_day.sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	_day.sun.directional_shadow_split_1 = 0.18
	_day.sun.directional_shadow_max_distance = q.shadow
	_day.environment.glow_enabled = q.glow
	_stream.layers[Stream.Kind.GRASS_NEAR].radius = q.grass
	_stream.tree_near = q.tree_near
	_stream.tree_mid = q.tree_mid
	var near_material: ShaderMaterial = _stream.meshes[Stream.Kind.GRASS_NEAR][0].surface_get_material(0)
	near_material.set_shader_parameter("fade_out_start", q.grass - 5.0)
	near_material.set_shader_parameter("fade_out_end", q.grass + 3.0)
	var far_material: ShaderMaterial = _stream.meshes[Stream.Kind.GRASS_FAR][0].surface_get_material(0)
	far_material.set_shader_parameter("fade_in_start", q.grass - 6.0)
	far_material.set_shader_parameter("fade_in_end", q.grass + 3.0)
	_air.reflections = q.mirror
	var cap: int = q.fps
	if cap >= 60 and DisplayServer.screen_get_refresh_rate() <= 61.0:
		cap = 0
	Engine.max_fps = cap
	_hud.quality_name = q.name + (" · MetalFX" if mode == Viewport.SCALING_3D_MODE_METALFX_SPATIAL else "")
	_hud.reset()

func _forward() -> Vector3:
	return Vector3(-sin(_yaw), 0.0, -cos(_yaw))

func _place_camera(k: float) -> void:
	var pitch := deg_to_rad(_pitch)
	var target := _hero.position + Vector3(0.0, 0.85 if _distance > 3.0 else 0.45, 0.0)
	var eye := target - _forward() * cos(pitch) * _distance + Vector3.UP * sin(pitch) * _distance
	var free: float = _stream.clear_fraction(target, eye)
	# Blocked by a trunk: come closer and climb, keeping some distance.
	if free < 0.999:
		var lift := pitch + (1.0 - free) * 0.7
		var reach := _distance * maxf(free, 0.6)
		eye = target - _forward() * cos(lift) * reach + Vector3.UP * sin(lift) * reach
	eye.y = maxf(eye.y, maxf(_stream.height(eye.x, eye.z), 0.0) + 0.45)
	_camera.position = eye if k >= 1.0 else _camera.position.lerp(eye, k)
	_camera.look_at(target + _forward() * 1.5 * clampf(_camera.position.distance_to(target) / maxf(0.1, _distance), 0.0, 1.0))

func _process(delta: float) -> void:
	var step := minf(delta, 0.05)
	var turn: float = _controls.take_turn()
	_yaw += turn
	_idle_look = 0.0 if turn != 0.0 else _idle_look + step
	var input := _controls.vector()
	var right := Vector3(-_forward().z, 0.0, _forward().x)
	var wish := right * input.x - _forward() * input.y
	if _controls.take_jump():
		_hero.jump()
	_hero.step(step, wish, _controls.gliding, _stream)
	# The camera drifts behind a moving hero when it is left alone.
	if wish.length() > 0.2 and _idle_look > 1.5 and input.y < 0.5:
		_yaw = lerp_angle(_yaw, atan2(-wish.x, -wish.z), step * 0.6)
	_place_camera(1.0 - exp(-step * 14.0))
	_update_world(step)
	if _veil.visible:
		_veil_time += step
		if (_veil_time > 0.6 and not _stream.busy()) or _veil_time > 6.0 or _veil.modulate.a < 1.0:
			_veil.modulate.a -= step * 1.4
			_veil.visible = _veil.modulate.a > 0.0

func _update_world(step: float) -> void:
	var hero := _hero.position
	RenderingServer.global_shader_parameter_set(&"hero_pos", hero)
	_day.apply(step)
	_stream.update(hero)
	var forest: float = _stream.gen.cover(hero.x, hero.z).r
	var near_great := 1.0 - smoothstep(10.0, 26.0, Vector2(hero.x, hero.z).distance_to(GREAT_TREE))
	_hero.ground_shadow(_stream)
	_air.update(hero, _camera, _day.night, _day.shaft_strength(), maxf(forest, near_great), _stream)
	var view := get_viewport().get_visible_rect().size
	var aspect := view.x / maxf(1.0, view.y)
	_camera.fov = clampf(remap(aspect, 4.0 / 3.0, 19.5 / 9.0, 58.0, 49.0), 49.0, 58.0)
	_hud.hour = _day.hour
	_hud.proof = "Rust (%s)" % _core.build_target()
	# Automatic mode steps down when the frame rate does not hold.
	if _auto and _quality > 1 and Engine.get_frames_drawn() > 600:
		var hot: bool = _hud.probe != null and _hud.probe.thermal_state() >= 2
		_slow = _slow + step if hot or Engine.get_frames_per_second() < 52 else maxf(0.0, _slow - step)
		if _slow > 5.0:
			_slow = 0.0
			_set_quality(_quality - 1)

func _render_stills(dir: String, views: PackedStringArray) -> void:
	set_process(false)
	_auto = false
	_day.running = false
	_hud.visible = false
	_veil.visible = false
	var view := get_viewport()
	# Software rendering is slow: stream with 3D switched off, then draw few frames.
	view.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
	view.scaling_3d_scale = 1.0
	_stream.apply_budget = 400
	for name in views:
		var v: Array = VIEWS[name]
		var start := Time.get_ticks_msec()
		_hero.position = Vector3(v[0], _stream.height(v[0], v[1]), v[1])
		_yaw = deg_to_rad(v[2])
		_pitch = v[3]
		_distance = v[4]
		_day.hour = v[5]
		_hero.rotation.y = _yaw + (PI if name == "heros" else 0.0)
		_place_camera(1.0)
		view.disable_3d = true
		_air.reflections = false
		var frames := 0
		while frames < 3000:
			_update_world(0.0)
			await get_tree().process_frame
			frames += 1
			if frames > 8 and not _stream.busy():
				break
			OS.delay_msec(5)
		print("LOADED %s %.1f s" % [name, (Time.get_ticks_msec() - start) / 1000.0])
		view.disable_3d = false
		_air.reflections = true
		for i in 5:
			_update_world(0.0)
			await get_tree().process_frame
			print("FRAME %d %.1f s" % [i, (Time.get_ticks_msec() - start) / 1000.0])
		await RenderingServer.frame_post_draw
		view.get_texture().get_image().save_png("%s/%s.png" % [dir, name])
		var tris := 0
		var draws := 0
		for type in [Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_TYPE_SHADOW]:
			tris += view.get_render_info(type, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME)
			draws += view.get_render_info(type, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME)
		print("SHOT %s tris=%d draws=%d" % [name, tris, draws])
		if "--breakdown" in OS.get_cmdline_user_args():
			for group: String in ["terrain", "kind0", "kind1", "kind2", "kind3", "kind4", "kind5"]:
				var nodes := get_tree().get_nodes_in_group(group).filter(func(n: Node3D) -> bool: return n.visible)
				for n: Node3D in nodes:
					n.visible = false
				for i in 2:
					await get_tree().process_frame
				await RenderingServer.frame_post_draw
				var t := 0
				var d := 0
				for type in [Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_TYPE_SHADOW]:
					t += view.get_render_info(type, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME)
					d += view.get_render_info(type, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME)
				print("WITHOUT %s: -%d tris, -%d draws" % [group, tris - t, draws - d])
				for n: Node3D in nodes:
					n.visible = true
	get_tree().quit()
