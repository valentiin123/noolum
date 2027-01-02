extends CanvasLayer
## On-screen measurements, the 10 minute heat run, and the per-element cost sweep.
## Thresholds come from docs/tech/perf.md; change them there first.

signal tier_pressed
signal restart_pressed
signal sweep_pressed

const WARMUP := 10.0
const RUN_MINUTES := 10
const THERMAL := ["nominal", "fair", "SERIOUS", "CRITICAL"]

## Seconds in one "minute" of the run; shortened only by desktop tests.
var minute_length := 60.0
var probe: RefCounted
var tier_name := ""
var tier_is_reference := true
var script_ms := 0.0
var render_info := ""
var proof := ""
var sweeping := false
var sweep_done := false

var _viewport_rid: RID
var _hud: Control
var _label: Label
var _grid: GridContainer
var _tier_button: Button
var _verdict: Label
var _last_usec := 0
var _elapsed := 0.0
var _interrupted := false
var _minutes: Array[Dictionary] = []
var _bucket := {}
var _total := {}
var _window := {}
var _shown := {}
var _refresh := 0.0

func _ready() -> void:
	_viewport_rid = get_viewport().get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(_viewport_rid, true)
	_build_hud()
	restart()

func restart() -> void:
	_elapsed = 0.0
	_interrupted = false
	_minutes.clear()
	_bucket = new_stats()
	_total = new_stats()
	_window = new_stats()
	_shown = {}
	_last_usec = 0
	if _verdict:
		_verdict.text = ""
		_show_table([])

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_interrupted = true
	if what == NOTIFICATION_APPLICATION_RESUMED or what == NOTIFICATION_APPLICATION_FOCUS_IN:
		_last_usec = 0

static func new_stats() -> Dictionary:
	return {"frames": 0, "time": 0.0, "worst": 0.0, "late": 0, "gpu": 0.0, "gpu_frames": 0,
			"cpu": 0.0, "thermal": -1, "tris": 0, "draws": 0, "hist": PackedInt32Array()}

static func add_frame(s: Dictionary, ms: float, gpu: float, cpu: float) -> void:
	s.frames += 1
	s.time += ms
	s.worst = maxf(s.worst, ms)
	if ms > 20.0:
		s.late += 1
	if gpu > 0.0:
		s.gpu += gpu
		s.gpu_frames += 1
	s.cpu += cpu
	var hist: PackedInt32Array = s.hist
	if hist.is_empty():
		hist.resize(1001)
	hist[clampi(int(ms * 4.0), 0, 1000)] += 1
	s.hist = hist

static func fps(s: Dictionary) -> float:
	return 1000.0 * s.frames / s.time if s.time > 0.0 else 0.0

static func late_percent(s: Dictionary) -> float:
	return 100.0 * s.late / s.frames if s.frames > 0 else 0.0

static func gpu_ms(s: Dictionary) -> float:
	return s.gpu / s.gpu_frames if s.gpu_frames > 0 else 0.0

static func cpu_ms(s: Dictionary) -> float:
	return s.cpu / s.frames if s.frames > 0 else 0.0

## Frame rate of the slowest 1 % of frames (from 0.25 ms buckets).
static func low_fps(s: Dictionary) -> float:
	var left := maxi(1, int(s.frames * 0.01))
	var hist: PackedInt32Array = s.hist
	for i in range(hist.size() - 1, -1, -1):
		left -= hist[i]
		if left <= 0:
			# The last bucket holds everything above 250 ms.
			return minf(4000.0 / maxf(1.0, i), fps(s))
	return 0.0

func thermal() -> int:
	return probe.thermal_state() if probe else -1

static func thermal_name(state: int) -> String:
	return THERMAL[state] if state >= 0 and state < THERMAL.size() else "n/d"

func _process(delta: float) -> void:
	_apply_safe_area()
	var now := Time.get_ticks_usec()
	var ms := (now - _last_usec) / 1000.0 if _last_usec > 0 else 0.0
	_last_usec = now
	if ms <= 0.0:
		return
	var gpu := RenderingServer.viewport_get_measured_render_time_gpu(_viewport_rid)
	var cpu := RenderingServer.viewport_get_measured_render_time_cpu(_viewport_rid) \
			+ RenderingServer.get_frame_setup_time_cpu() + script_ms
	_elapsed += ms / 1000.0
	add_frame(_window, ms, gpu, cpu)
	if _elapsed > WARMUP and not sweeping and _minutes.size() < RUN_MINUTES:
		add_frame(_bucket, ms, gpu, cpu)
		add_frame(_total, ms, gpu, cpu)
		if _elapsed - WARMUP >= (_minutes.size() + 1) * minute_length:
			_close_minute()
	_refresh += delta
	if _refresh >= 0.5:
		_refresh = 0.0
		_shown = _window
		_window = new_stats()
		_update_text()

