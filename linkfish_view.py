# -*- coding: utf-8 -*-
"""LinkFish / 内网互传 —— 在线预览

电脑端负责把「手机 WebView 自己打不开的东西」转成它能显示的样子：

    PDF            → 逐页渲染成 PNG（PyMuPDF），手机滑着看
    Word .docx     → 段落 + 表格的 HTML
    Excel .xlsx    → 表格 HTML（限制行列，避免几万行糊死手机）
    PPT .pptx      → 每页一张卡片
    txt/csv/md/代码 → <pre>（自动识别 UTF-8 / GBK / UTF-16）
    图片/视频/音频  → 原生标签

一切纯离线，不联网、不装额外东西（除了本机已有的四个库）。
PDF 页图缓存在系统临时目录，不往工作目录丢垃圾。
"""

import html
import os
import re
import shutil
import tempfile
import time
import zipfile

# 预览缓存（放系统 temp，程序退出不管，系统自己会清）
_CACHE_ROOT = os.path.join(tempfile.gettempdir(), "linkfish_preview")
_CACHE_TTL = 3600          # 秒；超过就整体清掉重建

_TEXT_EXT = {"txt", "md", "markdown", "log", "csv", "tsv", "json", "xml",
             "html", "htm", "css", "js", "py", "java", "c", "h", "cpp", "ini",
             "yaml", "yml", "toml", "bat", "sh", "sql", "conf", "properties"}
_TEXT_MAX = 512 * 1024     # 文本最多读这么多
_OFFICE_MAX = 60 * 1024 * 1024   # Office 文件超过这个只给下载


