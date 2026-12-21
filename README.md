# GTA 6 Map Companion

本地离线《GTA 6》互动矢量地图与主机存档进度伴侣工具（支持 **Xbox** 与 **PS5** 存档解析，提供 **Windows 原生桌面便携版** 与 **纯离线 Android App**）。

## 核心特性

- **原版 WebGL2 双通道矢量地图**：离线渲染游民星空 LMV1 矢量地图（支持 LOD2 概览 + 缩放时按需流式加载最高精度 LOD6 原图分块，300 万三角面），无损缩放不模糊，完整保留建筑/道路轮廓描边与 36 个中文区域地名。
- **毫秒级全量检索与原版界面布局**：支持全量 4,800+ 点位实时搜索、两列分组分类图标筛选、点击标点飞跃定位、查看详情攻略与跳转原页。
- **三级实时完成度追踪**：
  - 左侧顶部显示整体进度条与主机成就/奖杯摘要；
  - 支持每个小组与子分类实时显示 `已完成/总数` 与百分比进度条；
  - 进度以本地 JSON 文件持久化保存（`data/progress.json`），清缓存不丢失；
  - 支持**存档总计数保底融合**（`max(存档保底数, 手动勾选数)`），手动勾选超过存档计数时自动递增，不重复累加。
- **Xbox / PS5 存档提取、压缩包迁移与 6 标签档案面板**（集成 [Save Garage](https://github.com/NotHGM/save-garage) 解析引擎）：
  - **总览清单**：官方 100% 完成度全 35 项中文进度；
  - **角色与属性**：露西亚 / 杰森双主角游玩时长、金钱收入、黑市销赃与属性训练；
  - **Xbox 成就 / PS5 奖杯**：自动识别存档平台，Xbox 展示官方成就高清图 + `G` 点数（总计 1000G）与 54 项精确解锁位，PS5 展示白金/黄金/白银/青铜奖杯；
  - **武器 / 载具 / 服装**：展示角色当前持有武器、车库实有载具高清图、图鉴发现进度、双主角衣柜统计与奢侈手表品牌；
  - **`.zip` 存档压缩包一键迁移与本地清理**：Xbox / PS5 提取完成后自动生成附带 `keys.json` 与 `progress.json` 的 `.zip` 迁移包；支持一键导出迁移包、单条删除/一键清空本地存档，PC 与 Android App 均可直接选择 `.zip` 纯离线导入解析；
  - **内置 PS5 局域网提取与云端解密**：完整整合 GarlicSaves 设备码登录、PS5 局域网发现配对与拉取解密，**无需再安装 Save Garage 桌面端**。
- **独立全量中文图鉴（载具 / 武器 / 动物）**：
  - 支持存档同步自动点亮已发现/已驾驶/已研究条目，内置 **260 张高清载具图 + 89 张高清武器图 + 255 张真实《GTA 6》游戏内动物图片**，支持中英双语检索与分类筛选。
- **原生桌面应用窗口 + 手机副屏扫码 + 纯离线 Android App**：
  - **Windows 原生桌面应用（`GTA6MapCompanion.exe`）**：基于原生 .NET + 微软官方 WebView2 控件（GPU 加速 WebGL2），**双击直接打开独立桌面窗口，不弹出浏览器、无黑色命令行窗口**，关闭窗口自动退出后台服务；
  - **手机副屏扫码 & Android App 局域网双向同步**：同一 Wi-Fi 下支持浏览器扫码副屏，也支持 Android App 自动发现电脑进行**勾选/取消双向实时同步**与**选择拉取电脑上的指定存档**；
  - **纯离线 Android App**：内置 Chaquopy（Python 3.11 + `cryptography` + `save-garage` 引擎）与全量离线图片包，支持横竖屏沉浸全屏切换、双击放大、连滑两次退出，以及内置 GitHub 版本检查与国内镜像加速下载。
- **矢量地图 GitHub 备份自动兜底**：首次启动优先从游民星空原站拉取最新点位与矢量底图，若原站暂不可用则自动从 GitHub `assets-backup` 备份包（国内镜像优先）无缝恢复。

## 下载与运行方式

### 方式一：Windows 原生桌面便携版（推荐，零环境依赖）
无需安装 Python、无需安装 Save Garage，直接前往 [Releases](https://github.com/chl38513/gta6-map-companion/releases) 下载 **`gta6-map-companion-v1.3.0-win64-portable.zip`**：
- 解压后目录极其整洁，仅包含 **`GTA6MapCompanion.exe`** 和 **`app/`** 文件夹（已内置便携 Python 3.13、`cryptography`、WebView2 控件、`save-garage` 引擎、PS5 传输模块及全部 473 张离线图标/动物图），整个 `GTA6MapCompanion` 文件夹可直接拷到 U 盘或任意 Windows 10/11 电脑即开即用；
- **直接双击 `GTA6MapCompanion.exe`**：以原生桌面窗口打开，首次启动会自动在窗口内拉取地图点位与 LOD2/LOD6 矢量底图（约 20 秒），之后即可 100% 离线使用全部功能；
- 便携版数据位置：密钥与存档保存在 `app/saves/`（完全独立隔离），地图缓存与打卡进度保存在 `app/data/`。

### 方式二：纯离线 Android App（APK）
- **直接安装（推荐）**：前往 [Releases](https://github.com/chl38513/gta6-map-companion/releases) 下载 **`gta6-map-companion-v1.3.0-android.apk`** 传到手机直接安装即可（支持 `arm64-v8a` / `armeabi-v7a`）。
- 首次打开联网同步一次地图缓存（约 30 秒），之后即可 100% 离线查点位、打卡，并在「提取与导入」中直接选择电脑导出的 `.zip` 迁移包或 Xbox / PS5 存档文件完成解析。
- **自行编译（开发者）**：
  - 云端编译：在 GitHub 仓库 **Actions → Build Offline Android APK → Run workflow** 一键云端编译；
  - 本地编译：使用 Android Studio（JDK 17 + Android SDK 34）打开 [`android/`](android/) 目录点击 Build APK 即可。

### 方式三：源码运行（开发者）

| 运行环境 | 地图浏览 / 搜索 / 打卡 / 同步 | Xbox / PS5 存档解析 & `.zip` 迁移 | 命令行裁剪出图 (`query.py`) |
| :--- | :---: | :---: | :---: |
| **Release 绿色便携包 / Android APK** | ✅ 开箱即用（零依赖） | ✅ 完整可用（无需安装 Save Garage） | 可选 |
| **仅安装 Python 3.11+**（无第三方库） | ✅ 零依赖完整可用 | ❌ 需 `pip install cryptography` + `save-garage` 源码 | ❌ 需 `pip install pillow` |
| **Python 3.11+ + `cryptography` + 同级 `save-garage` 源码** | ✅ 完整可用 | ✅ 完整可用（无需安装 Save Garage 桌面端） | 可选 |

> **说明**：无论是绿色便携版、Android App 还是源码运行，**均不需要安装 Save Garage 桌面端**；仅当你希望在 PC 上一键拉起 Save Garage 桌面端完成 **PS5 局域网云端配对提取** 时，才可选安装 Save Garage（如果已有已解密的 PS5 `.jsav`/`memory.dat` 或 Xbox 存档，全程无需安装）。

#### 源码快速启动
1. 安装 Python 3.11+；如需解析主机存档，执行 `pip install cryptography` 并将 [`save-garage`](https://github.com/NotHGM/save-garage) 源码克隆到同级目录（或通过环境变量 `SAVE_GARAGE_ROOT` 指定路径）。
2. 直接运行：
   ```bash
   python app.py
   ```
   首次启动会自动联网拉取地图点位、LOD2/LOD6 矢量块与成就图标（也可手动分别执行 `sync_data.py --landmarks-only`、`download_hq.py`、`download_trophies.py`），随后浏览器自动打开 `http://127.0.0.1:8765`。

## 关于存档自动标点与支持范围说明

解析 Xbox / PS5 存档并同步地图进度时，受限于游戏存档本身的数据结构，分为以下三类情况：

1. **可精准自动标点**：
   - 帮派作业点、银行 / 发薪日贷款 / 珠宝店 / 典当行 / 便利店抢劫、主线藏身处、部分收藏卡与无人机点位等，导入后会自动在地图上将对应点位标记为「已完成」。
2. **仅能读取总计数、无法自动标点（保底计数融合）**：
   - 杂志 / 书籍 / 漫画、冥想点、特技跳跃、AI 爽窥扫描、水下发现、火烈鸟 / 歌单海报、造型 / 手表、篮球框、竞速 / 靶场 / 街机 / 台球 / 迷你高尔夫、布雷特目标等，存档中**仅记录已完成总数**而不记录具体点位坐标，因此无法自动标点；
   - 左侧目录会将其记为**存档保底计数**（数量旁带 `*` 提示），按 `max(存档保底数, 手动勾选数)` 融合计算完成度，手动打卡超过保底数后会自动递增。
3. **目前无法读取细分进度与标点（需对照地图手动勾选）**：
   - **摩西差事、兰迪的心愿单、邓的差事、泰隆实验室、陌生人与怪咖、随机事件及各类零散隐藏点**等；
   - 原因：游戏存档未按 NPC 单独保存计数器，而是将这些支线全部混记在同一个「可选任务总池（`sidetaskscompleted`）」中且大部分记录为无标题的匿名哈希，因此**无法拆分统计各支线完成了几项**（仅在「总览清单 → 可选任务/支线完成」中汇总显示总完成数，个别支线链是否全部完结可参考成就/奖杯进度）。

## 关于 Xbox 解密密钥（`keys.json`）

本仓库**不包含**任何游戏加解密密钥或个人存档文件（已在 `.gitignore` 中排除）。首次解析加密 Xbox 存档时：
- 在「🎮 存档档案 → ☁️ 提取与导入」中点击 **「🔑 获取密钥」**，程序会自动通过多个 CDN 镜像兜底拉取并校验后缓存在本地 `saves/keys.json`；
- 或直接导入电脑端导出的 `.zip` 迁移包（自动附带 `keys.json`），目标设备无需联网即可直接解密。

## 命令行工具

- `python query.py <关键词>`：终端毫秒级搜索点位并输出高清标注裁剪图至 `output/`（需 `pillow`）
- `python import_save.py --save <存档路径>`：命令行解析 Xbox / PS5 存档并同步更新 `data/progress.json` 与 `data/save_report.json`
- `python build_portable.py`：本地一键编译原生 WebView2 桌面端 `GTA6MapCompanion.exe` 并打包 `dist/` 独立绿色便携目录与 `.zip`

## 参考项目与致谢

本项目在开发过程中参考并复用了以下开源项目与公开数据源，特此鸣谢：

1. **[NotHGM/save-garage](https://github.com/NotHGM/save-garage)**（GPL-3.0）
   - 复用了其 `engine/` 下的 Xbox/PS5 存档解密与进度解析模块（`xboxsave`、`checklist`、`collectibles2`、`gangs`、`robberies`、`trophydata`、`garage`、`compendium`、`wardrobecheck` 等）以及 Xbox 云存档提取模块（`xbox_cloud`）；
   - 复用了其 `ui/art/` 中的武器、载具及双主角高清图资源。
2. **[alfizari/GTA-6-Save-decrypt](https://github.com/alfizari/GTA-6-Save-decrypt)**
   - Xbox 存档按需拉取的社区公开解密密钥来源（通过 `save-garage` 的 `KEYS_SOURCE_URL` 按需下载并本地校验，本仓库不直接包含任何密钥文件）。
3. **游民星空《GTA 6》互动地图**（https://www.gamersky.com/tools/map/gta6/）
   - 界面布局参考了其 PC 端互动地图设计；地图点位、36 个区域地名、LMV1 矢量底图、分类图标以及 Xbox/PS5 官方简体中文成就与奖杯图标均同步自其公开接口。
