# -*- coding: utf-8 -*-
"""JXR / HDR 图片解码。

借 Windows 自带的 WIC（Windows Imaging Component）把 .jxr / .wdp / .hdp / .hdr
解成 PNG，供两端预览、缩略图和「JXR 转 PNG」工具共用。

关键坑（沿用 agent.py 里踩过的结论）：
· 走 PowerShell 的 -EncodedCommand（UTF-16LE），彻底绕开引号转义和 GBK/UTF-8 打架；
· HDR 浮点帧不能再用 [BitmapFrame]::Create($f) 包一层，会抛 0x80070006（E_HANDLE），
  必须把解码器给出的帧直接 Add 给编码器 —— 所以缩放不放在 WIC 里做，交给 PIL。
"""
import base64
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import threading

JXR_EXT = {".jxr", ".wdp", ".hdp", ".hdr"}

_LOCK = threading.Lock()
_CACHE_DIR = None


def is_jxr(name):
    """按扩展名判断是不是 JXR/HDR。pdf/word 之类不会误判。"""
    return os.path.splitext(str(name or ""))[1].lower() in JXR_EXT


def _cache_dir():
    global _CACHE_DIR
    if _CACHE_DIR is None:
        d = os.path.join(tempfile.gettempdir(), "linkfish_jxr")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            d = tempfile.gettempdir()
        _CACHE_DIR = d
    return _CACHE_DIR


def _wic_png(path, timeout=180):
    """WIC 解码第一帧 → 原尺寸 PNG 字节（未缩放，保证不碰 E_HANDLE 那个坑）。"""
    p = str(path).replace("'", "''")
    ps = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -AssemblyName PresentationCore | Out-Null;"
        "$u=New-Object System.Uri('" + p + "');"
        "$d=[System.Windows.Media.Imaging.BitmapDecoder]::Create($u,"
        "[System.Windows.Media.Imaging.BitmapCreateOptions]::PreservePixelFormat,"
        "[System.Windows.Media.Imaging.BitmapCacheOption]::OnLoad);"
        "$f=$d.Frames[0];"
        "$e=New-Object System.Windows.Media.Imaging.PngBitmapEncoder;"
        "$e.Frames.Add($f);"
        "$ms=New-Object System.IO.MemoryStream;"
        "$e.Save($ms);"
        "[Convert]::ToBase64String($ms.ToArray())"
    )
    enc = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
    flags = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-STA",
                            "-EncodedCommand", enc],
                           capture_output=True, timeout=timeout,
                           creationflags=flags)
    except FileNotFoundError:
        raise RuntimeError("系统里找不到 PowerShell，无法解码 HDR 图片。")
    except subprocess.TimeoutExpired:
        raise RuntimeError("JXR 解码超时（%d 秒），图太大或文件损坏。" % timeout)
    out = (r.stdout or b"").decode("ascii", "ignore").strip()
    if r.returncode != 0 or not out:
        err = (r.stderr or b"").decode("utf-8", "replace").strip()[:300]
        raise RuntimeError("JXR 解码失败：" + (err or "PowerShell 没有返回内容"))
    try:
        raw = base64.b64decode(out)
    except Exception:
        raise RuntimeError("JXR 解码失败：返回的不是有效图片数据")
    if not raw:
        raise RuntimeError("JXR 解码失败：结果为空")
    return raw


def _resize_png(raw, max_edge):
    """PNG 字节缩到长边 max_edge（只缩不放）。失败就原样返回，不因为缩放搞挂预览。"""
    if not max_edge or max_edge <= 0:
        return raw
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            w, h = im.size
            m = max(w, h)
            if m <= max_edge:
                return raw
            s = max_edge / float(m)
            im2 = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
            if im2.mode not in ("RGB", "RGBA", "L", "LA"):
                im2 = im2.convert("RGB")
            buf = io.BytesIO()
            im2.save(buf, "PNG", optimize=True)
            return buf.getvalue()
    except Exception:
        return raw


def to_png(path, max_edge=0):
    """JXR → PNG 字节。max_edge>0 时缩到长边不超过它。"""
    if not os.path.isfile(path):
        raise RuntimeError("文件不存在：%s" % path)
    with _LOCK:                      # PowerShell 并发起多了反而慢，串起来
        raw = _wic_png(path)
    return _resize_png(raw, max_edge)


def to_png_cached(path, max_edge=0):
    """带磁盘缓存的版本：同一张图、同一参数只解一次（预览/缩略图会反复要）。"""
    try:
        st = os.stat(path)
        key = "%s|%d|%d|%d" % (os.path.abspath(path), st.st_size,
                              int(st.st_mtime), int(max_edge or 0))
    except Exception:
        return to_png(path, max_edge)
    h = hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:20]
    dst = os.path.join(_cache_dir(), h + ".png")
    if os.path.isfile(dst) and os.path.getsize(dst) > 0:
        try:
            with open(dst, "rb") as f:
                return f.read()
        except Exception:
            pass
    raw = to_png(path, max_edge)
    try:
        tmp = dst + ".part"
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, dst)
    except Exception:
        pass
    return raw


def to_png_file(src, dst, max_edge=0):
    """转成文件，返回 (输出路径, 字节数)。dst 目录不存在会自动建。"""
    raw = to_png(src, max_edge)
    d = os.path.dirname(os.path.abspath(dst))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(dst, "wb") as f:
        f.write(raw)
    return dst, len(raw)


def clear_cache(older_than=86400):
    """清掉过期的缓存 PNG（默认一天前）。程序退出时顺手调用。"""
    import time
    d = _cache_dir()
    now = time.time()
    n = 0
    try:
        for fn in os.listdir(d):
            if not fn.endswith(".png"):
                continue
            fp = os.path.join(d, fn)
            try:
                if now - os.path.getmtime(fp) > older_than:
                    os.remove(fp)
                    n += 1
            except Exception:
                pass
    except Exception:
        pass
    return n
