import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import cv2
import numpy as np
from PIL import Image, ImageTk


class PerspectiveTransformApp:
    """마우스 드래그를 통해 이미지의 원근 변환(Perspective Transform)을 수행하는 GUI 앱"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("이미지 원근 변환")

        # 메인 창 크기 설정 및 화면 중앙 배치
        win_w, win_h = 1100, 850
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - win_w) // 2
        y = (screen_height - win_h) // 2
        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")
        self.root.configure(bg="#EAF4FC")

        # 상태 및 이미지 관련 변수 초기화
        self.file_path = ""
        self.orig_image = None         # 원본 이미지 (OpenCV BGR 배열)
        self.display_image = None      # 캔버스 표시용 리사이즈 이미지 (PIL)
        self.tk_image = None           # Tkinter 참조 유지용 이미지 객체
        self.transformed_image = None  # 원근 변환이 완료된 결과 이미지

        # 캔버스 좌표 변환용 스케일 및 여백 오프셋
        self.img_scale = 1.0
        self.img_offset_x = 0
        self.img_offset_y = 0

        # 원본 이미지 기준 4개의 꼭짓점 좌표 [[x, y], ...] 및 현재 선택된 점 인덱스
        self.points = []
        self.selected_point_idx = None

        self._create_widgets()

    def _create_widgets(self):
        """UI 위젯(상단 버튼, 중앙 캔버스, 하단 저장 설정) 생성 및 배치"""
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", font=("맑은 고딕", 11))

        btn_font = ("맑은 고딕", 11, "bold")
        label_font = ("맑은 고딕", 11, "bold")

        # 1. 상단 제어 버튼 영역
        top_frame = tk.Frame(self.root, bg="#EAF4FC", pady=15, padx=15)
        top_frame.pack(side=tk.TOP, fill=tk.X)

        self.btn_load = tk.Button(
            top_frame, text="업로드", command=self.load_image,
            font=btn_font, bg="#0A58CA", fg="white", padx=15, pady=8, relief=tk.FLAT, cursor="hand2"
        )
        self.btn_load.pack(side=tk.LEFT, padx=8)

        self.btn_reset = tk.Button(
            top_frame, text="초기화", command=self.reset_points,
            font=btn_font, bg="#FFFFFF", fg="#0A58CA", padx=15, pady=8, relief=tk.SOLID, bd=1,
            state=tk.DISABLED, cursor="hand2"
        )
        self.btn_reset.pack(side=tk.LEFT, padx=8)

        self.btn_transform = tk.Button(
            top_frame, text="미리보기", command=self.preview_transformation,
            font=btn_font, bg="#0A58CA", fg="white", padx=15, pady=8, relief=tk.FLAT,
            state=tk.DISABLED, cursor="hand2"
        )
        self.btn_transform.pack(side=tk.LEFT, padx=8)

        # 2. 중앙 이미지 편집 캔버스 영역
        canvas_frame = tk.Frame(self.root, bg="#FFFFFF", bd=2, relief=tk.GROOVE)
        canvas_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=15, pady=5)

        self.canvas = tk.Canvas(canvas_frame, bg="#F8FBFF", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 마우스 드래그 및 창 크기 변경 이벤트 바인딩
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)
        self.canvas.bind("<Configure>", lambda e: self.redraw_canvas())

        # 3. 하단 파일명/형식 설정 및 저장 버튼 영역
        bottom_frame = tk.Frame(self.root, bg="#EAF4FC", pady=15, padx=15)
        bottom_frame.pack(side=tk.BOTTOM, fill=tk.X)

        tk.Label(bottom_frame, text="파일명:", font=label_font, bg="#EAF4FC", fg="#333333").pack(side=tk.LEFT, padx=5)
        self.entry_filename = tk.Entry(bottom_frame, font=("맑은 고딕", 11), width=45, relief=tk.SOLID, bd=1)
        self.entry_filename.pack(side=tk.LEFT, padx=5)

        tk.Label(bottom_frame, text="형식:", font=label_font, bg="#EAF4FC", fg="#333333").pack(side=tk.LEFT, padx=10)
        self.format_combobox = ttk.Combobox(
            bottom_frame, values=["png", "jpg", "jpeg", "webp"], width=8, state="readonly"
        )
        self.format_combobox.set("")
        self.format_combobox.pack(side=tk.LEFT, padx=5)

        self.btn_save = tk.Button(
            bottom_frame, text="저장하기", command=self.save_image,
            font=btn_font, bg="#198754", fg="#FFFFFF", padx=15, pady=8, relief=tk.FLAT,
            state=tk.DISABLED, cursor="hand2"
        )
        self.btn_save.pack(side=tk.RIGHT, padx=5)

    def load_image(self):
        """로컬 디스크에서 이미지를 불러오고 초기 꼭짓점 및 UI 상태를 설정"""
        filetypes = [("이미지 파일", "*.png *.jpg *.jpeg *.webp *.bmp *.jfif"), ("모든 파일", "*.*")]
        path = filedialog.askopenfilename(title="이미지 선택", filetypes=filetypes)
        if not path:
            return

        # Windows 한글 경로 깨짐 방지를 위해 numpy 버퍼로 읽은 후 디코딩
        img_array = np.fromfile(path, dtype=np.uint8)
        loaded_img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
        if loaded_img is None:
            messagebox.showerror("에러", "이미지를 불러올 수 없습니다.")
            return

        self.file_path = path
        self.orig_image = loaded_img
        self.transformed_image = None

        # 기본 저장 파일명 및 확장자 자동 입력
        base_name, ext = os.path.splitext(os.path.basename(path))
        clean_ext = ext.lstrip(".").lower()

        self.entry_filename.delete(0, tk.END)
        self.entry_filename.insert(0, f"{base_name}_transformed")
        self.format_combobox.set(clean_ext if clean_ext in ["png", "jpg", "jpeg", "webp"] else "png")

        # 초기 꼭짓점 설정 및 버튼 활성화 제어 (저장 버튼은 점 이동/미리보기 전까지 비활성화)
        self._set_default_points()
        self.btn_reset.config(state=tk.NORMAL)
        self.btn_transform.config(state=tk.NORMAL)
        self.btn_save.config(state=tk.DISABLED)

        self.redraw_canvas()

    def _set_default_points(self):
        """이미지 상하좌우 10% 안쪽 지점을 기본 4개 꼭짓점으로 설정"""
        h, w = self.orig_image.shape[:2]
        margin_w, margin_h = w * 0.1, h * 0.1
        self.points = [
            [margin_w, margin_h],          # 좌상단
            [w - margin_w, margin_h],      # 우상단
            [w - margin_w, h - margin_h],  # 우하단
            [margin_w, h - margin_h],      # 좌하단
        ]

    def redraw_canvas(self):
        """현재 캔버스 크기에 맞춰 이미지 비율을 조정하고 꼭짓점과 연결선을 다시 그림"""
        if self.orig_image is None:
            return

        canvas_w = self.canvas.winfo_width()
        canvas_h = self.canvas.winfo_height()
        if canvas_w < 10 or canvas_h < 10:
            return

        img_h, img_w = self.orig_image.shape[:2]

        # 비율을 유지하며 캔버스 중앙에 맞추기 위한 스케일 및 여백 계산
        self.img_scale = min(canvas_w / img_w, canvas_h / img_h)
        disp_w = int(img_w * self.img_scale)
        disp_h = int(img_h * self.img_scale)
        self.img_offset_x = (canvas_w - disp_w) // 2
        self.img_offset_y = (canvas_h - disp_h) // 2

        # OpenCV(BGR) -> PIL(RGB) -> Tkinter 이미지 변환
        resized = cv2.resize(self.orig_image, (disp_w, disp_h))
        rgb_img = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        self.display_image = Image.fromarray(rgb_img)
        self.tk_image = ImageTk.PhotoImage(self.display_image)

        self.canvas.delete("all")
        self.canvas.create_image(self.img_offset_x, self.img_offset_y, anchor=tk.NW, image=self.tk_image)

        # 원본 좌표를 캔버스 화면 좌표로 변환
        disp_points = [
            (int(px * self.img_scale + self.img_offset_x), int(py * self.img_scale + self.img_offset_y))
            for px, py in self.points
        ]

        # 네 꼭짓점을 잇는 사각형 외곽선 그리기
        for i in range(4):
            p1, p2 = disp_points[i], disp_points[(i + 1) % 4]
            self.canvas.create_line(p1[0], p1[1], p2[0], p2[1], fill="#0A58CA", width=3)

        # 드래그 가능한 꼭짓점 원형 핸들 그리기
        for i, (dx, dy) in enumerate(disp_points):
            r = 8
            fill_color = "#FF6B6B" if self.selected_point_idx == i else "#0A58CA"
            self.canvas.create_oval(dx - r, dy - r, dx + r, dy + r, fill=fill_color, outline="white", width=2)

    def _canvas_to_image_coords(self, event_x: int, event_y: int) -> tuple[float, float]:
        """캔버스 마우스 좌표를 원본 이미지 픽셀 좌표로 역변환 (이미지 경계 내로 제한)"""
        px = (event_x - self.img_offset_x) / self.img_scale
        py = (event_y - self.img_offset_y) / self.img_scale

        img_h, img_w = self.orig_image.shape[:2]
        px = max(0.0, min(px, float(img_w)))
        py = max(0.0, min(py, float(img_h)))
        return px, py

    def on_mouse_down(self, event):
        """마우스 클릭 위치 반경(22px) 내에 있는 꼭짓점 선택"""
        if self.orig_image is None:
            return

        for i, (px, py) in enumerate(self.points):
            dx = px * self.img_scale + self.img_offset_x
            dy = py * self.img_scale + self.img_offset_y
            if abs(event.x - dx) < 22 and abs(event.y - dy) < 22:
                self.selected_point_idx = i
                break

    def on_mouse_drag(self, event):
        """선택된 꼭짓점을 마우스 위치로 이동하고 저장 버튼 활성화"""
        if self.selected_point_idx is not None:
            px, py = self._canvas_to_image_coords(event.x, event.y)
            self.points[self.selected_point_idx] = [px, py]
            self.transformed_image = None  # 좌표가 변경되었으므로 기존 변환 결과 무효화
            self.redraw_canvas()
            self.btn_save.config(state=tk.NORMAL)

    def on_mouse_up(self, event):
        """마우스 버튼을 떼면 선택 상태 해제"""
        self.selected_point_idx = None
        if self.orig_image is not None:
            self.redraw_canvas()

    def reset_points(self):
        """꼭짓점 위치를 초기 상태로 되돌리고 저장 버튼 비활성화"""
        if self.orig_image is None:
            return
        self._set_default_points()
        self.transformed_image = None
        self.redraw_canvas()
        self.btn_save.config(state=tk.DISABLED)

    def _compute_perspective_transform(self) -> bool:
        """현재 4개 꼭짓점을 기준으로 원근 변환 행렬을 계산하여 self.transformed_image에 저장"""
        if self.orig_image is None or len(self.points) != 4:
            return False

        pts = np.array(self.points, dtype=np.float32)

        # 꼭짓점 순서 자동 정렬: [좌상(tl), 우상(tr), 우하(br), 좌하(bl)]
        rect = np.zeros((4, 2), dtype=np.float32)
        s = pts.sum(axis=1)
        rect[0] = pts[np.argmin(s)]  # x + y 최소 -> 좌상단
        rect[2] = pts[np.argmax(s)]  # x + y 최대 -> 우하단

        diff = np.diff(pts, axis=1)
        rect[1] = pts[np.argmin(diff)]  # y - x 최소 -> 우상단
        rect[3] = pts[np.argmax(diff)]  # y - x 최대 -> 좌하단

        tl, tr, br, bl = rect

        # 변환 후 직사각형의 가로/세로 최대 길이 산출
        width_bottom = np.hypot(br[0] - bl[0], br[1] - bl[1])
        width_top = np.hypot(tr[0] - tl[0], tr[1] - tl[1])
        max_width = max(int(width_bottom), int(width_top), 1)

        height_right = np.hypot(tr[0] - br[0], tr[1] - br[1])
        height_left = np.hypot(tl[0] - bl[0], tl[1] - bl[1])
        max_height = max(int(height_right), int(height_left), 1)

        # 목표 직사각형 좌표 및 원근 변환 수행
        dst = np.array([
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1]
        ], dtype=np.float32)

        matrix = cv2.getPerspectiveTransform(rect, dst)
        self.transformed_image = cv2.warpPerspective(self.orig_image, matrix, (max_width, max_height))
        return True

    def preview_transformation(self):
        """원근 변환을 수행하고 결과 미리보기 팝업 창을 표시"""
        if not self._compute_perspective_transform():
            return

        self._show_preview_window()
        self.btn_save.config(state=tk.NORMAL)

    def _show_preview_window(self):
        """변환된 이미지를 화면 중앙의 고정 크기 팝업 창으로 출력"""
        preview_win = tk.Toplevel(self.root)
        preview_win.title("변환 결과 미리보기")
        preview_win.configure(bg="#FFFFFF")
        preview_win.resizable(False, False)

        h, w = self.transformed_image.shape[:2]
        max_preview = 600
        scale = min(max_preview / w, max_preview / h, 1.0)
        pv_w, pv_h = int(w * scale), int(h * scale)

        # 미리보기 창 화면 중앙 배치
        win_w, win_h = pv_w + 40, pv_h + 90
        x = (preview_win.winfo_screenwidth() - win_w) // 2
        y = (preview_win.winfo_screenheight() - win_h) // 2
        preview_win.geometry(f"{win_w}x{win_h}+{x}+{y}")

        resized = cv2.resize(self.transformed_image, (pv_w, pv_h))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img_tk = ImageTk.PhotoImage(Image.fromarray(rgb))

        lbl_img = tk.Label(preview_win, image=img_tk, bg="#FFFFFF")
        lbl_img.image = img_tk  # 가비지 컬렉션 방지
        lbl_img.pack(padx=20, pady=20)

        lbl_info = tk.Label(
            preview_win, text=f"결과 크기: {w} x {h} 픽셀",
            font=("맑은 고딕", 12, "bold"), bg="#FFFFFF", fg="#333333"
        )
        lbl_info.pack(pady=(0, 10))

    def save_image(self):
        """미리보기 실행 여부와 관계없이 현재 좌표 기준으로 변환 후 지정된 형식으로 저장"""
        if self.transformed_image is None:
            if not self._compute_perspective_transform():
                messagebox.showwarning("경고", "이미지 변환에 실패했습니다. 4개의 꼭짓점을 확인해주세요.")
                return

        filename = self.entry_filename.get().strip()
        if not filename:
            messagebox.showwarning("경고", "파일명을 입력해주세요.")
            return

        ext = self.format_combobox.get()
        if not ext:
            messagebox.showwarning("경고", "저장할 이미지 형식을 선택해주세요.")
            return

        save_path = filedialog.asksaveasfilename(
            defaultextension=f".{ext}",
            initialfile=f"{filename}.{ext}",
            filetypes=[(f"{ext.upper()} 파일", f"*.{ext}"), ("모든 파일", "*.*")]
        )
        if not save_path:
            return

        try:
            # 한글 경로 저장을 위해 메모리 버퍼 인코딩 후 파일 쓰기 수행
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