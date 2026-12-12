#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LinkFish / 内网互传  —— 电脑端

双击即用，随程序起一个局域网 HTTP 服务（默认 33950）。
手机装同目录产出的「互传」APK，同一个 WiFi 下自动发现并连接。

* 电脑 → 手机：拖文件到窗口 / 点📎 / 粘贴，或直接打字发送
* 手机 → 电脑：手机端发文字、图片、视频、音频、任意文件、拍照；
               文件自动落在「收件箱」里
* 格式不限：PDF/Office/TXT、图片、视频、音频、压缩包……  按扩展名和 MIME 分类
"""

import os
import queue
import socket
import subprocess
import sys
import time

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QGuiApplication, QImage,
                           QImageReader, QKeySequence, QPainter, QPixmap)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSpinBox, QTextEdit,
                               QVBoxLayout, QWidget)

import linkfish_jxr
import linkfish_video
import linkfish_core as core

if getattr(sys, "frozen", False):
    # PyInstaller 冻结后：配置/收件箱/发件箱 一律落在 exe 旁边（便携）
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
DATA = HERE
APP_NAME = "内网互传"

C_BG = "#0f1116"
C_BAR = "#151821"
C_LINE = "#232734"
C_TXT = "#e8ebf2"
C_DIM = "#7f879b"
C_ME = "#2a56bd"
C_OTHER = "#1b1f2a"
C_CARD = "#1b1f2a"


# --------------------------------------------------------------------------- #
# 单实例
# --------------------------------------------------------------------------- #
MUTEX_NAME = "Local\\LinkFish_HuChuan_Single_Instance"
_mutex = None            # 必须保持引用，一旦释放互斥量就没了


def instance_guard():
    """抢一把命名互斥量。返回 True = 我是本机唯一的实例。

    已经有了的话，另一处已经开着的窗口会被顶到前面，这里直接退出。
    """
    global _mutex
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL,
                                     wintypes.LPCWSTR]
        ctypes.set_last_error(0)
        h = k32.CreateMutexW(None, False, MUTEX_NAME)
        already = ctypes.get_last_error() == 183      # ERROR_ALREADY_EXISTS
        if h:
            _mutex = h                                # 保持引用，别被回收
        return not already
    except Exception:
        return True                                   # 拿不到锁就照常启动


def raise_existing(timeout=1.5):
    """请已经在跑的那个实例把窗口顶上来。"""
    import urllib.request
    try:
        urllib.request.urlopen(
            "http://127.0.0.1:%d/api/raise" % core.PORT,
            data=b"", timeout=timeout).read(64)
        return True
    except Exception:
        return False


# 整窗只有这一张样式表（以前是每个控件各自 setStyleSheet，
# 每设一次 Qt 都要重新编译一遍规则，几十个控件叠起来白卡 0.3 秒）
APP_QSS = """
QWidget#central,QWidget#flow{background:%(bg)s;}
QFrame#bar{background:%(bar)s;border:0;border-bottom:1px solid %(line)s;}
QFrame#bot{background:%(bar)s;border:0;border-top:1px solid %(line)s;}
QLabel#title{color:%(txt)s;font-size:15px;font-weight:600;}
QLabel#sub{color:%(dim)s;font-size:11.5px;}
QPushButton#hbtn{background:#222736;border:0;border-radius:9px;color:#aab2c5;
  padding:7px 12px;font-size:12px;}
QPushButton#hbtn:hover{background:#2b3244;}
QLabel#addrbar{background:#141926;border-top:0;border-bottom:1px solid #202839;color:#8fb4ff;font-family:Consolas,"Cascadia Mono",monospace;font-size:12px;padding:6px 16px;}
QLabel#addrbar[on="true"]{color:#5fd08a;}
QLabel#addrbar[warn="true"]{color:#e8a33d;background:#1f1a12;}
QLabel#porttag{background:#1b2436;border:1px solid #2c3b58;border-radius:8px;
  color:#8fb4ff;font-size:12px;font-weight:600;padding:6px 9px;}
QScrollArea{background:%(bg)s;border:0;}
QScrollBar:vertical{background:transparent;width:8px;margin:2px;}
QScrollBar::handle:vertical{background:#2b3244;border-radius:4px;min-height:30px;}
QScrollBar::add-line,QScrollBar::sub-line{height:0;}
QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}
QPushButton#bfile{background:#1d2230;border:1px solid #2a3040;border-radius:12px;
  color:#c6cee0;font-size:17px;}
QPushButton#bfile:hover{background:#28304a;}
QTextEdit#input{background:#1d2230;border:1px solid #2a3040;border-radius:12px;
  color:%(txt)s;padding:10px 12px;font-size:14px;}
QTextEdit#input:focus{border-color:#3c5a9e;}
QPushButton#send{background:#4f8bff;border:0;border-radius:12px;color:#fff;
  font-size:14px;font-weight:600;}
QPushButton#send:disabled{background:#31384a;color:#7c8496;}
/* ---- 消息气泡 ---- */
QFrame#mboxMe{background:%(me)s;border:1px solid #3a63c8;border-radius:12px;}
QFrame#mbox{background:%(card)s;border:1px solid #262b3a;border-radius:12px;}
QLabel#bubIco{background:#252b3b;border:0;border-radius:9px;font-size:17px;}
QLabel#bubPic{background:#000;border:0;border-radius:8px;}
QLabel#bubText{color:%(txt)s;font-size:14px;}
QLabel#bubTextMe{color:#ffffff;font-size:14px;}
QLabel#bubName{color:%(txt)s;font-size:13px;font-weight:600;}
QLabel#bubNameMe{color:#ffffff;font-size:13px;font-weight:600;}
QLabel#bubMeta{color:%(dim)s;font-size:11.5px;}
QLabel#bubMetaMe{color:#c6d4f5;font-size:11.5px;}
QPushButton#bubBtnMe{background:#3b62c0;border:0;border-radius:7px;color:#fff;
  padding:5px 11px;font-size:11.5px;}
QPushButton#bubBtnMe:hover{background:#4a72d0;}
QPushButton#bubBtn{background:#283250;border:0;border-radius:7px;color:#cfe0ff;
  padding:5px 11px;font-size:11.5px;}
QPushButton#bubBtn:hover{background:#324068;}
/* ---- 本地转换器：手机离线时在主窗口里露出来 ---- */
QFrame#convwrap{background:#12161f;border-bottom:1px solid #232734;}
QLabel#chead{color:#e8ebf2;font-size:14.5px;font-weight:600;}
QLabel#csub{color:#8b93a7;font-size:11.5px;}
QLabel#cgpu{color:#6a90ff;font-size:11.5px;}
QFrame#ccard{background:#171b26;border:1px solid #232a3a;border-radius:12px;}
QFrame#ccard:hover{background:#1b2130;border:1px solid #2f3c58;}
QLabel#cico{font-size:22px;}
QLabel#ctitle{color:#e8ebf2;font-size:14px;font-weight:600;}
QLabel#cdesc{color:#8b93a7;font-size:11.5px;}
QPushButton#cbtn{background:#4f8bff;color:#fff;border:0;border-radius:8px;
  padding:7px 16px;font-size:12.5px;font-weight:600;}
