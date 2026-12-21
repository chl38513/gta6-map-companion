# GTA 6 Map Companion

本地离线《GTA 6》互动矢量地图与主机存档进度伴侣工具（支持 **Xbox** 与 **PS5** 存档解析）。

## 核心特性

- **原版 WebGL2 双通道矢量地图**：离线渲染游民星空 LMV1 矢量地图（支持 LOD2 概览 + 缩放时按需流式加载最高精度 LOD6 原图分块，300 万三角面），无损缩放不模糊，完整保留建筑/道路轮廓描边与 36 个中文区域地名。
- **毫秒级全量检索与原版界面布局**：支持全量 4,800+ 点位实时搜索、两列分组分类图标筛选、点击标点飞跃定位、查看详情攻略与跳转原页。
- **三级实时完成度追踪**：
  - 左侧顶部显示整体进度条与主机成就/奖杯摘要；
  - 支持每个小组与子分类实时显示 `已完成/总数` 与百分比进度条；
  - 进度以本地 JSON 文件持久化保存（`data/progress.json`），清浏览器缓存不丢失；
  - 支持**存档总计数保底融合**（`max(存档保底数, 手动勾选数)`），手动勾选超过存档计数时自动递增，不重复累加。
- **Xbox / PS5 存档提取与 6 标签档案面板**（集成 [Save Garage](https://github.com/NotHGM/save-garage) 引擎）：
  - **总览清单**：官方 100% 完成度全 35 项中文进度；
  - **角色与属性**：露西亚 / 杰森双主角游玩时长、金钱收入、黑市销赃与属性训练；
  - **Xbox 成就 / PS5 奖杯**：自动识别存档平台，Xbox 展示官方成就高清图 + `G` 点数（总计 1000G）与 54 项精确解锁位，PS5 展示白金/黄金/白银/青铜奖杯；
  - **武器 / 载具 / 服装**：展示角色当前持有武器、车库实有载具高清图、图鉴发现进度、双主角衣柜统计与奢侈手表品牌；
  - **提取与导入**：支持 Xbox 云端一键提取、联动 Save Garage 提取 PS5 存档、一键重新导入最新本地存档、拖拽上传本地存档文件与多槽位自由切换。
- **原生桌面应用窗口 + 手机副屏扫码 + 纯离线 Android APK**：
  - **Windows 原生桌面应用（`GTA6MapCompanion.exe`）**：基于原生 .NET + 微软官方 WebView2 控件（内嵌 GPU 加速 WebGL2 视图，**双击直接打开独立桌面窗口，不弹出浏览器、无黑色命令行窗口**，关闭窗口自动退出后台服务）；
  - **手机副屏与触控适配**：点击底部栏「📱 手机副屏」自动生成局域网二维码，同一 Wi-Fi 下手机扫码即开即用，支持单指拖拽、双指捏合缩放、竖屏折叠侧边栏，进度与电脑实时同步；
  - **纯离线 Android App（`android/`）**：内置 Chaquopy（Python 3.11 + `cryptography` + `save-garage` 引擎）与硬件加速 WebGL2 WebView，支持在手机端纯离线浏览地图并手动导入 Xbox / PS5 存档直接解析。

## 运行环境与下载方式

### 方式一：Windows 绿色便携桌面版（推荐，零环境依赖，可随意拷贝到其他电脑）
如果你没有安装 Python 或 Save Garage，请直接前往 [Releases](https://github.com/chl38513/gta6-map-companion/releases) 下载 **`gta6-map-companion-v1.2.0-win64-portable.zip`**：
- 解压后的目录极其整洁，仅包含 **`GTA6MapCompanion.exe`** 和 **`app/`** 文件夹（内含便携 Python 运行时、`cryptography`、WebView2 控件、`save-garage` 解析引擎与高清图资源），整个 `GTA6MapCompanion` 文件夹可拷到 U 盘或任意 Windows 10/11 电脑即开即用；
- **直接双击 `GTA6MapCompanion.exe`**：以原生桌面应用窗口打开（不弹出浏览器），首次启动会在应用窗口内自动拉取地图点位、LOD2/LOD6 原图矢量块与官方成就/奖杯图标（约 30 秒），之后即可 100% 离线使用全部地图与 Xbox/PS5 存档解析功能。

### 方式二：纯离线 Android App（APK）
本项目包含完整的独立离线 Android 工程（[`android/`](android/)）及 GitHub Actions 自动构建流（[`.github/workflows/build-android.yml`](.github/workflows/build-android.yml)）：
- **云端一键构建**：在 GitHub 仓库的 **Actions → Build Offline Android APK → Run workflow** 即可自动编译并下载 `app-debug.apk` 安装包（无需本机安装 Android Studio）；
- **本地构建**：使用 Android Studio（JDK 17 + Android SDK 34）打开 `android/` 目录，直接点击 Build APK 即可；
- 手机端安装后首次联网同步地图缓存，后续即可 100% 离线查点位、打卡并手动选择 Xbox（`.asav` / `SARC*`）或 PS5（`.jsav` / `memory.dat`）存档文件在 App 内直接解析。

### 方式三：源码运行

| 目标电脑环境 | 地图浏览 / 搜索 / 打卡 / 同步 | 命令行裁剪出图 (`query.py`) | Xbox / PS5 存档提取与解析 |
| :--- | :---: | :---: | :---: |
| **下载 Release 绿色便携包** | ✅ 解压双击即用（首次自动初始化） | 可选 | ✅ 完整可用 |
| **仅安装 Python 3.11+**（无第三方库） | ✅ 零依赖完整可用（含 `download_hq.py` / `download_trophies.py`） | ❌ 需 `pip install pillow` | ❌ 需配套 `save-garage` 与 `cryptography` |
| **安装 Save Garage + 同级 `save-garage` 源码** | ✅ 完整可用 | 可选 | ✅ 完整可用 |

## 快速开始

### 1. 环境准备
- Python 3.11+（推荐在同级目录放置 `save-garage` 源码仓库及安装 [Save Garage](https://github.com/NotHGM/save-garage)，`启动GTA6地图.bat` 会自动优先调用 `..\Save Garage\app\python\python.exe`）
- 可通过环境变量自定义路径：`SAVE_GARAGE_ROOT`（指向 `save-garage` 源码目录）、`SAVE_GARAGE_APP`（指向 `Save Garage` 安装目录）

### 2. 初始化地图与图标缓存（首次运行需联网）
```bash
# 拉取地图配置、36 个区域地名与全部点位
python sync_data.py --landmarks-only

# 下载最高精度 LOD6 原图矢量块与 108 个分类图标
python download_hq.py

# 下载 110 张官方 Xbox 成就与 PS5 奖杯图标
python download_trophies.py
```

### 3. 启动本地地图应用
双击 `启动GTA6地图.bat` 或运行：
```bash
python app.py
```
浏览器自动打开 `http://127.0.0.1:8765`（初始化完成后，日常看图、搜索、打卡与查看存档档案均 **100% 离线可用**）。

## 关于 Xbox 解密密钥（`keys.json`）

本仓库**不包含**任何游戏加解密密钥或个人存档文件（已在 `.gitignore` 中排除）。首次使用 Xbox 存档解析功能时，请在网页「🎮 存档档案 → ☁️ 提取与导入」中点击 **「🔑 获取密钥」**，程序会按需从社区公开源拉取并校验后缓存在本地 `saves/keys.json`。

## 命令行工具

- `python query.py <关键词>`：终端毫秒级搜索点位并输出高清标注裁剪图至 `output/`
- `python import_save.py --save <存档路径>`：命令行解析 Xbox / PS5 存档并同步更新 `data/progress.json` 与 `data/save_report.json`

## 参考项目与致谢

本项目在开发过程中参考并复用了以下开源项目与公开数据源，特此鸣谢：

1. **[NotHGM/save-garage](https://github.com/NotHGM/save-garage)**（GPL-3.0）
   - 复用了其 `engine/` 下的 Xbox/PS5 存档解密与进度解析模块（`xboxsave`、`checklist`、`collectibles2`、`gangs`、`robberies`、`trophydata`、`garage`、`compendium`、`wardrobecheck` 等）以及 Xbox 云存档提取模块（`xbox_cloud`）；
   - 复用了其 `ui/art/` 中的武器、载具及双主角高清图资源，并支持一键拉起 Save Garage 桌面端完成 PS5 局域网存档提取。
2. **[alfizari/GTA-6-Save-decrypt](https://github.com/alfizari/GTA-6-Save-decrypt)**
   - Xbox 存档按需拉取的社区公开解密密钥来源（通过 `save-garage` 的 `KEYS_SOURCE_URL` 按需下载并本地校验，本仓库不直接包含任何密钥文件）。
3. **游民星空《GTA 6》互动地图**（https://www.gamersky.com/tools/map/gta6/）
   - 界面布局参考了其 PC 端互动地图设计；地图点位、36 个区域地名、LMV1 矢量底图、分类图标以及 Xbox/PS5 官方简体中文成就与奖杯图标均同步自其公开接口。
