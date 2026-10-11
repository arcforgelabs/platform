#!/usr/bin/env python3
"""Render the build-out status board from this repo's issues.

GitHub issues are the source of truth. This script reads them with `gh`
and writes one self-contained HTML page (stdout, or the path given as the
first argument). An agent publishes that page to the status board URL in
README.md with its Artifact tool. Names and states only: the page never
carries issue bodies beyond the Gate section.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import subprocess
import sys
import urllib.parse

REPO = "arcforgelabs/platform"
BOARD = "https://claude.ai/artifact/Ga4Uv5TaerEHsNmi2JsCLE"
SESSION = "https://claude.ai/code?q="
TRACKS = [
    ("Security rollout", "Operator agent environment, workstation cleanup, rotation, lock-down, enrolment drill."),
    ("GitOps framework", "This repo, the gateway runner, OpenTofu stacks, Flux, Ansible, drift jobs."),
    ("Secrets", "OpenBao on its own host, Secret drop, every secret moved in once, Bitwarden SM retired."),
]
STATES = [  # (key, word, chip class) in display priority
    ("done", "Done", "ok"),
    ("blocked", "Blocked", "danger"),
    ("in-progress", "In progress", "info"),
    ("todo", "Not started", "neutral"),
]


def issues() -> list[dict]:
    out = subprocess.run(
        ["gh", "issue", "list", "-R", REPO, "--state", "all", "--limit", "500",
         "--json", "number,title,state,labels,milestone,updatedAt,closedAt,url,body"],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def labels(i: dict) -> set[str]:
    return {lab["name"] for lab in i.get("labels", [])}


def state(i: dict) -> str:
    if i["state"] == "CLOSED":
        return "done"
    ls = labels(i)
    if "blocked" in ls:
        return "blocked"
    if "in-progress" in ls:
        return "in-progress"
    return "todo"


def section(body: str, name: str) -> str:
    m = re.search(rf"^### {re.escape(name)}\s*\n(.*?)(?=^### |\Z)", body or "", flags=re.S | re.M)
    return m.group(1).strip() if m else ""


def inline(md: str) -> str:
    t = html.escape(md)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', t)
    return t


def plain(md: str) -> str:
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", md or "")
    return re.sub(r"\s+", " ", t.replace("`", "")).strip()


def prompt(i: dict, mine: bool) -> str:
    body = i.get("body", "")
    gate = plain(section(body, "Gate"))
    links = plain(section(body, "Links"))
    needs = plain(section(body, "Needs Samuel"))
    if mine:
        return (
            f"I'm Samuel. Step \"{i['title']}\" in {REPO} is waiting on me: {needs}\n"
            f"Issue: {i['url']}\nGate: {gate}\nDesign: {links}\n\n"
            f"Read the issue and all its comments, and docs/tracking.md in {REPO}. Tell me exactly what I need to do, in order, "
            "and what you will do around it. Do the parts you can do yourself, then stop and wait for me before anything that needs "
            "my approval, my key or a secret. Never put a secret value in an issue, PR, commit or log. "
            f"Comment on the issue with the outcome, then refresh the Platform Build board ({BOARD}) with scripts/status-board.py."
        )
    return (
        f"Work on step \"{i['title']}\" in {REPO}.\n"
        f"Issue: {i['url']}\nGate: {gate}\nDesign: {links}\n\n"
        f"First read VISION.md, README.md and docs/tracking.md in {REPO}, then the issue and all its comments. "
        "Label the issue in-progress, comment when something real changes, and close it only when the gate passes, with the evidence. "
        "Never put a secret value in an issue, PR, commit or log; privileged provider writes run from prod-forge-gateway only. "
        f"After each change to the step, refresh the Platform Build board ({BOARD}): run scripts/status-board.py and publish the page to that URL."
    )


def session_link(i: dict, mine: bool) -> str:
    text = prompt(i, mine)
    url = SESSION + urllib.parse.quote(text, safe="")
    word = "Do my part" if mine else "Start session"
    cls = "go you" if mine else "go"
    return (
        f'<span class="act"><button type="button" class="{cls}" data-prompt="{html.escape(text, quote=True)}" '
        f'title="Copies a ready prompt for a new Claude Code session">{word}</button>'
        f'<a class="web" href="{url}" target="_blank" rel="noopener" title="Opens claude.ai/code in a browser with the prompt filled in">web ↗</a></span>'
    )


def step_no(title: str) -> tuple[int, str]:
    m = re.match(r"^\S+\s+(\d+)\s*·\s*(.*)$", title)
    return (int(m.group(1)), m.group(2)) if m else (999, title)


def chip(key: str) -> str:
    for k, word, cls in STATES:
        if k == key:
            return f'<span class="chip {cls}">{word}</span>'
    return ""


def when(ts: str | None) -> str:
    if not ts:
        return ""
    d = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=10, minutes=30)))
    return d.strftime("%-d %b %H:%M")


def render(items: list[dict], now: dt.datetime) -> str:
    steps = [i for i in items if "step" in labels(i)]
    deploys = sorted((i for i in items if "deploy" in labels(i)), key=lambda i: i["updatedAt"], reverse=True)[:8]
    alerts = [i for i in items if i["state"] == "OPEN" and labels(i) & {"break-glass", "drift"}]
    # Needs you: steps waiting on Samuel that are live now, either started or the
    # next open step of their track. Later key-touch steps stay on the track list.
    first: dict[str, int] = {}
    for name, _ in TRACKS:
        open_steps = sorted((i for i in steps if i["state"] == "OPEN" and (i.get("milestone") or {}).get("title") == name), key=lambda i: step_no(i["title"])[0])
        if open_steps:
            first[name] = open_steps[0]["number"]
    nxt = set(first.values())
    needs = [i for i in steps if i["state"] == "OPEN" and "needs-samuel" in labels(i)
             and (state(i) in ("in-progress", "blocked") or i["number"] in nxt)]
    counts = {k: sum(1 for i in steps if state(i) == k) for k, _, _ in STATES}
    total = len(steps) or 1

    tracks_html = []
    for name, desc in TRACKS:
        ts = sorted((i for i in steps if (i.get("milestone") or {}).get("title") == name), key=lambda i: step_no(i["title"])[0])
        done = sum(1 for i in ts if state(i) == "done")
        pct = round(100 * done / len(ts)) if ts else 0
        rows = []
        for i in ts:
            n, label = step_no(i["title"])
            s = state(i)
            ls = labels(i)
            live = s in ("in-progress", "blocked") or i["number"] == first.get(name)
            flags = ""
            if "needs-samuel" in ls and s != "done":
                flags += '<span class="chip you">Needs you</span>' if live else '<span class="chip neutral">Your part later</span>'
            if "supplier-gate" in ls and s != "done":
                flags += '<span class="chip warn">Supplier gate</span>'
            gate = section(i.get("body", ""), "Gate")
            first_open = first.get(name)
            live = s in ("in-progress", "blocked") or i["number"] == first_open
            mine = "needs-samuel" in ls and s != "done" and live
            if s == "done":
                nxt_line, btn = "", ""
            elif mine:
                nxt_line = f'<span class="next you"><b>You:</b> {inline(section(i.get("body", ""), "Needs Samuel"))}</span>'
                btn = session_link(i, True)
            elif s == "blocked":
                nxt_line = '<span class="next"><b>Unblock:</b> the first comment on the issue says what blocks it.</span>'
                btn = session_link(i, False)
            elif s == "in-progress":
                nxt_line = '<span class="next"><b>Agent:</b> continue from the latest comment on the issue.</span>'
                btn = session_link(i, False)
            elif i["number"] == first_open:
                nxt_line = '<span class="next"><b>Agent:</b> start this step.</span>'
                btn = session_link(i, False)
            else:
                later = section(i.get("body", ""), "Needs Samuel") if "needs-samuel" in ls else ""
                later = f' Your part when it starts: {inline(later)}' if later else ""
                nxt_line = f'<span class="next later">Queued behind step {step_no(next(x["title"] for x in steps if x["number"] == first_open))[0]} in this track. Can start early if it does not depend on it.{later}</span>'
                btn = session_link(i, False)
            rows.append(
                f'<li class="step s-{s}"><span class="n">{n}</span>'
                f'<div class="what"><a class="t" href="{i["url"]}">{html.escape(label)}</a>'
                f'<span class="gate">Gate: {inline(gate)}</span>{nxt_line}</div>'
                f'<div class="st">{chip(s)}{flags}<span class="upd">#{i["number"]} · {when(i["updatedAt"])}</span>{btn}</div></li>'
            )
        segs = "".join(f'<i class="seg s-{state(i)}" title="{html.escape(i["title"])}"></i>' for i in ts)
        tracks_html.append(
            f'<section class="track"><div class="th"><div><h2>{html.escape(name)}</h2><p>{html.escape(desc)}</p></div>'
            f'<div class="pct"><b>{done}</b>/{len(ts)} done<span>{pct}%</span></div></div>'
            f'<div class="bar" aria-hidden="true">{segs}</div><ol class="steps">{"".join(rows)}</ol></section>'
        )

    def mini(lst: list[dict], empty: str, mine: bool = False) -> str:
        if not lst:
            return f'<p class="empty">{empty}</p>'
        return "<ul class=\"mini\">" + "".join(
            f'<li><a href="{i["url"]}">#{i["number"]} {html.escape(i["title"])}</a><span>{session_link(i, True) if mine else when(i["updatedAt"])}</span></li>' for i in lst
        ) + "</ul>"

    stat = "".join(
        f'<div class="stat"><span class="v">{counts[k]}</span><span class="k">{word}</span><i class="meter {cls}" style="--w:{100*counts[k]/total:.0f}%"></i></div>'
        for k, word, cls in STATES
    )
    stamp = now.astimezone(dt.timezone(dt.timedelta(hours=10, minutes=30))).strftime("%-d %B %Y, %H:%M ACDT")
    return TEMPLATE.format(
        stamp=stamp, repo=REPO, stat=stat,
        needs=mini(needs, "Nothing is waiting on you.", True),
        alerts=mini(alerts, "No open break-glass or drift issue."),
        deploys=mini(deploys, "No deploy recorded yet. Every live change gets a Deploy record issue until the gateway runner exists."),
        tracks="".join(tracks_html),
    )


TEMPLATE = """<title>Platform Build</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
/* Arc Forge Design System tokens, dark first. Layout: summary strip, then one column per track of numbered steps. */
:root{{
  --ground:#0d0d0f; --card:#111113; --raised:#141416; --hover:#1a1a1e;
  --text:#c6c6cb; --strong:#f5f5f7; --muted:#8a8a94; --line:#202026; --line-strong:#303038;
  --accent:#e5243b; --accent-soft:rgba(229,36,59,.12); --link:#ea5264;
  --ok:#22c55e; --ok-soft:rgba(34,197,94,.10); --warn:#f59e0b; --warn-soft:rgba(245,158,11,.10);
  --danger:#f87171; --danger-soft:rgba(248,113,113,.10); --info:#60a5fa; --info-soft:rgba(96,165,250,.12);
  --neutral:#8a8a94; --neutral-soft:rgba(184,189,196,.10);
  --body:"Geist",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  --mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  color-scheme:dark;
}}
@media (prefers-color-scheme: light){{:root:not([data-theme="dark"]){{
  --ground:#f2f2f5; --card:#ffffff; --raised:#ffffff; --hover:#eaeaef;
  --text:#3a3a42; --strong:#18181b; --muted:#68676f; --line:#e2e2e8; --line-strong:#ccccd4;
  --accent:#c41e30; --accent-soft:rgba(196,30,48,.08); --link:#981e2e;
  --ok:#166534; --ok-soft:rgba(22,101,52,.09); --warn:#92400e; --warn-soft:rgba(146,64,14,.09);
  --danger:#b91c1c; --danger-soft:rgba(185,28,28,.09); --info:#1d4ed8; --info-soft:rgba(29,78,216,.09);
  --neutral:#68676f; --neutral-soft:rgba(90,98,110,.09); color-scheme:light }}}}
:root[data-theme="light"]{{
  --ground:#f2f2f5; --card:#ffffff; --raised:#ffffff; --hover:#eaeaef;
  --text:#3a3a42; --strong:#18181b; --muted:#68676f; --line:#e2e2e8; --line-strong:#ccccd4;
  --accent:#c41e30; --accent-soft:rgba(196,30,48,.08); --link:#981e2e;
  --ok:#166534; --ok-soft:rgba(22,101,52,.09); --warn:#92400e; --warn-soft:rgba(146,64,14,.09);
  --danger:#b91c1c; --danger-soft:rgba(185,28,28,.09); --info:#1d4ed8; --info-soft:rgba(29,78,216,.09);
  --neutral:#68676f; --neutral-soft:rgba(90,98,110,.09); color-scheme:light }}
:root[data-theme="dark"]{{color-scheme:dark}}
*{{box-sizing:border-box}}
body{{background:var(--ground);color:var(--text);font:15px/1.55 var(--body);-webkit-font-smoothing:antialiased;padding-inline:16px;padding-block:0 56px}}
@media (min-width:640px){{body{{padding-inline:24px}}}}
.shell{{max-width:1240px;margin:0 auto;display:flex;flex-direction:column;gap:22px}}
a{{color:var(--link);text-underline-offset:2px}}
:focus-visible{{outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}}
code{{font:12.5px var(--mono);padding:0 4px;border-radius:5px;background:var(--raised);border:1px solid var(--line)}}
header{{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:12px 24px;padding-block:28px 6px;border-bottom:1px solid var(--line)}}
.eyebrow{{font:500 12px/1.4 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--accent)}}
h1{{margin:6px 0 0;color:var(--strong);font-size:clamp(1.8rem,4vw,2.6rem);letter-spacing:-.035em;line-height:1.05;font-weight:650}}
.asof{{font:400 13px/1.5 var(--mono);color:var(--muted);text-align:right}}
.asof b{{color:var(--strong);font-weight:500}}
.summary{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden}}
.stat{{background:var(--card);padding:14px 16px;display:flex;flex-direction:column;gap:2px;position:relative}}
.stat .v{{font:600 28px/1.1 var(--body);color:var(--strong);font-variant-numeric:tabular-nums;letter-spacing:-.03em}}
.stat .k{{font:500 11px/1.4 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}}
.meter{{position:absolute;left:0;bottom:0;height:3px;width:var(--w)}}
.meter.ok{{background:var(--ok)}} .meter.info{{background:var(--info)}} .meter.danger{{background:var(--danger)}} .meter.neutral{{background:var(--line-strong)}}
@media (max-width:620px){{.summary{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
.side{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;align-items:start}}
@media (max-width:900px){{.side{{grid-template-columns:1fr}}}}
.box{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;min-width:0}}
.box.you{{border-color:var(--accent)}}
.box h3{{margin:0 0 8px;font:500 11px/1.4 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}}
.box.you h3{{color:var(--accent)}}
.mini{{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}}
.mini li{{display:flex;justify-content:space-between;gap:10px;font-size:14px;min-width:0}}
.mini a{{color:var(--text);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.mini a:hover{{color:var(--strong);text-decoration:underline}}
.mini span{{font:12px var(--mono);color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}}
.empty{{margin:0;font-size:14px;color:var(--muted)}}
.tracks{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:start}}
@media (max-width:1100px){{.tracks{{grid-template-columns:1fr}}}}
.track{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;gap:12px;min-width:0}}
.th{{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}}
.th h2{{margin:0;color:var(--strong);font-size:18px;letter-spacing:-.02em;font-weight:650}}
.th p{{margin:2px 0 0;font-size:13px;color:var(--muted)}}
.pct{{text-align:right;font:13px var(--mono);color:var(--muted);white-space:nowrap}}
.pct b{{font:600 20px var(--body);color:var(--strong)}}
.pct span{{display:block;font-size:12px}}
.bar{{display:flex;gap:3px}}
.seg{{flex:1;height:8px;border-radius:2px;background:var(--line-strong)}}
.seg.s-done{{background:var(--ok)}} .seg.s-in-progress{{background:var(--info)}} .seg.s-blocked{{background:var(--danger)}}
.steps{{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;border-top:1px solid var(--line)}}
.step{{display:grid;grid-template-columns:28px minmax(0,1fr);gap:4px 10px;padding:10px 0;border-bottom:1px solid var(--line)}}
.step .n{{font:500 13px/1.6 var(--mono);color:var(--muted);font-variant-numeric:tabular-nums}}
.step.s-in-progress .n{{color:var(--info)}} .step.s-blocked .n{{color:var(--danger)}} .step.s-done .n{{color:var(--ok)}}
.step .t{{color:var(--strong);font-weight:600;text-decoration:none}}
.step .t:hover{{text-decoration:underline}}
.step.s-done .t{{color:var(--muted);text-decoration:line-through;text-decoration-thickness:1px}}
.gate{{display:block;font-size:13px;color:var(--muted);margin-top:2px}}
.step.s-done .gate{{display:none}}
.st{{grid-column:2;display:flex;flex-wrap:wrap;gap:6px;align-items:center}}
.upd{{font:12px var(--mono);color:var(--muted)}}
.chip{{display:inline-block;font:500 10.5px/1.7 var(--mono);letter-spacing:.06em;text-transform:uppercase;padding:0 8px;border-radius:999px;white-space:nowrap}}
.chip.ok{{background:var(--ok-soft);color:var(--ok)}} .chip.info{{background:var(--info-soft);color:var(--info)}}
.chip.danger{{background:var(--danger-soft);color:var(--danger)}} .chip.neutral{{background:var(--neutral-soft);color:var(--neutral)}}
.chip.warn{{background:var(--warn-soft);color:var(--warn)}} .chip.you{{background:var(--accent-soft);color:var(--accent)}}
.next{{display:block;font-size:13.5px;color:var(--text);margin-top:6px}}
.next b{{color:var(--strong);font-weight:600}}
.next.you{{color:var(--strong)}} .next.you b{{color:var(--accent)}}
.next.later{{color:var(--muted);font-size:13px}}
.act{{margin-left:auto;display:inline-flex;align-items:center;gap:8px}}
.web{{font:12px var(--mono);color:var(--muted);text-decoration:none}}
.web:hover{{color:var(--link);text-decoration:underline}}
.go{{cursor:pointer;display:inline-flex;align-items:center;gap:4px;font:600 12.5px/1 var(--body);padding:7px 11px;border-radius:8px;border:1px solid var(--line-strong);background:var(--raised);color:var(--strong);text-decoration:none;white-space:nowrap}}
.go:hover{{border-color:var(--accent);color:var(--strong)}}
.go.you{{background:var(--accent);border-color:var(--accent);color:#fff}}
.go.you:hover{{filter:brightness(1.08);color:#fff}}
.mini .go{{padding:5px 9px;font-size:12px}}
.how{{font-size:13.5px;color:var(--muted);margin:0}}
.copied{{position:fixed;left:50%;bottom:calc(20px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);background:var(--strong);color:var(--ground);font:600 13px var(--body);padding:10px 16px;border-radius:10px;z-index:10;max-width:calc(100% - 32px)}}
.fallback{{position:fixed;inset:auto 16px calc(16px + env(safe-area-inset-bottom,0px)) 16px;max-width:720px;margin:0 auto;background:var(--card);border:1px solid var(--accent);border-radius:12px;padding:14px;z-index:11;display:flex;flex-direction:column;gap:8px}}
.fallback[hidden]{{display:none}}
.fallback p{{margin:0;font-size:14px;color:var(--strong)}}
.fallback textarea{{width:100%;font:12.5px/1.5 var(--mono);background:var(--raised);color:var(--text);border:1px solid var(--line-strong);border-radius:8px;padding:8px;resize:vertical}}
.fallback .go{{align-self:flex-end}}
footer{{font-size:13px;color:var(--muted);border-top:1px solid var(--line);padding-top:14px}}
</style>
<div class="shell">
<header>
  <div><span class="eyebrow">Arc Forge · build-out</span><h1>Platform Build</h1></div>
  <div class="asof">Snapshot of <b>{repo}</b> issues<br>{stamp}</div>
</header>
<div class="summary" aria-label="All steps by state">{stat}</div>
<p class="how"><b>How to act:</b> each open step says what happens next and who does it. <b>Do my part</b> and <b>Start session</b> copy a ready prompt with the step's issue, gate, design links and rules. Paste it into a new Claude Code session (desktop app or terminal) and send. <b>web ↗</b> opens claude.ai/code in a browser with the prompt filled in.</p>
<div class="copied" id="copied" role="status" aria-live="polite" hidden></div>
<div class="fallback" id="fallback" hidden><p>Copy this prompt into a new Claude Code session:</p><textarea id="fbtext" rows="9" readonly></textarea><button type="button" class="go" id="fbclose">Close</button></div>
<div class="side">
  <div class="box you"><h3>Needs you</h3>{needs}</div>
  <div class="box"><h3>Break-glass and drift</h3>{alerts}</div>
  <div class="box"><h3>Recent deploys</h3>{deploys}</div>
</div>
<div class="tracks">{tracks}</div>
<footer>Each step is an issue in <a href="https://github.com/{repo}/issues">{repo}</a>. State comes from the issue: closed is done, and the <code>in-progress</code> and <code>blocked</code> labels set the rest. Agents refresh this page with <code>scripts/status-board.py</code> after they change a step.</footer>
</div>
<script>
(function(){{
  var toast=document.getElementById("copied"), fb=document.getElementById("fallback"), fbt=document.getElementById("fbtext"), timer=null;
  function show(msg){{toast.textContent=msg;toast.hidden=false;clearTimeout(timer);timer=setTimeout(function(){{toast.hidden=true;}},3500);}}
  function fallback(text){{fbt.value=text;fb.hidden=false;fbt.focus();fbt.select();}}
  document.getElementById("fbclose").addEventListener("click",function(){{fb.hidden=true;}});
  document.addEventListener("click",function(e){{
    var b=e.target.closest("button[data-prompt]"); if(!b) return;
    var text=b.getAttribute("data-prompt");
    try{{
      navigator.clipboard.writeText(text).then(function(){{show("Prompt copied. Paste it into a new Claude Code session.");}},function(){{fallback(text);}});
    }}catch(err){{fallback(text);}}
  }});
}})();
</script>
"""


def main() -> None:
    page = render(issues(), dt.datetime.now(dt.timezone.utc))
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as fh:
            fh.write(page)
    else:
        sys.stdout.write(page)


if __name__ == "__main__":
    main()
