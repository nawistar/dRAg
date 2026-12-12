import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk


class PerspectiveTransformApp:
    """마우스 드래그 및 줌/팬을 통해 이미지 원근 변환을 수행하는 GUI 앱"""

    THEMES = {
        "light": {
            "bg": "#EAF4FC",
            "canvas_bg": "#F4F9FE",
            "canvas_border": "#B6D4FE",
            "text": "#1E293B",
            "upload_bg": "#0A58CA",
            "upload_fg": "#FFFFFF",
            "preview_bg": "#0284C7",
            "preview_fg": "#FFFFFF",
            "save_bg": "#15803D",
            "save_fg": "#FFFFFF",
            "secondary_bg": "#FFFFFF",
            "secondary_fg": "#0A58CA",
            "entry_bg": "#FFFFFF",
            "line_color": "#0A58CA",
            "guide_border": "#93C5FD",
        },
        "dark": {
            "bg": "#0B192C",
            "canvas_bg": "#112240",
            "canvas_border": "#233554",
            "text": "#E2E8F0",
            "upload_bg": "#3B82F6",
            "upload_fg": "#0B192C",
            "preview_bg": "#8B5CF6",
            "preview_fg": "#FFFFFF",
            "save_bg": "#FF8A5B",
            "save_fg": "#0B192C",
            "secondary_bg": "#1E293B",
            "secondary_fg": "#60A5FA",
            "entry_bg": "#1E293B",
            "line_color": "#38BDF8",
            "guide_border": "#334155",
        },
    }

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("이미지 원근 변환")

        # 메인 창 화면 중앙 배치
        win_w, win_h = 1120, 860
        x = (self.root.winfo_screenwidth() - win_w) // 2
        y = (self.root.winfo_screenheight() - win_h) // 2
        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")

        # 테마 및 이미지 상태 변수
        self.theme_mode = "light"
        self.file_path = ""
        self.orig_image: np.ndarray | None = None
        self.tk_image: ImageTk.PhotoImage | None = None
        self.transformed_image: np.ndarray | None = None
        self.preview_win: tk.Toplevel | None = None

        # 줌(확대/축소) 및 팬(화면 이동) 상태 변수
        self.base_scale = 1.0
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.img_offset_x = 0.0
        self.img_offset_y = 0.0
        self.is_panning = False
        self.pan_start_x = 0
        self.pan_start_y = 0

        # 꼭짓점 및 고화질 핸들 이미지 캐시
        self.points: list[list[float]] = []
        self.selected_point_idx: int | None = None
        self._render_key = None
        self._handle_images: dict[str, ImageTk.PhotoImage] = {}

        self._build_handle_sprites()
        self._create_widgets()
        self._bind_shortcuts()
        self._apply_theme()

    def _build_handle_sprites(self):
        """PIL 4배 슈퍼샘플링으로 매끄러운 원형 꼭짓점 핸들 생성"""
        radius = 6
        scale = 4
        size = (radius * 2 + 4) * scale

        def make_circle(fill_rgba: tuple[int, int, int, int], outline_rgba: tuple[int, int, int, int]) -> ImageTk.PhotoImage:
            img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            pad = 2 * scale
            draw.ellipse([pad, pad, size - pad, size - pad], fill=fill_rgba, outline=outline_rgba, width=2 * scale)
            smooth = img.resize((radius * 2 + 4, radius * 2 + 4), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(smooth)

        self._handle_images["normal_light"] = make_circle((10, 88, 202, 235), (255, 255, 255, 255))
        self._handle_images["normal_dark"] = make_circle((56, 189, 248, 235), (15, 23, 42, 255))
        self._handle_images["active"] = make_circle((255, 90, 95, 115), (255, 255, 255, 210))

    def _create_widgets(self):
        """상단 툴바, 중앙 캔버스, 하단 저장 바 위젯 생성"""
        self.style = ttk.Style()
        self.style.theme_use("clam")

        btn_font = ("맑은 고딕", 10, "bold")
        label_font = ("맑은 고딕", 11, "bold")

        # 1. 상단 툴바
        self.top_frame = tk.Frame(self.root, pady=12, padx=15)
        self.top_frame.pack(side=tk.TOP, fill=tk.X)

        self.btn_load = tk.Button(
            self.top_frame, text="📂 업로드", command=self.load_image,
            font=btn_font, padx=14, pady=7, relief=tk.FLAT, cursor="hand2"
        )
        self.btn_load.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_reset = tk.Button(
            self.top_frame, text="↺ 초기화", command=self.reset_points,
            font=btn_font, padx=14, pady=7, relief=tk.SOLID, bd=1, state=tk.DISABLED, cursor="hand2"
        )
        self.btn_reset.pack(side=tk.LEFT, padx=8)

        self.btn_transform = tk.Button(
            self.top_frame, text="👁 미리보기", command=self.toggle_preview_window,
            font=btn_font, padx=14, pady=7, relief=tk.FLAT, state=tk.DISABLED, cursor="hand2"
        )
        self.btn_transform.pack(side=tk.LEFT, padx=8)

        # 우측 상단 컨트롤: 테마 토글 및 확대/축소(+/-)
        self.btn_theme = tk.Button(
            self.top_frame, text="🌙 다크", command=self.toggle_theme,
            font=btn_font, padx=12, pady=7, relief=tk.SOLID, bd=1, cursor="hand2"
        )
        self.btn_theme.pack(side=tk.RIGHT, padx=(8, 0))

        self.btn_zoom_in = tk.Button(
            self.top_frame, text="+", command=lambda: self.adjust_zoom(1.2),
            font=("맑은 고딕", 11, "bold"), width=3, pady=5, relief=tk.SOLID, bd=1, cursor="hand2"
        )
        self.btn_zoom_in.pack(side=tk.RIGHT, padx=2)

        self.lbl_zoom = tk.Label(self.top_frame, text="100%", font=("맑은 고딕", 12, "bold"), width=6)
        self.lbl_zoom.pack(side=tk.RIGHT, padx=4)

        self.btn_zoom_out = tk.Button(
            self.top_frame, text="-", command=lambda: self.adjust_zoom(1 / 1.2),
            font=("맑은 고딕", 11, "bold"), width=3, pady=5, relief=tk.SOLID, bd=1, cursor="hand2"
        )
        self.btn_zoom_out.pack(side=tk.RIGHT, padx=2)

        # 2. 중앙 이미지 업로드/편집 캔버스
        self.canvas_frame = tk.Frame(self.root, bd=2, relief=tk.GROOVE)
        self.canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=15, pady=4)

        self.canvas = tk.Canvas(self.canvas_frame, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        self.canvas.bind("<ButtonPress-2>", self.on_pan_start)
        self.canvas.bind("<B2-Motion>", self.on_pan_move)
        self.canvas.bind("<ButtonPress-3>", self.on_pan_start)
        self.canvas.bind("<B3-Motion>", self.on_pan_move)
        self.canvas.bind("<ButtonRelease-2>", self.on_mouse_up)
        self.canvas.bind("<ButtonRelease-3>", self.on_mouse_up)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Shift-MouseWheel>", self.on_shift_mouse_wheel)
        self.canvas.bind("<Configure>", lambda _e: self.redraw_canvas())

        # 3. 하단 파일 저장 바
        self.bottom_frame = tk.Frame(self.root, pady=14, padx=15)
        self.bottom_frame.pack(side=tk.BOTTOM, fill=tk.X)

        self.lbl_filename = tk.Label(self.bottom_frame, text="파일명:", font=label_font)
        self.lbl_filename.pack(side=tk.LEFT, padx=5)

        self.entry_filename = tk.Entry(self.bottom_frame, font=("맑은 고딕", 11), width=42, relief=tk.SOLID, bd=1)
        self.entry_filename.pack(side=tk.LEFT, padx=5)

        self.lbl_format = tk.Label(self.bottom_frame, text="형식:", font=label_font)
        self.lbl_format.pack(side=tk.LEFT, padx=10)

        self.format_combobox = ttk.Combobox(
            self.bottom_frame, values=["png", "jpg", "jpeg", "webp"], width=8, state="readonly", font=("맑은 고딕", 11)
        )
        self.format_combobox.set("")
        self.format_combobox.pack(side=tk.LEFT, padx=5)

        self.btn_save = tk.Button(
            self.bottom_frame, text="💾 저장하기", command=self.save_image,
            font=btn_font, padx=16, pady=7, relief=tk.FLAT, state=tk.DISABLED, cursor="hand2"
        )
        self.btn_save.pack(side=tk.RIGHT, padx=5)

    def _bind_shortcuts(self):
        """키보드 단축키 등록"""
        self.root.bind("<Control-s>", lambda _e: self._trigger_quick_save())
        self.root.bind("<Control-S>", lambda _e: self._trigger_quick_save())
        self.root.bind("<Control-plus>", lambda _e: self.adjust_zoom(1.2))
        self.root.bind("<Control-equal>", lambda _e: self.adjust_zoom(1.2))
        self.root.bind("<Control-KP_Add>", lambda _e: self.adjust_zoom(1.2))
        self.root.bind("<Control-minus>", lambda _e: self.adjust_zoom(1 / 1.2))
        self.root.bind("<Control-KP_Subtract>", lambda _e: self.adjust_zoom(1 / 1.2))
        self.root.bind("<Control-0>", lambda _e: self.reset_zoom())
        self.root.bind("<space>", self._on_toggle_key)
        self.root.bind("<Return>", self._on_toggle_key)

    def _on_toggle_key(self, event):
        """입력창 포커스가 아닐 때 Space/Enter로 미리보기 창 열기/닫기"""
        if self.orig_image is None:
            return
        if isinstance(event.widget, (tk.Entry, ttk.Combobox)):
            return
        self.toggle_preview_window()
        return "break"

    def _trigger_quick_save(self):
        if str(self.btn_save["state"]) == "normal":
            self.save_image()

    def toggle_theme(self):
        """라이트/다크 모드 전환"""
        self.theme_mode = "dark" if self.theme_mode == "light" else "light"
        self._apply_theme()
        self.redraw_canvas()

    def _apply_theme(self):
        """현재 테마 색상을 콤보박스 포함 전체 UI에 적용"""
        t = self.THEMES[self.theme_mode]
        self.root.configure(bg=t["bg"])
        self.top_frame.configure(bg=t["bg"])
        self.bottom_frame.configure(bg=t["bg"])
        self.canvas_frame.configure(bg=t["canvas_border"])
        self.canvas.configure(bg=t["canvas_bg"])

        # 콤보박스 스타일을 현재 테마에 맞게 갱신
        self.style.configure(
            "TCombobox",
            fieldbackground=t["entry_bg"],
            background=t["secondary_bg"],
            foreground=t["text"],
            arrowcolor=t["text"],
            bordercolor=t["canvas_border"],
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", t["entry_bg"])],
            foreground=[("readonly", t["text"])],
            selectbackground=[("readonly", t["upload_bg"])],
            selectforeground=[("readonly", t["upload_fg"])],
        )

        self.btn_load.configure(bg=t["upload_bg"], fg=t["upload_fg"])
        self.btn_reset.configure(bg=t["secondary_bg"], fg=t["secondary_fg"])
        self.btn_transform.configure(bg=t["preview_bg"], fg=t["preview_fg"])
        self.btn_save.configure(bg=t["save_bg"], fg=t["save_fg"])

        is_dark = self.theme_mode == "dark"
        self.btn_theme.configure(
            text="☀ 라이트" if is_dark else " 🌙 다크 ",
            bg=t["secondary_bg"],
            fg=t["secondary_fg"],
        )
        self.btn_zoom_in.configure(bg=t["secondary_bg"], fg=t["secondary_fg"])
        self.btn_zoom_out.configure(bg=t["secondary_bg"], fg=t["secondary_fg"])
        self.lbl_zoom.configure(bg=t["bg"], fg=t["text"])

        self.lbl_filename.configure(bg=t["bg"], fg=t["text"])
        self.lbl_format.configure(bg=t["bg"], fg=t["text"])
        self.entry_filename.configure(bg=t["entry_bg"], fg=t["text"], insertbackground=t["text"])

    def load_image(self):
        """이미지 업로드 및 초기 상태 설정"""
        filetypes = [("이미지 파일", "*.png *.jpg *.jpeg *.webp *.bmp *.jfif"), ("모든 파일", "*.*")]
        path = filedialog.askopenfilename(title="이미지 선택", filetypes=filetypes)
        if not path:
            return

        try:
            loaded_img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        except (OSError, cv2.error, ValueError, MemoryError):
            loaded_img = None
        if loaded_img is None or min(loaded_img.shape[:2]) < 2:
            messagebox.showerror("에러", "이미지를 불러올 수 없습니다.")
            return

        self._close_preview_window()
        self._render_key = None
        self.selected_point_idx = None
        self.is_panning = False
        self.file_path = path
        self.orig_image = loaded_img
        self.transformed_image = None
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.lbl_zoom.config(text="100%")

        base_name, ext = os.path.splitext(os.path.basename(path))
        clean_ext = ext.lstrip(".").lower()

        self.entry_filename.delete(0, tk.END)
        self.entry_filename.insert(0, f"{base_name}_transformed")
        self.format_combobox.set(clean_ext if clean_ext in ["png", "jpg", "jpeg", "webp"] else "png")

        self._set_default_points()
        self.btn_reset.config(state=tk.NORMAL)
        self.btn_transform.config(state=tk.NORMAL)
        self.btn_save.config(state=tk.NORMAL)

        self.redraw_canvas()

    def _set_default_points(self):
        """이미지 상하좌우 10% 안쪽을 초기 4개 꼭짓점으로 설정"""
        if self.orig_image is None:
            return
        h, w = self.orig_image.shape[:2]
        w, h = w - 1, h - 1
        mw, mh = w * 0.1, h * 0.1
        self.points = [
            [mw, mh],
            [w - mw, mh],
            [w - mw, h - mh],
            [mw, h - mh],
        ]

    @property
    def total_scale(self) -> float:
        return self.base_scale * self.zoom_factor

    def _clamp_pan(self, cw: int, ch: int, disp_w: float, disp_h: float):
        """이미지가 캔버스 밖으로 완전히 벗어나지 않도록 이동(pan) 범위 제한"""
        max_pan_x = max(0.0, (cw + disp_w) / 2.0 - min(80.0, cw, disp_w))
        max_pan_y = max(0.0, (ch + disp_h) / 2.0 - min(80.0, ch, disp_h))
        self.pan_x = max(-max_pan_x, min(self.pan_x, max_pan_x))
        self.pan_y = max(-max_pan_y, min(self.pan_y, max_pan_y))

    def adjust_zoom(self, factor: float, pivot_x: float | None = None, pivot_y: float | None = None):
        """기준점 중심으로 확대/축소"""
        if self.orig_image is None:
            return

        img_h, img_w = self.orig_image.shape[:2]
        new_zoom = max(0.5, min(self.zoom_factor * factor, 8.0))
        if abs(new_zoom - self.zoom_factor) < 1e-4:
            return

        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        px = cw / 2.0 if pivot_x is None else pivot_x
        py = ch / 2.0 if pivot_y is None else pivot_y

        img_x = (px - self.img_offset_x) / self.total_scale
        img_y = (py - self.img_offset_y) / self.total_scale

        self.zoom_factor = new_zoom
        new_scale = self.base_scale * self.zoom_factor
        disp_w = img_w * new_scale
        disp_h = img_h * new_scale

        base_ox = (cw - disp_w) / 2.0
        base_oy = (ch - disp_h) / 2.0
        self.pan_x = px - img_x * new_scale - base_ox
        self.pan_y = py - img_y * new_scale - base_oy
        self._clamp_pan(cw, ch, disp_w, disp_h)

        self.lbl_zoom.config(text=f"{int(round(self.zoom_factor * 100))}%")
        self.redraw_canvas()

    def reset_zoom(self):
        """배율 및 위치 초기화"""
        if self.orig_image is None:
            return
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.lbl_zoom.config(text="100%")
        self.redraw_canvas()

    def on_mouse_wheel(self, event):
        """Ctrl+휠 줌 / 두 손가락 상하 스크롤 이동"""
        if self.orig_image is None:
            return
        if event.state & 0x0004:
            factor = 1.12 if event.delta > 0 else (1 / 1.12)
            self.adjust_zoom(factor, event.x, event.y)
        else:
            self.pan_y += event.delta * 0.5
            self.redraw_canvas()

    def on_shift_mouse_wheel(self, event):
        """두 손가락 좌우 스크롤 이동"""
        if self.orig_image is None:
            return
        self.pan_x += event.delta * 0.5
        self.redraw_canvas()

    def on_pan_start(self, event):
        """우클릭/휠 클릭 드래그로 화면 이동 시작"""
        if self.orig_image is None:
            return
        self.is_panning = True
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def on_pan_move(self, event):
        """화면 이동"""
        if self.is_panning and self.orig_image is not None:
            self.pan_x += event.x - self.pan_start_x
            self.pan_y += event.y - self.pan_start_y
            self.pan_start_x = event.x
            self.pan_start_y = event.y
            self.redraw_canvas()

    def _draw_empty_state(self, cw: int, ch: int):
        """업로드 전 깔끔한 가이드 박스 및 제목 표시"""
        t = self.THEMES[self.theme_mode]
        pad = 60
        if cw > pad * 2 and ch > pad * 2:
            self.canvas.create_rectangle(
                pad, pad, cw - pad, ch - pad,
                outline=t["guide_border"], width=2, dash=(8, 6)
            )
        self.canvas.create_text(
            cw // 2, ch // 2,
            text="🖼️클릭하여 이미지 업로드",
            fill=t["text"], font=("맑은 고딕", 15, "bold")
        )

    def redraw_canvas(self):
        """캔버스 렌더링"""
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 10 or ch < 10:
            return

        self.canvas.delete("all")

        if self.orig_image is None:
            self._draw_empty_state(cw, ch)
            return

        orig_img = self.orig_image
        img_h, img_w = orig_img.shape[:2]
        self.base_scale = min(cw / img_w, ch / img_h)
        scale = self.total_scale

        disp_w = max(1, int(img_w * scale))
        disp_h = max(1, int(img_h * scale))
        self._clamp_pan(cw, ch, float(disp_w), float(disp_h))

        self.img_offset_x = round((cw - disp_w) / 2.0 + self.pan_x)
        self.img_offset_y = round((ch - disp_h) / 2.0 + self.pan_y)

        # 확대 시에도 화면에 보이는 영역만 렌더링하고, 꼭짓점 이동 시 이미지를 재사용한다.
        left = max(0, int(np.ceil(self.img_offset_x)))
        top = max(0, int(np.ceil(self.img_offset_y)))
        right = min(cw, int(np.ceil(self.img_offset_x + disp_w)))
        bottom = min(ch, int(np.ceil(self.img_offset_y + disp_h)))
        key = (left, top, right, bottom, scale, self.img_offset_x, self.img_offset_y)
        if right > left and bottom > top:
            if key != self._render_key:
                matrix = np.array([[scale, 0, self.img_offset_x - left],
                                   [0, scale, self.img_offset_y - top]], dtype=np.float64)
                interp = cv2.INTER_NEAREST if scale > 2.5 else cv2.INTER_LINEAR
                if scale < 1 and self.zoom_factor <= 1:
                    resized = cv2.resize(orig_img, (disp_w, disp_h), interpolation=cv2.INTER_AREA)
                    x = max(0, left - int(np.ceil(self.img_offset_x)))
                    y = max(0, top - int(np.ceil(self.img_offset_y)))
                    resized = resized[y:y + bottom - top, x:x + right - left]
                else:
                    resized = cv2.warpAffine(orig_img, matrix, (right - left, bottom - top),
                                             flags=interp, borderMode=cv2.BORDER_REPLICATE)
                rgb_img = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
                self.tk_image = ImageTk.PhotoImage(Image.fromarray(rgb_img))
                self._render_key = key
            self.canvas.create_image(left, top, anchor=tk.NW, image=self.tk_image)

        disp_points = [
            (px * scale + self.img_offset_x, py * scale + self.img_offset_y)
            for px, py in self.points
        ]

        line_color = self.THEMES[self.theme_mode]["line_color"]
        for i in range(4):
            p1, p2 = disp_points[i], disp_points[(i + 1) % 4]
            self.canvas.create_line(p1[0], p1[1], p2[0], p2[1], fill=line_color, width=2)

        normal_sprite = self._handle_images[f"normal_{self.theme_mode}"]
        for i, (dx, dy) in enumerate(disp_points):
            sprite = self._handle_images["active"] if self.selected_point_idx == i else normal_sprite
            self.canvas.create_image(int(round(dx)), int(round(dy)), image=sprite, anchor=tk.CENTER)

    def _canvas_to_image_coords(self, event_x: int, event_y: int) -> tuple[float, float]:
        """캔버스 좌표를 원본 이미지 픽셀 좌표로 변환"""
        assert self.orig_image is not None
        scale = self.total_scale
        px = (event_x - self.img_offset_x) / scale
        py = (event_y - self.img_offset_y) / scale

        img_h, img_w = self.orig_image.shape[:2]
        px = max(0.0, min(px, float(img_w - 1)))
        py = max(0.0, min(py, float(img_h - 1)))
        return px, py

    def on_mouse_down(self, event):
        """미업로드 시 업로드 실행, 업로드 후에는 꼭짓점 선택"""
        if self.orig_image is None:
            self.load_image()
            return

        scale = self.total_scale
        best_idx = None
        min_dist = 18.0

        for i, (px, py) in enumerate(self.points):
            dx = px * scale + self.img_offset_x
            dy = py * scale + self.img_offset_y
            dist = float(np.hypot(event.x - dx, event.y - dy))
            if dist < min_dist:
                min_dist = dist
                best_idx = i

        if best_idx is not None:
            self.selected_point_idx = best_idx
            self.redraw_canvas()

    def on_mouse_drag(self, event):
        """꼭짓점 드래그 이동 및 저장 버튼 활성화"""
        if self.selected_point_idx is not None and self.orig_image is not None:
            px, py = self._canvas_to_image_coords(event.x, event.y)
            if self.points[self.selected_point_idx] == [px, py]:
                return
            self.points[self.selected_point_idx] = [px, py]
            self._close_preview_window()
            self.transformed_image = None
            self.redraw_canvas()
            self.btn_save.config(state=tk.NORMAL)

    def on_mouse_up(self, _event):
        """드래그 종료"""
        self.is_panning = False
        if self.selected_point_idx is not None:
            self.selected_point_idx = None
            self.redraw_canvas()

    def reset_points(self):
        """꼭짓점 및 배율 초기화"""
        if self.orig_image is None:
            return
        self._close_preview_window()
        self.selected_point_idx = None
        self._set_default_points()
        self.transformed_image = None
        self.reset_zoom()
        self.btn_save.config(state=tk.NORMAL)

    def _compute_perspective_transform(self) -> bool:
        """4개 꼭짓점 기준 원근 변환 수행"""
        if self.orig_image is None or len(self.points) != 4:
            return False

        orig_img = self.orig_image
        pts = np.array(self.points, dtype=np.float32)

        # 드래그 핸들의 순서(TL, TR, BR, BL)를 유지하고 잘못된 사각형은 거부한다.
        rect = pts
        if not cv2.isContourConvex(rect) or abs(cv2.contourArea(rect)) < 1.0:
            return False
        if cv2.contourArea(rect, oriented=True) <= 0:
            return False

        tl, tr, br, bl = rect
        max_width = max(2, round(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl))) + 1)
        max_height = max(2, round(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl))) + 1)

        # 비정상적으로 큰 결과 이미지의 메모리 사용을 제한한다.
        if max_width >= 32767 or max_height >= 32767 or max_width * max_height > 80_000_000:
            return False

        dst = np.array([
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1]
        ], dtype=np.float32)

        try:
            matrix = cv2.getPerspectiveTransform(rect, dst)
            if not np.isfinite(matrix).all() or np.linalg.matrix_rank(matrix) < 3:
                return False
            self.transformed_image = cv2.warpPerspective(orig_img, matrix, (max_width, max_height))
        except (cv2.error, MemoryError, np.linalg.LinAlgError):
            return False
        return True

    def toggle_preview_window(self):
        """미리보기 창이 열려 있으면 닫고, 닫혀 있으면 변환 후 열기"""
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self._close_preview_window()
            return

        if self.transformed_image is None and not self._compute_perspective_transform():
            messagebox.showwarning("경고", "꼭짓점의 순서, 사각형 모양 또는 이미지 크기를 확인해주세요.")
            return
        self._show_preview_window()
        self.btn_save.config(state=tk.NORMAL)

    def _close_preview_window(self):
        if self.preview_win is not None and self.preview_win.winfo_exists():
            self.preview_win.destroy()
        self.preview_win = None

    def _show_preview_window(self):
        """최소 창 크기를 보장하는 미리보기 팝업 표시"""
        if self.transformed_image is None:
            return

        self._close_preview_window()
        result_img = self.transformed_image
        t = self.THEMES[self.theme_mode]

        preview_win = tk.Toplevel(self.root)
        self.preview_win = preview_win
        preview_win.title("변환 결과 미리보기")
        preview_win.configure(bg=t["canvas_bg"])
        preview_win.resizable(False, False)
        preview_win.protocol("WM_DELETE_WINDOW", self._close_preview_window)
        for key in ("<Escape>", "<space>", "<Return>"):
            preview_win.bind(key, lambda _e: self._close_preview_window())

        h, w = result_img.shape[:2]
        max_preview = 600
        scale = min(max_preview / w, max_preview / h, 1.0)
        pv_w, pv_h = max(1, int(w * scale)), max(1, int(h * scale))

        min_win_w, min_win_h = 300, 220
        win_w = max(pv_w + 48, min_win_w)
        win_h = max(pv_h + 95, min_win_h)

        x = (preview_win.winfo_screenwidth() - win_w) // 2
        y = (preview_win.winfo_screenheight() - win_h) // 2
        preview_win.geometry(f"{win_w}x{win_h}+{x}+{y}")

        resized = cv2.resize(result_img, (pv_w, pv_h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img_tk = ImageTk.PhotoImage(Image.fromarray(rgb))

        img_container = tk.Frame(preview_win, bg=t["canvas_bg"])
        img_container.pack(expand=True, fill=tk.BOTH, padx=20, pady=(16, 6))

        lbl_img = tk.Label(img_container, image=img_tk, bg=t["canvas_bg"])
        setattr(lbl_img, "image", img_tk)
        lbl_img.pack(expand=True)

        lbl_info = tk.Label(
            preview_win, text=f"결과 크기: {w} x {h} 픽셀",
            font=("맑은 고딕", 11, "bold"), bg=t["canvas_bg"], fg=t["text"]
        )
        lbl_info.pack(side=tk.BOTTOM, pady=(0, 14))

    def save_image(self):
        """변환된 이미지를 지정한 파일명과 형식으로 저장"""
        if self.transformed_image is None:
            if not self._compute_perspective_transform():
                messagebox.showwarning("경고", "이미지 변환에 실패했습니다. 4개의 꼭짓점을 확인해주세요.")
                return

        assert self.transformed_image is not None
        filename = self.entry_filename.get().strip()
        if not filename:
            messagebox.showwarning("경고", "파일명을 입력해주세요.")
            return

        ext = self.format_combobox.get()
        if ext not in ("png", "jpg", "jpeg", "webp"):
            messagebox.showwarning("경고", "저장할 이미지 형식을 선택해주세요.")
            return

        save_path = filedialog.asksaveasfilename(
            defaultextension=f".{ext}",
            initialfile=f"{filename}.{ext}",
            filetypes=[(f"{ext.upper()} 파일", f"*.{ext}"), ("모든 파일", "*.*")]
        )
        if not save_path:
            return

        actual_ext = os.path.splitext(save_path)[1].lower().lstrip(".")
        if actual_ext != ext and {actual_ext, ext} != {"jpg", "jpeg"}:
            messagebox.showwarning("경고", "파일 확장자와 선택한 저장 형식을 일치시켜주세요.")
            return

        try:
            success, encoded_image = cv2.imencode(f".{ext}", self.transformed_image)
            if success:
                with open(save_path, mode="wb") as f:
                    f.write(encoded_image)
                messagebox.showinfo("성공", f"성공적으로 저장되었습니다:\n{save_path}")
            else:
                messagebox.showerror("에러", "이미지 인코딩에 실패했습니다.")
        except Exception as e:
            messagebox.showerror("에러", f"저장 중 오류가 발생했습니다:\n{e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = PerspectiveTransformApp(root)
    root.mainloop()
