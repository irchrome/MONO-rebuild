"""Tkinter front-end for the MONO reimplementation (P2, spec §7).

Layout (spec §7): scrollable left control column + center preview + right
analysis column, with a filter-recommendation bar and status bar along the
bottom. All conversion logic lives in ``mono_ui.model`` (importable without
tkinter); this file is the view that drives it. Background decode/preview work
runs on worker threads that post to a queue the main thread polls.

Run:
    .venv/bin/python -m mono_ui [optional_folder]
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from mono_headless import look as L
from . import model as M

# authoritative English look-label ordering comes from profiles.json looks[]
# followed by the synced IR-mono presets from ir_recipes/mono_ir_recipes.json
_BASE_LOOKS = [(i, L.load_profiles()[str(i)]["name_en"],
                L.load_profiles()[str(i)]["name_zh"]) for i in range(29)]
_IR_RECIPES = L.load_ir_recipes()
_LOOKS = _BASE_LOOKS + [(29 + j, r["name_en"], r["id"])
                        for j, r in enumerate(_IR_RECIPES)]
_EN_TO_ZH = {en: zh for _, en, zh in _LOOKS}

_IR_MIX_OFF = "Off (CFA Luminance)"
_IR_MIX_VALUES = [_IR_MIX_OFF] + [r["name"] for r in _IR_RECIPES]

# spec §7 recommended bar: ten one-click looks + Next batch
_RECO = ["Acro", "High Contrast", "Silver", "Noir", "Platinum",
         "Soft Focus", "Black Mist", "TriX", "Cinema", "High Key"]

_LIGHTING = M.L.LIGHTING_MODES
_GAMMAS = list(M.load_gamma_presets().keys())


class SliderCell(ttk.Frame):
    """A 0..100 / -100..100 labelled scale with live value (S-63/S-186)."""

    def __init__(self, master, label, lo, hi, val, command, width=145):
        super().__init__(master)
        self.var = tk.DoubleVar(value=val)
        ttk.Label(self, text=label, width=13).pack(side="left")
        self.scale = ttk.Scale(self, from_=lo, to=hi, variable=self.var,
                               orient="horizontal", length=width,
                               command=lambda _e: self._fire())
        self.scale.pack(side="left")
        self.val_lbl = ttk.Label(self, text=str(int(val)), width=4)
        self.val_lbl.pack(side="left")
        self.command = command

    def _fire(self):
        v = int(round(self.var.get()))
        self.val_lbl.config(text=str(v))
        if self.command:
            self.command(v)

    def set(self, v):
        self.var.set(v)
        self.val_lbl.config(text=str(int(v)))

    def enabled(self, on):
        self.scale.state(["!disabled"] if on else ["disabled"])


class MonoApp(tk.Tk):
    def __init__(self, initial_folder=None):
        super().__init__()
        self.title("MONO")
        self._apply_mac_style()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(1420, max(1080, sw - 40))
        h = min(840, max(680, sh - 90))
        self.geometry(f"{w}x{h}+20+30")
        self.minsize(1040, 640)

        self.model = M.MonoModel()
        self._q = queue.Queue()
        self._job_token = 0
        self._busy = False
        self._photo = None            # keep a ref so the ImageTk isn't GC'd
        self._last_gray = None
        self._draw_box = None
        self._view_scale = 0.0        # 0.0 = Fit to canvas
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._pan_anchor = None
        self._space_down = False
        self._crop_mode = False
        self._crop_start = None
        self._crop_rect_id = None
        self._browse_mode = "off"     # off | list | grid
        self._thumb_cache = {}
        self._thumb_refs = []
        self._brush_mode = None       # None | 'lighten' | 'darken'
        self._spot_mode = False
        self._clip_warn = False

        self._build_ui()
        self.model.settings.load_look("Standard")
        self._refresh_sliders()
        self._draw_empty_hint()
        self.after(60, self._poll)
        if initial_folder:
            self.after(80, lambda: self.load_folder(initial_folder))

    # ---- style (S-248) -----------------------------------------------------
    def _apply_mac_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self.configure(background="#ececec")
        style.configure("TFrame", background="#ececec")
        style.configure("TLabel", background="#ececec")
        style.configure("Card.TFrame", background="#ffffff", relief="flat")
        style.configure("TLabelframe", background="#f4f4f4")
        style.configure("TLabelframe.Label", background="#f4f4f4",
                        font=("Segoe UI", 10, "bold"))

    # ---- UI build ----------------------------------------------------------
    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_left()
        self._build_center()
        self._build_right()
        self._build_reco_bar()
        self._build_status_bar()

    def _build_left(self):
        wrap = ttk.Frame(self)
        wrap.grid(row=0, column=0, sticky="ns", padx=(6, 2), pady=6)
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        lcan = tk.Canvas(wrap, width=326, background="#ececec",
                         highlightthickness=0)
        lcan.grid(row=0, column=0, sticky="ns")
        lsb = ttk.Scrollbar(wrap, orient="vertical", command=lcan.yview)
        lsb.grid(row=0, column=1, sticky="ns")
        lcan.configure(yscrollcommand=lsb.set)

        col = ttk.Frame(lcan)
        self._left_col = col
        win_id = lcan.create_window((0, 0), window=col, anchor="nw")

        def _sync_scroll(_e=None):
            lcan.configure(scrollregion=lcan.bbox("all"))
            req_w = max(326, col.winfo_reqwidth())
            if lcan.winfo_width() != req_w:
                lcan.configure(width=req_w)
            lcan.itemconfigure(win_id, width=req_w)

        col.bind("<Configure>", _sync_scroll)

        def _on_wheel(ev):
            delta = -1 if ev.delta > 0 else 1
            lcan.yview_scroll(delta, "units")

        lcan.bind("<Enter>", lambda _e: lcan.bind_all("<MouseWheel>", _on_wheel))
        lcan.bind("<Leave>", lambda _e: lcan.unbind_all("<MouseWheel>"))

        # 1 folder
        box = ttk.LabelFrame(col, text="Folder")
        box.pack(fill="x", pady=3, padx=2)
        ttk.Button(box, text="Select Folder",
                   command=self.select_folder).pack(side="left", padx=4, pady=4)
        self._browse_btn = ttk.Button(box, text="List/Grid", width=8,
                                      command=self._cycle_browser)
        self._browse_btn.pack(side="left", padx=2, pady=4)
        self.count_lbl = ttk.Label(box, text="0 photos")
        self.count_lbl.pack(side="right", padx=6)

        # 2 B&W look & fine-tune
        look_title = (f"B&W Look ({len(_BASE_LOOKS)} + {len(_IR_RECIPES)} IR)"
                      if _IR_RECIPES else f"B&W Look ({len(_BASE_LOOKS)})")
        box = ttk.LabelFrame(col, text=look_title)
        box.pack(fill="x", pady=3, padx=2)
        lb_frame = ttk.Frame(box)
        lb_frame.pack(fill="x")
        self.look_list = tk.Listbox(lb_frame, height=8, width=26,
                                    exportselection=False)
        for i, en, _zh in _LOOKS:
            tag = f"{i:2d}" if i < len(_BASE_LOOKS) else "IR"
            self.look_list.insert("end", f"{tag}  {en}")
        self.look_list.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(lb_frame, command=self.look_list.yview)
        self.look_list.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.look_list.bind("<<ListboxSelect>>", self._on_look_select)
        self.look_list.selection_set(1)   # default Standard
        self._auto = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Auto Levels", variable=self._auto,
                        command=self._invalidate).pack(anchor="w")
        self._sepia = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Sepia Tint", variable=self._sepia,
                        command=self._invalidate).pack(anchor="w")
        self._mono_eq = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text="Mono Phase Equalize", variable=self._mono_eq,
                        command=self._invalidate).pack(anchor="w")
        # tone sliders (8 tone + clarity + denoise + sky_gradient = 11)
        for key, label, lo, hi in [
            ("exposure", "Exposure", -100, 100),
            ("black_point", "Black Point", -100, 100),
            ("white_point", "White Point", -100, 100),
            ("contrast", "Contrast", -100, 100),
            ("shadows", "Shadows", -100, 100),
            ("highlights", "Highlights", -100, 100),
            ("vignette", "Vignette", 0, 100),
            ("grain", "Grain", 0, 100),
        ]:
            self._slider(box, label, lo, hi,
                         lambda v, k=key: self._set_param(k, v))
        self._slider(box, "Clarity", 0, 100,
                     lambda v: self._setattr("clarity", v))
        self._slider(box, "Denoise", 0, 100,
                     lambda v: self._setattr("denoise", v))
        self._slider(box, "Sky Gradient", 0, 100,
                     lambda v: self._setattr("sky_gradient", v))
        self._hdr_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Single-frame HDR", variable=self._hdr_var,
                        command=self._sync_hdr).pack(anchor="w", pady=(3, 0))
        self._hdr_strength = self._slider(
            box, "HDR Strength", 0, 100,
            lambda v: self._setattr("hdr_strength", v))
        self._hdr_strength.set(self.model.settings.hdr_strength)
        self._hdr_strength.enabled(False)

        # 3 simulated lighting
        box = ttk.LabelFrame(col, text="Simulated Lighting")
        box.pack(fill="x", pady=3, padx=2)
        self._light_var = tk.StringVar(value="Off")
        cb = ttk.Combobox(box, textvariable=self._light_var, values=_LIGHTING,
                          state="readonly", width=16)
        cb.pack(anchor="w", padx=4, pady=2)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._sync_light())
        self._light_strength = self._slider(
            box, "Strength", 0, 100, lambda v: self._setattr("lighting_strength", v))
        self._light_strength.enabled(False)

        # 4 gamma curve
        box = ttk.LabelFrame(col, text="Gamma Curve")
        box.pack(fill="x", pady=3, padx=2)
        self._gamma_var = tk.StringVar(value=_GAMMAS[0])
        gcb = ttk.Combobox(box, textvariable=self._gamma_var, values=_GAMMAS,
                           state="readonly", width=22)
        gcb.pack(anchor="w", padx=4, pady=3)
        gcb.bind("<<ComboboxSelected>>", lambda _e: self._sync_gamma())

        # 4b IR channel mix (synced from ir-profiles-hub; placed after Gamma
        # so Combobox[0]=Lighting and Combobox[1]=Gamma stay stable)
        box = ttk.LabelFrame(col, text=f"IR Channel Mix ({len(_IR_RECIPES)})")
        box.pack(fill="x", pady=3, padx=2)
        self._ir_var = tk.StringVar(value=_IR_MIX_OFF)
        ircb = ttk.Combobox(box, textvariable=self._ir_var, values=_IR_MIX_VALUES,
                            state="readonly", width=22)
        ircb.pack(anchor="w", padx=4, pady=(3, 1))
        ircb.bind("<<ComboboxSelected>>", lambda _e: self._sync_ir_mix())
        self._ir_info_lbl = ttk.Label(box, text="CFA direct luminance",
                                      wraplength=280, justify="left")
        self._ir_info_lbl.pack(anchor="w", padx=4, pady=(0, 3))

        # 5 dodge & burn
        box = ttk.LabelFrame(col, text="Dodge & Burn")
        box.pack(fill="x", pady=3, padx=2)
        row = ttk.Frame(box); row.pack(fill="x")
        for txt, cmd in [("Off", lambda: self._db_mode(None)),
                         ("Lighten", lambda: self._db_mode("lighten")),
                         ("Darken", lambda: self._db_mode("darken")),
                         ("Clear", self._db_clear)]:
            ttk.Button(row, text=txt, width=6, command=cmd).pack(
                side="left", padx=2, pady=2)
        self._db_strength = self._slider(box, "Brush", 0, 100, lambda v: None)
        self._db_strength.set(50)

        # 6 output options
        box = ttk.LabelFrame(col, text="Output")
        box.pack(fill="x", pady=3, padx=2)
        self._o16 = tk.BooleanVar(); self._o8 = tk.BooleanVar()
        self._ojpg = tk.BooleanVar(value=True); self._cur = tk.BooleanVar()
        for var, lbl in [(self._o16, "16-bit TIFF"), (self._o8, "8-bit TIFF"),
                         (self._ojpg, "JPG (with look)"), (self._cur, "Current Photo Only")]:
            ttk.Checkbutton(box, text=lbl, variable=var,
                            command=self._sync_jpg_subs).pack(anchor="w")
        self._sharpen = self._slider(box, "Sharpen", 0, 100,
                                     lambda v: self._setattr("sharpen", v))
        self._border = self._slider(box, "White Border %", 0, 20,
                                    lambda v: self._setattr("white_border", v))
        ttk.Button(box, text="Start RAW Conversion",
                   command=self.start_convert).pack(fill="x", pady=4, padx=4)

        # 7 spot removal
        box = ttk.LabelFrame(col, text="Spot Removal")
        box.pack(fill="x", pady=3, padx=2)
        srow = ttk.Frame(box); srow.pack(fill="x", padx=4, pady=2)
        self.spot_btn = ttk.Button(srow, text="Add Spots",
                                   command=self._toggle_spots)
        self.spot_btn.pack(side="left", padx=(0, 3))
        ttk.Button(srow, text="Undo", width=5,
                   command=self._undo_spot).pack(side="left", padx=(0, 3))
        ttk.Button(srow, text="Clear Spots",
                   command=self._clear_spots).pack(side="left")
        self._spot_radius = self._slider(box, "Spot Radius", 1, 20, lambda _v: None)
        self._spot_radius.set(4)
        self.spot_lbl = ttk.Label(box, text="0 spots")
        self.spot_lbl.pack(anchor="w", padx=4)
        trow = ttk.Frame(box); trow.pack(fill="x", padx=4, pady=2)
        ttk.Button(trow, text="Export TXT…", width=11,
                   command=self._export_spots_txt).pack(side="left", padx=(0, 4))
        ttk.Button(trow, text="Load TXT…", width=10,
                   command=self._load_spots_txt).pack(side="left")
        ttk.Button(box, text="Batch Denoise TIFFs…",
                   command=self._batch_denoise_tiffs).pack(fill="x", padx=4, pady=(2, 4))

    def _slider(self, parent, label, lo, hi, cmd):
        cell = SliderCell(parent, label, lo, hi,
                          self._default_for(label), cmd)
        cell.pack(fill="x", padx=2)
        return cell

    def _default_for(self, label):
        s = self.model.settings
        table = {"Exposure": s.params["exposure"], "Black Point": s.params["black_point"],
                 "White Point": s.params["white_point"], "Contrast": s.params["contrast"],
                 "Shadows": s.params["shadows"], "Highlights": s.params["highlights"],
                 "Vignette": s.params["vignette"], "Grain": s.params["grain"],
                 "Clarity": s.clarity, "Denoise": s.denoise,
                 "Sky Gradient": s.sky_gradient, "Strength": s.lighting_strength}
        return table.get(label, 0)

    def _build_center(self):
        box = ttk.Frame(self)
        box.grid(row=0, column=1, sticky="nsew", padx=4, pady=6)
        box.grid_rowconfigure(1, weight=1)
        box.grid_columnconfigure(0, weight=1)
        bar = ttk.Frame(box)
        bar.grid(row=0, column=0, sticky="ew")
        for txt, cmd, w in [
            ("Prev", self.model_prev, 5), ("Next", self.model_next, 5),
            ("Rot ⟲", lambda: self._rotate(-1), 5),
            ("Rot ⟳", lambda: self._rotate(1), 5),
            ("Flip", self._flip, 4),
            ("−", lambda: self._zoom_step(0.8), 2),
            ("Fit", self._fit, 4),
            ("+", lambda: self._zoom_step(1.25), 2),
            ("1:1", self._one2one, 4),
        ]:
            ttk.Button(bar, text=txt, width=w, command=cmd).pack(side="left", padx=1, pady=2)
        ttk.Label(bar, text="Crop:").pack(side="left", padx=(6, 2))
        self._crop_var = tk.StringVar(value="Free")
        ccb = ttk.Combobox(bar, textvariable=self._crop_var,
                           values=["Free", "3:2", "4:3", "1:1", "16:9", "5:4", "2:3", "4:5"],
                           state="readonly", width=5)
        ccb.pack(side="left", padx=1)
        ccb.bind("<<ComboboxSelected>>", lambda _e: self._sync_crop_ratio())
        self._crop_btn = ttk.Button(bar, text="Box Crop", width=8,
                                    command=self._toggle_crop_mode)
        self._crop_btn.pack(side="left", padx=2)
        ttk.Button(bar, text="Reset Crop", width=9,
                   command=self._reset_crop).pack(side="left", padx=1)
        self._fine_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Fine Preview", variable=self._fine_on,
                        command=self._fine).pack(side="right", padx=6)

        self.canvas = tk.Canvas(box, background="#3a3a3a", highlightthickness=0)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Button-1>", self._canvas_click)
        self.canvas.bind("<B1-Motion>", self._canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._canvas_release)
        self.canvas.bind("<Button-2>", self._pan_start)
        self.canvas.bind("<B2-Motion>", self._pan_drag)
        self.canvas.bind("<ButtonRelease-2>", self._pan_end)
        self.bind_all("<KeyPress-space>", self._space_press)
        self.bind_all("<KeyRelease-space>", self._space_release)

        # collapsible folder browser strip (List / Thumbnail Grid)
        self._browser_frame = ttk.LabelFrame(box, text="Folder Browser")
        self._browser_frame.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        self._browser_frame.grid_remove()

    def _build_right(self):
        col = ttk.Frame(self)
        col.grid(row=0, column=2, sticky="ns", padx=(2, 6), pady=6)
        box = ttk.LabelFrame(col, text="EXIF")
        box.pack(fill="x", pady=3)
        self.exif_text = tk.Text(box, width=24, height=8, background="#f7f7f7")
        self.exif_text.pack(fill="x", padx=4, pady=4)
        box = ttk.LabelFrame(col, text="Histogram")
        box.pack(fill="x", pady=3)
        self.hist = tk.Canvas(box, width=180, height=110, background="#ffffff",
                              highlightthickness=0)
        self.hist.pack(padx=4, pady=4)
        box = ttk.LabelFrame(col, text="Image Analysis")
        box.pack(fill="x", pady=3)
        self.analysis_lbl = ttk.Label(box, justify="left",
                                      text="mean -\ndark -\nbright -\ndead -\nblown -")
        self.analysis_lbl.pack(anchor="w", padx=6, pady=6)
        self._clip = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Clip Warnings", variable=self._clip,
                        command=self._toggle_clip).pack(anchor="w", padx=6)
        self.pick_lbl = ttk.Label(box, text="picker: -")
        self.pick_lbl.pack(anchor="w", padx=6, pady=(0, 4))
        self.canvas.bind("<Motion>", self._picker)

    def _build_reco_bar(self):
        bar = ttk.LabelFrame(self, text="Filter Presets")
        bar.grid(row=1, column=0, columnspan=3, sticky="ew", padx=6, pady=(2, 2))
        self._reco_btns = []
        for i, name in enumerate(_RECO):
            b = ttk.Button(bar, text=name, width=11,
                           command=lambda n=name: self._apply_look(n))
            b.grid(row=0, column=i, padx=2, pady=2)
            self._reco_btns.append(b)
        ttk.Button(bar, text="Next batch", command=self._shuffle_reco).grid(
            row=0, column=len(_RECO), padx=4)

    def _build_status_bar(self):
        self.status_lbl = ttk.Label(
            self, text="Ready — click Select Folder to open RAW photos",
            anchor="w")
        self.status_lbl.grid(row=2, column=0, columnspan=3, sticky="ew",
                             padx=8, pady=(0, 4))

    def _set_status(self, text):
        if hasattr(self, "status_lbl"):
            self.status_lbl.config(text=text)

    def _draw_empty_hint(self):
        if self.model.current_raw() is not None:
            return
        self.canvas.delete("all")
        cw = max(200, self.canvas.winfo_width() or 700)
        ch = max(200, self.canvas.winfo_height() or 500)
        self.canvas.create_text(
            cw // 2, ch // 2,
            text="No RAW folder loaded\nClick 'Select Folder' to begin",
            fill="#d0d0d0", font=("Segoe UI", 14), justify="center")

    def _on_canvas_configure(self, _e):
        if self.model.current_raw() is None:
            self._draw_empty_hint()
        elif self._last_gray is not None:
            self._show_preview(self._last_gray)
        else:
            self._schedule_preview()

    # ---- model wiring ------------------------------------------------------
    def select_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Select RAW Folder")
        if not folder:
            return
        self.load_folder(folder)

    def load_folder(self, folder):
        if not folder or not os.path.isdir(folder):
            self._set_status(f"Folder not found: {folder}")
            return 0
        self.model.select_folder(folder)
        n = len(self.model.raw_list)
        self.count_lbl.config(text=f"{n} photos")
        if n == 0:
            self._last_gray = None
            self._draw_box = None
            self._draw_empty_hint()
            self._set_status(f"No RAW files in {folder}")
            return 0
        self._thumb_cache.clear()
        self._set_status(f"Loaded {n} photos from {os.path.basename(folder)}")
        self._goto(0)
        self._render_browser()
        return n

    def _on_look_select(self, _e):
        sel = self.look_list.curselection()
        if sel:
            self._apply_look(_LOOKS[sel[0]][1])

    def _apply_look(self, name):
        self.model.settings.load_look(name)
        target = self.model.settings.look
        for i, (_, en, zh) in enumerate(_LOOKS):
            if en == target or zh == name:
                self.look_list.selection_clear(0, "end")
                self.look_list.selection_set(i)
                self.look_list.see(i)
                break
        self._refresh_ir_widget()
        self._refresh_sliders()
        self._schedule_preview()

    def _refresh_ir_widget(self):
        if not hasattr(self, "_ir_var"):
            return
        rid = self.model.settings.ir_recipe
        if not rid:
            self._ir_var.set(_IR_MIX_OFF)
            self._ir_info_lbl.config(text="CFA direct luminance")
            return
        rec = L.get_ir_recipe(rid)
        self._ir_var.set(rec["name"])
        w = [int(round(v)) for v in rec["channel_weights"]]
        flt = ", ".join(rec["filters"]) if rec["filters"] else "all IR"
        self._ir_info_lbl.config(
            text=f"RGB {w[0]:+d}/{w[1]:+d}/{w[2]:+d}%  ({flt})")

    def _sync_ir_mix(self):
        val = self._ir_var.get()
        self.model.settings.set_ir_recipe(None if val == _IR_MIX_OFF else val)
        self._refresh_ir_widget()
        self._schedule_preview()

    def _refresh_sliders(self):
        s = self.model.settings
        if not hasattr(self, "_tone_cells") or not self._tone_cells:
            self._collect_tone_cells()
        vals = [s.params["exposure"], s.params["black_point"],
                s.params["white_point"], s.params["contrast"], s.params["shadows"],
                s.params["highlights"], s.params["vignette"], s.params["grain"],
                s.clarity, s.denoise, s.sky_gradient]
        for cell, v in zip(self._tone_cells, vals):
            cell.set(v)

    def _collect_tone_cells(self):
        self._tone_cells = []
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, SliderCell) and len(self._tone_cells) < 11:
                    self._tone_cells.append(c)
                walk(c)
        walk(self._left_col)

    def _set_param(self, key, v):
        self.model.settings.params[key] = v
        self._schedule_preview()

    def _invalidate(self):
        self.model.settings.auto_levels = self._auto.get()
        self.model.settings.sepia = self._sepia.get()
        self.model.settings.mono_equalize = self._mono_eq.get()
        self.model.settings.fix_pixels = self._mono_eq.get()
        self.model.invalidate()
        self._schedule_preview()

    def _setattr(self, key, v):
        setattr(self.model.settings, key, v)
        self._schedule_preview()

    def _sync_light(self):
        m = self._light_var.get()
        self.model.settings.lighting = m
        self._light_strength.enabled(m != "Off")
        self._schedule_preview()

    def _sync_gamma(self):
        self.model.settings.gamma_preset = self._gamma_var.get()
        self._schedule_preview()

    def _sync_hdr(self):
        on = bool(self._hdr_var.get())
        self.model.settings.hdr = on
        self._hdr_strength.enabled(on)
        self._schedule_preview()

    def _sync_crop_ratio(self):
        self.model.settings.crop_ratio = self._crop_var.get()
        self._schedule_preview()

    def _toggle_crop_mode(self):
        self._crop_mode = not self._crop_mode
        if self._crop_mode:
            self._brush_mode = None
            self._spot_mode = False
            self.spot_btn.config(text="Add Spots")
            self._crop_btn.config(text="Cancel Crop")
            self._set_status("Tool: Box Crop ON — drag rectangle on image")
        else:
            self._crop_btn.config(text="Box Crop")
            self._set_status("Tool: View")

    def _reset_crop(self):
        self._crop_mode = False
        self._crop_btn.config(text="Box Crop")
        self.model.settings.crop_box = None
        self.model.settings.crop_ratio = "Free"
        self._crop_var.set("Free")
        self._schedule_preview()

    def _sync_jpg_subs(self):
        s = self.model.settings
        s.out_jpg = self._ojpg.get(); s.out_8tiff = self._o8.get()
        s.out_16tiff = self._o16.get(); s.current_only = self._cur.get()
        state = True if s.out_jpg else False
        self._sharpen.enabled(state)
        self._border.enabled(state)
        self._schedule_preview()

    def _db_mode(self, mode):
        self._brush_mode = mode
        if mode is not None:
            self._spot_mode = False
            self.spot_btn.config(text="Add Spots")
            self._set_status(f"Tool: Dodge & Burn ({mode}) — drag on image")
        else:
            self._set_status("Tool: View")

    def _db_clear(self):
        self._brush_mode = None
        self.model.settings.dodge_mask = None
        self._set_status("Dodge & Burn mask cleared")
        self._schedule_preview()

    def _toggle_spots(self):
        self._spot_mode = not self._spot_mode
        if self._spot_mode:
            self._brush_mode = None
            self.spot_btn.config(text="Stop Spots")
            self._set_status("Tool: Spot Removal ON — click image to heal spots")
        else:
            self.spot_btn.config(text="Add Spots")
            self._set_status("Tool: View")

    def _undo_spot(self):
        if self.model.settings.spots:
            self.model.settings.spots.pop()
            self.spot_lbl.config(text=f"{len(self.model.settings.spots)} spots")
            self._schedule_preview()

    def _clear_spots(self):
        self.model.settings.spots = []
        self.spot_lbl.config(text="0 spots")
        self._schedule_preview()

    def _export_spots_txt(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="Export Spots TXT",
            defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if not path:
            return
        M.export_spots_txt(self.model.settings.spots, path)
        self._set_status(f"Exported {len(self.model.settings.spots)} spots → {os.path.basename(path)}")

    def _load_spots_txt(self):
        path = filedialog.askopenfilename(
            parent=self, title="Load Spots TXT",
            filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if not path:
            return
        self.model.settings.spots = M.load_spots_txt(path)
        self.spot_lbl.config(text=f"{len(self.model.settings.spots)} spots")
        self._schedule_preview()

    def _batch_denoise_tiffs(self):
        folder = self.model.folder or filedialog.askdirectory(
            parent=self, title="Choose Folder with TIFFs")
        if not folder:
            return
        token = self._job_token
        strength = max(22, int(round(self.model.settings.denoise or 22)))
        self._set_status(f"Batch denoising TIFFs in {os.path.basename(folder)}...")

        def work():
            try:
                res = M.batch_denoise_tiffs(folder, strength=strength)
                self._q.put(("done", token,
                             f"denoised {res['processed']} TIFFs (skipped {res['skipped']})"))
            except Exception:
                self._q.put(("error", token, traceback.format_exc()))
        threading.Thread(target=work, daemon=True).start()

    def _toggle_clip(self):
        self._clip_warn = self._clip.get()
        if self._last_gray is not None:
            self._show_preview(self._last_gray)
        else:
            self._schedule_preview()

    # ---- view ops ----------------------------------------------------------
    def model_prev(self):
        if not self.model.raw_list:
            return
        self.model.prev(); self._goto(self.model.index)

    def model_next(self):
        if not self.model.raw_list:
            return
        self.model.next(); self._goto(self.model.index)

    def _goto(self, idx):
        self.model.goto(idx)
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._update_exif()
        self._schedule_preview()
        if self._browse_mode == "list" and hasattr(self, "_file_lb"):
            self._file_lb.selection_clear(0, "end")
            if 0 <= self.model.index < self._file_lb.size():
                self._file_lb.selection_set(self.model.index)
                self._file_lb.see(self.model.index)

    def _rotate(self, q):
        self.model.settings.rotate_by(q); self._schedule_preview()

    def _flip(self):
        self.model.settings.flip_h(); self._schedule_preview()

    def _fit(self):
        self._view_scale = 0.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        if self._last_gray is not None:
            self._show_preview(self._last_gray)
        else:
            self._schedule_preview()

    def _zoom_step(self, factor):
        if self._last_gray is None:
            return
        if self._view_scale <= 0:
            cw = max(100, self.canvas.winfo_width() or 800)
            ch = max(100, self.canvas.winfo_height() or 600)
            h, w = self._last_gray.shape[:2]
            cur = min(cw / w, ch / h)
        else:
            cur = self._view_scale
        self._view_scale = max(0.05, min(4.0, cur * factor))
        self._show_preview(self._last_gray)

    def _one2one(self):
        self._view_scale = 1.0
        if self._last_gray is not None:
            self._show_preview(self._last_gray)
        else:
            self._schedule_preview()

    def _fine(self):
        self._schedule_preview(fine=self._fine_on.get())

    # ---- pan / browser -----------------------------------------------------
    def _space_press(self, _e):
        self._space_down = True

    def _space_release(self, _e):
        self._space_down = False
        self._pan_anchor = None

    def _pan_start(self, e):
        self._pan_anchor = (e.x, e.y)

    def _pan_drag(self, e):
        if self._pan_anchor is None:
            self._pan_anchor = (e.x, e.y)
            return
        dx, dy = e.x - self._pan_anchor[0], e.y - self._pan_anchor[1]
        self._pan_anchor = (e.x, e.y)
        self._pan_x += dx
        self._pan_y += dy
        if self._last_gray is not None:
            self._show_preview(self._last_gray)

    def _pan_end(self, _e):
        self._pan_anchor = None

    def _cycle_browser(self):
        order = {"off": "list", "list": "grid", "grid": "off"}
        self._browse_mode = order.get(self._browse_mode, "off")
        lbl = {"off": "List/Grid", "list": "List ON", "grid": "Grid ON"}[self._browse_mode]
        self._browse_btn.config(text=lbl)
        self._render_browser()

    def _render_browser(self):
        for w in self._browser_frame.winfo_children():
            w.destroy()
        self._thumb_refs = []
        if self._browse_mode == "off":
            self._browser_frame.grid_remove()
            return
        self._browser_frame.grid()
        if not self.model.raw_list:
            ttk.Label(self._browser_frame, text="No photos loaded").pack(padx=6, pady=6)
            return
        if self._browse_mode == "list":
            lb = tk.Listbox(self._browser_frame, height=5, exportselection=False)
            for i, name in enumerate(self.model.raw_list):
                lb.insert("end", f"{i + 1:02d}  {name}")
            sb = ttk.Scrollbar(self._browser_frame, command=lb.yview)
            lb.config(yscrollcommand=sb.set)
            lb.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            if 0 <= self.model.index < len(self.model.raw_list):
                lb.selection_set(self.model.index)
                lb.see(self.model.index)
            lb.bind("<<ListboxSelect>>",
                    lambda _e: lb.curselection() and self._goto(lb.curselection()[0]))
            self._file_lb = lb
            return
        # Thumbnail Grid mode (scrollable horizontal strip of embedded thumbs)
        gcan = tk.Canvas(self._browser_frame, height=92, background="#2b2b2b",
                         highlightthickness=0)
        gsb = ttk.Scrollbar(self._browser_frame, orient="horizontal", command=gcan.xview)
        gcan.configure(xscrollcommand=gsb.set)
        gcan.pack(fill="x", expand=True)
        gsb.pack(fill="x")
        inner = ttk.Frame(gcan)
        gcan.create_window((0, 0), window=inner, anchor="nw")
        for i, name in enumerate(self.model.raw_list[:30]):
            raw_p = os.path.join(self.model.folder, name)
            if raw_p not in self._thumb_cache:
                try:
                    self._thumb_cache[raw_p] = M.extract_thumb_pil(raw_p, size=(84, 56))
                except Exception:
                    self._thumb_cache[raw_p] = Image.new("L", (84, 56), 64)
            ph = ImageTk.PhotoImage(self._thumb_cache[raw_p])
            self._thumb_refs.append(ph)
            b = ttk.Button(inner, image=ph, text=name[:10], compound="top",
                           command=lambda idx=i: self._goto(idx))
            b.pack(side="left", padx=2, pady=2)
        inner.update_idletasks()
        gcan.configure(scrollregion=gcan.bbox("all"))

    # ---- interactive brush / spots / crop / pan on canvas ------------------
    def _canvas_click(self, e):
        if self._space_down:
            self._pan_start(e)
            return
        if self._crop_mode:
            nx, ny = self._event_to_norm(e)
            if nx is None:
                return
            self._crop_start = (e.x, e.y, nx, ny)
            return
        if self._spot_mode:
            nx, ny = self._event_to_norm(e)
            if nx is None:
                return
            r_norm = float(self._spot_radius.var.get()) * 0.005
            self.model.settings.spots.append({"x": nx, "y": ny, "r": r_norm})
            self.spot_lbl.config(text=f"{len(self.model.settings.spots)} spots")
            self._schedule_preview()
        elif self._brush_mode:
            self._stamp_at(e)

    def _canvas_drag(self, e):
        if self._space_down:
            self._pan_drag(e)
            return
        if self._crop_mode and self._crop_start is not None:
            if self._crop_rect_id is not None:
                self.canvas.delete(self._crop_rect_id)
            x0, y0 = self._crop_start[0], self._crop_start[1]
            self._crop_rect_id = self.canvas.create_rectangle(
                x0, y0, e.x, e.y, outline="#ffd040", width=2, dash=(4, 2))
            return
        if self._brush_mode:
            self._stamp_at(e)

    def _canvas_release(self, e):
        if self._space_down:
            self._pan_end(e)
            return
        if self._crop_mode and self._crop_start is not None:
            if self._crop_rect_id is not None:
                self.canvas.delete(self._crop_rect_id)
                self._crop_rect_id = None
            nx0, ny0 = self._crop_start[2], self._crop_start[3]
            nx1, ny1 = self._event_to_norm(e)
            self._crop_start = None
            if nx1 is not None and abs(nx1 - nx0) >= 0.03 and abs(ny1 - ny0) >= 0.03:
                self.model.settings.crop_box = (
                    min(nx0, nx1), min(ny0, ny1), max(nx0, nx1), max(ny0, ny1))
                self.model.settings.crop_ratio = "Free"
                self._crop_var.set("Free")
                self._crop_mode = False
                self._crop_btn.config(text="Box Crop")
                self._schedule_preview()

    def _stamp_at(self, e):
        nx, ny = self._event_to_norm(e)
        if nx is None:
            return
        s = self.model.settings
        sign = 1 if self._brush_mode == "lighten" else -1
        r = max(0.01, self._db_strength.var.get() / 100.0 * 0.2)
        s.dodge_mask = M.gaussian_stamp(
            s.dodge_mask, nx, ny, r, sign, self._db_strength.var.get())
        self._schedule_preview()

    def _event_to_norm(self, e):
        if not getattr(self, "_draw_box", None):
            return None, None
        x0, y0, x1, y1 = self._draw_box
        if x1 <= x0 or y1 <= y0 or not (x0 <= e.x <= x1 and y0 <= e.y <= y1):
            return None, None
        return ((e.x - x0) / (x1 - x0), (e.y - y0) / (y1 - y0))

    def _picker(self, e):
        nx, ny = self._event_to_norm(e)
        if nx is None:
            self.pick_lbl.config(text="picker: -")
            return
        g = getattr(self, "_last_gray", None)
        if g is None:
            return
        h, w = g.shape
        v = g[int(ny * (h - 1)), int(nx * (w - 1))]
        self.pick_lbl.config(text=f"picker: {int(v * 255)}  "
                                  f"({int(nx * w)},{int(ny * h)})")

    # ---- preview workers ---------------------------------------------------
    def _schedule_preview(self, fine=None):
        self._job_token += 1
        token = self._job_token
        raw = self.model.current_raw()
        if raw is None:
            return
        fine = self._fine_on.get() if fine is None else fine
        self._busy = True
        self._set_status(
            f"Rendering {os.path.basename(raw)} ({self.model.settings.look})...")

        def work():
            try:
                if fine:
                    g = self.model.full()
                else:
                    g = self.model.preview()
                self._q.put(("preview", token, g))
            except Exception:
                self._q.put(("error", token, traceback.format_exc()))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, token, payload = self._q.get_nowait()
                if kind == "done":
                    self.title("MONO — " + payload)
                    self._set_status(payload)
                    continue
                if token != self._job_token:
                    continue
                self._busy = False
                if kind == "preview":
                    self._show_preview(payload)
                elif kind == "error":
                    print(payload)
                    last_line = payload.strip().splitlines()[-1] if payload.strip() else "error"
                    self._set_status(f"Error: {last_line}")
        except queue.Empty:
            pass
        self.after(60, self._poll)

    def _show_preview(self, g):
        self._last_gray = g
        cw = max(100, self.canvas.winfo_width() or 800)
        ch = max(100, self.canvas.winfo_height() or 600)
        if self._clip_warn:
            rgb = M.clip_warn_u8(g)
            img = Image.fromarray(rgb, "RGB")
        else:
            img = M.to_pil(g, sepia=self.model.settings.sepia)
        scale = min(cw / img.width, ch / img.height)
        if self._view_scale and self._view_scale > 0:
            scale = self._view_scale
        nw, nh = max(1, int(img.width * scale)), max(1, int(img.height * scale))
        img = img.resize((nw, nh), Image.BILINEAR)
        x0 = (cw - nw) // 2 + int(round(self._pan_x))
        y0 = (ch - nh) // 2 + int(round(self._pan_y))
        self._draw_box = (x0, y0, x0 + nw, y0 + nh)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(x0, y0, anchor="nw", image=self._photo)
        self._update_analysis(g)
        self._draw_histogram(g)
        raw = self.model.current_raw()
        name = os.path.basename(raw) if raw else "-"
        if self._view_scale <= 0:
            zoom = "Fit"
        elif abs(self._view_scale - 1.0) < 1e-3:
            zoom = "1:1"
        else:
            zoom = f"{int(round(self._view_scale * 100))}%"
        look_desc = self.model.settings.look
        ir_id = self.model.settings.ir_recipe
        if ir_id and L.get_look(look_desc).get("special") != "ir_mono":
            look_desc = f"{look_desc} + {ir_id}"
        self._set_status(
            f"{self.model.index + 1}/{len(self.model.raw_list)}  {name}  |  "
            f"{look_desc}  |  {zoom}  ({g.shape[1]}x{g.shape[0]})")

    def _update_analysis(self, g):
        a = M.analysis(g)
        self.analysis_lbl.config(text=(
            f"mean   {a['mean']:.1f}\ndark    {a['dark']:.1f}%"
            f"\nbright {a['bright']:.1f}%\ndead   {a['dead_black']:.1f}%"
            f"\nblown  {a['blown']:.1f}%"))

    def _draw_histogram(self, g):
        c = self.hist
        c.delete("all")
        a = M.analysis(g)
        h = max(a["hist10"]) or 1
        bw = 180 / 10
        for i, v in enumerate(a["hist10"]):
            bh = (v / h) * 86
            c.create_rectangle(i * bw, 106 - bh, (i + 1) * bw - 1, 106,
                               fill="#888")
        for i in range(11):
            c.create_text(8 + i * 16, 8, text=M.ZONE_NAMES[i],
                          fill="#444", font=("Segoe UI", 6))

    def _update_exif(self):
        raw = self.model.current_raw()
        self.exif_text.delete("1.0", "end")
        if not raw:
            return
        info = M.exif_info(raw)
        if not info:
            self.exif_text.insert("1.0", os.path.basename(raw) + "\n(no EXIF)")
        else:
            self.exif_text.insert("1.0", "\n".join(f"{k}: {v}"
                                                   for k, v in info.items()))

    # ---- reco bar ----------------------------------------------------------
    def _shuffle_reco(self):
        import random
        pool = [en for _, en, _ in _LOOKS]
        random.shuffle(pool)
        new = pool[:len(_RECO)]
        for b, name in zip(self._reco_btns, new):
            b.config(text=name)
            b.configure(command=lambda n=name: self._apply_look(n))

    # ---- conversion --------------------------------------------------------
    def start_convert(self):
        if self.model.current_raw() is None:
            self._set_status("Select a RAW folder before converting")
            return
        out = filedialog.askdirectory(parent=self, title="Choose output folder")
        if not out:
            return
        token = self._job_token
        self._set_status(f"Converting to {out}...")

        def work():
            try:
                n = self.model.export(out)
                self._q.put(("done", token, f"converted {len(n)} files → {out}"))
            except Exception:
                self._q.put(("error", token, traceback.format_exc()))
        threading.Thread(target=work, daemon=True).start()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    folder = args[0] if args else None
    app = MonoApp(initial_folder=folder)
    app.mainloop()


if __name__ == "__main__":
    main()
