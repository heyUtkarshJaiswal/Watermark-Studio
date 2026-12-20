import os
import math
import io
import fitz
import tkinter as tk
from tkinter import filedialog, messagebox, colorchooser, ttk
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk


# A deliberately small palette: one permanent dark theme with a vivid lavender accent.
C = {
    "bg": "#0B1020",
    "surface": "#121A2D",
    "surface_2": "#19233A",
    "surface_3": "#202C47",
    "canvas": "#0E172A",
    "text": "#F4F5FC",
    "muted": "#AAB5CE",
    "subtle": "#9AA8C2",
    "border": "#293653",
    "accent": "#A99BFF",
    "accent_hover": "#BDB3FF",
    "accent_dark": "#2B2550",
    "white": "#FFFFFF",
    "success": "#78D6B0",
}


class FlatButton(tk.Canvas):
    """Canvas-painted control: no native Aqua button surface."""
    def __init__(self, parent, text, command, bg, fg, width=120, height=38, font=None, **kw):
        super().__init__(parent, width=width, height=height, bg=parent.cget("bg"), highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self.label, self.command, self.fill, self.ink = text, command, bg, fg
        self.face = font or ("Helvetica", 10, "bold")
        self.hover = False
        self.bind("<Configure>", self.paint)
        self.bind("<Enter>", lambda e: self.hover_state(True))
        self.bind("<Leave>", lambda e: self.hover_state(False))
        self.bind("<Button-1>", lambda e: self.invoke())
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<space>", lambda e: self.invoke())
        self.bind("<FocusIn>", self.paint)
        self.bind("<FocusOut>", self.paint)
    def invoke(self):
        return self.command()
    def hover_state(self, state):
        self.hover = state
        self.paint()
    def configure(self, cnf=None, **kw):
        if cnf: kw.update(cnf)
        for key, attr in (("text", "label"), ("bg", "fill"), ("fg", "ink")):
            if key in kw: setattr(self, attr, kw.pop(key))
        kw.pop("activebackground", None); kw.pop("activeforeground", None)
        if kw: super().configure(**kw)
        self.paint()
    config = configure
    def paint(self, event=None):
        self.delete("all")
        w,h=self.winfo_width(),self.winfo_height()
        if w<4 or h<4: return
        r=8; x=1; y=1; X=w-2; Y=h-2
        edge=C["accent"] if self.hover or self.focus_get()==self else C["border"]
        self.create_polygon(x+r,y,X-r,y,X,y,X,y+r,X,Y-r,X,Y,X-r,Y,x+r,Y,x,Y,x,Y-r,x,y+r,x,y, smooth=True, splinesteps=24, fill=self.fill, outline=edge)
        self.create_text(w/2,h/2,text=self.label,fill=self.ink,font=self.face)


class WatermarkStudio:
    POSITIONS = [
        ("Top left", "↖"), ("Top center", "↑"), ("Top right", "↗"),
        ("Center left", "←"), ("Center", "•"), ("Center right", "→"),
        ("Bottom left", "↙"), ("Bottom center", "↓"), ("Bottom right", "↘"),
    ]

    def __init__(self, root):
        self.root = root
        self.root.title("Watermark Studio")
        self.root.geometry("1180x840")
        self.root.minsize(1080, 790)
        self.root.configure(bg=C["bg"])

        self.original_image = None
        self.logo_image = None
        self.result_image = None
        self.preview_photo = None
        self.image_path = None

        self.watermark_type = tk.StringVar(value="Text")
        self.watermark_text = tk.StringVar(value="@yourwebsite.com")
        self.font_family = tk.StringVar(value="Helvetica")
        self.position = tk.StringVar(value="Bottom right")
        self.size_value = tk.DoubleVar(value=5.0)
        self.opacity_value = tk.DoubleVar(value=72.0)
        self.rotation_value = tk.DoubleVar(value=0)
        self.rotation_readout = tk.StringVar(value="0°")
        self.angle_input = tk.StringVar(value="0")
        self.use_text_background = tk.BooleanVar(value=False)
        self.text_color = "#FFFFFF"
        self.text_background_color = "#29233F"
        self.status = tk.StringVar(value="Your image stays on your device. Nothing is uploaded.")
        self.size_readout = tk.StringVar(value="5.0%")
        self.opacity_readout = tk.StringVar(value="72%")
        self.position_buttons = {}
        self.custom_center = None
        self.x_input = tk.StringVar(value="0")
        self.y_input = tk.StringVar(value="0")
        self.pdf = None
        self.page_index = 0
        self.page_states = {}
        self.all_pages = tk.BooleanVar(value=True)
        self.enabled = tk.BooleanVar(value=True)
        self.drag_offset = None
        self.preview_geometry = None
        self.watermark_bounds = None
        self.loading = False

        self._build_ui()
        self._refresh_result()
        self.root.bind("<Configure>", self._on_resize)
        self.root.bind("<Command-o>", lambda _e: self.upload_image())
        self.root.bind("<Control-o>", lambda _e: self.upload_image())
        self.root.bind("<Command-s>", lambda _e: self.save_image())
        self.root.bind("<Control-s>", lambda _e: self.save_image())

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # Header
        header = tk.Frame(self.root, bg=C["bg"])
        header.grid(row=0, column=0, sticky="ew", padx=34, pady=(24, 22))
        header.grid_columnconfigure(1, weight=1)

        brand_mark = tk.Label(
            header, text="w", bg=C["accent"], fg=C["bg"],
            font=("Helvetica", 19, "bold"), width=2, height=1, padx=2, pady=4
        )
        brand_mark.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 12))
        tk.Label(header, text="watermark studio", bg=C["bg"], fg=C["text"],
                 font=("Helvetica", 15, "bold")).grid(row=0, column=1, sticky="sw")
        tk.Label(header, text="A LITTLE SIGNATURE. A BIG DIFFERENCE.", bg=C["bg"],
                 fg=C["muted"], font=("Helvetica", 8, "bold")).grid(
                     row=1, column=1, sticky="nw", pady=(3, 0))

        self.upload_button = self._button(
            header, "＋   Upload image / PDF", self.upload_image, primary=True, padx=18, pady=11
        )
        self.upload_button.grid(row=0, column=2, rowspan=2, sticky="e")

        # Main two-panel layout
        main = tk.Frame(self.root, bg=C["bg"])
        main.grid(row=1, column=0, sticky="nsew", padx=34)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=3, uniform="panels")
        main.grid_columnconfigure(1, weight=2, uniform="panels")

        # Preview panel
        preview_panel = tk.Frame(main, bg=C["surface"], highlightthickness=1,
                                 highlightbackground=C["border"])
        preview_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        preview_panel.grid_rowconfigure(1, weight=1)
        preview_panel.grid_columnconfigure(0, weight=1)

        preview_head = tk.Frame(preview_panel, bg=C["surface"])
        preview_head.grid(row=0, column=0, sticky="ew", padx=22, pady=(19, 14))
        preview_head.grid_columnconfigure(0, weight=1)
        tk.Label(preview_head, text="Your canvas", bg=C["surface"], fg=C["text"],
                 font=("Helvetica", 14, "bold")).grid(row=0, column=0, sticky="w")
        self.image_badge = tk.Label(preview_head, text="WAITING FOR FILE",
                                    bg=C["surface_2"], fg=C["muted"],
                                    font=("Helvetica", 8, "bold"), padx=10, pady=6)
        self.image_badge.grid(row=0, column=1, sticky="e")

        canvas_wrap = tk.Frame(preview_panel, bg=C["surface"], padx=16, pady=0)
        canvas_wrap.grid(row=1, column=0, sticky="nsew")
        canvas_wrap.grid_rowconfigure(0, weight=1)
        canvas_wrap.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(canvas_wrap, bg=C["canvas"], highlightthickness=0,
                                bd=0, cursor="arrow")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", self._render_preview)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag_offset", None))

        preview_foot = tk.Frame(preview_panel, bg=C["surface"])
        preview_foot.grid(row=2, column=0, sticky="ew", padx=22, pady=(13, 17))
        preview_foot.grid_columnconfigure(0, weight=1)
        self.file_label = tk.Label(preview_foot, text="No image selected",
                                   bg=C["surface"], fg=C["muted"],
                                   font=("Helvetica", 9))
        self.file_label.grid(row=0, column=0, sticky="w")
        tk.Label(preview_foot, text="LIVE PREVIEW", bg=C["surface"], fg=C["accent"],
                 font=("Helvetica", 8, "bold")).grid(row=0, column=1, sticky="e")

        self.pdf_bar = tk.Frame(preview_panel, bg=C["surface"])
        self.page_label = tk.Label(self.pdf_bar, bg=C["surface"], fg=C["text"])
        self._button(self.pdf_bar, "Previous", lambda: self.change_page(-1), compact=True).pack(side="left")
        self.page_label.pack(side="left", expand=True)
        self._button(self.pdf_bar, "Next", lambda: self.change_page(1), compact=True).pack(side="left")
        self.scope_button = self._button(self.pdf_bar, "All pages: ON", self.toggle_scope, compact=True)
        self.scope_button.pack(side="left", padx=5)
        self.enable_button = self._button(self.pdf_bar, "Watermark: ON", self.toggle_enabled, compact=True)
        self.enable_button.pack(side="left")

        # Settings panel
        settings = tk.Frame(main, bg=C["surface"], highlightthickness=1,
                            highlightbackground=C["border"])
        settings.grid(row=0, column=1, sticky="nsew")
        settings.grid_columnconfigure(0, weight=1)
        scroll = tk.Canvas(settings, bg=C["surface"], highlightthickness=0)
        scroll.pack(side="left", fill="both", expand=True)
        bar = ttk.Scrollbar(settings, orient="vertical", command=scroll.yview)
        bar.pack(side="right", fill="y")
        scroll.configure(yscrollcommand=bar.set)
        inner = tk.Frame(scroll, bg=C["surface"], padx=20, pady=16)
        window = scroll.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: scroll.configure(scrollregion=scroll.bbox("all")))
        scroll.bind("<Configure>", lambda e: scroll.itemconfigure(window, width=e.width))
        def wheel(e):
            scroll.yview_scroll(-1 if e.delta > 0 else 1, "units")
        scroll.bind("<MouseWheel>", wheel)
        inner.bind("<MouseWheel>", wheel)

        tk.Label(inner, text="Make it yours", bg=C["surface"], fg=C["text"],
                 font=("Helvetica", 17, "bold")).pack(anchor="w")
        tk.Label(inner, text="A few thoughtful details, then you're done.",
                 bg=C["surface"], fg=C["muted"],
                 font=("Helvetica", 9)).pack(anchor="w", pady=(4, 11))

        self._section(inner, "WATERMARK STYLE")
        type_row = tk.Frame(inner, bg=C["surface"])
        type_row.pack(fill="x", pady=(7, 10))
        self.text_type_button = self._button(type_row, "T   Text", lambda: self.set_type("Text"),
                                            compact=True)
        self.text_type_button.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.logo_type_button = self._button(type_row, "◇   Logo", lambda: self.set_type("Logo"),
                                            compact=True)
        self.logo_type_button.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.text_controls = tk.Frame(inner, bg=C["surface"])
        self.text_controls.pack(fill="x")
        self._section(self.text_controls, "YOUR TEXT")
        self.text_entry = tk.Entry(
            self.text_controls, textvariable=self.watermark_text,
            bg=C["surface_2"], fg=C["text"], insertbackground=C["text"],
            relief="flat", bd=0, font=("Helvetica", 11),
            highlightthickness=1, highlightbackground=C["border"],
            highlightcolor=C["accent"]
        )
        self.text_entry.pack(fill="x", ipady=8, pady=(6, 8))
        self.text_entry.bind("<KeyRelease>", lambda _e: self._refresh_result())

        self._section(self.text_controls, "TYPEFACE")
        self.font_combo = ttk.Combobox(
            self.text_controls, textvariable=self.font_family, state="readonly",
            values=["Helvetica", "Arial", "Georgia", "Times New Roman", "Courier New"],
            style="Studio.TCombobox"
        )
        self.font_combo.pack(fill="x", pady=(6, 8), ipady=3)
        self.font_combo.bind("<<ComboboxSelected>>", lambda _e: self._refresh_result())

        self.logo_controls = tk.Frame(inner, bg=C["surface"])
        self.logo_button = self._button(self.logo_controls, "＋   Choose logo file", self.upload_logo,
                                        compact=False)

        # Position selector
        self.placement_heading = tk.Label(inner, text="PLACEMENT", bg=C["surface"], fg=C["muted"], font=("Helvetica", 8, "bold"))
        self.placement_heading.pack(anchor="w")
        position_grid = tk.Frame(inner, bg=C["surface"])
        position_grid.pack(anchor="w", pady=(6, 9))
        for idx, (label, glyph) in enumerate(self.POSITIONS):
            row, col = divmod(idx, 3)
            b = FlatButton(position_grid, text=glyph, command=lambda name=label: self.set_position(name),
                           bg=C["surface_2"], fg=C["text"], width=70, height=34,
                           font=("Helvetica", 15, "bold"))
            b.grid(row=row, column=col, padx=(0, 7), pady=(0, 6))
            self.position_buttons[label] = b

        coords = tk.Frame(inner, bg=C["surface"])
        coords.pack(fill="x", pady=(0, 8))
        for label, var in (("X", self.x_input), ("Y", self.y_input)):
            tk.Label(coords, text=label, bg=C["surface"], fg=C["text"]).pack(side="left")
            entry = tk.Entry(coords, textvariable=var, width=7, bg=C["surface_2"], fg=C["text"], insertbackground=C["text"], relief="flat")
            entry.pack(side="left", padx=5, ipady=4)
            entry.bind("<Return>", lambda e: self.apply_coords())
        self._button(coords, "Apply XY", self.apply_coords, compact=True).pack(side="left", fill="x", expand=True)
        tk.Label(inner, text="Centre coordinates: pixels / PDF points. Drag on canvas.", bg=C["surface"], fg=C["muted"], font=("Helvetica", 8)).pack(anchor="w", pady=(0, 7))
        self._slider(inner, "SIZE", self.size_value, self.size_readout,
                     1, 15, self._on_size_change)
        self._slider(inner, "OPACITY", self.opacity_value, self.opacity_readout,
                     10, 100, self._on_opacity_change)
        self._slider(inner, "ROTATION", self.rotation_value, self.rotation_readout,
                     -180, 180, self._on_rotation_change)
        angle_row = tk.Frame(inner, bg=C["surface"])
        angle_row.pack(fill="x", pady=(0, 6))
        tk.Label(angle_row, text="Angle (°)", bg=C["surface"], fg=C["text"], font=("Helvetica", 9)).pack(side="left")
        angle_entry = tk.Entry(angle_row, textvariable=self.angle_input, width=9,
                               bg=C["surface_2"], fg=C["text"], insertbackground=C["text"], relief="flat")
        angle_entry.pack(side="left", padx=8, ipady=4)
        angle_entry.bind("<Return>", lambda e: self._apply_angle())
        self._button(angle_row, "Apply", self._apply_angle, compact=True).pack(side="left", fill="x", expand=True, padx=(0, 5))
        self._button(angle_row, "Reset", self._reset_angle, compact=True).pack(side="left", fill="x", expand=True)

        self.text_style_row = tk.Frame(inner, bg=C["surface"])
        self.text_style_row.pack(fill="x", pady=(0, 6))
        self.text_color_button = self._button(
            self.text_style_row, "●  Text color", self.choose_text_color, compact=True
        )
        self.text_color_button.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.background_color_button = self._button(
            self.text_style_row, "▰  Background", self.choose_background_color, compact=True
        )
        self.background_color_button.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.bg_check = tk.Checkbutton(
            inner, text="Add a soft background behind text",
            variable=self.use_text_background, command=self._refresh_result,
            bg=C["surface"], fg=C["muted"], activebackground=C["surface"],
            activeforeground=C["text"], selectcolor=C["surface_2"],
            font=("Helvetica", 9), cursor="hand2", bd=0, highlightthickness=0
        )
        self.bg_check.pack(anchor="w", pady=(0, 6))

        # Primary action and concise helper copy
        self.save_button = self._button(inner, "↓   Export watermark", self.save_image,
                                        primary=True, padx=14, pady=13)
        self.save_button.pack(fill="x", side="bottom", pady=(8, 0))

        # Bottom status bar
        footer = tk.Frame(self.root, bg=C["bg"])
        footer.grid(row=2, column=0, sticky="ew", padx=36, pady=(12, 18))
        footer.grid_columnconfigure(0, weight=1)
        tk.Label(footer, textvariable=self.status, bg=C["bg"], fg=C["muted"],
                 font=("Helvetica", 9)).grid(row=0, column=0, sticky="w")
        tk.Label(footer, text="LOCAL  ·  PRIVATE  ·  YOURS", bg=C["bg"],
                 fg=C["subtle"], font=("Helvetica", 8, "bold")).grid(row=0, column=1, sticky="e")

        self._apply_type_state()
        self._update_position_buttons()
        self._apply_combobox_style()

    def _section(self, parent, text):
        tk.Label(parent, text=text, bg=C["surface"], fg=C["muted"],
                 font=("Helvetica", 8, "bold")).pack(anchor="w")

    def _button(self, parent, text, command, primary=False, compact=False, **kwargs):
        bg = C["accent"] if primary else C["surface_2"]
        fg = C["bg"] if primary else C["text"]
        btn = FlatButton(parent, text, command, bg, fg,
                         width=160 if primary else 120, height=44 if primary else 36,
                         font=("Helvetica", 10, "bold"))
        return btn

    def _slider(self, parent, title, variable, readout, low, high, callback):
        head = tk.Frame(parent, bg=C["surface"])
        head.pack(fill="x", pady=(0, 1))
        tk.Label(head, text=title, bg=C["surface"], fg=C["muted"],
                 font=("Helvetica", 8, "bold")).pack(side="left")
        tk.Label(head, textvariable=readout, bg=C["surface"], fg=C["accent"],
                 font=("Helvetica", 9, "bold")).pack(side="right")
        scale = tk.Scale(
            parent, from_=low, to=high, resolution=0.1 if title == "ROTATION" else (0.5 if title == "SIZE" else 1),
            orient="horizontal", variable=variable, showvalue=False,
            command=lambda _v: callback(), bg=C["surface"], fg=C["text"],
            troughcolor=C["surface_3"], activebackground=C["accent"],
            highlightthickness=0, bd=0, sliderlength=18, width=5,
        )
        scale.pack(fill="x", pady=(0, 4))
        return scale

    def _apply_combobox_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Studio.TCombobox", padding=9, fieldbackground=C["surface_2"],
            background=C["surface_2"], foreground=C["text"],
            arrowcolor=C["muted"], bordercolor=C["border"],
            lightcolor=C["border"], darkcolor=C["border"],
        )
        style.map(
            "Studio.TCombobox",
            fieldbackground=[("readonly", C["surface_2"])],
            foreground=[("readonly", C["text"])],
            selectbackground=[("readonly", C["surface_2"])],
            selectforeground=[("readonly", C["text"])],
        )

    # -------------------------------------------------------------- controls
    def set_type(self, kind):
        self.watermark_type.set(kind)
        self._apply_type_state()
        self._refresh_result()

    def _apply_type_state(self):
        is_text = self.watermark_type.get() == "Text"
        if is_text:
            self.logo_controls.pack_forget()
            self.text_controls.pack(fill="x", before=self.placement_heading)
            self.text_style_row.pack(fill="x", pady=(0, 6))
            self.bg_check.pack(anchor="w", pady=(0, 6))
        else:
            self.text_controls.pack_forget()
            self.text_style_row.pack_forget()
            self.bg_check.pack_forget()
            self.logo_controls.pack(fill="x", pady=(0, 17), before=self.placement_heading)
            self.logo_button.pack(fill="x")
        active_bg = C["accent_dark"]
        inactive_bg = C["surface_2"]
        active_fg = C["accent"]
        inactive_fg = C["text"]
        self.text_type_button.configure(bg=active_bg if is_text else inactive_bg,
                                        fg=active_fg if is_text else inactive_fg)
        self.logo_type_button.configure(bg=active_bg if not is_text else inactive_bg,
                                        fg=active_fg if not is_text else inactive_fg)
        self._update_position_buttons()

    def set_position(self, label):
        self.custom_center = None
        self.position.set(label)
        self._update_position_buttons()
        self._refresh_result()

    def _update_position_buttons(self):
        for label, button in self.position_buttons.items():
            selected = label == self.position.get()
            button.configure(
                bg=C["accent_dark"] if selected else C["surface_2"],
                fg=C["accent"] if selected else C["text"],
                activebackground=C["accent_dark"] if selected else C["surface_3"],
                activeforeground=C["accent" if selected else "text"],
            )

    def _on_size_change(self):
        self.size_readout.set(f"{self.size_value.get():.1f}%")
        self._refresh_result()

    def _on_opacity_change(self):
        self.opacity_readout.set(f"{int(self.opacity_value.get())}%")
        self._refresh_result()

    def _on_rotation_change(self):
        angle = self.rotation_value.get()
        self.rotation_readout.set(f"{angle:g}°")
        self.angle_input.set(f"{angle:g}")
        self._refresh_result()

    def _apply_angle(self):
        try:
            angle = float(self.angle_input.get().strip().rstrip("°"))
            if not math.isfinite(angle):
                raise ValueError
        except ValueError:
            self.status.set("Enter a valid numeric angle.")
            return
        if not -180 <= angle <= 180:
            angle = (angle + 180) % 360 - 180
        self.rotation_value.set(angle)
        self._on_rotation_change()

    def _reset_angle(self):
        self.rotation_value.set(0)
        self._on_rotation_change()

    def upload_image(self):
        path = filedialog.askopenfilename(
            title="Choose an image or PDF",
            filetypes=[("Supported files", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.pdf"), ("PDF", "*.pdf")],
        )
        if not path:
            return
        try:
            if path.lower().endswith(".pdf"):
                doc = fitz.open(path)
                if doc.needs_pass or not len(doc):
                    doc.close()
                    raise ValueError("Choose a non-encrypted, non-empty PDF.")
                if self.pdf: self.pdf.close()
                self.pdf = doc
                self.page_index = 0
                self.page_states = {}
                self.all_pages.set(True)
                self.enabled.set(True)
                self.custom_center = None
                self.image_path = path
                self.pdf_bar.grid(row=3, column=0, sticky="ew", padx=12, pady=8)
                self.load_page()
                return
            with Image.open(path) as opened:
                self.original_image = ImageOps.exif_transpose(opened).convert("RGBA")
            if self.pdf: self.pdf.close()
            self.pdf = None
            self.pdf_bar.grid_remove()
            self.enabled.set(True)
            self.custom_center = None
            self.image_path = path
            self.file_label.configure(text=os.path.basename(path))
            self.image_badge.configure(text="IMAGE READY", fg=C["success"])
            self.status.set("Looking good. Your watermark preview updates as you customize it.")
            self._refresh_result()
        except Exception as exc:
            messagebox.showerror("Couldn't open that image", str(exc))

    def upload_logo(self):
        path = filedialog.askopenfilename(
            title="Choose a logo",
            filetypes=[("Logo images", "*.png *.webp *.jpg *.jpeg *.bmp")],
        )
        if not path:
            return
        try:
            with Image.open(path) as opened:
                self.logo_image = opened.convert("RGBA")
            self.logo_button.configure(text=f"✓   {os.path.basename(path)}")
            self.status.set("Logo added. Adjust its size and placement to your liking.")
            self._refresh_result()
        except Exception as exc:
            messagebox.showerror("Couldn't open that logo", str(exc))

    def choose_text_color(self):
        picked = colorchooser.askcolor(color=self.text_color, title="Watermark text color")
        if picked and picked[1]:
            self.text_color = picked[1]
            self.text_color_button.configure(text=f"●  {self.text_color}", fg=C["text"])
            self._refresh_result()

    def choose_background_color(self):
        picked = colorchooser.askcolor(color=self.text_background_color,
                                       title="Watermark background color")
        if picked and picked[1]:
            self.text_background_color = picked[1]
            self.background_color_button.configure(text=f"▰  {self.text_background_color}")
            self._refresh_result()

    # --------------------------------------------------------- image output
    def _font_path(self, family):
        candidates = {
            "Arial": ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
                      "C:/Windows/Fonts/arial.ttf"],
            "Helvetica": ["/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf",
                          "C:/Windows/Fonts/arial.ttf"],
            "Georgia": ["/System/Library/Fonts/Supplemental/Georgia.ttf", "/Library/Fonts/Georgia.ttf",
                        "C:/Windows/Fonts/georgia.ttf"],
            "Times New Roman": ["/System/Library/Fonts/Supplemental/Times New Roman.ttf",
                                "/Library/Fonts/Times New Roman.ttf", "C:/Windows/Fonts/times.ttf"],
            "Courier New": ["/System/Library/Fonts/Supplemental/Courier New.ttf",
                            "/Library/Fonts/Courier New.ttf", "C:/Windows/Fonts/cour.ttf"],
        }
        for path in candidates.get(family, []) + [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        ]:
            if os.path.exists(path):
                return path
        return None

    def _get_position(self, width, height, item_width, item_height):
        margin = max(14, int(min(width, height) * 0.035))
        label = self.position.get().lower()
        if "left" in label:
            x = margin
        elif "right" in label:
            x = width - item_width - margin
        else:
            x = (width - item_width) // 2
        if label.startswith("top"):
            y = margin
        elif label.startswith("bottom"):
            y = height - item_height - margin
        else:
            y = (height - item_height) // 2
        return max(0, min(x, max(0, width - item_width))), max(0, min(y, max(0, height - item_height)))

    def create_watermarked_image(self):
        if self.original_image is None:
            return None
        image = self.original_image.copy()
        self.watermark_bounds = None
        if not self.enabled.get(): return image
        opacity = max(0, min(255, int(self.opacity_value.get() * 2.55)))
        scale = self.size_value.get() / 100.0

        if self.watermark_type.get() == "Text":
            text = self.watermark_text.get().strip()
            if not text:
                return image
            font_size = max(10, int(min(image.size) * scale))
            font_path = self._font_path(self.font_family.get())
            try:
                font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default()
            except OSError:
                font = ImageFont.load_default()
            measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
            stroke = max(1, font_size // 28)
            bbox = measure.textbbox((0, 0), text, font=font, stroke_width=stroke)
            text_width = max(1, bbox[2] - bbox[0])
            text_height = max(1, bbox[3] - bbox[1])
            pad = max(5, int(font_size * 0.22)) if self.use_text_background.get() else 0
            item_width, item_height = text_width + pad * 2, text_height + pad * 2
            x, y = 0, 0
            layer = Image.new("RGBA", (item_width, item_height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(layer)
            if self.use_text_background.get():
                bg_rgb = tuple(int(self.text_background_color[i:i + 2], 16) for i in (1, 3, 5))
                draw.rounded_rectangle((x, y, x + item_width, y + item_height),
                                       radius=max(3, font_size // 5), fill=(*bg_rgb, opacity))
            fg_rgb = tuple(int(self.text_color[i:i + 2], 16) for i in (1, 3, 5))
            draw.text((x + pad - bbox[0], y + pad - bbox[1]), text, font=font,
                      fill=(*fg_rgb, opacity), stroke_width=stroke,
                      stroke_fill=(0, 0, 0, int(opacity * 0.4)))
            self._place_rotated(image, layer)
        elif self.logo_image is not None:
            logo = self.logo_image.copy()
            max_dimension = max(12, int(min(image.size) * scale * 2.4))
            logo.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
            alpha = logo.getchannel("A")
            alpha = alpha.point(lambda value: int(value * opacity / 255))
            logo.putalpha(alpha)
            self._place_rotated(image, logo)
        return image

    def _place_rotated(self, image, watermark):
        # Determine the pivot before rotation; never re-anchor the rotated bounds.
        watermark.thumbnail(image.size, Image.Resampling.LANCZOS)
        x, y = self._get_position(image.width, image.height, watermark.width, watermark.height)
        cx, cy = x + watermark.width / 2, y + watermark.height / 2
        if self.custom_center is not None:
            cx, cy = self.custom_center[0] * image.width, self.custom_center[1] * image.height
        self.current_center = (cx, cy)
        ux, uy = self.units()
        self.x_input.set(f"{cx / image.width * ux:.2f}")
        self.y_input.set(f"{cy / image.height * uy:.2f}")
        angle = self.rotation_value.get()
        if angle:
            watermark = watermark.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=True)
        x = round(cx - watermark.width / 2)
        y = round(cy - watermark.height / 2)
        self.watermark_bounds = (x, y, x + watermark.width, y + watermark.height)
        self.overlay = (watermark, x, y)
        image.alpha_composite(watermark, (x, y))

    # -------------------------------------------------------------- preview
    def _refresh_result(self):
        if self.loading: return
        if self.original_image is None:
            self.result_image = None
            self._draw_empty_canvas()
            return
        try:
            self.result_image = self.create_watermarked_image()
            self._render_preview()
        except Exception as exc:
            self.status.set(f"Preview issue: {exc}")

    def _draw_empty_canvas(self):
        self.canvas.delete("all")
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        for x in range(14, width, 28):
            for y in range(14, height, 28):
                self.canvas.create_oval(x, y, x + 2, y + 2,
                                        fill=C["surface_3"], outline="")
        cx, cy = width // 2, height // 2
        self.canvas.create_oval(cx - 31, cy - 31, cx + 31, cy + 31,
                                fill=C["accent_dark"], outline="")
        self.canvas.create_text(cx, cy - 1, text="＋", fill=C["accent"],
                                font=("Helvetica", 27, "bold"))
        self.canvas.create_text(cx, cy + 57, text="A fresh canvas awaits",
                                fill=C["text"], font=("Helvetica", 15, "bold"))
        self.canvas.create_text(cx, cy + 84, text="Upload a photo to add your signature",
                                fill=C["muted"], font=("Helvetica", 10))
        self.canvas.create_text(cx, cy + 126, text="PNG  /  JPG  /  WEBP",
                                fill=C["subtle"], font=("Helvetica", 8, "bold"))

    def _render_preview(self, _event=None):
        if self.original_image is None:
            self._draw_empty_canvas()
            return
        if self.result_image is None:
            return
        self.canvas.delete("all")
        width = max(20, self.canvas.winfo_width() - 34)
        height = max(20, self.canvas.winfo_height() - 34)
        preview = self.result_image.copy()
        preview.thumbnail((width, height), Image.Resampling.LANCZOS)
        self.preview_geometry = ((self.canvas.winfo_width() // 2 - preview.width / 2), (self.canvas.winfo_height() // 2 - preview.height / 2), preview.width, preview.height)
        self.preview_photo = ImageTk.PhotoImage(preview)
        self.canvas.create_image(self.canvas.winfo_width() // 2,
                                 self.canvas.winfo_height() // 2,
                                 image=self.preview_photo, anchor="center")

    def _on_canvas_click(self, _event=None):
        if self.original_image is None:
            self.upload_image()
            return
        if not self.watermark_bounds or not self.preview_geometry: return
        px, py = self.canvas_point(_event)
        x0,y0,x1,y1 = self.watermark_bounds
        if x0 <= px <= x1 and y0 <= py <= y1:
            cx,cy = self.current_center
            self.drag_offset = (px-cx, py-cy)

    def canvas_point(self, event):
        x,y,w,h = self.preview_geometry
        return (event.x-x)*self.original_image.width/w, (event.y-y)*self.original_image.height/h

    def _drag(self, event):
        if self.drag_offset is None: return
        x,y = self.canvas_point(event)
        self.custom_center = (max(0,min(1,(x-self.drag_offset[0])/self.original_image.width)), max(0,min(1,(y-self.drag_offset[1])/self.original_image.height)))
        self.position.set("Custom")
        self._update_position_buttons()
        self._refresh_result()

    def units(self):
        if self.pdf is not None:
            r = self.pdf[self.page_index].rect
            return r.width, r.height
        return self.original_image.size if self.original_image else (1,1)

    def apply_coords(self):
        if self.original_image is None: return
        try:
            x,y = float(self.x_input.get()), float(self.y_input.get())
            w,h = self.units()
            if not (0 <= x <= w and 0 <= y <= h): raise ValueError
        except ValueError:
            self.status.set("Coordinates must be inside the image or page.")
            return
        self.custom_center = (x/w,y/h)
        self.position.set("Custom")
        self._update_position_buttons()
        self._refresh_result()

    def snapshot(self):
        keys = ("watermark_type", "watermark_text", "font_family", "position", "size_value", "opacity_value", "rotation_value", "use_text_background", "enabled")
        return ({k:getattr(self,k).get() for k in keys}, self.custom_center, self.text_color, self.text_background_color, self.logo_image)

    def restore(self, state):
        self.loading = True
        values,self.custom_center,self.text_color,self.text_background_color,self.logo_image = state
        for k,v in values.items(): getattr(self,k).set(v)
        self._apply_type_state()
        self._on_size_change(); self._on_opacity_change(); self._on_rotation_change()
        self.text_color_button.configure(text=self.text_color)
        self.background_color_button.configure(text=self.text_background_color)
        self.logo_button.configure(text="Logo loaded" if self.logo_image else "Choose logo file")
        self.loading = False

    def load_page(self):
        page = self.pdf[self.page_index]
        pix = page.get_pixmap(matrix=fitz.Matrix(2,2), alpha=False)
        self.original_image = Image.frombytes("RGB", (pix.width,pix.height),pix.samples).convert("RGBA")
        self.page_label.configure(text=f"{self.page_index+1} / {len(self.pdf)}")
        self.file_label.configure(text=os.path.basename(self.image_path))
        self.image_badge.configure(text="PDF READY", fg=C["success"])
        self.scope_button.configure(text="All pages: ON" if self.all_pages.get() else "All pages: OFF")
        self.enable_button.configure(text="Watermark: ON" if self.enabled.get() else "Watermark: OFF")
        self._refresh_result()

    def change_page(self, delta):
        target = self.page_index + delta
        if not 0 <= target < len(self.pdf): return
        if not self.all_pages.get():
            self.page_states[self.page_index] = self.snapshot()
            self.restore(self.page_states.get(target, self.blank_state))
        self.page_index = target
        self.load_page()

    def toggle_scope(self):
        if self.all_pages.get():
            self.all_pages.set(False)
            self.page_states = {self.page_index:self.snapshot()}
            state = self.snapshot()
            state[0]["enabled"] = False
            self.blank_state = state
        else:
            self.all_pages.set(True)
            self.enabled.set(True)
        self.load_page()

    def toggle_enabled(self):
        self.enabled.set(not self.enabled.get())
        self.load_page()

    def export_pdf(self):
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile="watermarked.pdf")
        if not path: return
        if os.path.abspath(path) == os.path.abspath(self.image_path):
            messagebox.showerror("Choose another file", "Keep your original PDF unchanged.")
            return
        current = self.snapshot(); index = self.page_index
        if not self.all_pages.get(): self.page_states[index] = current
        try:
            with fitz.open(stream=self.pdf.tobytes(), filetype="pdf") as out:
                for i,page in enumerate(out):
                    self.page_index = i
                    self.restore(current if self.all_pages.get() else self.page_states.get(i,self.blank_state))
                    if not self.enabled.get(): continue
                    # Render watermark alone at 2 pixels per PDF point, not the page content.
                    r = page.rect
                    self.original_image = Image.new("RGBA", (max(1,round(r.width*2)),max(1,round(r.height*2))))
                    self.overlay = None
                    layer = self.create_watermarked_image()
                    if self.overlay is None: continue
                    # Full-page transparent overlay preserves the original PDF content.
                    buf = io.BytesIO(); layer.save(buf,format="PNG")
                    page.insert_image(page.rect * page.derotation_matrix, stream=buf.getvalue(), rotate=page.rotation, overlay=True)
                out.save(path, garbage=3, deflate=True)
            messagebox.showinfo("Exported", "Your watermarked PDF is ready.")
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc))
        finally:
            self.page_index = index
            self.restore(current)
            self.load_page()

    def _on_resize(self, event=None):
        if event is None or event.widget == self.root:
            if self.original_image is None:
                self._draw_empty_canvas()
            else:
                self._render_preview()

    # ---------------------------------------------------------------- export
    def save_image(self):
        if self.pdf is not None:
            return self.export_pdf()
        if self.original_image is None:
            messagebox.showinfo("No image yet", "Upload an image before exporting your watermark.")
            return
        result = self.create_watermarked_image()
        if result is None:
            return
        base = os.path.splitext(os.path.basename(self.image_path or "watermarked-image"))[0]
        path = filedialog.asksaveasfilename(
            title="Export watermarked image", initialfile=f"{base}-watermarked.png",
            defaultextension=".png",
            filetypes=[("PNG image", "*.png"), ("JPEG image", "*.jpg *.jpeg"),
                       ("WebP image", "*.webp")],
        )
        if not path:
            return
        try:
            extension = os.path.splitext(path)[1].lower()
            if extension in (".jpg", ".jpeg"):
                background = Image.new("RGB", result.size, "white")
                background.paste(result, mask=result.getchannel("A"))
                background.save(path, quality=95)
            elif extension == ".webp":
                result.save(path, quality=95)
            else:
                result.save(path)
            self.status.set(f"Exported · {os.path.basename(path)}")
            messagebox.showinfo("All done", "Your watermarked image is ready.")
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc))


if __name__ == "__main__":
    root = tk.Tk()
    app = WatermarkStudio(root)
    root.mainloop()
