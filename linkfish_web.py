# -*- coding: utf-8 -*-
"""LinkFish 手机端页面（由电脑端实时下发，改样式不用重装 APK）"""

_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,maximum-scale=1">
<meta name="theme-color" content="#0f1116">
<title>内网互传</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{height:100%;margin:0}
body{background:#0f1116;color:#e8ebf2;
  font:15px/1.55 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
  display:flex;flex-direction:column;overflow:hidden}
#top{flex:0 0 auto;display:flex;align-items:center;gap:10px;
  padding:calc(env(safe-area-inset-top) + 10px) 14px 10px;
  background:#151821;border-bottom:1px solid #232734}
#dot{width:9px;height:9px;border-radius:50%;background:#f0a020;flex:0 0 auto;
  box-shadow:0 0 0 3px rgba(240,160,32,.14)}
#dot.on{background:#3ddc84;box-shadow:0 0 0 3px rgba(61,220,132,.15)}
#dot.off{background:#e5484d;box-shadow:0 0 0 3px rgba(229,72,77,.15)}
.who{flex:1;min-width:0}
.who b{display:block;font-size:15px;font-weight:600;white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis}
.who span{font-size:11.5px;color:#7f879b}
#gear{background:#222736;border:0;color:#aab2c5;font-size:17px;width:34px;height:34px;
  border-radius:10px;line-height:1}

#list{flex:1 1 auto;overflow-y:auto;overflow-x:hidden;padding:14px 12px 6px;
  -webkit-overflow-scrolling:touch}
