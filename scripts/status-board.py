#!/usr/bin/env python3
"""Render the build-out status board from this repo's issues.

GitHub issues are the source of truth. This script reads them with `gh`
and writes one self-contained HTML page (stdout, or the path given as the
first argument). An agent publishes that page to the status board URL in
README.md with its Artifact tool.

Each step shows a short why line, its dependencies and its open decisions
inbox cards. It opens in place to show the goal, the gate, who moves next,
the latest update, related pull requests and deploy records, and the design
links. With `--inbox <dir>` (an ArtifactData export of the manager crew
decisions inbox: `<dir>/items/<id>.json`), the Platform manager's open cards
show on their steps and in the Needs you box. Every value from an issue or a
card is escaped, only http and https links get an href, and anything shaped
like a credential is replaced with `[redacted]`. Each card, each open step and
the board header have a Copy context button: it copies a short plain-text brief
to paste to Claude to start a thread.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import pathlib
import re
import subprocess
import sys
import urllib.parse

REPO = "arcforgelabs/platform"
BOARD = "https://claude.ai/artifact/Ga4Uv5TaerEHsNmi2JsCLE"
INBOX = "https://claude.ai/artifact/R5vZZ9uGeg3uLNEnYHEVxM"
MANAGER = "Platform manager"
TRACKS = [
    ("Security rollout", "Operator agent environment, workstation cleanup, rotation, lock-down, enrolment drill."),
    ("GitOps framework", "This repo, the gateway runner, OpenTofu stacks, Flux, Ansible, drift jobs."),
    ("Secrets", "OpenBao on its own host, Secret drop, every secret moved in once, Bitwarden SM retired."),
]
TRACK_WORDS = {"Security": "Security rollout", "GitOps": "GitOps framework", "Secrets": "Secrets"}
STATES = [  # (key, word, chip class) in display priority
    ("done", "Done", "ok"),
    ("blocked", "Blocked", "danger"),
    ("in-progress", "In progress", "info"),
    ("todo", "Not started", "neutral"),
]
ACDT = dt.timezone(dt.timedelta(hours=10, minutes=30))
SECRET = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{20,}|[sr]k_live_[A-Za-z0-9]{10,}"
    r"|whsec_[A-Za-z0-9]{10,}|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AGE-SECRET-KEY-1[0-9A-Z]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


# ---------- Reading ----------

def gh(args: list[str]) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def issues() -> list[dict]:
    return json.loads(gh(["issue", "list", "-R", REPO, "--state", "all", "--limit", "500", "--json",
                          "number,title,state,labels,milestone,updatedAt,closedAt,url,body,comments"]))


def pulls() -> dict[int, dict]:
    try:
        out = gh(["pr", "list", "-R", REPO, "--state", "all", "--limit", "500", "--json", "number,title,state,url"])
    except subprocess.CalledProcessError:
        return {}
    return {p["number"]: p for p in json.loads(out)}


def native_blockers() -> dict[int, set[int]]:
    """GitHub's own issue dependencies (the 'Blocked by' relationship), if the API has them."""
    owner, name = REPO.split("/")
    q = ("query($o:String!,$n:String!){repository(owner:$o,name:$n){issues(first:100,states:[OPEN,CLOSED]){"
         "nodes{number blockedBy(first:30){nodes{number repository{nameWithOwner}}}}}}}")
    try:
        data = json.loads(gh(["api", "graphql", "-f", f"query={q}", "-F", f"o={owner}", "-F", f"n={name}"]))
        nodes = data["data"]["repository"]["issues"]["nodes"]
    except (subprocess.CalledProcessError, KeyError, TypeError, json.JSONDecodeError):
        return {}
    out: dict[int, set[int]] = {}
    for n in nodes:
        for b in (n.get("blockedBy") or {}).get("nodes") or []:
            if (b.get("repository") or {}).get("nameWithOwner") == REPO:
                out.setdefault(n["number"], set()).add(b["number"])
    return out


def inbox_cards(folder: str | None) -> list[dict] | None:
    """Open Platform manager cards from an ArtifactData export, or None without --inbox."""
    if not folder:
        return None
    root = pathlib.Path(folder)
    items = root / "items" if (root / "items").is_dir() else root
    cards = []
    for f in sorted(items.glob("*.json")):
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(c, dict) or c.get("manager") != MANAGER or c.get("status") == "done":
            continue
        c["id"] = str(c.get("id") or f.stem)
        cards.append(c)
    return sorted(cards, key=lambda c: (c.get("order") if isinstance(c.get("order"), (int, float)) else 999, str(c.get("title", ""))))


# ---------- Text helpers ----------

def redact(s) -> str:
    return SECRET.sub("[redacted]", str(s or ""))


def esc(s) -> str:
    return html.escape(redact(s), quote=True)


def safe_href(u) -> str | None:
    u = str(u or "").strip()
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return None
    return u if p.scheme in ("http", "https") and p.netloc else None


def link(href, text, cls: str = "", new_tab: bool = True, title: str = "") -> str:
    h = safe_href(href) if not str(href).startswith("#") else str(href)
    c = f' class="{cls}"' if cls else ""
    t = f' title="{esc(title)}"' if title else ""
    if not h:
        return f"<span{c}{t}>{esc(text)}</span>"
    tgt = ' target="_blank" rel="noopener"' if new_tab and not h.startswith("#") else ""
    return f'<a{c} href="{esc(h)}"{tgt}{t}>{esc(text)}</a>'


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
    t = m.group(1).strip() if m else ""
    return "" if re.fullmatch(r"[_*]*(nothing|none|n/a)\.?[_*]*", t, flags=re.I) else t


def inline(md: str) -> str:
    t = html.escape(redact(md), quote=True)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    return t


def blocks(md: str) -> str:
    """Paragraphs and simple bullet lists, each line through inline()."""
    out = []
    for para in re.split(r"\n\s*\n", (md or "").strip()):
        lines = [x.strip() for x in para.splitlines() if x.strip()]
        if not lines:
            continue
        if all(re.match(r"^[-*] |^\d+\. ", x) for x in lines):
            out.append("<ul>" + "".join("<li>" + inline(re.sub(r"^([-*]|\d+\.) ", "", x)) + "</li>" for x in lines) + "</ul>")
        else:
            out.append(f"<p>{inline(' '.join(lines))}</p>")
    return "".join(out)