def _cache_dir():
    """按小时分桶，启动时顺手清掉过期的。"""
    try:
        now = int(time.time())
        if os.path.isdir(_CACHE_ROOT):
            for name in os.listdir(_CACHE_ROOT):
                p = os.path.join(_CACHE_ROOT, name)
                try:
                    if now - os.path.getmtime(p) > _CACHE_TTL:
                        shutil.rmtree(p, ignore_errors=True)
                except Exception:
                    pass
        d = os.path.join(_CACHE_ROOT, "s%d" % (now // _CACHE_TTL))
        os.makedirs(d, exist_ok=True)
        return d
    except Exception:
        return tempfile.gettempdir()


# --------------------------------------------------------------------------- #
# 文本解码
# --------------------------------------------------------------------------- #
def decode_text(raw):
    """按 BOM → UTF-8 → GBK → latin-1 的顺序试，中文日志基本都能出来。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        try:
            return raw.decode("utf-16")
        except Exception:
            pass
    for enc in ("utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("latin-1", "replace")


def read_text(path, limit=_TEXT_MAX):
    try:
        with open(path, "rb") as f:
            raw = f.read(limit + 1)
    except Exception as e:
        return "读取失败：%s" % e, False
    cut = len(raw) > limit
    return decode_text(raw[:limit]), cut


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #
def _open_pdf(path):
    try:
        import pymupdf
    except Exception:
        try:
            import fitz as pymupdf
        except Exception:
            return None
    try:
        return pymupdf.open(path)
    except Exception:
        return None


def pdf_pages(path):
    doc = _open_pdf(path)
    if doc is None:
        return 0
    try:
        return doc.page_count
    finally:
        try:
            doc.close()
        except Exception:
            pass


def pdf_page_png(path, page, zoom=2.0):
    """返回第 page 页（1 起）的 PNG 字节；失败返回 None。缓存到临时目录。"""
    try:
        key = "%s_%s_%s.png" % (abs(hash(path)), page, int(zoom * 10))
        dst = os.path.join(_cache_dir(), key)
        if os.path.isfile(dst) and os.path.getsize(dst) > 0:
            with open(dst, "rb") as f:
                return f.read()
        doc = _open_pdf(path)
        if doc is None:
            return None
        try:
            if page < 1 or page > doc.page_count:
                return None
            pg = doc.load_page(page - 1)
            pix = pg.get_pixmap(matrix=pymupdf_matrix(zoom))
            data = pix.tobytes("png")
        finally:
            try:
                doc.close()
            except Exception:
                pass
        try:
            tmp = dst + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dst)
        except Exception:
            pass
        return data
    except Exception:
        return None


def pymupdf_matrix(zoom):
    try:
        import pymupdf
    except Exception:
        import fitz as pymupdf
    return pymupdf.Matrix(zoom, zoom)


# --------------------------------------------------------------------------- #
# Office
# --------------------------------------------------------------------------- #
def _esc(s):
    return html.escape(str(s if s is not None else ""))


def docx_html(path):
    try:
        import docx
    except Exception:
        return None
    try:
        d = docx.Document(path)
    except Exception as e:
        return '<p class="bad">Word 打不开：%s</p>' % _esc(e)
    out = []
    for p in d.paragraphs:
        t = (p.text or "").strip()
        if not t:
            out.append('<div class="gap"></div>')
            continue
        style = ""
        try:
            style = (p.style.name or "").lower()
        except Exception:
            pass
        tag = "p"
        if "heading 1" in style or "标题 1" in style:
            tag = "h1"
        elif "heading 2" in style or "标题 2" in style:
            tag = "h2"
        elif "heading 3" in style or "标题 3" in style:
            tag = "h3"
        elif "list" in style or "列表" in style:
            tag = "li"
        out.append("<%s>%s</%s>" % (tag, _esc(t), tag))
    for tb in d.tables:
        rows = []
        for r in tb.rows:
            cells = "".join("<td>%s</td>" % _esc(c.text.strip()) for c in r.cells)
            rows.append("<tr>%s</tr>" % cells)
        if rows:
            out.append('<table class="tb">%s</table>' % "".join(rows))
    return "".join(out) or '<p class="dim">这个 Word 里没有文字（可能是纯图片）。</p>'


def xlsx_html(path, max_rows=400, max_cols=30):
    try:
        import openpyxl
    except Exception:
        return None
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:
        return '<p class="bad">Excel 打不开：%s</p>' % _esc(e)
    out = []
    try:
        for ws in wb.worksheets[:8]:
            out.append('<div class="sheet">%s</div>' % _esc(ws.title))
            out.append('<table class="tb">')
            n = 0
            for row in ws.iter_rows(max_row=max_rows, max_col=max_cols,
                                    values_only=True):
                cells = "".join("<td>%s</td>" % _esc("" if v is None else v)
                                for v in row)
                out.append("<tr>%s</tr>" % cells)
                n += 1
            out.append("</table>")
            if n >= max_rows:
                out.append('<p class="dim">只显示前 %d 行，看全的请下载。</p>'
                           % max_rows)
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return "".join(out) or '<p class="dim">空表格。</p>'


def pptx_html(path):
    try:
        from pptx import Presentation
    except Exception:
        return None
    try:
        prs = Presentation(path)
    except Exception as e:
        return '<p class="bad">PPT 打不开：%s</p>' % _esc(e)
    out = []
    for i, slide in enumerate(prs.slides, 1):
        buf = []
        for shape in slide.shapes:
            txt = ""
            try:
                if shape.has_text_frame:
                    txt = shape.text_frame.text
            except Exception:
                pass
            if txt and txt.strip():
                buf.append("<p>%s</p>" % _esc(txt.strip()))
        note = ""
        try:
            if slide.has_notes_slide:
                note = (slide.notes_slide.notes_text_frame.text or "").strip()
        except Exception:
            pass
        body = "".join(buf) or '<p class="dim">（这页只有图/形状）</p>'
        if note:
            body += '<p class="note">备注：%s</p>' % _esc(note)
        out.append('<div class="slide"><div class="sn">第 %d 页</div>%s</div>'
                   % (i, body))
    return "".join(out) or '<p class="dim">这个 PPT 里没有文字。</p>'


# --------------------------------------------------------------------------- #
# 主入口：给 /api/view 用的整页 HTML
# --------------------------------------------------------------------------- #
_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0f1116;color:#e8ebf2;
 font:15px/1.7 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
#h{position:sticky;top:0;z-index:9;display:flex;align-items:center;gap:10px;
 padding:calc(env(safe-area-inset-top) + 9px) 13px 9px;background:#151821;
 border-bottom:1px solid #232734}
#h a{color:#8fb4ff;text-decoration:none;font-size:14px;flex:0 0 auto}
#h .n{flex:1;min-width:0;font-size:13.5px;font-weight:600;white-space:nowrap;
 overflow:hidden;text-overflow:ellipsis}
#h .d{flex:0 0 auto;font-size:11.5px;color:#7f879b;background:#283250;
 border-radius:8px;padding:5px 10px;color:#cfe0ff;text-decoration:none}
#b{padding:14px 14px calc(env(safe-area-inset-bottom) + 24px)}
pre{white-space:pre-wrap;word-break:break-word;font:12.5px/1.6 Consolas,monospace;
 background:#12151d;border:1px solid #232734;border-radius:10px;padding:12px;margin:0}
h1{font-size:19px;margin:18px 0 8px}h2{font-size:17px;margin:16px 0 7px}
h3{font-size:15.5px;margin:14px 0 6px}
p{margin:8px 0}
li{margin:4px 0 4px 18px}
.gap{height:9px}
img.pic{max-width:100%;border-radius:10px;display:block;margin:0 auto}
video.pic{width:100%;border-radius:10px;background:#000}
audio.pic{width:100%}
.pg{width:100%;display:block;margin:0 0 12px;border-radius:8px;background:#1b1f2a}
.tb{border-collapse:collapse;width:100%;font-size:12.5px;margin:8px 0;
 display:block;overflow-x:auto;white-space:nowrap}
.tb td{border:1px solid #2a3040;padding:6px 9px;vertical-align:top}
.tb tr:nth-child(odd) td{background:#151821}
.sheet{font-weight:600;color:#8fb4ff;margin:16px 0 4px;font-size:13.5px}
.slide{background:#151821;border:1px solid #232734;border-radius:12px;
 padding:13px 15px;margin:0 0 12px}
.slide p{margin:6px 0;font-size:14px}
.sn{font-size:11.5px;color:#7f879b;margin-bottom:6px}
.note{color:#9aa3b8;font-size:12.5px;border-left:2px solid #2a3040;
 padding-left:9px;margin-top:10px}
.dim{color:#7f879b}
.bad{color:#ff8b8b}
.tip{background:#151821;border:1px solid #232734;border-radius:12px;padding:16px;
 text-align:center;color:#9aa3b8;font-size:13.5px;line-height:2}
.tip a{display:inline-block;margin-top:10px;background:#4f8bff;color:#fff;
 text-decoration:none;border-radius:10px;padding:9px 18px;font-size:14px}
"""


def _page(title, body, name="", dl="", extra_head=""):
    return ("<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,"
            "viewport-fit=cover,maximum-scale=3\"><title>%s</title>"
            "<style>%s</style>%s</head><body>"
            "<div id=\"h\"><a href=\"javascript:history.back()\">‹ 返回</a>"
            "<div class=\"n\">%s</div>%s</div><div id=\"b\">%s</div>"
            "</body></html>"
            % (_esc(title), _CSS,
               extra_head,
               _esc(name or title),
               ('<a class=\"d\" href=\"%s\" download>下载</a>' % _esc(dl)) if dl else "",
               body))


def render(store, iid):
    """根据文件类型返回整页预览 HTML。"""
    it = store.find(iid)
    if not it:
        return _page("找不到", '<div class="tip">这条消息已经不在了（程序重启过）。</div>')
    try:
        path = store.local_path(it) or ""
    except Exception:
        path = it.get("path") or ""
    name = it.get("name") or "文件"
    cat = it.get("cat") or ""
    size = it.get("size") or 0
    if not path or not os.path.isfile(path):
        return _page(name, '<div class="tip">文件不在磁盘上了。</div>', name)
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    dl = "/api/file?id=%s&n=%s" % (iid, _quote(name))

    # 图片 / 视频 / 音频：原生就能放
    if cat == "image":
        from linkfish_jxr import is_jxr
        if is_jxr(name):
            # 浏览器/WebView 都不认 JXR，现转成 PNG 再看；按钮给「转成 PNG 存手机」
            jdl = "/api/png?id=%s&max=0&dl=1&n=%s" % (
                iid, _quote(os.path.splitext(name)[0] + ".png"))
            tip = ('<div class="dim" style="margin-bottom:8px">HDR 已转成 PNG 预览，'
                   '原图看清下载。</div>')
            return _page(name,
                         tip + '<img class="pic" src="/api/png?id=%s&max=2048">'
                         % iid, name, jdl)
        return _page(name, '<img class="pic" src="/api/file?id=%s">' % iid,
                     name, dl)
    if cat == "video":
        return _page(name, '<video class="pic" controls autoplay playsinline '
                           'preload="metadata" src="/api/file?id=%s"></video>'
                     % iid, name, dl)
    if cat == "audio":
        return _page(name, '<audio class="pic" controls autoplay preload="auto" '
                           'src="/api/file?id=%s"></audio>' % iid, name, dl)

    try:
        fsize = os.path.getsize(path)
    except Exception:
        fsize = size

    # PDF
    if ext == "pdf":
        n = pdf_pages(path)
        if n <= 0:
            return _page(name, '<div class="tip">这个 PDF 解不开（可能加密或损坏）。'
                               '<br><a href="%s" download>下载到手机看</a></div>'
                         % dl, name, dl)
        imgs = "".join(
            '<img class="pg" loading="lazy" src="/api/pdfpage?id=%s&p=%d">'
            % (iid, i) for i in range(1, n + 1))
        return _page(name, '<div class="dim" style="margin-bottom:10px">'
                           '共 %d 页</div>%s' % (n, imgs), name, dl)

    # 文本类
    if ext in _TEXT_EXT or (cat == "doc" and ext in _TEXT_EXT):
        txt, cut = read_text(path)
        body = "<pre>%s</pre>" % _esc(txt)
        if cut:
            body += ('<p class="dim">只显示前 %d KB，看全的请下载。</p>'
                     % (_TEXT_MAX // 1024))
        return _page(name, body, name, dl)

    # Office / 其他：大文件直接劝下载
    if fsize > _OFFICE_MAX:
        return _page(name, '<div class="tip">文件比较大（%.1f MB），手机上转不动，'
                           '直接下载吧。<br><a href="%s" download>保存到手机</a></div>'
                     % (fsize / 1048576.0, dl), name, dl)

    body = None
    if ext == "docx":
        body = docx_html(path)
    elif ext in ("xlsx", "xlsm"):
        body = xlsx_html(path)
    elif ext == "pptx":
        body = pptx_html(path)
    elif ext in ("doc", "xls", "ppt"):
        body = ('<div class="tip">老版 .%s 格式电脑端也解析不了，'
                '请下载后用手机上的 Office 打开。<br>'
                '<a href="%s" download>保存到手机</a></div>' % (ext, dl))

    if body is None:
        # 未知类型：能当文本读就当文本，不然劝下载
        if is_probably_text(path):
            txt, cut = read_text(path)
            return _page(name, "<pre>%s</pre>%s"
                         % (_esc(txt),
                            '<p class="dim">只显示前面一部分。</p>' if cut else ""),
                         name, dl)
        return _page(name, '<div class="tip">这种格式没法在线预览。<br>'
                           '<a href="%s" download>保存到手机</a></div>' % dl,
                     name, dl)

    return _page(name, body, name, dl)


def _quote(s):
    import urllib.parse
    return urllib.parse.quote(s or "")


def is_probably_text(path):
    """看前 2KB 有没有 NUL / 控制字符，判断是不是文本。"""
    try:
        with open(path, "rb") as f:
            raw = f.read(2048)
    except Exception:
        return False
    if not raw:
        return True
    if b"\x00" in raw and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    bad = sum(1 for b in raw if b < 9 or (13 < b < 32))
    return bad / float(len(raw)) < 0.05
