# gui/controllers/playback_sync.py
import time


class PlaybackSyncController:
    """管理播放状态、本地时间插值、跳转锁定与 Zone 快照同步"""

    def __init__(self, window):
        self.window = window
        self.is_playing = False
        self.last_track_id = ""

        # 本地时间插值、快照校准与跳转锁定状态
        self.current_length_sec = 0
        self.base_seek_sec = 0.0
        self.last_sync_monotonic = None
        self.last_raw_seek_sec = None
        self.last_rendered_sec = -1
        self.seek_lock_until = 0.0
        self.pending_seek_target = None
        self.play_icon_lock_until = 0.0

    def reset_interpolation(self, seek_sec: float = 0.0, length_sec: int = 0, playing: bool = False):
        """重置时间插值锚点与跳转锁状态"""
        clean_seek = max(0.0, float(seek_sec))
        self.base_seek_sec = clean_seek
        self.current_length_sec = max(0, int(length_sec))
        self.last_raw_seek_sec = clean_seek
        self.last_sync_monotonic = time.monotonic() if playing else None
        self.last_rendered_sec = -1
        self.seek_lock_until = 0.0
        self.pending_seek_target = None

    def get_interpolated_sec(self, is_playing: bool, now_mono: float) -> float:
        """获取当前精确秒数（播放时单调向前插值，暂停时冻结）"""
        if is_playing and self.last_sync_monotonic is not None:
            cur = self.base_seek_sec + max(0.0, now_mono - self.last_sync_monotonic)
        else:
            cur = self.base_seek_sec
        if self.current_length_sec > 0:
            cur = min(cur, float(self.current_length_sec))
        return max(0.0, cur)

    def prepare_for_device_switch(self):
        """切换音频输出设备前重置曲目缓存与时间插值"""
        self.last_track_id = ""
        self.reset_interpolation(seek_sec=0.0, length_sec=0, playing=False)

    def clear_for_disconnected_device(self):
        """音频设备掉线时清空播放进度与曲目状态"""
        self.last_track_id = ""
        self.is_playing = False
        self.update_play_button_icon(False)
        self.reset_interpolation(seek_sec=0.0, length_sec=0, playing=False)
        self.window.time_current.setText("0:00")
        self.window.time_total.setText("0:00")
        self.window.waveform.set_progress(0, 0)
        self.window.track_label.setText("未在播放")
        self.window.album_label.setText("当前音频设备已离线")
        self.window.visual_media.clear_cover_and_reset_visuals()

    def update_play_button_icon(self, playing: bool):
        """更新播放/暂停按钮图标及已打开设备列表的频谱状态"""
        self.is_playing = bool(playing)
        if hasattr(self.window, "status_dot"):
            self.window.status_dot.set_playing(self.is_playing)
        if self.is_playing:
            self.window.play_btn.set_icon_from_path(self.window.icon_pause_path, "⏸")
        else:
            self.window.play_btn.set_icon_from_path(self.window.icon_play_path, "▶")
        self.window.output_volume.sync_dialog_playing_state(self.is_playing)

    def on_playpause_clicked(self):
        """点击播放/暂停：冻结或重新锚定当前秒数，并同步设备列表频谱状态"""
        now_mono = time.monotonic()
        next_playing = not self.is_playing
        self.play_icon_lock_until = now_mono + 1.2

        frozen_sec = self.get_interpolated_sec(self.is_playing, now_mono)
        self.base_seek_sec = frozen_sec
        self.last_sync_monotonic = now_mono if next_playing else None
        self.last_rendered_sec = -1
        self.update_play_button_icon(next_playing)
        self.window.control_callback("playpause")

    def reset_current_track_to_start(self):
        """短按返回当前曲目开头时：强制将波形进度、红线游标、时间文本与本地插值归零"""
        now_mono = time.monotonic()
        self.base_seek_sec = 0.0
        self.last_raw_seek_sec = 0.0
        self.last_sync_monotonic = now_mono if self.is_playing else None
        self.last_rendered_sec = -1
        self.pending_seek_target = 0.0
        self.seek_lock_until = now_mono + 3.5

        self.window.waveform._progress = 0.0
        if self.current_length_sec > 0:
            self.refresh_progress_and_lyrics(0, self.current_length_sec)
        else:
            self.window.time_current.setText("0:00")
            self.window.waveform.set_progress(0, 0)
        self.window.waveform.update()

    def on_prev_short_clicked(self):
        """短按返回键：立即将本地进度条归零并通知后端回退本曲开头"""
        self.reset_current_track_to_start()
        self.window.control_callback("previous_short")

    def on_prev_long_pressed(self):
        """长按返回键：通知后端切换到上一首"""
        self.window.control_callback("previous_long")

    def on_waveform_scrub(self, target_sec: int):
        """拖动/点击时即时预览进度与时间，并推迟旧快照覆盖"""
        now_mono = time.monotonic()
        max_sec = self.current_length_sec if self.current_length_sec > 0 else target_sec
        target_f = float(max(0, min(target_sec, max_sec)))
        self.pending_seek_target = target_f
        self.seek_lock_until = now_mono + 4.5
        self.base_seek_sec = target_f
        self.last_sync_monotonic = now_mono if self.is_playing else None
        self.last_rendered_sec = int(target_f)

        if self.current_length_sec > 0:
            self.update_time_and_lyrics_only(int(target_f), self.current_length_sec)
            self.window.waveform.set_progress(int(target_f), self.current_length_sec)

    def on_waveform_seek_commit(self, target_sec: int):
        """确认跳转秒数：锚定本地位置并发送 seek 指令"""
        now_mono = time.monotonic()
        max_sec = self.current_length_sec if self.current_length_sec > 0 else target_sec
        target_f = float(max(0, min(target_sec, max_sec)))
        self.pending_seek_target = target_f
        self.seek_lock_until = now_mono + 4.5
        self.base_seek_sec = target_f
        self.last_sync_monotonic = now_mono if self.is_playing else None
        self.last_rendered_sec = int(target_f)

        if self.current_length_sec > 0:
            self.refresh_progress_and_lyrics(int(target_f), self.current_length_sec)

        backend = self.window.backend
        if backend and hasattr(backend, "seek"):
            try:
                backend.seek(int(target_f))
            except Exception:
                pass

    def update_time_and_lyrics_only(self, current_sec: int, total_sec: int):
        """仅刷新当前时间文本与歌词高亮位置（用于拖动预览阶段）"""
        self.window.time_current.setText(f"{current_sec // 60}:{current_sec % 60:02d}")
        self.window.time_total.setText(f"{total_sec // 60}:{total_sec % 60:02d}")
        self.window.visual_media.highlight_lyrics_at(current_sec)

    def refresh_progress_and_lyrics(self, current_sec: int, total_sec: int):
        """刷新时间文本、歌词高亮与波形进度"""
        if total_sec <= 0:
            return
        self.update_time_and_lyrics_only(current_sec, total_sec)
        self.window.waveform.set_progress(current_sec, total_sec)

    def poll_once(self):
        """定时脉冲轮询：同步设备/音量，并从匹配 zone 提取播放状态、曲目、封面与插值进度"""
        backend = self.window.backend
        if not backend:
            return

        if self.window.waveform.is_dragging:
            return

        has_device = self.window.output_volume.sync_from_backend(force=False)
        if not has_device:
            self.clear_for_disconnected_device()
            return

        active_oid = self.window.output_volume.current_output_id
        active_zid = self.window.output_volume.current_zone_id

        # 优先按当前绑定 output_id 在 roon.zones 中定位最新 zone，未直接命中时兜底查找带 now_playing 或首个 zone
        zones = getattr(backend.roon, "zones", None)
        zone = None
        if isinstance(zones, dict) and active_oid:
            for zid, z_info in zones.items():
                if not isinstance(z_info, dict):
                    continue
                for out in z_info.get("outputs", []):
                    if isinstance(out, dict) and str(out.get("output_id")) == str(active_oid):
                        zone = z_info
                        active_zid = zid
                        self.window.output_volume.current_zone_id = zid
                        break
                if zone:
                    break

        if not zone and isinstance(zones, dict) and zones:
            for zid, z_info in zones.items():
                if isinstance(z_info, dict) and z_info.get("now_playing"):
                    zone = z_info
                    active_zid = zid
                    self.window.output_volume.current_zone_id = zid
                    break
            if not zone:
                first_zid = next(iter(zones.keys()))
                active_zid = first_zid
                self.window.output_volume.current_zone_id = first_zid
                zone = zones[first_zid]

        if not zone:
            zone = backend.shared_zone_data

        if not active_oid or not zone:
            return

        if isinstance(zones, dict) and active_zid and active_zid not in zones:
            self.clear_for_disconnected_device()
            return

        now_mono = time.monotonic()

        state = zone.get("state")
        is_playing = state == "playing"
        prev_playing = self.is_playing

        if now_mono >= self.play_icon_lock_until:
            if is_playing != prev_playing:
                self.window.signals.state_changed.emit(is_playing)
            else:
                self.window.output_volume.sync_dialog_playing_state(is_playing)

        now = zone.get("now_playing")
        if isinstance(now, dict) and now:
            one_line = now.get("one_line") or {}
            two_line = now.get("two_line") or {}
            line1 = one_line.get("line1") or two_line.get("line1") or ""
            line2 = one_line.get("line2") or two_line.get("line2") or ""
            image_key = now.get("image_key", "")

            if not line1 and not line2:
                line1 = "未知曲目"
                line2 = "未知歌手"

            clean_title = line1.split(" - ", 1)[0].strip() if " - " in line1 else (line1 or "未知曲目")
            clean_artist = (
                line2
                if line2
                else ("未知歌手" if " - " not in line1 else line1.split(" - ", 1)[1].strip())
            )

            track_id = f"{clean_title}_{clean_artist}_{image_key}"
            track_changed = track_id != self.last_track_id

            raw_seek = None
            seek_pos = now.get("seek_position")
            if seek_pos is not None:
                try:
                    raw_seek = max(0.0, float(seek_pos))
                except Exception:
                    raw_seek = None

            length_val = now.get("length")
            if length_val is not None:
                try:
                    self.current_length_sec = max(0, int(float(length_val)))
                except Exception:
                    pass

            if track_changed:
                self.last_track_id = track_id
                self.window.track_label.setText(clean_title)
                self.window.album_label.setText(f"演出者包括: {clean_artist}")
                self.window.waveform.set_track_seed(track_id)
                self.reset_interpolation(
                    seek_sec=raw_seek if raw_seek is not None else 0.0,
                    length_sec=self.current_length_sec,
                    playing=is_playing,
                )

                img_url_meta = (
                    f"http://{backend.roon_host_ip}:{backend.roon_host_port}/api/image/{image_key}"
                    if image_key and backend.roon_host_ip and backend.roon_host_port
                    else ""
                )
                self.window.signals.track_changed.emit(clean_title, clean_artist, img_url_meta)
            else:
                # 播放/暂停边沿转换：统一冻结当前插值秒数，避免多算或少算
                if is_playing != prev_playing:
                    frozen_sec = self.get_interpolated_sec(prev_playing, now_mono)
                    self.base_seek_sec = frozen_sec
                    self.last_sync_monotonic = now_mono if is_playing else None

                in_seek_lock = now_mono < self.seek_lock_until

                if raw_seek is not None:
                    if is_playing:
                        if self.last_sync_monotonic is None:
                            self.last_sync_monotonic = now_mono
                        expected_now = self.get_interpolated_sec(True, now_mono)

                        if in_seek_lock and self.pending_seek_target is not None:
                            if self.pending_seek_target <= 0.5:
                                # 目标是回到本曲开头（0 秒）：仅当后端快照确实回到开头附近（<= 2.0s）才解除锁定
                                if raw_seek <= 2.0:
                                    self.seek_lock_until = 0.0
                                    self.pending_seek_target = None
                                    self.base_seek_sec = raw_seek
                                    self.last_sync_monotonic = now_mono
                            elif abs(raw_seek - self.pending_seek_target) <= 3.0:
                                self.seek_lock_until = 0.0
                                self.pending_seek_target = None
                                self.base_seek_sec = raw_seek
                                self.last_sync_monotonic = now_mono
                        elif not in_seek_lock:
                            # 正常播放时单调向前：仅当 raw_seek 明显超前（> 5.0s）或明显回退到开头（< 1.5s 且当前 > 4.0s）时才重锚定
                            if (raw_seek - expected_now > 5.0) or (raw_seek < 1.5 and expected_now > 4.0):
                                self.base_seek_sec = raw_seek
                                self.last_sync_monotonic = now_mono
                        self.last_raw_seek_sec = raw_seek
                    else:
                        self.last_sync_monotonic = None
                        if not in_seek_lock and self.last_raw_seek_sec is not None:
                            if abs(raw_seek - self.last_raw_seek_sec) > 2.0:
                                self.base_seek_sec = raw_seek
                        self.last_raw_seek_sec = raw_seek

            if self.current_length_sec > 0:
                current_sec = int(self.get_interpolated_sec(is_playing, now_mono))
                current_sec = max(0, min(current_sec, self.current_length_sec))
                if current_sec != self.last_rendered_sec:
                    self.last_rendered_sec = current_sec
                    self.window.signals.progress_changed.emit(current_sec, self.current_length_sec)
        else:
            if self.last_track_id != "未在播放":
                self.last_track_id = "未在播放"
                self.window.waveform.set_track_seed("default")
                self.reset_interpolation(seek_sec=0.0, length_sec=0, playing=False)
                self.window.track_label.setText("未在播放")
                self.window.album_label.setText("音频中枢已就绪")
                self.window.visual_media.clear_cover_and_reset_visuals()