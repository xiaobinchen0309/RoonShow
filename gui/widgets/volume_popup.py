# gui/widgets/volume_popup.py
from pathlib import Path
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
    QSlider, QVBoxLayout
)

from utils.image_helpers import load_trimmed_pixmap


class VolumeSliderPopup(QDialog):
    """点击音量图标弹出的滑块 + 步进(- / +) + 静音开关控制框"""

    volume_changed = pyqtSignal(int)
    mute_toggled = pyqtSignal()

    def __init__(self, initial_vol: int, is_muted: bool, icon_high: Path, icon_low: Path, icon_mute: Path, parent=None):
        super().__init__(parent)
        self.icon_high = icon_high
        self.icon_low = icon_low
        self.icon_mute = icon_mute
        self._syncing_slider = False

        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(410, 92)

        card = QFrame(self)
        card.setObjectName("VolCard")
        card.setStyleSheet("""
            QFrame#VolCard {
                background-color: #FFFFFF;
                border: 1px solid #E5E5E7;
                border-radius: 10px;
            }
            QLabel {
                color: #555860;
                background-color: transparent;
                border: none;
            }
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.addWidget(card)

        vbox = QVBoxLayout(card)
        vbox.setContentsMargins(16, 12, 16, 10)
        vbox.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        self.mute_btn = QPushButton(card)
        self.mute_btn.setFixedSize(28, 28)
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.setToolTip("静音 / 取消静音")
        self.mute_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #F2F2F7;
            }
        """)
        self.mute_btn.clicked.connect(self.mute_toggled.emit)

        self.val_lbl = QLabel(str(initial_vol), card)
        self.val_lbl.setFont(QFont("Microsoft YaHei", 11))
        self.val_lbl.setFixedWidth(34)
        self.val_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.slider = QSlider(Qt.Orientation.Horizontal, card)
        self.slider.setRange(0, 100)
        self.slider.setValue(max(0, min(100, int(initial_vol))))
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 3px;
                background: #D8DCE3;
                border-radius: 1px;
            }
            QSlider::sub-page:horizontal {
                background: #6E7CE8;
                border-radius: 1px;
            }
            QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -6px 0;
                border-radius: 7px;
                background: #FFFFFF;
                border: 1px solid #C8CDD6;
            }
            QSlider::handle:horizontal:hover {
                border: 1px solid #6E7CE8;
            }
        """)
        self.slider.valueChanged.connect(self._on_slider_value_changed)

        step_btn_style = """
            QPushButton {
                background-color: #8E929B;
                color: #FFFFFF;
                border: none;
                border-radius: 12px;
                font-size: 15px;
                font-weight: bold;
                padding-bottom: 1px;
            }
            QPushButton:hover {
                background-color: #6E7CE8;
            }
            QPushButton:pressed {
                background-color: #5663C8;
            }
        """

        self.minus_btn = QPushButton("−", card)
        self.minus_btn.setFixedSize(24, 24)
        self.minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.minus_btn.setStyleSheet(step_btn_style)
        self.minus_btn.clicked.connect(lambda: self._step_by(-2))

        self.plus_btn = QPushButton("+", card)
        self.plus_btn.setFixedSize(24, 24)
        self.plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plus_btn.setStyleSheet(step_btn_style)
        self.plus_btn.clicked.connect(lambda: self._step_by(2))

        top_row.addWidget(self.mute_btn)
        top_row.addWidget(self.val_lbl)
        top_row.addWidget(self.slider, 1)
        top_row.addWidget(self.minus_btn)
        top_row.addWidget(self.plus_btn)
        vbox.addLayout(top_row)

        scale_row = QHBoxLayout()
        scale_row.setContentsMargins(72, 0, 66, 0)
        min_lbl = QLabel("0", card)
        min_lbl.setFont(QFont("Arial", 9))
        max_lbl = QLabel("100", card)
        max_lbl.setFont(QFont("Arial", 9))
        scale_row.addWidget(min_lbl)
        scale_row.addStretch()
        scale_row.addWidget(max_lbl)
        vbox.addLayout(scale_row)

        self.set_volume_display(initial_vol, is_muted)

    def set_volume_display(self, vol: int, is_muted: bool = False):
        """同步滑块位置、数值文本与静音/高低音量图标"""
        vol_c = max(0, min(100, int(vol)))
        self._syncing_slider = True
        self.slider.setValue(vol_c)
        self._syncing_slider = False
        self.val_lbl.setText(str(vol_c))

        if is_muted or vol_c <= 0:
            path = self.icon_mute if self.icon_mute.exists() else self.icon_high
            fb = "🔇"
        elif vol_c < 50:
            path = self.icon_low if self.icon_low.exists() else self.icon_high
            fb = "🔈"
        else:
            path = self.icon_high
            fb = "🔊"

        pix = load_trimmed_pixmap(path, 20, darken=False)
        if not pix.isNull():
            self.mute_btn.setText("")
            self.mute_btn.setIcon(QIcon(pix))
            self.mute_btn.setIconSize(QSize(20, 20))
        else:
            self.mute_btn.setIcon(QIcon())
            self.mute_btn.setText(fb)

    def _on_slider_value_changed(self, value: int):
        if self._syncing_slider:
            return
        self.val_lbl.setText(str(value))
        self.set_volume_display(value, is_muted=False)
        self.volume_changed.emit(value)

    def _step_by(self, delta: int):
        next_val = max(0, min(100, self.slider.value() + delta))
        self.set_volume_display(next_val, is_muted=False)
        self.volume_changed.emit(next_val)