"""overlay_page.py -- the transparent stream overlay served at /overlay by webui_server.

Add it to OBS as a Browser Source (http://<this PC>:8080/overlay, width 1920 height 1080, "Control audio via OBS" off;
the page background is fully transparent). Pick widgets with ?w=speed,gear,inputs,delta,lap,coach,fuel (default: all
but fuel) and a layout with ?pos=bl|br|tl|tr. More widgets: rpm,tyres,top,best,fsave,pit; ?s=1.5 scales it; ?voice=1 speaks the coach and pit lines through the browser's own voice, so OBS can capture them (tick "Control audio via OBS" on the source). /overlay/builder
lets you tick the widgets and copy the URL. Self-contained, no CDN, textContent only for server text.
"""

OVERLAY = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>TRACE overlay</title>
<style>
html,body{margin:0;background:transparent;overflow:hidden;font-family:Sora,"Segoe UI",system-ui,sans-serif;color:#f2f0ec}
#o{position:absolute;display:flex;gap:14px;align-items:flex-end;padding:24px}
.bl{left:0;bottom:0}.br{right:0;bottom:0}.tl{left:0;top:0}.tr{right:0;top:0}
.card{background:rgba(8,8,10,.72);border:1px solid rgba(255,255,255,.14);border-radius:8px;padding:10px 16px;min-width:96px;
text-shadow:0 1px 2px #000}
.big{font:700 52px/1 "JetBrains Mono",ui-monospace,monospace}.sm{font:600 12px/1 ui-monospace,monospace;color:#96949c;
letter-spacing:.12em;text-transform:uppercase;margin-top:4px}
.bar{width:14px;height:90px;background:rgba(255,255,255,.1);border-radius:3px;position:relative;overflow:hidden}
.bar i{position:absolute;left:0;right:0;bottom:0;height:0}#bt i{background:#3c9a5f}#bb i{background:#c8102e}
.pair{display:flex;gap:6px}.ahead{color:#3c9a5f}.behind{color:#e2455a}.msg{font:600 20px Sora,system-ui,sans-serif;
max-width:420px}.hide{display:none}.rpmbar{width:220px;height:16px;background:rgba(255,255,255,.1);border-radius:3px;overflow:hidden}
.rpmbar i{display:block;height:100%;width:0;background:#3c9a5f}.tyres{display:grid;grid-template-columns:repeat(2,64px);gap:4px}
.tyres b{font:700 18px ui-monospace,monospace;text-align:center;border-radius:4px;padding:4px 0;background:rgba(255,255,255,.08)}
</style></head><body>
<div id="o" class="bl">
<div class="card w-speed"><div class="big" id="spd">0</div><div class="sm">km/h</div></div>
<div class="card w-gear"><div class="big" id="gear">N</div><div class="sm">gear</div></div>
<div class="card w-inputs pair"><div class="bar" id="bt"><i></i></div><div class="bar" id="bb"><i></i></div></div>
<div class="card w-delta"><div class="big" id="delta">--</div><div class="sm" id="dl">vs best</div></div>
<div class="card w-lap"><div class="big" id="lap" style="font-size:32px">--</div><div class="sm" id="lapl">lap</div></div>
<div class="card w-fuel"><div class="big" id="fuel" style="font-size:32px">--</div><div class="sm">laps of fuel</div></div>
<div class="card w-rpm"><div class="rpmbar"><i id="rpmf"></i></div><div class="sm" id="rpmt">rpm</div></div>
<div class="card w-tyres"><div class="tyres"><b id="t0">--</b><b id="t1">--</b><b id="t2">--</b><b id="t3">--</b></div><div class="sm">tyre &deg;C</div></div>
<div class="card w-top"><div class="big" id="top" style="font-size:32px">--</div><div class="sm">vs top lap</div></div>
<div class="card w-best"><div class="big" id="best" style="font-size:32px">--</div><div class="sm">best lap</div></div>
<div class="card w-fsave"><div class="big" id="fsave" style="font-size:32px">--</div><div class="sm">fuel save %</div></div>
<div class="card w-pit"><div class="big" id="pit" style="font-size:32px">--</div><div class="sm">pit by lap</div></div>
<div class="card w-coach"><div class="msg" id="coach"></div><div class="sm">coach</div></div>
</div>
<script>
var q=new URLSearchParams(location.search),want=(q.get("w")||"speed,gear,inputs,delta,lap,coach").split(","),
pos=q.get("pos");if(["bl","br","tl","tr"].indexOf(pos)>=0)document.getElementById("o").className=pos;
var sc=parseFloat(q.get("s"));if(sc>0.3&&sc<4)document.getElementById("o").style.zoom=sc;
document.querySelectorAll(".card").forEach(function(c){var k=c.className.match(/w-(\w+)/)[1];
if(want.indexOf(k)<0)c.classList.add("hide")});
function $(i){return document.getElementById(i)}
function ft(ms){if(!ms||ms<=0)return"--";var m=Math.floor(ms/60000),s=(ms%60000)/1000;return m+":"+(s<10?"0":"")+s.toFixed(3)}
var backoff=1000,spoken="",voiceOn=q.get("voice")==="1"&&"speechSynthesis" in window;
function say(t){if(!voiceOn||!t||t===spoken)return;spoken=t;try{var u=new SpeechSynthesisUtterance(t);speechSynthesis.cancel();speechSynthesis.speak(u)}catch(e){}}
function connect(){var ws;try{ws=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/ws")}
catch(e){setTimeout(connect,backoff);return}
ws.onopen=function(){backoff=1000};
ws.onmessage=function(ev){var m;try{m=JSON.parse(ev.data)}catch(e){return}
if(m.type!=="f")return;
$("spd").textContent=Math.round(m.spd);$("gear").textContent=m.gear<=0?(m.gear<0?"R":"N"):m.gear;
$("bt").firstChild.style.height=(m.thr*100)+"%";$("bb").firstChild.style.height=(m.brk*100)+"%";
var d=$("delta");if(m.delta==null){d.textContent="--";d.className="big"}else{d.textContent=(m.delta>0?"+":"")+m.delta.toFixed(2);
d.className="big "+(m.delta>0?"behind":"ahead")}
$("lapl").textContent="lap "+m.lap+(m.laps?"/"+m.laps:"");$("lap").textContent=ft(m.cur||m.last);
$("fuel").textContent=m.fl==null?"--":m.fl.toFixed(1);
var rf=m.maxrpm>0?Math.min(1,m.rpm/m.maxrpm):0;$("rpmf").style.width=(rf*100)+"%";$("rpmf").style.background=m.warnrpm>0&&m.rpm>=m.warnrpm?"#c8102e":rf>0.9?"#e2b93c":"#3c9a5f";
$("rpmt").textContent=m.rpm+" rpm";
for(var i=0;i<4;i++){var tv=m.tt?m.tt[i]:0,te=$("t"+i);te.textContent=tv>0?Math.round(tv):"--";
te.style.color=tv<=0?"#96949c":tv<60?"#5aa0e0":tv<80?"#3c9a5f":tv<100?"#e2b93c":"#e2455a"}
$("top").textContent=m.top==null?"--":(m.top>0?"+":"")+m.top.toFixed(2);$("top").className="big "+(m.top==null?"":m.top>0?"behind":"ahead");
$("best").textContent=ft(m.best);$("fsave").textContent=m.fsave==null?"--":m.fsave>0?m.fsave.toFixed(1):"ok";
$("pit").textContent=m.pit==null?"--":m.pit;$("coach").textContent=m.coach||"";say(m.coach||"")};
ws.onclose=function(){setTimeout(connect,backoff);backoff=Math.min(backoff*2,8000)};ws.onerror=function(){ws.close()}}
connect();
</script></body></html>
"""


BUILDER = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>TRACE overlay builder</title>
<style>
body{margin:0;background:#0e0e11;color:#f2f0ec;font-family:Sora,"Segoe UI",system-ui,sans-serif;display:flex;min-height:100vh}
#side{width:300px;padding:20px;box-sizing:border-box;background:#17171c;border-right:1px solid #2a2a31}
h1{font-size:16px;margin:0 0 14px}label{display:block;margin:6px 0;font-size:14px}select,input[type=text]{width:100%;box-sizing:border-box;
background:#0e0e11;color:#f2f0ec;border:1px solid #2a2a31;border-radius:4px;padding:6px;font:12px ui-monospace,monospace}
button{margin-top:8px;background:#c8102e;color:#fff;border:0;border-radius:4px;padding:8px 12px;font:600 13px system-ui;cursor:pointer}
.sm{color:#96949c;font-size:12px;margin-top:12px}#prev{flex:1;position:relative;background:repeating-conic-gradient(#222 0 25%,#2a2a2a 0 50%) 0 0/24px 24px}
</style></head><body>
<div id="side"><h1>Overlay builder</h1><div id="ws"></div>
<label><input type="checkbox" id="vo"> Speak coach and pit lines (audio for OBS)</label><div class="sm">Position</div><select id="pos"><option value="bl">bottom left</option><option value="br">bottom right</option>
<option value="tl">top left</option><option value="tr">top right</option></select>
<div class="sm">Scale <span id="sv">1.0</span></div><input id="sc" type="range" min="0.5" max="2.5" step="0.1" value="1" style="width:100%">
<div class="sm">OBS Browser Source URL (1920 x 1080)</div><input type="text" id="url" readonly>
<button id="cp">Copy URL</button><div class="sm" id="msg"></div></div>
<div id="prev"><div style="padding:24px;font-size:14px;line-height:1.6;max-width:520px">Tick the widgets on the left, then copy the URL into an OBS Browser Source (width 1920, height 1080).<br><br><a id="op" href="#" target="_blank" rel="noopener" style="color:#c8102e">Open a live preview in a new tab</a><br><span class="sm">The preview page is transparent; drive in GT7 (or have TRACE connected) to see it move.</span></div></div>
<script>
var W=[["speed","Speed",1],["gear","Gear",1],["inputs","Throttle / brake",1],["delta","Delta vs best",1],["lap","Lap time",1],
["coach","Coach message",1],["rpm","RPM bar",0],["tyres","Tyre temps",0],["top","Gap to top lap",0],["best","Best lap",0],
["fuel","Laps of fuel",0],["fsave","Fuel save %",0],["pit","Pit-by lap",0]];
var ws=document.getElementById("ws");
W.forEach(function(w){var l=document.createElement("label"),c=document.createElement("input");c.type="checkbox";c.value=w[0];c.checked=!!w[2];
c.onchange=upd;l.appendChild(c);l.appendChild(document.createTextNode(" "+w[1]));ws.appendChild(l)});
function upd(){var on=[].slice.call(ws.querySelectorAll("input:checked")).map(function(c){return c.value}),
p=document.getElementById("pos").value,s=document.getElementById("sc").value;
document.getElementById("sv").textContent=parseFloat(s).toFixed(1);
var q="?w="+(on.join(",")||"speed")+"&pos="+p+(parseFloat(s)!==1?"&s="+s:"")+(document.getElementById("vo").checked?"&voice=1":"");
document.getElementById("url").value=location.origin+"/overlay"+q;document.getElementById("op").href="/overlay"+q}
document.getElementById("pos").onchange=upd;document.getElementById("vo").onchange=upd;document.getElementById("sc").oninput=upd;
document.getElementById("cp").onclick=function(){var u=document.getElementById("url");u.select();
var m=document.getElementById("msg");try{navigator.clipboard.writeText(u.value).then(function(){m.textContent="Copied."},function(){document.execCommand("copy");m.textContent="Copied."})}
catch(e){document.execCommand("copy");m.textContent="Copied."}};
upd();
</script></body></html>
"""