func _close_minute() -> void:
	_bucket.thermal = thermal()
	_bucket.tris = _primitives()
	_bucket.draws = _draws()
	_minutes.append(_bucket)
	_bucket = new_stats()
	var rows := [["min", "FPS", "pire ms", ">20 ms", "GPU ms", "CPU ms", "chaleur"]]
	for i in _minutes.size():
		var m := _minutes[i]
		rows.append([str(i + 1), "%.1f" % fps(m), "%.0f" % m.worst, "%.1f %%" % late_percent(m),
				"%.1f" % gpu_ms(m) if m.gpu_frames > 0 else "n/d", "%.1f" % cpu_ms(m), thermal_name(m.thermal)])
	_show_table(rows)
	_save_csv(rows)
	print("PERF_MINUTE %s" % " | ".join(PackedStringArray(rows[-1])))
	if _minutes.size() == RUN_MINUTES:
		_verdict.text = verdict()
		print("PERF_VERDICT %s" % _verdict.text)

## Applies the table of docs/tech/perf.md to the finished run.
func verdict() -> String:
	var failed: PackedStringArray = []
	var grey: PackedStringArray = []
	var invalid: PackedStringArray = []
	var worst := 0.0
	var low := INF
	var late := 0.0
	var hot := -1
	for m in _minutes:
		worst = maxf(worst, m.worst)
		low = minf(low, fps(m))
		late = maxf(late, late_percent(m))
		hot = maxi(hot, m.thermal)
	_judge("FPS", -low, -59.0, -57.0, failed, grey)
	_judge("images >20 ms", late, 1.0, 5.0, failed, grey)
	_judge("pire image", worst, 33.4, 100.0, failed, grey)
	if _total.gpu_frames > 0:
		_judge("GPU", gpu_ms(_total), 10.0, 14.0, failed, grey)
	else:
		grey.append("GPU non mesuré")
	_judge("CPU", cpu_ms(_total), 6.0, 12.0, failed, grey)
	if hot >= 2:
		failed.append("chaleur")
	elif hot < 0:
		grey.append("chaleur inconnue")
	_judge("dérive FPS", fps(_minutes[0]) - fps(_minutes[-1]), 1.0, 3.0, failed, grey)
	if not tier_is_reference:
		invalid.append("palier non Réf")
	if _interrupted:
		invalid.append("app quittée")
	if probe and probe.low_power_mode():
		invalid.append("mode économie")
	if probe and probe.charging():
		invalid.append("en charge")
	if not invalid.is_empty():
		return "ESSAI NON VALABLE : " + ", ".join(invalid)
	if not failed.is_empty():
		return "ÉCHEC : " + ", ".join(failed)
	if not grey.is_empty():
		return "ZONE GRISE : " + ", ".join(grey)
	return "RÉUSSITE (seuils de perf.md)"

static func _judge(label: String, value: float, pass_max: float, fail_above: float,
		failed: PackedStringArray, grey: PackedStringArray) -> void:
	if value > fail_above:
		failed.append(label)
	elif value > pass_max:
		grey.append(label)

func _primitives() -> int:
	var v := get_viewport()
	return v.get_render_info(Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME) \
			+ v.get_render_info(Viewport.RENDER_INFO_TYPE_SHADOW, Viewport.RENDER_INFO_PRIMITIVES_IN_FRAME)

func _draws() -> int:
	var v := get_viewport()
	return v.get_render_info(Viewport.RENDER_INFO_TYPE_VISIBLE, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME) \
			+ v.get_render_info(Viewport.RENDER_INFO_TYPE_SHADOW, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME)

func snapshot() -> Dictionary:
	return {"tris": _primitives(), "draws": _draws()}

func _update_text() -> void:
	var v := get_viewport()
	var shadow_draws := v.get_render_info(Viewport.RENDER_INFO_TYPE_SHADOW, Viewport.RENDER_INFO_DRAW_CALLS_IN_FRAME)
	var run: Dictionary = _total if _total.frames > 0 else _shown
	var gpu := "n/d (voir HUD Metal)" if _shown.gpu_frames == 0 else "%.1f ms" % gpu_ms(_shown)
	var memory := 0.0
	var state := ""
	if probe:
		memory = probe.memory_footprint_bytes() / 1048576.0
		var battery: float = probe.battery_level()
		state = "éco batterie %s · batterie %s%s" % [
				"OUI" if probe.low_power_mode() else "non",
				"%d %%" % roundi(battery * 100.0) if battery >= 0.0 else "n/d",
				" (EN CHARGE)" if probe.charging() else ""]
	var lines := PackedStringArray([
		"noolum · essai de charge · palier %s · %s" % [tier_name, render_info],
		"FPS moyen %.1f · 1 %% bas %.0f · pire image %.1f ms · >20 ms %.1f %%" % [
				fps(run), low_fps(run), run.worst, late_percent(run)],
		"Instant %.0f i/s · GPU %s · CPU %.1f ms (dont scripts %.1f)" % [fps(_shown), gpu, cpu_ms(_shown), script_ms],
		"Appels de dessin %d (dont ombres %d) · triangles %d k" % [_draws(), shadow_draws, roundi(_primitives() / 1000.0)],
		"Chaleur iOS : %s · mémoire %s · %s" % [thermal_name(thermal()),
				"%.0f Mo" % memory if memory > 0.0 else "n/d", state],
		"%s · %s%s" % [_clock(), proof, " · interrompu" if _interrupted else ""],
	])
	_label.text = "\n".join(lines)

