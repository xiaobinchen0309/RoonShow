# main.py
import sys
from PyQt6.QtWidgets import QApplication

from gui.main_window import MainWindow
from src.lyric_service import LyricService
from src.roon_backend import RoonBackend
from utils.paths import set_windows_app_id


def main():
    set_windows_app_id()
    app = QApplication(sys.argv)

    # 1. 实例化主图形窗体
    window = MainWindow(control_callback=lambda action: backend.control(action))

    # 2. 实例化第三方网络歌词独立服务，将 GUI 定义的歌词装载发射器传入
    lyric_service = LyricService(lyric_ui_callback=window.signals.lyrics_loaded.emit)

    # 3. 实例化 Roon 后端，传入 4 个基础核心管道及歌词挂载组件
    backend = RoonBackend(
        status_callback=window.signals.status_changed.emit,
        track_callback=window.signals.track_changed.emit,
        progress_callback=window.signals.progress_changed.emit,
        state_callback=window.signals.state_changed.emit,
        lyric_service=lyric_service,
    )

    # 4. 将后端实例挂载在前端物理指针上，并绑定短按回退本曲开头的进度条归零回调
    window.set_backend_hitch(backend)
    backend.on_reset_track_to_start = window.reset_current_track_to_start

    # 5. 驱动底座启动与窗口呈现
    backend.start()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()