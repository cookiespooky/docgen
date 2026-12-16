"""`docgen render` — a document from a Markdown template and a set of fields, to PDF or HTML.

The command knows nothing about any notes: which template, which fields and where the file goes all come as
arguments. The caller (a person, a script, an AI assistant) gathers the fields — parties, number, date, amount, the amount in
words — and passes them as JSON or YAML; the code only fills and prints. `docgen <note>` (notes.py) gathers them from
Markdown notes by the rules of a settings file.

Template syntax (Markdown, YAML frontmatter and Obsidian `%%comments%%` are dropped):

    {{client.name}}           a field; dots go into nested objects
    {{client.kpp?}}           optional: empty if missing, never an error
    {{#lines}} … {{/lines}}   repeated for each item of a list; inside, the item's fields and {{n}} (1, 2, …)
    <style> … </style>        the template's own layout rules, kept as is
    <img src="logo.png">      relative to the template's folder (then to --assets)

A missing required field stops the build and every missing one is named; `--blank` prints a line to fill by hand
instead. The PDF is printed by a headless Chromium browser (Chrome, Chromium, Edge, Brave, Yandex; `--browser` or
DOCGEN_BROWSER for another); `--html` writes the page instead and needs no browser.

    docgen render templates/invoice.md --fields invoice.json --out "Invoice 12.pdf"
    docgen render templates/invoice.md --fields - --check --json < invoice.yaml
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from docgen import cli
from docgen.config import COMMAND

FIELD = re.compile(r'\{\{\s*([\w.]+)(\?)?\s*\}\}')
LOOP = re.compile(r'\{\{#(\w+)\}\}[ \t]*\n?(.*?)\{\{/\1\}\}[ \t]*\n?', re.S)
BLANK = '_' * 18
BROWSERS = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '/Applications/Chromium.app/Contents/MacOS/Chromium',
            '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
            '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
            '/Applications/Yandex.app/Contents/MacOS/Yandex',
            'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge',
            r'C:\Program Files\Google\Chrome\Application\chrome.exe',
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe']


class RenderError(Exception):
    def __init__(self, message, hint=None, code=cli.FAILED):
        super().__init__(message)
        self.hint, self.code = hint, code


# ---------- template and fields ----------

def read_template(path):
    text = Path(path).read_text(encoding='utf-8')
    m = re.match(r'^---\n.*?\n---\n?', text, re.S)
    if m:
        text = text[m.end():]
    return re.sub(r'%%.*?%%', '', text, flags=re.S)


def read_fields(src):
    """Fields from a .json or .yaml file, or from stdin with `-` (JSON or YAML, whichever parses)."""
    try:
        text = sys.stdin.read() if src == '-' else Path(src).read_text(encoding='utf-8')
    except OSError as e:
        raise RenderError(f'fields not readable: {e}', hint='pass a JSON or YAML file, or - for stdin', code=cli.USAGE)
    try:
        data = json.loads(text) if str(src).endswith('.json') else yaml.safe_load(text)
    except (ValueError, yaml.YAMLError) as e:
        raise RenderError(f'fields are not valid JSON or YAML: {e}', code=cli.USAGE)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise RenderError('fields must be one object of names and values', hint='{"client": {"name": "…"}}',
                          code=cli.USAGE)
    return data


def lookup(scope, dotted):
    cur = scope
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or cur.get(part) in (None, ''):
            return None, False
        cur = cur[part]
    return cur, True


def fill(template, fields, blank=False):
    """Fill the template. Returns (text, missing, problems): missing — required fields with no value;
    problems — fields that point at an object or a list instead of a value."""
    missing, problems = [], []

    def subst(part, scope, where=''):
        def one(m):
            name, optional = m.group(1), m.group(2)
            v, found = lookup(scope, name)
            if not found:
                if not optional and where + name not in missing:
                    missing.append(where + name)
                return BLANK if blank and not optional else ''
            if isinstance(v, (dict, list)):
                problems.append(f'{{{{{where}{name}}}}} is an object or a list; name one of its fields')
                return ''
            return str(v)
        return FIELD.sub(one, part)

    def loop(m):
        key, body = m.group(1), m.group(2).rstrip('\n')
        rows = fields.get(key)
        if not isinstance(rows, list) or not rows:
            if key not in missing:
                missing.append(key)
            return (body + '\n') if blank else ''
        out = []
        for i, row in enumerate(rows, 1):
            scope = {**fields, **(row if isinstance(row, dict) else {'value': row}), 'n': i}
            out.append(subst(body, scope, f'{key}[{i}].'))
        return '\n'.join(out) + '\n'

    return subst(LOOP.sub(loop, template), fields), missing, problems


# ---------- Markdown to HTML: the subset templates are written in ----------

def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r'&lt;br\s*/?&gt;', '<br>', s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    return re.sub(r'(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])', r'<i>\1</i>', s)


def md_html(md):
    out, para, lst, table = [], [], None, []

    def flush():
        nonlocal para, lst, table
        if para:
            # a line break inside a paragraph is a space; a break is explicit: two trailing spaces or <br>
            text = ''.join(inline(x.rstrip()) + ('<br>' if x.endswith('  ') else ' ') for x in para)
            out.append('<p>' + text.rstrip() + '</p>')
            para = []
        if lst:
            tag, items = lst
            out.append(f'<{tag}>' + ''.join(f'<li>{inline(i)}</li>' for i in items) + f'</{tag}>')
            lst = None
        if table:
            rows = [[c.strip() for c in r.strip().strip('|').split('|')] for r in table]
            head, body = (rows[0], rows[2:]) if len(rows) > 1 and re.match(r'^[\s|:-]+$', table[1]) else (None, rows)
            t = '<table>'
            if head and any(head):
                t += '<thead><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in head) + '</tr></thead>'
            t += '<tbody>' + ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in body)
            out.append(t + '</tbody></table>')
            table = []

    style = False
    for line in md.splitlines():
        s = line.strip()
        if style or s.startswith('<style'):         # the template's own layout rules, as is, up to </style>
            flush()
            out.append(line)
            style = '</style>' not in s
        elif not s:
            flush()
        elif s.startswith('|'):
            if not table:
                flush()
            table.append(s)
        elif re.match(r'^#{1,6}\s', s):
            flush()
            n = len(s) - len(s.lstrip('#'))
            out.append(f'<h{n}>{inline(s[n:].strip())}</h{n}>')
        elif re.match(r'^</?(div|table|thead|tbody|tr|td|th|p|hr|img|section|header|footer)\b', s):
            flush()
            out.append(s)
        elif re.match(r'^[-*]\s+|^\d+\.\s+', s):
            tag = 'ol' if s[0].isdigit() else 'ul'
            if para or table or (lst and lst[0] != tag):
                flush()
            lst = lst or (tag, [])
            lst[1].append(re.sub(r'^([-*]|\d+\.)\s+', '', s))
        elif lst and line[:1] in (' ', '\t'):
            lst[1][-1] += ' ' + s
        else:
            if lst or table:
                flush()
            para.append(line)
    flush()
    return '\n'.join(out)


CSS = """
@page { size: A4; margin: 18mm 18mm 20mm 22mm; }
body { font: 10.5pt/1.4 "Times New Roman", Times, serif; color: #000; }
h1 { font-size: 13pt; text-align: center; margin: 0 0 2mm; }
h2 { font-size: 11pt; text-align: center; margin: 5mm 0 2mm; break-after: avoid; page-break-after: avoid; }
h3 { font-size: 10.5pt; margin: 4mm 0 1mm; break-after: avoid; page-break-after: avoid; }
p { margin: 0 0 2mm; text-align: justify; }
ul, ol { margin: 0 0 2mm; padding-left: 7mm; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 3mm; page-break-inside: avoid; }
th, td { border: 0.6pt solid #000; padding: 1.5mm 2mm; vertical-align: top; text-align: left; }
th { font-weight: bold; white-space: nowrap; }
table:not(:has(thead)) td:first-child { white-space: nowrap; width: 1%; }
.center { text-align: center; }
.right { text-align: right; }
.page-break { page-break-before: always; }
"""


def assets(body_html, dirs):
    """Images of the template (logo, stamp): a relative `src` is looked up in each folder, in order."""
    def fix(m):
        src = m.group(2)
        if re.match(r'^(https?:|file:|data:)', src):
            return m.group(0)
        hit = next((Path(d) / src for d in dirs if (Path(d) / src).is_file()), None)
        return m.group(1) + (hit.resolve().as_uri() if hit else src) + m.group(3)
    return re.sub(r'(<img\b[^>]*\bsrc=")([^"]+)(")', fix, body_html)


def page(body_html, title, lang='en'):
    return (f'<!doctype html><html lang="{html.escape(lang)}"><head><meta charset="utf-8">'
            f'<title>{html.escape(title)}</title><style>{CSS}</style></head><body>{body_html}</body></html>')


# ---------- printing ----------

def browser(choice=None):
    """A Chromium-based browser that prints PDF: --browser, DOCGEN_BROWSER, or the first one found.
    A browser named explicitly is the only one tried: printing through another would hide the mistake."""
    named = choice or os.environ.get('DOCGEN_BROWSER')
    for b in [named] if named else BROWSERS:
        hit = b if Path(b).is_file() else shutil.which(b)
        if hit:
            return hit
    if named:
        raise RenderError(f'no browser at {named}', hint='pass the path of a Chromium-based browser, or --html')
    raise RenderError('no Chromium-based browser found to print the PDF',
                      hint='install Chrome or Chromium, pass --browser <path>, or write --html instead')


def whole_pdf(path):
    """A finished PDF: the header at the start and the end-of-file mark near the end."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return False
    return data.startswith(b'%PDF') and b'%%EOF' in data[-1024:]


def print_pdf(doc_html, out, choice=None):
    exe = browser(choice)
    before = Path(out).stat().st_mtime_ns if Path(out).is_file() else None   # an old file must not pass for this print
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'doc.html'
        src.write_text(doc_html, encoding='utf-8', newline='\n')
        # A profile of its own: the first run of a browser with an empty home folder sets one up and may exit
        # non-zero on teardown after the PDF is written.
        r = subprocess.run([exe, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
                            f'--user-data-dir={Path(tmp) / "profile"}', '--no-pdf-header-footer',
                            '--print-to-pdf-no-header', f'--print-to-pdf={out}', src.as_uri()],
                           capture_output=True, text=True, timeout=60, encoding='utf-8')
    # The file is the evidence: a whole PDF counts even when the browser's exit code complains about its teardown.
    if not whole_pdf(out) or (before is not None and Path(out).stat().st_mtime_ns == before):
        raise RenderError('the browser did not print the PDF: ' + (r.stderr or '').strip()[-400:])


# ---------- the command ----------

def render(a):
    tpl = Path(a.template)
    if not tpl.is_file():
        raise RenderError(f'no template {tpl}', hint='pass the path of a Markdown template', code=cli.USAGE)
    fields = read_fields(a.fields) if a.fields else {}
    text, missing, problems = fill(read_template(tpl), fields, blank=a.blank)
    fmt = 'html' if a.html else 'pdf'
    out = Path(a.out) if a.out else tpl.with_name(tpl.stem + '.' + fmt)
    if out.suffix.lower() != '.' + fmt:
        out = out.with_suffix('.' + fmt)
    data = {'template': str(tpl), 'out': str(out), 'format': fmt, 'missing': missing, 'problems': problems,
            'blank': bool(a.blank), 'written': False, 'dry_run': cli.dry(a)}
    if problems or (missing and not a.blank):
        data['ok'] = False
        return data
    data['ok'] = True
    if a.check or cli.dry(a):
        return data
    if out.exists() and not a.force:
        raise RenderError(f'{out} already exists', hint='pass --force to replace it, or another --out',
                          code=cli.REFUSED)
    doc = page(assets(md_html(text), [tpl.parent] + list(a.assets or [])), a.title or out.stem, a.lang)
    out.parent.mkdir(parents=True, exist_ok=True)
    if fmt == 'html':
        out.write_text(doc, encoding='utf-8', newline='\n')
    else:
        print_pdf(doc, out, a.browser)
    data['written'] = True
    return data


def summary(d):
    if not d['ok']:
        rows = [f"{d['template']}: not built"]
        if d['missing']:
            rows.append('missing: ' + ', '.join(d['missing']))
        rows += d['problems']
        return '\n'.join(rows)
    if d['written']:
        return f"{d['out']}" + (f" (blanks for {len(d['missing'])} fields)" if d['missing'] else '')
    return f"{d['template']}: every field is filled" + ('; dry run, nothing written' if d['dry_run'] else '')


def build_parser():
    ap = argparse.ArgumentParser(prog=f'{COMMAND} render',
                                 description='Fill a Markdown template with fields and print it to PDF or HTML.')
    cli.add_common(ap, writes=True)
    ap.add_argument('template', help='Markdown template with {{fields}}')
    ap.add_argument('--fields', help='JSON or YAML file with the fields, or - for stdin')
    ap.add_argument('--out', help='file to write (default: next to the template, same name)')
    ap.add_argument('--check', action='store_true', help='only check that every required field has a value')
    ap.add_argument('--blank', action='store_true', help='print missing fields as lines to fill by hand')
    ap.add_argument('--html', action='store_true', help='write HTML instead of PDF; needs no browser')
    ap.add_argument('--force', action='store_true', help='replace an existing output file')
    ap.add_argument('--title', help='document title in the PDF metadata (default: the output name)')
    ap.add_argument('--lang', default='en', help="the document's language code, for hyphenation (default: en)")
    ap.add_argument('--assets', action='append', help='another folder to look up images in; repeatable')
    ap.add_argument('--browser', help='path of a Chromium-based browser to print with')
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        data = render(a)
    except RenderError as e:
        cli.fail(str(e), hint=e.hint, code=e.code, args=a)
    if data['ok'] or cli.wants_json(a):
        cli.emit(a, data, summary)
    else:
        sys.stderr.write(summary(data) + '\n')
    return 0 if data['ok'] else cli.FAILED
