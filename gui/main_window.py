# gui/main_window.py
import threading
from typing import Dict, List

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QIcon, QImage, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui.controllers.output_volume import OutputVolumeController
from gui.controllers.playback_sync import PlaybackSyncController
from gui.controllers.visual_media import ImageDownloadThread, VisualMediaController
from gui.signals import RoonSignals
from gui.widgets.hover_icon_button import HoverIconButton
from gui.widgets.library_home_view import LibraryHomeView
from gui.widgets.playlist_subitems_view import PlaylistSubitemsView
from gui.widgets.status_dot import PlaybackStatusDot
from gui.widgets.top_overlay_controls import NowPlayingTopBar
from gui.widgets.waveform_bar import WaveformProgressBar
from utils.paths import resolve_assets_dir


class MainWindow(QWidget):
    """ROON 大屏控制端主窗口：负责大屏播放页、Hi ROON 首页切换、信号接线与控制器协调"""

    def __init__(self, control_callback):
        super().__init__()
        self.control_callback = control_callback
        self.signals = RoonSignals()
        self.backend = None

        self.assets_dir = resolve_assets_dir()
        self.icon_logo_ico_path = self.assets_dir / "logo.ico"
        self.icon_logo_png_path = self.assets_dir / "logo.png"

        self.icon_pre_path = self.assets_dir / "button_pre.png"
        self.icon_play_path = self.assets_dir / "button_play.png"
        self.icon_pause_path = self.assets_dir / "button_pause.png"
        self.icon_next_path = self.assets_dir / "button_next.png"

        self._recent_store: Dict[str, List[dict]] = {"playlists": [], "discover": []}
        self._active_recent_tab = "playlists"
        self._tile_download_threads: List[ImageDownloadThread] = []

        self._subitems_store: List[dict] = []
        self._active_subitem_parent_title = ""
        self._pending_subitem_fallback_pix = None
        self._subitem_download_threads: List[ImageDownloadThread] = []

        self.visual_media = VisualMediaController(self, self.assets_dir)
        self.output_volume = OutputVolumeController(self, self.assets_dir)
        self.playback_sync = PlaybackSyncController(self)

        # 信号接通
        self.signals.status_changed.connect(self._on_status_changed)
        self.signals.track_changed.connect(self.visual_media.on_track_changed)
        self.signals.track_changed.connect(lambda *_args: self._sync_subitems_playback_indicator())
        self.signals.progress_changed.connect(self.playback_sync.refresh_progress_and_lyrics)
        self.signals.state_changed.connect(self.playback_sync.update_play_button_icon)
        self.signals.state_changed.connect(lambda *_args: self._sync_subitems_playback_indicator())
        self.signals.lyrics_loaded.connect(self.visual_media.on_lyrics_loaded)
        self.signals.library_summary_loaded.connect(self._on_library_summary_loaded)
        self.signals.recent_activity_loaded.connect(self._on_recent_activity_loaded)
        self.signals.subitems_loaded.connect(self._on_subitems_loaded)

        # 创建并配置核心前端脉冲时钟
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self.playback_sync.poll_once)
        self.ui_timer.setInterval(150)

        self.init_ui()
        self.visual_media.apply_default_idle_visuals()
        self._sync_stage_background_layer()

    @property
    def is_playing(self) -> bool:
        return self.playback_sync.is_playing

    def _apply_window_icon(self):
        """设置主窗口与任务栏应用图标（优先 logo.ico，回退 logo.png）"""
        icon = QIcon()
        if self.icon_logo_ico_path.exists():
            icon.addFile(str(self.icon_logo_ico_path))
        if self.icon_logo_png_path.exists():
            icon.addFile(str(self.icon_logo_png_path))

        if not icon.isNull():
            self.setWindowIcon(icon)
            app = QApplication.instance()
            if app is not None:
                app.setWindowIcon(icon)

    def set_backend_hitch(self, backend_instance):
        """接通后端物理对象，绑定首页回调、同步初始设备与音量并激活时钟"""
        self.backend = backend_instance
        if self.backend:
            self.backend.library_summary_callback = self.signals.library_summary_loaded.emit
            self.backend.recent_activity_callback = self.signals.recent_activity_loaded.emit
            if getattr(self.backend, "output_id", None):
                self.output_volume.bind_initial_output(self.backend.output_id)
        self.output_volume.sync_from_backend(force=True)
        self.ui_timer.start()

    def reset_current_track_to_start(self):
        """对外暴露：短按返回本曲开头时将本地进度条、时间与插值归零"""
        self.playback_sync.reset_current_track_to_start()

    def show_library_home(self):
        """点击左上角 X 关闭按钮：收起大屏播放舞台，切换到 Hi, ROON 曲库首页并按需刷新"""
        self.root_stack.setCurrentWidget(self.library_home_view)
        if self.backend and callable(getattr(self.backend, "refresh_home_library_data", None)):
            threading.Thread(target=self.backend.refresh_home_library_data, daemon=True).start()

    def _on_back_from_subitems(self):
        """从子元素列表页返回首页，直接切回已载入的首页视图，避免频繁刷新打断浏览状态"""
        self.root_stack.setCurrentWidget(self.library_home_view)

    def show_now_playing_stage(self):
        """展开沉浸式大屏播放页面并同步背景图层"""
        self.root_stack.setCurrentWidget(self.now_playing_stage)
        self._sync_stage_background_layer()
        self.visual_media.refresh_blur_if_paused(self.is_playing)

    def _sync_stage_background_layer(self):
        """确保背景图与渐变遮罩始终铺满大屏播放舞台并位于内容控件下方"""
        stage_size = self.now_playing_stage.size()
        if stage_size.width() > 0 and stage_size.height() > 0:
            self.bg_container.setGeometry(0, 0, stage_size.width(), stage_size.height())
            self.bg_overlay.setGeometry(0, 0, stage_size.width(), stage_size.height())
        self.bg_container.lower()
        self.bg_overlay.raise_()
        self.main_stack.raise_()
        self.now_playing_top_bar.raise_()

    def _on_library_summary_loaded(self, summary: dict):
        """更新首页艺术家、专辑、曲目、作曲家四项统计数字"""
        if isinstance(summary, dict):
            self.library_home_view.update_counts(
                artists=summary.get("artists", "--"),
                albums=summary.get("albums", "--"),
                tracks=summary.get("tracks", "--"),
                composers=summary.get("composers", "--"),
            )

    def _on_recent_tab_changed(self, tab_key: str):
        """切换首页“播放列表 / 发现”标签时仅展示已有列表，不在切 Tab 时额外刷新"""
        key = "discover" if tab_key == "discover" else "playlists"
        self._active_recent_tab = key
        cached_items = list(self._recent_store.get(key) or [])
        self.library_home_view.set_recent_items(cached_items)

    def _on_reroll_discover_clicked(self):
        """仅在点击“再随机一批”时刷新发现列表"""
        self._active_recent_tab = "discover"
        if self.backend and callable(getattr(self.backend, "refresh_recent_tab", None)):
            self.backend.refresh_recent_tab("discover")

    def _on_recent_activity_loaded(self, tab_key: str, items: list):
        """接收后端列表条目，复用已有封面缓存并仅对新封面启动异步下载"""
        key = "discover" if tab_key == "discover" else "playlists"
        prev_rows = self._recent_store.get(key) or []
        pix_by_url = {
            str(r.get("image_url") or "").strip(): r["pixmap"]
            for r in prev_rows
            if isinstance(r, dict)
            and str(r.get("image_url") or "").strip()
            and isinstance(r.get("pixmap"), QPixmap)
            and not r["pixmap"].isNull()
        }

        cloned = []
        for it in (items or [])[:10]:
            if not isinstance(it, dict):
                continue
            row = dict(it)
            img_url = str(row.get("image_url") or "").strip()
            if not isinstance(row.get("pixmap"), QPixmap) and img_url in pix_by_url:
                row["pixmap"] = pix_by_url[img_url]
            cloned.append(row)

        self._recent_store[key] = cloned

        if key == self._active_recent_tab:
            self.library_home_view.set_recent_items(cloned)

        for idx, item in enumerate(cloned):
            img_url = str(item.get("image_url") or "").strip()
            if not img_url or img_url in pix_by_url:
                continue
            dl = ImageDownloadThread(img_url)
            dl.download_done.connect(
                lambda data, k=key, i=idx: self._on_recent_tile_cover_ready(k, i, data)
            )
            dl.finished.connect(lambda _c=False, t=dl: self._cleanup_tile_downloader(t))
            self._tile_download_threads.append(dl)
            dl.start()

    def _cleanup_tile_downloader(self, thread_obj: ImageDownloadThread):
        if thread_obj in self._tile_download_threads:
            self._tile_download_threads.remove(thread_obj)

    def _on_recent_tile_cover_ready(self, tab_key: str, idx: int, img_bytes: bytes):
        """单张卡片封面下载完成后更新对应条目并刷新当前标签视图"""
        rows = self._recent_store.get(tab_key)
        if not rows or idx < 0 or idx >= len(rows):
            return
        qimg = QImage.fromData(img_bytes)
        pix = QPixmap.fromImage(qimg)
        if not pix.isNull():
            rows[idx]["pixmap"] = pix
            if tab_key == self._active_recent_tab:
                self.library_home_view.set_recent_items(list(rows))

    def _on_library_category_selected(self, category_key: str):
        """预留：首页分类卡片点击入口"""
        print(f"[LibraryHome] 选中分类: {category_key}", flush=True)

    def _on_library_album_selected(self, item_data: dict):
        """点击首页卡片后进入子元素列表页并异步拉取子项"""
        if not isinstance(item_data, dict):
            return
        parent_title = str(item_data.get("title") or "子列表").strip() or "子列表"
        tab_key = self._active_recent_tab

        # 若卡片上已带缓存 pixmap，先作为初始封面兜底
        fallback_pix = item_data.get("pixmap") if isinstance(item_data.get("pixmap"), QPixmap) else None

        self._active_subitem_parent_title = parent_title
        self._pending_subitem_fallback_pix = fallback_pix
        self._subitems_store = []
        self.playlist_subitems_view.set_header(parent_title, loading=True)
        self.playlist_subitems_view.set_subitems([], loading=True)
        self.root_stack.setCurrentWidget(self.playlist_subitems_view)

        browse_service = getattr(self.backend, "browse_service", None)
        if not browse_service or not callable(getattr(browse_service, "fetch_subitems_for_item", None)):
            self.playlist_subitems_view.set_header(parent_title, loading=False)
            self.playlist_subitems_view.set_subitems([])
            return

        def _worker():
            raw_subitems = browse_service.fetch_subitems_for_item(
                item_data=item_data,
                tab_key=tab_key,
                limit=100,
                include_action_items=False,
            )
            self.signals.subitems_loaded.emit(parent_title, raw_subitems)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_subitems_loaded(self, parent_title: str, raw_subitems: list):
        """接收后台线程发射的子项列表并交由主线程渲染"""
        if parent_title and parent_title != self._active_subitem_parent_title:
            return
        self._apply_loaded_subitems(
            raw_subitems=raw_subitems,
            fallback_pix=self._pending_subitem_fallback_pix,
        )

    def _apply_loaded_subitems(self, raw_subitems: list, fallback_pix=None):
        """在主线程渲染子项列表并异步下载子项封面"""
        rows: List[dict] = []
        for it in raw_subitems or []:
            if not isinstance(it, dict):
                continue
            entry = dict(it)
            if isinstance(fallback_pix, QPixmap) and not fallback_pix.isNull():
                entry["pixmap"] = fallback_pix
            rows.append(entry)

        self._subitems_store = rows
        self.playlist_subitems_view.set_header(self._active_subitem_parent_title, loading=False)
        self.playlist_subitems_view.set_subitems(rows)
        self._sync_subitems_playback_indicator()

        pix_cache_by_url: Dict[str, QPixmap] = {}
        for idx, entry in enumerate(rows):
            img_url = str(entry.get("image_url") or "").strip()
            if not img_url:
                continue
            if img_url in pix_cache_by_url:
                entry["pixmap"] = pix_cache_by_url[img_url]
                continue
            dl = ImageDownloadThread(img_url)
            dl.download_done.connect(
                lambda data, i=idx, url=img_url: self._on_subitem_cover_ready(i, url, data)
            )
            dl.finished.connect(lambda _c=False, t=dl: self._cleanup_subitem_downloader(t))
            self._subitem_download_threads.append(dl)
            dl.start()

    def _cleanup_subitem_downloader(self, thread_obj: ImageDownloadThread):
        if thread_obj in self._subitem_download_threads:
            self._subitem_download_threads.remove(thread_obj)

    def _on_subitem_cover_ready(self, idx: int, img_url: str, img_bytes: bytes):
        if not self._subitems_store or idx < 0 or idx >= len(self._subitems_store):
            return
        qimg = QImage.fromData(img_bytes)
        pix = QPixmap.fromImage(qimg)
        if not pix.isNull():
            # 同一播放列表内多个子项共用同一 image_url 时一并原地回填封面
            for row_idx, row in enumerate(self._subitems_store):
                if str(row.get("image_url") or "").strip() == img_url:
                    row["pixmap"] = pix
                    self.playlist_subitems_view.update_row_pixmap(row_idx, pix)

    def _sync_subitems_playback_indicator(self):
        current_title = self.track_label.text() if hasattr(self, "track_label") else ""
        self.playlist_subitems_view.set_playback_status(current_title, self.is_playing)

    def _on_subitem_clicked(self, row_data: dict):
        """点击子元素列表条目或右侧蓝色播放按钮触发“现在播放”"""
        if not isinstance(row_data, dict):
            return
        title = str(row_data.get("title") or "").strip()
        print(
            f"[SubitemsView] 点击子项: title={title!r}, item_key={row_data.get('item_key')}, tab={self._active_recent_tab}",
            flush=True,
        )
        if title:
            self.playlist_subitems_view.set_pending_play_title(title, active=True)

        browse_service = getattr(self.backend, "browse_service", None)
        if not browse_service or not callable(getattr(browse_service, "play_subitem", None)):
            print("[SubitemsView] backend.browse_service.play_subitem 不可用", flush=True)
            return

        parent_title = self._active_subitem_parent_title
        tab_key = self._active_recent_tab
        item_copy = dict(row_data)

        def _worker():
            ok = browse_service.play_subitem(
                subitem_data=item_copy,
                parent_title=parent_title,
                tab_key=tab_key,
            )
            if not ok and title:
                QTimer.singleShot(0, lambda t=title: self.playlist_subitems_view.set_pending_play_title(t, active=False))

        threading.Thread(target=_worker, daemon=True).start()

    def init_ui(self):
        """初始化主窗口界面布局与控件"""
        self._apply_window_icon()

        self.setWindowTitle("ROON大屏控制端 - ROONSHOW")
        self.setMinimumSize(700, 420)
        self.resize(1100, 700)
        self.setObjectName("MainWindow")

        global_layout = QVBoxLayout()
        global_layout.setContentsMargins(0, 0, 0, 0)
        global_layout.setSpacing(0)

        # 顶层页面容器：第 0 页 Hi ROON 首页，第 1 页大屏播放页面（默认展示），第 2 页子元素列表页
        self.root_stack = QStackedWidget(self)

        # === 页面 A：Hi, ROON 曲库与最近活动首页 ===
        self.library_home_view = LibraryHomeView(self.assets_dir, self)
        self.library_home_view.category_selected.connect(self._on_library_category_selected)
        self.library_home_view.album_selected.connect(self._on_library_album_selected)
        self.library_home_view.expand_now_playing_requested.connect(self.show_now_playing_stage)
        self.library_home_view.recent_tab_changed.connect(self._on_recent_tab_changed)
        self.library_home_view.reroll_discover_requested.connect(self._on_reroll_discover_clicked)
        self.root_stack.addWidget(self.library_home_view)

        # === 页面 B：沉浸式大屏播放页面（封面/歌词 + 顶部关闭/切换栏） ===
        self.now_playing_stage = QWidget(self)
        self.now_playing_stage.setObjectName("NowPlayingStage")
        self.now_playing_stage.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.now_playing_stage.setStyleSheet("QWidget#NowPlayingStage { background-color: #1A1A1E; }")

        self.bg_container = QLabel(self.now_playing_stage)
        self.bg_container.setScaledContents(True)
        self.bg_container.setStyleSheet("background-color: #1A1A1E;")

        self.bg_overlay = QFrame(self.now_playing_stage)
        self.bg_overlay.setStyleSheet("""
            QFrame {
                background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(28, 28, 34, 0.4),
                    stop:1 rgba(18, 18, 22, 0.85));
            }
        """)

        stage_vbox = QVBoxLayout(self.now_playing_stage)
        stage_vbox.setContentsMargins(0, 0, 0, 0)
        stage_vbox.setSpacing(0)

        # 顶部浮动栏：左上角 X + 右上角 歌词/封面 切换胶囊
        self.now_playing_top_bar = NowPlayingTopBar(self.now_playing_stage)
        self.now_playing_top_bar.close_requested.connect(self.show_library_home)
        self.now_playing_top_bar.mode_selected.connect(self.visual_media.set_view_mode)
        stage_vbox.addWidget(self.now_playing_top_bar)

        self.main_stack = QStackedWidget(self.now_playing_stage)
        self.main_stack.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.main_stack.setStyleSheet("QStackedWidget { background: transparent; }")

        self.page_cover = QWidget()
        self.page_cover.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.page_cover.setStyleSheet("background: transparent;")
        self.page_cover_layout = QVBoxLayout(self.page_cover)
        self.page_cover_layout.setContentsMargins(0, 0, 0, 24)
        self.page_cover_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.big_cover = QLabel()
        self.big_cover.setObjectName("BigCover")
        self.big_cover.setStyleSheet(
            "QLabel#BigCover { border-radius: 12px; border: 1px solid rgba(255, 255, 255, 0.16); background-color: #232328; }"
        )
        self.big_cover.setScaledContents(True)
        self.big_cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_cover_layout.addWidget(self.big_cover)
        self.main_stack.addWidget(self.page_cover)

        self.page_lyrics = QWidget()
        self.page_lyrics.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.page_lyrics.setStyleSheet("background: transparent;")
        page_lyrics_layout = QVBoxLayout(self.page_lyrics)
        page_lyrics_layout.setContentsMargins(0, 0, 0, 0)

        self.lyrics_scroll = QScrollArea()
        self.lyrics_scroll.setWidgetResizable(True)
        self.lyrics_scroll.setStyleSheet("background-color: transparent; border: none;")
        self.lyrics_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if self.lyrics_scroll.viewport() is not None:
            self.lyrics_scroll.viewport().setStyleSheet("background: transparent;")

        self.lyrics_container = QWidget()
        self.lyrics_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.lyrics_container.setStyleSheet("background: transparent;")
        self.lyrics_layout = QVBoxLayout(self.lyrics_container)
        self.lyrics_layout.setContentsMargins(0, 140, 0, 160)
        self.lyrics_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lyrics_layout.setSpacing(35)

        self.lyrics_scroll.setWidget(self.lyrics_container)
        page_lyrics_layout.addWidget(self.lyrics_scroll)
        self.main_stack.addWidget(self.page_lyrics)

        stage_vbox.addWidget(self.main_stack, 1)
        self.root_stack.addWidget(self.now_playing_stage)

        # === 页面 C：播放列表 / 条目子元素列表页 ===
        self.playlist_subitems_view = PlaylistSubitemsView(self)
        self.playlist_subitems_view.back_to_home_requested.connect(self._on_back_from_subitems)
        self.playlist_subitems_view.subitem_clicked.connect(self._on_subitem_clicked)
        self.root_stack.addWidget(self.playlist_subitems_view)

        self.root_stack.setCurrentWidget(self.now_playing_stage)

        global_layout.addWidget(self.root_stack, 1)

        # === 常驻底部播放控制栏 ===
        self.bottom_panel = QFrame()
        self.bottom_panel.setObjectName("BottomPanel")
        self.bottom_panel.setStyleSheet(
            "QFrame#BottomPanel { background-color: #FFFFFF; border-top: 1px solid #E5E5E7; } "
            "QLabel { color: #1D1D1F; background-color: transparent; }"
        )
        bottom_layout = QHBoxLayout(self.bottom_panel)
        bottom_layout.setContentsMargins(40, 4, 40, 14)

        self.left_meta_widget = QWidget()
        self.left_meta_widget.setCursor(Qt.CursorShape.PointingHandCursor)
        self.left_meta_widget.setToolTip("点击展开大屏播放视图")
        self.left_meta_widget.mousePressEvent = lambda _event: self.show_now_playing_stage()

        left_meta_layout = QHBoxLayout(self.left_meta_widget)
        left_meta_layout.setContentsMargins(0, 0, 0, 0)
        self.cover_label = QLabel()
        self.cover_label.setScaledContents(True)
        left_meta_layout.addWidget(self.cover_label)

        text_meta = QVBoxLayout()
        text_meta.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        text_meta.setSpacing(2)
        self.track_label = QLabel("未在播放")
        self.track_label.setFont(QFont("Microsoft YaHei", 12, QFont.Weight.Bold))
        self.album_label = QLabel("音频中枢已就绪")
        self.album_label.setFont(QFont("Microsoft YaHei", 9))
        self.album_label.setStyleSheet("color: #86868B;")
        text_meta.addWidget(self.track_label)
        text_meta.addWidget(self.album_label)
        left_meta_layout.addLayout(text_meta)
        bottom_layout.addWidget(self.left_meta_widget)

        bottom_layout.addStretch()

        self.center_control_widget = QWidget()
        center_control_layout = QVBoxLayout(self.center_control_widget)
        center_control_layout.setContentsMargins(0, 0, 0, 0)
        center_control_layout.setSpacing(4)
        media_btn_layout = QHBoxLayout()
        media_btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        media_btn_layout.setSpacing(24)

        self.status_dot = PlaybackStatusDot(diameter=8)
        self.status_dot.set_playing(False)

        self.prev_btn = HoverIconButton(icon_size=26)
        self.prev_btn.set_icon_from_path(self.icon_pre_path, "⏮")
        self.prev_btn.short_clicked.connect(self.playback_sync.on_prev_short_clicked)
        self.prev_btn.long_pressed.connect(self.playback_sync.on_prev_long_pressed)

        self.play_btn = HoverIconButton(icon_size=32)
        self.play_btn.set_icon_from_path(self.icon_play_path, "▶")
        self.play_btn.clicked.connect(self.playback_sync.on_playpause_clicked)

        self.next_btn = HoverIconButton(icon_size=26)
        self.next_btn.set_icon_from_path(self.icon_next_path, "⏭")
        self.next_btn.clicked.connect(lambda: self.control_callback("next"))

        media_btn_layout.addWidget(self.status_dot, alignment=Qt.AlignmentFlag.AlignVCenter)
        media_btn_layout.addWidget(self.prev_btn)
        media_btn_layout.addWidget(self.play_btn)
        media_btn_layout.addWidget(self.next_btn)
        center_control_layout.addLayout(media_btn_layout)

        progress_layout = QHBoxLayout()
        progress_layout.setSpacing(10)
        self.time_current = QLabel("0:00")
        self.time_current.setFont(QFont("Arial", 9))
        self.time_current.setStyleSheet("color: #86868B;")
        self.waveform = WaveformProgressBar()
        self.waveform.scrub_changed.connect(self.playback_sync.on_waveform_scrub)
        self.waveform.seek_committed.connect(self.playback_sync.on_waveform_seek_commit)
        self.time_total = QLabel("0:00")
        self.time_total.setFont(QFont("Arial", 9))
        self.time_total.setStyleSheet("color: #86868B;")
        progress_layout.addWidget(self.time_current)
        progress_layout.addWidget(self.waveform)
        progress_layout.addWidget(self.time_total)
        center_control_layout.addLayout(progress_layout)
        center_control_layout.addSpacing(10)
        bottom_layout.addWidget(self.center_control_widget)

        bottom_layout.addStretch()

        self.right_status_widget = QWidget()
        right_status_layout = QHBoxLayout(self.right_status_widget)
        right_status_layout.setContentsMargins(0, 2, 0, 4)
        right_status_layout.setSpacing(18)
        right_status_layout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        device_col = QVBoxLayout()
        device_col.setContentsMargins(0, 0, 0, 0)
        device_col.setSpacing(2)
        device_col.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.speaker_btn = HoverIconButton(icon_size=36)
        self.speaker_btn.set_icon_from_path(self.output_volume.icon_speaker_path, "🔊")
        self.speaker_btn.clicked.connect(self.output_volume.show_output_device_menu)

        self.device_name_label = QLabel(self.output_volume.current_device_name)
        self.device_name_label.setFont(QFont("Microsoft YaHei", 8))
        self.device_name_label.setStyleSheet("color: #6E6E73;")
        self.device_name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        device_col.addWidget(self.speaker_btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        device_col.addWidget(self.device_name_label, alignment=Qt.AlignmentFlag.AlignHCenter)

        volume_row = QHBoxLayout()
        volume_row.setContentsMargins(0, 0, 0, 0)
        volume_row.setSpacing(6)
        volume_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.volume_btn = HoverIconButton(icon_size=34)
        self.volume_btn.set_icon_from_path(self.output_volume.icon_volume_path, "🔉")
        self.volume_btn.clicked.connect(self.output_volume.show_volume_slider_popup)

        self.volume_label = QLabel("100")
        self.volume_label.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        self.volume_label.setStyleSheet("color: #6E6E73;")
        self.volume_label.setFixedWidth(34)
        self.volume_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        volume_row.addWidget(self.volume_btn)
        volume_row.addWidget(self.volume_label)

        right_status_layout.addLayout(device_col)
        right_status_layout.addLayout(volume_row)
        bottom_layout.addWidget(self.right_status_widget)
        global_layout.addWidget(self.bottom_panel)
        self.setLayout(global_layout)

    def showEvent(self, event):
        """窗口首次显示或从最小化/隐藏恢复时同步背景图层尺寸与模糊背景"""
        super().showEvent(event)
        self._sync_stage_background_layer()
        self.visual_media.refresh_blur_if_paused(self.is_playing)

    def resizeEvent(self, event):
        """窗口尺寸变化时自适应调整背景、封面、底栏与左右信息区比例"""
        super().resizeEvent(event)
        w = self.width()
        h = self.height()

        self._sync_stage_background_layer()

        cover_size = min(int(w * 0.42), int(h * 0.50))
        if cover_size < 170:
            cover_size = 170
        self.big_cover.setFixedSize(cover_size, cover_size)

        panel_height = int(h * 0.15)
        if panel_height > 125:
            panel_height = 125
        if panel_height < 96:
            panel_height = 96
        self.bottom_panel.setFixedHeight(panel_height)

        thumb_size = int(panel_height * 0.62)
        self.cover_label.setFixedSize(thumb_size, thumb_size)

        self.center_control_widget.setFixedWidth(int(w * 0.45))
        self.left_meta_widget.setFixedWidth(int(w * 0.22))
        self.right_status_widget.setFixedWidth(int(w * 0.25))

        self.visual_media.refresh_blur_if_paused(self.is_playing)

    def wheelEvent(self, event):
        """在右侧音量区域滚动鼠标滚轮实时调节音量"""
        pos_in_right = self.right_status_widget.mapFrom(self, event.position().toPoint())
        if self.right_status_widget.rect().contains(pos_in_right):
            dy = event.angleDelta().y()
            if dy != 0:
                step = 2 if dy > 0 else -2
                self.output_volume.adjust_volume_by_delta(step)
                event.accept()
                return
        super().wheelEvent(event)

    def _on_status_changed(self, text: str):
        """后端连接状态回调占位"""
        pass