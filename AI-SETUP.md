# Setting up docgen with an AI assistant

1. Install it (README, «Install») and run `docgen --version`.
2. Ask the owner for one finished document they already send (a PDF, a docx): that is the template's sample.
   Write `templates/documents/<name>.md` from it, every variable part a `{{field}}`, and check it with
   `docgen render templates/documents/<name>.md --fields sample.json --html`.
3. Look at how the owner's notes are arranged before writing `docgen.yaml`: where the parties live, what the
   properties are called, whether deals keep lines. Map them in `document_keys`, `document_links`,
   `document_properties`; do not rename the owner's notes to fit docgen.
4. Choose the dictionary: `en`, `ru`, or a copy translated into the owner's language.
5. Numbering: ask how the owner numbers each kind of document and write it in `document_numbering`.
6. Make one document note, run `docgen "<note>" --check`, fill what it names, then build the PDF.

Requisites, amounts and dates come from the owner's notes and words only. A field nobody gave stays empty.