QPushButton#cbtn:hover{background:#5f97ff;}
""" % {"bg": C_BG, "bar": C_BAR, "line": C_LINE, "txt": C_TXT, "dim": C_DIM,
       "me": C_ME, "card": C_CARD}


def lan_ip():
    """本机最该给手机用的地址。

    具体探测在 linkfish_core.local_ips()：向系统要真实网卡清单、按能不能连通
    排序，而不是只看默认路由猜一个（装 VPN / 多网口时以前会猜错）。
    """
    try:
        return core.primary_ip() or ""
    except Exception:
        return ""


# 一个局域网地址都探测不到时，地址条上显示这个（绝不显示 127.0.0.1）
NO_ADDR = "未检测到局域网地址 · 请连上 WiFi 或网线（当前仅本机可访问）"
NO_ADDR_TIP = ("手机找不到这台电脑。按顺序确认：\n"
               "1. 这台电脑已经连上 WiFi 或插着网线（不是只有飞行模式/无线没连）\n"
               "2. 路由器的「AP 隔离 / 访客网络」没把手机和电脑隔开\n"
               "3. Windows 防火墙弹窗时点过「允许」\n"
               "4. 手机和电脑在同一个网段（例如都是 192.168.3.x）\n"
               "点右键可以「重新探测本机地址」。")


def human(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0


def cat_icon(cat):
    return {"image": "🖼", "video": "🎬", "audio": "🎵",
            "doc": "📄", "file": "📦"}.get(cat, "📦")


def thumb(path, max_w=300):
    """读缩略图，别把 40MP 的原图整个读进内存。JXR/HDR 先经 WIC 转 PNG。"""
    try:
        if linkfish_jxr.is_jxr(path):
            data = linkfish_jxr.to_png_cached(path, max(max_w, 1280))
            img = QImage.fromData(data, "PNG")
            if img.isNull():
                return None
            if img.width() > max_w:
                img = img.scaledToWidth(max_w, Qt.SmoothTransformation)
            return QPixmap.fromImage(img)
    except Exception:
        return None
    try:
        r = QImageReader(path)
        r.setAutoTransform(True)
        sz = r.size()
        if sz.isValid() and sz.width() > max_w:
            r.setScaledSize(QSize(max_w, int(sz.height() * max_w / max(sz.width(), 1))))
        img = r.read()
        if img.isNull():
            return None
        return QPixmap.fromImage(img)
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# 输入框：Enter 发送 / Shift+Enter 换行
# --------------------------------------------------------------------------- #
class Input(QTextEdit):
    send = Signal()

    def __init__(self):
        QTextEdit.__init__(self)
        self.setPlaceholderText("输入文字，Enter 发送，Shift+Enter 换行；也可以把文件拖进窗口")
        self.setAcceptRichText(False)
        self.setFixedHeight(44)
        self.setObjectName("input")
        self.textChanged.connect(self._grow)

    def _grow(self):
        h = int(self.document().size().height()) + 24
        self.setFixedHeight(max(44, min(120, h)))

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and \
                not (ev.modifiers() & Qt.ShiftModifier):
            self.send.emit()
            return
        QTextEdit.keyPressEvent(self, ev)


# --------------------------------------------------------------------------- #
# 消息控件
# --------------------------------------------------------------------------- #
class Bubble(QFrame):
    """一条消息（文字气泡或文件卡片），自己/对方左右对齐。"""

    def __init__(self, item, mine, on_open=None, store=None):
        QFrame.__init__(self)
        self.item = item
        self.mine = mine
        self.store = store
        kind = item.get("kind")
        cat = item.get("cat") or ""
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("mboxMe" if mine else "mbox")
        box.setMaximumWidth(400)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(12, 9, 12, 10)
        bl.setSpacing(6)

        if kind == "text":
            lab = QLabel(item.get("text", ""))
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lab.setObjectName("bubTextMe" if mine else "bubText")
            bl.addWidget(lab)
        else:
            head = QHBoxLayout()
            head.setSpacing(9)
            ic = QLabel(cat_icon(cat))
            ic.setFixedSize(34, 34)
            ic.setAlignment(Qt.AlignCenter)
            ic.setObjectName("bubIco")
            head.addWidget(ic)

            col = QVBoxLayout()
            col.setSpacing(1)
            nm = QLabel(item.get("name") or "文件")
            nm.setWordWrap(True)
            nm.setObjectName("bubNameMe" if mine else "bubName")
            meta = QLabel(human(item.get("size")))
            meta.setObjectName("bubMetaMe" if mine else "bubMeta")
            col.addWidget(nm)
            col.addWidget(meta)
            head.addLayout(col, 1)
            bl.addLayout(head)

            path = item.get("path") or ""
            pending = bool(item.get("pending"))
            if pending:
                hm = item.get("hmode") or "size"
                if hm == "mem":
                    tip = QLabel("⏳ 在内存里（不落盘），点「另存」写进收件箱")
                elif hm == "disk":
                    tip = QLabel("⏳ 正在直接写进收件箱")
                else:
                    tip = QLabel("⏳ 在内存里，超过上限的文件会直接落盘")
                tip.setWordWrap(True)
                tip.setObjectName("bubMetaMe" if mine else "bubMeta")
                bl.addWidget(tip)
                b_sv = QPushButton("存进收件箱")
                b_sv.setCursor(Qt.PointingHandCursor)
                b_sv.setObjectName("bubBtnMe" if mine else "bubBtn")
                b_sv.setToolTip("把这条从内存写进收件箱")
                b_sv.clicked.connect(lambda _=False, i=item.get("id"): self._save_one(i))
                bl.addWidget(b_sv, 0, Qt.AlignLeft)
            if cat == "image" and path and os.path.isfile(path):
                pm = thumb(path)
                if pm is not None:
                    pic = QLabel()
                    pic.setPixmap(pm)
                    pic.setObjectName("bubPic")
                    pic.setScaledContents(False)
                    bl.addWidget(pic)
            elif cat in ("video", "audio") and path:
                tag = "🎬 视频" if cat == "video" else "🎵 音频"
                t = QLabel("%s · 点「播放」用系统播放器打开" % tag)
                t.setWordWrap(True)
                t.setObjectName("bubMetaMe" if mine else "bubMeta")
                bl.addWidget(t)
                if cat == "video":
                    hv = QLabel("HDR 视频：转成 SDR 才不会发黑发灰")
                    hv.setWordWrap(True)
                    hv.setObjectName("bubMetaMe" if mine else "bubMeta")
                    bl.addWidget(hv)

            if path and not pending:
                acts = QHBoxLayout()
                acts.setSpacing(6)
                if mine:
                    for text, fn in (("打开", lambda: self._open(path)),
                                     ("文件夹", lambda: self._reveal(path))):
                        b = QPushButton(text)
                        b.setCursor(Qt.PointingHandCursor)
                        b.setObjectName("bubBtnMe")
                        b.clicked.connect(fn)
                        acts.addWidget(b)
                else:
                    for text, fn in (("打开", lambda: self._open(path)),
                                     ("文件夹", lambda: self._reveal(path))):
                        b = QPushButton(text)
                        b.setCursor(Qt.PointingHandCursor)
                        b.setObjectName("bubBtn")
                        b.clicked.connect(fn)
                        acts.addWidget(b)
                    t2 = QLabel("已存入收件箱")
                    t2.setObjectName("bubMeta")
                    acts.addWidget(t2)
                if cat == "video" and path:
                    bv = QPushButton("转 SDR")
                    bv.setCursor(Qt.PointingHandCursor)
                    bv.setObjectName("bubBtnMe" if mine else "bubBtn")
                    bv.clicked.connect(lambda: self._to_sdr(path))
                    acts.addWidget(bv)
                acts.addStretch(1)
                bl.addLayout(acts)

        if mine:
            outer.addStretch(1)
        outer.addWidget(box)
        if not mine:
            outer.addStretch(1)

    def _to_sdr(self, path):
        """在气泡上直接转：不弹对话框，转完用系统播放器打开。"""
        try:
            if not linkfish_video.ready():
                QMessageBox.warning(self, "转不了", "找不到 ffmpeg，转码功能不可用。")
                return
            out_dir = linkfish_video.default_out_dir(HERE)
            dst = linkfish_video.free_name(
                os.path.join(out_dir, linkfish_video.out_name(path, "SDR")))
            QApplication.setOverrideCursor(Qt.BusyCursor)
            try:
                linkfish_video.to_sdr(path, dst, None, "fast")
            finally:
                QApplication.restoreOverrideCursor()
            QDesktopServices.openUrl(QUrl.fromLocalFile(dst))
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "转码失败", str(e)[:400])

    def _save_one(self, iid):
        if not self.store:
            return
        if not self.store.flush_one(iid):
            QMessageBox.warning(self, "存不进去", "这个文件现在写不进收件箱。")

    def _open(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _reveal(self, path):
        try:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


# --------------------------------------------------------------------------- #
# 主窗口
# --------------------------------------------------------------------------- #
class SettingsDialog(QDialog):
    """内存暂存相关的几个数值，改完立刻生效并写进 配置.json。"""

    def __init__(self, store, fish=None, parent=None):
        QDialog.__init__(self, parent)
        self.store = store
        self.fish = fish
        self.port_result = None       # 端口改了就把新端口带回去，外面重启服务
        self.setWindowTitle("设置")
        self.setMinimumWidth(400)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)

        t = QLabel("收到文件后先放在内存里，等你点了才写进收件箱。"
                   "下面两个按钮可以强制全部留内存、或者全部直接落盘。")
        t.setWordWrap(True)
        v.addWidget(t)

        mode = str(getattr(store, "hold_mode", "size") or "size")
        row_b = QHBoxLayout()
        self.b_mem = QPushButton("全部留在内存（不落盘）")
        self.b_mem.setCheckable(True)
        self.b_mem.setCursor(Qt.PointingHandCursor)
        self.b_mem.setToolTip("无论文件多大，都只放内存，绝不写进磁盘。\n"
                             "关闭程序时这些文件会丢，界面右下角有提示。")
        self.b_mem.setChecked(mode == "mem")
        row_b.addWidget(self.b_mem)
        self.b_disk = QPushButton("全部直接落盘（不进内存）")
        self.b_disk.setCheckable(True)
        self.b_disk.setCursor(Qt.PointingHandCursor)
        self.b_disk.setToolTip("无论文件多大，收到就直接写进收件箱，内存里一点不留。")
        self.b_disk.setChecked(mode == "disk")
        row_b.addWidget(self.b_disk)
        v.addLayout(row_b)
        self.b_mem.toggled.connect(self._on_mem)
        self.b_disk.toggled.connect(self._on_disk)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("单文件暂存上限"))
        self.sp_mb = QSpinBox()
        self.sp_mb.setRange(1, 65536)
        self.sp_mb.setSuffix(" MB")
        self.sp_mb.setValue(int(round(store.hold_max_mb)))
        self.sp_mb.setToolTip("两个按钮都不按时生效：不超过这个大小的留内存，"
                             "超过的直接落盘。")
        row2.addWidget(self.sp_mb, 1)
        v.addLayout(row2)

        h = QLabel("两个按钮都不按 = 按上面的上限走：小的留内存，大的直接落盘。"
                   "内存里的文件不会自己落盘，要手动存。")
        self.lab_hint = h
        h.setWordWrap(True)
        v.addWidget(h)

        v.addSpacing(6)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("服务端口"))
        self.sp_port = QSpinBox()
        self.sp_port.setRange(1024, 65535)
        self.sp_port.setValue(int(getattr(store, "port", 33950)))
        self.sp_port.setToolTip("手机要连的就是这个端口。改完会自动重启服务，"
                                "之后手机上的地址也要跟着改。")
        row3.addWidget(self.sp_port, 1)
        v.addLayout(row3)

        ptip = QLabel("改端口后服务会重连一次，手机端右上角设置里把端口改成一样的。")
        ptip.setWordWrap(True)
        ptip.setObjectName("sub")
        v.addWidget(ptip)

        v.addSpacing(10)
        row_g = QHBoxLayout()
        row_g.addWidget(QLabel("GPU 加速编码"))
        self.cb_gpu = QCheckBox("允许用显卡编码（NVENC / QSV / AMF）")
        self.cb_gpu.setChecked(str(getattr(store, "gpu_mode", "off")) == "auto")
        self.cb_gpu.setToolTip(
            "默认关闭：只用 CPU 编码（libx264/libx265），不管什么机器都不会出问题。\n"
            "打开后会试一次硬件编码器，能用就用显卡（转码快约三四成），\n"
            "不能用就自动退回 CPU，不会报错也不会卡住。\n"
            "注意：没有独显、核显被禁用、或者显卡比较老的机器，建议保持关闭。")
        row_g.addWidget(self.cb_gpu, 1)
        v.addLayout(row_g)

        self.lab_gpu = QLabel("")
        self.lab_gpu.setWordWrap(True)
        self.lab_gpu.setObjectName("sub")
        v.addWidget(self.lab_gpu)

        v.addSpacing(6)
        row_j = QHBoxLayout()
        row_j.addWidget(QLabel("HDR 工具"))
        b_j = QPushButton("JXR 转 PNG…")
        b_j.setCursor(Qt.PointingHandCursor)
        b_j.setToolTip("把 .jxr / .wdp / .hdp / .hdr 转成 PNG")
        b_j.clicked.connect(lambda: JxrDialog(self).exec())
        row_j.addWidget(b_j)
        b_v = QPushButton("视频转码…")
        b_v.setCursor(Qt.PointingHandCursor)
        b_v.setToolTip("HDR 视频转 SDR（治发黑发灰）、修元数据、转 HDR10")
        b_v.clicked.connect(lambda: VideoDialog(self).exec())
        row_j.addWidget(b_v)
        row_j.addStretch(1)
        v.addLayout(row_j)


        row_now = QHBoxLayout()
        self.now = QLabel("")
        row_now.addWidget(self.now, 1)
        self.b_flush = QPushButton("立即全部存进收件箱")
        self.b_flush.setCursor(Qt.PointingHandCursor)
        self.b_flush.setToolTip("把内存里暂存的文件全部写进收件箱")
        self.b_flush.clicked.connect(self._flush_now)
        row_now.addWidget(self.b_flush)
        v.addLayout(row_now)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._refresh_now)
        self._tick.start(1000)
        self._refresh_now()

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_ok = QPushButton("保存")
        b_ok.setDefault(True)
        b_ok.clicked.connect(self._save)
        b_no = QPushButton("取消")
        b_no.clicked.connect(self.reject)
        btns.addWidget(b_no)
        btns.addWidget(b_ok)
        v.addLayout(btns)

    def _on_mem(self, on):
        if on and self.b_disk.isChecked():
            self.b_disk.setChecked(False)
        self._sync_hint()

    def _on_disk(self, on):
        if on and self.b_mem.isChecked():
            self.b_mem.setChecked(False)
        self._sync_hint()

    def _sync_hint(self):
        try:
            if self.b_mem.isChecked():
                self.lab_hint.setText("内存里的文件不会自动落盘；关程序就没了，"
                                      "请用下面的「立即全部存进收件箱」。")
            elif self.b_disk.isChecked():
                self.lab_hint.setText("所有文件一收到就直接写进收件箱，内存里不留。")
            else:
                self.lab_hint.setText("两个按钮都不按 = 按上面的上限走：小的留内存，"
                                      "大的直接落盘。内存里的文件不会自己落盘，要手动存。")
            self.sp_mb.setEnabled(not (self.b_mem.isChecked() or self.b_disk.isChecked()))
        except Exception:
            pass

    def _refresh_now(self):
        try:
            st = self.store.settings()
        except Exception:
            return
        n = sum(1 for it in self.store.items if it.get("pending"))
        self.now.setText("当前内存里暂存 %d 个文件，共 %.1f MB" % (n, st.get("held_mb", 0)))
        try:
            self._sync_hint()
        except Exception:
            pass
        try:
            on = self.cb_gpu.isChecked()
            tip = self.store._gpu_label() if on else "CPU"
            self.lab_gpu.setText("现在的编码方式：%s" % tip)
        except Exception:
            pass

    def _flush_now(self):
        try:
            k = self.store.flush_all()
        except Exception:
            k = 0
        self._refresh_now()
        QMessageBox.information(self, "已存入", "已把 %d 个文件写进收件箱。" % k)

    def _save(self):
        old_port = int(getattr(self.store, "port", 33950))
        mode = "mem" if self.b_mem.isChecked() else (
            "disk" if self.b_disk.isChecked() else "size")
        r = self.store.set_settings({"hold_mode": mode,
                                     "hold_max_mb": self.sp_mb.value(),
                                     "port": self.sp_port.value(),
                                     "gpu_mode": "auto" if self.cb_gpu.isChecked() else "off"})
        if self.sp_port.value() != old_port:
            self.port_result = self.sp_port.value()
        self.accept()


class JxrDialog(QDialog):
    """JXR / HDR → PNG 转换工具（电脑端）。"""

    def __init__(self, parent=None):
        QDialog.__init__(self, parent)
        self.files = []
        self.setWindowTitle("JXR 转 PNG")
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)

        tip = QLabel("把 .jxr / .wdp / .hdp / .hdr（HDR 截图）转成到处都能看的 PNG。"
                     "默认保持原尺寸，也可以先缩到指定长边。")
        tip.setWordWrap(True)
        v.addWidget(tip)

        r1 = QHBoxLayout()
        b_pick = QPushButton("选择图片…")
        b_pick.clicked.connect(self._pick)
        r1.addWidget(b_pick)
        self.lab_files = QLabel("还没选文件")
        self.lab_files.setObjectName("sub")
        r1.addWidget(self.lab_files, 1)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("输出长边上限"))
        self.sp_edge = QSpinBox()
        self.sp_edge.setRange(0, 8192)
        self.sp_edge.setValue(0)
        self.sp_edge.setSpecialValueText("0 = 原尺寸")
        self.sp_edge.setSuffix(" px")
        r2.addWidget(self.sp_edge, 1)
        v.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("输出目录"))
        self.ed_out = QLineEdit()
        self.ed_out.setText(default_png_dir())
        r3.addWidget(self.ed_out, 1)
        b_out = QPushButton("浏览…")
        b_out.clicked.connect(self._pick_dir)
        r3.addWidget(b_out)
        v.addLayout(r3)

        self.lab_st = QLabel("")
        self.lab_st.setObjectName("sub")
        self.lab_st.setWordWrap(True)
        v.addWidget(self.lab_st)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.b_go = QPushButton("开始转换")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self._run)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(self.accept)
        btns.addWidget(b_close)
        btns.addWidget(self.b_go)
        v.addLayout(btns)

    def _pick(self):
        fs, _ = QFileDialog.getOpenFileNames(
            self, "选择 HDR 图片", "",
            "HDR 图片 (*.jxr *.wdp *.hdp *.hdr);;所有文件 (*.*)")
        if not fs:
            return
        self.files = list(fs)
        names = "、".join(os.path.basename(f) for f in self.files[:3])
        more = "" if len(self.files) <= 3 else " 等 %d 个" % len(self.files)
        self.lab_files.setText(names + more)
        self.lab_st.setText("")

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选输出目录", self.ed_out.text())
        if d:
            self.ed_out.setText(d)

    def _run(self):
        if not self.files:
            self.lab_st.setText("先选几张图。")
            return
        out = (self.ed_out.text() or "").strip() or default_png_dir()
        try:
            os.makedirs(out, exist_ok=True)
        except Exception as e:
            self.lab_st.setText("输出目录建不了：%s" % e)
            return
        edge = self.sp_edge.value()
        ok = fail = 0
        errs = []
        self.b_go.setEnabled(False)
        for i, f in enumerate(self.files, 1):
            self.lab_st.setText("正在转 %d/%d：%s" % (i, len(self.files),
                                                    os.path.basename(f)))
            QApplication.processEvents()
            base = os.path.splitext(os.path.basename(f))[0] + ".png"
            dst = os.path.join(out, base)
            n = 1
            while os.path.exists(dst):     # 不覆盖已有文件
                dst = os.path.join(out, "%s_%d.png" % (base[:-4], n))
                n += 1
            try:
                _, size = linkfish_jxr.to_png_file(f, dst, edge)
                ok += 1
            except Exception as e:
                fail += 1
                errs.append("%s：%s" % (os.path.basename(f), e))
        self.b_go.setEnabled(True)
        msg = "转好了 %d 张 → %s" % (ok, out)
        if fail:
            msg += "；%d 张失败（%s）" % (fail, "；".join(errs[:2]))
        self.lab_st.setText(msg)
        if ok:
            QDesktopServices.openUrl(QUrl.fromLocalFile(out))


class VideoDialog(QDialog):
    """HDR 视频转码工具（电脑端）。

    三种模式对应两类毛病：
      · 发黑发灰   → 转 SDR（真色调映射，zscale+tonemap）
      · 元数据错   → 只修元数据（不重编码，秒完成）
      · 想留 HDR   → 转 HDR10（补齐 mastering display / max-cll）
    """

    def __init__(self, parent=None):
        QDialog.__init__(self, parent)
        self.files = []
        self.info = {}
        self.worker = None
        self._cancel = False
        self.setWindowTitle("HDR 视频转码")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(9)

        tip = QLabel("HDR 视频（BT.2020 + PQ/HLG）在普通播放器、网页里会被当成 SDR 解释，"
                     "于是发黑发灰。转成 SDR 就正常了。")
        tip.setWordWrap(True)
        v.addWidget(tip)

        self.lab_gpu = QLabel("加速：检测中…")
        self.lab_gpu.setObjectName("sub")
        v.addWidget(self.lab_gpu)
        # 探测硬件编码器要跑一次 ffmpeg（几百毫秒），别卡在 UI 线程里
        QTimer.singleShot(150, self._refresh_gpu)

        r0 = QHBoxLayout()
        b_pick = QPushButton("选择视频…")
        # 注意：这里连着的是 VideoDialog 自己的 _pick，别和 JxrDialog 的搞混
        b_pick.clicked.connect(self._pick)
        r0.addWidget(b_pick)
        self.lab_files = QLabel("还没选视频")
        self.lab_files.setObjectName("sub")
        r0.addWidget(self.lab_files, 1)
        v.addLayout(r0)

        self.lab_probe = QLabel("")
        self.lab_probe.setWordWrap(True)
        self.lab_probe.setObjectName("sub")
        v.addWidget(self.lab_probe)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("处理方式"))
        self.cb_mode = QComboBox()
        self.cb_mode.addItem("转 SDR（治发黑发灰，推荐）", "sdr")
        self.cb_mode.addItem("只修元数据（不重编码，最快）", "retag")
        self.cb_mode.addItem("转 HDR10（保留 HDR，补齐元数据）", "hdr")
        r1.addWidget(self.cb_mode, 1)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("画质"))
        self.cb_q = QComboBox()
        self.cb_q.addItem("快速（小、快）", "fast")
        self.cb_q.addItem("均衡（推荐）", "balanced")
        self.cb_q.addItem("高质量（慢、大）", "high")
        self.cb_q.setCurrentIndex(1)
        r2.addWidget(self.cb_q, 1)
        r2.addSpacing(12)
        r2.addWidget(QLabel("分辨率上限"))
        self.cb_h = QComboBox()
        for label, val in (("原尺寸", 0), ("1080p", 1080), ("720p", 720),
                           ("480p", 480)):
            self.cb_h.addItem(label, val)
        r2.addWidget(self.cb_h, 1)
        v.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("输出目录"))
        self.ed_out = QLineEdit()
        self.ed_out.setText(linkfish_video.default_out_dir(HERE))
        r3.addWidget(self.ed_out, 1)
        b_out = QPushButton("浏览…")
        b_out.clicked.connect(self._pick_dir)
        r3.addWidget(b_out)
        v.addLayout(r3)

        self.pg = QProgressBar()
        self.pg.setRange(0, 100)
        self.pg.setValue(0)
        self.pg.setTextVisible(True)
        v.addWidget(self.pg)

        self.lab_st = QLabel("")
        self.lab_st.setObjectName("sub")
        self.lab_st.setWordWrap(True)
        v.addWidget(self.lab_st)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.b_go = QPushButton("开始转码")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self._run)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(self.accept)
        btns.addWidget(b_close)
        btns.addWidget(self.b_go)
        v.addLayout(btns)

        if not linkfish_video.ready():
            self.lab_st.setText("找不到 ffmpeg：把 ffmpeg.exe 放到 tools\\ffmpeg\\bin 下面。")
        elif not linkfish_video.has_zscale():
            self.lab_st.setText("当前 ffmpeg 没带 zscale，色调映射会退化（能看但不完美）。"
                                "换成 tools\\ffmpeg 下的完整版即可。")

    def _refresh_gpu(self):
        """显示当前用的是显卡还是 CPU。

        GPU 加速默认是关的，所以正常看到的就是「用 CPU」。想开需要到
        「设置」里勾上——因为核显/无独显机器上探测硬件编码器可能白等甚至报错，
        默认给所有人关掉最安全。"""
        try:
            g = linkfish_video.gpu_info()
        except Exception:
            g = {}
        lab = (g or {}).get("label") or ""
        if lab:
            self.lab_gpu.setText(
                "加速：%s 已启用（编码走显卡，比纯 CPU 快约三四成；"
                "色调映射仍由 CPU 完成）" % lab)
        else:
            self.lab_gpu.setText(
                "加速：本次用 CPU（libx264/libx265）。"
                "想用显卡编码就到「设置」里打开 GPU 加速；"
                "核显或没有独显的机器建议保持关闭，不然可能白等甚至出错。")

    def _pick(self):
        fs, _ = QFileDialog.getOpenFileNames(
            self, "选择视频", "",
            "视频 (*.mp4 *.mov *.mkv *.avi *.wmv *.flv *.webm *.m4v *.ts *.m2ts "
            "*.3gp *.mpg *.mpeg);;所有文件 (*.*)")
        if not fs:
            return
        self.files = list(fs)
        names = "、".join(os.path.basename(f) for f in self.files[:3])
        more = "" if len(self.files) <= 3 else " 等 %d 个" % len(self.files)
        self.lab_files.setText(names + more)
        self.info = {}
        if self.files:
            QApplication.setOverrideCursor(Qt.BusyCursor)
            try:
                i = linkfish_video.probe(self.files[0])
            finally:
                QApplication.restoreOverrideCursor()
            self.info[self.files[0]] = i
            if i:
                self.lab_probe.setText("首个：%s" % linkfish_video.summary(i))
                if not i.get("hdr"):
                    self.lab_probe.setText(
                        "首个：%s（看起来不是 HDR，转 SDR 意义不大）"
                        % linkfish_video.summary(i))
            else:
                self.lab_probe.setText("首个：读不到视频信息（可能不是视频文件）")

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选输出目录", self.ed_out.text())
        if d:
            self.ed_out.setText(d)

    def _run(self):
        if not self.files:
            self.lab_st.setText("先选视频。")
            return
        if self.worker is not None and self.worker.is_alive():
            return
        out = (self.ed_out.text() or "").strip() or linkfish_video.default_out_dir(HERE)
        try:
            os.makedirs(out, exist_ok=True)
        except Exception as e:
            self.lab_st.setText("输出目录建不了：%s" % e)
            return
        mode = self.cb_mode.currentData()
        q = self.cb_q.currentData()
        h = int(self.cb_h.currentData() or 0)
        self.b_go.setEnabled(False)
        self.pg.setValue(0)
        import threading
        self.worker = threading.Thread(
            target=self._work, args=(list(self.files), out, mode, q, h), daemon=True)
        self._cancel = False
        self.worker.start()
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._tick)
        self._poll.start(400)

    def _tick(self):
        if self.worker is not None and not self.worker.is_alive():
            try:
                self._poll.stop()
            except Exception:
                pass
            self.b_go.setEnabled(True)

    def _work(self, files, out, mode, q, h):
        ok = fail = 0
        errs = []
        for i, f in enumerate(files, 1):
            base = os.path.basename(f)
            self._say("正在转 %d/%d：%s" % (i, len(files), base))
            suffix = {"sdr": "SDR", "retag": "fix", "hdr": "HDR10"}[mode]
            dst = linkfish_video.free_name(
                os.path.join(out, linkfish_video.out_name(f, suffix)))
            try:
                def cb(pct, sec, spd, _i=i):
                    tot = len(files)
                    overall = int(((i - 1) * 100 + pct) / max(1, tot))
                    self._prog(overall, "%d/%d %s  ·  %d%%  %s"
                               % (i, tot, base, pct, spd))
                if mode == "retag":
                    linkfish_video.retag(f, dst)
                    self._prog(int(i * 100 / len(files)), "已修好 %s" % base)
                elif mode == "hdr":
                    linkfish_video.to_hdr(f, dst, cb, h)
                else:
                    linkfish_video.to_sdr(f, dst, cb, q, h)
                ok += 1
            except Exception as e:
                fail += 1
                errs.append("%s：%s" % (base, str(e)[:160]))
        self._prog(100, "")
        msg = "转好了 %d 个 → %s" % (ok, out)
        if fail:
            msg += "；%d 个失败（%s）" % (fail, "；".join(errs[:2]))
        self._say(msg)
        if ok:
            QTimer.singleShot(0, lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(out)))

    def _say(self, txt):
        def f():
            self.lab_st.setText(txt)
        QTimer.singleShot(0, f)

    def _prog(self, pct, txt):
        def f():
            self.pg.setValue(max(0, min(100, int(pct))))
            if txt:
                self.lab_st.setText(txt)
        QTimer.singleShot(0, f)


class ConvertCard(QFrame):
    """转换器模式里的一张大卡片。整块可点，不只是那个按钮。"""

    def __init__(self, icon, title, desc, btn_text, on_click, parent=None):
        QFrame.__init__(self, parent)
        self.setObjectName("ccard")
        self.setCursor(Qt.PointingHandCursor)
        self._click = on_click
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(10)
        ic = QLabel(icon)
        ic.setObjectName("cico")
        ic.setFixedWidth(34)
        head.addWidget(ic, 0, Qt.AlignTop)
        tt = QLabel(title)
        tt.setObjectName("ctitle")
        head.addWidget(tt, 1)
        v.addLayout(head)
        d = QLabel(desc)
        d.setObjectName("cdesc")
        d.setWordWrap(True)
        v.addWidget(d)
        row = QHBoxLayout()
        row.addStretch(1)
        b = QPushButton(btn_text)
        b.setObjectName("cbtn")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self._run())
        row.addWidget(b)
        v.addLayout(row)

    def _run(self):
        try:
            self._click()
        except Exception as e:
            QMessageBox.warning(self, "打不开", str(e)[:300])

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._run()
        QFrame.mouseReleaseEvent(self, ev)


def default_png_dir():
    """默认输出到「收件箱/JXR转PNG」，没有收件箱就用桌面。"""
    try:
        base = os.path.dirname(os.path.abspath(__file__))
        inbox = os.path.join(base, "收件箱")
        if not os.path.isdir(inbox):
            inbox = os.path.join(os.path.dirname(base), "收件箱")
        if os.path.isdir(inbox):
            return os.path.join(inbox, "JXR转PNG")
    except Exception:
        pass
    try:
        return os.path.join(os.path.expanduser("~"), "Desktop", "JXR转PNG")
    except Exception:
        return os.getcwd()


class MainWindow(QMainWindow):
    def __init__(self):
        QMainWindow.__init__(self)
        self.setWindowTitle(APP_NAME)
        self.resize(560, 780)
        self.setMinimumSize(420, 520)
        self.setAcceptDrops(True)
        self.q = queue.Queue()

        self.fish = core.Fish(DATA, None,
                              on_item=lambda it: self.q.put(it),
                              on_seen=lambda on: self.q.put({"_seen": on}),
                              on_raise=lambda: self.q.put({"_raise": True}),
                              on_flush=lambda it: self.q.put({"_flush": it}))
        self.err = None

        # 先把窗口画出来，服务放到事件循环第一帧之后再起，
        # 这样点开就有界面，不用盯着空白等端口绑定。
        self.bubbles = {}
        self._drawn = set()          # id -> 气泡控件，落盘后原地替换
        self._build()
        self._render(self.fish.store.snapshot(local=True))

        self.tick = QTimer(self)
        self.tick.timeout.connect(self._drain)
        self.tick.start(120)

        self.stat = QTimer(self)
        self.stat.timeout.connect(self._refresh_status)
        self.stat.start(1000)
        self._refresh_status()

        self._install_drop_forwarders()
        QTimer.singleShot(0, self._start_service)

    # ---------------- 界面 ----------------
    def _build(self):
        central = QWidget()
        central.setObjectName("central")
        # 整窗只在这里设一次样式表
        central.setStyleSheet(APP_QSS)
        self.setCentralWidget(central)
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # 顶栏
        bar = QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(66)
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 10, 14, 10)
        h.setSpacing(10)

        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        self._paint_dot(False)
        h.addWidget(self.dot, 0, Qt.AlignVCenter)

        box = QVBoxLayout()
        box.setSpacing(1)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        self.sub = QLabel("启动中…")
        self.sub.setObjectName("sub")
        box.addWidget(title)
        box.addWidget(self.sub)
        h.addLayout(box, 1)

        _ip0 = lan_ip()
        self._addr_ok = bool(_ip0)
        self.addr = ("http://%s:%d/m" % (_ip0, self.fish.port)) if _ip0 else ""
        # 端口常显：不点任何东西也一眼看到现在跑的哪个端口
        self.port_tag = QLabel(":%d" % self.fish.port)
        self.port_tag.setObjectName("porttag")
        self.port_tag.setToolTip("当前服务端口 · 手机连的就是它")
        h.addWidget(self.port_tag, 0, Qt.AlignVCenter)

        b_addr = QPushButton("复制")
        b_addr.setToolTip("复制手机要访问的地址：" + self.addr)
        b_addr.setCursor(Qt.PointingHandCursor)
        b_addr.setObjectName("hbtn")
        b_addr.clicked.connect(self._copy_addr)
        h.addWidget(b_addr)

        b_box = QPushButton("收件箱")
        b_box.setCursor(Qt.PointingHandCursor)
        b_box.setObjectName("hbtn")
        b_box.clicked.connect(self._open_inbox)
        h.addWidget(b_box)

        b_set = QPushButton("设置")
        b_set.setCursor(Qt.PointingHandCursor)
        b_set.setObjectName("hbtn")
        b_set.setToolTip("内存/落盘模式、端口、GPU 加速、HDR 工具")
        b_set.clicked.connect(self._open_settings)
        h.addWidget(b_set)
        v.addWidget(bar)

        # 完整地址单独一行常显：顶栏宽度不够，塞副标题里会被按钮挤掉
        self.addr_bar = QLabel(self.addr or NO_ADDR)
        self.addr_bar.setObjectName("addrbar")
        self.addr_bar.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.addr_bar.setCursor(Qt.PointingHandCursor)
        self.addr_bar.setToolTip("手机浏览器打开这个地址 · 点一下复制")
        self.addr_bar.mousePressEvent = self._addr_press
        v.addWidget(self.addr_bar)

        # 手机还没连上时，这里给本机的转换器（连上就自动收起）
        # 用户 2026-12-12：转换器不要做成独立窗口，要嵌在在线模式里。
        self.conv_panel = QFrame()
        self.conv_panel.setObjectName("convwrap")
        cv = QVBoxLayout(self.conv_panel)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(8)
        ch = QLabel("手机还没连上？先用本地转换器")
        ch.setObjectName("chead")
        cv.addWidget(ch)
        cs = QLabel("两个都在本机跑，不用手机。手机一连上这块就自动收起。")
        cs.setObjectName("csub")
        cs.setWordWrap(True)
        cv.addWidget(cs)
        self.conv_gpu = QLabel("")
        self.conv_gpu.setObjectName("cgpu")
        self.conv_gpu.setWordWrap(True)
        cv.addWidget(self.conv_gpu)
        cv.addWidget(ConvertCard(
            "\U0001F3AC", "HDR 视频转码",
            "只修元数据（最快）、转 SDR（治发黑发灰）、转 HDR10。",
            "打开视频转码", lambda: VideoDialog(self).exec()))
        cv.addWidget(ConvertCard(
            "\U0001F5BC", "JXR / HDR 图片转 PNG",
            ".jxr / .wdp / .hdp / .hdr 批量转 PNG，可限定长边。",
            "打开图片转换", lambda: JxrDialog(self).exec()))
        self.conv_panel.setVisible(False)
        v.addWidget(self.conv_panel)

        # 消息流
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.flow = QWidget()
        self.flow.setObjectName("flow")
        self.fl = QVBoxLayout(self.flow)
        self.fl.setContentsMargins(14, 14, 14, 8)
        self.fl.setSpacing(10)
        self.fl.addStretch(1)
        self.scroll.setWidget(self.flow)
        v.addWidget(self.scroll, 1)

        # 底栏
        bot = QFrame()
        bot.setObjectName("bot")
        bl = QHBoxLayout(bot)
        bl.setContentsMargins(12, 10, 12, 12)
        bl.setSpacing(8)

        b_file = QPushButton("📎")
        b_file.setFixedSize(44, 44)
        b_file.setCursor(Qt.PointingHandCursor)
        b_file.setToolTip("选择文件发送（可多选）")
        b_file.setObjectName("bfile")
        b_file.clicked.connect(self._pick_files)
        bl.addWidget(b_file)

        self.input = Input()
        self.input.send.connect(self._send_text)
        bl.addWidget(self.input, 1)

        self.btn = QPushButton("发送")
        self.btn.setFixedSize(72, 44)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setObjectName("send")
        self.btn.clicked.connect(self._send_text)
        bl.addWidget(self.btn)
        v.addWidget(bot)

        self.input.setFocus()
        self.input.installEventFilter(self)

    def _start_service(self):
        """窗口已经上屏了，再起 HTTP/UDP 服务。"""
        try:
            self.fish.start()
        except Exception as e:
            self.err = str(e)
            self._warn()
            return
        self._refresh_status()

    def _raise_me(self):
        """另一个实例启动时请求把老窗口顶到前面。"""
        try:
            if self.isMinimized():
                self.showNormal()
            self.show()
            self.raise_()
            self.activateWindow()
            QApplication.alert(self, 1200)
        except Exception:
            pass

    def _paint_dot(self, online):
        pm = QPixmap(10, 10)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#3ddc84" if online else "#f0a020"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(0, 0, 9, 9)
        p.end()
        self.dot.setPixmap(pm)

    def _sync_addr(self):
        """端口或网卡变了就刷新地址。

        换 WiFi、换网段、插拔网线、开 VPN 都会让本机地址变，所以这里每次都
        重新要一遍网卡清单（核心里有 3 秒缓存，开销很小），一变就跟着变，
        不用重启程序、也不用用户自己去 ipconfig 里找。
        """
        try:
            ips = core.local_ips()
        except Exception:
            ips = []
        prim = ips[0]["ip"] if ips else ""
        port = self.fish.port
        sig = (prim, port, tuple(d["ip"] for d in ips[:4]))
        if getattr(self, "_addr_sig", None) == sig:
            return
        old = getattr(self, "_addr_sig", None)
        self._addr_sig = sig
        self._addr_ips = ips
        self._addr_ok = bool(prim)
        self.addr = ("http://%s:%d/m" % (prim, port)) if prim else ""
        try:
            self.port_tag.setText(":%d" % port)
            self.port_tag.setToolTip("当前服务端口 · 手机连的就是它")
        except Exception:
            pass
        try:
            self.addr_bar.setText(self.addr or NO_ADDR)
            self.addr_bar.setProperty("warn", "false" if prim else "true")
            self.addr_bar.style().unpolish(self.addr_bar)
            self.addr_bar.style().polish(self.addr_bar)
        except Exception:
            pass
        # 地址条不再是死文字：右键能看/复制本机其它网卡的地址
        try:
            if not prim:
                self.addr_bar.setToolTip(NO_ADDR_TIP)
            else:
                others = [d for d in ips[1:] if d.get("score", 0) > 0][:5]
                tip = ("%s\n手机浏览器打开这个地址 · 左键复制地址 · 右键看其它网卡"
                       % self.addr)
                if others:
                    tip += "\n\n本机还有：" + "、".join(
                        "%s（%s）" % (d["ip"], d["name"]) for d in others)
                elif len(ips) > 1:
                    tip += "\n\n（另有 %d 个网卡没连网线，已忽略）" % (len(ips) - 1)
                self.addr_bar.setToolTip(tip)
        except Exception:
            pass
        # 运行中地址变了，得让用户看得见（否则手机上突然连不上会一头雾水）
        if old and old[1] == port and old[0] != prim and prim:
            self._addr_note = "本机地址已变：%s → %s" % (old[0], prim)
            self._addr_note_until = time.time() + 12.0

    def _refresh_conv(self):
        """面板露出来时刷新一下编码方式文案（只在显示时才问 GPU）。"""
        try:
            if not self.conv_panel.isVisible():
                return
            if not linkfish_video.ready():
                self.conv_gpu.setText("\u26A0 没找到 ffmpeg，视频转码不可用；"
                                      "JXR 转 PNG 照样能用。")
                return
            self.conv_gpu.setText("视频编码：%s" % linkfish_video.gpu_label())
        except Exception:
            pass

    def _refresh_status(self):
        if self.err:
            return
        self._sync_addr()
        on = self.fish.store.phone_online()
        self._paint_dot(on)
        note = ""
        if getattr(self, "_addr_note", "") and time.time() < getattr(
                self, "_addr_note_until", 0):
            note = " · " + self._addr_note
        if not getattr(self, "_addr_ok", True):
            self.sub.setText("未检测到局域网地址 · 端口 %d%s" % (self.fish.port, note))
        elif on:
            self.sub.setText("手机已连接 · 端口 %d%s" % (self.fish.port, note))
        else:
            self.sub.setText("等待手机连接 · 端口 %d%s" % (self.fish.port, note))
        try:
            _was = self.conv_panel.isVisible()
            self.conv_panel.setVisible(not on)
            if (not on) and not _was:
                QTimer.singleShot(60, self._refresh_conv)
        except Exception:
            pass
        self._tint_addr(bool(on))

    def _tint_addr(self, on):
        try:
            self.addr_bar.setProperty("on", "true" if on else "false")
            self.addr_bar.style().unpolish(self.addr_bar)
            self.addr_bar.style().polish(self.addr_bar)
        except Exception:
            pass

    def _warn(self):
        QMessageBox.warning(self, APP_NAME, "服务没能启动：\n%s" % self.err)

    # ---------------- 剪贴板 ----------------
    def eventFilter(self, obj, ev):
        if obj is self.input and ev.type() == QEvent.KeyPress:
            if ev.matches(QKeySequence.Paste):
                md = QApplication.clipboard().mimeData()
                if md.hasImage():
                    self._send_clip_image()
                    return True
                if md.hasUrls():
                    paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
                    if paths:
                        self._send_paths(paths)
                        return True
        return QMainWindow.eventFilter(self, obj, ev)

    def _send_clip_image(self):
        img = QApplication.clipboard().image()
        if img.isNull():
            return
        tmp = os.path.join(self.fish.store.outbox,
                           "剪贴板_%s.png" % time.strftime("%Y%m%d-%H%M%S"))
        try:
            img.save(tmp, "PNG")
        except Exception:
            return
        self._send_paths([tmp])

    # ---------------- 拖放 ----------------
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls() or ev.mimeData().hasImage():
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        md = ev.mimeData()
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            if paths:
                self._send_paths(paths)
                ev.acceptProposedAction()
                return
        if md.hasImage():
            self._send_clip_image()
            ev.acceptProposedAction()

    # ---------- 拖放转发 ----------
    def _install_drop_forwarders(self):
        """滚动区视口、消息容器、输入框都装一遍，拖到哪儿都能收。

        Qt 的拖放事件只发给光标下最深的那个 widget，它要是不接受就会一路
        往上找。QTextEdit 默认是接受拖放的（会把文件名当文本插进去），
        滚动区的 viewport 又会把事件停在内部容器上，所以光在主窗口重写
        dropEvent 是不够的——用户拖到消息区中间经常什么反应都没有。
        """
        targets = []
        for obj in (getattr(self, "flow", None),
                    getattr(self, "scroll", None),
                    getattr(self, "input", None),
                    getattr(self, "fl", None)):
            if obj is None:
                continue
            try:
                if hasattr(obj, "viewport"):
                    targets.append(obj.viewport())
                targets.append(obj)
            except Exception:
                continue
        cw = self.centralWidget()
        if cw is not None:
            targets.append(cw)
        for w in targets:
            try:
                w.setAcceptDrops(True)
                w.installEventFilter(self)
            except Exception:
                continue

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            md = ev.mimeData()
            ok = md.hasUrls() or md.hasImage()
            if ok:
                if t == QEvent.Drop:
                    self.dropEvent(ev)
                else:
                    self.dragEnterEvent(ev)
                ev.setAccepted(True)
                return True
        return QMainWindow.eventFilter(self, obj, ev)

    # ---------------- 发送 ----------------
    def _pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择要发送的文件", "",
            "所有文件 (*.*)", None)
        if paths:
            self._send_paths(paths)

    def _send_text(self):
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        it = self.fish.store.add("pc", "text", text=text)
        self._append(it)

    def _send_paths(self, paths):
        for p in paths:
            try:
                if not os.path.isfile(p):
                    continue
                size = os.path.getsize(p)
                name = os.path.basename(p)
                mime = core.mimetypes.guess_type(name)[0] or ""
                cat = core.guess_cat(name, mime)
                it = self.fish.store.add("pc", "file", name=name, size=size,
                                         mime=mime, path=p, cat=cat)
                self._append(it)
            except Exception:
                continue

    # ---------------- 渲染 ----------------
    def _append(self, it):
        if not isinstance(it, dict):
            return
        # 去重：本地发出一张图时，这里会插一次，队列回推（store.on_item）还会
        # 再来一次同一个 id，电脑端就显示成两张；手机端只收到 SSE 那一次所以
        # 只有一张。按 id（没有 id 就按 seq）去重，只留第一张。
        k = it.get("id") or ("#%s" % it.get("seq"))
        # 三重去重：id、seq、以及「名字+大小+时间戳」这个稳定指纹。
        # 前两个够用，但同一张图如果被两条不同路径各 add 一次（换了 id），
        # 指纹还能拦住，不至于画成两张。
        fp = None
        if it.get("kind") == "file":
            fp = "f|%s|%s|%s" % (it.get("name"), it.get("size"), it.get("ts"))
        if (k in self.bubbles or k in self._drawn
                or (fp and fp in self._drawn)):
            return
        self._drawn.add(k)
        if fp:
            self._drawn.add(fp)
        w = Bubble(it, it.get("side") == "pc", store=self.fish.store)
        iid = it.get("id")
        if iid:
            self.bubbles[iid] = w
        self.fl.insertWidget(self.fl.count() - 1, w)
        QTimer.singleShot(30, self._scroll_bottom)

    def _scroll_bottom(self):
        sb = self.scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _render(self, snap):
        self.bubbles.clear()
        self._drawn = set()
        while self.fl.count() > 1:
            item = self.fl.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        for it in snap.get("items", []):
            w = Bubble(it, it.get("side") == "pc", store=self.fish.store)
            iid = w.item.get("id") if hasattr(w, "item") else None
            if iid:
                self.bubbles[iid] = w
            self.fl.insertWidget(self.fl.count() - 1, w)
        QTimer.singleShot(30, self._scroll_bottom)

    def _drain(self):
        got = 0
        while got < 60:
            try:
                obj = self.q.get_nowait()
            except queue.Empty:
                break
            got += 1
            if isinstance(obj, dict) and obj.get("_flush") is not None:
                self._swap_bubble(obj["_flush"])
                continue
            if isinstance(obj, dict) and obj.get("_seen") is not None:
                self._refresh_status()
                continue
            if isinstance(obj, dict) and obj.get("_raise"):
                self._raise_me()
                continue
            self._append(obj)

    # ---------------- 杂项 ----------------
    def _swap_bubble(self, it):
        """文件从内存落盘了，把同一个位置的气泡换成带「打开」按钮的版本。"""
        iid = it.get("id")
        old = self.bubbles.get(iid)
        if old is None:
            return
        try:
            idx = self.fl.indexOf(old)
            new = Bubble(it, it.get("side") == "pc", store=self.fish.store)
            self.fl.removeWidget(old)
            old.deleteLater()
            self.fl.insertWidget(idx if idx >= 0 else self.fl.count() - 1, new)
            self.bubbles[iid] = new
        except Exception:
            pass

    def _open_settings(self):
        d = SettingsDialog(self.fish.store, self.fish, self)
        d.exec()
        if d.port_result:
            self._switch_port(d.port_result)
        else:
            self._refresh_status()

    def _switch_port(self, port):
        """换了端口：重启 HTTP/UDP 服务，界面上的地址跟着变。"""
        try:
            self.fish.restart(port)
            self.err = None
        except Exception as e:
            self.err = str(e)
            self._warn()
            return
        self._sync_addr()
        self._refresh_status()
        self.sub.setText("端口已切到 %d · %s"
                         % (port, self.addr or "但还没有局域网地址"))
        QTimer.singleShot(2600, self._refresh_status)

    def _addr_press(self, ev):
        """左键复制当前地址，右键列出本机所有网卡的地址。"""
        try:
            if ev.button() == Qt.RightButton:
                self._addr_menu()
                return
        except Exception:
            pass
        self._copy_addr()

    def _addr_menu(self):
        m = QMenu(self)
        a0 = m.addAction(("复制  " + self.addr) if self.addr
                         else "（现在还探测不到局域网地址）")
        a0.setEnabled(bool(self.addr))
        a0.triggered.connect(self._copy_addr)
        ips = getattr(self, "_addr_ips", []) or []
        others = [d for d in ips if ("http://%s:%d/m" % (d["ip"], self.fish.port))
                  != self.addr]
        if others:
            m.addSeparator()
            for d in others:
                u = "http://%s:%d/m" % (d["ip"], self.fish.port)
                act = m.addAction("%s   （%s）" % (u, d["name"]))
                act.triggered.connect(
                    lambda _c=False, url=u: self._copy_url(url))
        m.addSeparator()
        act = m.addAction("重新探测本机地址")
        act.triggered.connect(self._rescan_addr)
        try:
            m.exec(self.addr_bar.mapToGlobal(self.addr_bar.rect().bottomLeft()))
        except Exception:
            pass

    def _copy_url(self, url):
        QGuiApplication.clipboard().setText(url)
        self.sub.setText("地址已复制 · %s" % url)

    def _rescan_addr(self):
        try:
            core.local_ips(refresh=True)
        except Exception:
            pass
        self._addr_sig = None
        self._sync_addr()
        self.sub.setText("已重新探测 · %s" % (self.addr or "仍然没有局域网地址"))

    def _copy_addr(self):
        if not self.addr:
            self.sub.setText("还没有局域网地址，没东西可复制")
            QTimer.singleShot(2600, self._refresh_status)
            return
        QGuiApplication.clipboard().setText(self.addr)
        self.sub.setText("地址已复制 · %s" % self.addr)
        QTimer.singleShot(2200, self._refresh_status)

    def _open_inbox(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.fish.store.inbox))

    def closeEvent(self, ev):
        try:
            self.fish.stop()
        except Exception:
            pass
        ev.accept()


def main():
    # 单实例：第二次双击只是把已经开着的那个窗口顶上来，不会开第二份
    if not instance_guard():
        raise_existing()
        return 0

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(True)
    w = MainWindow()
    w.show()
    rc = app.exec()
    try:
        w.fish.stop()
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
