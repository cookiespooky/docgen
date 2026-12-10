"""Checks for `docgen <note>` on a made-up folder of notes: settings, language data, links, numbering and output."""
import datetime as dt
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


def ok(condition, label):
    print(('  ok   ' if condition else '  FAIL ') + label)
    if not condition:
        FAILED.append(label)


folder = Path(tempfile.mkdtemp(prefix='docgen-notes-check-'))
fake = fakebin.browser(folder / 'fake-browser', '.source.html')
ENV = {k: v for k, v in os.environ.items() if not k.startswith('DOCGEN_')}
ENV.update(DOCGEN_ROOT=str(folder), DOCGEN_BROWSER=str(fake))


def write(relative, text):
    target = folder / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8', newline='\n')
    return target


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV,
                          cwd=folder, timeout=60, encoding='utf-8')


write('docgen.yaml', '''lang: xx
templates: templates
document_type: paper
document_templates: layouts
document_dictionary: locales/documents.xx.json
currency: ABC
document_properties: [kind, layout, serial, issued, value, total_value, money, title, customer, maker, agreement, deal, name, tax, branch, full_name]
document_links: [customer, maker, agreement, deal]
document_inherit: [customer, maker, title, value, money]
document_keys: [type = kind, template = layout, number = serial, date = issued, amount = value, total = total_value, currency = money, contract = agreement, deal = deal, fio = full_name, inn = tax, kpp = branch]
document_numbering: [agreement = month | {n}-{month:02d}/{year}, bill = contract | {contract}-{n}, * = year | {n}]
document_lines_folder: rows
document_line_keys: [deal = deal, product = item, qty = count, unit = unit, price = price, sum = total, vat_rate = tax_rate, currency = money]
document_line_filter: [direction = out]
''')
dictionary = {
    'date': {'months': [f'month-{n}' for n in range(1, 13)], 'year_mark': 'year', 'numeric': '%d.%m.%Y',
             'words': '{day} {month} {year} {year_mark}'},
    'plural': {'default': 2, 'cases': [{'form': 2, 'mod': 100, 'from': 11, 'to': 19},
                                      {'form': 0, 'mod': 10, 'values': [1]},
                                      {'form': 1, 'mod': 10, 'from': 2, 'to': 4}]},
    'numbers': {
        'zero': 'zero',
        'units': {'m': ['', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'],
                  'f': ['', 'one-f', 'two-f', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine']},
        'teens': ['ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen'],
        'tens': ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'],
        'hundreds': ['', 'one-hundred', 'two-hundred', 'three-hundred', 'four-hundred', 'five-hundred',
                     'six-hundred', 'seven-hundred', 'eight-hundred', 'nine-hundred'],
        'scales': [{'gender': 'm'}, {'gender': 'f', 'forms': ['kilo', 'kilos', 'kilos-many']},
                   {'gender': 'm', 'forms': ['mega', 'megas', 'megas-many']}],
    },
    'currencies': {'ABC': {'major': ['coin', 'coins', 'coins-many'], 'minor': ['part', 'parts', 'parts-many'], 'sign': '@'}},
    'currency_aliases': {'A': 'ABC'},
    'money': {'text': '{amount} ({words}) {major} {fraction} {minor}'},
    'person': {'short': '{last} {first}. {middle}.'},
    'party': {'inn': 'TAX {inn}', 'kpp': ', BRANCH {kpp}'},
    'basis': {'contract': 'Agreement {number} on {date}',
              'parent': 'Appendix {number} on {date} to Agreement {parent_number} on {parent_date}'},
    'body': {'computed_block': '%%computed.*?%%/computed%%'},
    'output': {'blank_suffix': ' (blank)'},
    'sources': {'inn_kpp': 'tax', 'fio_short': 'full_name', 'basis': 'agreement', 'amount_fmt': 'value',
                'amount_words': 'value', 'amount_text': 'value', 'currency_code': 'value',
                'currency_sign': 'value', 'currency_name': 'value', 'lines': 'sale rows'},
}
write('locales/documents.xx.json', json.dumps(dictionary, ensure_ascii=False, indent=2))
write('layouts/agreement.md', '''# Agreement {{serial}}
{{issued_words}} · {{maker.name}} ({{maker.inn_kpp}}) · {{customer.name}} ({{customer.inn_kpp}} / {{customer.fio_short}})
Value: {{amount_text}}.
{{body}}
''')
write('layouts/bill.md', '''# Bill {{serial}} on {{issued_fmt}}
Basis: {{basis}}
{{#lines}}
| {{n}} | {{product}} | {{qty}} | {{price_fmt}} | {{sum_fmt}} |
{{/lines}}
Total {{amount_fmt}} {{currency_sign}}
''')
write('parties/Customer.md', '---\nname: Customer Co\ntax: "001"\nbranch: "002"\nfull_name: Person Alpha Beta\n---\n')
write('parties/Maker.md', '---\nname: Maker\ntax: "003"\n---\n')
month = f'{dt.date.today().month:02d}/{dt.date.today().year}'
write('papers/Agreement.md', f'''---
kind: paper
layout: agreement
serial: 1-{month}
issued: 2026-09-30
value: 2000
customer: "[[parties/Customer]]"
maker: "[[parties/Maker]]"
---
# Agreement
Work with [[Somewhere|a visible label]].
> [!ai] Model
> hidden answer
%%hidden%%
''')
write('deals/Deal.md', '---\nkind: deal\n---\n')
write('rows/one.md', '---\ndeal: "[[deals/Deal]]"\ndirection: out\nitem: "[[products/Service]]"\ncount: 2\ntotal: 2500.5\nmoney: ABC\n---\n')
write('rows/two.md', '---\ndeal: "[[deals/Deal]]"\ndirection: in\nitem: Hidden\ntotal: 1\n---\n')
write('papers/Bill.md', f'''---
kind: paper
layout: bill
serial: 1-{month}-1
issued: 2026-10-01
agreement: "[[papers/Agreement]]"
deal: "[[deals/Deal]]"
---
''')


print('configured fields and language')
result = run('papers/Agreement', '--check', '--json')
data = json.loads(result.stdout or '{}')
ok(result.returncode == 0 and data.get('ok') and not data.get('written'), f'--check --json succeeds ({result.stderr.strip()[-200:]})')
result = run('papers/Agreement', '--html')
page = (folder / 'papers/Agreement.html').read_text(encoding='utf-8') if result.returncode == 0 else ''
ok('30 month-9 2026 year' in page, 'date words come from the dictionary')
ok('2\u00a0000 (two-f kilos) coins-many 00 parts-many' in page, 'number gender and plural forms come from the dictionary')
ok('TAX 001, BRANCH 002' in page and 'Person A. B.' in page, 'mapped party fields and computed fields')
ok('a visible label' in page and 'hidden answer' not in page and '%%hidden%%' not in page,
   'body drops links, model callouts and comments')

print('inheritance and deal lines')
result = run('papers/Bill', '--html')
page = (folder / 'papers/Bill.html').read_text(encoding='utf-8') if result.returncode == 0 else ''
ok(f'Agreement 1-{month} on 30.09.2026' in page, 'basis and inherited agreement fields')
ok('<td>1</td><td>Service</td><td>2</td><td>1\u00a0250,25</td><td>2\u00a0500,50</td>' in page and 'Hidden' not in page,
   'configured row keys and filter; price computed from total and quantity')
ok('Total 2\u00a0500,50 @' in page, 'document amount comes from its configured deal rows')

print('missing fields, dry run and numbering')
write('papers/Empty.md', '---\nkind: paper\nlayout: agreement\nserial: 2\ncustomer: "[[parties/Missing]]"\n---\n')
result = run('papers/Empty', '--check', '--json')
data = json.loads(result.stdout or '{}')
ok(result.returncode == 1 and not data.get('ok') and any(p.get('field') == 'issued' for p in data.get('problems', [])),
   'missing required fields are structured in JSON')
ok(any('no note [[parties/Missing]]' in p.get('where', '') for p in data.get('problems', [])), 'a missing linked note is named')
result = run('papers/Empty', '--blank', '--dry-run', '--json')
ok(result.returncode == 0 and json.loads(result.stdout).get('dry_run') and not (folder / 'papers/Empty (blank).pdf').exists(),
   '--dry-run reports success and writes nothing')
result = run('--next', 'agreement', '--date', dt.date.today().isoformat())
ok(result.stdout.strip() == f'2-{month}', f'month numbering pattern ({result.stdout.strip()})')
result = run('--next', 'bill', 'papers/Agreement')
ok(result.stdout.strip() == f'1-{month}-2', f'contract numbering pattern ({result.stdout.strip()})')
result = run('--next', 'bill', '--json')
ok(result.returncode == 2 and json.loads(result.stderr or '{}').get('hint'), 'contract numbering without a reference is a usage error with a hint')

print('PDF and dispatcher-compatible flags')
result = run('papers/Agreement', '--dry-run', '--json')
ok(result.returncode == 0 and not (folder / 'papers/Agreement.pdf').exists(), 'PDF dry run writes nothing')
result = run('papers/Agreement')
ok(result.returncode == 0 and (folder / 'papers/Agreement.pdf').read_bytes().startswith(b'%PDF'),
   f'PDF prints through the browser stand-in ({result.stderr.strip()[-200:]})')

print()
print(f'checks failed: {len(FAILED)}' if FAILED else 'all passed')
sys.exit(1 if FAILED else 0)