func _clock() -> String:
	if sweeping:
		return "BILAN terminé (Relancer pour l'essai)" if sweep_done else "BILAN en cours"
	if _elapsed < WARMUP:
		return "chauffe des shaders %.0f s" % (WARMUP - _elapsed)
	var t := int(minf(_elapsed - WARMUP, RUN_MINUTES * minute_length))
	return "essai %02d:%02d / %02d:00" % [t / 60, t % 60, RUN_MINUTES]

func _save_csv(rows: Array) -> void:
	var file := FileAccess.open("user://perf_%s.csv" % tier_name.to_lower().validate_filename(), FileAccess.WRITE)
	if file:
		for row: Array in rows:
			file.store_csv_line(PackedStringArray(row))

func show_sweep(rows: Array) -> void:
	_show_table(rows)

func _show_table(rows: Array) -> void:
	for child in _grid.get_children():
		_grid.remove_child(child)
		child.queue_free()
	_grid.get_parent().visible = not rows.is_empty()
	if rows.is_empty():
		return
	_grid.columns = rows[0].size()
	for row: Array in rows:
		for cell: String in row:
			var label := _make_label(19)
			label.text = cell
			label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
			_grid.add_child(label)

func set_tier_label(text: String) -> void:
	_tier_button.text = "Palier : " + text

func _make_label(size: int) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.9))
	label.add_theme_constant_override("outline_size", 4)
	return label

func _panel(child: Control) -> PanelContainer:
	var panel := PanelContainer.new()
	var box := StyleBoxFlat.new()
	box.bg_color = Color(0.06, 0.05, 0.14, 0.72)
	box.set_corner_radius_all(8)
	box.set_content_margin_all(8)
	panel.add_theme_stylebox_override("panel", box)
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	panel.add_child(child)
	return panel

func _button(text: String, pressed: Signal) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(200, 72)
	button.add_theme_font_size_override("font_size", 22)
	button.focus_mode = Control.FOCUS_NONE
	button.pressed.connect(func() -> void: pressed.emit())
	return button

func _build_hud() -> void:
	_hud = Control.new()
	_hud.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_hud)
	_label = _make_label(21)
	var top := _panel(_label)
	_hud.add_child(top)
	_grid = GridContainer.new()
	_grid.add_theme_constant_override("h_separation", 18)
	_grid.add_theme_constant_override("v_separation", 0)
	var table := _panel(_grid)
	table.visible = false
	_hud.add_child(table)
	table.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
	table.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	table.grow_vertical = Control.GROW_DIRECTION_BEGIN
	var bottom := VBoxContainer.new()
	bottom.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hud.add_child(bottom)
	bottom.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
	bottom.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_verdict = _make_label(24)
	_verdict.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_verdict.custom_minimum_size.x = 640
	bottom.add_child(_verdict)
	var buttons := HBoxContainer.new()
	bottom.add_child(buttons)
	_tier_button = _button("Palier", tier_pressed)
	buttons.add_child(_tier_button)
	buttons.add_child(_button("Relancer 10 min", restart_pressed))
	buttons.add_child(_button("Bilan 2 min", sweep_pressed))

## Keeps the HUD clear of notches and the home indicator; re-read every frame
## because rotation and iPadOS window resizing change it.
func _apply_safe_area() -> void:
	var view := get_viewport().get_visible_rect().size
	var margin := [12.0, 10.0, 12.0, 10.0]
	var window := Vector2(DisplayServer.window_get_size())
	if OS.has_feature("mobile") and window.x > 0.0 and window.y > 0.0:
		var safe := Rect2(DisplayServer.get_display_safe_area())
		var to_view := view / window
		margin[0] += maxf(0.0, safe.position.x) * to_view.x
		margin[1] += maxf(0.0, safe.position.y) * to_view.y
		margin[2] += maxf(0.0, window.x - safe.end.x) * to_view.x
		margin[3] += maxf(0.0, window.y - safe.end.y) * to_view.y
	_hud.position = Vector2(margin[0], margin[1])
	_hud.size = view - Vector2(margin[0] + margin[2], margin[1] + margin[3])
