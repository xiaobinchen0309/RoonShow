ROON 大屏控制端 - ROONSHOW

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
## 界面截图

![界面截图 1](screenshots/screenshots-1.png)
![界面截图 2](screenshots/screenshots-2.png)
![界面截图 3](screenshots/screenshots-3.png)
![界面截图 4](screenshots/screenshots-4.png)
![界面截图 5](screenshots/screenshots-5.png)
![界面截图 6](screenshots/screenshots-6.png)
---

## 树莓派Debian13运行截图
（也可以使用无桌面环境，设置开机运行，更倾向于作为数播产品）
![界面截图 1](screenshots/screenshots-debian-1.png)
![界面截图 2](screenshots/screenshots-debian-2.png)
---

## Ubuntu26运行截图（测试机ThinkPad10 2nd Ubuntu GNOME桌面）
（也可以使用无桌面环境，设置开机运行，更倾向于作为数播产品）
![界面截图 1](screenshots/screenshots-ubuntu-1.png)
![界面截图 2](screenshots/screenshots-ubuntu-2.png)
---

## arm64机顶盒运行截图（测试机天邑 TY1208-Z机顶盒Armbian_26.08.0_amlogic_s905l_bookworm）
（也可以使用无桌面环境，设置开机运行，更倾向于作为数播产品）
![界面截图 1](screenshots/screenshots-arm64-1.png)
![界面截图 2](screenshots/screenshots-arm64-2.png)
![界面截图 2](screenshots/screenshots-arm64-3.png)
![界面截图 2](screenshots/screenshots-arm64-4.png)
---

## 打包说明
```text
1、pip install -r requirements.txt
2、bash build_deb.sh #x86-linux
    bash build_arm64_box.sh #arm64-linux
打包Linux批处理文件。
如果要在机顶盒使用，注意32位机顶盒Armv7需要把代码中PyQt6更换为PyQt5就行，已经测试Hi3798MV100机顶盒无桌面环境安装并设置开机启动，直接指挥本机Roon Bridge->USB 解码器->功放->音箱。
```

## 使用说明
```text
1、安装运行软件。
2、第一次运行，在官方应用中授权，设置-扩展-ROON大屏控制端-启用。
```