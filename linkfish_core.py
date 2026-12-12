#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LinkFish / 内网互传  —— 服务核心

纯标准库实现：HTTP(S) 收发 + SSE 推送 + UDP 局域网自动发现。
电脑端（LinkFish.py，Qt 界面）和手机端（WebView 壳 APK）共用这一份服务。

设计要点
--------
* 一切以服务端状态为准：Store 里保存最近 N 条消息，客户端连上来先拿全量快照
  （带 boot 标识），再按 seq 接增量。断线重连、换设备都不会错乱。
* 文件不塞进 JSON：上传走 POST 原始字节流（可大文件），下载走 GET /api/file?id=
  并支持 Range（手机用系统 DownloadManager 下，视频可边下边播）。
* 手机发现电脑：手机往 255.255.255.255:33951 广播一句暗号，电脑回一个应答，
  省得手动抄 IP。
"""

import json
import mimetypes

import linkfish_jxr as jxr
from linkfish_jxr import is_jxr
import os
import queue
import re
import struct
import ctypes
import socket
import threading
import time
import urllib.parse
import uuid
import socketserver
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_SELF_CACHE = None


def _self_ips():
    """本机自己的所有地址（只算一次，懒加载，不拖启动）。"""
    global _SELF_CACHE
    if _SELF_CACHE is not None:
        return _SELF_CACHE
    ips = set(["127.0.0.1", "::1", "0.0.0.0", ""])
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("223.5.5.5", 80))
            ips.add(s.getsockname()[0])
        finally:
            s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:
        pass
    _SELF_CACHE = ips
    return ips

PORT = 33950
UDP_PORT = 33951
VERSION = "1.8.0"
MAGIC_Q = b"LINKFISH_WHO"
MAGIC_A = b"LINKFISH_HERE"

CHUNK = 256 * 1024
MAX_ITEMS = 600

# 默认：文件先留在内存里待 60 秒，攒够了再落盘；单文件/总量超上限就直接落盘
HOLD_SECS = 60.0
HOLD_MAX_MB = 256.0
HOLD_MEM_TOTAL_MB = 64.0   # 全局保底预算（只在 mem 模式做安全阀用）
HOLD_MODES = ("size", "mem", "disk")   # 按大小 / 全留内存 / 全落盘
CFG_NAME = "配置.json"

import atexit
import io
import tempfile

_TMPFILES = set()


def _cleanup_tmp():
    """退出时把预览用的临时文件清掉。"""
    for p in list(_TMPFILES):
        try:
            os.remove(p)
        except Exception:
            pass
    _TMPFILES.clear()


atexit.register(_cleanup_tmp)


# --------------------------------------------------------------------------- #
# 分类
# --------------------------------------------------------------------------- #
_IMG_EXT = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "heif", "tif",
            "tiff", "ico", "svg", "avif", "jfif",
            "jxr", "wdp", "hdp", "hdr"}          # JXR/HDR 家族
_VID_EXT = {"mp4", "mkv", "mov", "avi", "wmv", "flv", "webm", "m4v", "3gp",
            "mpg", "mpeg", "ts", "rmvb", "rm", "vob", "ogv"}
_AUD_EXT = {"mp3", "wav", "flac", "aac", "m4a", "ogg", "opus", "wma", "amr",
            "ape", "aiff", "mid", "midi"}
_DOC_EXT = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "md",
            "csv", "rtf", "odt", "ods", "odp", "epub", "json", "xml", "html"}


def guess_cat(name, mime=""):
    """把文件归成 image / video / audio / doc / file，客户端据此选展示方式。"""
    mime = (mime or "").lower()
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    ext = os.path.splitext(name or "")[1].lower().lstrip(".")
    if ext in _IMG_EXT:
        return "image"
    if ext in _VID_EXT:
        return "video"
    if ext in _AUD_EXT:
        return "audio"
    if ext in _DOC_EXT:
        return "doc"
    return "file"


def safe_name(name, default="file"):
    """去掉路径分隔符等危险字符，避免手机传上来的名字把文件写到别处。"""
    name = (name or "").replace("\\", "/").split("/")[-1].strip()
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name)
    if name in ("", ".", ".."):
        name = default
    if len(name) > 120:
        base, ext = os.path.splitext(name)
        name = base[:100] + ext
    return name


def _num(v, default, lo=None, hi=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def human_size(n):
    try:
        n = float(n)
    except Exception:
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0


# --------------------------------------------------------------------------- #
# 状态仓库
# --------------------------------------------------------------------------- #
class Store(object):
    def __init__(self, root):
        self.root = root
        self.inbox = os.path.join(root, "收件箱")      # 手机发到电脑的落这里
        self.outbox = os.path.join(root, "发件箱")     # 电脑发出去的副本（可选）
        for d in (self.inbox, self.outbox):
            try:
                os.makedirs(d, exist_ok=True)
            except Exception:
                pass
        self.boot = int(time.time() * 1000)
        self.lock = threading.RLock()
        self.seq = 0
        self.items = []
        self.subs = set()
        self.phone_seen = 0.0
        self.pc_name = socket.gethostname()
        self.on_item = None          # 回调（Qt 侧用来刷新界面）
        self.on_seen = None
        self.on_raise = None         # 回调：别的实例要求把窗口顶到前面
        self.on_flush = None         # 回调：某个内存里的文件终于落盘了

        # ---- 内存暂存（先不碰盘，等够时间再写文件）----
        self.cfg_path = os.path.join(root, CFG_NAME)
        self.cfg = {}
        try:
            if os.path.isfile(self.cfg_path):
                self.cfg = json.loads(io.open(self.cfg_path, "r",
                                              encoding="utf-8").read() or "{}")
        except Exception:
            self.cfg = {}
        self.hold_secs = _num(self.cfg.get("hold_secs"), HOLD_SECS)
        self.hold_max_mb = _num(self.cfg.get("hold_max_mb"), HOLD_MAX_MB)
        # 内存暂存模式：size=小的留内存、大的落盘；mem=全部留内存；disk=全部落盘
        self.hold_mode = str(self.cfg.get("hold_mode") or "size").strip().lower()
        if self.hold_mode not in HOLD_MODES:
            self.hold_mode = "size"
        # 不再按时间自动落盘（用户要求），due 恒为 0 表示"不会自己存盘"
        self._mem_cap = 0            # mem 模式的安全阀，0=按可用内存算
        # 服务端口也可以在 配置.json 里改（电脑端「设置」里能改）
        self.port = int(_num(self.cfg.get("port"), PORT, 1024, 65535))
        # GPU 加速编码：默认 off（任何机器都不会因为没独显/没驱动出问题）
        self.gpu_mode = str(self.cfg.get("gpu_mode") or "off").strip().lower()
        if self.gpu_mode not in ("off", "auto"):
            self.gpu_mode = "off"
        try:
            import linkfish_video as _lv
            _lv.set_gpu_mode(self.gpu_mode)
        except Exception:
            pass
        self.held_bytes = 0
        self.vinfo = {}              # 视频探测结果（id → probe 出来的 dict）
        self._tx = set()             # 正在转码的消息 id，防重复点
        self._flush_stop = False
        t = threading.Thread(target=self._flush_loop, name="lf-flush")
        t.daemon = True
        t.start()

    # ---- 消息 ----
    def add(self, side, kind="text", text="", name="", size=0, mime="",
            path="", cat="", blob=None):
        with self.lock:
            self.seq += 1
            it = {
                "id": uuid.uuid4().hex[:16],
                "seq": self.seq,
                "side": side,
                "kind": kind,
                "text": text,
                "name": name,
                "size": int(size or 0),
                "mime": mime or (mimetypes.guess_type(name)[0] or ""),
                "ts": int(time.time() * 1000),
                "path": path,
                "cat": cat or (guess_cat(name, mime) if kind == "file" else ""),
                # blob 非空 = 还在内存里，due 到了才落盘
                "blob": blob,
                "pending": blob is not None,
                # 0 = 不会自动落盘，要等用户手动「存进收件箱」
                "due": 0.0,
            }
            # 稳定标识：重启后内存 id 会变，但这个名字+大小+时间戳不变，
            # 手机端据此记住"已经下载过"
            it["dlkey"] = "%s|%d|%d" % (it["name"], it["size"], it["ts"])
            self.items.append(it)
            if len(self.items) > MAX_ITEMS:
                self.items = self.items[-MAX_ITEMS:]
        self.push({"type": "item", "item": self.pub(it, local=False)})
        if it.get("cat") == "video":
            # 探测 HDR 得调 ffprobe，几十毫秒到几百毫秒，别卡住发送方
            try:
                t = threading.Thread(target=self._probe_video,
                                     args=(it["id"],), daemon=True)
                t.start()
            except Exception:
                pass
        if self.on_item:
            try:
                self.on_item(it)
            except Exception:
                pass
        return it

    def pub(self, it, local=False):
        d = {k: it.get(k) for k in ("id", "seq", "side", "kind", "text", "name",
                                    "size", "mime", "ts", "cat", "dlkey")}
        d["pending"] = bool(it.get("pending"))
        d["jxr"] = is_jxr(d.get("name") or "")
        v = self.vinfo.get(it.get("id")) or {}
        d["vhdr"] = bool(v.get("hdr"))
        d["vhdr_kind"] = v.get("hdr_kind") or ""
        d["vsum"] = v.get("_sum") or ""
        if it.get("pending"):
            d["hmode"] = self.hold_mode
            d["left"] = 0
        if local:
            d["path"] = it.get("path") or ""
        return d

    def snapshot(self, local=False):
        with self.lock:
            items = [self.pub(i, local) for i in self.items]
            return {"type": "snapshot", "boot": self.boot, "seq": self.seq,
                    "pc": self.pc_name, "ver": VERSION, "items": items,
                    "phone_online": self.phone_online(),
                    "inbox": self.inbox, "settings": self.settings()}

    def _probe_video(self, iid):
        """后台探测一个视频是不是 HDR，探完推一条 update 让两端刷新。"""
        it = self.find(iid)
        if not it:
            return
        p = ""
        try:
            p = self.local_path(it) or ""
        except Exception:
            p = it.get("path") or ""
        if not p or not os.path.isfile(p):
            return
        try:
            import linkfish_video
            info = linkfish_video.probe(p)
            if not info:
                return
            info["_sum"] = linkfish_video.summary(info)
        except Exception:
            return
        with self.lock:
            self.vinfo[iid] = info
        it2 = self.find(iid)
        if it2:
            self.push({"type": "update", "item": self.pub(it2)})

    def transcode(self, iid, mode="sdr"):
        """把某条视频转码，转完作为一条新消息（电脑发出）推给两端。"""
        it = self.find(iid)
        if not it:
            return False, "这条消息没了"
        with self.lock:
            if iid in self._tx:
                return True, "已经在转了"
            self._tx.add(iid)

        def work():
            try:
                import linkfish_video
                p = self.local_path(it) or it.get("path") or ""
                if not p or not os.path.isfile(p):
                    raise RuntimeError("原文件不在了")
                out_dir = linkfish_video.default_out_dir(self.root)
                suffix = {"retag": "fix", "hdr": "HDR10"}.get(mode, "SDR")
                # 命名用原始文件名（p 可能是内存里临时落下的预览文件）
                dst = linkfish_video.free_name(os.path.join(
                    out_dir,
                    linkfish_video.out_name(it.get("name") or p, suffix)))
                if mode == "retag":
                    linkfish_video.retag(p, dst)
                elif mode == "hdr":
                    linkfish_video.to_hdr(p, dst)
                else:
                    linkfish_video.to_sdr(p, dst, None, "balanced")
                size = os.path.getsize(dst)
                self.add("pc", "file", name=os.path.basename(dst), size=size,
                         mime="video/mp4", path=dst, cat="video")
                self.push({"type": "toast",
                           "text": "转好了：%s" % os.path.basename(dst)})
            except Exception as e:
                self.push({"type": "toast", "text": "转码失败：%s" % str(e)[:160]})
            finally:
                with self.lock:
                    self._tx.discard(iid)

        threading.Thread(target=work, daemon=True).start()
        return True, "开始转码"

    def video_info(self, iid):
        with self.lock:
            return self.vinfo.get(iid) or {}

    def find(self, iid):
        with self.lock:
            for i in self.items:
                if i["id"] == iid:
                    return i
        return None

    # ---- 订阅（SSE） ----
    def subscribe(self):
        q = queue.Queue(maxsize=256)
        with self.lock:
            self.subs.add(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.subs.discard(q)

    def push(self, obj):
        with self.lock:
            subs = list(self.subs)
        for q in subs:
            try:
                q.put_nowait(obj)
            except queue.Full:
                pass

    # ---- 手机在线状态 ----
    def touch_phone(self):
        was = self.phone_online()
        self.phone_seen = time.time()
        if not was:
            self.push({"type": "status", "phone_online": True})
            if self.on_seen:
                try:
                    self.on_seen(True)
                except Exception:
                    pass

    def phone_online(self):
        return (time.time() - self.phone_seen) < 40 if self.phone_seen else False

    # ---- 设置 ----
    def settings(self):
        return {"hold_secs": 0,
                "hold_mode": self.hold_mode,
                "hold_max_mb": round(self.hold_max_mb, 1),
                "held_mb": round(self.held_bytes / 1048576.0, 1),
                "port": self.port,
                "gpu_mode": self.gpu_mode,
                "gpu_label": self._gpu_label(),
                "inbox": self.inbox}

    def _gpu_label(self):
        """当前实际用的编码方式，给两边界面显示用。"""
        if self.gpu_mode != "auto":
            return "CPU（GPU 加速已关闭）"
        try:
            import linkfish_video as _lv
            lab = _lv.gpu_info().get("label") or ""
            return ("%s（硬件编码）" % lab) if lab else "CPU（未检测到可用硬件编码器）"
        except Exception:
            return "CPU"

    def set_settings(self, d):
        with self.lock:
            if "hold_mode" in d:
                hm = str(d.get("hold_mode") or "size").strip().lower()
                self.hold_mode = hm if hm in HOLD_MODES else "size"
                self.cfg["hold_mode"] = self.hold_mode
            if "hold_flush_now" in d:
                pass
            if "hold_max_mb" in d:
                self.hold_max_mb = _num(d.get("hold_max_mb"), self.hold_max_mb, 1.0, 65536.0)
            port_changed = None
            if "port" in d:
                np = int(_num(d.get("port"), self.port, 1024, 65535))
                if np != self.port:
                    port_changed = np
                    self.port = np
            for it in self.items:
                if it.get("pending"):
                    it["due"] = 0.0
            self.cfg.pop("hold_secs", None)
            self.cfg["hold_max_mb"] = self.hold_max_mb
            self.cfg["port"] = self.port
            if "gpu_mode" in d:
                gm = str(d.get("gpu_mode") or "off").strip().lower()
                self.gpu_mode = gm if gm in ("off", "auto") else "off"
                self.cfg["gpu_mode"] = self.gpu_mode
                try:
                    import linkfish_video as _lv
                    _lv.set_gpu_mode(self.gpu_mode)
                except Exception:
                    pass
            try:
                io.open(self.cfg_path, "w", encoding="utf-8").write(
                    json.dumps(self.cfg, ensure_ascii=False, indent=2))
            except Exception:
                pass
        out = self.settings()
        out["port_changed"] = port_changed
        return out

    # ---- 内存暂存 → 落盘 ----
    def _flush_loop(self):
        while not self._flush_stop:
            time.sleep(0.5)
            try:
                self.flush_due()
            except Exception:
                pass

    def inbox_path_for(self, name):
        """在收件箱里给这个名字找一个不冲突的落盘路径。"""
        name = safe_name(name)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base, ext = os.path.splitext(name)
        dst = os.path.join(self.inbox, "%s_%s%s" % (stamp, base[:60], ext))
        n = 1
        while os.path.exists(dst):
            dst = os.path.join(self.inbox, "%s_%s(%d)%s" % (stamp, base[:60], n, ext))
            n += 1
        return dst

    def flush_due(self, force=False):
        """把到期的内存块写成文件；force=True 时立刻全部落盘。"""
        now = time.time()
        done = []
        with self.lock:
            for it in self.items:
                if not it.get("pending"):
                    continue
                due = it.get("due") or 0.0
                # due<=0 表示「不自动落盘」，只能手动存
                if not force and (due <= 0 or now < due):
                    continue
                blob = it.get("blob") or b""
                try:
                    dst = self.inbox_path_for(it.get("name") or "file")
                    with open(dst, "wb") as f:
                        f.write(blob)
                except Exception:
                    # 写不进去就留在内存里，下一轮再试
                    it["due"] = now + 5
                    continue
                it["path"] = dst
                it["pending"] = False
                it["blob"] = None
                it["due"] = 0.0
                self.held_bytes = max(0, self.held_bytes - len(blob))
                self._drop_tmp(it)
                done.append(it)
        for it in done:
            self.push({"type": "update", "item": self.pub(it)})
            if self.on_flush:
                try:
                    self.on_flush(it)
                except Exception:
                    pass
        return len(done)

    def _drop_tmp(self, it):
        p = it.pop("_tmp", None)
        if p:
            _TMPFILES.discard(p)
            try:
                os.remove(p)
            except Exception:
                pass

    def local_path(self, it):
        """给预览/缩略图用的可读磁盘路径。还在内存里的就临时写一份到系统
        临时目录（不算落盘到收件箱），落盘时随 _tmp 一起删掉。"""
        if not it:
            return ""
        p = it.get("path")
        if p and os.path.isfile(p):
            return p
        blob = it.get("blob")
        if blob is None:
            return ""
        tmp = it.get("_tmp")
        if tmp and os.path.isfile(tmp):
            return tmp
        try:
            fd, tmp = tempfile.mkstemp(
                prefix="lf_prev_",
                suffix=os.path.splitext(it.get("name") or "")[1][:12])
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
            it["_tmp"] = tmp
            _TMPFILES.add(tmp)
            return tmp
        except Exception:
            return ""

    def take_upload(self, name, mime, rfile, length):
        """收上传流。返回 (path, got, blob)。

        blob 非空表示先存在内存里等一会儿再落盘；文件太大或暂存被关掉时
        直接写进收件箱（path 非空）。中断会删掉半个文件。
        """
        limit = int(self.hold_max_mb * 1024 * 1024)
        mode = self.hold_mode
        if mode == "disk":
            keep = False
        elif mode == "mem":
            # 全留内存，但必须留一道安全阀：真把物理内存吃满了机器会死机
            # （上次 97% 就是内存堆太多）。超了就只能落盘，不能陪着一起挂。
            keep = 0 < length <= max(0, self._mem_headroom() - int(self.held_bytes))
        else:
            keep = 0 < length <= limit
        if keep:
            buf = bytearray()
            got = 0
            while got < length:
                b = rfile.read(min(CHUNK, length - got))
                if not b:
                    break
                buf += b
                got += len(b)
            if got < length:
                raise IOError("上传中断：只收到 %d/%d 字节" % (got, length))
            with self.lock:
                self.held_bytes += got
            # 注意：不要把 bytearray 再 bytes() 一次 —— 那会让同一个文件在
            # 内存里同时存在两份，200MB 的图瞬间变 400MB。
            return "", got, buf
        dst = self.inbox_path_for(name)
        got = 0
        try:
            with open(dst, "wb") as f:
                while got < length:
                    b = rfile.read(min(CHUNK, length - got))
                    if not b:
                        break
                    f.write(b)
                    got += len(b)
        except Exception:
            try:
                os.remove(dst)
            except Exception:
                pass
            raise
        if got < length:
            try:
                os.remove(dst)
            except Exception:
                pass
            raise IOError("上传中断：只收到 %d/%d 字节" % (got, length))
        return dst, got, None

    def _mem_headroom(self):
        """mem 模式最多能吃多少内存：可用内存的一半，且不超过 2GB。"""
        try:
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = _MS()
            m.dwLength = ctypes.sizeof(_MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            avail = int(m.ullAvailPhys)
            return max(int(HOLD_MEM_TOTAL_MB * 1048576),
                       min(2 * 1024 ** 3, avail // 2))
        except Exception:
            return int(2 * 1024 ** 3)

    def flush_one(self, iid):
        """只把指定的那一条从内存写进收件箱。"""
        it = self.find(iid)
        if not it or not it.get("pending"):
            return False
        blob = it.get("blob") or b""
        try:
            dst = self.inbox_path_for(it.get("name") or "file")
            with open(dst, "wb") as f:
                f.write(blob)
        except Exception:
            return False
        with self.lock:
            it["path"] = dst
            it["pending"] = False
            it["blob"] = None
            it["due"] = 0.0
            self.held_bytes = max(0, self.held_bytes - len(blob))
            self._drop_tmp(it)
        self.push({"type": "update", "item": self.pub(it)})
        if self.on_flush:
            try:
                self.on_flush(it)
            except Exception:
                pass
        return True

    def flush_all(self):
        """手动「全部存进收件箱」。"""
        return self.flush_due(force=True)

    def shutdown(self):
        self._flush_stop = True
        # mem 模式的语义就是"不落盘"，退出也不偷偷写盘（界面里有提示会丢）；
        # 其他模式关程序前把内存里的都存好，别丢。
        if self.hold_mode != "mem":
            try:
                self.flush_due(force=True)
            except Exception:
                pass

    def save_upload(self, name, mime, rfile, length):
        """把上传流写成文件，返回路径。中断会删掉半个文件。"""
        name = safe_name(name)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base, ext = os.path.splitext(name)
        dst = os.path.join(self.inbox, "%s_%s%s" % (stamp, base[:60], ext))
        n = 1
        while os.path.exists(dst):
            dst = os.path.join(self.inbox, "%s_%s(%d)%s" % (stamp, base[:60], n, ext))
            n += 1
        got = 0
        try:
            with open(dst, "wb") as f:
                while got < length:
                    buf = rfile.read(min(CHUNK, length - got))
                    if not buf:
                        break
                    f.write(buf)
                    got += len(buf)
        except Exception:
            try:
                os.remove(dst)
            except Exception:
                pass
            raise
        return dst, got


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "LinkFish/" + VERSION

    # 安静点，别把每个请求都打到控制台
    def log_message(self, fmt, *args):
        pass

    @property
    def st(self):
        return self.server.store

    # ---------- 工具 ----------
    def _send(self, code, body=b"", ctype="application/json; charset=utf-8",
              extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except Exception:
                pass

    def _lan_peer(self):
        """这条连接是不是局域网里别的设备（手机）发来的。"""
        try:
            ip = (self.client_address[0] or "").split("%")[0]
        except Exception:
            return False
        return ip not in _self_ips()

    def _beat(self, path):
        """任何来自手机的请求都当作心跳——手机不一定马上发东西。"""
        if path == "/api/raise":          # 这是新实例在本机发的，不算手机
            return
        if path.startswith("/api/") or path in ("/", "/m", "/m/", "/index.html"):
            if self._lan_peer():
                self.st.touch_phone()
                return
        if path == "/api/ping":           # 手机每秒轮询的保活口
            self.st.touch_phone()

    def _jself(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        return u.path, {k: v[-1] for k, v in qs.items()}

    # ---------- 分发 ----------
    def do_GET(self):
        path, q = self._jself()
        try:
            self._beat(path)
            if path in ("/", "/m", "/m/", "/index.html"):
                import linkfish_web
                html = linkfish_web.render_mobile(self.st.pc_name, VERSION)
                return self._send(200, html, "text/html; charset=utf-8")
            if path == "/api/ping":
                return self._send(200, {"ok": True, "pc": self.st.pc_name,
                                        "ver": VERSION, "boot": self.st.boot})
            if path == "/api/state":
                return self._send(200, self.st.snapshot())
            if path == "/api/settings":
                return self._send(200, self.st.settings())
            if path == "/api/events":
                return self._events(q)
            if path == "/api/view":
                import linkfish_view
                html = linkfish_view.render(self.st, q.get("id", ""))
                return self._send(200, html, "text/html; charset=utf-8")
            if path == "/api/pdfpage":
                import linkfish_view
                it = self.st.find(q.get("id", ""))
                data = None
                lp = self.st.local_path(it) if it else ""
                if lp:
                    try:
                        page = int(q.get("p") or 1)
                    except Exception:
                        page = 1
                    data = linkfish_view.pdf_page_png(lp, page)
                if not data:
                    return self._send(404, {"error": "no page"})
                return self._send(200, data, "image/png",
                                  {"Cache-Control": "max-age=600"})
            if path == "/api/raise":
                # 新实例启动时发现自己不是唯一，就请老实例把窗口顶上来
                cb = self.st.on_raise
                if cb:
                    try:
                        cb()
                    except Exception:
                        pass
                return self._send(200, {"ok": True, "pc": self.st.pc_name})
            if path == "/api/png":
                return self._png(q.get("id", ""), q)
            if path == "/api/file":
                return self._file(q.get("id", ""))
            if path == "/api/poster":
                return self._poster(q.get("id", ""))
            if path == "/api/video":
                return self._video(q.get("id", ""), q)
            if path == "/api/probe":
                d = dict(self.st.video_info(q.get("id", "")) or {})
                try:
                    import linkfish_video
                    g = linkfish_video.gpu_info()
                    d["gpu"] = g.get("label") or ""
                except Exception:
                    d["gpu"] = ""
                return self._send(200, d)
            if path == "/api/transcode":
                ok, msg = self.st.transcode(q.get("id", ""),
                                            (q.get("mode") or "sdr").lower())
                return self._send(200, {"ok": ok, "msg": msg})
            if path == "/favicon.ico":
                return self._send(404, b"", "image/x-icon")
            return self._send(404, {"error": "not found"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self._send(500, {"error": str(e)})
            except Exception:
                pass

    do_HEAD = do_GET

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        path, q = self._jself()
        try:
            self._beat(path)
            if path == "/api/settings":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8", "replace") or "{}")
                except Exception:
                    data = {}
                return self._send(200, self.st.set_settings(data))
            if path == "/api/text":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8", "replace") or "{}")
                except Exception:
                    data = {}
                text = (data.get("text") or "").strip()
                if not text:
                    return self._send(400, {"error": "empty"})
                self.st.touch_phone()
                it = self.st.add("phone", "text", text=text[:20000])
                return self._send(200, {"ok": True, "id": it["id"]})
            if path == "/api/upload":
                return self._upload(q)
            if path == "/api/transcode":
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8", "replace") or "{}")
                except Exception:
                    data = {}
                ok, msg = self.st.transcode(data.get("id") or "",
                                            (data.get("mode") or "sdr").lower())
                return self._send(200, {"ok": ok, "msg": msg})
            return self._send(404, {"error": "not found"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self._send(500, {"error": str(e)})
            except Exception:
                pass

    # ---------- 上传 ----------
    def _upload(self, q):
        name = q.get("name") or "file"
        mime = q.get("mime") or ""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0:
            return self._send(400, {"error": "no data"})
        self.st.touch_phone()
        real = safe_name(name)
        cat = guess_cat(real, mime)
        try:
            dst, got, blob = self.st.take_upload(real, mime, self.rfile, length)
        except Exception as e:
            return self._send(400, {"error": str(e)})
        it = self.st.add("phone", "file", name=real, size=got, mime=mime,
                         path=dst, cat=cat, blob=blob)
        return self._send(200, {"ok": True, "id": it["id"], "size": got})

    # ---------- 下载 ----------
    def _png(self, iid, q):
        """把 JXR/HDR 转成 PNG 返回（预览、缩略图、转存都走这里）。

        q: max=长边上限（0=原尺寸）、dl=1 表示当附件下载、n=下载文件名。
        """
        it = self.st.find(iid)
        if not it:
            return self._send(404, {"error": "gone"})
        name = it.get("name") or "image.jxr"
        try:
            p = self.st.local_path(it) or ""
        except Exception:
            p = it.get("path") or ""
        if not p or not os.path.isfile(p):
            return self._send(404, {"error": "gone"})
        try:
            max_edge = int(q.get("max") or 0)
        except Exception:
            max_edge = 0
        max_edge = max(0, min(max_edge, 8192))
        try:
            data = jxr.to_png_cached(p, max_edge)
        except Exception as e:
            return self._send(500, {"error": str(e)})
        hdr = {"Cache-Control": "max-age=300"}
        if q.get("dl"):
            out = q.get("n") or (os.path.splitext(name)[0] + ".png")
            out = safe_name(out if out.lower().endswith(".png")
                            else out + ".png", "image.png")
            hdr["Content-Disposition"] = (
                "attachment; filename=\"%s\"; filename*=UTF-8''%s"
                % (out.encode("ascii", "ignore").decode() or "image.png",
                   urllib.parse.quote(out)))
        return self._send(200, data, "image/png", hdr)

    def _file(self, iid):
        it = self.st.find(iid)
        if not it:
            return self._send(404, {"error": "gone"})
        p = it.get("path") or ""
        blob = it.get("blob")
        if blob is not None:
            return self._serve_disk("", it.get("name") or "file",
                                    it.get("mime") or "", blob=blob)
        if not (p and os.path.isfile(p)):
            return self._send(404, {"error": "gone"})
        return self._serve_disk(p, it.get("name") or os.path.basename(p),
                                it.get("mime") or "")

    def _poster(self, iid):
        """视频封面帧。手机小窗先看到画面靠它，抽一帧几百毫秒，不等转码。"""
        it = self.st.find(iid)
        if not it:
            return self._send(404, {"error": "gone"})
        try:
            p = self.st.local_path(it) or ""
        except Exception:
            p = it.get("path") or ""
        if not p or not os.path.isfile(p):
            return self._file(iid)
        try:
            import linkfish_video
            dst, _hit = linkfish_video.poster(p, 480)
        except Exception:
            return self._send(404, {"error": "no poster"})
        try:
            with open(dst, "rb") as f:
                data = f.read()
        except Exception:
            return self._send(404, {"error": "no poster"})
        return self._send(200, data, "image/jpeg",
                          {"Cache-Control": "max-age=600"})

    def _video(self, iid, q=None):
        """手机/网页预览视频。

        **默认一律原片直出**（Range 边下边播），一个字都不转。
        为什么不转：转码再快也要几秒到几分钟，为了一个"可能发灰"的理由让
        每段视频都等一遍，体验极差；而且很多 MP4 本来就是 SDR，转了纯属浪费。
        只有用户自己点了「转成 SDR」才走转码流（sdr=1），这时：
          1. 已经转好 → 直接发；
          2. 没转好   → 起后台转码，立刻回 202 告诉前端「在转，稍后再来」；
          3. status=1 → 只查状态，不触发转码。
        """
        q = q or {}
        it = self.st.find(iid)
        if not it:
            return self._send(404, {"error": "gone"})
        want_sdr = str(q.get("sdr") or "") in ("1", "true", "yes")
        if not want_sdr:
            # 没点名要 SDR —— 原片直接播，坏了就坏了
            return self._file(iid)
        info = self.st.video_info(iid)
        if not (info and info.get("hdr")):
            return self._file(iid)
        try:
            p = self.st.local_path(it) or ""
        except Exception:
            p = it.get("path") or ""
        if not p or not os.path.isfile(p):
            return self._file(iid)
        try:
            import linkfish_video
            state, dst = linkfish_video.preview_state(p)
            if q.get("status"):
                return self._send(200, {"state": state})
            if state != "ready":
                linkfish_video.preview_async(p)
                return self._send(202, {"state": "running",
                                        "retry": 3})
        except Exception:
            return self._file(iid)
        stem = os.path.splitext(it.get("name") or "video")[0]
        return self._serve_disk(dst, stem + "_SDR.mp4", "video/mp4")

    def _serve_disk(self, p, fname, mime, blob=None):
        """把磁盘文件（或内存 blob）带 Range 发出去，边下边播靠它。"""
        if blob is not None:
            size = len(blob)
        elif p and os.path.isfile(p):
            size = os.path.getsize(p)
        else:
            return self._send(404, {"error": "gone"})
        ctype = mime or mimetypes.guess_type(p)[0] or \
            "application/octet-stream"
        start, end = 0, size - 1
        code = 200
        rng = self.headers.get("Range") or ""
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
            else:                                  # bytes=-500 取末尾
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = 206
        length = end - start + 1
        fname = fname or os.path.basename(p) or "file"
        disp = "attachment; filename*=UTF-8''%s" % urllib.parse.quote(fname)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Disposition", disp)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        if code == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            if blob is not None:
                # memoryview 分块写，避免 blob[起:止] 复制出第二份大内存
                mv = memoryview(blob)
                left = length
                pos = start
                try:
                    while left > 0:
                        n = min(CHUNK, left)
                        self.wfile.write(mv[pos:pos + n])
                        pos += n
                        left -= n
                finally:
                    mv.release()
            else:
                with open(p, "rb") as f:
                    f.seek(start)
                    left = length
                    while left > 0:
                        buf = f.read(min(CHUNK, left))
                        if not buf:
                            break
                        self.wfile.write(buf)
                        left -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ---------- SSE ----------
    def _events(self, q):
        try:
            since = int(q.get("since") or 0)
        except Exception:
            since = 0
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        sub = self.st.subscribe()
        try:
            self._chunk_event({"type": "snapshot"}, snapshot=True)
            # 补发 since 之后遗漏的
            with self.st.lock:
                missed = [self.st.pub(i) for i in self.st.items if i["seq"] > since]
            for it in missed:
                self._chunk_event({"type": "item", "item": it})
            last = time.time()
            while True:
                try:
                    obj = sub.get(timeout=15)
                    self._chunk_event(obj)
                except queue.Empty:
                    self._chunk_event({"type": "hb", "t": int(time.time())})
                if time.time() - last > 12:
                    self.st.push({"type": "status",
                                  "phone_online": self.st.phone_online()})
                    last = time.time()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.st.unsubscribe(sub)
            try:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except Exception:
                pass
            self.close_connection = True

    def _chunk_event(self, obj, snapshot=False):
        if snapshot:
            obj = self.st.snapshot()
        data = "data: %s\n\n" % json.dumps(obj, ensure_ascii=False)
        raw = data.encode("utf-8")
        self.wfile.write(b"%x\r\n" % len(raw) + raw + b"\r\n")
        self.wfile.flush()


class FishServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, addr, store):
        ThreadingHTTPServer.__init__(self, addr, Handler)
        self.store = store

    def server_bind(self):
        # 默认实现会 socket.getfqdn(host) 做一次 DNS 反查，
        # 在 Windows 上常常卡 0.4 秒，启动慢的大头就是它。直接用 IP。
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host or "0.0.0.0"
        self.server_port = port



# --------------------------------------------------------------------------- #
# 本机地址探测
#
# 以前只用一个 UDP connect 223.5.5.5 的偏方猜一个地址。多网口 / 装了 VPN /
# Hyper-V / VMware / WSL 的机器上，猜出来的常常是手机根本到不了的那张网卡，
# 一换网络就「地址变了连不上」。这里改成向系统要那份真实网卡清单。
# --------------------------------------------------------------------------- #

# 名字里带这些词的网卡，手机一般连不上，排后面去
_VIRTUAL_HINTS = (
    "vmware", "virtualbox", "vbox", "hyper-v", "vethernet", "wsl", "docker",
    "tailscale", "zerotier", "wireguard", "openvpn", "tap-", "tun", "vpn",
    "npcap", "loopback", "bluetooth", "蓝牙", "虚拟", "radmin", "hamachi",
    "oray", "sunlogin", "向日葵", "parallels", "qemu", "npcap loopback",
    "teredo", "isatap", "6to4", "sangfor", "easyconnect", "anyconnect",
)
# 名字里带这些词的，通常是真正在用的那张
_LAN_HINTS = ("wlan", "wi-fi", "wifi", "无线", "以太网", "ethernet", "eth",
              "本地连接", "realtek", "intel", "802.11")


def _sockaddr_to_ip(ptr, length):
    """把 SOCKET_ADDRESS 里的 sockaddr_in / sockaddr_in6 读成字符串。"""
    try:
        if not ptr or length < 8:
            return None
        raw = ctypes.string_at(ptr, length)
        fam = struct.unpack_from("<H", raw, 0)[0]
        if fam == 2 and length >= 8:                       # AF_INET
            return socket.inet_ntoa(raw[4:8])
        if fam in (23, 10) and length >= 24:               # AF_INET6 / AF_INET6(10)
            return socket.inet_ntop(socket.AF_INET6, raw[8:24])
    except Exception:
        pass
    return None


def _raw_adapters():
    """用 GetAdaptersAddresses 拿原始网卡列表；拿不到就返回 []。"""
    if os.name != "nt":
        return []
    class _SOCKET_ADDRESS(ctypes.Structure):
        _fields_ = [("lpSockaddr", ctypes.c_void_p),
                    ("iSockaddrLength", ctypes.c_int)]

    class _UNICAST(ctypes.Structure):
        pass
    _UNICAST._fields_ = [
        ("Alignment", ctypes.c_ulonglong),
        ("Next", ctypes.POINTER(_UNICAST)),
        ("Address", _SOCKET_ADDRESS),
    ]

    class _ADAPTER(ctypes.Structure):
        pass
    _ADAPTER._fields_ = [
        ("Alignment", ctypes.c_ulonglong),
        ("Next", ctypes.POINTER(_ADAPTER)),
        ("AdapterName", ctypes.c_char_p),
        ("FirstUnicastAddress", ctypes.POINTER(_UNICAST)),
        ("FirstAnycastAddress", ctypes.c_void_p),
        ("FirstMulticastAddress", ctypes.c_void_p),
        ("FirstDnsServerAddress", ctypes.c_void_p),
        ("DnsSuffix", ctypes.c_wchar_p),
        ("Description", ctypes.c_wchar_p),
        ("FriendlyName", ctypes.c_wchar_p),
    ]

    try:
        fn = ctypes.windll.iphlpapi.GetAdaptersAddresses
    except Exception:
        return []
    fn.argtypes = [ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p,
                   ctypes.POINTER(_ADAPTER), ctypes.POINTER(ctypes.c_ulong)]
    fn.restype = ctypes.c_ulong

    AF_UNSPEC = 0
    # 跳过 anycast / multicast / dns，能少拷不少数据
    FLAGS = 0x0002 | 0x0004 | 0x0008
    size = ctypes.c_ulong(15000)
    buf = None
    for _ in range(3):
        buf = ctypes.create_string_buffer(size.value)
        rc = fn(AF_UNSPEC, FLAGS, None,
                ctypes.cast(buf, ctypes.POINTER(_ADAPTER)),
                ctypes.byref(size))
        if rc == 0:
            break
        if rc != 111:                      # 111 = ERROR_BUFFER_OVERFLOW
            return []
    else:
        return []

    out = []
    node = ctypes.cast(buf, ctypes.POINTER(_ADAPTER))
    guard = 0
    while node and guard < 200:
        guard += 1
        a = node.contents
        name = a.FriendlyName or a.Description or ""
        desc = a.Description or ""
        ips = []
        u = a.FirstUnicastAddress
        n = 0
        while u and n < 50:
            n += 1
            ip = _sockaddr_to_ip(u.contents.Address.lpSockaddr,
                                 u.contents.Address.iSockaddrLength)
            if ip:
                ips.append(ip)
            u = u.contents.Next
        out.append({"name": name, "desc": desc, "ips": ips})
        node = a.Next
    return out


def _score(ip, name):
    """给地址打分，越大越像「手机能连上的那个」。"""
    s = 0
    low = (name or "").lower()
    if ip.startswith("192.168."):
        s += 60
    elif ip.startswith("10."):
        s += 50
    elif re.match(r"^172\.(1[6-9]|2\d|3[01])\.", ip):
        s += 45
    elif ip.startswith("169.254."):
        s -= 200                       # 没拿到 DHCP 的自动地址，基本连不上
    elif ip.startswith("100."):
        s += 10                        # 可能是运营商 / VPN 段
    else:
        s += 20
    if any(h in low for h in _VIRTUAL_HINTS):
        s -= 120
    elif any(h in low for h in _LAN_HINTS):
        s += 30
    return s


def local_ips(refresh=False):
    """本机所有可用的 IPv4 地址，按「手机最可能连得上」排序。

    返回 [{"ip": "192.168.3.245", "name": "WLAN", "score": 90}, ...]
    """
    global _IPS_CACHE, _IPS_AT
    now = time.time()
    if not refresh and _IPS_CACHE and now - _IPS_AT < 3.0:
        return list(_IPS_CACHE)

    best_guess = None
    try:                                # 默认路由那张网卡，给个大加成
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("223.5.5.5", 80))
            best_guess = s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        best_guess = None

    found = {}
    for ad in _raw_adapters():
        for ip in ad["ips"]:
            if ":" in ip or ip.startswith("127.") or ip == "0.0.0.0":
                continue
            if ip.startswith("169.254."):      # 没拿到 DHCP 的自分配地址，手机连不上
                continue
            sc = _score(ip, ad["name"] + " " + ad["desc"])
            if best_guess and ip == best_guess:
                sc += 40
            if ip not in found or found[ip]["score"] < sc:
                found[ip] = {"ip": ip, "name": ad["name"] or "网卡", "score": sc}

    if not found:                       # 系统 API 拿不到就退回老办法
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
        found[ip] = {"ip": ip, "name": "本机", "score": _score(ip, "")}

    out = sorted(found.values(), key=lambda d: (-d["score"], d["ip"]))
    _IPS_CACHE = out
    _IPS_AT = now
    return list(out)


def primary_ip():
    """手机最该用的那个地址；一个能用的都没有就返回空字符串。

    绝不能返回 127.0.0.1 —— 用户照着那个地址抄到手机上永远连不上，
    而且「地址栏显示 127」跟「服务真的只能本机访问」看起来一模一样，
    排障时极容易被带沟里。空字符串由界面负责显示成「未检测到局域网地址」。
    """
    lst = local_ips()
    for d in lst:
        ip = d.get("ip") or ""
        if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
            return ip
    return ""


_IPS_CACHE = []
_IPS_AT = 0.0

# --------------------------------------------------------------------------- #
# UDP 自动发现
# --------------------------------------------------------------------------- #
class Discovery(threading.Thread):
    daemon = True

    def __init__(self, store, port=UDP_PORT, http_port=PORT):
        threading.Thread.__init__(self, name="lf-udp")
        self.store = store
        self.port = port
        self.http_port = http_port
        self.stop_flag = False
        self.sock = None

    # 每隔这么久主动喊一嗓子（手机不用先问也能发现电脑）
    ANNOUNCE_EVERY = 2.5

    def payload(self):
        """通告内容：LINKFISH_HERE <端口> <a,b,c> <电脑名>

        第二个字段是这台机器全部候选地址（逗号分隔、按可连性排序）。手机
        拿到后逐个试，比只认包的源地址稳：多网卡 / 双频 WiFi / 开了 VPN 的
        机器上，包从哪张网卡出去和手机实际能连的那张未必是同一张。
        老版本手机端只读第一个字段，多出来的字段它自己会忽略，不会坏。
        """
        ips = []
        try:
            for d in local_ips():
                ip = d.get("ip") or ""
                if not ip or ip.startswith("127.") or ip.startswith("169.254."):
                    continue
                if ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        try:
            name = (self.store.pc_name or "PC").encode("utf-8")
        except Exception:
            name = b"PC"
        return (MAGIC_A + b" " + str(self.http_port).encode() + b" "
                + ",".join(ips[:4]).encode("ascii") + b" " + name)

    def _targets(self):
        """广播目标：全局广播 + 每张网卡的定向广播地址。

        不少路由器/AP 会丢掉 255.255.255.255，但对本网段的 x.x.x.255 照放，
        两个都发才稳。
        """
        tgt = ["255.255.255.255"]
        try:
            for d in local_ips():
                ip = d.get("ip") or ""
                parts = ip.split(".")
                if len(parts) != 4 or ip.startswith("127.") or ip.startswith("169.254."):
                    continue
                b = ".".join(parts[:3]) + ".255"
                if b not in tgt:
                    tgt.append(b)
        except Exception:
            pass
        return tgt

    def run(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            except Exception:
                pass
            s.bind(("", self.port))
            s.settimeout(0.4)
            self.sock = s
        except Exception:
            return
        last = 0.0
        while not self.stop_flag:
            now = time.time()
            if now - last >= self.ANNOUNCE_EVERY:
                last = now
                try:
                    pkt = self.payload()
                    for t in self._targets():
                        try:
                            s.sendto(pkt, (t, self.port))
                        except Exception:
                            pass
                except Exception:
                    pass
            try:
                data, peer = s.recvfrom(512)
            except socket.timeout:
                continue
            except Exception:
                break
            if not data.startswith(MAGIC_Q):
                continue
            try:
                s.sendto(self.payload(), peer)
            except Exception:
                pass
        try:
            s.close()
        except Exception:
            pass

    def stop(self):
        self.stop_flag = True


# --------------------------------------------------------------------------- #
# 组装
# --------------------------------------------------------------------------- #
def port_free(port, host="0.0.0.0"):
    """用本地 bind 试探端口空不空。

    别用 connect_ex：Windows 上连本机没监听的端口会一直等到超时才返回，
    白白卡 0.4 秒 —— 这就是以前启动慢的主要原因。
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


