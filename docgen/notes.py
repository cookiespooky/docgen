"""`docgen <note>` — assemble a document from Markdown notes by the rules of a settings file.

The core knows the mechanics only. Property names, links, inheritance, deal lines, numbering patterns and every
language-dependent word live in the settings file (`docgen.yaml`) and in the dictionary named there. `docgen render` remains
the lower-level command for a template plus ready JSON or YAML fields.
"""
import argparse
import datetime as dt
import json
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import yaml

from docgen import cli
from docgen import render as docrender
from docgen.config import COMMAND, ROOT, SETTINGS, cfg, lst, path

LINK = re.compile(r'^\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]$')
AI_CALLOUT = re.compile(r'^\s*>\s*\[!(ai|claude)\][+-]?', re.I)
FIELD = re.compile(r'\{\{\s*([\w.]+)(\?)?\s*\}\}')
LOOP = re.compile(r'\{\{#(\w+)\}\}[ \t]*\n?(.*?)\{\{/\1\}\}[ \t]*\n?', re.S)
BLANK = '_' * 18
BUNDLED = Path(__file__).resolve().with_name('dictionaries')


class DocumentError(Exception):
    def __init__(self, message, hint=None, code=cli.FAILED):
        super().__init__(message)
        self.hint, self.code = hint, code


def pairs(name, default=()):
    """`key = value` items from one flat list of the settings."""
    out = {}
    for item in lst(name, default):
        if '=' not in item:
            raise DocumentError(f'{name}: expected "name = value", got "{item}"', code=cli.USAGE)
        key, value = item.split('=', 1)
        out[key.strip()] = value.strip()
    return out


