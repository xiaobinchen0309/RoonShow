# gui/controllers/visual_media.py
import io
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageFilter
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QImage, QPixmap
from PyQt6.QtWidgets import QLabel


class ImageDownloadThread(QThread):
    """异步下载专辑封面图片的后台线程"""

    download_done = pyqtSignal(bytes)

    def __init__(self, url: str):
        super().__init__()
        self.url = url

    def run(self):
        if not self.url:
            return
        try:
            req = urllib.request.Request(self.url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=3) as response:
                data: bytes = response.read()
                self.download_done.emit(data)
        except Exception:
            pass


class VisualMediaController:
    """管理专辑封面、高斯模糊背景、视图切换与歌词滚动显示"""

    def __init__(self, window: Any, assets_dir: Path):
        self.window = window
        self.assets_dir = assets_dir
        self.default_album_path = self.assets_dir / "display_album_default.png"
        self.default_bg_path = self.assets_dir / "display_bg_default.png"

        self.raw_image_bytes: Optional[bytes] = None
        self.lyrics_dict: Dict[float, str] = {}
        self.lyric_labels: List[Tuple[float, QLabel]] = []
        self._download_threads: List[ImageDownloadThread] = []

    def apply_default_idle_visuals(self):
        """载入或未播放时使用默认背景与默认专辑封面"""
        self.raw_image_bytes = None
        if self.default_bg_path.exists():
            bg_pix = QPixmap(str(self.default_bg_path))
            if not bg_pix.isNull():
                self.window.bg_container.setPixmap(bg_pix)
        else:
            self.window.bg_container.setPixmap(QPixmap())

        self.window.bg_overlay.setStyleSheet("""
            QFrame {
                background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(28, 28, 34, 0.25),
                    stop:1 rgba(18, 18, 22, 0.55));
            }
        """)

        if self.default_album_path.exists():
            album_pix = QPixmap(str(self.default_album_path))
            if not album_pix.isNull():
                self.window.big_cover.setStyleSheet("border-radius: 12px; background-color: transparent;")
                self.window.big_cover.setPixmap(album_pix)
                self.window.cover_label.setPixmap(album_pix)
            else:
                self.window.big_cover.setPixmap(QPixmap())
                self.window.cover_label.setPixmap(QPixmap())
        else:
            self.window.big_cover.setPixmap(QPixmap())
            self.window.cover_label.setPixmap(QPixmap())

        if hasattr(self.window, "_sync_stage_background_layer"):
            self.window._sync_stage_background_layer()

    def clear_cover_and_reset_visuals(self):
        """清空当前封面缩略图并恢复默认空闲背景/封面"""
        self.window.cover_label.setPixmap(QPixmap())
        self.apply_default_idle_visuals()

    def refresh_blur_if_paused(self, is_playing: bool):
        """窗口缩放或显示时，若已有封面字节流则重新生成并铺满模糊背景"""
        if self.raw_image_bytes:
            self.apply_blur_background(self.raw_image_bytes)

    def set_view_mode(self, index: int):
        """直接切换主展示区视图：0 = 大专辑封面视图, 1 = 歌词滚动视图"""
        target = 1 if int(index) == 1 else 0
        self.window.main_stack.setCurrentIndex(target)
        if hasattr(self.window, "now_playing_top_bar"):
            self.window.now_playing_top_bar.set_active_mode(target)

    def apply_blur_background(self, img_bytes: bytes):
        """根据封面字节流生成高斯模糊背景图并铺满播放舞台"""
        try:
            raw_pil = Image.open(io.BytesIO(img_bytes))
            orig_w, orig_h = raw_pil.size
            if orig_w <= 0 or orig_h <= 0:
                return

            base_scale = 220
            if orig_w > orig_h:
                new_w = base_scale
                new_h = max(1, int(base_scale * (orig_h / orig_w)))
            else:
                new_h = base_scale
                new_w = max(1, int(base_scale * (orig_w / orig_h)))

            pil_img = raw_pil.resize((new_w, new_h))
            blurred_pil = pil_img.filter(ImageFilter.GaussianBlur(radius=45))

            byte_arr = io.BytesIO()
            blurred_pil.save(byte_arr, format="JPEG")
            qimg = QImage.fromData(byte_arr.getvalue())
            pix = QPixmap.fromImage(qimg)

            stage_w = self.window.now_playing_stage.width()
            stage_h = self.window.now_playing_stage.height()
            if stage_w > 0 and stage_h > 0:
                pix = pix.scaled(
                    stage_w,
                    stage_h,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )

            self.window.bg_container.setPixmap(pix)
            self.window.bg_overlay.setStyleSheet("background-color: rgba(10, 10, 12, 0.38);")
            if hasattr(self.window, "_sync_stage_background_layer"):
                self.window._sync_stage_background_layer()

        except Exception as e:
            print(f"[Roon Universal Blur Engine Error] {e}")
            self.window.bg_overlay.setStyleSheet("background-color: rgba(14, 14, 16, 0.92);")

    def on_track_changed(self, title: str, artist: str, img_url: str):
        """切歌时重置歌词视图、发起封面下载并请求歌词"""
        for _, label in self.lyric_labels:
            self.window.lyrics_layout.removeWidget(label)
            label.deleteLater()
        self.lyric_labels.clear()

        loading_label = QLabel(f"《{title}》\n\n正从云端检索同步卡拉OK歌词数据...")
        loading_label.setFont(QFont("Microsoft YaHei", 18, QFont.Weight.Medium))
        loading_label.setStyleSheet("color: rgba(255, 255, 255, 0.4); background-color: transparent;")
        loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.window.lyrics_layout.addWidget(loading_label)
        self.lyric_labels.append((0.0, loading_label))

        if img_url:
            self.window.big_cover.setStyleSheet("border-radius: 12px; background-color: transparent;")
            downloader = ImageDownloadThread(img_url)
            downloader.download_done.connect(self._on_cover_downloaded)
            downloader.finished.connect(lambda _checked=False, t=downloader: self._cleanup_downloader(t))
            self._download_threads.append(downloader)
            downloader.start()

            backend = getattr(self.window, "backend", None)
            lyric_service = getattr(backend, "lyric_service", None) if backend else None
            if lyric_service is not None and callable(getattr(lyric_service, "fetch_lyrics_async", None)):
                lyric_service.fetch_lyrics_async(title, artist)
        else:
            self.clear_cover_and_reset_visuals()

    def _cleanup_downloader(self, thread_obj: ImageDownloadThread):
        """清理已结束的封面下载线程引用"""
        if thread_obj in self._download_threads:
            self._download_threads.remove(thread_obj)

    def _on_cover_downloaded(self, img_bytes: bytes):
        """封面下载完成后刷新底栏缩略图、大封面与模糊背景"""
        self.raw_image_bytes = img_bytes
        qimg = QImage.fromData(img_bytes)
        pix = QPixmap.fromImage(qimg)
        self.window.cover_label.setPixmap(pix)
        self.window.big_cover.setPixmap(pix)
        self.apply_blur_background(img_bytes)

    def on_lyrics_loaded(self, lyrics: dict):
        """载入已解析的时间戳歌词字典并构建歌词行控件"""
        self.lyrics_dict = dict(lyrics) if isinstance(lyrics, dict) else {}
        for _, label in self.lyric_labels:
            self.window.lyrics_layout.removeWidget(label)
            label.deleteLater()
        self.lyric_labels.clear()

        for sec in sorted(self.lyrics_dict.keys()):
            text = self.lyrics_dict[sec]
            label = QLabel(text)
            label.setFont(QFont("Microsoft YaHei", 18, QFont.Weight.Medium))
            label.setStyleSheet("color: rgba(255, 255, 255, 0.28); background-color: transparent;")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            self.window.lyrics_layout.addWidget(label)
            self.lyric_labels.append((float(sec), label))

    def highlight_lyrics_at(self, current_sec: int):
        """根据当前播放秒数高亮对应歌词行并滚动到可视区域"""
        last_matched_label: Optional[QLabel] = None
        for sec, label in self.lyric_labels:
            if current_sec >= sec:
                label.setStyleSheet("color: #FFFFFF; font-size: 21px; font-weight: bold; background-color: transparent;")
                last_matched_label = label
            else:
                label.setStyleSheet(
                    "color: rgba(255, 255, 255, 0.28); font-size: 18px; font-weight: normal; background-color: transparent;"
                )

        if last_matched_label is not None:
            self.window.lyrics_scroll.ensureWidgetVisible(last_matched_label, 0, 300)