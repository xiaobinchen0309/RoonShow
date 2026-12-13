# gui/widgets/playlist_subitems_view.py
import math
import re
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from gui.widgets.recent_item_tile import _make_default_disc_pixmap

THEME_BLUE = QColor("#3B49DF")
THEME_BLUE_HOVER = QColor("#1E4FD6")


def _normalize_track_title(raw: str) -> str:
    """归一化曲目标题以便与 Roon now_playing 曲目名比对"""
    s = str(raw or "").strip().lower()
    # 去掉常见开头曲目编号，如 "01. "、"1 - "、"01 "
    s = re.sub(r"^\s*\d{1,3}\s*[\.\-、:：]\s*", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


class _BackArrowButton(QPushButton):
    """自绘返回箭头按钮：尺寸、线宽与交互风格对齐关闭按钮（适配浅色背景）"""

    def __init__(self, size: int = 38, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._hovered = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none;")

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

        if self._hovered:
            rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
            painter.setBrush(QBrush(QColor(0, 0, 0, 14)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 8, 8)

        stroke_color = QColor("#1D1D1F") if self._hovered else QColor(29, 29, 31, 215)
        pen = QPen(stroke_color)
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        # 水平与竖向等长（6.8px），形成接近 90 度的折角并撑开 38x38 视觉尺度
        span = 6.8
        tip_x = cx - span * 0.5
        end_x = cx + span * 0.5

        painter.drawLine(QPointF(end_x, cy - span), QPointF(tip_x, cy))
        painter.drawLine(QPointF(tip_x, cy), QPointF(end_x, cy + span))
        painter.end()


class _RowPlayOrSpectrumButton(QPushButton):
    """行右侧状态控件：空闲时显示主题蓝播放按钮，正在播放时切换为跳动频谱"""

    def __init__(self, size: int = 36, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._hovered = False
        self._is_playing_this = False
        self._phase = 0.0

        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none;")

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(90)
        self._anim_timer.timeout.connect(self._on_tick)

    def set_playing_state(self, playing: bool):
        changed = self._is_playing_this != bool(playing)
        self._is_playing_this = bool(playing)
        if self._is_playing_this:
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        else:
            if self._anim_timer.isActive():
                self._anim_timer.stop()
            self._phase = 0.0
        if changed or self._is_playing_this:
            self.update()

    def _on_tick(self):
        self._phase += 0.42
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

        w = float(self.width())
        h = float(self.height())
        cx = w / 2.0
        cy = h / 2.0

        if self._is_playing_this:
            bar_count = 4
            bar_w = 3.2
            gap = 2.6
            total_w = bar_count * bar_w + (bar_count - 1) * gap
            start_x = cx - total_w / 2.0
            max_h = h * 0.52
            min_h = h * 0.18

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(THEME_BLUE))

            weights = [0.65, 1.0, 0.82, 0.55]
            for i in range(bar_count):
                wave = 0.5 + 0.5 * math.sin(self._phase + i * 1.15)
                bh = min_h + (max_h - min_h) * wave * weights[i]
                bx = start_x + i * (bar_w + gap)
                by = cy - bh / 2.0
                painter.drawRoundedRect(QRectF(bx, by, bar_w, bh), bar_w / 2.0, bar_w / 2.0)
        else:
            circle_color = THEME_BLUE_HOVER if self._hovered else THEME_BLUE
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(circle_color))
            painter.drawEllipse(QRectF(1.0, 1.0, w - 2.0, h - 2.0))

            tri_h = h * 0.36
            tri_w = tri_h * 0.92
            ox = cx + 1.0
            poly = QPolygonF(
                [
                    QPointF(ox - tri_w * 0.38, cy - tri_h / 2.0),
                    QPointF(ox - tri_w * 0.38, cy + tri_h / 2.0),
                    QPointF(ox + tri_w * 0.62, cy),
                ]
            )
            painter.setBrush(QBrush(QColor("#FFFFFF")))
            painter.drawPolygon(poly)

        painter.end()


class _SubitemRowWidget(QFrame):
    """子元素列表单行条目"""

    clicked = pyqtSignal(dict)

    def __init__(
        self,
        row_data: Dict[str, Any],
        default_disc: QPixmap,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.row_data = row_data or {}
        self._default_disc = default_disc
        self._thumb_size = 52
        self._is_playing = False

        self.setObjectName("SubitemRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(68)
        self._apply_row_style(playing=False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 16, 8)
        layout.setSpacing(14)

        self.thumb_label = QLabel(self)
        self.thumb_label.setFixedSize(self._thumb_size, self._thumb_size)
        self.thumb_label.setStyleSheet("border-radius: 4px; background-color: #E9ECF2;")
        self.thumb_label.setScaledContents(False)
        layout.addWidget(self.thumb_label)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        text_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        title = str(self.row_data.get("title") or "未命名条目").strip()
        subtitle = str(self.row_data.get("subtitle") or "").strip()

        self.title_label = QLabel(title, self)
        self.title_label.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.DemiBold))
        self.title_label.setStyleSheet("color: #1D1D1F; background: transparent; border: none;")
        text_col.addWidget(self.title_label)

        if subtitle:
            self.subtitle_label = QLabel(subtitle, self)
            self.subtitle_label.setFont(QFont("Microsoft YaHei", 9))
            self.subtitle_label.setStyleSheet("color: #6E6E73; background: transparent; border: none;")
            text_col.addWidget(self.subtitle_label)

        layout.addLayout(text_col, 1)

        self.play_btn = _RowPlayOrSpectrumButton(size=36, parent=self)
        self.play_btn.clicked.connect(self._on_play_btn_clicked)
        layout.addWidget(self.play_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._apply_pixmap(self.row_data.get("pixmap"))

    def _on_play_btn_clicked(self):
        self.clicked.emit(self.row_data)

    def _apply_row_style(self, playing: bool):
        if playing:
            self.setStyleSheet("""
                QFrame#SubitemRow {
                    background-color: #EEF2FF;
                    border-radius: 8px;
                    border: 1px solid #9BB4FF;
                }
                QFrame#SubitemRow:hover {
                    background-color: #E4EAFF;
                    border-color: #7D9EFF;
                }
            """)
        else:
            self.setStyleSheet("""
                QFrame#SubitemRow {
                    background-color: #F7F8FA;
                    border-radius: 8px;
                    border: 1px solid #ECEEF2;
                }
                QFrame#SubitemRow:hover {
                    background-color: #EEF1FD;
                    border-color: #C9D0F8;
                }
            """)

    def set_playing(self, playing: bool):
        self._is_playing = bool(playing)
        self.play_btn.set_playing_state(self._is_playing)
        self._apply_row_style(self._is_playing)

    def set_pixmap(self, pix: Optional[QPixmap]):
        self.row_data["pixmap"] = pix
        self._apply_pixmap(pix)

    def _apply_pixmap(self, pix: Optional[QPixmap]):
        if not isinstance(pix, QPixmap) or pix.isNull():
            pix = self._default_disc
        scaled = pix.scaled(
            QSize(self._thumb_size, self._thumb_size),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        if scaled.width() > self._thumb_size or scaled.height() > self._thumb_size:
            x = max(0, (scaled.width() - self._thumb_size) // 2)
            y = max(0, (scaled.height() - self._thumb_size) // 2)
            scaled = scaled.copy(x, y, self._thumb_size, self._thumb_size)
        self.thumb_label.setPixmap(scaled)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.row_data)
            event.accept()
            return
        super().mousePressEvent(event)


class PlaylistSubitemsView(QWidget):
    """播放列表 / 条目子元素列表页视图"""

    back_to_home_requested = pyqtSignal()
    subitem_clicked = pyqtSignal(dict)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._default_disc = _make_default_disc_pixmap(120)
        self._items: List[Dict[str, Any]] = []
        self._row_widgets: List[_SubitemRowWidget] = []
        self._is_loading = False
        self._active_track_norm = ""
        self._is_playing = False
        self._pending_play_norm = ""
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("PlaylistSubitemsView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#PlaylistSubitemsView { background-color: #FFFFFF; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 28, 48, 24)
        outer.setSpacing(20)

        # 顶部栏：返回首页 + 列表标题 + 曲目/子项数量
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(12)

        self.back_btn = _BackArrowButton(size=38, parent=self)
        self.back_btn.clicked.connect(self.back_to_home_requested.emit)
        top_bar.addWidget(self.back_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.title_label = QLabel("子列表", self)
        self.title_label.setFont(QFont("Microsoft YaHei", 22, QFont.Weight.Bold))
        self.title_label.setStyleSheet("color: #1D1D1F; background: transparent;")
        top_bar.addWidget(self.title_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.count_label = QLabel("", self)
        self.count_label.setFont(QFont("Microsoft YaHei", 10))
        self.count_label.setStyleSheet("color: #6E6E73; background: transparent;")
        top_bar.addWidget(self.count_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        top_bar.addStretch()
        outer.addLayout(top_bar)

        divider = QFrame(self)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: #E5E5E7; border: none;")
        outer.addWidget(divider)

        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("background: transparent;")

        self.list_container = QWidget(self.scroll_area)
        self.list_container.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 4, 0, 12)
        self.list_layout.setSpacing(10)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.scroll_area.setWidget(self.list_container)
        outer.addWidget(self.scroll_area, 1)

    def _clear_rows(self):
        self._row_widgets.clear()
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

    def set_header(self, title: str, loading: bool = False):
        self.title_label.setText(str(title or "子列表").strip() or "子列表")
        self._is_loading = bool(loading)
        if self._is_loading:
            self.count_label.setText("正在加载子项...")
            self._clear_rows()
            loading_lbl = QLabel("正在加载列表，请稍候...", self.list_container)
            loading_lbl.setFont(QFont("Microsoft YaHei", 11))
            loading_lbl.setStyleSheet("color: #6E6E73; background: transparent; padding: 12px 0;")
            self.list_layout.addWidget(loading_lbl)
        elif self._items:
            self.count_label.setText(f"共 {len(self._items)} 项")
        else:
            self.count_label.setText("共 0 项")

    def set_subitems(self, items: List[Dict[str, Any]], loading: Optional[bool] = None):
        if loading is not None:
            self._is_loading = bool(loading)
        else:
            self._is_loading = False

        self._items = list(items or [])
        self._clear_rows()

        if self._is_loading:
            self.count_label.setText("正在加载子项...")
            loading_lbl = QLabel("正在加载列表，请稍候...", self.list_container)
            loading_lbl.setFont(QFont("Microsoft YaHei", 11))
            loading_lbl.setStyleSheet("color: #6E6E73; background: transparent; padding: 12px 0;")
            self.list_layout.addWidget(loading_lbl)
            return

        self.count_label.setText(f"共 {len(self._items)} 项")

        if not self._items:
            empty_lbl = QLabel("当前列表暂无子元素", self.list_container)
            empty_lbl.setFont(QFont("Microsoft YaHei", 11))
            empty_lbl.setStyleSheet("color: #6E6E73; background: transparent; padding: 12px 0;")
            self.list_layout.addWidget(empty_lbl)
            return

        for row in self._items:
            row_widget = _SubitemRowWidget(row, self._default_disc, parent=self.list_container)
            row_widget.clicked.connect(self.subitem_clicked.emit)
            self._row_widgets.append(row_widget)
            self.list_layout.addWidget(row_widget)

        self._refresh_playing_indicators()

    def update_row_pixmap(self, idx: int, pix: Optional[QPixmap]):
        """原地更新单行缩略图，避免下载封面时整表重建闪烁"""
        if 0 <= idx < len(self._items):
            self._items[idx]["pixmap"] = pix
        if 0 <= idx < len(self._row_widgets):
            self._row_widgets[idx].set_pixmap(pix)

    def set_pending_play_title(self, track_title: str, active: bool = True):
        """点击某行时立即进入待播放/跳动状态，等待后端播放状态同步"""
        self._pending_play_norm = _normalize_track_title(track_title) if active else ""
        self._refresh_playing_indicators()

    def set_playback_status(self, track_title: str, is_playing: bool):
        """同步当前播放曲目与播放状态，让对应行右侧显示跳动频谱"""
        self._active_track_norm = _normalize_track_title(track_title)
        self._is_playing = bool(is_playing)
        # 一旦后端确认正在播放且有曲目名，清理临时待播放标记（若已切到其他曲目则清除旧 pending）
        if self._is_playing and self._active_track_norm:
            if self._pending_play_norm and not self._title_matches(self._pending_play_norm, self._active_track_norm):
                self._pending_play_norm = ""
            elif self._pending_play_norm and self._title_matches(self._pending_play_norm, self._active_track_norm):
                self._pending_play_norm = ""
        elif not self._is_playing:
            # 明确处于暂停/停止时，仅保留刚点击等待响应的 pending
            pass
        self._refresh_playing_indicators()

    @staticmethod
    def _title_matches(row_norm: str, target_norm: str) -> bool:
        if not row_norm or not target_norm:
            return False
        if row_norm == target_norm:
            return True
        if len(row_norm) >= 3 and len(target_norm) >= 3:
            return row_norm in target_norm or target_norm in row_norm
        return False

    def _refresh_playing_indicators(self):
        matched_indices: List[int] = []
        for idx, row_widget in enumerate(self._row_widgets):
            raw_title = ""
            if idx < len(self._items):
                raw_title = str(self._items[idx].get("title") or "").strip()
            row_norm = _normalize_track_title(raw_title)

            is_active_match = bool(
                self._is_playing and self._active_track_norm and self._title_matches(row_norm, self._active_track_norm)
            )
            is_pending_match = bool(
                self._pending_play_norm and self._title_matches(row_norm, self._pending_play_norm)
            )
            matched = is_active_match or is_pending_match
            row_widget.set_playing(matched)
            if matched:
                matched_indices.append(idx)

        if self._is_playing and self._active_track_norm and not matched_indices and self._row_widgets:
            sample_titles = [str(it.get("title") or "") for it in self._items[:5]]
            print(
                f"[SubitemsView] 播放中但未匹配到行: active_track={self._active_track_norm!r}, sample_rows={sample_titles}",
                flush=True,
            )