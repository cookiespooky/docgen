"""Stand-in programs for checks — a fake browser, ssh or claude — that start the same way on macOS, Linux and Windows.

    import fakebin
    exe = fakebin.write(folder / 'fake-browser', '''
    import sys
    ...
    ''')                    # → the path to run: the script itself, or `fake-browser.cmd` on Windows

The body is Python, run by the same interpreter as the check. On POSIX the file gets a shebang and is made
executable; Windows cannot start a script by its shebang (`WinError 193`), so a `.cmd` next to it calls Python.
For a program looked up on PATH (`ssh`, `curl`) put the folder first on PATH: Windows finds `ssh.cmd` by PATHEXT.
"""
import os
import sys
import textwrap
from pathlib import Path


def write(path, body):
    """Write a stand-in program at `path` from Python source `body`; return the path to start it by."""
    path = Path(path)
    code = textwrap.dedent(body).lstrip('\n')
    if os.name == 'nt':
        script = path.with_name(path.name + '.py')
        script.write_text(code, encoding='utf-8', newline='\n')
        cmd = path.with_name(path.name + '.cmd')
        cmd.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding='utf-8', newline='\n')
        return str(cmd)
    path.write_text(f'#!{sys.executable}\n' + code, encoding='utf-8', newline='\n')
    path.chmod(0o755)
    return str(path)


def launcher(script):
    """The path to give code that finds a program through `agentbin` (Claude Code, Codex): the script itself on
    POSIX (it has a shebang); on Windows a `.py` copy, which agentbin starts with Python — a `.cmd` would cut the
    multi-line arguments those programs get."""
    script = Path(script)
    if os.name != 'nt':
        return str(script)
    copy = script.with_name(script.name + '.py')
    copy.write_bytes(script.read_bytes())
    return str(copy)


# The fake Chromium of the document checks: prints the page to `--print-to-pdf=<out>` by copying the HTML next to it
# (`<out><suffix>`) and writing a stub PDF.
BROWSER = '''
import shutil, sys
from urllib.parse import urlparse
from urllib.request import url2pathname
out = src = None
for a in sys.argv[1:]:
    if a.startswith('--print-to-pdf='):
        out = a.split('=', 1)[1]
    elif a.startswith('file:'):
        src = url2pathname(urlparse(a).path)
    elif a.endswith('.html'):
        src = a
shutil.copyfile(src, out + SUFFIX)
open(out, 'wb').write(PDF)
sys.exit(EXIT)
'''


def browser(path, suffix, pdf=b'%PDF-fake\n%%EOF\n', exit=0):
    """The fake browser; the printed page is kept as `<pdf><suffix>`. `pdf` is what it writes and `exit` its exit
    code: a real browser may exit non-zero after a whole PDF, or write a cut one."""
    return write(path, f'SUFFIX = {suffix!r}\nPDF = {pdf!r}\nEXIT = {exit!r}\n' + textwrap.dedent(BROWSER))
