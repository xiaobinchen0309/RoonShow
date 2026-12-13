# gui/controllers/output_volume.py
import time
from pathlib import Path
from PyQt6.QtCore import QPoint, QTimer
from PyQt6.QtWidgets import QApplication

from gui.widgets.device_dialog import RoonDeviceSelectorDialog
from gui.widgets.volume_popup import VolumeSliderPopup


class OutputVolumeController:
    """管理音频输出设备切换、音量与静音同步及对应弹出控制框"""

    def __init__(self, window, assets_dir: Path):
        self.window = window
        self.icon_speaker_path = assets_dir / "default_speaker.png"
        self.icon_volume_path = assets_dir / "volume_large_icon.png"
        self.icon_volume_low_path = assets_dir / "volume_large_icon_low.png"
        self.icon_volume_mute_path = assets_dir / "volume_large_mute_icon.png"

        self.current_output_id = None
        self.current_zone_id = None
        self.current_device_name = "System Output"
        self.current_volume = 100
        self.is_muted = False
        self._pre_mute_volume = 60
        self._last_volume_icon_tier = None
        self.volume_lock_until = 0.0

        self._volume_popup = None
        self._device_dialog = None

    def bind_initial_output(self, output_id):
        """绑定初始输出设备 ID"""
        if output_id:
            self.current_output_id = output_id

    def get_available_outputs(self):
        """获取可用音频设备列表"""
        backend = self.window.backend
        if backend and hasattr(backend, "get_outputs"):
            try:
                items = backend.get_outputs()
                if items:
                    return items
            except Exception:
                pass
        return []

    def mark_disconnected(self):
        """设备掉线时复位设备状态与音量显示"""
        self.current_output_id = None
        self.current_zone_id = None
        self.current_device_name = "无可用设备"
        self.window.device_name_label.setText(self.current_device_name)

    def sync_dialog_playing_state(self, playing: bool):
        """若设备列表弹窗正打开，同步其中设备行的播放状态与频谱"""
        if self._device_dialog and self._device_dialog.isVisible():
            self._device_dialog.sync_playing_state(self.current_output_id, playing)

    def show_output_device_menu(self):
        """点击当前音频设备图标时，在主窗口内安全弹出高度自适应的设备列表（与音量弹窗互斥）"""
        if self._volume_popup and self._volume_popup.isVisible():
            self._volume_popup.close()

        if self._device_dialog and self._device_dialog.isVisible():
            self._device_dialog.close()
            return

        outputs = self.get_available_outputs()
        active_oid = self.current_output_id or getattr(self.window.backend, "output_id", None)

        win_top_left = self.window.mapToGlobal(QPoint(0, 0))
        btn_top_left = self.window.speaker_btn.mapToGlobal(QPoint(0, 0))
        bottom_panel_top_y = self.window.bottom_panel.mapToGlobal(QPoint(0, 0)).y()

        available_above_panel = max(140, bottom_panel_top_y - win_top_left.y() - 12)
        dialog = RoonDeviceSelectorDialog(
            outputs, active_oid, self.icon_speaker_path, max_popup_height=available_above_panel, parent=self.window
        )
        dialog.device_chosen.connect(self._on_device_item_chosen)
        self._device_dialog = dialog

        win_right = win_top_left.x() + self.window.width() - 12
        win_left = win_top_left.x() + 12
        target_x = btn_top_left.x() + self.window.speaker_btn.width() // 2 - dialog.width() // 2
        target_x = max(win_left, min(target_x, win_right - dialog.width()))

        target_y = bottom_panel_top_y - dialog.height() - 6
        target_y = max(win_top_left.y() + 8, target_y)

        screen = QApplication.screenAt(btn_top_left) or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            target_x = max(avail.left() + 8, min(target_x, avail.right() - dialog.width() - 8))
            target_y = max(avail.top() + 8, min(target_y, avail.bottom() - dialog.height() - 8))

        dialog.move(target_x, target_y)
        dialog.show()
        dialog.raise_()
        dialog.sync_playing_state(active_oid, self.window.is_playing)

    def _on_device_item_chosen(self, item):
        """响应设备列表选中项"""
        oid, name, zid, vol, _ = item[:5]
        muted = bool(item[5]) if len(item) > 5 else False
        self._on_select_output_device(oid, name, zid, vol, muted)

    def _on_select_output_device(self, output_id, name, zone_id, vol, is_muted=False):
        """切换当前控制的音频设备并立即触发状态与曲目刷新"""
        self.current_output_id = output_id
        self.current_zone_id = zone_id
        self.current_device_name = name
        self.window.device_name_label.setText(name)
        self.window.playback_sync.prepare_for_device_switch()

        if vol is not None:
            self._apply_volume_ui(int(vol), is_muted=is_muted, force_icon=True)
        else:
            self.is_muted = bool(is_muted)
            self._update_volume_icon_state(force=True)

        backend = self.window.backend
        if backend and hasattr(backend, "select_output"):
            try:
                backend.select_output(output_id, zone_id)
            except Exception:
                pass
        elif backend:
            backend.output_id = output_id

        QTimer.singleShot(50, self.window.playback_sync.poll_once)

    def sync_from_backend(self, force: bool = False) -> bool:
        """同步当前音频设备名称、音量与静音状态；若无可用设备则返回 False 供主窗口复位"""
        backend = self.window.backend
        if not backend:
            return True

        now_mono = time.monotonic()
        outputs = self.get_available_outputs()
        target_oid = self.current_output_id or getattr(backend, "output_id", None)

        if not outputs:
            if self.current_output_id is not None or self.current_device_name != "无可用设备":
                self.mark_disconnected()
                return False
            return False

        device_just_recovered = self.current_output_id is None

        matched = None
        for item in outputs:
            if target_oid is not None and str(item[0]) == str(target_oid):
                matched = item
                break

        if matched is None:
            matched = outputs[0]

        oid, name, zid, vol, _ = matched[:5]
        muted = bool(matched[5]) if len(matched) > 5 else False

        if str(self.current_output_id or "") != str(oid):
            self.current_output_id = oid
            if getattr(backend, "output_id", None) != oid:
                backend.output_id = oid

        if zid is not None:
            self.current_zone_id = zid
        if name and name != self.current_device_name:
            self.current_device_name = name
            self.window.device_name_label.setText(name)

        if force or device_just_recovered or now_mono >= self.volume_lock_until:
            if vol is not None:
                vol_clamped = max(0, min(100, int(vol)))
                if vol_clamped != self.current_volume or muted != self.is_muted or force or device_just_recovered:
                    self._apply_volume_ui(
                        vol_clamped, is_muted=muted, force_icon=(force or device_just_recovered)
                    )
            else:
                self.is_muted = muted
                self._update_volume_icon_state(force=(force or device_just_recovered))

        return True

    def _get_volume_icon_tier(self, vol: int, is_muted: bool = False) -> str:
        """返回音量图标档位：mute / low / high"""
        if is_muted or vol <= 0:
            return "mute"
        if vol < 50:
            return "low"
        return "high"

    def _update_volume_icon_state(self, force: bool = False):
        """根据当前音量与静音状态自动切换音量图标"""
        tier = self._get_volume_icon_tier(self.current_volume, self.is_muted)
        if not force and tier == self._last_volume_icon_tier:
            return
        self._last_volume_icon_tier = tier

        if tier == "mute":
            if self.icon_volume_mute_path.exists():
                self.window.volume_btn.set_icon_from_path(self.icon_volume_mute_path, "🔇")
            else:
                self.window.volume_btn.set_icon_from_path(self.icon_volume_path, "🔇")
        elif tier == "low":
            if self.icon_volume_low_path.exists():
                self.window.volume_btn.set_icon_from_path(self.icon_volume_low_path, "🔈")
            else:
                self.window.volume_btn.set_icon_from_path(self.icon_volume_path, "🔈")
        else:
            self.window.volume_btn.set_icon_from_path(self.icon_volume_path, "🔊")

    def _apply_volume_ui(self, vol: int, is_muted: bool = False, force_icon: bool = False):
        """统一更新音量数字、静音状态、弹窗与实时图标"""
        vol_clamped = max(0, min(100, int(vol)))
        if vol_clamped > 0:
            self._pre_mute_volume = vol_clamped
        self.current_volume = vol_clamped
        self.is_muted = bool(is_muted)
        self.window.volume_label.setText(str(self.current_volume))
        self._update_volume_icon_state(force=force_icon)
        if self._volume_popup and self._volume_popup.isVisible():
            self._volume_popup.set_volume_display(self.current_volume, self.is_muted)

    def _send_volume_to_backend(self, target_vol: int, delta: int = 0):
        """向后端下发音量（优先 set_volume，其次按步进 change_volume）"""
        backend = self.window.backend
        if not backend:
            return

        if hasattr(backend, "set_volume") and callable(backend.set_volume):
            try:
                ok = backend.set_volume(target_vol)
                if ok is not False:
                    return
            except Exception as e:
                print(f"[Volume set_volume Error] {e}")

        if delta != 0 and hasattr(backend, "change_volume") and callable(backend.change_volume):
            try:
                backend.change_volume(delta)
            except Exception as e:
                print(f"[Volume change_volume Error] {e}")

    def show_volume_slider_popup(self):
        """点击底栏音量图标弹出滑块步进控制框（与设备列表弹窗互斥）"""
        if self._device_dialog and self._device_dialog.isVisible():
            self._device_dialog.close()

        if self._volume_popup and self._volume_popup.isVisible():
            self._volume_popup.close()
            return

        popup = VolumeSliderPopup(
            initial_vol=self.current_volume,
            is_muted=self.is_muted,
            icon_high=self.icon_volume_path,
            icon_low=self.icon_volume_low_path,
            icon_mute=self.icon_volume_mute_path,
            parent=self.window,
        )
        popup.volume_changed.connect(self._on_popup_volume_changed)
        popup.mute_toggled.connect(self._on_popup_mute_toggled)
        self._volume_popup = popup

        win_top_left = self.window.mapToGlobal(QPoint(0, 0))
        btn_top_left = self.window.volume_btn.mapToGlobal(QPoint(0, 0))
        panel_top_y = self.window.bottom_panel.mapToGlobal(QPoint(0, 0)).y()

        win_right = win_top_left.x() + self.window.width() - 12
        win_left = win_top_left.x() + 12
        target_x = win_right - popup.width()
        target_x = max(win_left, min(target_x, win_right - popup.width()))

        target_y = panel_top_y - popup.height() - 6
        target_y = max(win_top_left.y() + 8, target_y)

        screen = QApplication.screenAt(btn_top_left) or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            target_x = max(avail.left() + 8, min(target_x, avail.right() - popup.width() - 8))
            target_y = max(avail.top() + 8, min(target_y, avail.bottom() - popup.height() - 8))

        popup.move(target_x, target_y)
        popup.show()

    def _on_popup_volume_changed(self, target_vol: int):
        """弹窗滑块或 +/- 步进触发音量变更"""
        now_mono = time.monotonic()
        vol_clamped = max(0, min(100, int(target_vol)))
        delta = vol_clamped - self.current_volume
        self.volume_lock_until = now_mono + 2.5

        backend = self.window.backend
        if self.is_muted and vol_clamped > 0:
            if backend and hasattr(backend, "toggle_mute") and callable(backend.toggle_mute):
                try:
                    backend.toggle_mute(False)
                except Exception as e:
                    print(f"[Volume unmute Error] {e}")

        self._apply_volume_ui(vol_clamped, is_muted=False, force_icon=True)
        if delta != 0:
            self._send_volume_to_backend(vol_clamped, delta=delta)

    def _on_popup_mute_toggled(self):
        """弹窗内静音 / 取消静音"""
        now_mono = time.monotonic()
        self.volume_lock_until = now_mono + 2.5
        next_muted = not self.is_muted

        if next_muted:
            if self.current_volume > 0:
                self._pre_mute_volume = self.current_volume
            self._apply_volume_ui(self.current_volume, is_muted=True, force_icon=True)
        else:
            restore_vol = self._pre_mute_volume if self._pre_mute_volume > 0 else max(self.current_volume, 50)
            self._apply_volume_ui(restore_vol, is_muted=False, force_icon=True)
            self._send_volume_to_backend(restore_vol, delta=restore_vol - self.current_volume)

        backend = self.window.backend
        if backend and hasattr(backend, "toggle_mute") and callable(backend.toggle_mute):
            try:
                backend.toggle_mute(next_muted)
            except Exception as e:
                print(f"[Volume toggle_mute Error] {e}")

    def adjust_volume_by_delta(self, delta: int):
        """滚轮调节音量"""
        now_mono = time.monotonic()
        next_vol = max(0, min(100, self.current_volume + delta))
        actual_delta = next_vol - self.current_volume
        self.volume_lock_until = now_mono + 2.5
        self._apply_volume_ui(next_vol, is_muted=False, force_icon=True)
        if actual_delta != 0:
            self._send_volume_to_backend(next_vol, delta=actual_delta)