def plain(md: str) -> str:
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", md or "")
    return redact(re.sub(r"\s+", " ", t.replace("`", "")).strip())


def readable(md: str) -> str:
    """Comment or paragraph text as one plain line: no headings, emphasis, code marks or link targets."""
    lines = [x for x in (md or "").splitlines()
             if x.strip() and not re.match(r"\s*(#{1,6}\s|>|\||```)", x)]
    t = " ".join(re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", x) for x in lines)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*`]+|(?<!\w)_+|_+(?!\w)", "", t)
    return redact(re.sub(r"\s+", " ", t).strip())


def first_sentences(text: str, limit: int = 240) -> str:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9#(])", text)
    out = parts[0] if parts else ""
    if len(parts) > 1 and len(out) < 120 and len(out) + 1 + len(parts[1]) <= limit:
        out += " " + parts[1]
    return out if len(out) <= limit else out[: limit - 1].rsplit(" ", 1)[0] + "…"


def links_in(md: str) -> list[tuple[str, str]]:
    return [(t, u) for t, u in re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", md or "")]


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
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ACDT).strftime("%-d %b %H:%M")


# ---------- References and dependencies ----------

REF_RUN = re.compile(r"#\d+\b(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+)#\d+\b)*")
OTHER_REPO = r"(?:[\w.]+-[\w.-]+|[\w.-]+/[\w.-]+|business|infrastructure|openclaw|enterprise|upstream)"


def local_refs(text: str) -> list[int]:
    """`#N` references to this repo, and links to its issues and pull requests.

    Skips a run of references that names another repo: `owner/repo#N`, `other-repo #N and #M`,
    `infrastructure #N, #M` or `#N, #M (infrastructure)`.
    """
    text = text or ""
    out = []
    for m in REF_RUN.finditer(text):
        before, after = text[: m.start()], text[m.end():]
        if re.search(r"[\w/]$", before) or re.search(rf"\b{OTHER_REPO} \(?$", before, flags=re.I) \
                or re.match(rf"\s*\({OTHER_REPO}\)", after, flags=re.I):
            continue
        out += [int(x) for x in re.findall(r"#(\d+)", m.group(0))]
    for m in re.finditer(rf"https://github\.com/{re.escape(REPO)}/(?:issues|pull)/(\d+)\b", text):
        out.append(int(m.group(1)))
    return out


DEP_WORDS = r"blocked by|depends on|depending on|after|waits? (?:for|on)|waiting (?:for|on)"


def written_deps(text: str, steps_by_name: dict[str, int]) -> tuple[set[int], set[int]]:
    """(waits on, blocks) issue numbers written in prose or in a 'Depends on' / 'Blocked by' / 'Blocks' section."""
    waits: set[int] = set()
    blocks_: set[int] = set()
    for name in ("Depends on", "Blocked by", "Waits for", "After"):
        waits |= set(local_refs(section(text, name)))
    blocks_ |= set(local_refs(section(text, "Blocks")))
    for sentence in re.split(r"(?<=[.;:])\s+|\n", text or ""):
        for m in re.finditer(rf"\b({DEP_WORDS}|blocks)\b(.{{0,60}})", sentence, flags=re.I):
            target = waits if m.group(1).lower() != "blocks" else blocks_
            tail = m.group(2)
            nxt = re.search(rf"\b({DEP_WORDS}|blocks)\b", tail, flags=re.I)
            tail = tail[: nxt.start()] if nxt else tail
            hit = re.match(r"\s*[^#]{0,45}?(?<![\w/-])\(?#(\d+)\b", tail)
            if hit and int(hit.group(1)) in local_refs(sentence):
                target.add(int(hit.group(1)))
                continue
            named = re.match(r"\s*(?:step\s+)?(Security|GitOps|Secrets)\s+(\d+)\b", tail)
            if named:
                n = steps_by_name.get(f"{named.group(1)} {named.group(2)}")
                if n:
                    target.add(n)
    return waits, blocks_


# ---------- Rendering ----------

def short_name(i: dict) -> str:
    n, _ = step_no(i["title"])
    word = i["title"].split(" ", 1)[0]
    return f"{word} {n}" if n != 999 else f"#{i['number']}"


def prompt(i: dict) -> str:
    body = i.get("body", "")
    gate = plain(section(body, "Gate"))
    design = plain(section(body, "Links"))
    return (
        f"Work on step \"{i['title']}\" in {REPO}.\n"
        f"Issue: {i['url']}\nGate: {gate}\nDesign: {design}\n\n"
        f"First read VISION.md, README.md and docs/tracking.md in {REPO}, then the issue and all its comments. "
        "Label the issue in-progress, comment when something real changes, and close it only when the gate passes, with the evidence. "
        "Never put a secret value in an issue, PR, commit or log; privileged provider writes run from prod-forge-gateway only. "
        f"After each change to the step, refresh the Platform Build board ({BOARD}): run scripts/status-board.py and publish the page to that URL."
    )


def waits_on_samuel(c: dict) -> bool:
    if re.match(r"^\s*you\s*:", str(c.get("next") or ""), flags=re.I):
        return True
    return bool(c.get("choices")) and not c.get("answer") and not c.get("blocked")


def short_choice(c: dict, n: int) -> str:
    labs = c.get("labels") or []
    if n < len(labs) and labs[n]:
        return str(labs[n])
    head = re.split(r"[,:;(]| — | - ", str((c.get("choices") or [""])[n]))[0].strip()
    words = head.split()
    return " ".join(words[:5]) + "…" if len(words) > 5 else head


