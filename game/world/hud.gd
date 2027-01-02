extends CanvasLayer
## Discreet measurements: a faint dot in the top right corner opens them.

signal quality_pressed
signal hour_pressed

var probe: RefCounted
var proof := ""
var quality_name := ""
var hour := 0.0

var _root := Control.new()
var _dot := Button.new()
var _panel := VBoxContainer.new()
var _label := Label.new()
var _quality := Button.new()
var _last := 0
var _frames: PackedFloat32Array = PackedFloat32Array()
var _worst := 0.0
var _hitches := 0
var _age := 0.0
var _refresh := 0.0
var _rid: RID

func _ready() -> void:
	_rid = get_viewport().get_viewport_rid()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_dot.flat = true
	_dot.text = "•"
	_dot.focus_mode = Control.FOCUS_NONE
	_dot.custom_minimum_size = Vector2(72, 64)
	_dot.add_theme_font_size_override("font_size", 40)
	_dot.modulate = Color(1, 1, 1, 0.45)
	_dot.pressed.connect(func() -> void: set_open(not _panel.visible))
	_root.add_child(_dot)
	_dot.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
	_dot.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_label.add_theme_font_size_override("font_size", 18)
	_label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.9))
	_label.add_theme_constant_override("outline_size", 5)
	_panel.add_child(_label)
	var row := HBoxContainer.new()
	_panel.add_child(row)
	for entry: Array in [[_quality, quality_pressed], [Button.new(), hour_pressed]]:
		var button: Button = entry[0]
		var pressed: Signal = entry[1]
		button.custom_minimum_size = Vector2(210, 60)
		button.focus_mode = Control.FOCUS_NONE
		button.add_theme_font_size_override("font_size", 20)
		button.pressed.connect(func() -> void: pressed.emit())
		if button != _quality:
			button.text = "Heure +3 h"
		row.add_child(button)
	_root.add_child(_panel)
	set_open(false)

func set_open(open: bool) -> void:
	_panel.visible = open
	RenderingServer.viewport_set_measure_render_time(_rid, open)

func reset() -> void:
	_frames.clear()
	_worst = 0.0
	_hitches = 0
	_age = 0.0

func _process(delta: float) -> void:
	_safe_area()
	var now := Time.get_ticks_usec()
	var ms := (now - _last) / 1000.0 if _last > 0 else 0.0
	_last = now
	if ms <= 0.0:
		return
	_age += ms / 1000.0
	# The first seconds compile shaders and fill the world.
	if _age > 8.0:
		_frames.append(ms)
		if _frames.size() > 600:
			_frames = _frames.slice(_frames.size() - 600)
		_worst = maxf(_worst, ms)
		if ms > 50.0:
			_hitches += 1
			print("HITCH %.1f ms at %.1f s" % [ms, _age])
	_refresh += delta
	if _refresh < 0.5 or not _panel.visible:
		return
	_refresh = 0.0
	_quality.text = "Qualité : " + quality_name
	var sorted := _frames.duplicate()
	sorted.sort()
	var total := 0.0
	for f in sorted:
		total += f
	var fps := 1000.0 * sorted.size() / total if total > 0.0 else 0.0
	var low := 1000.0 / sorted[int((sorted.size() - 1) * 0.99)] if not sorted.is_empty() else 0.0
	var view := get_viewport()
	var tris := 0
	var draws := 0
	for type in [Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_TYPE_SHADOW]:
		tris += view.get_render_info(type, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME)
		draws += view.get_render_info(type, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME)
	var gpu := RenderingServer.viewport_get_measured_render_time_gpu(_rid)
	var cpu := RenderingServer.viewport_get_measured_render_time_cpu(_rid) + RenderingServer.get_frame_setup_time_cpu()
	var lines := PackedStringArray([
		"noolum 0.3.0 · %s · 3D %d×%d" % [quality_name,
				int(DisplayServer.window_get_size().x * view.scaling_3d_scale),
				int(DisplayServer.window_get_size().y * view.scaling_3d_scale)],
		"FPS %.1f · 1 %% bas %.0f · pire %.0f ms · à-coups > 50 ms : %d" % [fps, low, _worst, _hitches],
		"GPU %s · CPU %.1f ms · %d appels · %d k triangles" % [
				"%.1f ms" % gpu if gpu > 0.0 else "n/d", cpu, draws, tris / 1000],
		"%s · %02d:%02d" % [proof, int(hour), int(fmod(hour, 1.0) * 60.0)],
	])
	if probe:
		lines.append("chaleur %s · mémoire %.0f Mo" % [["nominale", "correcte", "SÉRIEUSE", "CRITIQUE"][clampi(probe.thermal_state(), 0, 3)],
				probe.memory_footprint_bytes() / 1048576.0])
	_label.text = "\n".join(lines)

func _safe_area() -> void:
	var view := get_viewport().get_visible_rect().size
	var margin := [10.0, 8.0, 10.0, 8.0]
	var window := Vector2(DisplayServer.window_get_size())
	if OS.has_feature("mobile") and window.x > 0.0:
		var safe := Rect2(DisplayServer.get_display_safe_area())
		var k := view / window
		margin = [10.0 + maxf(0.0, safe.position.x) * k.x, 8.0 + maxf(0.0, safe.position.y) * k.y,
				10.0 + maxf(0.0, window.x - safe.end.x) * k.x, 8.0 + maxf(0.0, window.y - safe.end.y) * k.y]
	_root.position = Vector2(margin[0], margin[1])
	_root.size = view - Vector2(margin[0] + margin[2], margin[1] + margin[3])
