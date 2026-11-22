# Function contract table (P0.1-1)

One row per name in `function-inventory.txt` (29 module functions + 75 MonoPC methods).
Evidence = line number in `strings-inventory.txt` (S-nn) whose Chinese docstring was
translated to English meaning here, or `inferred` when no docstring evidence exists.
Group A = spec.md §3.1 (headless core), Group B = §3.2 (UI/orchestration).

## A. Module-level functions — headless core (§3.1, 29)

| name | purpose | inputs -> outputs | backing evidence | spec |
|---|---|---|---|---|
| read_raw_info | Read machine-readable RAW metadata | raw path -> dict of raw metadata | inferred from name; companion of S-17/S-89 | §3.1 |
| read_raw_exif | Read EXIF from RAW as piexif-format dict (None on failure) | raw path -> piexif dict \| None | S-89 (read EXIF from RAW, piexif dict; None on failure); S-119 (convert exifread IfdTag.values to piexif format) | §3.1, §4 |
| read_shot_datetime | Read user-friendly shooting info for UI (empty dict if exifread missing/fails) | raw path -> friendly dict | S-17 (friendly dict for UI display); S-137 (shutter: >=1s as decimal, <1s as 1/N) | §3.1, §7 |
| extract_embedded_thumb | Pull embedded preview out of RAW | raw path -> thumbnail image | inferred from name; matches §8 thumbnail workflow | §3.1 |
| save_jpg_with_exif | Save JPG, inject EXIF if provided | ndarray/PIL + path + exif_dict\|None -> file on disk | S-113 (save JPG + inject EXIF; skip if None) | §3.1, §4 |
| save_tiff_with_exif | Save TIFF, inject EXIF if provided | ndarray + path + exif_dict\|None -> file on disk | S-109 (save TIFF + inject EXIF; skip if None) | §3.1, §4 |
| tiff_is_denoised | Detect whether a TIFF was already denoised (skip in batch) | tiff path -> bool | inferred from name; pairs with load_noise/denoise workflow S-51 | §3.1, §7 |
| load_raw_linear | Decode RAW via rawpy to linear float at full resolution | raw path -> linear float array (raw space, unrotated) | inferred from name; S-7/S-41 name the raw space it produces; spec §2 rawpy | §3.1, §6 |
| _orient_linear | Apply EXIF orientation 1..8 (rotate/flip) to image and colors array | img, colors, orientation -> oriented img, colors | S-99 (sync rotate/flip of img and colors per EXIF orientation 1..8) | §3.1, §6 |
| downsample_block | Block-mean downsample to about max_w wide for preview, vectorized | linear array + max_w -> smaller preview array | S-81 (block-mean downsample to ~max_w, all uint/float vectorized) | §3.1, §6 |
| build_gamma_lut | Gamma curve LUT (sRGB presets + fine value, default 2.222) | gamma params -> 256/65536-entry LUT | inferred from name; spec §4 gamma presets | §3.1, §4 |
| build_tone_lut | H&D characteristic-curve LUT: 45% linear + 55% smoothstep(S), +1.8% base fog | S param -> LUT | S-53 (H&D curve LUT: 45% linear + 55% smoothstep(S), add 1.8% film-base fog) | §3.1, §4 |
| film_curve | Apply a look's tone curve to samples (helper for film rendering/samples) | values/array + curve params -> mapped values | inferred from name; §3.1 chains it with film_* | §3.1, §4 |
| film_halation | Bloom: bright-pixel mask -> 1/8 scale -> Gaussian blur -> upscale -> add | image -> image with halation | S-13 (highlight bloom: bright mask to 1/8 scale, Gaussian blur, upscale, overlay — low-freq, cheap) | §3.1, §4 |
| film_grain | r61 silver-halide grain: deterministic integer-hash dither, ±15 quantized × grain/125 | array + grain amount -> array + noise | S-39 (r61 silver grain: deterministic integer-hash dither, ±15 quantization × grain/125, no rand) | §3.1, §4 |
| apply_grain | Two-layer silver grain: 55% fine + 45% crystal clumps (coarse at 3× scale, bilinear upscale) | image + grain amount -> image | S-23 (double-layer silver grain: 55% fine + 45% crystal clumps, 3× scale bilinear upscale) | §3.1, §4 |
| _film_hash | Deterministic integer-hash noise to [-1,1] (no RNG; reproducible preview/batch; cached per size) | (x,y[,seed], size) -> [-1,1] noise | S-19 (deterministic integer-hash noise to [-1,1], no rand, reproducible, cached by size) | §3.1, §4 |
| sepia_rgb | Warm sepia tint "r79": R×1.07, G×0.74, B×0.43 | RGB array -> tinted RGB | S-159 (r79 brown tone: R*1.07 G*0.74 B*0.43) | §3.1, §4 |
| apply_clarity | Local contrast / mid-tone detail boost | image + amount -> image | S-25 lists clarity among the 0–100 sliders; recipe in spec §4 (mid-tone local contrast) | §3.1, §4 |
| edge_preserving_nr | Edge-preserving denoise (smooth without blurring edges) | image + strength -> image | spec §4 (denoise = edge-preserving); slider per S-25/S-63 | §3.1, §4 |
| apply_hdr | Single-frame HDR highlight lift | image + strength -> image | S-125 documents the single-frame HDR toggle that drives it; spec §4 highlight lift | §3.1, §4 |
| apply_lighting | Apply simulated-lighting grayscale mask (0..1; Rembrandt/low-key/side…) to gray image | g (0..1) + mode mask -> new array | S-129 (apply lighting mask to grayscale g (0..1), return new array) | §3.1, §4 |
| apply_spots | Remove listed spots from image | image + spot list -> image | S-65 (transform raw-space spots to view space and apply to PIL, L or RGB — display twin); spec §4 | §3.1, §4 |
| _spot_fill_v269 | Versioned spot inpainting (fill spot with surroundings) | img + (x,y,radius) -> patched img | spec §4 (spots fill with surroundings; inpainting `_spot_fill_v269`) | §3.1, §4 |
| _bilinear_at | Bilinear sample at sub-pixel coords (used by spot fill) | img + (x,y) -> interpolated value | spec §4 (bilinear `_bilinear_at` under spot removal) | §3.1, §4 |
| process_linear | Master pipeline: chains decode → tone → film → lighting → db/spots → output | linear array + settings -> final image | S-57/S-37 pipeline context (preview→fullres flow); no direct docstring; spec §3.1 "master pipeline" | §3.1, §6 |
| _make_scenery_base | Render a stylized background for filter-sample buttons | size/style -> base image | inferred from name; S-15 buttons "mounted on Canvas" need per-filter art | §3.1, §3.2 |
| make_filter_sample | Render one filter's sample thumbnail for the recommendation bar | base + filter params -> sample image | inferred from name; S-15 (generate stylized sample buttons for all filters) | §3.1, §7 |
| main | Entry point of the module | argv -> app start / CLI run | inferred from name | §3.1, §8 |