class Fish(object):
    """把 Store + HTTP + UDP 打包，Qt 端只需要 start()/stop()/store。"""

    def __init__(self, root, port=None, on_item=None, on_seen=None,
                 on_raise=None, on_flush=None):
        self.store = Store(root)
        self.store.on_item = on_item
        self.store.on_seen = on_seen
        self.store.on_raise = on_raise
        self.store.on_flush = on_flush
        self.port = int(port or self.store.port)
        self.httpd = None
        self.thread = None
        self.udp = None

    def start(self):
        # 端口以 store 里的配置为准（「设置」里改完立刻生效）
        self.port = int(getattr(self.store, "port", self.port))
        if not port_free(self.port):
            raise RuntimeError("端口 %d 已被占用，可能已经开着一个内网互传了" % self.port)
        self.httpd = FishServer(("0.0.0.0", self.port), self.store)
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       kwargs={"poll_interval": 0.4},
                                       name="lf-http", daemon=True)
        self.thread.start()
        self.udp = Discovery(self.store, UDP_PORT, self.port)
        self.udp.start()
        return self

    def restart(self, port=None):
        """换端口重开服务。store 不动，内存里等落盘的文件一个都不丢。"""
        if port:
            self.port = int(port)
            try:
                self.store.port = int(port)
            except Exception:
                pass
        try:
            if self.httpd is not None:
                self.httpd.shutdown()
                self.httpd.server_close()
        except Exception:
            pass
        try:
            if self.udp is not None:
                self.udp.stop()
        except Exception:
            pass
        self.httpd = None
        self.thread = None
        self.udp = None
        time.sleep(0.15)
        return self.start()

    def stop(self):
        try:
            self.store.shutdown()      # 内存里还没落盘的存好
        except Exception:
            pass
        try:
            if self.udp:
                self.udp.stop()
            if self.httpd:
                self.httpd.shutdown()
                self.httpd.server_close()
        except Exception:
            pass
