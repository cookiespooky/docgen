"""`docgen render <template> --fields …` — a template and ready fields; `docgen <note>` — a document note by the
rules of `docgen.yaml`; `docgen --version`."""
import sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["--version"]:
        from docgen import __version__
        print(__version__)
        return 0
    if argv[:1] == ["render"]:
        from docgen import render
        return render.main(argv[1:])
    from docgen import notes
    return notes.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
