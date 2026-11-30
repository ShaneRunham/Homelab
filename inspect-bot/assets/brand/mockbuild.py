"""Build announce_mock.html: Discord-accurate mock-ups of /announce styles (dark theme)."""
import json, base64, os
ME = json.load(open("mock/me.json"))
USED = set()
def emo(n):
    USED.add(n); return f'<span class="emo e-{n}" role="img" aria-label=":{n}:"></span>'
LOGO = "data:image/png;base64," + base64.b64encode(open("logo_thumb.png", "rb").read()).decode()
ch = lambda n: f'<span class="chan">#&#8203;{n}</span>'
role = lambda n, col: f'<span class="role" style="--rc:{col}">@{n}</span>'
DPGS, N1, N2, N3, YES, LIVE, NEW = emo("dpgs"), emo("dpgs_1"), emo("dpgs_2"), emo("dpgs_3"), emo("dpgs_yes"), emo("dpgs_live"), emo("dpgs_new")
PINK, PURPLE = "#FF286E", "#9664FF"
TIME = "Friday 4 December 2026 21:00"
def msg(body, ts="Today at 21:04"):
    return f'''<div class="msg"><span class="av" role="img" aria-label="{ME['name']}"></span><div class="mbody">
<div class="mhead"><span class="uname" style="color:{ME['colour']}">{ME['name']}</span><span class="rbadge">{ME['top_role']}</span><span class="ts">{ts}</span></div>
<div class="mtext">{body}</div></div></div>'''
V = {}
# A: BLS style, normal emoji
V["A"] = {"name": "BLS style", "note": "Exactly how BLS staff post: big heading, ping under it, bullets with normal emoji, a Resources section.",
 "news": msg(f'''<h1>🏍️ Trades v2 is live!</h1><p>[{role("Announcements", PINK)}]</p>
<p>The trade form was more hassle than it needed to be, so it's gone. <b>From today:</b></p>
<ul><li>📝 <b>Post your trade</b> in {ch("💱・trades")}, any way you like.<ul><li>The bot opens a thread on your post for offers.</li></ul></li>
<li>💬 <b>Talk trades</b> in {ch("💬・trades-chat")}, not in the listings.</li><li>📕 <b>Read the rules:</b> they now live in {ch("📕・rules")}.</li></ul>
<p>Always use the in-game trade pop-up. <b>Never hand a bike over first.</b> 🤝</p>
<h2>🔗 Resources:</h2><ul><li>How trading works: {ch("💱・trades")}</li><li>Server rules: {ch("📕・rules")}</li></ul>'''),
 "event": msg(f'''<h1>🏁 Friday Rideout!</h1><p>[{role("Rideouts", PURPLE)}]</p>
<p>We're rolling out <span class="tstamp">{TIME}</span>, that's <b><span class="tstamp">in 4 days</span></b>.</p>
<ul><li>📍 <b>Where:</b> BLS · Chicago, meet at the docks</li><li>🎙️ <b>Voice:</b> {ch("🏍️・Rideout VC")}<ul><li>Be in voice 10 minutes before we roll.</li></ul></li><li>🧑‍✈️ <b>Host:</b> showtime</li></ul>
<p>Bring a bike that can hold formation. <b>Rideout rules apply.</b></p><p>React ✅ if you're coming!</p>
<div class="reacts"><span class="react on">✅ 7</span></div>''')}
# B: BLS style + DPGS emoji
V["B"] = {"name": "BLS style + DPGS emoji", "note": "Same layout as BLS, but with your own emoji: the 3D logo in the heading and the DPGS number tiles.",
 "news": msg(f'''<h1>{DPGS} Trades v2 is live!</h1><p>[{role("Announcements", PINK)}]</p>
<p>The trade form was more hassle than it needed to be, so it's gone. <b>From today:</b></p>
<ul><li>{N1} <b>Post your trade</b> in {ch("💱・trades")}, any way you like.<ul><li>The bot opens a thread on your post for offers.</li></ul></li>
<li>{N2} <b>Talk trades</b> in {ch("💬・trades-chat")}, not in the listings.</li><li>{N3} <b>Read the rules:</b> they now live in {ch("📕・rules")}.</li></ul>
<p>Always use the in-game trade pop-up. <b>Never hand a bike over first.</b> 🤝</p>
<h2>{NEW} Resources:</h2><ul><li>How trading works: {ch("💱・trades")}</li><li>Server rules: {ch("📕・rules")}</li></ul>'''),
 "event": msg(f'''<h1>{DPGS} Friday Rideout!</h1><p>[{role("Rideouts", PURPLE)}]</p>
<p>We're rolling out <span class="tstamp">{TIME}</span>, that's <b><span class="tstamp">in 4 days</span></b>.</p>
<ul><li>{N1} <b>Where:</b> BLS · Chicago, meet at the docks</li><li>{N2} <b>Voice:</b> {ch("🏍️・Rideout VC")}<ul><li>Be in voice 10 minutes before we roll.</li></ul></li><li>{N3} <b>Host:</b> showtime</li></ul>
<p>Bring a bike that can hold formation. <b>Rideout rules apply.</b> {LIVE}</p><p>React {YES} if you're coming!</p>
<div class="reacts"><span class="react on">{YES} 7</span></div>''')}
# C: clean card
def card(colour, label, title, inner, fields=""):
    return f'''<div class="embed" style="--ec:{colour}"><div class="emain"><div class="elabel">{label}</div><div class="etitle">{title}</div>
<div class="edesc">{inner}</div>{fields}<div class="efoot"><img alt="" src="{LOGO}">DPGS Staff · Earn your spot · Today at 21:04</div></div><img class="ethumb" alt="" src="{LOGO}"></div>'''
V["C"] = {"name": "Clean card", "note": "A tidy card with a colour strip per type and the 3D logo in the corner. Looks the most official, less like a person typed it.",
 "news": msg(f'''<p>{role("Announcements", PINK)}</p>''' + card(PINK, "📢 CREW NEWS", "Trades v2 is live",
   f'''<p>The trade form was more hassle than it needed to be, so it's gone.</p><p>▸ <b>Post your trade</b> in {ch("💱・trades")}, any way you like.<br>▸ <b>Talk trades</b> in {ch("💬・trades-chat")}.<br>▸ <b>Read the rules:</b> they now live in {ch("📕・rules")}.</p>''')),
 "event": msg(f'''<p>{role("Rideouts", PURPLE)}</p>''' + card(PURPLE, "🏍️ RIDEOUT", "Friday rideout",
   f'''<p>Bring a bike that can hold formation and jump in {ch("🏍️・Rideout VC")} before we roll out.</p>''',
   f'''<div class="efields"><div><b>When</b><span class="tstamp">{TIME}</span></div><div><b>Where</b>BLS · Chicago<br>Meet at the docks</div><div><b>Host</b>showtime</div></div>''') +
   '<div class="buttons"><span class="btn green">✅ I\'m in · 7</span><span class="btn">🤔 Maybe · 2</span></div>')}
