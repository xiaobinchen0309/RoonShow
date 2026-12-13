```markdown
# ROONSHOW 项目目录结构与架构说明

本文档基于当前已核对的源码与目录结构整理，记录 `ROONSHOW`（ROON 大屏控制端）的实际目录布局、模块职责与交互链路
---

## 一、 当前目录结构

```text
ROONSHOW/
├── PROJECT_STRUCTURE.md          # 项目目录结构与架构说明文档
├── README.md                     # 项目简介
├── requirements.txt              # Python 依赖列表（PyQt6、roonapi、pillow、requests 等）
├── roon_token.txt                # Roon Core 授权 Token 本地缓存
├── main.py                       # 应用入口：AppID 设置、组件实例化、回调接线与主事件循环
├── venv/                         # 本地虚拟环境目录（未纳入源码模块）
│
├── assets/                       # 静态图标与默认视觉资源
│   ├── logo.ico                  # 主窗口与任务栏图标
│   ├── logo.png                  # 回退应用图标
│   ├── button_pre.png            # 上一首 / 回退开头按钮图标
│   ├── button_play.png           # 播放按钮图标
│   ├── button_pause.png          # 暂停按钮图标
│   ├── button_next.png           # 下一首按钮图标
│   ├── default_speaker.png       # 默认音频输出设备图标
│   ├── display_album_default.png # 默认空闲专辑封面
│   ├── display_bg_default.png    # 默认空闲背景图
│   ├── volume_large_icon.png     # 高音量图标
│   ├── volume_large_icon_low.png # 低音量图标
│   └── volume_large_mute_icon.png# 静音图标
│
├── utils/                        # 通用工具函数
│   ├── __init__.py
│   ├── image_helpers.py          # 图标裁边缩放与暗化处理（trim_and_fit_icon、load_trimmed_pixmap）
│   └── paths.py                  # 项目根目录、assets 目录与 token 文件路径解析，Windows AppID 设置
│
├── gui/                          # PyQt6 界面层与控制器
│   ├── __init__.py
│   ├── main_window.py            # 主窗口：顶层页面切换（大屏播放页 / Hi, ROON 首页 / 子元素列表页）、常驻底栏与布局缩放
│   ├── signals.py                # RoonSignals：后端到主界面的跨线程信号总线
│   │
│   ├── controllers/              # 业务域控制器
│   │   ├── __init__.py
│   │   ├── output_volume.py      # OutputVolumeController：输出设备切换、音量/静音同步与防抖、弹窗定位
│   │   ├── playback_sync.py      # PlaybackSyncController：150ms 脉冲同步、时间插值、跳转锁与掉线复位
│   │   └── visual_media.py       # VisualMediaController：封面异步下载、高斯模糊背景、视图切换与歌词滚动
│   │
│   └── widgets/                  # 自定义控件与视图组件
│       ├── __init__.py
│       ├── device_dialog.py      # DeviceRowFrame & RoonDeviceSelectorDialog：音频输出设备选择弹窗
│       ├── equalizer_label.py    # AudioEqualizerLabel：基于 QPixmap 刷新的音频频谱指示器
│       ├── hover_icon_button.py  # HoverIconButton：悬停图标压暗及短按/长按区分按钮
│       ├── library_home_view.py  # LibraryHomeView：Hi, ROON 曲库与最近活动首页视图
│       ├── library_stat_card.py  # StatSummaryCard & _draw_stat_icon：顶部曲库统计卡片与图标绘制
│       ├── playlist_subitems_view.py # PlaylistSubitemsView & _SubitemRowWidget：播放列表/条目子元素列表页视图
│       ├── recent_item_tile.py   # RecentItemTile & _make_default_disc_pixmap：最近活动单条卡片与默认黑胶占位图
│       ├── status_dot.py         # PlaybackStatusDot：播放状态指示圆点
│       ├── top_overlay_controls.py# NowPlayingTopBar、_PaintedToolButton：大屏播放页顶部关闭(X)与封面/歌词切换胶囊
│       ├── volume_popup.py       # VolumeSliderPopup：音量滑块、+/- 步进与静音控制弹窗
│       └── waveform_bar.py       # WaveformProgressBar：波形进度条、拖动预览与红线游标
│
├── src/                          # 后端服务与歌词检索层
│   ├── __init__.py
│   ├── lyric_fetcher.py          # LyricFetcher：公开接口 LRC 歌词搜索与时间戳解析
│   ├── lyric_service.py          # LyricService：异步歌词检索调度与无歌词时的兜底占位字典生成
│   ├── roon_backend.py           # RoonBackend：SOOD 发现、RoonApi 连接与 Token 持久化、Zone/Output/音量/播放控制
│   └── roon_browse_service.py    # RoonBrowseService：com.roonlabs.browse:1 曲库统计、播放列表、子项检索与随机发现抓取
│
└── test/                         # 单元测试与联调脚本目录
    └── test_playlist_subitems.py # 播放列表子项检索、动作项过滤、封面兜底与失效重入单元测试


