# test/test_playlist_subitems.py
import inspect
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from roonapi import RoonApi, RoonDiscovery

from src.roon_browse_service import RoonBrowseService
from utils.paths import resolve_token_file


class _DummyBackend:
    """用于隔离测试的轻量后端替身"""
    """测试命令
    $env:ROONSHOW_LIVE_PLAYLIST_SUBITEMS="1"
    python test\test_playlist_subitems.py
    """

    def __init__(self, roon=None, host=None, port=None):
        self.roon = roon
        self.roon_host_ip = host
        self.roon_host_port = port
        self.library_summary_callback = None
        self.recent_activity_callback = None


def _diag_browse_call(roon: Any, opts: Dict[str, Any]) -> None:
    """诊断 RoonApi 浏览方法的签名、同步返回、异常与异步回调表现"""
    print(f"  [DiagBrowse] inspect opts={opts!r}", flush=True)
    if roon is None:
        print("  [DiagBrowse] roon is None", flush=True)
        return

    for fn_name in ("browse_browse", "browse", "browse_load", "load"):
        fn = getattr(roon, fn_name, None)
        if callable(fn):
            try:
                sig = str(inspect.signature(fn))
            except Exception as e:
                sig = f"<signature err: {e}>"
            print(f"  [DiagBrowse] method={fn_name}{sig}", flush=True)

    for fn_name in ("browse_browse", "browse"):
        fn = getattr(roon, fn_name, None)
        if not callable(fn):
            continue

        # 1) 尝试单参数调用
        try:
            direct_res = fn(opts)
            print(f"  [DiagBrowse] {fn_name}(opts) direct -> type={type(direct_res).__name__}, val={direct_res!r}", flush=True)
        except Exception as e:
            print(f"  [DiagBrowse] {fn_name}(opts) direct raised {type(e).__name__}: {e}", flush=True)

        # 2) 尝试带回调调用，打印所有回调实参
        cb_events: List[tuple] = []
        done = threading.Event()

        def _raw_cb(*args, **kwargs):
            cb_events.append((args, kwargs))
            done.set()

        try:
            cb_ret = fn(opts, _raw_cb)
            triggered = done.wait(timeout=4.0)
            print(
                f"  [DiagBrowse] {fn_name}(opts, cb) ret={cb_ret!r}, triggered={triggered}, events={cb_events!r}",
                flush=True,
            )
        except Exception as e:
            print(f"  [DiagBrowse] {fn_name}(opts, cb) raised {type(e).__name__}: {e}", flush=True)


def fetch_playlist_subitems(
    service: RoonBrowseService,
    playlist_item_key: str,
    playlist_title: str = "",
    limit: int = 20,
    debug_raw: bool = False,
) -> List[Dict[str, Any]]:
    """
    进入指定播放列表 item_key 并加载其内部子数据（如曲目列表）。
    注意：item_key 属于当前服务端浏览层级上下文，调用前应确保处于播放列表所在层级。
    """
    if not playlist_item_key:
        return []

    browse_opts = {"hierarchy": "browse", "item_key": playlist_item_key}
    browse_resp = service._call_browse(browse_opts)
    if debug_raw:
        print(f"  [RawBrowseResp] opts={browse_opts} -> {browse_resp!r}", flush=True)
        if browse_resp is None:
            _diag_browse_call(service.roon, browse_opts)

    total_count = service._extract_count_from_browse_resp(browse_resp) or 0
    if total_count <= 0:
        return []

    load_count = min(total_count, max(1, int(limit)))
    load_opts = {"hierarchy": "browse", "offset": 0, "count": load_count}
    raw_items = service._call_load(load_opts)
    if debug_raw:
        print(f"  [RawLoadItems] opts={load_opts} -> count={len(raw_items)}", flush=True)
        for r_idx, r_item in enumerate(raw_items):
            print(f"    raw_item[{r_idx}]: {r_item!r}", flush=True)

    parsed: List[Dict[str, Any]] = []
    for idx, entry in enumerate(raw_items):
        title = str(entry.get("title") or "").strip()
        subtitle = str(entry.get("subtitle") or "").strip()
        img_key = service._extract_image_key(entry)
        parsed.append(
            {
                "index": idx,
                "playlist_title": playlist_title,
                "title": title,
                "subtitle": subtitle,
                "image_key": img_key,
                "image_url": service._build_image_url(img_key),
                "item_key": entry.get("item_key"),
                "hint": entry.get("hint"),
            }
        )
    return parsed


