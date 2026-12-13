# gui/widgets/recent_item_tile.py
from typing import Any, Dict, Optional

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPixmap
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


def _make_default_disc_pixmap(size: int = 220) -> QPixmap:
    """生成默认黑胶占位封面"""
    pix = QPixmap(size, size)
    pix.fill(QColor("#E9ECF2"))

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margin = int(size * 0.08)
    disc_rect = pix.rect().adjusted(margin, margin, -margin, -margin)
    painter.setBrush(QColor("#2B2D33"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(disc_rect)

    ring_margin = int(size * 0.28)
    ring_rect = pix.rect().adjusted(ring_margin, ring_margin, -ring_margin, -ring_margin)
    painter.setBrush(QColor("#6E7380"))
    painter.drawEllipse(ring_rect)

    hole_r = max(4, int(size * 0.04))
    center = pix.rect().center()
    painter.setBrush(QColor("#F4F5F8"))
    painter.drawEllipse(center, hole_r, hole_r)

    painter.end()
    return pix


class RecentItemTile(QWidget):
    """最近活动单条卡片（方形封面 + 底部标题）"""

    clicked = pyqtSignal(dict)

    def __init__(
        self,
        item_data: Dict[str, Any],
        default_disc: QPixmap,
        cover_size: int = 180,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.item_data = item_data or {}
        self.default_disc = default_disc
        self._cover_size = max(136, int(cover_size))

        title_text = str(self.item_data.get("title") or "").strip()
        self._has_valid_item = bool(title_text or self.item_data.get("item_key"))

        self.setStyleSheet("background: transparent;")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, self._has_valid_item)
        if self._has_valid_item:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.cover_label = QLabel(self)
        self.cover_label.setFixedSize(self._cover_size, self._cover_size)
        self.cover_label.setStyleSheet("""
            QLabel {
                background-color: #E9ECF2;
                border-radius: 4px;
            }
        """)
        self.cover_label.setScaledContents(False)
        layout.addWidget(self.cover_label)

        self.caption_label = QLabel(title_text or "未命名条目", self)
        self.caption_label.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.DemiBold))
        self.caption_label.setStyleSheet("color: #FFFFFF; background: transparent;")
        self.caption_label.setWordWrap(False)
        self.caption_label.setFixedWidth(self._cover_size)
        layout.addWidget(self.caption_label)

        layout.activate()
        self.setFixedSize(layout.sizeHint())
        self._render_pixmap()

    def _render_pixmap(self):
        pix = self.item_data.get("pixmap")
        if not isinstance(pix, QPixmap) or pix.isNull():
            pix = self.default_disc
        scaled = pix.scaled(
            QSize(self._cover_size, self._cover_size),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        if scaled.width() > self._cover_size or scaled.height() > self._cover_size:
            x = max(0, (scaled.width() - self._cover_size) // 2)
            y = max(0, (scaled.height() - self._cover_size) // 2)
            scaled = scaled.copy(x, y, self._cover_size, self._cover_size)
        self.cover_label.setPixmap(scaled)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._has_valid_item:
            self.clicked.emit(self.item_data)
            event.accept()
            return
        event.ignore()