def settings(root):
    keys = pairs('document_keys')
    required = {'type', 'template', 'number', 'date', 'amount', 'total', 'currency', 'contract', 'deal'}
    missing = sorted(required - set(keys))
    if missing:
        raise DocumentError('document_keys has no canonical names: ' + ', '.join(missing),
                            hint=f'map each name to a frontmatter property in {SETTINGS}', code=cli.USAGE)
    templates = path('document_templates')
    name = str(cfg.get('document_dictionary') or '')
    bundled = BUNDLED / f'{name}.json'
    # a bare language code takes the dictionary shipped with docgen; anything else is a file of the user's
    dictionary = bundled if re.fullmatch(r'[a-z]{2,3}', name) and bundled.is_file() else path('document_dictionary')
    try:
        words = json.loads(dictionary.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise DocumentError(f'document dictionary not readable: {e}',
                            hint=f'set document_dictionary in {SETTINGS} to a JSON file', code=cli.USAGE)
    if not isinstance(words, dict):
        raise DocumentError('document dictionary must be one JSON object', code=cli.USAGE)
    return {
        'root': root, 'templates': templates, 'words': words, 'keys': keys,
        'properties': set(lst('document_properties')), 'links': set(lst('document_links')),
        'inherit': lst('document_inherit'), 'numbering': pairs('document_numbering'),
        'lines_folder': path('document_lines_folder') if cfg.get('document_lines_folder') else None,
        'line_keys': pairs('document_line_keys'), 'line_filter': pairs('document_line_filter'),
        'lang': str(cfg.get('lang') or 'en'), 'currency': str(cfg.get('currency') or ''),
        'browser': cfg.get('browser') or cfg.get('chrome') or None,
    }


def word(data, dotted, expected=None):
    cur = data
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            raise DocumentError(f'document dictionary has no "{dotted}"', code=cli.USAGE)
        cur = cur[part]
    if expected and not isinstance(cur, expected):
        raise DocumentError(f'document dictionary "{dotted}" has the wrong type', code=cli.USAGE)
    return cur


def split_note(note):
    text = note.read_text(encoding='utf-8')
    match = re.match(r'^---\n(.*?)\n---\n?', text, re.S)
    if not match:
        return {}, text
    data = yaml.safe_load(match.group(1)) or {}
    if not isinstance(data, dict):
        raise DocumentError(f'{note}: frontmatter must be one object', code=cli.USAGE)
    return data, text[match.end():]


def find_note(ref, root):
    ref = ref.strip()
    ref = ref[:-3] if ref.endswith('.md') else ref
    direct = root / (ref + '.md')
    if direct.is_file():
        return direct
    hits = [p for p in root.rglob(Path(ref).name + '.md') if '.obsidian' not in p.parts]
    return hits[0] if len(hits) == 1 else None


def clean_body(body, words):
    out, skip = [], False
    for line in body.splitlines():
        if AI_CALLOUT.match(line):
            skip = True
            continue
        if skip and line.lstrip().startswith('>'):
            continue
        skip = False
        out.append(line)
    computed = word(words, 'body.computed_block')
    text = re.sub(computed, '', '\n'.join(out), flags=re.S) if computed else '\n'.join(out)
    text = re.sub(r'%%.*?%%', '', text, flags=re.S)
    return re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', text).strip()


def plural(number, forms, rule):
    if not isinstance(forms, list) or not forms:
        raise DocumentError('plural forms must be a non-empty list', code=cli.USAGE)
    for case in rule.get('cases', []):
        value = number % int(case['mod']) if case.get('mod') else number
        matches = value in case['values'] if 'values' in case else int(case.get('from', value)) <= value <= int(case.get('to', value))
        if matches:
            index = int(case['form'])
            if not 0 <= index < len(forms):
                raise DocumentError(f'plural form index {index} is outside a {len(forms)}-item form list', code=cli.USAGE)
            return forms[index]
    index = int(rule.get('default', len(forms) - 1))
    if not 0 <= index < len(forms):
        raise DocumentError(f'plural default index {index} is outside a {len(forms)}-item form list', code=cli.USAGE)
    return forms[index]


def number_words(number, words):
    numbers = word(words, 'numbers', dict)
    if number == 0:
        return str(word(words, 'numbers.zero'))
    units = word(words, 'numbers.units', dict)
    teens = word(words, 'numbers.teens', list)
    tens = word(words, 'numbers.tens', list)
    hundreds = word(words, 'numbers.hundreds', list)
    scales = word(words, 'numbers.scales', list)
    rule = word(words, 'plural', dict)
    out = []
    for index, scale in enumerate(scales):
        chunk = number // 1000 ** index % 1000
        if not chunk:
            continue
        gender = scale.get('gender')
        gender_units = units.get(gender)
        if not isinstance(gender_units, list) or len(gender_units) < 10:
            raise DocumentError(f'document dictionary has no ten units for gender "{gender}"', code=cli.USAGE)
        parts = [hundreds[chunk // 100]]
        tail = chunk % 100
        parts += [teens[tail - 10]] if 10 <= tail < 20 else [tens[tail // 10], gender_units[tail % 10]]
        forms = scale.get('forms')
        if forms:
            parts.append(plural(chunk, forms, rule))
        out = [str(x) for x in parts if x] + out
    return ' '.join(out)


def money(value):
    try:
        return Decimal(str(value).replace(' ', '').replace(',', '.')).quantize(Decimal('0.01'), ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise DocumentError(f'amount is not a number: {value}', code=cli.USAGE)


def spaced(number):
    return f'{number:,}'.replace(',', '\u00a0')


def currency(code, settings):
    words = settings['words']
    currencies = word(words, 'currencies', dict)
    aliases = word(words, 'currency_aliases', dict)
    code = str(code or settings['currency']).strip().upper()
    code = str(aliases.get(code, code))
    data = currencies.get(code)
    if not isinstance(data, dict):
        raise DocumentError(f'unknown currency "{code}"', hint='add it to the document dictionary', code=cli.USAGE)
    return code, data


def enrich(data, settings):
    words, keys = settings['words'], settings['keys']
    for key, value in list(data.items()):
        if isinstance(value, dt.datetime):
            value = value.date()
        if isinstance(value, dt.date):
            months = word(words, 'date.months', list)
            if len(months) != 12:
                raise DocumentError('document dictionary date.months must have 12 items', code=cli.USAGE)
            values = {'day': value.day, 'month': months[value.month - 1], 'year': value.year,
                      'year_mark': word(words, 'date.year_mark')}
            data[key + '_fmt'] = value.strftime(str(word(words, 'date.numeric')))
            data[key + '_words'] = str(word(words, 'date.words')).format(**values).strip()
    amount_key, currency_key = keys['amount'], keys['currency']
    if data.get(amount_key) not in (None, ''):
        amount = money(data[amount_key])
        whole, fraction = int(amount), int((amount - int(amount)) * 100)
        code, cur = currency(data.get(currency_key), settings)
        amount_words = number_words(whole, words)
        major = plural(whole, cur.get('major'), word(words, 'plural', dict))
        minor = plural(fraction, cur.get('minor'), word(words, 'plural', dict))
        data['amount_fmt'] = spaced(whole) + (f',{fraction:02d}' if fraction else '')
        data['amount_words'] = amount_words
        data['currency_code'], data['currency_sign'], data['currency_name'] = code, cur.get('sign', ''), major
        data['amount_text'] = str(word(words, 'money.text')).format(amount=spaced(whole), words=amount_words,
                                                                   major=major, fraction=f'{fraction:02d}', minor=minor)
    fio_key = keys.get('fio')
    fio = str(data.get(fio_key) or '').split() if fio_key else []
    if len(fio) >= 2:
        data['fio_short'] = str(word(words, 'person.short')).format(last=fio[0], first=fio[1][0], middle=fio[2][0] if len(fio) > 2 else '')
    inn_key, kpp_key = keys.get('inn'), keys.get('kpp')
    if inn_key and data.get(inn_key):
        data['inn_kpp'] = str(word(words, 'party.inn')).format(inn=data[inn_key])
        if kpp_key and data.get(kpp_key):
            data['inn_kpp'] += str(word(words, 'party.kpp')).format(kpp=data[kpp_key])
    return data


def selected(props, settings):
    allowed = settings['properties'] | settings['links']
    return {key: value for key, value in props.items() if key in allowed}


def deal_lines(settings, deal):
    folder, keys = settings['lines_folder'], settings['line_keys']
    if not folder or not keys:
        return []
    deal_ref = deal[:-3] if deal.endswith('.md') else deal
    rows = []
    for note in sorted(folder.glob('*.md')) if folder.is_dir() else []:
        props, _ = split_note(note)
        if any(str(props.get(key, '')) != value for key, value in settings['line_filter'].items()):
            continue
        link = LINK.match(str(props.get(keys.get('deal'), '')).strip())
        if not link or link.group(1).strip() != deal_ref:
            continue
        product_value = props.get(keys.get('product'), '')
        product_link = LINK.match(str(product_value).strip())
        total_value = props.get(keys.get('sum'))
        total = money(total_value) if total_value not in (None, '') else None
        qty = props.get(keys.get('qty'))
        price_value = props.get(keys.get('price'))
        price = money(price_value) if price_value not in (None, '') else money(total / Decimal(str(qty))) if total is not None and qty else None
        fmt = lambda value: '' if value is None else spaced(int(value)) + f',{int((value - int(value)) * 100):02d}'
        rows.append({'product': Path(product_link.group(1)).name if product_link else str(product_value),
                     'qty': qty if qty is not None else '', 'unit': props.get(keys.get('unit'), ''),
                     'price_fmt': fmt(price), 'sum_fmt': fmt(total), 'sum': total,
                     'vat_rate': props.get(keys.get('vat_rate'), ''), 'currency': props.get(keys.get('currency'), '')})
    return rows


def load(note, settings, depth=0):
    props, body = split_note(note)
    data = selected(props, settings)
    root, keys = settings['root'], settings['keys']
    data['_path'] = note.relative_to(root).as_posix() if note.is_relative_to(root) else str(note)
    data.setdefault('note_name', note.stem)
    data['body'] = re.sub(r'\A#\s+' + re.escape(note.stem) + r'\s*(\n|\Z)', '', clean_body(body, settings['words'])).strip()
    if depth < int(cfg.get('document_link_depth') or 3):
        for key in settings['links']:
            value = data.get(key)
            match = LINK.match(value.strip()) if isinstance(value, str) else None
            if match:
                target = find_note(match.group(1), root)
                data[key] = load(target, settings, depth + 1) if target else {'_missing': match.group(1)}
    if depth == 0:
        deal = data.get(keys['deal'])
        if isinstance(deal, dict) and deal.get('_path'):
            rows = deal_lines(settings, deal['_path'])
            if rows:
                data['lines'] = rows
                for canonical in ('currency', 'vat_rate'):
                    target = keys.get(canonical, canonical)
                    if data.get(target) in (None, '') and rows[0].get(canonical) not in (None, ''):
                        data[target] = rows[0][canonical]
                if data.get(keys['amount']) in (None, '') and data.get(keys['total']) in (None, '') and all(row['sum'] is not None for row in rows):
                    data[keys['amount']] = sum(row['sum'] for row in rows)
    if data.get(keys['amount']) in (None, '') and data.get(keys['total']) not in (None, ''):
        data[keys['amount']] = data[keys['total']]
    return context(enrich(data, settings), settings)


def context(document, settings):
    keys = settings['keys']
    contract = document.get(keys['contract'])
    if isinstance(contract, dict) and '_missing' not in contract:
        for canonical in settings['inherit']:
            key = keys.get(canonical, canonical)
            if document.get(key) in (None, ''):
                document[key] = contract.get(key)
        enrich(document, settings)
        parent = contract.get(keys['contract'])
        number, date = keys['number'], keys['date'] + '_fmt'
        if isinstance(parent, dict) and '_missing' not in parent and all(item.get(field) not in (None, '') for item in (contract, parent) for field in (number, date)):
            document['basis'] = str(word(settings['words'], 'basis.parent')).format(number=contract[number], date=contract[date], parent_number=parent[number], parent_date=parent[date])
        elif contract.get(number) not in (None, '') and contract.get(date):
            document['basis'] = str(word(settings['words'], 'basis.contract')).format(number=contract[number], date=contract[date])
    return document


def source(key, settings):
    sources = word(settings['words'], 'sources', dict)
    if key in sources:
        return sources[key]
    for suffix in ('_fmt', '_words'):
        if key.endswith(suffix):
            return key[:-len(suffix)]
    return key


def lookup(scope, dotted, settings):
    current = scope
    parts = dotted.split('.')
    for index, part in enumerate(parts):
        if isinstance(current, dict) and '_missing' in current:
            return None, (f'no note [[{current["_missing"]}]]', parts[index - 1])
        if not isinstance(current, dict) or current.get(part) in (None, ''):
            return None, ('the document note' if not isinstance(current, dict) else current.get('_path') or 'the document note', source(part, settings))
        current = current[part]
    return current, None


def fill(template, fields, settings, blank=False):
    text = template.replace('{{body}}', fields.get('body') or '{{body}}')
    problems = []

    def substitute(part, scope):
        def one(match):
            name, optional = match.group(1), match.group(2)
            value, why = lookup(scope, name, settings)
            if why:
                if not optional:
                    problems.append(why)
                    return BLANK if blank else ''
                return ''
            if isinstance(value, (dict, list)):
                problems.append(('template', f'{{{{{name}}}}} is a note or a list; name a field: {name}.<field>'))
                return ''
            return str(value)
        return FIELD.sub(one, part)

    def loop(match):
        rows = fields.get(match.group(1))
        if not isinstance(rows, list) or not rows:
            problems.append((fields.get('_path') or 'the document note', word(settings['words'], 'sources.lines')))
            return match.group(2).rstrip('\n') + '\n' if blank else ''
        return '\n'.join(substitute(match.group(2).rstrip('\n'), {**fields, **row, 'n': index}) for index, row in enumerate(rows, 1)) + '\n'
    return substitute(LOOP.sub(loop, text), fields), problems


def documents(settings):
    type_key, type_value = settings['keys']['type'], cfg.get('document_type') or 'document'
    for note in settings['root'].rglob('*.md'):
        if '.obsidian' in note.parts or settings['templates'] in note.parents:
            continue
        try:
            props, _ = split_note(note)
        except (OSError, UnicodeDecodeError, yaml.YAMLError, DocumentError):
            continue
        if str(props.get(type_key, '')) == type_value:
            yield note


def numbering_rule(template, settings):
    raw = settings['numbering'].get(template, settings['numbering'].get('*'))
    if not raw or '|' not in raw:
        raise DocumentError(f'no numbering rule for template "{template}"',
                            hint='add "template = scope | pattern" to document_numbering', code=cli.USAGE)
    scope, pattern = [part.strip() for part in raw.split('|', 1)]
    if scope not in ('month', 'year', 'contract'):
        raise DocumentError(f'unknown numbering scope "{scope}"', code=cli.USAGE)
    return scope, pattern


def contract_number(reference, settings):
    keys = settings['keys']
    current = reference
    while isinstance(current, dict) and '_missing' not in current:
        template = current.get(keys['template'])
        if template and numbering_rule(str(template), settings)[0] == 'month':
            return str(current.get(keys['number']) or '').strip() or None
        current = current.get(keys['contract'])
    return None


def next_number(template, settings, reference=None, today=None):
    today = today or dt.date.today()
    scope, pattern = numbering_rule(template, settings)
    values = {'month': today.month, 'year': today.year, 'contract': ''}
    if scope == 'contract':
        values['contract'] = contract_number(reference, settings) if reference else ''
        if not values['contract']:
            raise DocumentError(f'a "{template}" number comes from its contract',
                                hint=f'name the contract or appendix note after --next {template}', code=cli.USAGE)
    used = []
    keys = settings['keys']
    marker = pattern.format(n='{n}', **values)
    before, after = marker.split('{n}', 1)
    for note in documents(settings):
        props, _ = split_note(note)
        if str(props.get(keys['template'], '')) != template:
            continue
        number = str(props.get(keys['number'], '')).strip()
        if not number.startswith(before) or not number.endswith(after):
            continue
        middle = number[len(before):len(number) - len(after) if after else None]
        if middle.isdigit():
            if scope != 'year' or not isinstance(props.get(keys['date']), dt.date) or props[keys['date']].year == today.year:
                used.append(int(middle))
    values['n'] = max(used, default=0) + 1
    return pattern.format(**values)


def build(args):
    root = Path(args.root).resolve()
    rules = settings(root)
    if args.next:
        reference = None
        if args.note:
            ref_note = find_note(args.note, root)
            if not ref_note:
                raise DocumentError(f'no note "{args.note}"', code=cli.USAGE)
            reference = load(ref_note, rules)
        today = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
        number = next_number(args.next, rules, reference, today)
        return {'ok': True, 'next': number, 'template': args.next, 'date': today.isoformat(), 'written': False,
                'dry_run': cli.dry(args)}
    if not args.note:
        raise DocumentError('name the document note', code=cli.USAGE)
    note = find_note(args.note, root)
    if not note:
        raise DocumentError(f'no note "{args.note}"', code=cli.USAGE)
    document = load(note, rules)
    keys = rules['keys']
    if str(document.get(keys['type'], '')) != str(cfg.get('document_type') or 'document'):
        raise DocumentError(f'{document["_path"]}: not a document note', code=cli.USAGE)
    template_name = document.get(keys['template'])
    if not template_name:
        raise DocumentError(f'{document["_path"]}: no template', hint='set its template property', code=cli.USAGE)
    template = rules['templates'] / f'{template_name}.md'
    if not template.is_file():
        raise DocumentError(f'no template {template}', code=cli.USAGE)
    text, problems = fill(docrender.read_template(template), document, rules, blank=args.blank and not args.check)
    data = {'ok': not problems or bool(args.blank and not args.check), 'note': document['_path'],
            'template': str(template), 'problems': [{'where': where, 'field': field} for where, field in problems],
            'written': False, 'dry_run': cli.dry(args), 'format': 'html' if args.html else 'pdf'}
    if problems and not (args.blank and not args.check):
        return data
    if args.check or cli.dry(args):
        return data
    suffix = str(word(rules['words'], 'output.blank_suffix')) if problems else ''
    out = note.with_name(note.stem + suffix).with_suffix('.html' if args.html else '.pdf')
    page = docrender.page(docrender.assets(docrender.md_html(text), [rules['templates'], root]), note.stem, rules['lang'])
    if args.html:
        out.write_text(page, encoding='utf-8', newline='\n')
    else:
        try:
            docrender.print_pdf(page, out, rules['browser'])
        except docrender.RenderError as e:
            raise DocumentError(str(e), hint=e.hint, code=e.code)
    data['out'], data['written'] = str(out.relative_to(root) if out.is_relative_to(root) else out), True
    return data


def summary(data):
    if 'next' in data:
        return str(data['next'])
    if not data['ok']:
        grouped = {}
        for problem in data['problems']:
            grouped.setdefault(problem['where'], [])
            if problem['field'] not in grouped[problem['where']]:
                grouped[problem['where']].append(problem['field'])
        rows = [f"{data['note']}: not built, to fill in:"]
        rows += [f"  {where}: {', '.join(fields)}" for where, fields in grouped.items()]
        return '\n'.join(rows)
    if data['written']:
        return data['out']
    return f"{data['note']}: every field is filled" + ('; dry run, nothing written' if data['dry_run'] else '')


def build_parser():
    parser = argparse.ArgumentParser(prog=COMMAND,
                                     description='Build a document from a note using the document rules of the settings.')
    cli.add_common(parser, writes=True)
    parser.add_argument('note', nargs='?', help='document note, as a path from the root folder')
    parser.add_argument('--check', action='store_true', help='check fields only')
    parser.add_argument('--blank', action='store_true', help='write a draft with blanks for missing fields')
    parser.add_argument('--html', action='store_true', help='write HTML instead of PDF; needs no browser')
    parser.add_argument('--next', metavar='TEMPLATE', help='print the next number for a template')
    parser.add_argument('--date', help='date for --next, YYYY-MM-DD (default: today)')
    parser.add_argument('--root', default=str(ROOT), help=argparse.SUPPRESS)
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    args = build_parser().parse_args(argv)
    try:
        data = build(args)
    except (DocumentError, ValueError) as e:
        error = e if isinstance(e, DocumentError) else DocumentError(str(e), code=cli.USAGE)
        cli.fail(str(error), hint=error.hint, code=error.code, args=args)
    if data['ok'] or cli.wants_json(args):
        cli.emit(args, data, summary)
    else:
        sys.stderr.write(summary(data) + '\n')
    return 0 if data['ok'] else cli.FAILED
