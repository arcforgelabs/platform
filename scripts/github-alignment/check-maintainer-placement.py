#!/usr/bin/env python3
"""Audit the 49 source routes and their local consumers, not runtime enforcement."""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
PIN = 'd59f00281eb02167a86b57c42f04b2b59ed203fe'
RECORD = ('https://github.com/arcforgelabs/tools/blob/'
          '61337db86952be6bb33d091b345b46722aa0d375/docs/operations/maintainer-rule-adoption.md')
ENTRY = '.agents/skills/platform-pr-maintainer/'
OWNERS = {
    'AGENTS.md': '01 02 12 13 14 15 16 27 29 31 35 44 45',
    ENTRY + 'SKILL.md': '04 05 09 10 11 17 23 25 26 28 30 32 33 34 40 41 42 46',
    '.agents/skills/platform-repair-sweep/SKILL.md': '03 06 07 08 48 49',
    ENTRY + 'references/landing.md': '18 19 20 21 22 43',
    ENTRY + 'references/triage.md': '36 37 38',
    ENTRY + 'references/attribution.md': '39',
    'docs/reference/pull-request-review-flow.md': '24 47',
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def anchors(text):
    explicit = set(re.findall(r'<a\s+id=["\']([^"\']+)', text))
    for heading in re.findall(r'^#{1,6}\s+(.+)$', text, re.M):
        heading = re.sub(r'[^\w\- ]', '', heading.lower().replace(chr(96), ''))
        explicit.add(heading.replace(' ', '-'))
    return explicit


def audit(decision_record):
    data = json.loads((ROOT / 'docs/github-alignment/maintainer-adoption.json').read_text())
    require(data['schema_version'] == 1, 'unsupported map schema')
    require(data['upstream_repository'] == 'https://github.com/openclaw/openclaw', 'upstream repository changed')
    require(data['upstream_commit'] == PIN and data['decision_record'] == RECORD, 'source pin changed')
    expected = {'P' + n: path for path, ids in OWNERS.items() for n in ids.split()}
    items = data['items']
    require(len(items) == 49 and {i['id'] for i in items} == set(expected), 'expected exactly P01–P49')
    documents = {path: (ROOT / path).read_text() for path in OWNERS}
    for item in items:
        ident, source = item['id'], item['upstream']
        require(item['destination'] == expected[ident], ident + ': wrong owner')
        require(item['anchor'] == ident.lower(), ident + ': wrong anchor')
        require(item['anchor'] in anchors(documents[item['destination']]), ident + ': missing anchor')
        url = f'https://github.com/openclaw/openclaw/blob/{PIN}/{source["path"]}#L{source["line"]}'
        require(source['url'] == url and source['line'] > 0, ident + ': wrong source URL')
        require(all(isinstance(item[k], str) and item[k].strip() for k in ('title', 'choice')), ident + ': missing choice')
        require(isinstance(source['excerpt'], str) and source['excerpt'].strip(), ident + ': missing excerpt')
    if decision_record:
        source = decision_record.read_text()
        sections = re.findall(r'^### (P\d{2}) — (.*?)\n\n- Choice: (.*?)\n- Rule owner: .*?\((https://[^)]+)\)\.\n- Source text: “(.*?)”', source, re.M | re.S)
        require(len(sections) == 49, 'decision record must contain all 49 choices')
        original = {i: (title, choice, url, excerpt) for i, title, choice, url, excerpt in sections}
        for item in items:
            require((item['title'], item['choice'], item['upstream']['url'], item['upstream']['excerpt']) == original[item['id']], item['id'] + ': differs from decision record')
    for name in ('platform-pr-maintainer', 'platform-repair-sweep'):
        folder = ROOT / '.agents/skills' / name
        require(re.search(r'^name: ' + name + r'$', (folder / 'SKILL.md').read_text(), re.M), name + ': wrong skill identity')
    for alias, target in (('CLAUDE.md', 'AGENTS.md'), ('.claude/skills', '.agents/skills')):
        path = ROOT / alias
        require(path.is_symlink() and path.resolve() == (ROOT / target).resolve(), alias + ': not same-source')
    for retired in ('.agents/skills/arcforge-pr-maintainer', '.github/org-consistency/skill'):
        require(not any(p.is_file() for p in (ROOT / retired).rglob('*')), retired + ': obsolete consumer remains')
    documents.update({p: (ROOT / p).read_text() for p in (
        '.agents/skills/arcforge-proof/SKILL.md', 'docs/github-alignment/README.md',
        'docs/operations/agent-safeguards.md')})
    links = 0
    for path, text in documents.items():
        for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)', text):
            if re.match(r'[a-z]+:', link):
                continue
            file, _, anchor = unquote(link).partition('#')
            target = (ROOT / path).parent / file if file else ROOT / path
            require(target.exists(), f'{path}: missing {link}')
            if anchor:
                require(anchor in anchors(target.read_text()), f'{path}: missing anchor {link}')
            links += 1
    print(f'49 source routes; {links} local links; skill identities and same-source aliases pass.')
    print('Source audit only. Native discovery, writer qualification, review, CI and activation remain separate.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--decision-record', type=Path, help='exact Tools source read at the recorded commit')
    args = parser.parse_args()
    try:
        audit(args.decision_record)
    except (ValueError, KeyError, OSError, TypeError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        sys.exit(1)
