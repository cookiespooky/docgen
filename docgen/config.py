"""Where docgen works and what it is told: the root folder and its flat settings file.

The root is the folder with `docgen.yaml`, found from the current folder upwards, or `DOCGEN_ROOT`. A program that
runs docgen under its own name passes the settings as JSON in `DOCGEN_CONFIG_JSON` and says, in
`DOCGEN_SETTINGS_NAME` and `DOCGEN_COMMAND`, what its user edits and types — so a hint names what they really see.

The settings file is flat: `key: value` or `key: [a, b]`; `#` starts a comment.
"""

import json
import os
import re
import sys
from pathlib import Path

CONFIG_NAME = "docgen.yaml"
SETTINGS = os.environ.get("DOCGEN_SETTINGS_NAME") or CONFIG_NAME
COMMAND = os.environ.get("DOCGEN_COMMAND") or "docgen"


def parse(text):
    out = {}
    for line in text.splitlines():
        line = re.sub(r"\s+#.*$", "", line).rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^([A-Za-z_]\w*):\s*(.*)$", line)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            out[key] = [item.strip().strip("\"'") for item in value[1:-1].split(",") if item.strip()]
        else:
            out[key] = value.strip("\"'")
    return out


def _root():
    given = os.environ.get("DOCGEN_ROOT")
    if given:
        return Path(os.path.expanduser(given)).resolve()
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / CONFIG_NAME).is_file():
            return folder
    return here                                   # `docgen render` needs no settings; the note mode says what is missing


ROOT = _root()
if os.environ.get("DOCGEN_CONFIG_JSON"):
    cfg = json.loads(os.environ["DOCGEN_CONFIG_JSON"])
else:
    file = ROOT / CONFIG_NAME
    cfg = parse(file.read_text(encoding="utf-8")) if file.is_file() else {}


def lst(key, default=()):
    value = cfg.get(key, default)
    if value in (None, ""):
        return list(default)
    return list(value) if isinstance(value, (list, tuple)) else [value]


def path(key, default=None):
    value = cfg.get(key, default)
    if value in (None, ""):
        print(f"error: {key} is not set\nhint: add {key}: <path> to {SETTINGS}", file=sys.stderr)
        raise SystemExit(2)
    if isinstance(value, list):
        value = value[0]
    result = Path(os.path.expanduser(str(value)))
    return (result if result.is_absolute() else ROOT / result).resolve()
