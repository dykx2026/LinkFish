# -*- coding: utf-8 -*-
"""HDR 视频探测、修复与转码。

为什么需要这一层
----------------
手机（小米/iPhone）和显卡录制出来的 HDR 视频，容器里标的是
BT.2020 色域 + PQ(SMPTE2084) 或 HLG 传输特性，像素是 10bit 高动态范围。
普通播放器、WebView、聊天软件都不做色调映射，直接按 SDR/BT.709 去解释，
结果就是**发黑、发灰、对比度全丢**。

另一种常见毛病是**元数据不正确**：画面已经被压成 SDR 了，标签却还留着
smpte2084 / bt2020；或者标了 HDR 却缺 mastering display、max-cll，
播放器只能瞎猜 → 颜色偏、亮度跳。

这里给三条路，覆盖这两种毛病：

  · to_sdr()  真正的色调映射：zscale 线性化 → tonemap → 回 BT.709 8bit，
              出标准 SDR mp4，任何播放器都不会发灰。（重编码，慢）
  · retag()   不重编码，只把色彩标签写对。1 秒完成，治「元数据不正确」。
  · to_hdr()  保留 HDR10，但补齐 mastering display / max-cll 元数据。

滤镜链沿用 HandBrake / Jellyfin 那套成熟做法（zscale + tonemap），
所以要求 ffmpeg 带 libzimg —— 本目录 tools/ffmpeg 下的 full build 就是。
系统里如果只有 essentials build（无 zscale），会自动退化到 colorspace
方案并给出提示，不会直接报错。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".wmv", ".flv", ".webm", ".m4v",
             ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".3gp", ".3g2", ".mxf",
             ".vob", ".ogv", ".rmvb", ".rm", ".asf", ".divx", ".f4v", ".hevc"}

# HDR 的传输特性
TRC_HDR = {"smpte2084", "arib-std-b67", "smpte-st-2084", "smpte-st-428-2"}

_CACHE_DIR = None
_LOCK = threading.Lock()
_BIN_CACHE = {}


# --------------------------------------------------------------------------- #
# 找 ffmpeg / ffprobe
# --------------------------------------------------------------------------- #
def _here():
    return os.path.dirname(os.path.abspath(__file__))


def _cands(name):
    """按优先级给出候选路径：本目录 tools/ffmpeg → PATH → D:\\Apps\\ffmpeg。"""
    exe = name + (".exe" if os.name == "nt" else "")
    here = _here()
    out = [
        os.path.join(here, "tools", "ffmpeg", "bin", exe),
        os.path.join(here, "tools", "ffmpeg", exe),
    ]
    out.append(shutil.which(name) or "")
    out.append(os.path.join("D:\\Apps\\ffmpeg\\bin", exe))
    # imageio-ffmpeg 自带的（无 ffprobe，只能算最后兜底）
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg
            out.append(imageio_ffmpeg.get_ffmpeg_exe())
        except Exception:
            pass
    return [p for p in out if p]


def ffmpeg():
    with _LOCK:
        if "ffmpeg" in _BIN_CACHE:
            return _BIN_CACHE["ffmpeg"]
        for p in _cands("ffmpeg"):
            if p and os.path.isfile(p):
                _BIN_CACHE["ffmpeg"] = p
                return p
        _BIN_CACHE["ffmpeg"] = ""
        return ""


def ffprobe():
    with _LOCK:
        if "ffprobe" in _BIN_CACHE:
            return _BIN_CACHE["ffprobe"]
        for p in _cands("ffprobe"):
            if p and os.path.isfile(p):
                _BIN_CACHE["ffprobe"] = p
                return p
        # ffmpeg 同目录下找
        f = ffmpeg()
        if f:
            p = os.path.join(os.path.dirname(f), "ffprobe.exe")
            if os.path.isfile(p):
                _BIN_CACHE["ffprobe"] = p
                return p
        _BIN_CACHE["ffprobe"] = ""
        return ""


def has_zscale():
    """当前 ffmpeg 有没有 zscale（libzimg）。没有就只能走退化方案。"""
    with _LOCK:
        if "zscale" in _BIN_CACHE:
            return _BIN_CACHE["zscale"]
    f = ffmpeg()
    ok = False
    if f:
        try:
            r = subprocess.run([f, "-hide_banner", "-filters"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               timeout=20, creationflags=_NOCONSOLE())
            txt = (r.stdout or b"").decode("utf-8", "replace")
            ok = " zscale " in txt or "zscale " in txt.split("Filters:")[-1][:200000]
        except Exception:
            ok = False
    with _LOCK:
        _BIN_CACHE["zscale"] = ok
    return ok


# --------------------------------------------------------------------------- #
# 硬件编码器（NVENC / QSV / AMF）—— **默认关闭，用户自己开**
#   为什么默认关：探测硬件编码器必须真的编一小段，在没装驱动、核显被禁用、
#   或者是老 Intel/AMD 核显的机器上，这步会连续失败并各自等超时，最坏能把
#   启动和转码卡上几十秒，看起来就像"集显机器直接挂掉"。而且这些机器上
#   QSV/AMF 的产物质量参差，并不比 CPU 的 libx264 好。所以策略改成：
#     · off  （默认）：完全不碰 GPU，不用探测、不跑任何硬件编码器命令，
#                      一律 libx264/libx265，任何机器都不会因此出问题；
#     · auto        ：用户主动开启后才探测一次，成功就用 GPU 编码，
#                      失败就安静地退回 CPU（不会报错、不会卡住）。
#   即使在 auto 下，**滤波（色调映射）永远在 CPU 上跑**——本机这版 ffmpeg
#   没有 tonemap_cuda / libplacebo，全 GPU 链走不通；只把编码搬上显卡，
#   实测同一段 1080p HDR10 片：CPU libx264 3.17s → h264_nvenc 1.83s。
#   -hwaccel cuda 解码实测没有额外收益（滤镜要把帧下载回内存，白绕一圈），不加。
# --------------------------------------------------------------------------- #
_GPU_CACHE = {}
_GPU_MODE = "off"        # off / auto
_GPU_PROBE_TIMEOUT = 10  # 单个候选编码器的探测上限（秒），别让老机器卡住


def gpu_mode():
    return _GPU_MODE


def set_gpu_mode(mode):
    """off / auto。切到 off 会把探测结果清掉，之后再也不会调用硬件编码器。"""
    global _GPU_MODE
    m = str(mode or "").strip().lower()
    if m in ("1", "true", "on", "yes", "gpu"):
        m = "auto"
    if m not in ("off", "auto"):
        m = "off"
    with _LOCK:
        _GPU_MODE = m
        _GPU_CACHE.clear()
    return _GPU_MODE


def _try_encoder(name, extra=()):
    """真编一小段，确认这个硬件编码器在当前机器上能用（光看 -encoders 不够，
    没驱动/核显被禁用时列表里照样有名字，一跑就报错）。"""
    f = ffmpeg()
    if not f:
        return False
    cmd = [f, "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10:d=0.4",
           "-c:v", name] + list(extra) + ["-f", "null", "-"]
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,
                           timeout=_GPU_PROBE_TIMEOUT,
                           creationflags=_NOCONSOLE())
        return r.returncode == 0
    except Exception:
        return False


def gpu_info(force=False):
    """探测一次并缓存。返回 {"h264": 编码器名, "hevc": 编码器名, "label": 名字}。

    GPU 加速关着（默认）时**一个子进程都不起**，直接返回空——这正是"集显机器
    不会挂"的保证：off 状态下这个函数是纯内存操作。
    """
    if _GPU_MODE != "auto":
        return {"label": ""}
    with _LOCK:
        if _GPU_CACHE and not force:
            return _GPU_CACHE
    out = {}
    # 优先级：NVIDIA（本机）> Intel 核显 > AMD
    for codec, cands in (
            ("h264", ("h264_nvenc", "h264_qsv", "h264_amf")),
            ("hevc", ("hevc_nvenc", "hevc_qsv", "hevc_amf"))):
        for c in cands:
            extra = ["-pix_fmt", "yuv420p10le"] if codec == "hevc" else []
            if _try_encoder(c, extra):
                out[codec] = c
                break
    label = ""
    if out.get("h264"):
        tag = out["h264"].split("_")[-1].upper()
        label = {"NVENC": "NVIDIA NVENC", "QSV": "Intel QSV",
                 "AMF": "AMD AMF"}.get(tag, tag)
    out["label"] = label
    with _LOCK:
        _GPU_CACHE.clear()
        _GPU_CACHE.update(out)
    return out


def hw_ok(codec="h264"):
    return bool(gpu_info().get(codec))


def enc_tail(codec="h264", quality="balanced", crf=23):
    """拼编码参数。返回 (参数列表, 是否用了 GPU)。

    quality: fast（预览流，速度优先）/ balanced / high（画质优先）
    只有用户在设置里把「GPU 加速编码」打开（auto）且探测成功时才用显卡；
    默认 off 一律 CPU，环境变量 LF_FORCE_CPU=1 也能强制 CPU。
    """
    force_cpu = os.environ.get("LF_FORCE_CPU", "").strip() in ("1", "true", "on")
    hw = "" if force_cpu else (gpu_info().get(codec or "h264") or "")
    if hw:
        p = {"fast": "p2", "balanced": "p4", "high": "p6"}.get(quality, "p4")
        if codec == "hevc":
            return (["-c:v", hw, "-preset", p,
                     "-rc", "vbr", "-cq", str(int(crf) + 2), "-b:v", "0",
                     "-profile:v", "main10", "-pix_fmt", "yuv420p10le",
                     "-spatial-aq", "1", "-tag:v", "hvc1"], True)
        return (["-c:v", hw, "-preset", p,
                 "-rc", "vbr", "-cq", str(int(crf) + 2), "-b:v", "0",
                 "-profile:v", "high", "-pix_fmt", "yuv420p",
                 "-spatial-aq", "1"], True)
    # CPU 退路
    if codec == "hevc":
        return (["-c:v", "libx265", "-preset", "medium", "-crf", str(int(crf)),
                 "-profile:v", "main10", "-pix_fmt", "yuv420p10le",
                 "-threads", _THREADS], False)
    return (["-c:v", "libx264", "-preset", "medium", "-crf", str(int(crf)),
             "-profile:v", "high", "-pix_fmt", "yuv420p",
             "-threads", _THREADS], False)


def _NOCONSOLE():
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def ready():
    """能不能干活（ffprobe 有就够探测，转码还要 ffmpeg）。"""
    return bool(ffmpeg())


# --------------------------------------------------------------------------- #
# 探测
# --------------------------------------------------------------------------- #
def _ratio(s, default=0.0):
    try:
        if not s:
            return default
        if "/" in str(s):
            a, b = str(s).split("/", 1)
            b = float(b)
            return float(a) / b if b else default
        return float(s)
    except Exception:
        return default


def probe(path):
    """读视频的流信息。返回 dict，读不到就返回 {}（调用方按普通文件处理）。

    字段：w h fps dur codec pix_fmt bits hdr hdr_kind trc primaries space
          mastering max_cll max_fall audio acodec nch
    """
    if not path or not os.path.isfile(path):
        return {}
    p = ffprobe()
    cmd = [p, "-hide_banner", "-v", "error", "-print_format", "json",
           "-show_streams", "-show_format", path] if p else []
    d = {}
    if cmd:
        try:
            r = subprocess.run(cmd, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=60,
                               creationflags=_NOCONSOLE())
            d = json.loads((r.stdout or b"{}").decode("utf-8", "replace") or "{}")
        except Exception:
            d = {}
    if not d:
        return {}
    streams = d.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v:
        return {}
    trc = (v.get("color_transfer") or "").lower()
    prim = (v.get("color_primaries") or "").lower()
    space = (v.get("color_space") or "").lower()
    pix = (v.get("pix_fmt") or "")
    try:
        bits = int(v.get("bits_per_raw_sample") or 0)
    except Exception:
        bits = 0
    if not bits:
        m = re.search(r"(\d+)(le|be)?$", pix)
        bits = int(m.group(1)) if m and int(m.group(1)) in (10, 12, 14, 16) else 8
    side = v.get("side_data_list") or []
    mdcv = ""
    cll = ""
    for s in side:
        t = (s.get("side_data_type") or "").lower()
        if "mastering" in t:
            mdcv = s.get("display_primaries") or s.get("red_x") or ""
            if s.get("max_luminance"):
                mdcv = "max %s" % s.get("max_luminance")
        if "content light" in t:
            cll = "%s/%s" % (s.get("max_content") or s.get("max_cll") or "",
                             s.get("max_average") or s.get("max_fall") or "")
    kind = ""
    if trc in ("smpte2084", "smpte-st-2084"):
        kind = "PQ"
    elif trc in ("arib-std-b67", "smpte-st-428-2"):
        kind = "HLG"
    is_hdr = kind != "" or "2020" in prim or "2020" in space
    dur = 0.0
    try:
        dur = float(v.get("duration") or (d.get("format") or {}).get("duration") or 0)
    except Exception:
        dur = 0.0
    return {
        "w": int(v.get("width") or 0),
        "h": int(v.get("height") or 0),
        "fps": round(_ratio(v.get("avg_frame_rate") or v.get("r_frame_rate"), 0), 3),
        "dur": round(dur, 3),
        "codec": (v.get("codec_name") or "").lower(),
        "pix_fmt": pix,
        "bits": bits,
        "trc": trc,
        "primaries": prim,
        "space": space,
        "hdr_kind": kind,
        "hdr": bool(is_hdr and (kind or bits > 8)),
        "mastering": mdcv,
        "max_cll": cll,
        "audio": bool(a),
        "acodec": (a or {}).get("codec_name") or "",
        "nch": int((a or {}).get("channels") or 0),
        "size": int((d.get("format") or {}).get("size") or 0),
    }


def is_hdr(path):
    try:
        return bool(probe(path).get("hdr"))
    except Exception:
        return False


def summary(info):
    """给界面/手机端显示的一行字。"""
    if not info:
        return "读不到视频信息"
    bits = []
    if info.get("w"):
        bits.append("%dx%d" % (info["w"], info["h"]))
    if info.get("fps"):
        bits.append("%.0ffps" % info["fps"] if info["fps"] == int(info["fps"])
                    else "%sfps" % info["fps"])
    if info.get("hdr_kind"):
        bits.append("HDR " + info["hdr_kind"])
    elif info.get("hdr"):
        bits.append("HDR")
    else:
        bits.append("SDR")
    if info.get("bits"):
        bits.append("%dbit" % info["bits"])
    if info.get("codec"):
        bits.append(info["codec"])
    return " · ".join(bits)


# --------------------------------------------------------------------------- #
# 转码
# --------------------------------------------------------------------------- #
def _cache_dir():
    global _CACHE_DIR
    if _CACHE_DIR is None:
        d = os.path.join(tempfile.gettempdir(), "linkfish_video")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            d = tempfile.gettempdir()
        _CACHE_DIR = d
    return _CACHE_DIR


def _key(path, tag):
    try:
        st = os.stat(path)
        raw = "%s|%d|%d|%s" % (os.path.abspath(path), st.st_size,
                               int(st.st_mtime), tag)
    except Exception:
        raw = "%s|%s" % (path, tag)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:20]


def _vf_sdr(info, quality="balanced"):
    """把 HDR 转成 SDR 的滤镜链（真色调映射，不是简单压亮度）。

    三个踩过的坑，都在这里一次性处理掉：

    1. **缺色彩标记的源**。手机录的片子、某些转码工具出的片，标记是
       `bt2020nc/unknown/unknown`。zscale 见到 unknown 就直接报
       "no path between colorspaces"，整条链崩掉、转码 0 字节。
       给 zscale 传 pin/tin/min 也没用（实测 pin= 反而直接在解析阶段就
       报同一个错）。唯一稳的做法是链首用 **setparams** 把标记钉死，
       之后所有滤镜都能推下去。
    2. **第二级 zscale 拿不到标记**。中间 `format=gbrpf32le` 出来的帧不带
       色彩元数据，后面 `zscale=p=bt709` 又要靠它做 YUV→RGB 的矩阵换算，
       于是又报 no path。前置 setparams 之后这个问题自己就好了。
    3. **源本来就是 SDR 却被当成 HDR 处理**。旧代码只要调「转 SDR」就
       无条件套色调映射，SDR 片会被压暗、变灰 —— 等于自己造出发灰的片子。
       现在先看 info：SDR 源只把标签钉回 bt709，一帧像素都不碰。

    参数：quality = fast / balanced / high
    返回：ffmpeg -vf 的字符串（可能是 None，调用方要做判断）
    """
    info = info or {}
    kind = info.get("hdr_kind") or ""
    if not info.get("hdr"):
        # 源本来就是 SDR：只修标签，不做色调映射
        return "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"

    if has_zscale():
        tin = "arib-std-b67" if kind == "HLG" else "smpte2084"
        # npl=100：PQ/HLG 的 nominal peak，zscale 靠它把信号摆回线性光
        pre = ("setparams=color_primaries=bt2020:color_trc=%s:colorspace=bt2020nc,"
               "zscale=t=linear:npl=100,format=gbrpf32le" % tin)
        if quality == "high":
            tone = ("zscale=p=bt709:t=bt709:m=bt709:r=tv,"
                    "tonemap=tonemap=bt2390:desat=2:peak=auto,"
                    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
        else:
            tone = ("zscale=p=bt709:t=bt709:m=bt709:r=tv,"
                    "tonemap=tonemap=hable:desat=0,"
                    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
        return pre + "," + tone
    # 退路：没有 zscale 时 colorspace 只做矩阵/传输特性转换，不做真正的高光压缩
    return ("colorspace=all=bt709:iall=bt2020:fast=0,"
            "eq=brightness=0.03:contrast=1.06:saturation=1.05,format=yuv420p")


def _vf_hdr(info):
    """重建 HDR 元数据用不到滤镜，只要输出端标签正确。"""
    return None


def build_cmd(src, dst, info=None, mode="sdr", quality="balanced",
              height=0, crf=None, audio=True, faststart=True, to="auto"):
    """拼 ffmpeg 命令行。mode: sdr / retag / hdr。"""
    f = ffmpeg()
    if not f:
        raise RuntimeError("找不到 ffmpeg，无法转码")
    info = info or probe(src)
    cmd = [f, "-hide_banner", "-y", "-i", src]
    if mode == "retag":
        return _retag_cmd(src, dst, info, to)

    if mode == "hdr":
        return _hdr_cmd(src, dst, info, height, crf)

    vf = []
    if mode == "sdr":
        vf.append(_vf_sdr(info, quality))
    if height:
        # 只缩不放，且保证宽高是偶数（yuv420p 要求）
        vf.append("scale=-2:'min(%d,ih)'" % int(height))
    if vf:
        cmd += ["-vf", ",".join(vf)]
    c = crf if crf is not None else (20 if quality == "high" else 23)
    tail, _gpu = enc_tail("h264", quality, c)
    cmd += tail
    if audio and info.get("audio"):
        if info.get("acodec") in ("aac", "mp3") and mode != "hdr":
            cmd += ["-c:a", "copy"]
        else:
            cmd += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    else:
        cmd += ["-an"]
    if faststart:
        cmd += ["-movflags", "+faststart"]
    cmd += ["-map_metadata", "0", "-progress", "pipe:1", "-nostats", dst]
    return cmd


# 色彩参数编号（H.273 / ISO 23091-2）
_CP = {"bt709": 1, "bt2020": 9}
_TC = {"bt709": 1, "smpte2084": 16, "arib-std-b67": 18}
_MC = {"bt709": 1, "bt2020nc": 9, "bt2020c": 10}


def retag_target(info):
    """判断「正确的」色彩标签该是什么。

    关键判据：真正的 HDR 不可能是 8bit —— PQ/HLG 至少要 10bit 才装得下
    动态范围。所以「标着 HDR 但只有 8bit」必然是误标（常见于被压成 SDR 后
    没清标签的片子），应当改回 BT.709。
    反过来 SDR 却标成 HDR 又确实 10bit 的，无法判断，交给用户选。
    """
    if not info:
        return "bt709"
    if info.get("hdr") and int(info.get("bits") or 8) <= 8:
        return "bt709"          # 误标：8bit 装不下 HDR
    if info.get("hdr"):
        return "keep"           # 本来就是对的，别乱改
    return "bt709"


def _retag_cmd(src, dst, info, to="auto"):
    """只改色彩标签，不动像素。

    单纯 copy 视频流 + 输出 -color_* 参数是**无效**的：流拷贝时 ffmpeg 直接
    沿用输入的 codecpar，参数被忽略（实测改完仍是 PQ）。真正生效的做法是
    用 bitstream filter 改码流里的 VUI，容器层参数同时写上做双保险。
    h264/h265 有对应 bsf；其它编码退化成快速重编码。
    """
    f = ffmpeg()
    codec = (info.get("codec") or "").lower()
    tgt = to if to in ("bt709", "bt2020") else retag_target(info)
    if tgt == "keep":
        # 标签本来就对，直接把音视频拷过去，秒完成
        return [f, "-hide_banner", "-y", "-i", src, "-c", "copy",
                "-movflags", "+faststart", dst]
    if tgt == "bt2020":
        cp, tc, mc = "bt2020", ("smpte2084" if (info.get("hdr_kind") or "") == "PQ"
                                else "arib-std-b67"), "bt2020nc"
    else:
        cp, tc, mc = "bt709", "bt709", "bt709"
    tail = ["-color_primaries", cp, "-color_trc", tc, "-colorspace", mc]
    if codec == "h264":
        bsf = ("h264_metadata=colour_primaries=%d:transfer_characteristics=%d:"
               "matrix_coefficients=%d" % (_CP[cp], _TC[tc], _MC[mc]))
        return [f, "-hide_banner", "-y", "-i", src, "-c", "copy",
                "-bsf:v", bsf] + tail + ["-movflags", "+faststart", dst]
    if codec in ("hevc", "h265"):
        bsf = ("hevc_metadata=colour_primaries=%d:transfer_characteristics=%d:"
               "matrix_coefficients=%d" % (_CP[cp], _TC[tc], _MC[mc]))
        return [f, "-hide_banner", "-y", "-i", src, "-c", "copy",
                "-bsf:v", bsf] + tail + ["-movflags", "+faststart", dst]
    # 其它编码：快编一遍（比原速快得多，画质损失可控）
    et, _g = enc_tail("h264", "fast", 20)
    return [f, "-hide_banner", "-y", "-i", src] + et + \
        ["-c:a", "copy"] + tail + ["-movflags", "+faststart", dst]


def _hdr_cmd(src, dst, info, height=0, crf=22):
    """输出 HDR10（HEVC 10bit + PQ + BT.2020，补齐 mastering/max-cll）。"""
    f = ffmpeg()
    cmd = [f, "-hide_banner", "-y", "-i", src]
    vf = []
    if not info.get("hdr"):
        # 源是 SDR：线性化后按 PQ 重新编码，得到真正的 HDR10 信号
        # 一步从 SDR 线性映射到 PQ：分成「先转 linear+RGB 浮点、再转 PQ」
        # 两步走的时候，第二个 zscale 对 gbrpf32le 推不出 colorspace，会报
        # "no path between colorspaces"。单步 + 显式声明输入参数最稳。
        # pin/tin/min 必须写：手机录的片子常常没有色彩标记。
        vf.append("zscale=pin=bt709:tin=bt709:min=bt709:p=bt2020:"
                  "t=smpte2084:m=bt2020nc:r=limited:npl=100,"
                  "format=yuv420p10le")
    if height:
        vf.append("scale=-2:'min(%d,ih)'" % int(height))
    if vf:
        cmd += ["-vf", ",".join(vf)]
    tail, gpu = enc_tail("hevc", "high", crf)
    cmd += tail
    cmd += ["-color_primaries", "bt2020", "-color_trc", "smpte2084",
            "-colorspace", "bt2020nc"]
    if gpu:
        # nvenc 不认 x265-params，HDR10 的 mastering/max-cll 只能靠容器标签。
        # 显卡编出来的码流本身是 BT.2020+PQ 的合法 HDR10，播放器按容器标签
        # 也能正确识别；要严格带 SEI 元数据就用 CPU 转（设置里可以切）。
        cmd += ["-movflags", "+faststart"]
    else:
        cmd += ["-x265-params",
                "pools=%d:hdr-opt=1:repeat-headers=1:" % (int(_THREADS)//2 or 1) +
                "colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:"
                "master-display=G(13250,34500)B(7500,3000)"
                "R(34000,16000)WP(15635,16450)L(10000000,1):"
                "max-cll=1000,400"]
    if info.get("audio"):
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    else:
        cmd += ["-an"]
    if "-movflags" not in cmd:
        cmd += ["-movflags", "+faststart"]
    cmd += ["-progress", "pipe:1", "-nostats", dst]
    return cmd


_THREADS = str(max(2, min(8, (os.cpu_count() or 4))))
_FF_LOCK = threading.Lock()      # 同一时刻只允许一个 ffmpeg 进程
_INFLIGHT = {}                   # 预览转码进行中的标记
_INFLIGHT_LOCK = threading.Lock()


def run(cmd, total=0.0, on_progress=None, timeout=7200):
    """跑 ffmpeg，解析 -progress 输出。on_progress(pct, sec, speed)。

    两个关键点（都是踩过的坑）：
    * stderr 绝不能给 PIPE —— 没人读的话管道缓冲区（Windows 64KB）满了
      ffmpeg 就卡死在写 stderr 上，我们这边也卡在读 stdout，双方互等。
      所以重定向到磁盘临时文件，结束后只回读末尾几 KB 用于报错。
    * 全局串行。多个转码同时跑会瞬间吃满 CPU 和内存，用户上次就是这么
      被拖到 97% 内存死机的。
    """
    with _FF_LOCK:
        fd, errpath = tempfile.mkstemp(prefix="lf_ff_", suffix=".log")
        try:
            os.close(fd)
            errf = open(errpath, "wb")
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf,
                                 creationflags=_NOCONSOLE())
            cur = 0.0
            speed = ""
            tail = []
            try:
                for raw in iter(p.stdout.readline, b""):
                    line = raw.decode("utf-8", "replace").strip()
                    if not line:
                        continue
                    if line.startswith("out_time_ms="):
                        try:
                            cur = int(line.split("=", 1)[1]) / 1000000.0
                        except Exception:
                            pass
                    elif line.startswith("speed="):
                        speed = line.split("=", 1)[1]
                    elif line.startswith("progress="):
                        pct = 0
                        if total > 0:
                            pct = max(0, min(100, int(round(cur / total * 100))))
                        if on_progress:
                            try:
                                on_progress(pct, cur, speed)
                            except Exception:
                                pass
                p.wait(timeout=timeout)
            finally:
                try:
                    if p.poll() is None:
                        p.kill()
                        p.wait(timeout=10)
                except Exception:
                    pass
                try:
                    p.stdout.close()
                except Exception:
                    pass
                try:
                    errf.close()
                except Exception:
                    pass
            if p.returncode != 0:
                msg = ""
                try:
                    with open(errpath, "rb") as f:
                        f.seek(0, os.SEEK_END)
                        n = f.tell()
                        f.seek(max(0, n - 6144))
                        msg = f.read().decode("utf-8", "replace")
                except Exception:
                    pass
                lines = [x.strip() for x in msg.strip().splitlines() if x.strip()]
                t = " | ".join(lines[-4:]) if lines else "ffmpeg 退出码 %d" % p.returncode
                raise RuntimeError("转码失败：" + t[:600])
            return True
        finally:
            try:
                os.remove(errpath)
            except Exception:
                pass


def to_sdr(src, dst, on_progress=None, quality="balanced", height=0, crf=None):
    info = probe(src)
    cmd = build_cmd(src, dst, info, "sdr", quality, height, crf)
    run(cmd, info.get("dur") or 0, on_progress)
    return dst


def retag(src, dst, to="auto"):
    info = probe(src)
    cmd = build_cmd(src, dst, info, "retag", to=to)
    run(cmd, 0, None)
    return dst


def to_hdr(src, dst, on_progress=None, height=0, crf=22):
    info = probe(src)
    cmd = build_cmd(src, dst, info, "hdr", "high", height, crf)
    run(cmd, info.get("dur") or 0, on_progress)
    return dst


def preview_sdr(src):
    """给手机/网页预览用：转一份 720p SDR，缓存起来别重复转。
    返回 (路径, 是否命中缓存)。"""
    dst = preview_sdr_path(src)
    if os.path.isfile(dst) and os.path.getsize(dst) > 1024:
        return dst, True
    tmp = dst + ".part.mp4"
    try:
        to_sdr(src, tmp, None, "fast", 720)
        os.replace(tmp, dst)
    except Exception:
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise
    return dst, False


def poster(src, max_h=480):
    """抽一帧做封面（HDR 也做色调映射），手机小窗先看到画面就靠它。
    返回 (路径, 是否命中缓存)。抽一帧只要几百毫秒。"""
    info = probe(src)
    key = _key(src, "poster%d" % int(max_h))
    dst = os.path.join(_cache_dir(), key + ".jpg")
    if os.path.isfile(dst) and os.path.getsize(dst) > 512:
        return dst, True
    tmp = dst + ".part.jpg"
    vf = "scale=-2:'min(%d,ih)'" % int(max_h)
    if info.get("hdr"):
        vf = ("zscale=t=linear:npl=100,format=gbrpf32le,"
              "zscale=p=bt709:t=bt709:m=bt709:r=tv,format=yuv420p," + vf)
    cmd = [ffmpeg(), "-hide_banner", "-y", "-ss", "0.5", "-i", src,
           "-frames:v", "1", "-vf", vf, "-q:v", "4", tmp]
    try:
        run(cmd, 0, None, timeout=120)
        os.replace(tmp, dst)
    except Exception:
        # 0.5 秒处抽不到（超短视频）就从 0 开始再来一次
        try:
            cmd[cmd.index("-ss") + 1] = "0"
            run(cmd, 0, None, timeout=120)
            os.replace(tmp, dst)
        except Exception:
            try:
                os.remove(tmp)
            except Exception:
                pass
            raise
    return dst, False


def preview_sdr_path(src):
    return os.path.join(_cache_dir(), _key(src, "prev720") + ".mp4")


def preview_state(src):
    """返回 (状态, 路径)。状态 in: ready / running / none"""
    dst = preview_sdr_path(src)
    if os.path.isfile(dst) and os.path.getsize(dst) > 1024:
        return "ready", dst
    with _INFLIGHT_LOCK:
        if _INFLIGHT.get(dst):
            return "running", dst
    return "none", dst


def preview_async(src, on_done=None):
    """后台把 HDR 转成 720p SDR，立刻返回。转完回调 on_done(ok, dst)。"""
    st, dst = preview_state(src)
    if st == "ready":
        if on_done:
            try:
                on_done(True, dst)
            except Exception:
                pass
        return dst
    with _INFLIGHT_LOCK:
        if _INFLIGHT.get(dst):
            return dst
        _INFLIGHT[dst] = True

    def work():
        tmp = dst + ".part.mp4"
        ok = False
        try:
            to_sdr(src, tmp, None, "fast", 720)
            os.replace(tmp, dst)
            ok = True
        except Exception:
            try:
                os.remove(tmp)
            except Exception:
                pass
        finally:
            with _INFLIGHT_LOCK:
                _INFLIGHT.pop(dst, None)
            if on_done:
                try:
                    on_done(ok, dst)
                except Exception:
                    pass

    t = threading.Thread(target=work, name="lf-prev", daemon=True)
    t.start()
    return dst


def default_out_dir(root=None):
    base = root or _here()
    d = os.path.join(base, "收件箱", "视频转码")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def out_name(src, suffix="SDR"):
    stem = os.path.splitext(os.path.basename(src or "video"))[0]
    return "%s_%s.mp4" % (stem[:80], suffix)


def free_name(dst):
    if not os.path.exists(dst):
        return dst
    d, n = os.path.split(dst)
    stem, ext = os.path.splitext(n)
    i = 1
    while True:
        p = os.path.join(d, "%s(%d)%s" % (stem, i, ext))
        if not os.path.exists(p):
            return p
        i += 1