# D: minimal
V["D"] = {"name": "Minimal", "note": "Fewest moving parts: a small label line, a bold heading, short lines. No emoji bullets, no card.",
 "news": msg(f'''<p class="sub">{DPGS} DPGS · CREW NEWS</p><h2>Trades v2 is live</h2>
<p>The trade form was more hassle than it needed to be, so it's gone.</p>
<p><b>Post your trade</b> in {ch("💱・trades")}, any way you like. The bot opens a thread for offers.<br><b>Talk trades</b> in {ch("💬・trades-chat")}.<br><b>Rules</b> now live in {ch("📕・rules")}.</p>
<p class="sub">{role("Announcements", PINK)}</p>'''),
 "event": msg(f'''<p class="sub">{DPGS} DPGS · RIDEOUT</p><h2>Friday rideout</h2>
<p><span class="tstamp">{TIME}</span> · BLS Chicago, meet at the docks · host showtime</p>
<p>Jump in {ch("🏍️・Rideout VC")} 10 minutes before. React {YES} if you're coming.</p>
<p class="sub">{role("Rideouts", PURPLE)}</p><div class="reacts"><span class="react on">{YES} 7</span></div>''')}

tabs = "".join(f'<button type="button" class="tab" data-v="{k}" id="tab-{k}">{k} · {v["name"]}</button>' for k, v in V.items())
panels = "".join(f'''<section class="panel" data-v="{k}" {'hidden' if k != 'A' else ''}><p class="note"><b>{k} · {v["name"]}.</b> {v["note"]}</p>
<div class="chanhead"># 📢・announcements</div><div class="ex" data-ex="news">{v["news"]}</div><div class="ex" data-ex="event" hidden>{v["event"]}</div></section>''' for k, v in V.items())
html = f'''<title>DPGS Announcement Styles</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
/* Layout: one column; tabs pick a style, a switch picks the example; the message area copies Discord's dark chat. Single dark theme on purpose (Discord dark). */
:root {{ --page:#1e1f22; --chat:#313338; --text:#dbdee1; --muted:#949ba4; --hdr:#f2f3f5; --embed:#2b2d31; --line:#3f4147; --pink:#ff286e;
  --ui:"Noto Sans","Segoe UI",system-ui,sans-serif; color-scheme:dark; }}
body {{ background:var(--page); color:var(--text); font-family:var(--ui); padding-left:max(16px,env(safe-area-inset-left,0px)); padding-right:max(16px,env(safe-area-inset-right,0px)); padding-block:20px 40px; }}
.wrap {{ max-width:760px; margin:0 auto; display:flex; flex-direction:column; gap:14px; }}
h1.page {{ font-size:22px; margin:0; color:var(--hdr); }} .lede {{ margin:0; color:var(--muted); line-height:1.5; }}
.tabs {{ display:flex; flex-wrap:wrap; gap:8px; }}
.tab, .sw button {{ font:600 14px var(--ui); color:var(--text); background:var(--embed); border:1px solid var(--line); border-radius:8px; padding:8px 12px; cursor:pointer; }}
.tab[aria-pressed="true"], .sw button[aria-pressed="true"] {{ background:var(--pink); border-color:var(--pink); color:#140810; }}
.tab:focus-visible, .sw button:focus-visible {{ outline:2px solid #fff; outline-offset:2px; }}
.sw {{ display:flex; gap:8px; align-items:center; color:var(--muted); font-size:13px; }}
.note {{ margin:0 0 10px; color:var(--muted); line-height:1.5; }} .note b {{ color:var(--hdr); }}
.panel {{ background:var(--chat); border-radius:10px; padding:0 0 14px; overflow:hidden; }}
.chanhead {{ padding:12px 16px; border-bottom:1px solid #26272b; color:var(--hdr); font-weight:700; font-size:15px; margin-bottom:12px; }}
.panel .note {{ padding:12px 16px 0; }}
.msg {{ display:flex; gap:14px; padding:4px 16px; }} .av {{ width:40px; height:40px; border-radius:50%; flex:none; background:url("{ME['avatar']}") center/cover; }}
.mbody {{ min-width:0; flex:1; }} .mhead {{ display:flex; flex-wrap:wrap; align-items:baseline; gap:6px; }}
.uname {{ font-weight:600; font-size:16px; }} .rbadge {{ font-size:11px; background:#3a3c42; border-radius:4px; padding:1px 5px; color:var(--text); }}
.ts {{ font-size:12px; color:var(--muted); }}
.mtext {{ font-size:16px; line-height:1.375; overflow-wrap:anywhere; }}
.mtext p {{ margin:4px 0; }} .mtext h1 {{ font-size:24px; line-height:1.375; margin:8px 0 4px; color:var(--hdr); }} .mtext h2 {{ font-size:20px; margin:12px 0 4px; color:var(--hdr); }}
.mtext ul {{ margin:4px 0; padding-left:20px; }} .mtext li {{ margin:2px 0; }} .mtext ul ul {{ list-style:circle; }}
.sub {{ font-size:13px; color:var(--muted); font-weight:700; letter-spacing:.02em; }}
.emo {{ display:inline-block; width:22px; height:22px; vertical-align:-5px; background:center/contain no-repeat; }} {{EMOCSS}} .mtext h1 .emo {{ width:30px; height:30px; vertical-align:-6px; }} .mtext h2 .emo {{ width:26px; height:26px; }}
.chan {{ background:rgba(88,101,242,.3); color:#c9cdfb; border-radius:3px; padding:0 2px; font-weight:500; }}
.role {{ color:var(--rc); background:color-mix(in srgb, var(--rc) 16%, transparent); border-radius:3px; padding:0 2px; font-weight:500; }}
.tstamp {{ background:rgba(78,80,88,.6); border-radius:3px; padding:0 2px; }}
.reacts {{ margin-top:6px; }} .react {{ display:inline-flex; align-items:center; gap:4px; font-size:14px; border-radius:8px; padding:2px 8px; background:#2b2d31; border:1px solid transparent; }}
.react.on {{ background:rgba(88,101,242,.15); border-color:#5865f2; }}
.embed {{ display:flex; gap:12px; background:var(--embed); border-left:4px solid var(--ec); border-radius:4px; padding:10px 14px 12px 12px; margin-top:6px; max-width:520px; }}
.emain {{ min-width:0; flex:1; }} .ethumb {{ width:72px; height:72px; flex:none; object-fit:contain; }}
.elabel {{ font-size:13px; font-weight:600; color:var(--hdr); }} .etitle {{ font-weight:700; color:var(--hdr); margin:4px 0; }}
.edesc {{ font-size:14px; line-height:1.4; }} .edesc p {{ margin:4px 0; }}
.efields {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(120px,1fr)); gap:8px; margin-top:8px; font-size:14px; }} .efields b {{ display:block; color:var(--hdr); }}
.efoot {{ display:flex; align-items:center; gap:6px; font-size:12px; color:var(--muted); margin-top:8px; }} .efoot img {{ width:20px; height:20px; }}
.buttons {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:8px; }} .btn {{ background:#4e5058; color:#fff; border-radius:4px; padding:6px 14px; font-size:14px; font-weight:500; }} .btn.green {{ background:#248046; }}
@media (prefers-reduced-motion: no-preference) {{ .panel {{ transition:opacity .15s; }} }}
</style>
<div class="wrap">
<h1 class="page">DPGS announcement styles</h1>
<p class="lede">Mock-ups drawn the way Discord shows them in the server: your name and picture, real role tags, short channel links, DPGS emoji. Nothing has been posted. Pick a style, then switch between a news post and a rideout post.</p>
<div class="tabs" role="group" aria-label="Style">{tabs}</div>
<div class="sw" role="group" aria-label="Example"><span>Example:</span><button type="button" id="ex-news" data-ex="news">📢 News</button><button type="button" id="ex-event" data-ex="event">🏍️ Rideout</button></div>
{panels}
</div>
<script>
(function () {{
  var v = "A", ex = "news";
  function render() {{
    document.querySelectorAll(".tab").forEach(function (b) {{ b.setAttribute("aria-pressed", b.dataset.v === v); }});
    document.querySelectorAll(".sw button").forEach(function (b) {{ b.setAttribute("aria-pressed", b.dataset.ex === ex); }});
    document.querySelectorAll(".panel").forEach(function (p) {{ p.hidden = p.dataset.v !== v;
      p.querySelectorAll(".ex").forEach(function (e) {{ e.hidden = e.dataset.ex !== ex; }}); }});
  }}
  document.querySelectorAll(".tab").forEach(function (b) {{ b.addEventListener("click", function () {{ v = b.dataset.v; render(); }}); }});
  document.querySelectorAll(".sw button").forEach(function (b) {{ b.addEventListener("click", function () {{ ex = b.dataset.ex; render(); }}); }});
  render();
}})();
</script>'''
html = html.replace('{EMOCSS}', ' '.join(f'.e-{n} {{background-image:url(data:image/png;base64,{base64.b64encode(open(f"emoji3/{n}.png","rb").read()).decode()})}}' for n in USED))
open("mock/announce_mock.html", "w").write(html); print(len(html) // 1024, "KB")
