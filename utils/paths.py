# utils/paths.py
import os
import sys
from pathlib import Path


def resolve_project_root() -> Path:
    """获取项目根目录（源码运行返回 ROONSHOW 根目录，打包运行返回解压/可执行文件所在目录）"""
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resolve_assets_dir() -> Path:
    """兼容源码运行与 PyInstaller 打包运行时的 assets 目录路径"""
    root = resolve_project_root()
    bundled_assets = root / "assets"
    if bundled_assets.exists():
        return bundled_assets
    return Path(__file__).resolve().parent.parent / "assets"


def resolve_token_file(filename: str = "roon_token.txt") -> Path:
    """解析 Roon 授权 token 持久化路径（打包状态下写入可执行文件同级目录，避免写入只读临时目录）"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / filename
    return Path(__file__).resolve().parent.parent / filename


def set_windows_app_id(app_id: str = "BoxTeam.RoonShowConductorPanel.1.0") -> None:
    """设置 Windows 独立 AppUserModelID，避免任务栏图标合并到默认 Python 解释器"""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass