"""HTML viewer for the context-collector log (standard library only).

Builds one self-contained HTML file (no network access, CSP-locked) from the
daily JSONL files and opens it in the default browser. Imported by collector.py.
"""
import datetime
import pathlib
import json
import os
import re
import webbrowser

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>context-collector</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNTYgMjU2IiB3aWR0aD0iMjU2IiBoZWlnaHQ9IjI1NiIgcm9sZT0iaW1nIiBhcmlhLWxhYmVsPSJFVW5mb2xkIGxvZ28iPgogIDxyZWN0IHdpZHRoPSIyNTYiIGhlaWdodD0iMjU2IiByeD0iNTYiIGZpbGw9IiNEOTc3NTciLz4KICA8cGF0aCBmaWxsPSIjRkZGOEYyIiBzdHJva2U9IiNGRkY4RjIiIHN0cm9rZS13aWR0aD0iNiIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgZD0iTTY0IDYwSDE3NEwyMDAgODZWOTBIMTA0VjExMkgxODBWMTQ0SDEwNFYxNjZIMjAwVjE5Nkg2NFoiLz4KICA8cGF0aCBkPSJNMTc0IDYwVjg2SDIwMFoiIGZpbGw9IiNCODVDM0YiIHN0cm9rZT0iI0I4NUMzRiIgc3Ryb2tlLXdpZHRoPSI0IiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjwvc3ZnPgo=">
<style>
:root{color-scheme:light dark;--bg:#fff;--fg:#1f1f1f;--mut:#6b6b6b;--line:#e2e2e2;--acc:#D97757;--card:#f7f5f3}
@media(prefers-color-scheme:dark){:root{--bg:#1c1b1a;--fg:#ece9e6;--mut:#9a948e;--line:#34312f;--card:#262422}}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);height:100vh;height:100dvh;display:flex;flex-direction:column;overflow-wrap:anywhere}
header{padding:10px 14px;border-bottom:1px solid var(--line);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
header h1{font-size:15px;margin:0 8px 0 0}header h1 span{color:var(--acc)}
input,select,button{font:inherit;padding:4px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
input[type=search]{min-width:220px;flex:1}button{cursor:pointer}button:hover{border-color:var(--acc)}
#hint{padding:10px 14px;border-bottom:1px solid var(--line);background:var(--card)}#hint code{font-family:ui-monospace,monospace;background:var(--bg);padding:1px 6px;border-radius:4px}#hint button{margin-left:8px}
main{flex:1;display:flex;min-height:0}#list{width:380px;overflow:auto;border-right:1px solid var(--line)}
#detail{flex:1;overflow:auto;padding:14px 20px}
.s{padding:9px 14px;border-bottom:1px solid var(--line);cursor:pointer}.s:hover{background:var(--card)}.s.sel{background:var(--card);box-shadow:inset 3px 0 var(--acc)}
.s .t{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.s .m{color:var(--mut);font-size:12px}
.ev{margin:10px 0;padding:8px 12px;border-radius:8px;background:var(--card);white-space:pre-wrap;word-break:break-word}
.ev.prompt{border-left:3px solid var(--acc)}.ev.reply{border-left:3px solid var(--mut)}.lbl{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
details.tools{margin:8px 0;color:var(--mut)}details.tools div{font-family:ui-monospace,monospace;font-size:12px;white-space:pre-wrap;word-break:break-all}
.empty{color:var(--mut);padding:24px}#detail .m{color:var(--mut);font-size:12px;margin-bottom:8px}
#flt{display:contents}.bar{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0}#tgl,.mo{display:none}
@media (max-width:799px),(pointer:coarse) and (max-height:500px){
body{font-size:16px;-webkit-text-size-adjust:100%}
header{padding:8px 12px;padding-top:max(8px,env(safe-area-inset-top));padding-left:max(12px,env(safe-area-inset-left));padding-right:max(12px,env(safe-area-inset-right))}
header h1{flex:1;margin:0}input,select,button{font-size:16px;min-height:44px;padding:8px 12px}
input[type=search]{min-width:0;flex:1 1 100%;order:2}#tgl{display:block;order:1}#flt{order:3;display:none;width:100%;gap:8px;flex-direction:column}
body.fo #flt{display:flex}#flt select,#flt input[type=date]{width:100%}#flt .lbl{display:flex;align-items:center;gap:8px;min-height:44px;font-size:14px}
#flt input[type=checkbox]{min-height:0;width:22px;height:22px}#count{order:4;width:100%}
main{position:relative}#list,#detail{width:100%;flex:none;border:0;padding-bottom:env(safe-area-inset-bottom)}
#list{padding-left:env(safe-area-inset-left);padding-right:env(safe-area-inset-right)}
#detail{display:none;padding:0 14px env(safe-area-inset-bottom);padding-left:max(14px,env(safe-area-inset-left));padding-right:max(14px,env(safe-area-inset-right))}
body.det header,body.det #list{display:none}body.det #detail{display:block}
.s{padding:12px 14px;min-height:44px}.s .t{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}.s .m{font-size:13px}
.mo{display:block}.bar{position:sticky;top:0;z-index:1;background:var(--bg);margin:0 -14px 8px;padding:8px 14px;padding-top:max(8px,env(safe-area-inset-top));border-bottom:1px solid var(--line)}
.bar button{flex:1 1 auto}.ev{padding:10px 12px;margin:12px 0}.lbl{font-size:12px}
details.tools summary{padding:10px 0}details.tools div{font-size:13px}#detail h2{font-size:18px;margin:8px 0 4px}}
</style></head><body>
<header><h1><span>&#9724;</span> context-collector</h1>
<button id="tgl" aria-expanded="false">Filters</button><input type="search" id="q" placeholder="Search prompts, replies, tools, folders&hellip;"><div id="flt">
<select id="src"><option value="">all sources</option></select>
<select id="dir"><option value="">all folders</option></select>
<select id="br"><option value="">all branches</option></select>
<input type="date" id="from" title="from"><input type="date" id="to" title="to">
<label class="lbl"><input type="checkbox" id="empty"> show empty sessions</label><button id="copy">Copy Markdown</button><button id="delall" title="Copies a command; nothing is deleted from this page">Copy delete command (shown)</button><button id="conn" hidden title="Chromium only. Pick the context-collector data folder to let this page delete sessions">Enable delete&hellip;</button><button id="delshown" hidden>Delete shown</button><button id="dl">Download .md</button></div>
<span id="count" class="lbl"></span></header>
<div id="hint" hidden></div>
<main><div id="list"></div><div id="detail"><div class="empty">Select a session.</div></div></main>
<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
var EV=JSON.parse(document.getElementById("data").textContent);
var $=function(i){return document.getElementById(i)};
function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
var sessions={};
EV.forEach(function(e){var k=(e.source||"?")+":"+(e.session_id||"unknown");
 var s=sessions[k]||(sessions[k]={key:k,source:e.source,cwd:e.cwd,branch:e.git_branch,ev:[],first:null});
 s.ev.push(e);if(!s.cwd)s.cwd=e.cwd;if(!s.branch)s.branch=e.git_branch;
 if(!s.first&&e.prompt)s.first=e.prompt});
var all=Object.keys(sessions).map(function(k){var s=sessions[k];
 s.ev.sort(function(a,b){return a.ts<b.ts?-1:a.ts>b.ts?1:0});
 s.start=s.ev[0].ts;s.end=s.ev[s.ev.length-1].ts;
 s.sid=(s.ev.filter(function(e){return e.session_id})[0]||{}).session_id;
 s.empty=!s.ev.some(function(e){return e.prompt||e.assistant_summary||e.tool});
 s.text=s.ev.map(function(e){return [e.prompt,e.assistant_summary,e.tool,e.tool_input&&JSON.stringify(e.tool_input),e.cwd,e.git_branch].join(" ")}).join(" ").toLowerCase();
 return s}).sort(function(a,b){return a.end<b.end?1:-1});
function base(p){return p?p.replace(/\/+$/,"").split("/").pop()||p:"(unknown)"}
function fill(id,vals){var s=$(id);Array.from(new Set(vals.filter(Boolean))).sort().forEach(function(v){var o=el("option",null,id==="dir"?base(v)+"  \u2014  "+v:v);o.value=v;s.appendChild(o)})}
fill("src",all.map(function(s){return s.source}));fill("dir",all.map(function(s){return s.cwd}));fill("br",all.map(function(s){return s.branch}));
var shown=[],sel=null,ls=0;
function filter(){var q=$("q").value.toLowerCase().trim(),src=$("src").value,dir=$("dir").value,br=$("br").value,f=$("from").value,t=$("to").value;
 shown=all.filter(function(s){
  if(s.empty&&!$("empty").checked)return false;
  if(src&&s.source!==src)return false;if(dir&&s.cwd!==dir)return false;if(br&&s.branch!==br)return false;
  if(f&&s.end.slice(0,10)<f)return false;if(t&&s.start.slice(0,10)>t)return false;
  return q.split(/\s+/).every(function(w){return !w||s.text.indexOf(w)>=0})});
 var L=$("list");L.textContent="";
 shown.forEach(function(s){var d=el("div","s"+(sel===s?" sel":""));
  d.appendChild(el("div","t",s.first||"(no prompt recorded)"));
  d.appendChild(el("div","m",s.start.replace("T"," ").slice(0,16)+" \u00b7 "+base(s.cwd)+(s.branch?" @ "+s.branch:"")+" \u00b7 "+s.source+" \u00b7 "+s.ev.length+" events"));
  d.onclick=function(){var y=L.scrollTop;sel=s;show(s);filter();if(mob()){ls=y;document.body.classList.add("det");$("detail").scrollTop=0;location.hash="d"}};L.appendChild(d)});
 if(!shown.length)L.appendChild(el("div","empty","No matching sessions."));
 var ne=all.filter(function(s){return s.empty}).length;$("count").textContent=shown.length+(shown.length===1?" session":" sessions")+($("empty").checked?"":" \u00b7 "+ne+" empty hidden")}
function show(s){var D=$("detail");D.textContent="";
 D.appendChild(el("h2",null,base(s.cwd)+(s.branch?" @ "+s.branch:"")));
 D.appendChild(el("div","m",s.cwd+" \u00b7 "+s.start+" \u2192 "+s.end));
 var act=el("div","bar"),bk=el("button","mo","\u2190 Back");bk.onclick=back;act.appendChild(bk);var del=el("button",null,"Copy delete command");del.title="Copies a command; nothing is deleted from this page";
 del.onclick=function(){copyText(delCmd([s])||"# this session has no id",del,"Copy delete command")};
 var cm=el("button","mo","Copy Markdown");cm.onclick=function(){copyText(md([s]),cm,"Copy Markdown")};
 var dm=el("button","mo","Download .md");dm.onclick=function(){dl([s])};
 act.appendChild(cm);act.appendChild(dm);act.appendChild(del);D.insertBefore(act,D.firstChild);
 if(dirH){var rm=el("button",null,"Delete session");rm.onclick=function(){wipe([s])};act.appendChild(rm)}
 var tools=null;
 s.ev.forEach(function(e){
  if(e.event==="PostToolUse"||e.event==="PostToolUseFailure"){
   if(!tools){tools=el("details","tools");tools.appendChild(el("summary",null,"tool calls"));D.appendChild(tools)}
   tools.appendChild(el("div",null,(e.tool||"tool")+(e.tool_input?"  "+Object.keys(e.tool_input).map(function(k){return e.tool_input[k]}).join("  "):"")+(e.error?"  ERROR: "+e.error:"")));
   var n=tools.querySelector("summary");n.textContent="tool calls ("+tools.querySelectorAll("div").length+")";return}
  if(e.prompt){tools=null;var p=el("div","ev prompt");p.appendChild(el("div","lbl","prompt \u00b7 "+e.ts.slice(11,19)));p.appendChild(document.createTextNode(e.prompt));D.appendChild(p)}
  if(e.assistant_summary){tools=null;var r=el("div","ev reply");r.appendChild(el("div","lbl","reply \u00b7 "+e.ts.slice(11,19)));r.appendChild(document.createTextNode(e.assistant_summary));D.appendChild(r)}})}
function md(list){return list.map(function(s){var o=["## "+base(s.cwd)+(s.branch?" @ "+s.branch:""),"_"+s.cwd+" \u00b7 "+s.start+"_",""];
 s.ev.forEach(function(e){if(e.prompt)o.push("**Prompt:** "+e.prompt,"");if(e.assistant_summary)o.push("**Reply:** "+e.assistant_summary,"")});return o.join("\n")}).join("\n\n")}
function target(){return sel&&shown.indexOf(sel)>=0?[sel]:shown}
function copyText(t,b,label){
 function ok(){b.textContent="Copied";setTimeout(function(){b.textContent=label},1400)}
 function fb(){var a=document.createElement("textarea");a.value=t;document.body.appendChild(a);a.select();try{document.execCommand("copy");ok()}catch(x){}a.remove()}
 if(navigator.clipboard)navigator.clipboard.writeText(t).then(ok,fb);else fb()}
function q1(v){return /^[A-Za-z0-9._-]+$/.test(v)?v:"'"+v.replace(/'/g,"'\\''")+"'"}
function delCmd(list){var ids=Array.from(new Set(list.map(function(s){return s.sid}).filter(Boolean)));
 return ids.length?"/context-collector:clear "+ids.map(function(i){return"--session "+q1(i)}).join(" ")+" --force":""}
var dirH=null,dataH=null,rootH=null;
function say(t){$("count").textContent=t}
function idb(){return new Promise(function(ok,no){var r=indexedDB.open("context-collector",1);r.onupgradeneeded=function(){r.result.createObjectStore("h")};r.onsuccess=function(){ok(r.result)};r.onerror=function(){no(r.error)}})}
async function saveH(h){try{(await idb()).transaction("h","readwrite").objectStore("h").put(h,"dir")}catch(x){}}
async function loadH(){try{var d=await idb();return await new Promise(function(ok){var q=d.transaction("h").objectStore("h").get("dir");q.onsuccess=function(){ok(q.result||null)};q.onerror=function(){ok(null)}})}catch(x){return null}}
async function adopt(h){
 try{dataH=await h.getDirectoryHandle("data");rootH=h}catch(x){dataH=h;rootH=null}
 dirH=h;$("hint").hidden=true;$("conn").hidden=true;$("delshown").hidden=false;say("delete enabled for "+h.name);if(sel)show(sel)}
var lastH=null,PATHS=__HOME__,WIN=/Windows/i.test(navigator.userAgent),MAC=/Mac/i.test(navigator.userAgent);
async function pick(){
 try{var o={mode:"readwrite"};if(lastH)o.startIn=lastH;var h=await window.showDirectoryPicker(o);await adopt(h);saveH(h)}
 catch(x){if(x&&x.name!=="AbortError")say("could not open folder: "+x.message)}}
function connect(){
 var H=$("hint"),P=WIN?PATHS.abs:PATHS.tilde;H.textContent="";
 try{navigator.clipboard.writeText(P)}catch(x){}
 H.appendChild(document.createTextNode("Choose the folder "));H.appendChild(el("code",null,P));
 H.appendChild(document.createTextNode(" (the path is copied). "+(MAC?"It is hidden on macOS: in the dialog press \u2318\u21e7G, paste, press Enter, then Open.":WIN?"In the dialog click the address bar, paste, press Enter, then Select Folder.":"In the dialog press Ctrl+L, paste, press Enter, then Open.")));
 var b=el("button",null,"Choose folder\u2026");b.onclick=pick;H.appendChild(b);H.hidden=false;b.focus()}
async function restore(){
 var h=await loadH();if(!h||!h.queryPermission)return;lastH=h;
 try{if(await h.queryPermission({mode:"readwrite"})==="granted"){await adopt(h);return}}catch(x){return}
 var asked=false;
 async function ask(fallback){if(asked||dirH)return;asked=true;
  try{if(await h.requestPermission({mode:"readwrite"})==="granted")await adopt(h);else if(fallback)pick()}catch(x){if(fallback)pick()}}
 $("conn").textContent="Re-enable delete ("+h.name+")";
 $("conn").onclick=function(){asked=false;ask(true)};
 ["pointerdown","keydown"].forEach(function(t){document.addEventListener(t,function(){ask(false)},{once:true})})}
async function wipe(list){
 var ids=new Set(list.map(function(s){return s.sid}).filter(Boolean));
 if(!ids.size){say("no session ids to delete");return}
 var n=list.reduce(function(a,s){return a+s.ev.length},0);
 if(!confirm("Permanently delete "+ids.size+(ids.size===1?" session (":" sessions (")+n+" events) from disk? This cannot be undone."))return;
 try{var names=[];for await(var ent of dataH.entries()){if(ent[1].kind==="file"&&/^events-\d{4}-\d{2}-\d{2}\.jsonl$/.test(ent[0]))names.push(ent[0])}
  var gone=0;
  for(var i=0;i<names.length;i++){var fh=await dataH.getFileHandle(names[i]);var keep=[],drop=0;
   (await (await fh.getFile()).text()).split("\n").forEach(function(l){if(!l.trim())return;var ev=null;try{ev=JSON.parse(l)}catch(x){}
    if(ev&&typeof ev==="object"&&ids.has(String(ev.session_id)))drop++;else keep.push(l)});
   if(!drop)continue;gone+=drop;
   if(!keep.length)await dataH.removeEntry(names[i]);
   else{var w=await fh.createWritable();await w.write(keep.join("\n")+"\n");await w.close()}}
  if(rootH){for(var id of ids){try{await (await rootH.getDirectoryHandle("state")).removeEntry(String(id).replace(/[^A-Za-z0-9_\-]/g,"_").slice(0,100)+".json")}catch(x){}}
   try{await rootH.removeEntry("view.html")}catch(x){}}
  all=all.filter(function(s){return !(s.sid&&ids.has(s.sid))});sel=null;filter();
  if(shown.length){sel=shown[0];show(sel);filter()}else $("detail").textContent="";
  say("deleted "+gone+" events from disk")}
 catch(x){say("delete failed: "+x.message)}}
if(window.showDirectoryPicker){$("conn").hidden=false;$("conn").onclick=connect;restore()}
$("delshown").onclick=function(){wipe(shown)};
$("copy").onclick=function(){copyText(md(target()),$("copy"),"Copy Markdown")};
$("delall").onclick=function(){var c=delCmd(shown);copyText(c||"# no session ids to delete",$("delall"),"Copy delete command (shown)")};
function dl(l){var a=document.createElement("a");a.href="data:text/markdown;charset=utf-8,"+encodeURIComponent(md(l));a.download="context-export.md";a.click()}
$("dl").onclick=function(){dl(target())};
function mob(){return window.matchMedia("(max-width:799px),(pointer:coarse) and (max-height:500px)").matches}
function back(){if(location.hash==="#d")history.back();else leave()}
function leave(){document.body.classList.remove("det");$("list").scrollTop=ls}
window.addEventListener("hashchange",function(){var d=location.hash==="#d"&&mob();if(d)document.body.classList.add("det");else leave()})
$("tgl").onclick=function(){var o=document.body.classList.toggle("fo");this.setAttribute("aria-expanded",o)};
["q","src","dir","br","from","to","empty"].forEach(function(i){$(i).addEventListener("input",filter)});
filter();if(shown.length){sel=shown[0];show(sel);filter()}
</script></body></html>
"""


def parse_since(value):
    """'7d' -> date 7 days ago; 'YYYY-MM-DD' -> that date."""
    m = re.fullmatch(r"(\d+)d", value)
    if m:
        return datetime.date.today() - datetime.timedelta(days=int(m.group(1)))
    return datetime.date.fromisoformat(value)


def load_events(files, since=None, is_ignored=lambda cwd: False):
    events = []
    for p in files:
        m = re.search(r"events-(\d{4}-\d{2}-\d{2})\.jsonl$", p)
        if since and m and datetime.date.fromisoformat(m.group(1)) < since:
            continue
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(ev, dict) and ev.get("ts") and not is_ignored(ev.get("cwd")):
                        events.append(ev)
        except OSError:
            continue
    return events


def render(events, home=None):
    blob = json.dumps(events, ensure_ascii=False)
    # keep the payload inert inside <script type="application/json">
    blob = blob.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    blob = blob.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    abs_path = os.path.abspath(os.path.expanduser(home or "~/.claude/context-collector"))
    user = os.path.expanduser("~")
    tilde = "~" + abs_path[len(user):] if abs_path.startswith(user + os.sep) else abs_path
    where = json.dumps({"abs": abs_path, "tilde": tilde})
    where = where.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return TEMPLATE.replace("__HOME__", where).replace("__DATA__", blob)


def write_html(page, out_path):
    os.makedirs(os.path.dirname(out_path), mode=0o700, exist_ok=True)
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(page)
    os.chmod(out_path, 0o600)


def run(args, files, home, is_ignored):
    since, out, open_it = None, os.path.join(home, "view.html"), True
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--since" and i + 1 < len(args):
            since = parse_since(args[i + 1])
            i += 1
        elif a == "--out" and i + 1 < len(args):
            out = os.path.expanduser(args[i + 1])
            i += 1
        elif a == "--no-open":
            open_it = False
        else:
            raise SystemExit("usage: collector.py view [--since 7d|YYYY-MM-DD] [--out FILE] [--no-open]")
        i += 1
    events = load_events(files, since, is_ignored)
    write_html(render(events, home), out)
    sessions = len({(e.get("source"), e.get("session_id")) for e in events})
    print("wrote %s (%d events, %d sessions)" % (out, len(events), sessions))
    if open_it:
        webbrowser.open(pathlib.Path(os.path.abspath(out)).as_uri())
