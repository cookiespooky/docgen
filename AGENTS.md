# docgen — instructions for AI agents

- Read `AI-SETUP.md` before configuring a folder of notes for documents.
- Python 3.10+; run `./check` before a commit. Checks use invented data, a stand-in browser and no network.
- The code holds no language and no property names: words live in a dictionary (`docgen/dictionaries/` or the
  user's own JSON), names and rules in `docgen.yaml`. A new language is a dictionary, not code.
- Never invent a field: a missing value is named and the build stops, or `--blank` leaves a line to fill by hand.
- Text the assistant wrote in a note (an `> [!ai]` or `> [!claude]` callout) never reaches a document.
- `render` reads only the template and the fields it is given; the notes mode reads only the root folder.
- Code, CLI output and documentation are English. Keep names, companies, requisites, hosts and personal paths out of
  the repository: examples use made-up parties.
- Private-data checks use this project's own `~/.config/docgen/private-words` and `name-vaults` files.
