# gui/widgets/equalizer_label.py
import random
from PyQt6.QtCore import QRectF, QTimer, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPixmap
from PyQt6.QtWidgets import QLabel, QSizePolicy


class AudioEqualizerLabel(QLabel):
    """基于 QPixmap 刷新的音频频谱指示器（垂直居中对齐，无右侧圆点）"""

    def __init__(self, parent=None, bar_count: int = 4, bar_width: int = 3, spacing: int = 2):
        super().__init__(parent)
        self.bar_count = bar_count
        self.bar_width = bar_width
        self.spacing = spacing
        self.is_playing = False
        self.idle_bars = [0.28] * bar_count
        self.bars = list(self.idle_bars)

        self.pix_w = bar_count * (bar_width + spacing) - spacing
        self.pix_h = 18
        self.setFixedSize(self.pix_w, self.pix_h)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("background-color: transparent; border: none;")

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._on_tick)
        self.anim_timer.setInterval(80)

        self._render_pixmap()

    def set_playing(self, playing: bool):
        """根据播放状态启动或停止频谱跳动动画"""
        self.is_playing = bool(playing)
        if self.is_playing:
            self.bars = [random.uniform(0.30, 0.96) for _ in range(self.bar_count)]
            if not self.anim_timer.isActive():
                self.anim_timer.start()
        else:
            self.anim_timer.stop()
            self.bars = list(self.idle_bars)
        self._render_pixmap()

    def _on_tick(self):
        if self.is_playing:
            self.bars = [random.uniform(0.22, 0.98) for _ in range(self.bar_count)]
            self._render_pixmap()

    def _render_pixmap(self):
        pm = QPixmap(self.pix_w, self.pix_h)
        pm.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        color = QColor("#3875F6") if self.is_playing else QColor("#9AA0AB")
        painter.setBrush(QBrush(color))
        painter.setPen(Qt.PenStyle.NoPen)

        h = float(self.pix_h)
        for i, val in enumerate(self.bars):
            x = float(i * (self.bar_width + self.spacing))
            bar_h = max(3.0, float(val) * h)
            y = h - bar_h
            painter.drawRoundedRect(QRectF(x, y, float(self.bar_width), bar_h), 1.2, 1.2)

        painter.end()
        self.setPixmap(pm)