def card_context(c: dict, step: dict | None = None) -> str:
    """Plain-text brief of one inbox card, for the Copy context button."""
    href = f"{INBOX}#{urllib.parse.quote(c['id'], safe='')}"
    kind = "Do yourself" if c.get("kind") == "do" else "Decide"
    lines = [f"{kind}: {c.get('title')}", f"Card: {c['id']} in the decisions inbox ({href})"]
    if step:
        lines.append(f"Step: {step['title']} ({step['url']})")
    if c.get("why"):
        lines.append(f"Why: {c['why']}")
    choices = [str(x) for x in (c.get("choices") or [])]
    if choices:
        lines.append("Choices: " + "; ".join(ch + (" (recommended)" if n == 0 and len(choices) > 1 else "") for n, ch in enumerate(choices)))
    if c.get("answer"):
        lines.append(f"Answer: {c['answer']}")
    if c.get("blocked"):
        lines.append("Blocked: " + (c["blocked"] if isinstance(c["blocked"], str) else "waits on something outside the crew"))
    if c.get("working"):
        lines.append(f"Now: {c['working']}")
    if c.get("next"):
        lines.append(f"Next: {c['next']}")
    for key, word in (("context", "Context page"), ("link", "Action page")):
        if safe_href(c.get(key)):
            lines.append(f"{word}: {c[key]}")
    lines.append(f"Board: {BOARD}")
    lines.append("Start a thread in the Platform project to move this card. Read the card and its step first.")
    return redact("\n".join(str(x) for x in lines))


def copy_button(text: str, label: str = "Copy context") -> str:
    return (f'<button type="button" class="go cc" data-copy="{esc(text)}" '
            'data-msg="Context copied. Paste it to Claude to start a thread." '
            f'title="Copies a short plain-text brief to paste to Claude">{esc(label)}</button>')


def card_html(c: dict, step: dict | None = None, tag: bool = True) -> str:
    href = f"{INBOX}#{urllib.parse.quote(c['id'], safe='')}"
    kind = "Do yourself" if c.get("kind") == "do" else "Decide"
    parts = [f'<div class="qh"><span class="qk">{kind}</span>'
             + (f'{link("#step-" + str(step["number"]), short_name(step), "qs", False, "Go to this step on the page")}' if step and tag else "")
             + "</div>",
             f'<a class="qt" href="{esc(href)}" target="_blank" rel="noopener" title="Open this card in the decisions inbox">{esc(c.get("title"))}</a>']
    if c.get("why"):
        parts.append(f'<p class="qw">{esc(c["why"])}</p>')
    choices = [str(x) for x in (c.get("choices") or [])]
    if choices:
        answer = str(c.get("answer") or "")
        answered = answer in choices
        pills = []
        for n, ch in enumerate(choices):
            if answered and ch != answer:
                continue
            rec = n == 0 and len(choices) > 1
            cls = "chosen" if answered else ("rec" if rec else "")
            tip = ch + (" (recommended)" if rec else "") + (" (your answer)" if answered else "")
            extra = '<span class="sr">, your answer</span>' if answered else ('<span class="sr">, recommended</span>' if rec else "")
            pills.append(f'<a class="{cls}" href="{esc(href)}" target="_blank" rel="noopener" title="{esc(tip)}">{esc(short_choice(c, n))}{extra}</a>')
        parts.append(f'<div class="answers">{"".join(pills)}</div>')
    if c.get("blocked"):
        why = c["blocked"] if isinstance(c["blocked"], str) else "waits on something outside the crew"
        parts.append(f'<p class="blocked">Blocked: {esc(why)}</p>')
    if c.get("working"):
        parts.append(f'<p class="now">Now: {esc(c["working"])}</p>')
    if c.get("kind") == "do" and c.get("command"):
        parts.append(f'<div class="cmd"><pre><code>{esc(c["command"])}</code></pre>'
                     f'<button type="button" class="go" data-copy="{esc(c["command"])}" data-msg="Command copied.">Copy</button></div>')
    more = [copy_button(card_context(c, step))]
    if safe_href(c.get("context")):
        more.append(link(c["context"], "Why this matters ↗", "ctx"))
    if safe_href(c.get("link")):
        more.append(link(c["link"], "Open page ↗", "ctx"))
    parts.append(f'<div class="qlinks">{"".join(more)}</div>')
    return f'<li class="qc" data-card="{esc(c["id"])}">{"".join(parts)}</li>'


