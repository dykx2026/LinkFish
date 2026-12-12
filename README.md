# 内网互传 · LinkFish

手机 ⇄ 电脑，同一个 WiFi 下互传**文字、图片、视频、音频、任意文件**。
参考 Windows 自带的「手机连接」，但**完全本地**——不经过任何服务器，不联外网，没有账号。

![license](https://img.shields.io/badge/license-MIT-blue)
![platform](https://img.shields.io/badge/platform-Windows%20%7C%20Android-lightgrey)

---

## 开箱即用

两个成品包，**不用装 Python、不用装 JDK、不用编译**：

### 👉 下载页：<https://github.com/dykx2026/LinkFish/releases/latest>

点开页面底部 **Assets**，下这两个就行：

| 平台 | 文件名 | 大小 | 用法 |
|---|---|---|---|
| **Windows** | `LinkFish_Windows_v1.8.0.zip` | 207 MB | 解压 → 进 `内网互传` 文件夹 → 双击 **`内网互传.exe`** |
| **Android** | `LinkFish_Android_v1.7.0.apk` | 33 KB | 传到手机点安装 → 打开即自动搜电脑 |

> Windows 包已自带 Python 运行时和 ffmpeg，解压后就是一个文件夹里一个 exe，没有散装源码。
> **不要把 `内网互传.exe` 单独拖出来**，它必须和同目录的 `_internal` 文件夹待在一起。

**哪个才是真正的程序？**

- 电脑端：`内网互传.exe`（解压出来的那个），双击它。**不是**源码里的 `LinkFish.py`——那个是开发入口，需要自备 Python 才能跑。
- 手机端：`LinkFish_Android_v1.7.0.apk`，装完桌面图标叫「互传」。

下载不了（国内网络打不开 releases 页）时：访问仓库主页 <https://github.com/dykx2026/LinkFish>，点右侧 **Releases** → 最新版本 → 下拉找 **Assets**，同样能下。详见 [`使用说明.md`](使用说明.md) 第一节。

---

## 功能

| 方向 | 能做什么 |
|---|---|
| 电脑 → 手机 | 文件**直接拖进窗口**、点 📎 选、`Ctrl+V` 粘贴剪贴板图片、打字后 Enter 发送 |
| 手机 → 电脑 | 底部五键：📷 拍照 · 🖼 图片 · 🎬 视频 · 🎵 音频 · 📄 文件，全部支持多选 |
| 手机收文件 | 卡片「保存到手机」，下过的变 ✓ 已下载（再点会问一句，仍然能下第二遍） |
| 电脑收文件 | 先按内存策略待着，可手动「存进收件箱」，也可设置成收下就落盘 |

**格式覆盖**：PDF / Word / Excel / PPT / TXT / 压缩包 / APK 等任意文件；图片 13 类、视频 14 类、音频 14 类，详见 `使用说明.md`。

**在线预览**：PDF（服务端逐页渲染）、Word、Excel、PPTX、TXT/Markdown、图片、音频、视频，手机上**不用先下载就能看**。

**HDR**：Windows HDR 截图常见的 `.jxr / .wdp / .hdp / .hdr` 两端都能预览；电脑端还能批量转 PNG。

---

## 为什么不用现成的

- 不要账号、不要云、不经外网，照片视频不出家门。
- 免安装（便携 ZIP），换台电脑解压就能用。
- 手机页面由电脑实时下发，改样式不用重装 APK。
- 单实例锁：重复双击只会把窗口顶上来。

---

## 目录结构（源码）

```
LinkFish.py          电脑端 Qt 界面 + 主循环
linkfish_core.py     通信核心：HTTP + SSE + UDP 局域网发现 + 内存暂存策略
linkfish_web.py      手机端页面（由电脑下发，单文件 HTML）
linkfish_view.py     在线预览渲染（PDF / Office / 文本）
linkfish_jxr.py      JXR / HDR → PNG（走系统 WIC，不装第三方库）
linkfish_video.py    视频探测与 HDR 转码（CPU / NVENC / QSV）
linkfish.ico         程序图标
build\               一键打包脚本
android\             手机端 APK（预编译）+ 说明
```

---

## 自己构建

需要 Python 3.10+ 和 PySide6。

```bat
pip install PySide6 PyMuPDF python-docx openpyxl python-pptx pillow pyinstaller
build\build_windows.bat
```

产物在 `dist\内网互传\内网互传.exe`。
Android 端是 WebView 壳，预编译 APK 已放在 `android\`，一般不需要自己构建。

---

## 网络说明

- HTTP 服务默认 `33950`，局域网发现 UDP `33951`，都可在「设置」里改。
- 首次运行 Windows 防火墙会弹窗，**必须点「允许」**，否则手机连不上。
- 电脑有多张网卡（VPN / Hyper-V / 虚拟机）时会列出全部地址，手机逐个试连，自动挑能通的那个。

---

## 许可

MIT License，见 [LICENSE](LICENSE)。
