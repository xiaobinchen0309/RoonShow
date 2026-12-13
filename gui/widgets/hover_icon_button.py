# gui/widgets/hover_icon_button.py
import time
from pathlib import Path
from PyQt6.QtCore import QSize, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QPushButton

from utils.image_helpers import load_trimmed_pixmap


class HoverIconButton(QPushButton):
    """支持鼠标悬停高亮及短按/长按区分的图标按钮"""

    short_clicked = pyqtSignal()
    long_pressed = pyqtSignal()

    def __init__(self, icon_size: int = 28, long_press_sec: float = 0.55, parent=None):
        super().__init__(parent)
        self._icon_size = icon_size
        self._long_press_sec = float(long_press_sec)
        self._normal_icon = QIcon()
        self._hover_icon = QIcon()
        self._is_hovered = False
        self._press_mono = None
        self._long_fired = False

        # 长按定时器：超过阈值时提前触发 long_pressed，松手时不再重复触发 short_clicked
        self._long_timer = QTimer(self)
        self._long_timer.setSingleShot(True)
        self._long_timer.timeout.connect(self._on_long_timeout)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setFixedSize(icon_size + 10, icon_size + 10)
        self.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: transparent;
            }
            QPushButton:pressed {
                background-color: transparent;
            }
        """)

    def set_icon_from_path(self, img_path: Path, fallback_text: str = ""):
        """从本地图标路径加载常态与悬停态图标，失败时退回文本"""
        if img_path and img_path.exists():
            try:
                normal_pix = load_trimmed_pixmap(img_path, self._icon_size, darken=False)
                hover_pix = load_trimmed_pixmap(img_path, self._icon_size, darken=True)
                if not normal_pix.isNull():
                    self._normal_icon = QIcon(normal_pix)
                    self._hover_icon = QIcon(hover_pix if not hover_pix.isNull() else normal_pix)
                    self.setText("")
                    self.setIcon(self._hover_icon if self._is_hovered else self._normal_icon)
                    return
            except Exception as e:
                print(f"[Icon Load Error] {img_path}: {e}")

        self._normal_icon = QIcon()
        self._hover_icon = QIcon()
        self.setIcon(QIcon())
        self.setText(fallback_text)

    def _on_long_timeout(self):
        """达到长按时长阈值时触发长按信号"""
        if self._press_mono is not None and not self._long_fired:
            self._long_fired = True
            self.long_pressed.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_mono = time.monotonic()
            self._long_fired = False
            self._long_timer.start(int(self._long_press_sec * 1000))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press_mono is not None:
            self._long_timer.stop()
            elapsed = time.monotonic() - self._press_mono
            was_long = self._long_fired or (elapsed >= self._long_press_sec)
            self._press_mono = None
            self._long_fired = False
            if not was_long and self.rect().contains(event.position().toPoint()):
                self.short_clicked.emit()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._is_hovered = True
        if not self._hover_icon.isNull():
            self.setIcon(self._hover_icon)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        if not self._normal_icon.isNull():
            self.setIcon(self._normal_icon)
        super().leaveEvent(event)