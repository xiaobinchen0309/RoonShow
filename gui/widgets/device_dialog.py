# gui/widgets/device_dialog.py
from pathlib import Path
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget
)

from gui.widgets.equalizer_label import AudioEqualizerLabel


class DeviceRowFrame(QFrame):
    """可点击的单个设备卡片：图标 + 名称/状态 + 右侧音频频谱柱"""

    clicked = pyqtSignal(int)
    ROW_HEIGHT = 56

    def __init__(self, index: int, name: str, is_active: bool, state: str, vol, icon_path: Path, parent=None):
        super().__init__(parent)
        self._index = index
        self._is_active = is_active
        self._vol = vol
        self._pressed_inside = False
        self.setObjectName("DeviceRowFrame")
        self.setFixedHeight(self.ROW_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_row_style(hovered=False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 16, 6)
        layout.setSpacing(12)

        icon_lbl = QLabel(self)
        icon_lbl.setFixedSize(32, 32)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet("background-color: transparent; border: none;")
        if icon_path and icon_path.exists():
            pix = QPixmap(str(icon_path)).scaled(
                28, 28, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            icon_lbl.setPixmap(pix)
        else:
            icon_lbl.setText("🔊")
            icon_lbl.setFont(QFont("Arial", 15))
        layout.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        text_vbox = QVBoxLayout()
        text_vbox.setSpacing(2)
        text_vbox.setContentsMargins(0, 0, 0, 0)

        name_lbl = QLabel(name, self)
        name_lbl.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.Bold if is_active else QFont.Weight.Medium))
        name_lbl.setStyleSheet(
            ("color: #3875F6;" if is_active else "color: #1D1D1F;") + " background-color: transparent; border: none;"
        )

        # 设备音量不可读时显示 --，避免误导
        self._vol_text = f"音量: {vol}" if vol is not None else "音量: --"
        self._sub_lbl = QLabel(self)
        self._sub_lbl.setFont(QFont("Microsoft YaHei", 8))
        self._sub_lbl.setStyleSheet("color: #86868B; background-color: transparent; border: none;")

        text_vbox.addWidget(name_lbl)
        text_vbox.addWidget(self._sub_lbl)
        layout.addLayout(text_vbox, 1)

        self.eq = AudioEqualizerLabel(self, bar_count=4, bar_width=3, spacing=2)
        layout.addWidget(self.eq, 0, Qt.AlignmentFlag.AlignVCenter)

        self.set_playing_state(state == "playing")

        # 子控件穿透鼠标事件，确保整行点击稳定触发行选择
        for child in (icon_lbl, name_lbl, self._sub_lbl, self.eq):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_playing_state(self, playing: bool):
        """实时同步行内播放状态文本与频谱动画"""
        status_text = "正在播放" if playing else "已暂停"
        self._sub_lbl.setText(f"{self._vol_text} • {status_text}")
        self.eq.set_playing(playing)

    def _apply_row_style(self, hovered: bool):
        bg = "#F2F2F7" if hovered else "#F8F8FA"
        self.setStyleSheet(
            f"QFrame#DeviceRowFrame {{ background-color: {bg}; border-radius: 8px; border: none; }}"
        )

    def enterEvent(self, event):
        self._apply_row_style(hovered=True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._apply_row_style(hovered=False)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed_inside = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._pressed_inside:
            self._pressed_inside = False
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit(self._index)
                event.accept()
                return
        self._pressed_inside = False
        super().mouseReleaseEvent(event)


class RoonDeviceSelectorDialog(QDialog):
    """按设备数量动态调整高度的音频设备选择弹窗"""

    ITEM_STRIDE = 64  # 单行高度(56) + 行间距(8)
    device_chosen = pyqtSignal(tuple)

    def __init__(self, outputs, active_oid, icon_path: Path, max_popup_height: int = 340, parent=None):
        super().__init__(parent)
        self.selected_device = None
        self._outputs = list(outputs)
        self._rows = []
        self.setWindowTitle("选择音频输出设备")
        # 使用 Tool + FramelessWindowHint 避免 Popup 焦点抢占导致点击行被提前吞掉
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        main_frame = QFrame(self)
        main_frame.setObjectName("MainFrame")
        main_frame.setStyleSheet("""
            QFrame#MainFrame {
                background-color: #FFFFFF;
                border: 1px solid #E5E5E7;
                border-radius: 10px;
            }
        """)
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(4, 4, 4, 4)
        outer_layout.addWidget(main_frame)

        content_layout = QVBoxLayout(main_frame)
        content_layout.setContentsMargins(14, 12, 14, 12)
        content_layout.setSpacing(8)

        header_layout = QHBoxLayout()
        title_lbl = QLabel("音频设备列表")
        title_lbl.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.Bold))
        title_lbl.setStyleSheet("color: #1D1D1F; background-color: transparent;")

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(22, 22)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #86868B;
                font-size: 11px;
                border-radius: 11px;
            }
            QPushButton:hover {
                background-color: #F2F2F7;
                color: #1D1D1F;
            }
        """)
        close_btn.clicked.connect(self.close)
        header_layout.addWidget(title_lbl)
        header_layout.addStretch()
        header_layout.addWidget(close_btn)
        content_layout.addLayout(header_layout)

        row_count = max(1, len(self._outputs))
        ideal_list_h = row_count * self.ITEM_STRIDE - 8
        chrome_h = 4 + 12 + 22 + 8 + 12 + 4
        max_total_h = max(140, min(max_popup_height, 420))
        max_list_h = max(DeviceRowFrame.ROW_HEIGHT, max_total_h - chrome_h)
        actual_list_h = min(ideal_list_h, max_list_h)

        self.scroll_area = QScrollArea(main_frame)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setStyleSheet("QScrollArea { background-color: transparent; border: none; }")
        self.scroll_area.setFixedHeight(actual_list_h)

        list_container = QWidget(self.scroll_area)
        list_container.setStyleSheet("background-color: transparent;")
        list_vbox = QVBoxLayout(list_container)
        list_vbox.setContentsMargins(0, 0, 0, 0)
        list_vbox.setSpacing(8)

        for idx, item in enumerate(self._outputs):
            oid, name, zid, vol, state = item[:5]
            is_active = (active_oid is not None and str(oid) == str(active_oid))
            row = DeviceRowFrame(idx, name, is_active, state, vol, icon_path, list_container)
            row.clicked.connect(self._on_row_clicked)
            list_vbox.addWidget(row)
            self._rows.append((oid, row))

        list_vbox.addStretch()
        self.scroll_area.setWidget(list_container)
        content_layout.addWidget(self.scroll_area)

        popup_w = 340
        popup_h = actual_list_h + chrome_h
        self.setFixedSize(popup_w, popup_h)

    def sync_playing_state(self, active_oid, playing: bool):
        """在弹窗保持打开时，动态同步对应设备的播放状态与频谱"""
        for oid, row in self._rows:
            if active_oid is None or str(oid) == str(active_oid):
                row.set_playing_state(playing)

    def _on_row_clicked(self, index: int):
        """选中设备行：发出选择信号并关闭弹窗"""
        if 0 <= index < len(self._outputs):
            chosen = self._outputs[index]
            self.selected_device = chosen
            self.device_chosen.emit(chosen)
            self.close()