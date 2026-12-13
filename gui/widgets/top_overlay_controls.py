# gui/widgets/top_overlay_controls.py
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QWidget


class _PaintedToolButton(QPushButton):
    """自绘矢量图标按钮：支持 close / lyrics / cover 三种图标与选中高亮状态"""

    def __init__(self, icon_kind: str, size: int = 38, parent=None):
        super().__init__(parent)
        self.icon_kind = icon_kind
        self._active = False
        self._hovered = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none;")

    def set_active(self, active: bool):
        self._active = bool(active)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        if self.icon_kind != "close":
            if self._active:
                painter.setBrush(QBrush(QColor(255, 255, 255, 38)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(rect, 7, 7)
            elif self._hovered:
                painter.setBrush(QBrush(QColor(255, 255, 255, 20)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(rect, 7, 7)
        elif self._hovered:
            painter.setBrush(QBrush(QColor(255, 255, 255, 24)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 8, 8)

        stroke_color = QColor("#FFFFFF") if (self._active or self._hovered or self.icon_kind == "close") else QColor(255, 255, 255, 185)
        pen = QPen(stroke_color)
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        cx = self.width() / 2.0
        cy = self.height() / 2.0

        if self.icon_kind == "close":
            d = 7.0
            painter.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            painter.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))

        elif self.icon_kind == "lyrics":
            # 倾斜麦克风图标
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(42.0)
            painter.drawRoundedRect(QRectF(-3.2, -8.5, 6.4, 10.5), 3.2, 3.2)
            painter.drawLine(QPointF(0.0, 2.0), QPointF(0.0, 8.5))
            painter.drawLine(QPointF(-3.0, 8.5), QPointF(3.0, 8.5))
            painter.restore()

        elif self.icon_kind == "cover":
            # 方框内嵌黑胶唱片图标
            painter.drawRoundedRect(QRectF(cx - 8.5, cy - 8.5, 17.0, 17.0), 2.5, 2.5)
            painter.drawEllipse(QRectF(cx - 5.2, cy - 5.2, 10.4, 10.4))
            painter.setBrush(QBrush(stroke_color))
            painter.drawEllipse(QRectF(cx - 1.3, cy - 1.3, 2.6, 2.6))

        painter.end()


class NowPlayingTopBar(QWidget):
    """大屏播放页顶部浮动栏：左上角关闭(X) + 右上角歌词/封面切换胶囊"""

    close_requested = pyqtSignal()
    mode_selected = pyqtSignal(int)  # 0 = 封面视图, 1 = 歌词视图

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(56)
        self.setStyleSheet("background: transparent;")

        row = QHBoxLayout(self)
        row.setContentsMargins(20, 12, 22, 4)
        row.setSpacing(0)

        self.close_btn = _PaintedToolButton("close", size=38, parent=self)
        self.close_btn.clicked.connect(self.close_requested.emit)
        row.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        row.addStretch()

        # 右上角双按钮胶囊容器
        capsule = QFrame(self)
        capsule.setObjectName("ViewSwitchCapsule")
        capsule.setStyleSheet("""
            QFrame#ViewSwitchCapsule {
                background-color: rgba(18, 18, 22, 0.62);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 9px;
            }
        """)
        cap_row = QHBoxLayout(capsule)
        cap_row.setContentsMargins(3, 3, 3, 3)
        cap_row.setSpacing(4)

        self.lyrics_btn = _PaintedToolButton("lyrics", size=34, parent=capsule)
        self.lyrics_btn.clicked.connect(lambda: self.mode_selected.emit(1))

        divider = QFrame(capsule)
        divider.setFixedSize(1, 20)
        divider.setStyleSheet("background-color: rgba(255, 255, 255, 0.16); border: none;")

        self.cover_btn = _PaintedToolButton("cover", size=34, parent=capsule)
        self.cover_btn.clicked.connect(lambda: self.mode_selected.emit(0))

        cap_row.addWidget(self.lyrics_btn)
        cap_row.addWidget(divider)
        cap_row.addWidget(self.cover_btn)
        row.addWidget(capsule, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.set_active_mode(0)

    def set_active_mode(self, mode_index: int):
        """同步胶囊按钮选中高亮状态：0=封面, 1=歌词"""
        self.cover_btn.set_active(mode_index == 0)
        self.lyrics_btn.set_active(mode_index == 1)