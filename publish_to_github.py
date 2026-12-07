# -*- coding: utf-8 -*-
"""ASCII-name launcher so publish.bat can be pure ASCII.

The real logic lives in the Chinese-named script next to this file.
Keeping this wrapper avoids non-ASCII characters inside a Windows .bat file,
which can otherwise be mangled by the console code page.
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
targets = [p for p in HERE.glob("*.py") if p.name.startswith("GitHub")]
if not targets:
    sys.exit("ERROR: main publish script not found next to publish_to_github.py")
sys.argv[0] = str(targets[0])
runpy.run_path(str(targets[0]), run_name="__main__")
