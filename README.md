# docgen

`docgen` turns a Markdown template into a PDF or HTML document: an invoice, a contract, an act, an offer, a letter.
It has two modes:

- `docgen render <template> --fields <file>` — a template and ready fields (JSON or YAML). Nothing else is read.
- `docgen <note>` — a document **note** in a folder of Markdown notes (Obsidian or any other): the document's own
  properties, the notes it links to (the parties, the contract, the deal), the deal's lines, the next free number, the
  amount and the date in words. What is read and how is a settings file, `docgen.yaml`; every word of the document's
  language is a dictionary (JSON). The code holds no language and no property names of its own.

It was made for an AI assistant that keeps a person's or a company's notes: the assistant fills a document note, and
`docgen` builds the same document every time, names every missing field and never invents one.

## Install

Requires Python 3.10 or newer. PDF is printed by a Chromium-based browser that is already installed (Chrome,
Chromium, Edge, Brave, Yandex Browser); HTML needs none.

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
source .venv/bin/activate
cd examples
docgen "documents/Invoice 1" --check     # every field is filled
docgen "documents/Invoice 1"             # documents/Invoice 1.pdf
docgen --next invoice                    # the next free number: 2
```

On Windows: `py -3.10 -m venv .venv`, `.venv\Scripts\python -m pip install -e .`, `.venv\Scripts\Activate.ps1`.

## Templates

A template is a Markdown file; YAML frontmatter and Obsidian `%%comments%%` are dropped.

```text
{{client.name}}           a field; dots go into linked notes and nested objects
{{client.kpp?}}           optional: empty if missing, never an error
{{#lines}} … {{/lines}}   repeated for each item of a list; inside, the item's fields and {{n}} (1, 2, …)
<style> … </style>        the template's own layout rules, kept as they are
<img src="logo.png">      relative to the template's folder
```

A missing required field stops the build and every missing one is named, with the note to fill it in. `--blank`
prints a line to fill by hand instead. `--check` only checks; `--dry-run` writes nothing; `--json` prints data.

## Documents from notes

```markdown
---
type: document
template: invoice
number: 1
date: 2026-12-10
seller: "[[parties/Example Studio]]"
client: "[[parties/Acme Client]]"
amount: 1250
currency: USD
---
```

`docgen.yaml` in the folder (or above it) says what this means:

| key | what |
|---|---|
| `document_type` | the `type` of a document note |
| `document_templates` | the templates folder |
| `document_dictionary` | `en`, `ru` (shipped with docgen) or a path to your own JSON |
| `document_properties` | which properties of a note are read |
| `document_links` | which properties are links to other notes (`[[…]]`), whose fields the template reaches by dots |
| `document_inherit` | what a document takes from the note it links to when it has no value itself (an invoice from its contract) |
| `document_keys` | `canonical = property`: what your notes call the number, the date, the amount, the contract, the deal… |
| `document_numbering` | `template = scope \| pattern`, scope `year`, `month` or `contract`: `[contract = month \| {n}-{month:02d}/{year}, invoice = contract \| {contract}-{n}, * = year \| {n}]` |
| `document_lines_folder`, `document_line_keys`, `document_line_filter` | the deal's lines (product, quantity, price, sum) as `{{#lines}}` |
| `currency`, `lang` | the default currency and the page's language code |
| `browser` | a browser path, if none is found by itself |

Computed for the template: `<date>_fmt` and `<date>_words` for every date, `amount_fmt`, `amount_words`,
`amount_text`, `currency_sign`, `currency_name`, `currency_code`, a short name of a person (`fio_short`) and the tax ID
line (`inn_kpp`) when `document_keys` names those properties, `price_fmt` and `sum_fmt` in lines, `note_name` of a
linked note.

## Dictionaries

A dictionary is one JSON object: month names (in the case a date needs), the date and money formats, numbers in words
with grammatical gender, plural rules, currencies with their forms and signs, and the few words docgen itself prints
(«to fill in» and the like). `docgen/dictionaries/en.json` and `ru.json` are the samples; copy one, translate it, and
name your file in `document_dictionary`.

## With another program

A program that runs docgen under its own name passes the settings as JSON in `DOCGEN_CONFIG_JSON`, the folder in
`DOCGEN_ROOT`, and names in `DOCGEN_SETTINGS_NAME` and `DOCGEN_COMMAND` the settings file and the command its user
sees, so the hints speak its language. `DOCGEN_BROWSER` picks the browser. Life OS does this for `lifeos docgen`.

## Check

```bash
./check
```

Runs the render and notes checks on made-up data (a stand-in browser, no network), builds the example, and scans
the repository for private markers.

## License

MIT
