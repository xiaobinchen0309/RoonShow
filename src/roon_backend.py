# src/roon_backend.py
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from roonapi import RoonApi, RoonDiscovery

from src.roon_browse_service import RoonBrowseService
from utils.paths import resolve_token_file

TOKEN_FILE = str(resolve_token_file("roon_token.txt"))


class RoonBackend:
    def __init__(
        self,
        status_callback: Callable[[str], None],
        track_callback: Callable[[str, str, str], None],
        progress_callback: Callable[[int, int], None],
        state_callback: Callable[[bool], None],
        lyric_service: Any,
        library_summary_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        recent_activity_callback: Optional[Callable[[str, List[Dict[str, Any]]], None]] = None,
    ):
        self.status_callback = status_callback
        self.track_callback = track_callback
        self.progress_callback = progress_callback
        self.state_callback = state_callback
        self.lyric_service = lyric_service
        self.library_summary_callback = library_summary_callback
        self.recent_activity_callback = recent_activity_callback

        self.roon: Optional[RoonApi] = None
        self.output_id: Optional[str] = None
        self.zone_id: Optional[str] = None
        self.roon_host_ip: Optional[str] = None
        self.roon_host_port: Optional[int] = None

        # 短按返回当前曲目开头时由主窗口注入的进度条/插值归零回调
        self.on_reset_track_to_start: Optional[Callable[[], None]] = None

        # 共享内存数据槽，供前端 QTimer 无阻塞读取
        self.shared_zone_data: Optional[Dict[str, Any]] = None
        self.browse_service = RoonBrowseService(self)

        self.appinfo = {
            "extension_id": "roon_show_conductor_panel",
            "display_name": "ROON大屏控制端",
            "display_version": "1.0.0",
            "publisher": "BoxTeam",
            "email": "box@conductor.com",
            "required_services": [
                "com.roonlabs.transport:2",
                "com.roonlabs.image:1",
                "com.roonlabs.browse:1",
            ],
            "optional_services": [],
            "provided_services": [],
        }

    def start(self):
        """启动全平台通用后台守护线程"""
        threading.Thread(target=self._connect_and_listen, daemon=True).start()

    def _connect_and_listen(self):
        self.status_callback("正在启动标准套件深度检索...")
        host, port = None, 9330
        try:
            discover = RoonDiscovery(None)
            for _attempt in range(1, 6):
                servers = discover.all()
                if servers:
                    host, port = servers[0]
                    break
                time.sleep(0.5)
            discover.stop()
        except Exception:
            pass

        if not host:
            self.status_callback("连接失败: SOOD 检索超时")
            return

        token = None
        if os.path.exists(TOKEN_FILE):
            try:
                with open(TOKEN_FILE, "r", encoding="utf-8") as f:
                    token = f.read().strip()
            except Exception:
                pass

        try:
            self.roon = RoonApi(self.appinfo, token=token, host=host, port=port)
            self.roon_host_ip = host
            self.roon_host_port = port
        except Exception:
            pass

        while True:
            if self.roon and self.roon.token:
                try:
                    token_parent = os.path.dirname(TOKEN_FILE)
                    if token_parent:
                        os.makedirs(token_parent, exist_ok=True)
                    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
                        f.write(self.roon.token)
                    break
                except Exception:
                    pass
            time.sleep(1)

        self.status_callback("连接成功")
        while not self.roon.zones:
            time.sleep(1)

        outputs = self.get_outputs()
        if outputs:
            self.output_id = outputs[0][0]
            self.zone_id = outputs[0][2]
        else:
            self.zone_id = list(self.roon.zones.keys())[0]
            zone = self.roon.zones[self.zone_id]
            if zone.get("outputs"):
                self.output_id = zone["outputs"][0]["output_id"]

        # 连接就绪后在后台异步拉取曲库统计与首页列表（播放列表 & 发现）
        threading.Thread(target=self.refresh_home_library_data, daemon=True).start()

        self._playback_loop()

    # =========================================================================
    # 首页曲库统计、播放列表与随机发现委托入口
    # =========================================================================

    def refresh_recent_tab(self, tab_key: str):
        """按需刷新指定标签（'playlists' 或 'discover'）的列表"""
        self.browse_service.refresh_recent_tab(tab_key)

    def refresh_home_library_data(self):
        """抓取并推送 Hi, ROON 首页的统计数字与播放列表 / 发现列表"""
        self.browse_service.refresh_home_library_data()

    # =========================================================================
    # 原有 Zone / Transport / Volume 同步与控制逻辑
    # =========================================================================

    def _find_zone_for_output(self, output_id):
        """在 roon.zones 中查找包含指定 output_id 的 zone 字典及 zone_id"""
        if not self.roon or not output_id or not isinstance(getattr(self.roon, "zones", None), dict):
            return None, None
        for zid, z_info in list(self.roon.zones.items()):
            if not isinstance(z_info, dict):
                continue
            for out in z_info.get("outputs", []):
                if isinstance(out, dict) and str(out.get("output_id")) == str(output_id):
                    return zid, z_info
        return None, None

    def _playback_loop(self):
        logged_once = False
        while True:
            try:
                if self.roon:
                    if not self.output_id:
                        outputs = self.get_outputs()
                        if outputs:
                            self.output_id = outputs[0][0]
                            self.zone_id = outputs[0][2]

                    if self.output_id:
                        zid, found_zone = self._find_zone_for_output(self.output_id)
                        if zid:
                            self.zone_id = zid
                        if not found_zone and self.zone_id and isinstance(getattr(self.roon, "zones", None), dict):
                            found_zone = self.roon.zones.get(self.zone_id)

                        if found_zone:
                            self.shared_zone_data = found_zone

                    if not logged_once and getattr(self.roon, "outputs", None):
                        logged_once = True
                        zones_snapshot = getattr(self.roon, "zones", {}) or {}
                        print(
                            f"[Diag] output_id={self.output_id}, zone_id={self.zone_id}, "
                            f"outputs={list(self.roon.outputs.keys())}, zones_keys={list(zones_snapshot.keys())}",
                            flush=True,
                        )
                        for k, v in zones_snapshot.items():
                            if isinstance(v, dict):
                                np = v.get("now_playing") or {}
                                print(
                                    f"[Diag Zone {k}] state={v.get('state')}, "
                                    f"out_ids={[o.get('output_id') for o in v.get('outputs', []) if isinstance(o, dict)]}, "
                                    f"np_keys={list(np.keys()) if isinstance(np, dict) else type(np)}",
                                    flush=True,
                                )
            except Exception as e:
                print(f"[Diag Loop Error] {e}", flush=True)
            time.sleep(0.1)

    def _resolve_zone_id_for_output(self, output_id=None):
        oid = output_id or self.output_id
        zid, _ = self._find_zone_for_output(oid)
        return zid or self.zone_id

    @staticmethod
    def _parse_volume_dict(vol_obj):
        """从 Roon volume 字典中解析 0-100 音量值与静音状态"""
        if not isinstance(vol_obj, dict):
            return None, False
        is_muted = bool(vol_obj.get("is_muted", False))
        raw_val = vol_obj.get("value")
        if raw_val is None:
            return None, is_muted
        try:
            val = float(raw_val)
        except Exception:
            return None, is_muted

        v_min = vol_obj.get("min")
        v_max = vol_obj.get("max")
        if v_min is not None and v_max is not None:
            try:
                f_min = float(v_min)
                f_max = float(v_max)
                if f_max > f_min:
                    pct = (val - f_min) / (f_max - f_min) * 100.0
                    return max(0, min(100, int(round(pct)))), is_muted
            except Exception:
                pass

        return max(0, min(100, int(round(val)))), is_muted

    def _extract_volume_from_output_dict(self, info: dict, oid: str, zid):
        """从 output 字典与对应 zone 的 output 项中提取音量与静音状态"""
        vol_val, is_muted = self._parse_volume_dict(info.get("volume") if isinstance(info, dict) else None)

        if zid and self.roon and isinstance(getattr(self.roon, "zones", None), dict):
            z_info = self.roon.zones.get(zid)
            if isinstance(z_info, dict):
                for z_out in z_info.get("outputs", []):
                    if isinstance(z_out, dict) and str(z_out.get("output_id")) == str(oid):
                        z_vol, z_muted = self._parse_volume_dict(z_out.get("volume"))
                        if z_vol is not None:
                            vol_val = z_vol
                        is_muted = bool(z_muted or is_muted)
                        break

        return vol_val, is_muted

    def _get_current_seek_sec(self) -> float:
        """读取当前共享 zone 快照中的播放秒数"""
        if isinstance(self.shared_zone_data, dict):
            np = self.shared_zone_data.get("now_playing") or {}
            if isinstance(np, dict):
                try:
                    return max(0.0, float(np.get("seek_position") or 0.0))
                except Exception:
                    return 0.0
        return 0.0

    def _send_playback_action(self, action):
        """向当前绑定 zone 或 output 发送播放控制指令"""
        if self.roon and self.output_id:
            target_id = self._resolve_zone_id_for_output(self.output_id) or self.output_id
            for tid in (target_id, self.output_id):
                if not tid:
                    continue
                try:
                    self.roon.playback_control(tid, action)
                    return
                except Exception:
                    continue

    def control(self, action):
        """处理前端播放控制：区分返回键短按（回本曲开头）与长按（切上一首）"""
        if action == "previous_short":
            if callable(self.on_reset_track_to_start):
                self.on_reset_track_to_start()
            if self._get_current_seek_sec() > 2.0:
                self.seek(0)
            else:
                self._send_playback_action("previous")
            return

        if action == "previous_long":
            self._send_playback_action("previous")
            return

        if action == "previous":
            if callable(self.on_reset_track_to_start):
                self.on_reset_track_to_start()
            self._send_playback_action("previous")
            return

        self._send_playback_action(action)

    def seek(self, seconds):
        if self.roon and self.output_id:
            target = max(0, int(seconds))
            target_id = self._resolve_zone_id_for_output(self.output_id) or self.output_id
            for args in (
                (target_id, target, "absolute"),
                (target_id, "absolute", target),
                (self.output_id, target, "absolute"),
                (self.output_id, target),
            ):
                try:
                    self.roon.seek(*args)
                    return
                except Exception:
                    continue

    def get_outputs(self):
        """返回所有可用音频输出设备列表: [(output_id, display_name, zone_id, volume_value, state, is_muted), ...]"""
        result = []
        if not self.roon:
            return result

        raw_outputs = getattr(self.roon, "outputs", None)
        items = []
        if isinstance(raw_outputs, dict):
            items = list(raw_outputs.items())
        elif isinstance(raw_outputs, (list, tuple)):
            for idx, item in enumerate(raw_outputs):
                if isinstance(item, dict):
                    oid = item.get("output_id") or item.get("id") or str(idx)
                    items.append((oid, item))

        for oid, info in items:
            if not isinstance(info, dict):
                continue
            oid_str = str(oid)
            name = info.get("display_name") or info.get("name") or oid_str
            zid = info.get("zone_id") or self._resolve_zone_id_for_output(oid_str)

            state = "stopped"
            if zid and isinstance(getattr(self.roon, "zones", None), dict) and zid in self.roon.zones:
                z_info = self.roon.zones[zid]
                if isinstance(z_info, dict):
                    state = z_info.get("state", "stopped")

            vol_val, is_muted = self._extract_volume_from_output_dict(info, oid_str, zid)
            result.append((oid_str, str(name), zid, vol_val, state, is_muted))

        return result

    def select_output(self, output_id, zone_id=None):
        """切换当前控制的音频输出设备并同步对应 zone 快照"""
        if not output_id:
            return False
        self.output_id = str(output_id)
        found_zid, found_zone = self._find_zone_for_output(self.output_id)
        resolved_zid = zone_id or found_zid or self.zone_id
        if resolved_zid:
            self.zone_id = resolved_zid

        if found_zone:
            self.shared_zone_data = found_zone
        elif self.roon and self.zone_id and isinstance(getattr(self.roon, "zones", None), dict):
            self.shared_zone_data = self.roon.zones.get(self.zone_id)

        if self.roon:
            for attr_name in ("set_zone", "select_zone", "set_output"):
                fn = getattr(self.roon, attr_name, None)
                if callable(fn):
                    try:
                        fn(self.zone_id if "zone" in attr_name else self.output_id)
                        break
                    except Exception:
                        pass
        return True

    def _get_current_output_volume(self):
        if self.roon and self.output_id:
            raw_outputs = getattr(self.roon, "outputs", None)
            info = raw_outputs.get(self.output_id) if isinstance(raw_outputs, dict) else {}
            zid = self._resolve_zone_id_for_output(self.output_id)
            vol_val, _ = self._extract_volume_from_output_dict(info or {}, str(self.output_id), zid)
            return vol_val
        return None

    def change_volume(self, delta):
        if not self.roon or not self.output_id:
            return False
        step = int(delta)
        if step == 0:
            return True

        if hasattr(self.roon, "change_volume_percent") and callable(self.roon.change_volume_percent):
            try:
                self.roon.change_volume_percent(self.output_id, step)
                return True
            except Exception as e:
                print(f"[RoonBackend] change_volume_percent({self.output_id}, {step}) 失败: {e}")
        return False

    def set_volume(self, target_vol):
        if not self.roon or not self.output_id:
            return False
        target = max(0, min(100, int(target_vol)))

        if hasattr(self.roon, "set_volume_percent") and callable(self.roon.set_volume_percent):
            try:
                self.roon.set_volume_percent(self.output_id, target)
                return True
            except Exception as e:
                print(f"[RoonBackend] set_volume_percent({self.output_id}, {target}) 失败: {e}")

        cur_vol = self._get_current_output_volume()
        if cur_vol is not None:
            delta = target - cur_vol
            if delta == 0:
                return True
            return self.change_volume(delta)

        return False

    def toggle_mute(self, mute: bool):
        if not self.roon or not self.output_id:
            return False
        mute_fn = getattr(self.roon, "mute", None)
        if callable(mute_fn):
            try:
                mute_fn(self.output_id, bool(mute))
                return True
            except Exception as e:
                print(f"[RoonBackend] mute({self.output_id}, {bool(mute)}) 失败: {e}", flush=True)
        return False