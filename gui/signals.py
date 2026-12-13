# gui/signals.py
from PyQt6.QtCore import QObject, pyqtSignal


class RoonSignals(QObject):
    """后端与主界面跨线程通信信号总线"""

    status_changed = pyqtSignal(str)
    track_changed = pyqtSignal(str, str, str)  # 歌名, 歌手, 封面 URL
    progress_changed = pyqtSignal(int, int)     # 当前秒数, 总时长秒数
    state_changed = pyqtSignal(bool)            # 播放状态联动信号
    lyrics_loaded = pyqtSignal(dict)            # 外部歌词分发通路
    library_summary_loaded = pyqtSignal(dict)   # 曲库统计数字（artists/albums/tracks/composers）
    recent_activity_loaded = pyqtSignal(str, list)  # tab_key ("played" / "added"), 条目列表
    subitems_loaded = pyqtSignal(str, list)     # parent_title, 子元素列表[cite: 16]