class TestPlaylistSubitemsUnit(unittest.TestCase):
    """隔离单元测试：验证进入播放列表 item_key 后拉取并解析内部子数据"""

    def test_fetch_playlist_subitems_mock(self):
        mock_roon = MagicMock()
        state = {"entered_playlist": False}

        def fake_browse(opts):
            if opts.get("item_key") == "pl_item_101":
                state["entered_playlist"] = True
                return {"list": {"title": "Evening Jazz", "count": 2}}
            return {"list": {"count": 0}}

        def fake_load(opts):
            if state["entered_playlist"]:
                return [
                    {
                        "title": "Blue in Green",
                        "subtitle": "Miles Davis",
                        "image_key": "track_img_01",
                        "item_key": "track_key_1",
                        "hint": "action",
                    },
                    {
                        "title": "Autumn Leaves",
                        "subtitle": "Bill Evans Trio",
                        "image_key": None,
                        "item_key": "track_key_2",
                        "hint": "action",
                    },
                ]
            return []

        mock_roon.browse_browse.side_effect = fake_browse
        mock_roon.browse_load.side_effect = fake_load

        backend = _DummyBackend(roon=mock_roon, host="192.168.1.50", port=9330)
        service = RoonBrowseService(backend)

        subitems = fetch_playlist_subitems(
            service,
            playlist_item_key="pl_item_101",
            playlist_title="Evening Jazz",
            limit=10,
        )

        print(f"\n[UnitTest Mock Playlist Subitems] count={len(subitems)}")
        for row in subitems:
            print(f"  {row}")

        self.assertEqual(len(subitems), 2)
        self.assertEqual(subitems[0]["title"], "Blue in Green")
        self.assertEqual(
            subitems[0]["image_url"],
            "http://192.168.1.50:9330/api/image/track_img_01",
        )
        self.assertEqual(subitems[1]["subtitle"], "Bill Evans Trio")
        self.assertEqual(subitems[1]["image_url"], "")

    def test_fetch_playlist_subitems_empty_key(self):
        backend = _DummyBackend(roon=MagicMock(), host="192.168.1.50", port=9330)
        service = RoonBrowseService(backend)
        self.assertEqual(fetch_playlist_subitems(service, ""), [])


def _enter_playlists_level(service: RoonBrowseService) -> int:
    """定位 Playlists 节点并进入播放列表层级，返回播放列表总数"""
    candidates = service._get_browse_candidate_nodes()
    playlists_node = next(
        (
            n
            for n in candidates
            if n.get("item_key")
            and ("playlists" in str(n.get("title") or "").lower() or "播放列表" in str(n.get("title") or ""))
        ),
        None,
    )
    if not playlists_node:
        print("[LivePlaylistSubitemsTest] 未找到 Playlists 节点", flush=True)
        return 0

    pl_browse_opts = {"hierarchy": "browse", "item_key": playlists_node["item_key"]}
    pl_resp = service._call_browse(pl_browse_opts)
    print(f"[LivePlaylistSubitemsTest] playlists_browse_resp={pl_resp!r}", flush=True)
    return service._extract_count_from_browse_resp(pl_resp) or 0


def run_live_playlist_subitems_check(playlist_limit: int = 3, subitem_limit: int = 20) -> None:
    """连接真实 Roon Core，获取播放列表并紧接着进入其 item_key 拉取子数据"""
    host, port = None, 9330
    discover = RoonDiscovery(None)
    try:
        for _ in range(1, 6):
            servers = discover.all()
            if servers:
                host, port = servers[0]
                break
            time.sleep(0.5)
    finally:
        discover.stop()

    if not host:
        print("[LivePlaylistSubitemsTest] 未发现 Roon Core（SOOD 检索超时）")
        return

    token_path = resolve_token_file("roon_token.txt")
    token = token_path.read_text(encoding="utf-8").strip() if token_path.exists() else None
    token = token or None

    appinfo = {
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

    roon = RoonApi(appinfo, token=token, host=host, port=port)
    for _ in range(10):
        if getattr(roon, "token", None):
            break
        time.sleep(0.5)

    backend = _DummyBackend(roon=roon, host=host, port=port)
    service = RoonBrowseService(backend)

    pl_total = _enter_playlists_level(service)
    target_count = min(pl_total, playlist_limit)
    print(f"\n[LivePlaylistSubitemsTest] total={pl_total}, target_count={target_count}", flush=True)

    # 按索引逐个进入 Playlists 层级 -> 读取单条播放列表 -> 立即用该条 item_key 下钻子项
    for p_idx in range(target_count):
        if p_idx > 0:
            _enter_playlists_level(service)

        single_entries = service._call_load({"hierarchy": "browse", "offset": p_idx, "count": 1})
        if not single_entries:
            print(f"\n--- Playlist #{p_idx}: load 返回空 ---", flush=True)
            continue

        pl = single_entries[0]
        pl_title = str(pl.get("title") or "")
        pl_key = pl.get("item_key")
        print(f"\n--- Playlist #{p_idx}: title={pl_title!r}, item_key={pl_key!r}, raw={pl!r} ---", flush=True)
        if not pl_key:
            print("  无 item_key，跳过子项抓取", flush=True)
            continue

        subitems = fetch_playlist_subitems(
            service,
            pl_key,
            playlist_title=pl_title,
            limit=subitem_limit,
            debug_raw=True,
        )
        print(f"  subitems_count={len(subitems)}", flush=True)
        for s_idx, item in enumerate(subitems):
            print(f"    [{s_idx}] {item}", flush=True)


if __name__ == "__main__":
    if os.environ.get("ROONSHOW_LIVE_PLAYLIST_SUBITEMS") == "1":
        run_live_playlist_subitems_check(playlist_limit=3, subitem_limit=20)
    else:
        unittest.main(verbosity=2)