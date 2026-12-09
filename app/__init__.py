import sys

for _flujo in (sys.stdout, sys.stderr):  # evita UnicodeEncodeError en consolas cp1252 de Windows
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(errors="replace")
