#!/usr/bin/env python3
"""Package authored HTML fragments. This is not a sanitizer or an authority check."""
import argparse
import hashlib
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]
STYLE = '<!-- explainer:theme-style -->'
SCRIPT = '<!-- explainer:theme-script -->'

class Fragment(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.roots = []
        self.scripts = []
        self.current_script = None
        self.styles = []
        self.in_style = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {'html', 'head', 'body', 'base', 'iframe', 'object', 'embed', 'link'}:
            raise ValueError('Use a fragment without document shells or external resource tags: ' + tag)
        for key, value in attrs.items():
            if key.lower().startswith('on'):
                raise ValueError('Use addEventListener instead of event attributes')
            if key in {'src', 'poster', 'srcset', 'data'} and value:
                if key == 'srcset' or not value.startswith('data:'):
                    raise ValueError('Embed resource bytes, not a resource URL: ' + key)
            if key in {'href', 'xlink:href', 'action', 'formaction'} and value:
                if not value.startswith(('#', 'https://', 'http://', 'mailto:', 'data:')):
                    raise ValueError('Use explicit safe links or in-page targets')
                if tag != 'a' and not value.startswith(('#', 'data:')):
                    raise ValueError('Embed linked resources')
            if key == 'style':
                self.styles.append(value or '')
        if 'id' in attrs:
            if not attrs['id'] or attrs['id'] in self.ids:
                raise ValueError('IDs must be unique and nonempty')
            self.ids.add(attrs['id'])
        if 'data-explainer-root' in attrs:
            if not attrs.get('id'):
                raise ValueError('An explanation root needs a unique ID')
            self.roots.append(attrs['id'])
        if tag == 'script':
            if 'src' in attrs:
                raise ValueError('Embed scripts in portable output')
            kind = attrs.get('type', '').lower()
            self.current_script = {'type': kind, 'text': ''}
        if tag == 'style':
            self.in_style = True

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if self.current_script is not None:
            self.current_script['text'] += data
        if self.in_style:
            self.styles.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.current_script is not None:
            self.scripts.append(self.current_script)
            self.current_script = None
        if tag == 'style':
            self.in_style = False


def package(source, title):
    """Return fragment, document and manifest after bounded syntax checks."""
    uses_theme = STYLE in source or SCRIPT in source
    if uses_theme:
        if source.count(STYLE) != 1 or source.count(SCRIPT) != 1:
            raise ValueError('Use each optional theme marker once, or omit both')
        source = source.replace(STYLE, '<style>' + (PACKAGE / 'assets/theme.css').read_text() + '</style>')
        source = source.replace(SCRIPT, '<script>' + (PACKAGE / 'assets/theme.js').read_text() + '</script>')
    parsed = Fragment()
    parsed.feed(source)
    parsed.close()
    if len(parsed.roots) != 1:
        raise ValueError('Provide exactly one data-explainer-root with a unique ID')
    if parsed.current_script is not None:
        raise ValueError('Close each script element')
    css = '\n'.join(parsed.styles)
    if re.search(r'@import', css, re.I):
        raise ValueError('Embed CSS instead of imports')
    for url in re.findall(r'url\(\s*[\"\']?(.*?)[\"\']?\s*\)', css, re.I):
        if not url.startswith(('data:', '#')):
            raise ValueError('Embed CSS resources')
    checked = 0
    with tempfile.TemporaryDirectory(prefix='explainer-syntax-') as tmp:
        for index, script in enumerate(parsed.scripts):
            if script['type'] not in {'', 'module', 'text/javascript', 'application/javascript'}:
                continue
            path = Path(tmp) / (str(index) + ('.mjs' if script['type'] == 'module' else '.cjs'))
            path.write_text(script['text'])
            result = subprocess.run(['node', '--check', str(path)], capture_output=True, text=True, timeout=10)
            if result.returncode:
                raise ValueError('Inline script syntax failed: ' + result.stderr[-1500:])
            checked += 1
    if len(source.encode()) > 245760:
        raise ValueError('Fragment exceeds the helper budget of 240 KiB; reduce embedded data')
    document = '<!doctype html>' + chr(10) + '<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + escape(title) + '</title></head><body>' + chr(10) + source + chr(10) + '</body></html>' + chr(10)
    manifest = {'root': parsed.roots[0], 'theme_engine': uses_theme, 'inline_scripts_checked': checked,
                'fragment_bytes': len(source.encode()), 'document_bytes': len(document.encode()),
                'fragment_sha256': hashlib.sha256(source.encode()).hexdigest(),
                'document_sha256': hashlib.sha256(document.encode()).hexdigest(),
                'verification': 'Static packaging and JavaScript syntax only. Test rendering, resource activity, actions and source support separately.'}
    return source, document, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='An authored HTML/SVG fragment, not a full document')
    parser.add_argument('--out', required=True, type=Path, help='Output prefix, such as ./proof/topic')
    parser.add_argument('--title', default='Visual explanation')
    args = parser.parse_args()
    try:
        source, document, manifest = package(args.input.read_text(), args.title)
        paths = [Path(str(args.out) + suffix) for suffix in ['.fragment.html', '.html', '.manifest.json']]
        if args.input.resolve() in [p.resolve() for p in paths]:
            raise ValueError('Output must not overwrite the input')
        if any(p.exists() for p in paths):
            raise ValueError('Output exists; choose a new prefix to retain prior proof')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        for path, text in zip(paths, [source, document, json.dumps(manifest, indent=2) + '\n']):
            path.write_text(text)
        print(json.dumps({'outputs': [str(p) for p in paths], **manifest}))
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print('Build failed: ' + str(error), file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    sys.exit(main())
