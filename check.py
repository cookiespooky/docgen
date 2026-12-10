#!/usr/bin/env python3
"""Every check of docgen: the render and notes checks on made-up data, the example folder, and a scan for private
markers (home paths, and the words and names listed in ~/.config/docgen/private-words and name-vaults)."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

for check in ("render_check.py", "notes_check.py"):
    result = subprocess.run([sys.executable, str(ROOT / "tests" / check)])
    if result.returncode:
        raise SystemExit(result.returncode)

env = {k: v for k, v in os.environ.items() if not k.startswith("DOCGEN_")}
example = subprocess.run([sys.executable, str(ROOT / "bin" / "docgen"), "documents/Invoice 1", "--check"],
                         cwd=ROOT / "examples", env=env, capture_output=True, text=True, encoding="utf-8")
print(("  ok   " if example.returncode == 0 else "  FAIL ") + "the example folder builds its invoice")
if example.returncode:
    print(example.stdout + example.stderr)
    raise SystemExit(1)

patterns = [re.compile(r"/Users/[A-Za-z]|/home/[a-z]|C:\\Users\\[A-Za-z]")]
words_file = Path(os.path.expanduser(os.environ.get("DOCGEN_PRIVATE_WORDS", "~/.config/docgen/private-words")))
if words_file.is_file():
    patterns += [re.compile(line.strip(), re.I) for line in words_file.read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
names_file = Path(os.path.expanduser(os.environ.get("DOCGEN_NAME_VAULTS", "~/.config/docgen/name-vaults")))
if names_file.is_file():
    for raw in names_file.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        vault = Path(os.path.expanduser(raw.strip()))
        for folder in ("personalities", "contacts"):
            for note in (vault / folder).glob("*.md") if (vault / folder).is_dir() else []:
                for word in note.stem.split():
                    if len(word) >= 4 and word[0].isupper() and word.isalpha():
                        patterns.append(re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.I))
for path in ROOT.rglob("*"):
    if not path.is_file() or path.resolve() == Path(__file__).resolve() or ".git" in path.parts or "__pycache__" in path.parts:
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        continue
    hit = next((p for p in patterns if p.search(text)), None)
    if hit:
        print(f"Private marker found in {path.relative_to(ROOT)}", file=sys.stderr)
        raise SystemExit(1)
print("docgen check passed")
