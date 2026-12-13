# gui/widgets/library_home_view.py
from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from gui.widgets.library_stat_card import StatSummaryCard
from gui.widgets.recent_item_tile import RecentItemTile, _make_default_disc_pixmap


class LibraryHomeView(QWidget):
    """Hi, ROON 曲库与最近活动主窗口视图（点大屏播放页左上角 X 后展示）"""

    category_selected = pyqtSignal(str)
    album_selected = pyqtSignal(dict)
    expand_now_playing_requested = pyqtSignal()
    recent_tab_changed = pyqtSignal(str)
    reroll_discover_requested = pyqtSignal()

    def __init__(self, assets_dir: Optional[Path] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.assets_dir = Path(assets_dir) if assets_dir else Path("assets")
        self._default_disc = _make_default_disc_pixmap(220)
        self._active_tab = "playlists"
        self._tiles: List[RecentItemTile] = []
        self._latest_items: List[Dict[str, Any]] = []

        self._init_ui()

    def _init_ui(self):
        self.setObjectName("LibraryHomeView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#LibraryHomeView { background-color: #FFFFFF; }")

        self.outer_layout = QVBoxLayout(self)
        self.outer_layout.setContentsMargins(48, 28, 48, 24)
        self.outer_layout.setSpacing(30)

        # 1. 顶部标题栏：左侧 "Hi, ROON"，右侧“返回正在播放”
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)

        self.greeting_label = QLabel("Hi, ROON", self)
        self.greeting_label.setFont(QFont("Georgia", 34, QFont.Weight.Normal))
        self.greeting_label.setStyleSheet("color: #1D1D1F; background: transparent;")
        header_row.addWidget(self.greeting_label, alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        header_row.addStretch()

        self.back_to_playing_btn = QPushButton("返回正在播放", self)
        self.back_to_playing_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_to_playing_btn.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.DemiBold))
        self.back_to_playing_btn.setFixedHeight(32)
        self.back_to_playing_btn.setStyleSheet("""
            QPushButton {
                background-color: #3B49DF;
                color: #FFFFFF;
                border: none;
                border-radius: 16px;
                padding: 0 16px;
            }
            QPushButton:hover {
                background-color: #323FD0;
            }
            QPushButton:pressed {
                background-color: #2833B5;
            }
        """)
        self.back_to_playing_btn.clicked.connect(self.expand_now_playing_requested.emit)
        header_row.addWidget(self.back_to_playing_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.outer_layout.addLayout(header_row)

        # 2. 四张曲库统计卡片
        self.stats_row = QHBoxLayout()
        self.stats_row.setContentsMargins(0, 6, 0, 6)
        self.stats_row.setSpacing(20)

        self.card_artists = StatSummaryCard("artists", "艺术家", "artists", self)
        self.card_albums = StatSummaryCard("albums", "专辑", "albums", self)
        self.card_tracks = StatSummaryCard("tracks", "曲目", "tracks", self)
        self.card_composers = StatSummaryCard("composers", "作曲家", "composers", self)

        self.stat_cards: Dict[str, StatSummaryCard] = {
            "artists": self.card_artists,
            "albums": self.card_albums,
            "tracks": self.card_tracks,
            "composers": self.card_composers,
        }

        for card in (self.card_artists, self.card_albums, self.card_tracks, self.card_composers):
            card.clicked.connect(self.category_selected.emit)
            self.stats_row.addWidget(card)

        self.outer_layout.addLayout(self.stats_row)

        # 3. 皇家蓝主面板：随主纵向布局舒展
        self.banner_panel = QFrame(self)
        self.banner_panel.setObjectName("RecentBannerPanel")
        self.banner_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.banner_panel.setStyleSheet("""
            QFrame#RecentBannerPanel {
                background-color: #3B49DF;
                border-radius: 8px;
            }
        """)

        shadow = QGraphicsDropShadowEffect(self.banner_panel)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(59, 73, 223, 55))
        self.banner_panel.setGraphicsEffect(shadow)

        self.banner_layout = QVBoxLayout(self.banner_panel)
        self.banner_layout.setContentsMargins(28, 22, 28, 22)
        self.banner_layout.setSpacing(14)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(22)

        section_title = QLabel("最近活动", self.banner_panel)
        section_title.setFont(QFont("Microsoft YaHei", 13, QFont.Weight.Bold))
        section_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        top_bar.addWidget(section_title, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.tab_playlists_btn = QPushButton("播放列表", self.banner_panel)
        self.tab_playlists_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_playlists_btn.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.Bold))
        self.tab_playlists_btn.clicked.connect(lambda: self._switch_tab("playlists"))
        top_bar.addWidget(self.tab_playlists_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.tab_discover_btn = QPushButton("发现", self.banner_panel)
        self.tab_discover_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_discover_btn.setFont(QFont("Microsoft YaHei", 11, QFont.Weight.Normal))
        self.tab_discover_btn.clicked.connect(lambda: self._switch_tab("discover"))
        top_bar.addWidget(self.tab_discover_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        top_bar.addStretch()

        self.reroll_btn = QPushButton("再随机一批", self.banner_panel)
        self.reroll_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reroll_btn.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.DemiBold))
        self.reroll_btn.setFixedHeight(30)
        self.reroll_btn.setStyleSheet("""
            QPushButton {
                background-color: #5C68E6;
                color: #FFFFFF;
                border: none;
                border-radius: 15px;
                padding: 0 16px;
            }
            QPushButton:hover {
                background-color: #6D78EA;
            }
            QPushButton:pressed {
                background-color: #4A56D6;
            }
        """)
        self.reroll_btn.clicked.connect(self.reroll_discover_requested.emit)
        self.reroll_btn.setFixedHeight(30)
        self.reroll_btn.setEnabled(False)
        top_bar.addWidget(self.reroll_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.banner_layout.addLayout(top_bar)

        divider = QFrame(self.banner_panel)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: rgba(255, 255, 255, 0.22); border: none;")
        self.banner_layout.addWidget(divider)

        self.tiles_row = QHBoxLayout()
        self.tiles_row.setContentsMargins(0, 6, 0, 0)
        self.tiles_row.setSpacing(20)
        self.tiles_row.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.banner_layout.addLayout(self.tiles_row, 1)

        self.outer_layout.addWidget(self.banner_panel, 1)

        self._update_tab_styles()

    def _switch_tab(self, tab_key: str):
        key = "discover" if tab_key == "discover" else "playlists"
        if self._active_tab == key:
            return
        self._active_tab = key
        self._update_tab_styles()
        self.recent_tab_changed.emit(key)

    def _update_tab_styles(self):
        active_css = """
            QPushButton {
                color: #FFFFFF;
                background: transparent;
                border: none;
                border-bottom: 2px solid #FFFFFF;
                padding-bottom: 4px;
            }
        """
        inactive_css = """
            QPushButton {
                color: rgba(255, 255, 255, 0.72);
                background: transparent;
                border: none;
                border-bottom: 2px solid transparent;
                padding-bottom: 4px;
            }
            QPushButton:hover {
                color: #FFFFFF;
            }
        """
        is_discover = self._active_tab == "discover"
        self.tab_playlists_btn.setStyleSheet(inactive_css if is_discover else active_css)
        self.tab_discover_btn.setStyleSheet(active_css if is_discover else inactive_css)
        self.tab_playlists_btn.setFont(
            QFont("Microsoft YaHei", 11, QFont.Weight.Normal if is_discover else QFont.Weight.Bold)
        )
        self.tab_discover_btn.setFont(
            QFont("Microsoft YaHei", 11, QFont.Weight.Bold if is_discover else QFont.Weight.Normal)
        )
        self.reroll_btn.setEnabled(is_discover)
        if is_discover:
            self.reroll_btn.setStyleSheet("""
                QPushButton {
                    background-color: #5C68E6;
                    color: #FFFFFF;
                    border: none;
                    border-radius: 15px;
                    padding: 0 16px;
                }
                QPushButton:hover {
                    background-color: #6D78EA;
                }
                QPushButton:pressed {
                    background-color: #4A56D6;
                }
            """)
        else:
            self.reroll_btn.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: transparent;
                    border: none;
                }
            """)

    def update_counts(
        self,
        artists: Any = "--",
        albums: Any = "--",
        tracks: Any = "--",
        composers: Any = "--",
    ):
        self.card_artists.set_count(artists)
        self.card_albums.set_count(albums)
        self.card_tracks.set_count(tracks)
        self.card_composers.set_count(composers)

    def _calc_cover_size_and_spacing(self) -> tuple[int, int]:
        """根据当前窗口/面板可用空间计算舒展的卡片封面边长与三栏垂直间距"""
        w = max(700, self.width())
        h = max(420, self.height())

        margin_h = max(36, min(72, int(w * 0.045)))
        margin_v = max(20, min(42, int(h * 0.04)))
        self.outer_layout.setContentsMargins(margin_h, margin_v, margin_h, margin_v)

        # 拉大上中下三栏之间的垂直间距并随窗口高度弹性缩放
        v_spacing = max(28, min(48, int(h * 0.045)))
        self.outer_layout.setSpacing(v_spacing)

        spacing_x = max(16, min(28, int(w * 0.018)))
        self.stats_row.setSpacing(spacing_x)
        self.tiles_row.setSpacing(spacing_x)

        panel_h = self.banner_panel.height() if self.banner_panel.height() > 140 else int(h * 0.42)
        avail_cover_h = panel_h - 115
        avail_cover_w = int((w - margin_h * 2 - 56 - spacing_x * 4) / 5)

        cover_size = min(avail_cover_h, avail_cover_w)
        cover_size = max(145, min(avail_cover_w, avail_cover_h))
        return cover_size, spacing_x

    def _apply_cover_size_to_existing_tiles(self, cover_size: int, spacing_x: int):
        """窗口缩放时直接更新已有卡片尺寸，避免销毁重建引发的视觉闪烁"""
        self.tiles_row.setSpacing(spacing_x)
        for tile in self._tiles:
            tile._cover_size = max(136, int(cover_size))
            tile.cover_label.setFixedSize(tile._cover_size, tile._cover_size)
            tile.caption_label.setFixedWidth(tile._cover_size)
            tile.layout().activate()
            tile.setFixedSize(tile.layout().sizeHint())
            tile._render_pixmap()

    def _rebuild_tiles(self):
        while self.tiles_row.count():
            child = self.tiles_row.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()
        self._tiles.clear()

        valid_items = [
            it
            for it in (self._latest_items or [])[:5]
            if isinstance(it, dict) and (str(it.get("title") or "").strip() or it.get("item_key"))
        ]

        if not valid_items:
            empty_label = QLabel("暂无条目", self.banner_panel)
            empty_label.setFont(QFont("Microsoft YaHei", 11))
            empty_label.setStyleSheet("color: rgba(255, 255, 255, 0.8); background: transparent;")
            empty_label.unsetCursor()
            self.tiles_row.addWidget(empty_label)
            self.tiles_row.addStretch(1)
            return

        cover_size, spacing_x = self._calc_cover_size_and_spacing()
        self.tiles_row.setSpacing(spacing_x)
        for item in valid_items:
            tile = RecentItemTile(item, self._default_disc, cover_size=cover_size, parent=self.banner_panel)
            tile.clicked.connect(self.album_selected.emit)
            self.tiles_row.addWidget(tile)
            self._tiles.append(tile)

        # 将剩余右侧空白交给尾端弹簧占据，避免空位区域出现交互手型光标
        self.tiles_row.addStretch(1)

    def set_recent_items(self, items: List[Dict[str, Any]]):
        self._latest_items = list(items or [])[:5]
        self._rebuild_tiles()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cover_size, spacing_x = self._calc_cover_size_and_spacing()
        if self._tiles:
            self._apply_cover_size_to_existing_tiles(cover_size, spacing_x)
        elif self._latest_items:
            self._rebuild_tiles()