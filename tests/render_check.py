"""Checks for `docgen render` (render.py): fields, loops, blanks, refusals, output — no network, no vault.

The PDF step runs a stand-in browser (a script that writes the file it is asked for), so the check passes on a
machine without Chrome; with --real-browser it prints through the real one when there is one.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / 'bin' / 'docgen'
sys.path.insert(0, str(HERE)); import fakebin  # noqa: E401,E402
FAILED = []


def ok(cond, label):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILED.append(label)


def run(*args, stdin=None, env=None):
    r = subprocess.run([sys.executable, str(TOOL), 'render', *map(str, args)], input=stdin or '', capture_output=True, text=True,
                       env={**os.environ, **(env or {})}, timeout=60, encoding='utf-8')
    return r.returncode, r.stdout, r.stderr


tmp = Path(tempfile.mkdtemp(prefix='docgen-render-check-'))
tpl = tmp / 'invoice.md'
tpl.write_text('''---
type: template
---
%%hidden from the document%%
# Invoice {{number}}

Date: {{date}}. Client: **{{client.name}}**{{client.vat?}}.

| # | Item | Amount |
|---|---|---|
{{#lines}}
| {{n}} | {{item}} | {{amount}} |
{{/lines}}

Total: {{total}} ({{total_words}}).

<img src="logo.png">
''', encoding='utf-8', newline='\n')
(tmp / 'logo.png').write_bytes(b'\x89PNG\r\n')
fields = {'number': '12', 'date': '2026-11-26', 'client': {'name': 'Acme Ltd'}, 'total': '1 500',
          'total_words': 'one thousand five hundred', 'lines': [{'item': 'Design', 'amount': '1 000'},
                                                                  {'item': 'Print', 'amount': '500'}]}
(tmp / 'f.json').write_text(json.dumps(fields), encoding='utf-8', newline='\n')

fake = fakebin.browser(tmp / 'fake-browser', '.src.html')   # a Python stand-in, so it starts on Windows too
NO_BROWSER = {'DOCGEN_BROWSER': str(tmp / 'none'), 'PATH': '/nonexistent'}

print('fields and loops')
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--html', '--out', tmp / 'a.html', '--json')
d = json.loads(out or '{}')
page = (tmp / 'a.html').read_text(encoding='utf-8') if (tmp / 'a.html').exists() else ''
ok(code == 0 and d.get('ok') and d.get('written') and d.get('format') == 'html', f'--html writes the page ({err.strip()[-200:]})')
ok('<h1>Invoice 12</h1>' in page and '<b>Acme Ltd</b>.' in page, 'fields and nested fields filled; optional one left empty')
ok('<td>1</td><td>Design</td>' in page and '<td>2</td><td>Print</td>' in page, 'a loop repeats per item, {{n}} counts')
ok('hidden from the document' not in page and 'type: template' not in page, 'frontmatter and %%comments%% are dropped')
ok((tmp / 'logo.png').resolve().as_uri() in page, 'an image next to the template gets its file address')
ok('one thousand five hundred' in page, 'the amount in words is a field the model passes, not code')

print('missing fields')
partial = {k: v for k, v in fields.items() if k not in ('date', 'lines')}
partial['client'] = {}
code, out, err = run(tpl, '--fields', '-', '--check', '--json', stdin=json.dumps(partial))
d = json.loads(out or '{}')
ok(code == 1 and d.get('ok') is False and set(d.get('missing', [])) == {'date', 'client.name', 'lines'},
   f'--check names every missing required field, optional ones not ({d.get("missing")})')
code, out, err = run(tpl, '--fields', '-', '--check', stdin=json.dumps(partial))
ok(code == 1 and 'missing: ' in err and not out.strip(), 'without --json the failure goes to stderr')
code, out, err = run(tpl, '--fields', '-', '--html', '--out', tmp / 'b.html', stdin=json.dumps(partial))
ok(code == 1 and not (tmp / 'b.html').exists(), 'a missing field writes nothing')
code, out, err = run(tpl, '--fields', '-', '--html', '--blank', '--out', tmp / 'b.html', '--json', stdin=json.dumps(partial))
blank = (tmp / 'b.html').read_text(encoding='utf-8') if (tmp / 'b.html').exists() else ''
ok(code == 0 and '__________________' in blank and json.loads(out).get('missing'), '--blank prints lines to fill by hand')
bad = dict(fields, client={'name': {'first': 'A'}})
code, out, err = run(tpl, '--fields', '-', '--check', '--json', stdin=json.dumps(bad))
ok(code == 1 and any('object or a list' in p for p in json.loads(out).get('problems', [])), 'a field holding an object is named')

print('fields input')
(tmp / 'f.yaml').write_text('number: 7\nclient: {name: Beta}\n', encoding='utf-8', newline='\n')
code, out, err = run(tpl, '--fields', tmp / 'f.yaml', '--check', '--json')
ok(code == 1 and 'number' not in json.loads(out)['missing'] and 'client.name' not in json.loads(out)['missing'],
   'YAML fields read')
code, out, err = run(tpl, '--fields', '-', '--check', stdin='[1, 2]')
ok(code == 2 and 'one object' in err, 'fields that are not an object — usage error with a hint')
code, out, err = run(tpl, '--fields', tmp / 'nope.json', '--json')
ok(code == 2 and json.loads(err).get('hint'), 'unreadable fields — JSON error with a hint')
code, out, err = run(tmp / 'nope.md', '--json')
ok(code == 2 and 'no template' in json.loads(err).get('error', ''), 'missing template — usage error')

print('writing')
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--html', '--out', tmp / 'a.html', '--json')
ok(code == 3 and 'already exists' in err, 'an existing file is not replaced without --force')
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--html', '--out', tmp / 'a.html', '--force')
ok(code == 0, '--force replaces it')
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--out', tmp / 'c.pdf', '--dry-run', '--json')
ok(code == 0 and json.loads(out)['dry_run'] and not (tmp / 'c.pdf').exists(), '--dry-run writes nothing')
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--out', tmp / 'c.pdf', '--json', env=NO_BROWSER)
ok(code == 1 and '--html' in json.loads(err).get('hint', '') and not (tmp / 'c.pdf').exists(),
   'no browser — an error that points at --html')
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--out', tmp / 'c', '--browser', fake, '--lang', 'de')
src = tmp / 'c.pdf.src.html'
ok(code == 0 and (tmp / 'c.pdf').read_bytes().startswith(b'%PDF') and out.strip().endswith('c.pdf'),
   f'PDF through the browser; the suffix is added ({err.strip()[-200:]})')
ok(src.exists() and '<html lang="de">' in src.read_text(encoding='utf-8'), '--lang reaches the page')

noisy = fakebin.browser(tmp / 'noisy-browser', '.src.html', exit=1)
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--out', tmp / 'd.pdf', '--browser', noisy)
ok(code == 0 and (tmp / 'd.pdf').is_file(), f'a whole PDF counts though the browser exits non-zero ({err.strip()[-200:]})')
cut = fakebin.browser(tmp / 'cut-browser', '.src.html', pdf=b'%PDF-1.4 cut', exit=1)
code, out, err = run(tpl, '--fields', tmp / 'f.json', '--out', tmp / 'e.pdf', '--browser', cut)
ok(code == 1 and 'did not print' in err, 'a PDF cut short is an error')

if '--real-browser' in sys.argv:
    code, out, err = run(tpl, '--fields', tmp / 'f.json', '--out', tmp / 'real.pdf')
    ok(code == 0 and (tmp / 'real.pdf').read_bytes()[:4] == b'%PDF', f'real browser prints ({err.strip()[-200:]})')

print()
print(f'checks failed: {len(FAILED)}' if FAILED else 'all passed')
sys.exit(1 if FAILED else 0)
