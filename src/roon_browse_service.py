# src/roon_browse_service.py
import random
import threading
from typing import Any, Dict, List, Optional


class RoonBrowseService:
    """封装 Roon Browse (com.roonlabs.browse:1) 曲库统计、播放列表、随机发现与子项播放"""

    def __init__(self, backend: Any):
        self.backend = backend
        self._browse_lock = threading.Lock()
        self._recent_cache: Dict[str, List[Dict[str, Any]]] = {"playlists": [], "discover": []}

    @property
    def roon(self):
        return getattr(self.backend, "roon", None)

    @property
    def roon_host_ip(self) -> Optional[str]:
        return getattr(self.backend, "roon_host_ip", None)

    @property
    def roon_host_port(self) -> Optional[int]:
        return getattr(self.backend, "roon_host_port", None)

    def _call_browse(self, opts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """调用 Roon browse 接口（优先 roon.browse_browse，兼容 browse）"""
        if not self.roon:
            return None

        for fn_name in ("browse_browse", "browse"):
            fn = getattr(self.roon, fn_name, None)
            if not callable(fn):
                continue
            try:
                res = fn(opts)
                if isinstance(res, dict):
                    return res
                if isinstance(res, str) and "InvalidItemKey" in res:
                    print(f"[RoonBrowse] {fn_name}({opts}) invalid item_key: {res}", flush=True)
                    return None
            except TypeError:
                result_holder: List[Optional[Dict[str, Any]]] = [None]
                done_event = threading.Event()

                def _cb(error=None, body=None, *_args):
                    if not error and isinstance(body, dict):
                        result_holder[0] = body
                    done_event.set()

                try:
                    res = fn(opts, _cb)
                    if isinstance(res, dict):
                        return res
                    done_event.wait(timeout=4.0)
                    if result_holder[0] is not None:
                        return result_holder[0]
                except Exception as e:
                    print(f"[RoonBrowse] {fn_name}({opts}) cb error: {e}", flush=True)
            except Exception as e:
                print(f"[RoonBrowse] {fn_name}({opts}) error: {e}", flush=True)
        return None

    def _call_load(self, opts: Dict[str, Any]) -> List[Dict[str, Any]]:
        """调用 Roon load 接口（优先 roon.browse_load，兼容 load）"""
        if not self.roon:
            return []

        for fn_name in ("browse_load", "load"):
            fn = getattr(self.roon, fn_name, None)
            if not callable(fn):
                continue
            try:
                res = fn(opts)
                if isinstance(res, dict) and isinstance(res.get("items"), list):
                    return [it for it in res["items"] if isinstance(it, dict)]
            except TypeError:
                items_holder: List[List[Dict[str, Any]]] = [[]]
                done_event = threading.Event()

                def _cb(error=None, body=None, *_args):
                    if not error and isinstance(body, dict) and isinstance(body.get("items"), list):
                        items_holder[0] = [it for it in body["items"] if isinstance(it, dict)]
                    done_event.set()

                try:
                    res = fn(opts, _cb)
                    if isinstance(res, dict) and isinstance(res.get("items"), list):
                        return [it for it in res["items"] if isinstance(it, dict)]
                    done_event.wait(timeout=4.0)
                    if items_holder[0]:
                        return items_holder[0]
                except Exception as e:
                    print(f"[RoonBrowse] {fn_name}({opts}) cb error: {e}", flush=True)
            except Exception as e:
                print(f"[RoonBrowse] {fn_name}({opts}) error: {e}", flush=True)
        return []

    def _build_image_url(self, image_key: Optional[str]) -> str:
        """根据 image_key 与当前 Roon Core 地址拼接封面图片 URL"""
        if image_key and self.roon_host_ip and self.roon_host_port:
            return f"http://{self.roon_host_ip}:{self.roon_host_port}/api/image/{image_key}"
        return ""

    @staticmethod
    def _extract_image_key(entry: Dict[str, Any]) -> str:
        for k in ("image_key", "artwork_key", "icon_key"):
            val = entry.get(k)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return ""

    @staticmethod
    def _extract_count_from_browse_resp(resp: Optional[Dict[str, Any]]) -> Optional[int]:
        """从 browse 响应的 list.count 中提取整数数量"""
        if not isinstance(resp, dict):
            return None
        lst = resp.get("list")
        if isinstance(lst, dict) and lst.get("count") is not None:
            try:
                return int(lst["count"])
            except Exception:
                return None
        return None

    @staticmethod
    def _is_playlist_action_entry(entry: Dict[str, Any]) -> bool:
        """判断是否为播放列表层级的动作入口（如 'Play Playlist'），而非实际曲目"""
        title = str(entry.get("title") or "").strip().lower()
        subtitle = entry.get("subtitle")
        img_key = entry.get("image_key")
        if title in ("play playlist", "播放播放列表"):
            return True
        if subtitle is None and not img_key and str(entry.get("hint") or "") == "action_list":
            return True
        return False

    @staticmethod
    def _is_album_action_entry(entry: Dict[str, Any]) -> bool:
        """判断是否为专辑层级的动作入口（如 'Play Album'），而非实际曲目"""
        title = str(entry.get("title") or "").strip().lower()
        subtitle = entry.get("subtitle")
        img_key = entry.get("image_key")
        if title in ("play album", "播放专辑", "play now", "立即播放"):
            return True
        if subtitle is None and not img_key and str(entry.get("hint") or "") == "action_list":
            return True
        return False

    def _query_hierarchy_count(self, hierarchy: str) -> Optional[int]:
        """重置到指定 hierarchy 顶层并读取 list.count 获取该类目总数"""
        resp = self._call_browse({"hierarchy": hierarchy, "pop_all": True})
        return self._extract_count_from_browse_resp(resp)

    def _get_browse_candidate_nodes(self) -> List[Dict[str, Any]]:
        """获取 browse 根菜单节点，并展开常见的“库 / Library”一级子菜单节点"""
        nodes: List[Dict[str, Any]] = []
        root_resp = self._call_browse({"hierarchy": "browse", "pop_all": True})
        root_count = self._extract_count_from_browse_resp(root_resp) or 0
        if root_count <= 0:
            return nodes

        root_items = self._call_load({"hierarchy": "browse", "offset": 0, "count": min(root_count, 50)})
        for item in root_items:
            if not item.get("item_key"):
                continue
            nodes.append(item)
            title_l = str(item.get("title") or "").strip().lower()
            if any(k in title_l for k in ("库", "library", "我的音乐", "music")):
                sub_resp = self._call_browse({"hierarchy": "browse", "item_key": item["item_key"]})
                sub_count = self._extract_count_from_browse_resp(sub_resp) or 0
                if sub_count > 0:
                    sub_items = self._call_load({"hierarchy": "browse", "offset": 0, "count": min(sub_count, 50)})
                    for s in sub_items:
                        if s.get("item_key"):
                            nodes.append(s)
        return nodes

    def _find_playlists_node(self) -> Optional[Dict[str, Any]]:
        """查找 browse 菜单中的 Playlists / 播放列表节点"""
        for item in self._get_browse_candidate_nodes():
            title_l = str(item.get("title") or "").strip().lower()
            if item.get("item_key") and ("playlists" in title_l or "播放列表" in title_l):
                return item
        return None

    def _enter_playlists_level(self) -> int:
        """进入 Playlists 层级并返回播放列表总数"""
        target_node = self._find_playlists_node()
        if not target_node or not target_node.get("item_key"):
            return 0
        sub_resp = self._call_browse({"hierarchy": "browse", "item_key": target_node["item_key"]})
        return self._extract_count_from_browse_resp(sub_resp) or 0

    def _find_albums_node(self) -> Optional[Dict[str, Any]]:
        """查找 browse 菜单中的 Albums / 专辑节点"""
        for item in self._get_browse_candidate_nodes():
            title_l = str(item.get("title") or "").strip().lower()
            if item.get("item_key") and ("albums" in title_l or "专辑" in title_l):
                return item
        return None

    def _enter_albums_level(self) -> int:
        """进入 Albums 层级并返回专辑总数"""
        target_node = self._find_albums_node()
        if not target_node or not target_node.get("item_key"):
            return 0
        sub_resp = self._call_browse({"hierarchy": "browse", "item_key": target_node["item_key"]})
        return self._extract_count_from_browse_resp(sub_resp) or 0

    def fetch_playlist_subitems(
        self,
        playlist_item_key: str,
        playlist_title: str = "",
        limit: int = 50,
        include_action_items: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        进入指定播放列表 item_key 并加载内部子项（如曲目列表）。
        调用前需确保当前服务端浏览层级位于包含该 item_key 的播放列表层级。
        """
        if not playlist_item_key:
            return []

        browse_resp = self._call_browse({"hierarchy": "browse", "item_key": playlist_item_key})
        total_count = self._extract_count_from_browse_resp(browse_resp) or 0
        if total_count <= 0:
            return []

        load_count = min(total_count, max(1, int(limit)))
        raw_items = self._call_load({"hierarchy": "browse", "offset": 0, "count": load_count})

        parsed: List[Dict[str, Any]] = []
        for idx, entry in enumerate(raw_items):
            if not include_action_items and self._is_playlist_action_entry(entry):
                continue
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            subtitle = str(entry.get("subtitle") or "").strip()
            img_key = self._extract_image_key(entry)
            parsed.append(
                {
                    "index": idx,
                    "playlist_title": playlist_title,
                    "title": title,
                    "subtitle": subtitle,
                    "image_key": img_key,
                    "image_url": self._build_image_url(img_key),
                    "item_key": entry.get("item_key"),
                    "hint": entry.get("hint"),
                }
            )
        return parsed

    def fetch_album_subitems(
        self,
        album_item_key: str,
        album_title: str = "",
        fallback_image_url: str = "",
        limit: int = 100,
        include_action_items: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        进入指定专辑 item_key 并加载内部子项（如曲目列表）。
        若曲目条目自身未带独立封面，则回退使用专辑卡片封面。
        """
        if not album_item_key:
            return []

        browse_resp = self._call_browse({"hierarchy": "browse", "item_key": album_item_key})
        total_count = self._extract_count_from_browse_resp(browse_resp) or 0
        if total_count <= 0:
            return []

        load_count = min(total_count, max(1, int(limit)))
        raw_items = self._call_load({"hierarchy": "browse", "offset": 0, "count": load_count})

        parsed: List[Dict[str, Any]] = []
        for idx, entry in enumerate(raw_items):
            if not include_action_items and self._is_album_action_entry(entry):
                continue
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            subtitle = str(entry.get("subtitle") or "").strip()
            img_key = self._extract_image_key(entry)
            img_url = self._build_image_url(img_key) or str(fallback_image_url or "").strip()
            parsed.append(
                {
                    "index": idx,
                    "album_title": album_title,
                    "title": title,
                    "subtitle": subtitle,
                    "image_key": img_key,
                    "image_url": img_url,
                    "item_key": entry.get("item_key"),
                    "hint": entry.get("hint"),
                }
            )
        return parsed

    def _resolve_playlist_cover_url(self, playlist_item_key: str, playlist_title: str = "") -> str:
        """当播放列表自身无封面时，取其第一条可用子项的封面作为播放列表封面"""
        subitems = self.fetch_playlist_subitems(
            playlist_item_key=playlist_item_key,
            playlist_title=playlist_title,
            limit=5,
            include_action_items=False,
        )
        for item in subitems:
            img_url = str(item.get("image_url") or "").strip()
            if img_url:
                return img_url
        return ""

    def _fetch_library_counts(self) -> Dict[str, Any]:
        """抓取艺术家、专辑、曲目、作曲家四项统计（失败时保留 '--' 降级）"""
        summary: Dict[str, Any] = {
            "artists": "--",
            "albums": "--",
            "tracks": "--",
            "composers": "--",
        }

        artists_cnt = self._query_hierarchy_count("artists")
        if artists_cnt is not None:
            summary["artists"] = artists_cnt

        albums_cnt = self._query_hierarchy_count("albums")
        if albums_cnt is not None:
            summary["albums"] = albums_cnt

        composers_cnt = self._query_hierarchy_count("composers")
        if composers_cnt is not None:
            summary["composers"] = composers_cnt

        tracks_cnt: Optional[int] = None
        for node in self._get_browse_candidate_nodes():
            title_l = str(node.get("title") or "").strip().lower()
            item_key = node.get("item_key")
            if item_key and any(k in title_l for k in ("曲目", "tracks", "track")):
                sub_resp = self._call_browse({"hierarchy": "browse", "item_key": item_key})
                tracks_cnt = self._extract_count_from_browse_resp(sub_resp)
                if tracks_cnt is not None:
                    break

        if tracks_cnt is not None:
            summary["tracks"] = tracks_cnt

        return summary

    def _entries_to_cards(self, raw_entries: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
        parsed: List[Dict[str, Any]] = []
        for entry in raw_entries:
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            subtitle = str(entry.get("subtitle") or "").strip()
            img_key = self._extract_image_key(entry)
            parsed.append(
                {
                    "title": title,
                    "subtitle": subtitle,
                    "image_url": self._build_image_url(img_key),
                    "item_key": entry.get("item_key"),
                    "hierarchy": "browse",
                }
            )
            if len(parsed) >= limit:
                break
        return parsed

    def _fetch_playlists_items(self, limit: int = 5) -> List[Dict[str, Any]]:
        """获取播放列表最多 limit 条，若播放列表自身无封面则使用首条子项封面"""
        total = self._enter_playlists_level()
        if total <= 0:
            return []

        target_count = min(total, max(1, int(limit)))
        cards: List[Dict[str, Any]] = []

        for idx in range(target_count):
            # 每次循环重新进入 Playlists 层级并读取单条，避免多条下钻后原 item_key 失效
            if idx > 0:
                current_total = self._enter_playlists_level()
                if idx >= current_total:
                    break

            single_entries = self._call_load({"hierarchy": "browse", "offset": idx, "count": 1})
            if not single_entries:
                continue

            entry_cards = self._entries_to_cards(single_entries, limit=1)
            if not entry_cards:
                continue

            card = entry_cards[0]
            if not card.get("image_url") and card.get("item_key"):
                cover_url = self._resolve_playlist_cover_url(
                    playlist_item_key=str(card["item_key"]),
                    playlist_title=str(card.get("title") or ""),
                )
                if cover_url:
                    card["image_url"] = cover_url

            cards.append(card)

        return cards

    def _fetch_discover_items(self, limit: int = 5) -> List[Dict[str, Any]]:
        """从专辑库中随机抽取最多 limit 条“发现”条目"""
        total = self._enter_albums_level()
        if total <= 0:
            return []

        sample_size = min(total, limit * 3)
        if total <= sample_size:
            offsets = list(range(total))
        else:
            offsets = random.sample(range(total), sample_size)

        pool: List[Dict[str, Any]] = []
        for off in sorted(offsets):
            batch = self._call_load({"hierarchy": "browse", "offset": off, "count": 1})
            pool.extend(batch)
            if len(pool) >= sample_size:
                break

        random.shuffle(pool)
        return self._entries_to_cards(pool, limit=limit)

    def _fetch_recent_items_for_tab(self, tab_key: str, limit: int = 5) -> List[Dict[str, Any]]:
        if tab_key == "discover":
            return self._fetch_discover_items(limit=limit)
        return self._fetch_playlists_items(limit=limit)

    def refresh_recent_tab(self, tab_key: str):
        """按需刷新指定标签（'playlists' 或 'discover'）的列表"""
        key = "discover" if tab_key == "discover" else "playlists"

        def _worker():
            with self._browse_lock:
                if key == "discover":
                    items = self._fetch_discover_items(limit=5)
                    if items:
                        self._recent_cache["discover"] = items
                    else:
                        items = list(self._recent_cache.get("discover") or [])
                else:
                    items = self._fetch_playlists_items(limit=5)
                    if items:
                        self._recent_cache["playlists"] = items
                    else:
                        items = list(self._recent_cache.get("playlists") or [])
            if callable(self.backend.recent_activity_callback):
                self.backend.recent_activity_callback(key, items)

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_home_library_data(self):
        """抓取并推送 Hi, ROON 首页的统计数字与播放列表；发现列表仅首次空缓存时初始化一次，后续仅点击“再随机一批”刷新"""
        with self._browse_lock:
            summary = self._fetch_library_counts()
            playlists_items = self._fetch_playlists_items(limit=5)
            if playlists_items:
                self._recent_cache["playlists"] = playlists_items
            else:
                playlists_items = list(self._recent_cache.get("playlists") or [])

            discover_items = list(self._recent_cache.get("discover") or [])
            if not discover_items:
                fetched_discover = self._fetch_discover_items(limit=5)
                if fetched_discover:
                    self._recent_cache["discover"] = fetched_discover
                    discover_items = list(fetched_discover)

        if callable(self.backend.library_summary_callback):
            self.backend.library_summary_callback(summary)
        if callable(self.backend.recent_activity_callback):
            self.backend.recent_activity_callback("playlists", playlists_items)
            if discover_items:
                self.backend.recent_activity_callback("discover", discover_items)

    def _locate_playlist_item_key(
        self,
        title: str = "",
        preferred_key: Optional[str] = None,
    ) -> Optional[str]:
        """在当前会话中重新进入 Playlists 层级并定位目标播放列表的 fresh item_key"""
        total = self._enter_playlists_level()
        if total <= 0:
            return None

        target_title = str(title or "").strip()
        for idx in range(min(total, 100)):
            entries = self._call_load({"hierarchy": "browse", "offset": idx, "count": 1})
            if not entries:
                continue
            entry = entries[0]
            entry_title = str(entry.get("title") or "").strip()
            entry_key = entry.get("item_key")
            if target_title and entry_title == target_title and entry_key:
                return str(entry_key)
            if preferred_key and str(entry_key or "") == str(preferred_key):
                return str(entry_key)
        return None

    def _locate_album_item_key(
        self,
        title: str = "",
        preferred_key: Optional[str] = None,
    ) -> Optional[str]:
        """在当前会话中重新进入 Albums 层级并批量分页定位目标专辑的 fresh item_key"""
        total = self._enter_albums_level()
        if total <= 0:
            return None

        target_title = str(title or "").strip()
        page_size = 50
        scan_limit = min(total, 5000)

        for offset in range(0, scan_limit, page_size):
            batch_count = min(page_size, scan_limit - offset)
            entries = self._call_load({"hierarchy": "browse", "offset": offset, "count": batch_count})
            if not entries:
                continue
            for entry in entries:
                entry_title = str(entry.get("title") or "").strip()
                entry_key = entry.get("item_key")
                if target_title and entry_title == target_title and entry_key:
                    print(f"[RoonBrowse] relocated album {target_title!r} -> item_key={entry_key!r}", flush=True)
                    return str(entry_key)
                if preferred_key and str(entry_key or "") == str(preferred_key):
                    print(f"[RoonBrowse] matched album preferred_key={preferred_key!r} -> item_key={entry_key!r}", flush=True)
                    return str(entry_key)

        print(f"[RoonBrowse] album relocate miss for title={target_title!r} (scanned={scan_limit}/{total})", flush=True)
        return None

    def _resolve_zone_or_output_id(self) -> Optional[str]:
        """从 backend 提取当前选中的 zone_or_output_id"""
        for attr in ("output_id", "zone_id", "selected_output_id"):
            val = getattr(self.backend, attr, None)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return None

    @staticmethod
    def _pick_play_now_action(actions: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """从子项动作列表中挑选“现在播放 / Play Now”动作"""
        if not actions:
            return None
        preferred_keywords = (
            "play now",
            "现在播放",
            "立即播放",
            "play from here",
            "从这里开始播放",
            "play album",
            "播放专辑",
            "play",
        )
        for kw in preferred_keywords:
            for act in actions:
                title_l = str(act.get("title") or "").strip().lower()
                if title_l == kw and act.get("item_key"):
                    return act
        for kw in preferred_keywords:
            for act in actions:
                title_l = str(act.get("title") or "").strip().lower()
                if kw in title_l and act.get("item_key"):
                    return act
        for act in actions:
            if act.get("item_key") and str(act.get("hint") or "").lower() in ("action", ""):
                return act
        return None

    def _locate_subitem_key_under_parent(
        self,
        parent_title: str,
        subitem_title: str,
        tab_key: str = "playlists",
        limit: int = 100,
    ) -> Optional[str]:
        """若子项 item_key 因会话刷新失效，则重进父列表重定位目标子项的 fresh item_key"""
        is_discover = tab_key == "discover"
        parent_key = (
            self._locate_album_item_key(title=parent_title)
            if is_discover
            else self._locate_playlist_item_key(title=parent_title)
        )
        if not parent_key:
            return None

        subitems = (
            self.fetch_album_subitems(album_item_key=parent_key, album_title=parent_title, limit=limit)
            if is_discover
            else self.fetch_playlist_subitems(playlist_item_key=parent_key, playlist_title=parent_title, limit=limit)
        )
        target_l = str(subitem_title or "").strip().lower()
        for it in subitems:
            if str(it.get("title") or "").strip().lower() == target_l and it.get("item_key"):
                return str(it["item_key"])
        return None

    def play_subitem(
        self,
        subitem_data: Dict[str, Any],
        parent_title: str = "",
        tab_key: str = "playlists",
    ) -> bool:
        """点击子元素列表条目后下钻获取动作并执行“现在播放”"""
        if not isinstance(subitem_data, dict):
            return False

        sub_title = str(subitem_data.get("title") or "").strip()
        sub_key = str(subitem_data.get("item_key") or "").strip()
        zone_or_output_id = self._resolve_zone_or_output_id()

        with self._browse_lock:
            actions: List[Dict[str, Any]] = []
            if sub_key:
                resp = self._call_browse({"hierarchy": "browse", "item_key": sub_key})
                cnt = self._extract_count_from_browse_resp(resp) or 0
                if cnt > 0:
                    actions = self._call_load({"hierarchy": "browse", "offset": 0, "count": min(cnt, 20)})

            if not actions and sub_title and parent_title:
                refreshed_sub_key = self._locate_subitem_key_under_parent(
                    parent_title=parent_title,
                    subitem_title=sub_title,
                    tab_key=tab_key,
                )
                if refreshed_sub_key:
                    resp = self._call_browse({"hierarchy": "browse", "item_key": refreshed_sub_key})
                    cnt = self._extract_count_from_browse_resp(resp) or 0
                    if cnt > 0:
                        actions = self._call_load({"hierarchy": "browse", "offset": 0, "count": min(cnt, 20)})

            target_action = self._pick_play_now_action(actions)
            if not target_action or not target_action.get("item_key"):
                print(
                    f"[RoonBrowse] play_subitem: no playable action for {sub_title!r}, actions={[a.get('title') for a in actions]}",
                    flush=True,
                )
                return False

            exec_opts: Dict[str, Any] = {
                "hierarchy": "browse",
                "item_key": str(target_action["item_key"]),
            }
            if zone_or_output_id:
                exec_opts["zone_or_output_id"] = zone_or_output_id

            exec_resp = self._call_browse(exec_opts)
            print(
                f"[RoonBrowse] play_subitem: track={sub_title!r}, action={target_action.get('title')!r}, zone_or_output={zone_or_output_id!r}, ok={exec_resp is not None}",
                flush=True,
            )
            return exec_resp is not None

    def fetch_subitems_for_item(
        self,
        item_data: Dict[str, Any],
        tab_key: str = "playlists",
        limit: int = 100,
        include_action_items: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        根据首页卡片数据进入子元素列表页并加载子项；
        若原 item_key 因浏览层级变化而失效，则在对应层级下自动重定位后重试。
        """
        if not isinstance(item_data, dict):
            return []

        title = str(item_data.get("title") or "").strip()
        item_key = str(item_data.get("item_key") or "").strip()
        fallback_img_url = str(item_data.get("image_url") or "").strip()
        is_discover = tab_key == "discover"

        with self._browse_lock:
            if is_discover:
                items = (
                    self.fetch_album_subitems(
                        album_item_key=item_key,
                        album_title=title,
                        fallback_image_url=fallback_img_url,
                        limit=limit,
                        include_action_items=include_action_items,
                    )
                    if item_key
                    else []
                )
                if not items:
                    refreshed_key = self._locate_album_item_key(
                        title=title,
                        preferred_key=item_key or None,
                    )
                    if refreshed_key:
                        items = self.fetch_album_subitems(
                            album_item_key=refreshed_key,
                            album_title=title,
                            fallback_image_url=fallback_img_url,
                            limit=limit,
                            include_action_items=include_action_items,
                        )
            else:
                items = (
                    self.fetch_playlist_subitems(
                        playlist_item_key=item_key,
                        playlist_title=title,
                        limit=limit,
                        include_action_items=include_action_items,
                    )
                    if item_key
                    else []
                )
                if not items:
                    refreshed_key = self._locate_playlist_item_key(
                        title=title,
                        preferred_key=item_key or None,
                    )
                    if refreshed_key:
                        items = self.fetch_playlist_subitems(
                            playlist_item_key=refreshed_key,
                            playlist_title=title,
                            limit=limit,
                            include_action_items=include_action_items,
                        )

            return items