## B. MonoPC methods — UI + orchestration (§3.2, 75)

| name | purpose | inputs -> outputs | backing evidence | spec |
|---|---|---|---|---|
| 6MonoPC___init__ | Construct app state: windows, defaults, thread queues | (self, root?) -> initialized MonoPC | inferred from name | §3.2, §7 |
| _apply_clip_warn | Clip warnings on preview: ≥250 → red, ≤5 → blue; no-op when off | uint8 gray/RGB -> warning-tinted RGB | S-55 (over ≥250 red, under ≤5 blue; unchanged when unchecked) | §3.2, §4, §7 |
| _apply_crop | Unified crop exit: use mouse box if set, else ratio center-crop | view + crop state -> cropped view | S-31 (unified crop exit: prefer mouse box in normalized coords, else ratio center-crop) | §3.2, §6 |
| _apply_db_to_pil | Apply dodging/burning mask onto a PIL image | PIL + signed mask -> PIL with db applied | S-65 analog (spots-apply-to-PIL); mask semantics from spec §6 (db = one signed mask) | §3.2, §6 |
| _apply_denoise | Denoise step in conversion, using loaded TXT noise template | image + template -> denoised image | inferred from name; S-51 (spots TXT doubles as TIFF denoise template) | §3.2, §7 |
| _apply_mac_style | Apple-style theme: light-gray background, white cards, rounded widgets, Segoe UI | tk root -> themed widgets | S-87 (Apple-style theme config: light gray + white cards + rounded controls + Segoe UI) | §3.2, §7 |
| _apply_spots_to_view | Move raw-space spots into view space and paint on PIL image (L or RGB) | view PIL + spots -> view with spots previewed | S-65 (transform raw-space spots into view space, apply to PIL, supports L/RGB) | §3.2, §6 |
| _build_reco_buttons | Create one stylized sample button per filter, mount on Canvas | canvas + filter list -> buttons (laid out by _layout_reco) | S-15 (generate stylized sample buttons for all filters, mounted on Canvas; positions by _layout_reco) | §3.2, §7 |
| _build_sidebar | Build right-side analysis column (EXIF panel among them) | parent -> sidebar widgets | S-145 (write current photo's EXIF shooting info into the sidebar) | §3.2, §7 |
| _build_thumb_strip | Build thumbnail/filename list container | parent -> strip widgets | S-93 (render per mode: multi-column thumbnail grid / filename Treeview list) | §3.2, §6, §7 |
| _build_ui | Assemble the whole main window | root -> full UI | inferred from name; S-11/S-83 describe control-enable rules wired here (lighting-off disables strength; sharpen/border active for JPG only) | §3.2, §7 |
| _build_ui_2_slider_cell | Reusable 0–100 slider cell (label + scale + value readout) | parent + key -> (widget, var) | S-63 (0–100 independent slider cell for denoise/clarity/sky-gradient: label + scale + value) | §3.2, §7 |
| _build_ui__tone_cell | Reusable tone-slider cell with shared callback | parent + key -> (widget, var) | S-25 (generic slider callback: write variable, refresh value readout, schedule preview — used by clarity/sky-gradient) | §3.2, §7 |
| _canvas_to_raw | Canvas click → raw coords with edge clamping; None off-image | (x,y) canvas -> (x,y) raw \| None | S-79 (canvas click to raw coords with boundary clamp; None if not on image) | §3.2, §6 |
| _clear_thumb_strip | Wipe thumbnails/hit-map/highlight/Treeview before folder switch | — -> cleared strip | S-77 (clean old thumbnails before switching folder: images, hit table, highlight, Treeview) | §3.2, §7 |
| _constrained_box | Pan clamp: image smaller than canvas → centered; larger → edges stay in | view rect + canvas rect -> clamped rect | S-85 (pan clamp: smaller-than-canvas centered, otherwise edges don't leave canvas) | §3.2, §6 |
| _convert_done | Main-thread completion hook of the batch conversion | worker result -> UI updated | inferred from name; workflow per spec §8 batch export | §3.2, §7 |
| _convert_worker | Background batch conversion loop over raw_list | settings -> converted files | inferred from name; S-83 notes JPG-only options honored at export | §3.2, §7, §8 |
| _crop_mask_full | Crop the full-resolution mask to the confirmed crop | mask + crop -> cropped mask, offset | S-59 (unified mask crop mirroring _crop_pil, returns cropped mask + (x0,y0) offset) | §3.2, §6 |
| _crop_mask_np | numpy mask crop variant for preview/proc space | mask + crop -> cropped mask, offset | S-59 (same docstring covers mask-crop pair; np variant for proc space) | §3.2, §6 |
| _crop_pil | Proportional center-crop of a PIL image (rotation already done in numpy) | PIL + ratio -> cropped PIL | S-69 (center-crop PIL by ratio; rotation/flip already done in the numpy stage) | §3.2, §6 |
| _crop_release | End box-selection interaction: Esc/re-click discards pending box, keeps confirmed one | box state -> crop state | S-97 (Esc or re-click: abandon this drag, keep/return to current crop); S-139 (exit box interaction without changing confirmed box); S-111 (reset: clear box, ratio free, full view) | §3.2, §6 |
| _current_filter_idx | Global index of currently selected filter (dropdown shows only current category) | — -> int | S-47 (return global index of selected filter; filter_cb lists only current category) | §3.2, §5 |
| _db_drag | Brush drag: stamp mask along path, live re-paste preview | motion event -> updated mask | S-3 + S-9 (live mask painting; S-9 "re-paste preview from latest mask, no tone recompute, no flicker, keep zoom/pan" shown via _db_to_view) | §3.2, §6 |
| _db_ensure_mask | Lazily create zero mask sized like _proc_img on first stroke | — -> zero mask | S-133 (on first stroke create zero mask with same shape as _proc_img) | §3.2, §6 |
| _db_press | Begin brush stroke at canvas point (converts to view/mask coords) | canvas (x,y) -> stamp at mask coords | S-131 (canvas coords to current-view / cropped-mask coords — no dedicated symbol; this is its consumer) | §3.2, §6 |
| _db_radius | Brush radius in current view/mask pixel units | — -> radius px | S-143 (brush radius in current view/mask pixel units) | §3.2, §6 |
| _db_render | Dodge/burn "Apply/Confirm": keep painted effect (auto-applied at conversion), exit brush mode; refresh analysis from current view grayscale | — -> db mode off, mask kept | S-5 (press Apply to end brush: keep painted effect, auto-applied at conversion, exit brush state); S-107 (refresh Image Analysis from current view uint8 gray incl. brush) — no dedicated analysis symbol | §3.2, §6, §7 |
| _db_stamp | Stamp a Gaussian-decay circle on the signed mask (lighten +, darken −, accumulates) | mask + (x,y) + sign -> mask | S-29 (overlay Gaussian-decay blob on mask: dodge positive, burn negative, accumulative) | §3.2, §4, §6 |
| _db_to_view | Re-paste preview from current mask while painting (no tone recompute, no flicker, keeps zoom/pan) | mask -> refreshed canvas image | S-9 (re-paste preview via latest mask; no tone recompute; no flicker; keep zoom/pan) | §3.2, §6 |
| _do_pan | Pan the view (space / middle-drag) with clamping | (dx,dy) -> shifted view | inferred from name; clamp math in _constrained_box (S-85) | §3.2, §7 |
| _draw_crop_overlay | Draw dashed box-selection rectangle (image coords → canvas coords) | box -> canvas overlay | S-123 (draw dashed selection box on canvas; image coords converted to canvas) | §3.2, §7 |
| _draw_histogram | Preview luminance histogram with 0–X zone ticks (Adams zones; V = middle gray) | gray view -> histogram widget | S-91 (preview luminance histogram + 0–X zone ticks, Adams zones, V = middle gray) | §3.2, §4, §7 |
| _draw_spot_markers | Draw spot circle markers on canvas (click-through) | spots -> canvas items | S-135 (draw spot circle markers on canvas without blocking clicks); S-121 (raw→canvas coords used here) | §3.2, §6, §7 |
| _event_to_full_image | Canvas coords → full-image (_proc_img) coords (in box mode _db_base is the full image) | canvas (x,y) -> full-image (x,y) | S-33 (canvas coords to full-frame coords; in box-select state _db_base is the full frame) | §3.2, §6 |
| _export_spots | Write current spot list to TXT (reloadable by load_noise) | spots -> TXT file | inferred from name; S-51 documents the TXT format's counterpart loader | §3.2, §7 |
| _finish_jpg | Final JPG write: sharpen + white border + EXIF, look name in filename | final image + settings -> JPG file | S-113 (JPG save + EXIF injection) + S-83 (sharpen and white border apply to JPG only) | §3.2, §7, §8 |
| _fullres_worker | Background full-resolution (fine) preview render | settings -> hi-res preview | inferred from name; consumer of flow in S-37/S-43 | §3.2, §6 |
| _highlight_current_thumb | Blue border on current photo's thumbnail / select row in Treeview | — -> highlighted | S-103 (add blue border to thumbnail matching current RAW / select Treeview row) | §3.2, §7 |
| _layout_reco | Lay filter buttons in a single scrollable row sized to canvas width; shuffle on "next batch" | canvas width -> positions | S-21 (single-row filter buttons, horizontal scroll when overflowing; count per row from canvas width); S-161 (shuffle filter order and re-layout) | §3.2, §7 |
| _load_worker | Background decode of a RAW: load, orient, build proc space | raw index -> loaded arrays | inferred from name; arrays defined by spec §6; orient per S-99 | §3.2, §6 |
| _on_canvas_motion | Mouse move: paint brush circle outline (brush modes) + color-picker readout | motion event -> overlay/readout | S-105 (mouse move: brush circle in brush mode + color-picker readout) | §3.2, §7 |
| _on_gamma_preset | Gamma preset select → set base gamma, refresh fine value, re-preview | preset -> updated gamma | inferred from name; presets per spec §4 (sRGB standard + fine value, default 2.222) | §3.2, §4, §7 |
| _on_thumb_click | Handle list/grid selection: grid hit-test, Treeview select → switch RAW | click / selection -> switch to raw | S-127 (thumbnail-mode click: hit-test → switch to that RAW); S-157 (filename-mode selection: switch to that RAW) | §3.2, §7 |
| _paste_view | Paste current view bitmap onto canvas honoring zoom/pan/resize (debounced proportional scaling only) | view -> canvas repaint | S-27 (canvas resize: after debounce only proportional rescale, no tone recompute) + S-67 (on container resize place canvas as largest centered 4:3 rect) — no dedicated resize symbol | §3.2, §6 |
| _poll_fullres | Consume full-resolution preview result and show it (or drop if superseded) | queue -> shown / discarded | inferred from name; flow per S-43 (fine-preview checkbox toggles full-res on/off) | §3.2, §7 |
| _poll_load | Consume background load result: update UI state after decode | queue -> UI loaded | inferred from name; pairs with _load_worker; S-57 requires immediate UI update with decode in background | §3.2, §6 |
| _poll_preview | Consume low-res preview result; schedule full-res after 800 ms idle | queue -> preview shown, timer armed | S-37 (after low-res preview completes, delay 800 ms then start full-res so slider dragging settles first) | §3.2, §7 |
| _poll_thumb | Consume _thumb_q on main thread: `default` switches current RAW, `thumb` refreshes strip | queue -> current switch / strip refresh | S-75 (main thread consumes _thumb_q: default switches current RAW, thumb refreshes the strip) | §3.2, §7 |
| _preview_worker | Background low-res preview render through the headless pipeline | proc image + settings -> preview bitmap | inferred from name; scheduling per S-37 | §3.2, §6, §8 |
| _proc_to_raw | proc space (preview res, oriented) → raw space (RAW full resolution) | (x,y) proc -> (x,y) raw | S-41 (proc space at preview resolution, rotated/flipped → raw space at RAW full resolution) | §3.2, §6 |
| _proc_unrot_size | Unrotated proc/preview size (u_w, u_h); raw (w, h) when known, else 1:1 fallback | — -> (w, h) | S-155 (proc preview unrotated size u_w, u_h); S-49 (RAW full-resolution w, h; fall back to unrotated preview size when unknown = 1:1) | §3.2, §6 |
| _raw_to_canvas | raw coords → canvas coords (for drawing spot circles) | (x,y) raw -> (x,y) canvas | S-121 (raw coords to canvas coords to draw spot circles) | §3.2, §6 |
| _raw_to_proc | raw space (full res) → proc space (oriented preview); rw/rh = unrotated preview size | (x,y) raw -> (x,y) proc | S-7 (raw space full resolution → proc space preview rotated/flipped; rw/rh are unrotated preview sizes) | §3.2, §6 |
| _render_name_list | Render filename mode: Treeview list, one row per file | raw_list -> Treeview rows | S-117 (filename mode: Treeview list, one filename per row) | §3.2, §7 |
| _render_thumb_strip | Render current listing per self._thumb_mode: multi-column grid or Treeview | raw_list -> grid/list view | S-93 (render per mode: multi-column thumbnail grid / filename Treeview list); S-95 (toggle thumbnail/filename display by self._thumb_mode); S-141 (mode-button callback: relayout + re-render) | §3.2, §7 |
| _scan_default_and_thumbs | Kick off folder scan: default selection + thumbnails | folder -> queued default/thumbs jobs | inferred from name; consumed via S-75 queue protocol | §3.2, §7 |
| _scan_default_and_thumbs_worker | Background scan: extract embedded thumbs for every RAW | folder -> thumbs posted to _thumb_q | inferred from name; thumb source `extract_embedded_thumb` (§3.1) | §3.2, §6, §7 |
| _show_preview | Display a preview bitmap and refresh histogram / image analysis | bitmap -> canvas + analysis panel | S-107 (refresh Image Analysis from current view uint8 gray incl. brush) — analysis refresh happens here | §3.2, §7 |
| _spawn_load | Request switch to raw_list[index]: update UI now, decode in background thread | index -> UI switch + async decode | S-57 (request switch to raw_list[index]: update UI state immediately, decoding goes to background thread); S-147 (when switching photos reset rotation/flip/crop/view) | §3.2, §6 |
| _spot_radius_in_proc | Spot radius converted to proc-space pixels | radius + scale -> proc radius | inferred from name; S-61 requires radius scaled by zoom | §3.2, §6 |
| _spots_rotated | Spot list mapped through current rotation/flip state | spots -> oriented spots | inferred from name; needed by S-65 raw→view spot transform | §3.2, §6 |
| _start_fullres_job | Start or cancel fine (full-res) preview: checkbox on → trigger now, off → cancel/fall back | checkbox state -> job start/cancel | S-43 (check Fine Preview: trigger full-res immediately; uncheck: fall back to low-res preview); S-149 (cancel in-progress or pending fine preview) | §3.2, §7 |
| _start_preview_job | Schedule a low-res preview job after settings change | settings -> queued preview job | inferred from name; debounced/idle logic per S-37 | §3.2, §6 |
| _sync_hdr_state | Single-photo HDR toggle: gray out Strength slider accordingly + refresh preview | checkbox -> enabled/disabled strength, re-preview | S-125 (per-photo HDR toggle: intensity slider gray-out linked + preview refresh); S-11 is the same enable/disable pattern for lighting modes (wired via UI callbacks) | §3.2, §7 |
| _sync_jpg_subs | Enable/disable JPG-only controls when JPG output unchecked (sharpen, white border) | checkbox -> grayed-out JPG sub-controls | S-83 (output sharpening / white border apply to JPG only: whole group grayed out when JPG unchecked) | §3.2, §7 |
| _view_crop_off | Crop offset of the view in proc space (pairs with _crop_pil; independent of brush mask) | — -> (x0, y0) | S-45 (framing-crop offset in proc space, corresponding to _crop_pil, does not depend on the brush mask) | §3.2, §6 |
| _view_spots | Spots currently inside the view, in canvas coords + zoom-scaled radius | spots -> canvas-space spot list | S-61 (return spots within current framing in canvas coords + radius, radius scaled by zoom) | §3.2, §6 |
| _zoom_steps | Wheel zoom (Windows/macOS) with discrete steps incl. 1:1 and fit; disabled during box-select | wheel event -> new zoom (fit / true 100%) | S-115 (wheel zoom Windows/macOS; disabled while box crop is in progress); S-153 (true 100%: 1 RAW px = 1 screen px); S-163 (zoom/pan back to fit window) | §3.2, §7 |
| apply_preset | Apply look by index, synced with the dropdown | index -> settings applied, re-preview | S-151 (apply filter by index, synced with dropdown) | §3.2, §5 |
| denoise_folder | Batch: denoise TIFFs in folder using noise template | folder -> denoised TIFFs | inferred from name; S-51 (loaded TXT doubles as TIFF denoise template) + §7 "Batch denoise TIFFs in folder" button | §3.2, §7 |
| list_raw | Enumerate RAW files in folder; sort key = trailing digits of name (DSC09045→9045; −1 if none) | folder -> ordered raw_list | S-35 (extract trailing digit run of filename as int; −1 when no digits) | §3.2, §7 |
| load_noise | Load spot TXT: parse into spots (live preview) + noise template for TIFF denoise | txt path -> spots + template | S-51 (load spots TXT: parse into spots for live preview + use as TIFF denoise template) | §3.2, §7 |
| select_folder | Pick folder dialog, reset strip, scan and load first RAW | dialog -> raw_list populated | inferred from name; cleanup per S-77, scan per _scan_default_and_thumbs | §3.2, §7 |
| start_convert | Launch conversion honoring "Current photo only"; refresh button text | settings -> conversion started | inferred from name; S-101 (prev/next buttons disable at bounds + convert button text refreshed with list/mode); spec §8 batch rules | §3.2, §7, §8 |
