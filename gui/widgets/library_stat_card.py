# gui/widgets/library_stat_card.py
from typing import Any, Optional

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


def _draw_stat_icon(icon_type: str, size: int = 44) -> QPixmap:
    """绘制简洁细线条曲库统计图标（艺术家/专辑/曲目/作曲家）"""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor("#1D1D1F"))
    pen.setWidthF(1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if icon_type == "artists":
        painter.drawEllipse(QRectF(6.0, 6.0, 14.0, 14.0))
        painter.drawArc(QRectF(2, 22.5, 21.0, 18.0), -180 * 16, -120 * 16)
        painter.drawLine(QLineF(27, 7.0, 27, 31.0).toLine())
        painter.drawEllipse(QRectF(19, 25, 8.0, 8.0))
    elif icon_type == "albums":
        painter.drawEllipse(QRectF(4.0, 4.0, 36.0, 36.0))
        painter.drawEllipse(QRectF(18.5, 18.5, 7.0, 7.0))
        painter.drawArc(QRectF(9.5, 9.5, 25.0, 25.0), 125 * 16, 70 * 16)
        painter.drawArc(QRectF(9.5, 9.5, 25.0, 25.0), -55 * 16, 70 * 16)
    elif icon_type == "tracks":
        painter.drawRect(QRectF(13.0, 7.0, 22.0, 6.0))
        painter.drawLine(QLineF(13.0, 13.0, 13.0, 33.5).toLine())
        painter.drawLine(QLineF(35.0, 13.0, 35.0, 30.5).toLine())
        painter.drawEllipse(QRectF(5.5, 29.5, 9.0, 8.0))
        painter.drawEllipse(QRectF(27.5, 26.5, 9.0, 8.0))
    elif icon_type == "composers":
        painter.drawRect(QRectF(9.5, 7.0, 3.8, 30.0))
        painter.drawLine(QLineF(17.2, 7.0, 17.2, 37.0).toLine())

        clef_path = QPainterPath(QPointF(22.0, 11.0))
        clef_path.cubicTo(QPointF(26.0, 7.0), QPointF(33.0, 9.5), QPointF(33.0, 15.0))
        clef_path.cubicTo(QPointF(33.0, 19.5), QPointF(28.0, 21.0), QPointF(24.0, 18.5))
        clef_path.lineTo(QPointF(19.5, 22.0))
        clef_path.lineTo(QPointF(24.0, 25.5))
        clef_path.cubicTo(QPointF(28.0, 23.0), QPointF(33.0, 24.5), QPointF(33.0, 29.0))
        clef_path.cubicTo(QPointF(33.0, 34.5), QPointF(26.0, 37.0), QPointF(22.0, 33.0))
        painter.drawPath(clef_path)

    painter.end()
    return pix


class StatSummaryCard(QFrame):
    """顶部曲库统计卡片（图标 + 数字 + 分类名称）"""

    clicked = pyqtSignal(str)

    def __init__(self, key: str, label_text: str, icon_type: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.key = key
        self.setObjectName("StatSummaryCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(94)

        self.setStyleSheet("""
            QFrame#StatSummaryCard {
                background-color: #F4F5F8;
                border: 1px solid #ECEEF2;
                border-radius: 8px;
            }
            QFrame#StatSummaryCard:hover {
                background-color: #ECEEF4;
                border: 1px solid #D8DCE6;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(14)

        icon_label = QLabel(self)
        icon_label.setFixedSize(44, 44)
        icon_label.setPixmap(_draw_stat_icon(icon_type, 44))
        icon_label.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(icon_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        text_col.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.value_label = QLabel("--", self)
        self.value_label.setFont(QFont("Microsoft YaHei", 17, QFont.Weight.Normal))
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.value_label.setStyleSheet("color: #1D1D1F; background: transparent; border: none;")

        self.title_label = QLabel(label_text, self)
        self.title_label.setFont(QFont("Microsoft YaHei", 10))
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.title_label.setStyleSheet("color: #6E6E73; background: transparent; border: none;")

        text_col.addWidget(self.value_label)
        text_col.addWidget(self.title_label)
        layout.addLayout(text_col)
        layout.addStretch()

    def set_count(self, value: Any):
        self.value_label.setText(str(value))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)
        super().mousePressEvent(event)