.row{display:flex;margin-bottom:10px}
.row.me{justify-content:flex-end}
.bub{max-width:84%;border-radius:14px;padding:9px 12px;background:#1b1f2a;
  border:1px solid #262b3a;word-break:break-word;white-space:pre-wrap;font-size:14.5px}
.row.me .bub{background:#2a56bd;border-color:#2a56bd;color:#fff}
.card{max-width:84%;background:#1b1f2a;border:1px solid #262b3a;border-radius:14px;
  padding:10px 12px;min-width:190px}
.row.me .card{background:#1e2a45;border-color:#2a3a5e}
.fhead{display:flex;align-items:center;gap:9px}
.ico{width:34px;height:34px;flex:0 0 auto;border-radius:9px;background:#252b3b;
  display:flex;align-items:center;justify-content:center;font-size:17px}
.fname{font-size:13.5px;font-weight:600;word-break:break-all;line-height:1.35}
.fmeta{font-size:11.5px;color:#858da2;margin-top:2px}
.acts{display:flex;gap:8px;margin-top:9px;flex-wrap:wrap}
.acts a,.acts button{border:0;border-radius:9px;padding:6px 12px;
  font-size:12.5px;color:#cfe0ff;background:#283250;text-decoration:none;line-height:1.4}
.acts button.dl{background:#4f8bff;color:#fff}
.acts #toast{position:fixed;left:50%;bottom:96px;transform:translateX(-50%) translateY(8px);background:rgba(28,34,48,.96);color:#dbe4f5;border:1px solid #2c3b58;border-radius:12px;padding:9px 16px;font-size:13px;opacity:0;transition:opacity .22s,transform .22s;pointer-events:none;z-index:99;max-width:82vw;text-align:center;}
#toast.show{opacity:1;transform:translateX(-50%) translateY(0);}
button.jxr{background:#2a2050;color:#c9b8ff;border:1px solid #4a3a80;}
button.jxr:hover{background:#352a63;}
button.dl.got{background:#1d3a2b;color:#6fdc9a}
.acts button.dl:disabled{opacity:.65}
img.prev,video.prev{max-width:100%;border-radius:10px;margin-top:8px;display:block;
  background:#000;max-height:340px}
audio.prev{width:100%;margin-top:8px}
.time{font-size:10.5px;color:#6e7688;margin:3px 3px 0;text-align:right}
.vwrap{position:relative;margin-top:8px;border-radius:10px;overflow:hidden;
  background:#0b0e14;line-height:0}
.vwrap .poster{width:100%;display:block;border-radius:10px}
.vwrap .vbtn{position:absolute;left:50%;top:50%;width:52px;height:52px;
  margin:-26px 0 0 -26px;border-radius:50%;background:rgba(0,0,0,.55);
  color:#fff;font-size:22px;line-height:52px;text-align:center;
  border:1px solid rgba(255,255,255,.28)}
.vwait{height:120px;display:flex;align-items:center;justify-content:center;
  color:#9fb0cc;font-size:13px;background:#0b0e14;border-radius:10px;margin-top:8px}
.row.other .time{text-align:left}
.pend{opacity:.75}
.bar{height:4px;border-radius:2px;background:#2b3243;margin-top:8px;overflow:hidden}
.bar i{display:block;height:100%;width:0;background:#4f8bff;transition:width .15s}
#empty{color:#5b6377;text-align:center;font-size:13px;padding:60px 20px;line-height:1.9}

#bar{flex:0 0 auto;background:#151821;border-top:1px solid #232734;
  padding:8px 10px calc(env(safe-area-inset-bottom) + 8px)}
#tools{display:flex;gap:7px;overflow-x:auto;padding-bottom:8px;scrollbar-width:none}
#tools::-webkit-scrollbar{display:none}
.tool{flex:0 0 auto;border:1px solid #2a3040;background:#1d2230;color:#c6cee0;
  border-radius:10px;padding:7px 12px;font-size:12.5px;white-space:nowrap}
.tool:active{background:#2b3348}
#row{display:flex;align-items:flex-end;gap:8px}
#txt{flex:1;min-height:40px;max-height:120px;resize:none;border-radius:12px;
  border:1px solid #2a3040;background:#1d2230;color:#e8ebf2;padding:10px 12px;
  font:15px/1.4 inherit;outline:none}
#send{flex:0 0 auto;height:40px;padding:0 18px;border:0;border-radius:12px;
  background:#4f8bff;color:#fff;font-size:15px;font-weight:600}
#send:disabled{background:#31384a;color:#7c8496}

/* ---------- 自研文件选择器（全屏抽屉）---------- */
#pick{position:fixed;inset:0;z-index:50;background:#0f1116;display:flex;
  flex-direction:column;transform:translateY(100%);transition:transform .22s ease}
#pick.on{transform:translateY(0)}
#pick.hide{display:none}
.pk-top{flex:0 0 auto;display:flex;align-items:center;gap:10px;
  padding:calc(env(safe-area-inset-top) + 10px) 12px 10px;
  background:#151821;border-bottom:1px solid #232734}
.pk-top .ttl{flex:1;min-width:0;font-size:15px;font-weight:600;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pk-x{background:#222736;border:0;color:#aab2c5;font-size:15px;width:32px;height:32px;
  border-radius:9px;line-height:1}
.pk-go{background:#4f8bff;border:0;color:#fff;font-size:13px;font-weight:600;
  height:32px;padding:0 13px;border-radius:9px}
.pk-go:disabled{background:#2b3243;color:#6d768a}
.pk-sw{flex:0 0 auto;display:flex;gap:6px;padding:8px 12px 0;overflow-x:auto;
  scrollbar-width:none;background:#0f1116}
.pk-sw::-webkit-scrollbar{display:none}
.pk-sw button{flex:0 0 auto;border:1px solid #2a3040;background:#1d2230;
  color:#c6cee0;border-radius:9px;padding:6px 12px;font-size:12.5px}
.pk-sw button.on{background:#2f4a86;border-color:#4466b0;color:#fff}
.pk-sea{flex:0 0 auto;padding:8px 12px}
.pk-sea input{width:100%;border:1px solid #2a3040;background:#1d2230;color:#e8ebf2;
  border-radius:10px;padding:9px 12px;font:14px/1.4 inherit;outline:none}
#pk-list{flex:1 1 auto;overflow-y:auto;-webkit-overflow-scrolling:touch;
  padding:0 8px calc(env(safe-area-inset-bottom) + 12px)}
.pk-it{display:flex;align-items:center;gap:10px;padding:9px 4px;
  border-bottom:1px solid #1b1f2a}
.pk-th{width:44px;height:44px;flex:0 0 auto;border-radius:9px;background:#252b3b;
  display:flex;align-items:center;justify-content:center;font-size:19px;overflow:hidden}
.pk-th img{width:100%;height:100%;object-fit:cover;display:block}
.pk-nm{flex:1;min-width:0}
.pk-nm b{display:block;font-size:13.5px;font-weight:500;word-break:break-all;
  line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
  overflow:hidden}
.pk-nm span{font-size:11.5px;color:#858da2}
.pk-tk{width:22px;height:22px;flex:0 0 auto;border-radius:50%;
  border:2px solid #3a4257;position:relative}
.pk-it.sel .pk-tk{background:#4f8bff;border-color:#4f8bff}
.pk-it.sel .pk-tk:after{content:'';position:absolute;left:6px;top:2px;width:6px;
  height:11px;border:2px solid #fff;border-top:0;border-left:0;transform:rotate(42deg)}
.pk-msg{color:#5b6377;text-align:center;font-size:13px;padding:44px 20px;line-height:1.9}
.pk-perm{color:#e8ebf2;font-size:13.5px;padding:30px 18px;line-height:1.9}
.pk-perm button{margin-top:14px;border:0;border-radius:10px;background:#4f8bff;
  color:#fff;font-size:14px;padding:10px 16px}
.nopp{padding:10px 12px;border-radius:10px;background:#1d2230;border:1px dashed #3a4257;margin-top:6px}
.npt{font-size:12.5px;color:#9aa3b8;margin-bottom:8px;line-height:1.5}
.npb{border:0;border-radius:9px;background:#4f8bff;color:#fff;font-size:12.5px;padding:7px 12px}

/* ---------- 进场动画：整页慢慢浮上来，气泡一条一条滑进来 ---------- */
@keyframes lfDown{from{opacity:0;transform:translateY(-12px)}to{opacity:1;transform:none}}
@keyframes lfUp{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}
@keyframes lfRow{from{opacity:0;transform:translateY(12px) scale(.985)}to{opacity:1;transform:none}}
@keyframes lfShot{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:none}}
#top{animation:lfDown .52s cubic-bezier(.22,.61,.36,1) both}
#list{animation:lfShot .6s cubic-bezier(.22,.61,.36,1) .08s both}
#bar{animation:lfUp .56s cubic-bezier(.22,.61,.36,1) .14s both}
.row.new{animation:lfRow .42s cubic-bezier(.22,.61,.36,1) both}
.tool{transition:background .18s ease,transform .18s ease}
.tool:active{transform:scale(.95)}
#send{transition:background .2s ease,transform .16s ease}
#send:active{transform:scale(.96)}
#gear{transition:background .2s ease,transform .3s ease}
#gear:active{transform:rotate(36deg) scale(.94)}
.acts button,.acts a{transition:background .18s ease,transform .16s ease}
.acts button:active,.acts a:active{transform:scale(.96)}
.pk-it{transition:background .18s ease}
.pk-it:active{background:#191d27}

/* ---------- 设置抽屉 ---------- */
#set{position:fixed;inset:0;z-index:60;background:#0f1116;display:flex;
  flex-direction:column;transform:translateY(100%);
  transition:transform .34s cubic-bezier(.22,.61,.36,1)}
#set.on{transform:translateY(0)}
#set.hide{display:none}
.set-body{flex:1 1 auto;overflow-y:auto;
  padding:18px 16px calc(env(safe-area-inset-bottom) + 26px)}
.set-cur{background:#161b26;border:1px solid #232a3a;border-radius:11px;
  padding:11px 13px;margin-bottom:18px;font-size:13px;color:#9aa3b8}
.set-cur b{color:#8fb4ff;font-weight:600}
.set-lab{font-size:12.5px;color:#8b93a7;margin:0 0 8px}
.set-row{display:flex;align-items:center;gap:8px;margin-bottom:14px}
.set-row input{flex:1;min-width:0;border:1px solid #2a3040;background:#1d2230;
  color:#e8ebf2;border-radius:11px;padding:12px 13px;font:15px/1.4 inherit;outline:none}
.set-row input:focus{border-color:#3c5a9e}
.set-row input.port{flex:0 0 102px;text-align:center}
.set-row .colon{color:#5b6377;font-size:15px}
.set-primary{width:100%;border:0;border-radius:11px;background:#4f8bff;color:#fff;
  font-size:15px;font-weight:600;padding:13px;margin-bottom:10px}
.set-primary:active{background:#3f79e8}
.set-ghost{width:100%;border:1px solid #2a3040;border-radius:11px;background:#1d2230;
  color:#c6cee0;font-size:14px;padding:12px;margin-bottom:10px}
.set-ghost:active{background:#252c3d}
.set-item{display:flex;align-items:center;gap:10px;background:#1b1f2a;
  border:1px solid #262b3a;border-radius:11px;padding:11px 12px;margin-bottom:8px}
.set-item .t{flex:1;min-width:0}
.set-item b{display:block;font-size:13.5px;font-weight:600}
.set-item span{font-size:11.5px;color:#7f879b}
.set-item button{width:auto;margin:0;padding:7px 13px;font-size:12.5px;
  border-radius:8px;border:0;background:#4f8bff;color:#fff}
.set-tip{color:#5c6478;font-size:12px;line-height:1.8;margin-top:8px}
.sheet{position:fixed;left:0;right:0;bottom:0;z-index:60;background:#161b26;
  border-top:1px solid #2a3040;border-radius:16px 16px 0 0;padding:14px 14px 18px;
  box-shadow:0 -8px 30px rgba(0,0,0,.5);animation:sheetup .22s ease}
@keyframes sheetup{from{transform:translateY(100%)}to{transform:translateY(0)}}
.sheet .sh{font-size:15px;font-weight:600;color:#e8ebf2;margin-bottom:6px}
.sheet .sline{font-size:12.5px;color:#96a0b5;line-height:1.6;margin-bottom:10px}
.sheet .sacts{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
.sheet .sacts button{flex:1;min-width:96px;padding:10px 8px;border-radius:10px;
  border:1px solid #2f3648;background:#1e2432;color:#cdd4e2;font-size:13px;cursor:pointer}
.sheet .sacts button.pri{background:#2a56bd;border-color:#2a56bd;color:#fff}
</style>
</head>
<body>
<div id="top">
  <div id="dot"></div>
  <div class="who"><b>__PC__</b><span id="sub">连接中…</span></div>
  <button id="gear">⚙</button>
</div>

<div id="list"><div id="empty">连上了就能互传<br>拖文件、发文字、拍照都行</div></div>

<div id="bar">
  <div id="tools">
    <button class="tool" data-t="cam">📷 拍照</button>
    <button class="tool" data-t="img">🖼 图片</button>
    <button class="tool" data-t="vid">🎬 视频</button>
    <button class="tool" data-t="aud">🎵 音频</button>
    <button class="tool" data-t="any">📄 文件</button>
  </div>
  <div id="row">
    <textarea id="txt" rows="1" placeholder="输入文字…"></textarea>
    <button id="send">发送</button>
  </div>
</div>

<div id="pick" class="hide">
  <div class="pk-top">
    <button class="pk-x" id="pk-x">✕</button>
    <div class="ttl" id="pk-ttl">选择文件</div>
    <button class="pk-go" id="pk-go" disabled>发送</button>
  </div>
  <div class="pk-sw" id="pk-sw">
    <button data-k="image">🖼 图片</button>
    <button data-k="video">🎬 视频</button>
    <button data-k="audio">🎵 音频</button>
    <button data-k="file">📄 文件</button>
  </div>
  <div class="pk-sea"><input id="pk-q" placeholder="搜索文件名…"></div>
  <div id="pk-list"></div>
</div>

<div id="set" class="hide">
  <div class="pk-top">
    <button class="pk-x" id="set-x">✕</button>
    <div class="ttl">设置</div>
  </div>
  <div class="set-body">
    <div class="set-cur" id="set-cur">当前连接：<b>—</b></div>
    <div class="set-cur" id="set-gpu">电脑编码方式：<b>—</b></div>
    <div class="set-lab">电脑地址</div>
    <div class="set-row">
      <input id="set-ip" placeholder="192.168.1.10" inputmode="decimal" autocomplete="off">
      <span class="colon">:</span>
      <input id="set-port" class="port" placeholder="33950" inputmode="numeric" autocomplete="off">
    </div>
    <button class="set-primary" id="set-go">用这个地址连接</button>
    <button class="set-ghost" id="set-scan">🔍 自动查找电脑</button>
    <div id="set-found"></div>
    <div class="set-tip">
      端口要和电脑上显示的保持一致（电脑顶栏那个蓝色数字）。<br>
      电脑上「设置」里换了端口，这里跟着改一下就行。<br>
      只在这台电脑和手机之间直连，不经过任何服务器。
    </div>
  </div>
</div>

<input type="file" id="f_cam" accept="image/*" capture="environment" hidden>
<input type="file" id="f_img" accept="image/png,image/jpeg,image/gif,image/webp,image/bmp,image/heic,image/heif,image/avif,image/svg+xml,image/tiff,image/x-icon,image/vnd.ms-photo,image/jxr,.png,.jpg,.jpeg,.gif,.webp,.bmp,.heic,.heif,.avif,.svg,.tif,.tiff,.ico,.jxr,.wdp,.hdp,.hdr" multiple hidden>
<input type="file" id="f_vid" accept="video/mp4,video/quicktime,video/webm,video/x-matroska,video/x-msvideo,video/mpeg,video/3gpp,.mp4,.mov,.webm,.mkv,.avi,.wmv,.flv,.3gp,.3g2,.m4v,.mpg,.mpeg,.ts,.m2ts" multiple hidden>
<input type="file" id="f_aud" accept="audio/mpeg,audio/mp4,audio/aac,audio/flac,audio/wav,audio/ogg,audio/amr,audio/midi,audio/x-m4a,.mp3,.m4a,.aac,.flac,.wav,.ogg,.opus,.wma,.amr,.mid,.midi,.ape,.aiff,.mka" multiple hidden>
<input type="file" id="f_any" multiple hidden>

<script>
var BOOT = null, LAST = 0, ES = null, SEEN = {}, Q = [], BUSY = false, ONLINE = false;
var GPU_LABEL = 'CPU';

function $(x){ return document.querySelector(x); }
function esc(s){
  return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
  });
}
function sz(n){
  n = Number(n) || 0;
  var u = ['B','KB','MB','GB','TB'], i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return (i === 0 ? n : n.toFixed(1)) + ' ' + u[i];
}
function hhmm(ts){
  var d = new Date(ts || Date.now()), p = function(x){ return (x<10?'0':'')+x; };
  return p(d.getHours()) + ':' + p(d.getMinutes());
}
function ico(cat){
  return {image:'🖼', video:'🎬', audio:'🎵', doc:'📄', file:'📦'}[cat] || '📦';
}

/* ---------- 「下载过没有」----------
   服务端给每条文件消息一个 dlkey（名字+大小+时间戳）。
   电脑端重启后内存 id 会变，但 dlkey 不变，所以记在 localStorage 里跨重启有效。 */
function dlKey(it){
  return it.dlkey || ((it.name || '') + '|' + (it.size || 0) + '|' + (it.ts || 0));
}
function isDled(k){
  try { return localStorage.getItem('dl:' + k) === '1'; } catch(e) { return false; }
}
function markDled(k, on){
  try { if (on) localStorage.setItem('dl:' + k, '1');
        else localStorage.removeItem('dl:' + k); } catch(e) { }
}
/* 冲刷掉 7 天前的旧记录，别把 localStorage 撑爆 */
(function(){
  try {
    var keep = [], now = Date.now();
    for (var i = 0; i < localStorage.length; i++) {
      var k = localStorage.key(i);
      if (k && k.indexOf('dl:') === 0) keep.push(k);
    }
    if (keep.length > 400) {
      for (var j = 0; j < keep.length - 300; j++) localStorage.removeItem(keep[j]);
    }
  } catch(e) { }
})();

/* ---------- 渲染 ---------- */
function cardFor(it, me){
  var cat = it.cat || 'file';
  var wrap = document.createElement('div');
  wrap.className = 'row ' + (me ? 'me' : 'other');
  var box = document.createElement('div');
  box.className = 'card';
  var id = it.id || '';
  var name = it.name || '文件';
  var key = dlKey(it);
  var dled = isDled(key);
  var url = '/api/file?id=' + encodeURIComponent(id) +
            '&n=' + encodeURIComponent(name);
  var vurl = '/api/view?id=' + encodeURIComponent(id);
  var h = '<div class="fhead"><div class="ico">' + ico(cat) + '</div>' +
          '<div style="min-width:0"><div class="fname">' + esc(name) + '</div>' +
          '<div class="fmeta">' + sz(it.size) + '</div></div></div>';
  var isJxr = !!it.jxr;
  if (cat === 'image') {
    var isrc = isJxr ? ('/api/png?id=' + encodeURIComponent(id) + '&max=1280')
                     : url;
    h += '<img class="prev" src="' + isrc + '" loading="lazy" data-act="view" data-id="' + id + '">';
  } else if (cat === 'video') {
    // 视频一律原片直出，**卡片里就是播放器**，不用先等转码。
    // 之前 HDR 片挂 data-act="hplay"，卡片只显示一张封面图，必须点开大图
    // 才能看——这就是"小窗看不了视频"的原因，这次干掉。
    // HDR 片多贴一张封面帧（/api/poster 几百毫秒），免得黑屏等着；
    // 真发灰了再多给一个「转成 SDR」按钮，转不转用户自己说了算。
    h += '<video class="prev" controls preload="metadata" playsinline' +
         ' data-id="' + id + '" data-name="' + esc(it.name || '') + '"' +
         (it.vhdr ? ' poster="/api/poster?id=' + encodeURIComponent(id) + '"' : '') +
         ' src="' + url + '"></video>';
    if (it.vhdr) {
      h += '<div class="fmeta" id="vh_' + id + '">' + esc(it.vsum || 'HDR 视频') +
           ' · 画面发灰？<a href="#" data-act="hplay" data-id="' + id +
           '">转成 SDR</a></div>';
    }
  } else if (cat === 'audio') {
    h += '<audio class="prev" controls preload="none" src="' + url + '"></audio>';
  }
  if (!me) {
    h += '<div class="acts">';
    h += '<button class="dl' + (dled ? ' got' : '') + '" data-act="save" data-id="' + id +
         '" data-key="' + esc(key) + '" data-name="' + esc(name) + '">' +
         (dled ? '✓ 已下载' : '保存到手机') + '</button>';
    if (!(cat === 'image' || cat === 'video' || cat === 'audio'))
      h += '<button data-act="view" data-id="' + id + '">预览</button>';
    else
      h += '<button data-act="view" data-id="' + id + '">大图/全屏</button>';
    if (isJxr)
      h += '<button class="jxr" data-act="png" data-id="' + id +
           '" data-name="' + esc(name) + '">转成 PNG</button>';
    if (cat === 'video')
      h += '<button class="jxr" data-act="sdr" data-id="' + id +
           '" data-name="' + esc(name) + '">转 SDR</button>';
    h += '</div>';
  } else if (cat === 'video' && !it.pending) {
    h += '<div class="acts"><button class="jxr" data-act="sdr" data-id="' + id +
         '" data-name="' + esc(name) + '">转 SDR</button></div>';
  } else if (it.pending) {
    var hm = it.hmode || 'size';
    h += '<div class="fmeta">' + (hm === 'mem'
      ? '⏳ 已到电脑，留在内存里（不落盘）'
      : (hm === 'disk' ? '⏳ 正在直接写进电脑收件箱'
                       : '⏳ 已到电脑，在内存里等着')) + '</div>';
  } else {
    h += '<div class="fmeta">✓ 已存入电脑收件箱</div>';
  }
  box.innerHTML = h;
  wrap.setAttribute('data-id', id);
  wrap.appendChild(box);
  return wrap;
}

/* 视频/音频容器 WebView 解不了（mkv/avi/wmv 等），别只给个黑框：
   换成提示 + 「用手机播放器打开」，走系统 ACTION_VIEW 边下边播 */
function markUnplayable(el){
  if (!el || el.dataset.fixed === '1') return;
  el.dataset.fixed = '1';
  var id = el.getAttribute('data-id') || '';
  var name = el.getAttribute('data-name') || '影片';
  var box = document.createElement('div');
  box.className = 'nopp';
  box.innerHTML = '<div class="npt">这个格式 WebView 解不了（' + esc(name) +
    '）</div>' +
    '<button class="npb" data-act="hplay" data-id="' + id +
    '">让电脑转成 MP4</button>' +
    '<button class="npb" data-act="ext" data-id="' + id +
    '" data-name="' + esc(name) + '">用手机播放器打开</button>';
  if (el.parentNode) el.parentNode.replaceChild(box, el);
}

function openExternal(id, name, extra){
  var u = '/api/file?id=' + encodeURIComponent(id) +
          '&n=' + encodeURIComponent(name || 'file') + (extra || '');
  if (window.AndroidBridge && AndroidBridge.openExternal) AndroidBridge.openExternal(u);
  else window.open(u, '_blank');
}

/* 保存到手机：下过就提醒一句，但你要再下一次也不拦着 */
function saveFile(id, name, key, btn){
  if (isDled(key)) {
    if (!confirm('「' + name + '」已经下载过了，还要再下一遍吗？')) return;
  }
  var url = '/api/file?id=' + encodeURIComponent(id);
  if (window.AndroidBridge && AndroidBridge.downloadKeyed) {
    AndroidBridge.downloadKeyed(url, name, key);
    if (btn) { btn.textContent = '下载中…'; btn.disabled = true; }
  } else if (window.AndroidBridge && AndroidBridge.download) {
    AndroidBridge.download(url, name);
    markDled(key, true);
    if (btn) { btn.textContent = '✓ 已下载'; btn.className = 'dl got'; }
  } else {
    var a = document.createElement('a');
    a.href = url + '&n=' + encodeURIComponent(name);
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    markDled(key, true);
    if (btn) { btn.textContent = '✓ 已下载'; btn.className = 'dl got'; }
  }
}

/* HDR 视频转 SDR：电脑端真转（zscale+tonemap），转完自动变成一条新消息推回来 */
function askSdr(id, name){
  var box = document.createElement('div');
  box.className = 'sheet';
  box.innerHTML =
    '<div class="sh">转成 SDR 视频</div>' +
    '<div class="sline">HDR 视频在普通播放器里会发黑发灰，转成 SDR 就正常了。' +
    '转码在电脑上跑，进度慢点但画质稳。</div>' +
    '<div class="sacts"><button data-m="retag">只修元数据（最快）</button>' +
    '<button data-m="sdr" class="pri">转 SDR（推荐）</button>' +
    '<button data-m="hdr">转 HDR10</button></div>' +
    '<div class="sacts"><button data-m="">取消</button></div>';
  box.addEventListener('click', function(e){
    var b = e.target;
    while (b && b !== box && b.tagName !== 'BUTTON') b = b.parentNode;
    if (b && b.tagName === 'BUTTON') {
      var m = b.getAttribute('data-m');
      box.remove();
      if (m) confirmSdr(id, name, m);
    } else if (b === box) {
      box.remove();
    }
  });
  document.body.appendChild(box);
}

function confirmSdr(id, name, mode){
  toast(mode === 'retag' ? '正在修元数据…' : '已让电脑开始转码…');
  fetch('/api/transcode', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({id: id, mode: mode})
  }).then(function(r){ return r.json(); }).then(function(d){
    toast((d && d.msg) || '已提交');
  }).catch(function(){ toast('提交失败，电脑可能不在'); });
}

function toast(msg){
  var d = document.getElementById('toast');
  if (!d) {
    d = document.createElement('div');
    d.id = 'toast';
    document.body.appendChild(d);
  }
  d.textContent = msg;
  d.className = 'show';
  clearTimeout(window._tt);
  window._tt = setTimeout(function(){ d.className = ''; }, 2600);
}

/* JXR → PNG：服务端现转，手机直接存成 png（原尺寸、16 位不失真那种） */
function saveAsPng(id, name){
  var base = String(name || 'image').replace(/\.[^.]*$/, '');
  var out = base + '.png';
  var url = '/api/png?id=' + encodeURIComponent(id) + '&max=0&dl=1&n=' +
            encodeURIComponent(out);
  var key = dlKey({id: id, name: out, size: 0});
  if (window.AndroidBridge && AndroidBridge.downloadKeyed) {
    AndroidBridge.downloadKeyed(url, out, key);
    toast('正在转 PNG，转好自动存到相册/下载');
  } else if (window.AndroidBridge && AndroidBridge.download) {
    AndroidBridge.download(url, out);
  } else {
    var a = document.createElement('a');
    a.href = url; a.download = out;
    document.body.appendChild(a); a.click(); a.remove();
  }
}

/* 安卓端 DownloadManager 下载完会回调这里 */
window.onDownloaded = function(key, ok){
  if (!key) return;
  if (ok) markDled(key, true);
  var list = document.querySelectorAll('[data-act="save"]');
  for (var i = 0; i < list.length; i++) {
    if (list[i].getAttribute('data-key') === key) {
      list[i].disabled = false;
      if (ok) { list[i].textContent = '✓ 已下载'; list[i].className = 'dl got'; }
      else { list[i].textContent = '保存到手机'; }
    }
  }
};

function openView(id){
  location.href = '/api/view?id=' + encodeURIComponent(id);
}

function addItem(it, animate){
  if (!it || (it.seq && SEEN[it.seq])) return;
  if (it.seq) { SEEN[it.seq] = 1; if (it.seq > LAST) LAST = it.seq; }
  var e = $('#empty'); if (e) e.remove();
  var me = it.side === 'phone';
  var wrap;
  if (it.kind === 'file') {
    wrap = cardFor(it, me);
  } else {
    wrap = document.createElement('div');
    wrap.className = 'row ' + (me ? 'me' : 'other');
    var b = document.createElement('div');
    b.className = 'bub';
    b.textContent = it.text || '';
    wrap.appendChild(b);
  }
  var t = document.createElement('div');
  t.className = 'row ' + (me ? 'me' : 'other');
  t.innerHTML = '<div class="time">' + hhmm(it.ts) + '</div>';
  var list = $('#list');
  list.appendChild(wrap);
  list.appendChild(t);
  if (animate !== false) {
    wrap.classList.add('new');
    if (typeof animate === 'number' && animate > 0)
      wrap.style.animationDelay = animate + 'ms';
  }
  list.scrollTop = list.scrollHeight;
}

/* 文件从内存落盘了：把同一张卡片换成「已存入」的版本 */
function swapItem(it){
  if (!it || it.kind !== 'file') return;
  var el = document.querySelector('[data-id="' + it.id + '"]');
  if (!el || !el.parentNode) return;
  var nw = cardFor(it, it.side === 'phone');
  el.parentNode.replaceChild(nw, el);
}

function clearList(){
  $('#list').innerHTML = '<div id="empty">连上了就能互传<br>拖文件、发文字、拍照都行</div>';
  SEEN = {}; LAST = 0;
}

function setOnline(ok, why){
  ONLINE = !!ok;
  var d = $('#dot');
  d.className = ok ? 'on' : 'off';
  $('#sub').textContent = why || (ok ? '已连接 · 自动同步' : '连接断开，重连中…');
}

function applySnap(s){
  if (BOOT && s.boot && s.boot !== BOOT) { clearList(); }
  BOOT = s.boot || BOOT;
  clearList();
  var k = 0;
  (s.items || []).forEach(function(it){
    addItem(it, k < 10 ? 26 * k : false);
    k++;
  });
  if (s.phone_online) setOnline(true, '已连接 · 自动同步');
}

/* ---------- 连接 ---------- */
function connect(){
  if (ES) { try { ES.close(); } catch(e){} ES = null; }
  ES = new EventSource('/api/events?since=' + LAST);
  ES.onopen = function(){ FAILS = 0; setOnline(true); };
  ES.onmessage = function(ev){
    var d;
    try { d = JSON.parse(ev.data); } catch(e) { return; }
    if (d.type === 'snapshot') { applySnap(d); setOnline(true); }
    else if (d.type === 'item') {
      if (BOOT && d.item && d.item.seq && SEEN[d.item.seq]) return;
      addItem(d.item);
    }
    else if (d.type === 'update') { swapItem(d.item); }
    else if (d.type === 'status') { setOnline(!!d.phone_online || true); }
    else if (d.type === 'hb') { setOnline(true); }
    else if (d.type === 'toast') { toast(d.text || ''); }
  };
  ES.onerror = function(){
    setOnline(false, '连接断开，正在找电脑…');
    try { ES.close(); } catch(e){}
    ES = null;
    FAILS++;
    if (FAILS >= 3) autoFind();      /* 连断三次：多半是电脑换 IP 了 */
    setTimeout(function(){ connect(); }, 1800);
  };
}

/* ---------- 连不上时自动重新找电脑 ----------
   电脑重启、换 WiFi、路由器重新分配 IP 之后，手机存的老地址就废了。
   这里每 25 秒最多广播找一次，找到就直接连过去，用户什么都不用做。 */
var FAILS = 0, FIND_AT = 0, FINDING = false;

function autoFind(){
  var now = Date.now();
  if (FINDING || now - FIND_AT < 25000) return;
  if (!(window.AndroidBridge && AndroidBridge.discover)) return;
  FIND_AT = now; FINDING = true;
  toast('连不上，正在自动查找电脑…');
  try { AndroidBridge.discover(); } catch(e) { FINDING = false; }
  setTimeout(function(){ FINDING = false; }, 4200);
}

/* 每秒一次的保活轮询：让电脑知道手机还在，别一直显示「等待手机连接」 */
function keepAlive(){
  fetch('/api/ping', {cache: 'no-store'}).then(function(r){
    if (r.ok) { if (!ONLINE) setOnline(true, '已连接 · 自动同步'); }
    else setOnline(false, '连接断开，重连中…');
  }).catch(function(){
    setOnline(false, '连接断开，重连中…');
  });
}

fetch('/api/state').then(function(r){ return r.json(); }).then(function(s){
  applySnap(s);
  setOnline(true, '已连接 · 自动同步');
  connect();
  keepAlive();
  setInterval(keepAlive, 1000);
}).catch(function(){
  setOnline(false, '连不上电脑');
  setTimeout(function(){ location.reload(); }, 2500);
});

/* ---------- 发送 ---------- */
function sendText(){
  var el = $('#txt');
  var v = el.value.trim();
  if (!v) return;
  el.value = ''; el.style.height = '40px';
  var b = $('#send'); b.disabled = true;
  fetch('/api/text', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({text: v})
  }).then(function(r){ b.disabled = false; }).catch(function(){
    b.disabled = false; alert('发送失败，检查电脑是否在跑');
  });
}

function pendChip(file){
  var list = $('#list'); var e = $('#empty'); if (e) e.remove();
  var row = document.createElement('div');
  row.className = 'row me pend';
  var cat = (file.type || '').split('/')[0] === 'image' ? 'image' :
            (file.type || '').split('/')[0] === 'video' ? 'video' :
            (file.type || '').split('/')[0] === 'audio' ? 'audio' : 'file';
  row.innerHTML = '<div class="card"><div class="fhead"><div class="ico">' + ico(cat) +
    '</div><div style="min-width:0"><div class="fname">' + esc(file.name || '文件') +
    '</div><div class="fmeta" id="pmeta">准备发送…</div></div></div>' +
    '<div class="bar"><i></i></div></div>';
  list.appendChild(row);
  list.scrollTop = list.scrollHeight;
  return {
    progress: function(p){
      var m = row.querySelector('#pmeta');
      if (m) m.textContent = Math.round(p * 100) + '% · ' + sz(file.size);
      var i = row.querySelector('.bar i'); if (i) i.style.width = (p * 100) + '%';
    },
    done: function(){ row.remove(); },
    fail: function(){ row.remove(); alert('发送失败：' + (file.name || '')); }
  };
}

function upOne(f){
  return new Promise(function(res){
    var chip = pendChip(f);
    var x = new XMLHttpRequest();
    x.open('POST', '/api/upload?name=' + encodeURIComponent(f.name || 'file') +
                   '&mime=' + encodeURIComponent(f.type || ''));
    x.upload.onprogress = function(e){
      if (e.lengthComputable) chip.progress(e.loaded / e.total);
    };
    x.onload = function(){ if (x.status === 200) { chip.done(); } else { chip.fail(); } res(); };
    x.onerror = function(){ chip.fail(); res(); };
    x.send(f);
  });
}

function queueFiles(files){
  for (var i = 0; i < files.length; i++) {
    (function(f){ Q.push(f); })(files[i]);
  }
  pump();
}

function pump(){
  if (BUSY) return;
  var f = Q.shift();
  if (!f) return;
  BUSY = true;
  upOne(f).then(function(){ BUSY = false; pump(); });
}

/* ---------- 交互 ---------- */
$('#send').onclick = sendText;
$('#txt').addEventListener('input', function(){
  this.style.height = '40px';
  this.style.height = Math.min(120, this.scrollHeight + 2) + 'px';
  $('#send').disabled = !this.value.trim();
});
$('#txt').addEventListener('keydown', function(e){
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendText(); }
});
$('#gear').onclick = function(){ openSettings(); };


/* ================================================================
   自研文件选择器
   系统 DocumentsUI 的「最近」页对音频是空的（HyperOS 又把 audio/* 甩给
   DocumentsUI），所以干脆不用它：直接用 MediaStore 列清单，网页自己渲染。
   ================================================================ */
var PK = {kind:'image', off:0, total:0, items:[], sel:{}, seq:0, more:false, ended:false};
var UP = {}, UPQ = [], UPN = 0;
var KINDNAME = {image:'图片', video:'视频', audio:'音频', file:'文件'};

function hasNativePicker(){
  return !!(window.AndroidBridge && AndroidBridge.listMedia);
}

function legacyPick(t){
  var el = $(MAP[t]); if (!el) return;
  el.value = ''; el.click();
}

function openPicker(kind){
  if (!hasNativePicker()) {          /* 老版本 APK 兜底 */
    legacyPick(kind === 'image' ? 'img' : kind === 'video' ? 'vid'
            : kind === 'audio' ? 'aud' : 'any');
    return;
  }
  PK = {kind:kind, off:0, total:0, items:[], sel:{}, seq:PK.seq + 1,
        more:false, ended:false};
  $('#pk-ttl').textContent = '选择' + (KINDNAME[kind] || '文件');
  $('#pk-q').value = '';
  $('#pick').classList.remove('hide');
  requestAnimationFrame(function(){ $('#pick').classList.add('on'); });
  document.querySelectorAll('#pk-sw button').forEach(function(b){
    b.className = (b.dataset.k === kind) ? 'on' : '';
  });
  updateGo();
  checkPermThenLoad();
}

function checkPermThenLoad(){
  var ok = true;
  try { ok = AndroidBridge.allFiles(); } catch(e) { ok = false; }
  /* 媒体三类只要 READ_MEDIA_* 就够查；「文件」要所有文件权限才能列全 */
  if (PK.kind === 'file' && !ok) {
    $('#pk-list').innerHTML = '<div class="pk-perm">要列出手机里所有文件，需要给「互传」' +
      '一个「访问所有文件」的权限。<br><br>点下面按钮去系统设置里打开' +
      '（不同机型路径略有差别：设置 → 应用 → 互传 → 权限 → 所有文件访问权限）。' +
      '<br><br><button id="pk-permbtn">去开启权限</button>' +
      '<div style="margin-top:14px;color:#7f879b;font-size:12.5px">' +
      '只想传图片/视频/音频的话，切上面的分类就行，那些不需要这个权限。</div></div>';
    var b = $('#pk-permbtn');
    if (b) b.onclick = function(){ AndroidBridge.askAllFiles(); };
    return;
  }
  loadMore();
}

function closePicker(){
  $('#pick').classList.remove('on');
  setTimeout(function(){ if (!$('#pick').classList.contains('on')) $('#pick').classList.add('hide'); }, 240);
}

function fmtDur(s){
  s = Math.round(Number(s) || 0);
  if (!s) return '';
  var m = Math.floor(s / 60), r = s % 60;
  return m + ':' + (r < 10 ? '0' : '') + r;
}

function pkRow(it){
  var d = document.createElement('div');
  d.className = 'pk-it' + (PK.sel[String(it.id)] ? ' sel' : '');
  d.setAttribute('data-id', it.id);
  d.setAttribute('data-kind', PK.kind);
  var th = '';
  if (PK.kind === 'image') {
    th = '<img loading="lazy" src="" data-tid="' + it.id + '">';
  } else {
    th = {video:'🎬', audio:'🎵', image:'🖼'}[PK.kind] || '📄';
  }
  var meta = sz(it.size);
  if (it.dur) meta += ' · ' + fmtDur(it.dur);
  d.innerHTML = '<div class="pk-th">' + th + '</div>' +
    '<div class="pk-nm"><b>' + esc(it.name) + '</b><span>' + meta + '</span></div>' +
    '<div class="pk-tk"></div>';
  return d;
}

function loadMore(){
  if (PK.more || PK.ended) return;
  PK.more = true;
  if (PK.off === 0) $('#pk-list').innerHTML = '<div class="pk-msg">正在列出文件…</div>';
  var q = $('#pk-q').value.trim();
  var raw = '';
  try {
    raw = AndroidBridge.listMedia(PK.kind, q, PK.off, 60);
  } catch(e) {
    $('#pk-list').innerHTML = '<div class="pk-msg">列文件出错了：' + esc(String(e)) + '</div>';
    PK.more = false; return;
  }
  var d = {};
  try { d = JSON.parse(raw || '{}'); } catch(e) { d = {}; }
  var items = d.items || [];
  PK.total = d.total || items.length;
  if (PK.off === 0) $('#pk-list').innerHTML = '';
  if (!items.length && PK.off === 0) {
    $('#pk-list').innerHTML = '<div class="pk-msg">没有找到' +
      (q ? '匹配「' + esc(q) + '」的' : '') + (KINDNAME[PK.kind] || '') + '文件' +
      (PK.kind === 'file' && d.err ? '<br><br>' + esc(d.err) : '') + '</div>';
    PK.ended = true; PK.more = false; return;
  }
  var list = $('#pk-list');
  items.forEach(function(it){
    PK.items.push(it);
    list.appendChild(pkRow(it));
  });
  PK.off += items.length;
  if (PK.off >= PK.total || items.length < 60) PK.ended = true;
  if (PK.ended) {
    var e = document.createElement('div');
    e.className = 'pk-msg';
    e.style.padding = '18px';
    e.textContent = '共 ' + PK.total + ' 个';
    list.appendChild(e);
  }
  PK.more = false;
  loadThumbs();
}

/* 图片缩略图懒加载，一屏一屏来 */
function loadThumbs(){
  var imgs = document.querySelectorAll('#pk-list .pk-th img[data-tid]');
  var n = 0;
  for (var i = 0; i < imgs.length; i++) {
    if (n >= 24) break;
    if (imgs[i].dataset.done === '1') continue;
    imgs[i].dataset.done = '1';
    imgs[i].src = '';
    n++;
    (function(el){
      try {
        var s = AndroidBridge.thumb(el.dataset.tid, 'image');
        if (s) el.src = s;
      } catch(e) { }
    })(imgs[i]);
  }
}

function updateGo(){
  var n = Object.keys(PK.sel).length;
  var b = $('#pk-go');
  b.textContent = n ? ('发送 ' + n) : '发送';
  b.disabled = n === 0;
}

/* 选择器里的点击：切换勾选 */
$('#pk-list').addEventListener('click', function(e){
  var el = e.target;
  while (el && el !== this && !(el.classList && el.classList.contains('pk-it'))) {
    el = el.parentNode;
  }
  if (!el || !el.classList || !el.classList.contains('pk-it')) return;
  var id = String(el.getAttribute('data-id'));
  if (PK.sel[id]) { delete PK.sel[id]; el.classList.remove('sel'); }
  else { PK.sel[id] = 1; el.classList.add('sel'); }
  updateGo();
});

$('#pk-list').addEventListener('scroll', function(){
  if (this.scrollTop + this.clientHeight > this.scrollHeight - 240) loadMore();
});

$('#pick').addEventListener('click', function(e){
  if (e.target.id === 'pk-sw') return;
});

document.querySelectorAll('#pk-sw button').forEach(function(b){
  b.onclick = function(){
    if (b.dataset.k === PK.kind) return;
    PK.kind = b.dataset.k; PK.off = 0; PK.total = 0; PK.items = [];
    PK.sel = {}; PK.ended = false;
    $('#pk-ttl').textContent = '选择' + (KINDNAME[PK.kind] || '文件');
    document.querySelectorAll('#pk-sw button').forEach(function(x){
      x.className = (x.dataset.k === PK.kind) ? 'on' : '';
    });
    $('#pk-list').innerHTML = '<div class="pk-msg">正在列出文件…</div>';
    updateGo();
    checkPermThenLoad();
  };
});

$('#pk-x').onclick = closePicker;

var pkTimer = null;
$('#pk-q').addEventListener('input', function(){
  if (pkTimer) clearTimeout(pkTimer);
  pkTimer = setTimeout(function(){
    PK.off = 0; PK.total = 0; PK.items = []; PK.ended = false;
    $('#pk-list').innerHTML = '<div class="pk-msg">正在列出文件…</div>';
    loadMore();
  }, 320);
});

$('#pk-go').onclick = function(){
  var kind = PK.kind;
  var jobs = Object.keys(PK.sel).map(function(id){
    for (var i = 0; i < PK.items.length; i++)
      if (String(PK.items[i].id) === id) return PK.items[i];
    return null;
  }).filter(function(x){ return !!x; });
  if (!jobs.length) return;
  closePicker();
  jobs.forEach(function(it){
    var key = 'u' + Date.now() + '_' + it.id + '_' +
              Math.random().toString(36).slice(2, 7);
    UP[key] = upChip(it);
    UPQ.push({id:String(it.id), kind:kind, key:key});
  });
  pumpUp();
};

/* Java 端一次最多同时传 3 个，别一次开一堆线程 */
function pumpUp(){
  while (UPN < 3 && UPQ.length) {
    var j = UPQ.shift();
    UPN++;
    try { AndroidBridge.uploadStore(j.id, j.kind, j.key); }
    catch(e) {
      UPN--;
      if (UP[j.key]) UP[j.key].fail(String(e));
    }
  }
}

function upChip(it){
  var list = $('#list'); var e = $('#empty'); if (e) e.remove();
  var row = document.createElement('div');
  row.className = 'row me pend';
  row.innerHTML = '<div class="card"><div class="fhead"><div class="ico">' +
    ico(PK.kind) + '</div><div style="min-width:0"><div class="fname">' +
    esc(it.name) + '</div><div class="fmeta">准备发送…</div></div></div>' +
    '<div class="bar"><i></i></div></div>';
  list.appendChild(row);
  list.scrollTop = list.scrollHeight;
  return {
    progress: function(p){
      var m = row.querySelector('.fmeta');
      if (m) m.textContent = Math.round(p * 100) + '% · ' + sz(it.size);
      var i = row.querySelector('.bar i');
      if (i) i.style.width = (p * 100) + '%';
    },
    done: function(){ row.remove(); },
    fail: function(msg){ row.remove(); alert('发送失败：' + (it.name || '') +
      (msg ? '\n' + msg : '')); }
  };
}

window.onUpProgress = function(key, done, total){
  if (UP[key] && total > 0) UP[key].progress(done / total);
};
window.onUpDone = function(key, ok, msg){
  var c = UP[key];
  if (c) { if (ok) c.done(); else c.fail(msg); delete UP[key]; }
  UPN = Math.max(0, UPN - 1);
  pumpUp();
};

var MAP = {cam:'#f_cam', img:'#f_img', vid:'#f_vid', aud:'#f_aud', any:'#f_any'};
var KINDMAP = {cam:'image', img:'image', vid:'video', aud:'audio', any:'file'};
Array.prototype.forEach.call(document.querySelectorAll('.tool'), function(b){
  b.onclick = function(){
    var t = b.dataset.t;
    if (t === 'cam') { legacyPick('cam'); return; }   /* 拍照还是交给系统相机 */
    openPicker(KINDMAP[t] || 'file');
  };
});
Object.keys(MAP).forEach(function(k){
  var el = $(MAP[k]);
  el.onchange = function(){
    if (this.files && this.files.length) queueFiles(this.files);
  };
});

document.addEventListener('paste', function(e){
  var items = (e.clipboardData || {}).items || [];
  var files = [];
  for (var i = 0; i < items.length; i++) {
    if (items[i].kind === 'file') {
      var f = items[i].getAsFile();
      if (f) files.push(f);
    }
  }
  if (files.length) queueFiles(files);
});

document.addEventListener('dragover', function(e){ e.preventDefault(); });
document.addEventListener('drop', function(e){
  e.preventDefault();
  if (e.dataTransfer && e.dataTransfer.files.length) queueFiles(e.dataTransfer.files);
});

/* ---------- 列表里的事件委托（预览 / 保存）---------- */
$('#list').addEventListener('click', function(e){
  var el = e.target;
  while (el && el !== this && !(el.getAttribute && el.getAttribute('data-act'))) {
    el = el.parentNode;
  }
  if (!el || !el.getAttribute) return;
  var act = el.getAttribute('data-act');
  if (act === 'save') {
    saveFile(el.getAttribute('data-id'), el.getAttribute('data-name') || '文件',
             el.getAttribute('data-key'), el);
  } else if (act === 'view') {
    openView(el.getAttribute('data-id'));
  } else if (act === 'hplay') {
    if (e && e.preventDefault) e.preventDefault();
    hdrPlay(el.getAttribute('data-id'));
  } else if (act === 'ext') {
    openExternal(el.getAttribute('data-id'), el.getAttribute('data-name'));
  } else if (act === 'png') {
    saveAsPng(el.getAttribute('data-id'), el.getAttribute('data-name'));
  } else if (act === 'sdr') {
    askSdr(el.getAttribute('data-id'), el.getAttribute('data-name'));
  }
});

$('#list').addEventListener('error', function(e){
  var t = e.target;
  if (t && (t.tagName === 'VIDEO' || t.tagName === 'AUDIO')) markUnplayable(t);
}, true);

window.addEventListener('online', function(){ connect(); });
document.addEventListener('visibilitychange', function(){
  if (!document.hidden && !ES) connect();
});

/* ================================================================
   设置抽屉：改 IP / 改端口 / 自动查找
   ================================================================ */
function curSrv(){
  try {
    if (window.AndroidBridge && AndroidBridge.server) {
      var v = AndroidBridge.server();
      if (v) return String(v);
    }
  } catch(e) { }
  return location.host || '';
}

/* HDR 视频：问电脑转好没，没好就等，好就原地换播放器 */
function hdrPlay(id){
  var vh = document.getElementById('vh_' + id);
  var v = document.querySelector('video[data-id="' + id + '"]');
  if (v && v.dataset.busy === '1') return;
  if (v) v.dataset.busy = '1';
  var tries = 0;
  function msg(t){ if (vh) vh.textContent = t; }
  function done(){ if (v) v.dataset.busy = ''; }
  function play(){
    if (v) {
      v.src = '/api/video?sdr=1&id=' + encodeURIComponent(id);
      v.load();
      var pr = v.play();
      if (pr && pr['catch']) pr['catch'](function(){});
    } else {
      // 卡片已经被换成「解不了」提示了，那就交给手机播放器
      openExternal(id, 'video_SDR.mp4', '&sdr=1');
    }
    msg('已转成 SDR，按播放键看');
    done();
  }
  function poll(){
    fetch('/api/video?status=1&id=' + encodeURIComponent(id), {cache:'no-store'})
      .then(function(r){ return r.json(); })
      .then(function(j){
        if (j && j.state === 'ready') return play();
        tries++;
        if (tries > 200) { msg('转码太久了，先按上面直接播或用手机播放器'); done(); return; }
        setTimeout(poll, 2000);
      })
      .catch(function(){ setTimeout(poll, 2500); });
  }
  msg('电脑正在转码…（' + (GPU_LABEL === 'CPU' ? 'CPU' : GPU_LABEL) + '）');
  fetch('/api/video?status=1&id=' + encodeURIComponent(id), {cache:'no-store'})
    .then(function(r){ return r.json(); })
    .then(function(j){
      if (j && j.state === 'ready') return play();
      fetch('/api/video?sdr=1&id=' + encodeURIComponent(id));  // 这一步才真正触发转码
      setTimeout(poll, 1500);
    })
    .catch(function(){ msg('连不上电脑'); done(); });
}

function openSettings(){
  var s = curSrv(), ip = s, port = '33950';
  var i = s.lastIndexOf(':');
  if (i > 0) { ip = s.substring(0, i); port = s.substring(i + 1); }
  $('#set-ip').value = ip;
  $('#set-port').value = port;
  $('#set-found').innerHTML = '';
  $('#set-cur').innerHTML = '当前连接：<b>' + esc(s || '（未连接）') + '</b>';
  fetch('/api/settings', {cache:'no-store'})
    .then(function(r){ return r.json(); })
    .then(function(j){
      GPU_LABEL = j.gpu_label || 'CPU';
      $('#set-gpu').innerHTML = '电脑编码方式：<b>' + esc(GPU_LABEL) + '</b>';
    })
    .catch(function(){});
  $('#set').classList.remove('hide');
  requestAnimationFrame(function(){ $('#set').classList.add('on'); });
}

function closeSettings(){
  $('#set').classList.remove('on');
  setTimeout(function(){
    if (!$('#set').classList.contains('on')) $('#set').classList.add('hide');
  }, 360);
}

function layerOpen(id){
  var el = $(id);
  return !!el && !el.classList.contains('hide');
}

$('#set-x').onclick = closeSettings;

$('#set-go').onclick = function(){
  var ip = ($('#set-ip').value || '').trim().replace(/^https?:\/\//, '');
  var port = ($('#set-port').value || '').replace(/\D/g, '');
  if (!ip) { alert('先填电脑 IP'); return; }
  if (ip.indexOf('/') > 0) ip = ip.substring(0, ip.indexOf('/'));
  if (ip.indexOf(':') > 0) {          /* 把端口一起写进 IP 框了，也认 */
    var j = ip.indexOf(':');
    port = ip.substring(j + 1) || port;
    ip = ip.substring(0, j);
  }
  if (!port) port = '33950';
  if (window.AndroidBridge && AndroidBridge.connect) {
    AndroidBridge.connect(ip + ':' + port);
  } else {
    location.href = 'http://' + ip + ':' + port + '/m';
  }
};

$('#set-scan').onclick = function(){
  var b = this;
  b.disabled = true; b.textContent = '搜索中…';
  $('#set-found').innerHTML = '<div class="set-tip">正在广播找电脑…</div>';
  var back = function(){ b.disabled = false; b.textContent = '🔍 自动查找电脑'; };
  try { AndroidBridge.discover(); } catch(e) { back(); }
  setTimeout(back, 3800);
};

/* 安卓广播找电脑的结果回调 */
/* 连一个候选地址（安卓壳里走 connect，浏览器里直接跳转） */
function goConnect(a){
  a = String(a || '');
  if (!a) return;
  var ip = a.split(':')[0], port = a.split(':')[1] || '33950';
  try { if ($('#set-ip')) $('#set-ip').value = ip; } catch(e) { }
  try { if ($('#set-port')) $('#set-port').value = port; } catch(e) { }
  if (window.AndroidBridge && AndroidBridge.connect) AndroidBridge.connect(ip + ':' + port);
  else location.href = 'http://' + ip + ':' + port + '/m';
}

window.onFound = function(list){
  FINDING = false;
  var box = $('#set-found');
  if (!box) return;
  if (!list || !list.length) {
    box.innerHTML = '<div class="set-tip">没找到电脑。确认电脑上程序开着、' +
                    '同一个 WiFi、防火墙允许了访问。</div>';
    return;
  }
  /* 列表顺序是安卓壳探活过一遍的：能连通的在前，连不通的垫后 */
  var first = String(list[0]);
  box.innerHTML = '<div class="set-tip">找到电脑 ' + esc(first) + '，正在连接…</div>';
  if (list.length > 1) {
    for (var i = 0; i < list.length; i++) {
      (function(a, idx){
        var ip = String(a).split(':')[0], port = String(a).split(':')[1] || '33950';
        var d = document.createElement('div');
        d.className = 'set-item';
        d.innerHTML = '<div class="t"><b>' + esc(ip) + '</b><span>' + esc(a) +
          '</span></div><button>连这个</button>';
        d.querySelector('button').onclick = function(){ goConnect(a); };
        box.appendChild(d);
      })(list[i], i);
    }
  }
  /* 自己找、自己连：第一个通就直接进主页面，不用用户再点一下 */
  setTimeout(function(){ goConnect(first); }, list.length > 1 ? 900 : 300);
};

/* ================================================================
   返回键：先一层层收回到「刚打开 App 时的页面」，不是一按就退
   ================================================================ */
window.__androidBack = function(){
  try {
    if (layerOpen('#set')) { closeSettings(); AndroidBridge.backHandled(); return true; }
    if (layerOpen('#pick')) { closePicker(); AndroidBridge.backHandled(); return true; }
    /* 已经在主页面了：交给安卓判断是提示还是退出 */
    if (window.AndroidBridge && AndroidBridge.backHint) AndroidBridge.backHint();
    else if (window.AndroidBridge && AndroidBridge.backHandled) AndroidBridge.backHandled();
  } catch(e) { }
  return true;
};

/* 从系统设置回到 App：如果刚才是在等权限，重新列一遍 */
window.addEventListener('focus', function(){
  if ($('#pick') && !$('#pick').classList.contains('hide') && PK.items.length === 0) {
    if (PK.kind !== 'file' || (window.AndroidBridge && AndroidBridge.allFiles())) {
      checkPermThenLoad();
    }
  }
});
</script>
</body>
</html>
"""


def render_mobile(pc_name="电脑", ver="1.0.0"):
    return _HTML.replace("__PC__", (pc_name or "电脑"))