```

---

## 二、 核心模块与交互链路

### 1. 入口与装配（`main.py`）

* 调用 `set_windows_app_id()` 初始化 `QApplication`，实例化 `MainWindow`、`LyricService` 与 `RoonBackend`
* 将 `window.signals` 发射器注入 `LyricService` 与 `RoonBackend` 回调，通过 `window.set_backend_hitch(backend)` 绑定后端并启动 `150ms` 定时器 `ui_timer`，同时绑定 `backend.on_reset_track_to_start = window.reset_current_track_to_start`

### 2. 跨线程信号与状态同步（`gui/signals.py`、`gui/main_window.py`、`gui/controllers/playback_sync.py`）

* `RoonSignals` 提供 `status_changed`、`track_changed`、`progress_changed`、`state_changed`、`lyrics_loaded`、`library_summary_loaded` 与 `recent_activity_loaded`
* `PlaybackSyncController.poll_once()` 由 `ui_timer` 每 `150ms` 触发，同步设备与音量，从 `backend.roon.zones`（兜底 `backend.shared_zone_data`）读取状态、曲目、时长与 `seek_position`，执行单调时间插值并在设备离线时复位
* 短按回本曲开头（`previous_short`）、长按上一首（`previous_long`）、波形拖动/跳转与播放暂停通过 `seek_lock_until`、`volume_lock_until`、`play_icon_lock_until` 抑制旧快照回跳

### 3. 封面、背景与歌词显示（`gui/controllers/visual_media.py`、`gui/widgets/top_overlay_controls.py`）

* `VisualMediaController` 管理 `ImageDownloadThread` 异步下载封面，更新 `cover_label` 与 `big_cover`，并使用 `PIL.ImageFilter.GaussianBlur` 生成模糊背景铺满 `bg_container`
* `apply_default_idle_visuals()` 负责空闲/默认态下 `display_bg_default.png` 与 `display_album_default.png` 的载入；`on_lyrics_loaded()` 与 `highlight_lyrics_at()` 负责歌词行构建、高亮与滚动
* `NowPlayingTopBar` 提供左上角关闭按钮（触发 `show_library_home()` 切至 `LibraryHomeView`）与右上角歌词/封面视图切换胶囊

### 4. 曲库统计、最近活动首页与子元素列表页（`gui/widgets/library_home_view.py`、`gui/widgets/library_stat_card.py`、`gui/widgets/recent_item_tile.py`、`gui/widgets/playlist_subitems_view.py`、`src/roon_backend.py`、`src/roon_browse_service.py`）

* `RoonBackend` 维护 SOOD 发现、连接、Token 持久化、Zone/Output 状态轮询与播放/音量控制，并将 `refresh_home_library_data()` / `refresh_recent_tab()` 委托给 `self.browse_service`（`RoonBrowseService`）
* `RoonBrowseService` 封装 `com.roonlabs.browse:1` 树遍历、四项曲库统计、`playlists` / `discover` 列表抓取与缓存，以及播放列表子项检索（自动过滤 `'Play Playlist'` 等动作项、用首条子项封面兜底无封面播放列表，并在 `item_key` 过期时重新定位播放列表条目）
* `MainWindow` 缓存条目并复用已下载封面后传给 `LibraryHomeView`；`LibraryHomeView` 组合 `StatSummaryCard` 与 `RecentItemTile` 渲染首页统计与最近活动卡片行；点击卡片后由 `MainWindow` 异步调用 `fetch_subitems_for_item()` 并切换至 `PlaylistSubitemsView` 展示子元素列表

### 5. 音频输出与音量控制（`gui/controllers/output_volume.py`、`gui/widgets/device_dialog.py`、`gui/widgets/equalizer_label.py`、`gui/widgets/volume_popup.py`、`gui/widgets/hover_icon_button.py`、`gui/widgets/waveform_bar.py`）

* `OutputVolumeController` 维护当前设备、音量与静音状态，按档位切换音量图标，协调滚轮调音与 `RoonDeviceSelectorDialog` / `VolumeSliderPopup` 的互斥弹出与边界定位
* `RoonDeviceSelectorDialog` 与 `DeviceRowFrame` 结合 `AudioEqualizerLabel` 动态调整弹窗高度并同步播放频谱；`HoverIconButton` 与 `WaveformProgressBar` 分别提供悬停图标压暗/短长按与波形跳转交互

---

## 三、 开发与修改约定

* 每次修改聚焦明确目标与对应文件，做精准局部改动，保留原有代码与注释
* 新增、重命名或删除源码文件后，同步更新 `PROJECT_STRUCTURE.md`

```

---