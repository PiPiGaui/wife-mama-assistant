# 老婆 / 妈妈助手

> 专为家人打造的桌面工具箱，一键完成常用操作，无需任何技术背景。

---

## 功能一览

| 功能 | 说明 |
|------|------|
| 🌐 代理开关 | 一键开启 / 关闭系统代理，支持 Clash Verge |
| 📸 截图 | 全局热键框选截图，自动复制到剪贴板 |
| 🎬 录屏 | 录制屏幕，可选同步录麦克风 |
| 🔗 快速链接 | 自定义常用网站，一键直达 |
| 📦 软件下载 | AI 查询官方下载地址，内置下载器 |
| 🗜️ 解压缩 | 支持 zip / 7z / rar 等常见格式一键解压 |
| 📊 系统监控 | 实时显示 CPU / 内存 / GPU 状态 |
| 🪟 悬浮窗 | 桌面悬浮快捷面板，可拖动 / 置顶 / 主题自定义 |

---

## 快速开始

### 直接使用（推荐）

从 [Releases](../../releases) 下载最新的 `老婆助手.exe`，双击运行即可，无需安装任何依赖。

### 源码运行

**环境要求：** Python 3.9+，Node.js 18+

```bash
# 安装 Python 依赖
pip install -r requirements.txt

# 构建前端
npm install
npm run build

# 启动
python app.py
```

启动后会自动打开浏览器界面并进入系统托盘。

### 打包为 exe

```bash
build.bat
```

打包结果在 `dist/` 目录。

---

## AI 搜索配置（可选）

软件下载功能需要配置 AI 接口。程序启动后在设置页面填写：

- **API Key**：你的 AI 服务 Key
- **接口地址**：兼容 OpenAI 格式的接口均可，例如：
  - `https://api.openai.com/v1/chat/completions`
  - `https://api.deepseek.com/v1/chat/completions`
  - 其他兼容 OpenAI 的第三方接口
- **模型名称**：如 `gpt-4o-mini`、`deepseek-chat` 等

> 不配置此项不影响其他功能正常使用。

---

## 注意事项

- 仅支持 **Windows**，部分功能依赖 Windows 系统权限
- 全局截图热键在部分系统下需要以**管理员身份**运行
- 录屏文件保存在 `~/Videos/老婆助手录屏/`
- 截图下载文件保存在 `~/Downloads/老婆助手下载/`

---

## 项目结构

```
WifeProject/
├── app.py                  # Flask 后端 + 托盘入口
├── backend/
│   ├── clash.py            # Clash Verge 代理控制
│   ├── config_manager.py   # 配置读写（app_config.json）
│   ├── downloader.py       # AI 搜索 + 后台下载
│   ├── extractor.py        # 压缩包解压
│   ├── floating_widget.py  # 桌面悬浮窗
│   ├── hotkey_manager.py   # 全局热键管理
│   ├── monitor.py          # 系统资源监控
│   ├── recorder.py         # 屏幕录制
│   └── screenshot.py       # 区域截图
├── src/                    # 前端源码（Vite）
├── app_config.json         # 用户配置（链接、悬浮窗、AI 接口等）
├── requirements.txt        # Python 依赖
└── package.json            # 前端依赖
```

---

## License

MIT © [PiPiGuaiNB](https://github.com/PiPiGaui)