def untag(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def ref_list(nums: list[int], items: dict[int, dict], prs: dict[int, dict], external: list[tuple[str, str]]) -> tuple[str, str]:
    pr_rows, dep_rows = [], []
    for n in sorted(set(nums), reverse=True):
        if n in prs:
            p = prs[n]
            pr_rows.append(f'<li>{link(p["url"], "#%d %s" % (n, p["title"]))} <span class="muted">{esc(p["state"].lower())}</span></li>')
        elif n in items and "deploy" in labels(items[n]):
            d = items[n]
            dep_rows.append(f'<li>{link(d["url"], "#%d %s" % (n, d["title"]))} <span class="muted">{"verified" if d["state"] == "CLOSED" else "open"}</span></li>')
    for name, url in external:
        pr_rows.append(f"<li>{link(url, name)}</li>")

    def cap(rows: list[str]) -> str:
        if not rows:
            return ""
        extra = f'<li class="muted">and {len(rows) - 10} more on the issue</li>' if len(rows) > 10 else ""
        return '<ul class="refs">' + "".join(rows[:10]) + extra + "</ul>"

    return cap(pr_rows), cap(dep_rows)


def render(items: list[dict], now: dt.datetime, prs: dict[int, dict] | None = None,
           native: dict[int, set[int]] | None = None, cards: list[dict] | None = None) -> str:
    prs = prs or {}
    native = native or {}
    by_no = {i["number"]: i for i in items}
    steps = [i for i in items if "step" in labels(i)]
    step_nos = {i["number"] for i in steps}
    steps_by_name = {short_name(i): i["number"] for i in steps}
    deploys = sorted((i for i in items if "deploy" in labels(i)), key=lambda i: i["updatedAt"], reverse=True)[:8]
    alerts = [i for i in items if i["state"] == "OPEN" and labels(i) & {"break-glass", "drift"}]

    # Dependencies: written in the body, GitHub's own Blocked by links, and for a step with
    # the `blocked` label, the issues its comments say block it.
    waits: dict[int, set[int]] = {i["number"]: set() for i in steps}
    for i in steps:
        w, b = written_deps(i.get("body") or "", steps_by_name)
        w |= native.get(i["number"], set())
        if "blocked" in labels(i):
            for c in i.get("comments") or []:
                if re.search(r"\bblock", c.get("body") or "", flags=re.I):
                    w |= set(written_deps(c.get("body") or "", steps_by_name)[0])
        for n in w:
            if n in step_nos and n != i["number"]:
                waits[i["number"]].add(n)
        for n in b:
            if n in step_nos and n != i["number"]:
                waits[n].add(i["number"])
    blocks_map: dict[int, set[int]] = {n: set() for n in waits}
    for n, ws in waits.items():
        for w in ws:
            blocks_map[w].add(n)

    # Inbox cards by step number (card id plat-<issue>-...).
    by_step: dict[int, list[dict]] = {}
    for c in cards or []:
        m = re.match(r"^plat-(\d+)-", c["id"])
        if m and int(m.group(1)) in step_nos:
            by_step.setdefault(int(m.group(1)), []).append(c)

    first: dict[str, int] = {}
    for name, _ in TRACKS:
        open_steps = sorted((i for i in steps if i["state"] == "OPEN" and (i.get("milestone") or {}).get("title") == name), key=lambda i: step_no(i["title"])[0])
        if open_steps:
            first[name] = open_steps[0]["number"]
    nxt = set(first.values())
    counts = {k: sum(1 for i in steps if state(i) == k) for k, _, _ in STATES}
    total = len(steps) or 1
    fcount = {"all": len(steps), "you": 0, "blocked": 0, "progress": 0}
    board_lines: dict[str, list[str]] = {name: [] for name, _ in TRACKS}

    def step_ref(n: int) -> str:
        return link(f"#step-{n}", short_name(by_no[n]), "", False, by_no[n]["title"])

    tracks_html = []
    for name, desc in TRACKS:
        ts = sorted((i for i in steps if (i.get("milestone") or {}).get("title") == name), key=lambda i: step_no(i["title"])[0])
        done = sum(1 for i in ts if state(i) == "done")
        pct = round(100 * done / len(ts)) if ts else 0
        first_open = first.get(name)
        rows = []
        for i in ts:
            n, label = step_no(i["title"])
            s = state(i)
            ls = labels(i)
            body = i.get("body") or ""
            live = s in ("in-progress", "blocked") or i["number"] == first_open
            mine = "needs-samuel" in ls and s != "done" and live
            open_cards = by_step.get(i["number"], []) if s != "done" else []
            open_waits = sorted((w for w in waits[i["number"]] if by_no[w]["state"] == "OPEN"), key=lambda w: step_no(by_no[w]["title"])[0])
            open_blocks = sorted((b for b in blocks_map[i["number"]] if by_no[b]["state"] == "OPEN"), key=lambda b: step_no(by_no[b]["title"])[0])

            flags = ""
            if "needs-samuel" in ls and s != "done":
                flags += '<span class="chip you">Needs you</span>' if live else '<span class="chip neutral">Your part later</span>'
            if "supplier-gate" in ls and s != "done":
                flags += '<span class="chip warn">Supplier gate</span>'

            ftags = []
            if s != "done" and (mine or any(waits_on_samuel(c) for c in open_cards)):
                ftags.append("you")
            if s != "done" and (s == "blocked" or open_waits or any(c.get("blocked") for c in open_cards)):
                ftags.append("blocked")
            if s == "in-progress":
                ftags.append("progress")
            for t in ftags:
                fcount[t] += 1

            # Collapsed view: why, why this matters, blocked by, blocks, open cards.
            what = section(body, "What")
            design = links_in(section(body, "Links"))
            top = []
            if what and s != "done":
                top.append(f'<p class="why1">{esc(first_sentences(readable(what.split(chr(10) + chr(10))[0]), 220))}</p>')
            if design and s != "done":
                top.append(link(design[0][1], "Why this matters ↗", "ctx", title=design[0][0]))
            if open_waits and s != "done":
                top.append('<p class="deps">Blocked by: ' + ", ".join(step_ref(w) for w in open_waits) + "</p>")
            if open_blocks and s != "done":
                top.append('<p class="blocks">Blocks: ' + ", ".join(step_ref(b) for b in open_blocks) + "</p>")
            if open_cards:
                top.append('<ul class="cards">' + "".join(card_html(c, i, False) for c in open_cards) + "</ul>")

            # Who moves next.
            if s == "done":
                nxt_line = f'<p class="next">Done {esc(when(i.get("closedAt")))}. The evidence is in the issue.</p>'
            elif mine:
                nxt_line = f'<p class="next you"><b>You:</b> {inline(section(body, "Needs Samuel")) or "see the cards above."}</p>'
            elif s == "blocked":
                nxt_line = '<p class="next"><b>Unblock:</b> the first comment on the issue says what blocks it.</p>'
            elif s == "in-progress":
                nxt_line = '<p class="next"><b>Agent:</b> continue from the latest comment on the issue.</p>'
            elif i["number"] == first_open:
                nxt_line = '<p class="next"><b>Agent:</b> start this step.</p>'
            else:
                later = section(body, "Needs Samuel") if "needs-samuel" in ls else ""
                later = f" Your part when it starts: {inline(later)}" if later else ""
                behind = f"step {step_no(by_no[first_open]['title'])[0]}" if first_open else "the open steps"
                nxt_line = f'<p class="next later">Queued behind {behind} in this track. It can start early if nothing above says it is blocked.{later}</p>'

            facts = []
            if what:
                facts.append(f'<div class="fact"><h4>Goal</h4>{blocks(what)}</div>')
            gate = section(body, "Gate")
            if gate:
                facts.append(f'<div class="fact"><h4>Gate</h4><p>{inline(gate)}</p></div>')
            facts.append(f'<div class="fact"><h4>Next</h4>{nxt_line}</div>')
            comments = [c for c in i.get("comments") or [] if not c.get("isMinimized")]
            if comments:
                last = comments[-1]
                text = first_sentences(readable(last.get("body") or ""))
                if text:
                    facts.append(f'<div class="fact"><h4>Latest update · {esc(when(last.get("createdAt")))}</h4>'
                                 f'<p>{esc(text)} {link(last.get("url"), "Read ↗", "ctx")}</p></div>')
            text_all = body + "\n" + "\n".join(c.get("body") or "" for c in comments)
            external = []
            for m in re.finditer(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)\b", text_all):
                if m.group(1) != REPO and (f"{m.group(1)}#{m.group(2)}", m.group(0)) not in external:
                    external.append((f"{m.group(1)}#{m.group(2)}", m.group(0)))
            pr_html, dep_html = ref_list(local_refs(text_all), by_no, prs, external)
            if pr_html:
                facts.append(f'<div class="fact"><h4>Pull requests</h4>{pr_html}</div>')
            if dep_html:
                facts.append(f'<div class="fact"><h4>Deploy records</h4>{dep_html}</div>')
            all_waits = sorted(waits[i["number"]], key=lambda w: step_no(by_no[w]["title"])[0])
            if all_waits:
                facts.append('<div class="fact"><h4>Waits on</h4><p>' + ", ".join(
                    step_ref(w) + (" (done)" if by_no[w]["state"] == "CLOSED" else "") for w in all_waits) + "</p></div>")
            if design:
                facts.append('<div class="fact"><h4>Design and context</h4><p>' + " · ".join(link(u, t) for t, u in design) + "</p></div>")
            word = next(w for k, w, _ in STATES if k == s)
            ctx = [f"Step: {i['title']} ({name})", f"State: {word}", f"Issue: {i['url']}"]
            if what:
                ctx.append("Why: " + first_sentences(readable(what), 300))
            if gate:
                ctx.append("Gate: " + plain(gate))
            ctx.append("Next: " + untag(nxt_line))
            if open_waits:
                ctx.append("Blocked by: " + ", ".join(f"{by_no[w]['title']} ({by_no[w]['url']})" for w in open_waits))
            if open_blocks:
                ctx.append("Blocks: " + ", ".join(by_no[b]["title"] for b in open_blocks))
            if comments and text:
                ctx.append(f"Latest update ({when(last.get('createdAt'))}): {text} {last.get('url') or ''}".rstrip())
            for c in open_cards:
                ctx.append(f"Open card: {c.get('title')} ({INBOX}#{urllib.parse.quote(c['id'], safe='')})")
            if design:
                ctx.append("Design: " + "; ".join(f"{t} ({u})" for t, u in design))
            ctx.append(f"Board: {BOARD}")
            ctx.append("Start a thread in the Platform project to work on this step. Read the issue and all its comments first.")
            step_ctx = redact("\n".join(ctx))
            if s != "done":
                board_lines[name].append(f"- {short_name(i)} {label}: {word}"
                                         + (", needs Samuel" if "you" in ftags else "")
                                         + (", blocked by " + ", ".join(short_name(by_no[w]) for w in open_waits) if open_waits else "")
                                         + f" ({i['url']})")

            if s != "done" and not mine:
                facts.append(f'<div class="fact"><button type="button" class="go" data-copy="{esc(prompt(i))}" '
                             'data-msg="Prompt copied. Paste it into a new Claude Code session." '
                             'title="Copies a ready prompt for a new Claude Code session">Start session</button></div>')

            rows.append(
                f'<li class="step s-{s}" id="step-{i["number"]}" data-f="{" ".join(ftags)}">'
                f'<span class="n">{n if n != 999 else "·"}</span>'
                f'<div class="what">{link(i["url"], label, "t", title="Open issue #%d on GitHub" % i["number"])}{"".join(top)}</div>'
                f'<div class="st">{chip(s)}{flags}<span class="upd">#{i["number"]} · {when(i["updatedAt"])}</span>{copy_button(step_ctx) if s != "done" else ""}</div>'
                f'<details class="more"><summary>Details</summary><div class="facts">{"".join(facts)}</div></details></li>'
            )
        segs = "".join(f'<i class="seg s-{state(i)}" title="{esc(i["title"])}"></i>' for i in ts)
        tracks_html.append(
            f'<section class="track"><div class="th"><div><h2>{esc(name)}</h2><p>{esc(desc)}</p></div>'
            f'<div class="pct"><b>{done}</b>/{len(ts)} done<span>{pct}%</span></div></div>'
            f'<div class="bar" aria-hidden="true">{segs}</div><ol class="steps">{"".join(rows)}</ol>'
            f'<p class="none" hidden>No step in this track matches the filter.</p></section>'
        )

    def mini(lst: list[dict], empty: str) -> str:
        if not lst:
            return f'<p class="empty">{empty}</p>'
        return '<ul class="mini">' + "".join(
            f'<li>{link(i["url"], "#%d %s" % (i["number"], i["title"]))}<span>{when(i["updatedAt"])}</span></li>' for i in lst
        ) + "</ul>"

    # Needs you: every open Platform manager card that waits on Samuel. Without --inbox,
    # the steps waiting on Samuel that are live now (started, or next in their track).
    if cards is not None:
        mine_cards = [c for c in cards if waits_on_samuel(c)]
        if mine_cards:
            def step_of(c: dict) -> dict | None:
                m = re.match(r"^plat-(\d+)-", c["id"])
                return by_no.get(int(m.group(1))) if m and int(m.group(1)) in step_nos else None
            needs = ('<ul class="cards grid">' + "".join(card_html(c, step_of(c)) for c in mine_cards) + "</ul>")
        else:
            needs = '<p class="empty">Nothing in the decisions inbox waits on you.</p>'
        needs_n = len(mine_cards)
    else:
        lst = [i for i in steps if i["state"] == "OPEN" and "needs-samuel" in labels(i)
               and (state(i) in ("in-progress", "blocked") or i["number"] in nxt)]
        needs = mini(lst, "Nothing is waiting on you.")
        needs_n = len(lst)

    stat = "".join(
        f'<div class="stat"><span class="v">{counts[k]}</span><span class="k">{word}</span><i class="meter {cls}" style="--w:{100*counts[k]/total:.0f}%"></i></div>'
        for k, word, cls in STATES
    )
    filters = "".join(
        f'<button type="button" data-filter="{k}" aria-pressed="{"true" if k == "all" else "false"}">{word}<span class="c">{fcount[k]}</span></button>'
        for k, word in (("all", "All"), ("you", "Needs you"), ("blocked", "Blocked"), ("progress", "In progress"))
    )
    stamp = now.astimezone(ACDT).strftime("%-d %B %Y, %H:%M ACDT")
    brief = [f"Platform Build board, snapshot {stamp}: {BOARD}",
             "Steps: " + ", ".join(f"{counts[k]} {w.lower()}" for k, w, _ in STATES),
             f"Needs Samuel ({needs_n}), answer in the decisions inbox ({INBOX}):"]
    if cards is not None:
        brief += [f"- {c.get('title')} ({c['id']})" for c in cards if waits_on_samuel(c)] or ["- nothing"]
    else:
        brief += [f"- {i['title']} ({i['url']})" for i in lst] or ["- nothing"]
    for name, _ in TRACKS:
        brief.append(f"{name}, open steps:")
        brief += board_lines[name] or ["- none"]
    if alerts:
        brief.append("Open break-glass or drift: " + ", ".join(f"#{i['number']} {i['title']}" for i in alerts))
    brief.append(f"Repo: https://github.com/{REPO}. Read VISION.md, README.md and docs/tracking.md first.")
    brief.append("Start a thread in the Platform project. Tell me what to work on from this board.")
    board_copy = copy_button(redact("\n".join(brief)), "Copy board context")
    return TEMPLATE.format(
        stamp=stamp, repo=REPO, board_copy=board_copy, stat=stat, inbox=INBOX, needs_n=needs_n,
        needs=needs, filters=filters,
        alerts=mini(alerts, "No open break-glass or drift issue."),
        deploys=mini(deploys, "No deploy recorded yet. Every live change gets a Deploy record issue until the gateway runner exists."),
        tracks="".join(tracks_html),
    )


TEMPLATE = """<title>Platform Build</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
/* Arc Forge Design System tokens, dark first. Layout: summary strip, side boxes, filter row, then one column per track of numbered steps. */
:root{{
  --ground:#0d0d0f; --card:#111113; --raised:#141416; --hover:#1a1a1e;
  --text:#c6c6cb; --strong:#f5f5f7; --muted:#8a8a94; --line:#202026; --line-strong:#303038;
  --accent:#e5243b; --accent-soft:rgba(229,36,59,.12); --link:#ea5264; --on-accent:#fff;
  --ok:#22c55e; --ok-soft:rgba(34,197,94,.10); --warn:#f59e0b; --warn-soft:rgba(245,158,11,.10);
  --danger:#f87171; --danger-soft:rgba(248,113,113,.10); --info:#60a5fa; --info-soft:rgba(96,165,250,.12);
  --neutral:#8a8a94; --neutral-soft:rgba(184,189,196,.10);
  --body:"Geist",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  --mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  color-scheme:dark;
}}
@media (prefers-color-scheme: light){{:root:not([data-theme="dark"]){{
  --ground:#f2f2f5; --card:#ffffff; --raised:#f7f7f9; --hover:#eaeaef;
  --text:#3a3a42; --strong:#18181b; --muted:#68676f; --line:#e2e2e8; --line-strong:#ccccd4;
  --accent:#c41e30; --accent-soft:rgba(196,30,48,.08); --link:#981e2e;
  --ok:#166534; --ok-soft:rgba(22,101,52,.09); --warn:#92400e; --warn-soft:rgba(146,64,14,.09);
  --danger:#b91c1c; --danger-soft:rgba(185,28,28,.09); --info:#1d4ed8; --info-soft:rgba(29,78,216,.09);
  --neutral:#68676f; --neutral-soft:rgba(90,98,110,.09); color-scheme:light }}}}
:root[data-theme="light"]{{
  --ground:#f2f2f5; --card:#ffffff; --raised:#f7f7f9; --hover:#eaeaef;
  --text:#3a3a42; --strong:#18181b; --muted:#68676f; --line:#e2e2e8; --line-strong:#ccccd4;
  --accent:#c41e30; --accent-soft:rgba(196,30,48,.08); --link:#981e2e;
  --ok:#166534; --ok-soft:rgba(22,101,52,.09); --warn:#92400e; --warn-soft:rgba(146,64,14,.09);
  --danger:#b91c1c; --danger-soft:rgba(185,28,28,.09); --info:#1d4ed8; --info-soft:rgba(29,78,216,.09);
  --neutral:#68676f; --neutral-soft:rgba(90,98,110,.09); color-scheme:light }}
:root[data-theme="dark"]{{color-scheme:dark}}
*{{box-sizing:border-box}}
body{{background:var(--ground);color:var(--text);font:15px/1.55 var(--body);-webkit-font-smoothing:antialiased;padding-inline:16px;padding-block:0 56px;margin:0}}
@media (min-width:640px){{body{{padding-inline:24px}}}}
.shell{{max-width:1240px;margin:0 auto;display:flex;flex-direction:column;gap:22px}}
a{{color:var(--link);text-underline-offset:2px}}
:focus-visible{{outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}}
code{{font:12.5px var(--mono);padding:0 4px;border-radius:5px;background:var(--raised);border:1px solid var(--line);overflow-wrap:anywhere}}
.sr{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}}
.muted{{color:var(--muted);font:12px var(--mono)}}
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
.side{{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;align-items:start}}
@media (min-width:901px){{.side{{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:auto 1fr;grid-template-areas:"you you alerts" "you you deploys"}}
  .box.you{{grid-area:you}} .box.alerts{{grid-area:alerts}} .box.deploys{{grid-area:deploys}}}}
.box{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;min-width:0}}
.box.you{{border-color:var(--accent)}}
.box h3{{margin:0 0 8px;font:500 11px/1.4 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--muted);display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}}
.box.you h3{{color:var(--accent)}}
.box h3 a{{color:var(--muted);text-transform:none;letter-spacing:0}}
.mini{{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}}
.mini li{{display:flex;justify-content:space-between;gap:10px;font-size:14px;min-width:0}}
.mini a{{color:var(--text);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}}
.mini a:hover{{color:var(--strong);text-decoration:underline}}
.mini span{{font:12px var(--mono);color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}}
.empty{{margin:0;font-size:14px;color:var(--muted)}}
.filters{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
.filters button{{font:500 13.5px var(--body);min-height:38px;padding:7px 14px;border-radius:10px;border:1px solid var(--line-strong);background:var(--card);color:var(--strong);cursor:pointer}}
.filters button .c{{font:11px var(--mono);color:var(--muted);margin-left:7px}}
.filters button[aria-pressed="true"]{{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}}
.filters button[aria-pressed="true"] .c{{color:var(--on-accent)}}
.tracks{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:start}}
@media (max-width:1100px){{.tracks{{grid-template-columns:minmax(0,1fr)}}}}
.track{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;gap:12px;min-width:0}}
.track .none{{margin:0;font-size:13.5px;color:var(--muted)}}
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
.step{{display:grid;grid-template-columns:28px minmax(0,1fr);gap:4px 10px;padding:10px 0;border-bottom:1px solid var(--line);scroll-margin-top:16px}}
.step[hidden]{{display:none}}
.step:target{{background:var(--accent-soft);border-radius:8px}}
.step .n{{font:500 13px/1.6 var(--mono);color:var(--muted);font-variant-numeric:tabular-nums}}
.step.s-in-progress .n{{color:var(--info)}} .step.s-blocked .n{{color:var(--danger)}} .step.s-done .n{{color:var(--ok)}}
.what{{min-width:0;display:flex;flex-direction:column;gap:3px;align-items:flex-start}}
.step .t{{color:var(--strong);font-weight:600;text-decoration:none;overflow-wrap:anywhere}}
.step .t:hover{{text-decoration:underline}}
.step.s-done .t{{color:var(--muted);text-decoration:line-through;text-decoration-thickness:1px}}
.why1{{margin:0;font-size:13.5px;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}}
.ctx{{font-size:13px}}
.deps,.blocked{{margin:0;font-size:13px;color:var(--warn);overflow-wrap:anywhere}}
.deps a{{color:var(--warn)}}
.blocks{{margin:0;font-size:13px;color:var(--muted)}}
.blocks a{{color:var(--muted)}}
.now{{margin:0;font-size:13px;color:var(--accent);overflow-wrap:anywhere}}
.st{{grid-column:2;display:flex;flex-wrap:wrap;gap:6px;align-items:center}}
.upd{{font:12px var(--mono);color:var(--muted)}}
.chip{{display:inline-block;font:500 10.5px/1.7 var(--mono);letter-spacing:.06em;text-transform:uppercase;padding:0 8px;border-radius:999px;white-space:nowrap}}
.chip.ok{{background:var(--ok-soft);color:var(--ok)}} .chip.info{{background:var(--info-soft);color:var(--info)}}
.chip.danger{{background:var(--danger-soft);color:var(--danger)}} .chip.neutral{{background:var(--neutral-soft);color:var(--neutral)}}
.chip.warn{{background:var(--warn-soft);color:var(--warn)}} .chip.you{{background:var(--accent-soft);color:var(--accent)}}
/* Inbox cards: title, short why, answer pills (red outline = recommended, filled = your answer), blocked or Now line. */
.cards{{list-style:none;margin:6px 0 0;padding:0;display:grid;gap:8px;width:100%;min-width:0}}
.cards.grid{{grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr));margin:0}}
.qc{{display:flex;flex-direction:column;gap:6px;min-width:0;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--raised)}}
.qh{{display:flex;justify-content:space-between;gap:8px;font:500 10.5px/1.5 var(--mono);letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}}
.qh .qk{{color:var(--accent)}}
.qh .qs{{color:var(--muted);white-space:nowrap}}
.qt{{color:var(--strong);font-weight:600;font-size:14px;line-height:1.35;text-decoration:none;overflow-wrap:anywhere}}
.qt:hover{{text-decoration:underline}}
.qw{{margin:0;font-size:13px;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}}
.answers{{display:flex;flex-wrap:wrap;gap:6px}}
.answers a{{display:inline-flex;align-items:center;min-height:34px;max-width:100%;padding:6px 12px;border-radius:999px;border:1px solid var(--line-strong);color:var(--strong);font-size:13px;line-height:1.3;text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.answers a:hover{{background:var(--hover)}}
.answers a.rec{{border-color:var(--accent)}}
.answers a.chosen{{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}}
.qlinks{{display:flex;flex-wrap:wrap;gap:4px 14px}}
.cmd{{display:flex;flex-direction:column;gap:6px;min-width:0}}
.cmd pre{{margin:0;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--ground);overflow-x:auto;max-width:100%}}
.cmd code{{border:0;padding:0;background:none;white-space:pre;overflow-wrap:normal;color:var(--strong)}}
.cmd .go{{align-self:flex-start}}
/* Copy context: a quiet button that copies a plain-text brief to paste to Claude. */
.go.cc{{font:500 12px/1 var(--body);padding:6px 10px;color:var(--text)}}
.go.cc::before{{content:"⧉";color:var(--accent)}}
.asof .go.cc{{margin-top:8px}}
.qlinks{{align-items:center}}
/* Step details: open in place. */
.more{{grid-column:2;min-width:0}}
.more summary{{cursor:pointer;display:inline-flex;align-items:center;gap:6px;font:500 12px/1 var(--mono);color:var(--muted);padding:6px 0;list-style:none}}
.more summary::-webkit-details-marker{{display:none}}
.more summary::before{{content:"▸";transition:transform .15s}}
.more[open] summary::before{{transform:rotate(90deg)}}
.more summary:hover{{color:var(--strong)}}
.facts{{display:flex;flex-direction:column;gap:10px;padding:8px 0 4px 12px;border-left:2px solid var(--line-strong);min-width:0}}
.fact{{min-width:0;font-size:13.5px;overflow-wrap:anywhere}}
.fact h4{{margin:0 0 2px;font:500 10.5px/1.5 var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}}
.fact p,.fact ul{{margin:0 0 4px}}
.fact ul{{padding-left:18px}}
.refs{{list-style:none;padding:0 !important;display:flex;flex-direction:column;gap:2px}}
.next{{margin:0;font-size:13.5px;color:var(--text)}}
.next b{{color:var(--strong);font-weight:600}}
.next.you{{color:var(--strong)}} .next.you b{{color:var(--accent)}}
.next.later{{color:var(--muted)}}
.go{{cursor:pointer;display:inline-flex;align-items:center;gap:4px;font:600 12.5px/1 var(--body);padding:7px 11px;border-radius:8px;border:1px solid var(--line-strong);background:var(--card);color:var(--strong);white-space:nowrap}}
.go:hover{{border-color:var(--accent)}}
.copied{{position:fixed;left:50%;bottom:calc(20px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);background:var(--strong);color:var(--ground);font:600 13px var(--body);padding:10px 16px;border-radius:10px;z-index:10;max-width:calc(100% - 32px)}}
.copied[hidden]{{display:none}}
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
  <div class="asof">Snapshot of <b>{repo}</b> issues<br>{stamp}<br>{board_copy}</div>
</header>
<div class="summary" aria-label="All steps by state">{stat}</div>
<div class="copied" id="copied" role="status" aria-live="polite" hidden></div>
<div class="fallback" id="fallback" hidden><p>Copy this text:</p><textarea id="fbtext" rows="9" readonly></textarea><button type="button" class="go" id="fbclose">Close</button></div>
<div class="side">
  <div class="box you"><h3><span>Needs you · {needs_n}</span><a href="{inbox}" target="_blank" rel="noopener">Decisions inbox ↗</a></h3>{needs}</div>
  <div class="box alerts"><h3>Break-glass and drift</h3>{alerts}</div>
  <div class="box deploys"><h3>Recent deploys</h3>{deploys}</div>
</div>
<div class="filters" role="group" aria-label="Show steps">{filters}</div>
<div class="tracks">{tracks}</div>
<footer>Each step is an issue in <a href="https://github.com/{repo}/issues">{repo}</a>. State comes from the issue: closed is done, and the <code>in-progress</code> and <code>blocked</code> labels set the rest. Blocked by comes only from what the issue writes, or GitHub's own Blocked by links. A pill opens its card in the <a href="{inbox}" target="_blank" rel="noopener">decisions inbox</a>, where you answer. Agents refresh this page with <code>scripts/status-board.py</code> after they change a step.</footer>
</div>
<script>
(function(){{
  var toast=document.getElementById("copied"), fb=document.getElementById("fallback"), fbt=document.getElementById("fbtext"), timer=null;
  function show(msg){{toast.textContent=msg;toast.hidden=false;clearTimeout(timer);timer=setTimeout(function(){{toast.hidden=true;}},3500);}}
  function fallback(text){{fbt.value=text;fb.hidden=false;fbt.focus();fbt.select();}}
  document.getElementById("fbclose").addEventListener("click",function(){{fb.hidden=true;}});
  document.addEventListener("click",function(e){{
    var b=e.target.closest("button[data-copy]"); if(!b) return;
    var text=b.getAttribute("data-copy"), msg=b.getAttribute("data-msg")||"Copied.";
    try{{
      navigator.clipboard.writeText(text).then(function(){{show(msg);}},function(){{fallback(text);}});
    }}catch(err){{fallback(text);}}
  }});

  // Filter: plain JavaScript on this page, no network. The choice is kept in this browser only.
  var KEY="platform-build-filter", buttons=[].slice.call(document.querySelectorAll(".filters button"));
  function apply(f){{
    buttons.forEach(function(b){{b.setAttribute("aria-pressed",String(b.getAttribute("data-filter")===f));}});
    [].forEach.call(document.querySelectorAll(".track"),function(t){{
      var shown=0;
      [].forEach.call(t.querySelectorAll(".step"),function(s){{
        var ok=f==="all"||(" "+s.getAttribute("data-f")+" ").indexOf(" "+f+" ")>=0;
        s.hidden=!ok; if(ok) shown++;
      }});
      t.querySelector(".none").hidden=shown>0;
    }});
  }}
  function choose(f){{apply(f);try{{localStorage.setItem(KEY,f);}}catch(err){{}}}}
  buttons.forEach(function(b){{b.addEventListener("click",function(){{choose(b.getAttribute("data-filter"));}});}});
  var saved="all";
  try{{saved=localStorage.getItem(KEY)||"all";}}catch(err){{}}
  if(!buttons.some(function(b){{return b.getAttribute("data-filter")===saved;}})) saved="all";
  apply(saved);
  // A link to a step that the filter hides shows all steps first.
  function reveal(){{
    var id=location.hash.slice(1); if(id.indexOf("step-")!==0) return;
    var el=document.getElementById(id);
    if(el&&el.hidden){{choose("all");el.scrollIntoView();}}
  }}
  window.addEventListener("hashchange",reveal); reveal();
}})();
</script>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Render the Platform Build status board from this repo's issues.")
    ap.add_argument("out", nargs="?", help="HTML file to write (default: stdout)")
    ap.add_argument("--inbox", metavar="DIR",
                    help="ArtifactData export of the decisions inbox (DIR/items/<id>.json); shows the Platform manager's open cards")
    ap.add_argument("--issues", metavar="FILE", help=argparse.SUPPRESS)  # saved `gh issue list` JSON, for tests
    args = ap.parse_args()
    if args.issues:
        with open(args.issues, encoding="utf-8") as fh:
            items = json.load(fh)
        prs, native = {}, {}
    else:
        items, prs, native = issues(), pulls(), native_blockers()
    page = render(items, dt.datetime.now(dt.timezone.utc), prs, native, inbox_cards(args.inbox))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(page)
    else:
        sys.stdout.write(page)


if __name__ == "__main__":
    main()
