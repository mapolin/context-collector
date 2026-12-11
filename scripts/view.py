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
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>context-collector</title>
<style>
:root{color-scheme:light dark;--bg:#fff;--fg:#1f1f1f;--mut:#6b6b6b;--line:#e2e2e2;--acc:#D97757;--card:#f7f5f3}
@media(prefers-color-scheme:dark){:root{--bg:#1c1b1a;--fg:#ece9e6;--mut:#9a948e;--line:#34312f;--card:#262422}}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);height:100vh;display:flex;flex-direction:column}
header{padding:10px 14px;border-bottom:1px solid var(--line);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
header h1{font-size:15px;margin:0 8px 0 0}header h1 span{color:var(--acc)}
input,select,button{font:inherit;padding:4px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
input[type=search]{min-width:220px;flex:1}button{cursor:pointer}button:hover{border-color:var(--acc)}
main{flex:1;display:flex;min-height:0}#list{width:380px;overflow:auto;border-right:1px solid var(--line)}
#detail{flex:1;overflow:auto;padding:14px 20px}
.s{padding:9px 14px;border-bottom:1px solid var(--line);cursor:pointer}.s:hover{background:var(--card)}.s.sel{background:var(--card);box-shadow:inset 3px 0 var(--acc)}
.s .t{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.s .m{color:var(--mut);font-size:12px}
.ev{margin:10px 0;padding:8px 12px;border-radius:8px;background:var(--card);white-space:pre-wrap;word-break:break-word}
.ev.prompt{border-left:3px solid var(--acc)}.ev.reply{border-left:3px solid var(--mut)}.lbl{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
details.tools{margin:8px 0;color:var(--mut)}details.tools div{font-family:ui-monospace,monospace;font-size:12px;white-space:pre-wrap;word-break:break-all}
.empty{color:var(--mut);padding:24px}#detail .m{color:var(--mut);font-size:12px;margin-bottom:8px}
</style></head><body>
<header><h1><span>&#9724;</span> context-collector</h1>
<input type="search" id="q" placeholder="Search prompts, replies, tools, folders&hellip;">
<select id="src"><option value="">all sources</option></select>
<select id="dir"><option value="">all folders</option></select>
<select id="br"><option value="">all branches</option></select>
<input type="date" id="from" title="from"><input type="date" id="to" title="to">
<label class="lbl"><input type="checkbox" id="empty"> show empty sessions</label><button id="copy">Copy Markdown</button><button id="delall" title="Copies a command; nothing is deleted from this page">Copy delete command (shown)</button><button id="dl">Download .md</button>
<span id="count" class="lbl"></span></header>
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
var shown=[],sel=null;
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
  d.onclick=function(){sel=s;show(s);filter()};L.appendChild(d)});
 if(!shown.length)L.appendChild(el("div","empty","No matching sessions."));
 var ne=all.filter(function(s){return s.empty}).length;$("count").textContent=shown.length+(shown.length===1?" session":" sessions")+($("empty").checked?"":" \u00b7 "+ne+" empty hidden")}
function show(s){var D=$("detail");D.textContent="";
 D.appendChild(el("h2",null,base(s.cwd)+(s.branch?" @ "+s.branch:"")));
 D.appendChild(el("div","m",s.cwd+" \u00b7 "+s.start+" \u2192 "+s.end));
 var del=el("button",null,"Copy delete command");del.title="Copies a command; nothing is deleted from this page";
 del.onclick=function(){copyText(delCmd([s])||"# this session has no id",del,"Copy delete command")};
 D.appendChild(del);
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
$("copy").onclick=function(){copyText(md(target()),$("copy"),"Copy Markdown")};
$("delall").onclick=function(){var c=delCmd(shown);copyText(c||"# no session ids to delete",$("delall"),"Copy delete command (shown)")};
$("dl").onclick=function(){var a=document.createElement("a");a.href="data:text/markdown;charset=utf-8,"+encodeURIComponent(md(target()));a.download="context-export.md";a.click()};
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


def render(events):
    blob = json.dumps(events, ensure_ascii=False)
    # keep the payload inert inside <script type="application/json">
    blob = blob.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    blob = blob.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return TEMPLATE.replace("__DATA__", blob)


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
    write_html(render(events), out)
    sessions = len({(e.get("source"), e.get("session_id")) for e in events})
    print("wrote %s (%d events, %d sessions)" % (out, len(events), sessions))
    if open_it:
        webbrowser.open(pathlib.Path(os.path.abspath(out)).as_uri())
