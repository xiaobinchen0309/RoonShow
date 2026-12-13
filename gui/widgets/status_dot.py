# gui/widgets/status_dot.py
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget


class PlaybackStatusDot(QWidget):
    """播放状态指示小圆点：播放时亮绿/青绿，暂停或停止时为浅灰"""

    def __init__(self, diameter: int = 8, playing_color: str = "#47C9B0", idle_color: str = "#C5C9D1", parent=None):
        super().__init__(parent)
        self._diameter = max(4, int(diameter))
        self._playing_color = QColor(playing_color)
        self._idle_color = QColor(idle_color)
        self._is_playing = False

        box_size = self._diameter + 8
        self.setFixedSize(box_size, box_size)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setToolTip("暂停 / 未播放")

    def set_playing(self, playing: bool):
        """切换播放与暂停/空闲状态颜色"""
        self._is_playing = bool(playing)
        self.setToolTip("正在播放" if self._is_playing else "暂停 / 未播放")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        color = self._playing_color if self._is_playing else self._idle_color
        painter.setBrush(QBrush(color))
        painter.setPen(QPen(Qt.PenStyle.NoPen))

        offset = (min(self.width(), self.height()) - self._diameter) / 2.0
        rect = QRectF(offset, offset, float(self._diameter), float(self._diameter))
        painter.drawEllipse(rect)
        painter.end()