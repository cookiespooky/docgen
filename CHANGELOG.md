# Changelog

## Unreleased

- A PDF is judged by the file: a whole PDF counts when the browser exits non-zero on teardown (Chrome's first
  run with an empty home folder), a cut one is an error, an old file at the same path does not pass. The browser
  gets a profile of its own for each print.

## 0.1.0

- First release, taken out of Life OS: `docgen render` (a Markdown template and ready fields to PDF or HTML) and
  `docgen <note>` (a document note, its linked parties and deal lines, numbering and the amount in words, by the rules
  of `docgen.yaml` and a dictionary). Dictionaries `en` and `ru`; a made-up example folder.
