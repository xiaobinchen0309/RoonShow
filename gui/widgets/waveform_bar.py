# gui/widgets/waveform_bar.py
import math
import random
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget


class WaveformProgressBar(QWidget):
    """Roon 风格细密对称垂直柱状波形进度条（支持点击、拖动跳转与红线游标）"""

    scrub_changed = pyqtSignal(int)    # 拖动/点击时实时预览秒数
    seek_committed = pyqtSignal(int)   # 点击或松手确认跳转秒数

    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 0.0
        self._current_sec = 0
        self._total_sec = 0
        self._bars = self._build_waveform_bars("default")
        self._active_color = QColor("#6E7CE8")
        self._active_hover_color = QColor("#5663C8")
        self._inactive_color = QColor("#C8CDD6")
        self._cursor_color = QColor("#E04856")
        self._hovered = False
        self._dragging = False

        self.setMinimumHeight(24)
        self.setMaximumHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    @property
    def is_dragging(self) -> bool:
        return self._dragging

    @staticmethod
    def _build_waveform_bars(seed_key: str, count: int = 220):
        """按曲目标识生成细密且富有起伏的波形柱高度序列"""
        rng = random.Random(seed_key)
        bars = []
        prev = 0.42
        momentum = 0.0
        for i in range(count):
            t = i / max(1, count - 1)
            phrase = 0.72 + 0.28 * math.sin(t * math.pi * 5.0)
            micro = 0.85 + 0.15 * math.sin(t * math.pi * 29.0)
            target = rng.uniform(0.12, 1.0)
            momentum = 0.45 * momentum + 0.55 * (target - prev)
            prev = max(0.08, min(1.0, prev + momentum * 0.75))
            val = max(0.10, min(1.0, prev * phrase * micro))
            bars.append(val)
        return bars

    def set_track_seed(self, seed_key: str):
        """切换曲目时更新波形图样"""
        self._bars = self._build_waveform_bars(seed_key or "default")
        self.update()

    def set_progress(self, current_sec: int, total_sec: int):
        """非拖动状态下更新当前播放进度比例"""
        self._current_sec = max(0, int(current_sec))
        self._total_sec = max(0, int(total_sec))
        if not self._dragging:
            if self._total_sec > 0:
                self._progress = max(0.0, min(1.0, self._current_sec / self._total_sec))
            else:
                self._progress = 0.0
        self.update()

    def reset_to_zero(self):
        """强制将进度比例与游标位置归零并立即重绘"""
        self._current_sec = 0
        self._progress = 0.0
        self.update()

    def _ratio_to_sec(self, x_pos: float):
        if self._total_sec <= 0 or self.width() <= 0:
            return None, None
        ratio = max(0.0, min(1.0, x_pos / self.width()))
        target_sec = int(round(ratio * self._total_sec))
        target_sec = max(0, min(self._total_sec, target_sec))
        return ratio, target_sec

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            ratio, target_sec = self._ratio_to_sec(event.position().x())
            if ratio is not None:
                self._dragging = True
                self._progress = ratio
                self.update()
                self.scrub_changed.emit(target_sec)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            ratio, target_sec = self._ratio_to_sec(event.position().x())
            if ratio is not None:
                self._progress = ratio
                self.update()
                self.scrub_changed.emit(target_sec)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            ratio, target_sec = self._ratio_to_sec(event.position().x())
            self._dragging = False
            if ratio is not None:
                self._progress = ratio
                self.update()
                self.seek_committed.emit(target_sec)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0 or not self._bars:
            return

        mid_y = h / 2.0
        max_half_h = max(3.0, (h - 5.0) / 2.0)

        # 按控件宽度自适应条数，确保线条细密且间距均匀
        desired_bars = max(140, min(len(self._bars), max(1, w // 3)))
        step_x = w / desired_bars
        line_w = max(1.0, min(1.35, step_x * 0.42))
        progress_x = w * self._progress

        active_col = self._active_hover_color if (self._hovered or self._dragging) else self._active_color

        for idx in range(desired_bars):
            src_idx = min(len(self._bars) - 1, int(idx * len(self._bars) / desired_bars))
            amp = self._bars[src_idx]
            x_f = idx * step_x + step_x * 0.5
            half_h = max(1.5, amp * max_half_h)

            pen = QPen(active_col if x_f <= progress_x else self._inactive_color)
            pen.setWidthF(line_w)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)

            x_int = int(round(x_f))
            y1_int = int(round(mid_y - half_h))
            y2_int = int(round(mid_y + half_h))
            painter.drawLine(x_int, y1_int, x_int, y2_int)

        if self._total_sec > 0 or self._progress > 0.0:
            cursor_x = int(round(max(1.0, min(w - 2.0, progress_x))))
            cursor_pen = QPen(self._cursor_color)
            cursor_pen.setWidthF(1.4)
            cursor_pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(cursor_pen)
            painter.drawLine(cursor_x, 2, cursor_x, h - 2)