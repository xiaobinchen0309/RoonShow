# src/lyric_service.py
import threading
from src.lyric_fetcher import LyricFetcher

class LyricService:
    def __init__(self, lyric_ui_callback):
        """
        :param lyric_ui_callback: 接收解析后歌词字典传给 PyQt 主界面的回调
        """
        self.lyric_ui_callback = lyric_ui_callback

    def fetch_lyrics_async(self, title, artist):
        """异步通道线程启动器"""
        threading.Thread(target=self._run_fetch, args=(title, artist), daemon=True).start()

    def _run_fetch(self, title, artist):
        # 执行云端提取
        lyrics = LyricFetcher.fetch_lrc(title, artist)
        
        # 如果网络没搜到，自动下发保底占位符，防止界面死锁
        if not lyrics:
            lyrics = {
                0: f"《{title}》",
                2: f"演出者: {artist}",
                4: "--- 暂无局域网或云端同步歌词数据 ---"
            }
        
        # 安全扔回给 GUI 刷新画卷
        self.lyric_ui_callback(lyrics)
