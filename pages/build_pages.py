"""Збирає браузерну версію MathSolve для GitHub Pages у каталог docs/.

Копіює сторінки з pages/, модулі обчислювального ядра compute/ (без змін) і статичні файли
веб-застосунку (app.js, стилі, Bootstrap, MathJax, Plotly). Запуск: python pages/build_pages.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "pages"
OUT = ROOT / "docs"
APP = OUT / "app"
COMPUTE = ["__init__.py", "errors.py", "latex_input.py", "safe_parser.py", "numeric.py",
           "recommend.py", "engine.py"]


def main() -> None:
    if APP.exists():
        shutil.rmtree(APP)
    (APP / "py" / "compute").mkdir(parents=True)
    for name in COMPUTE:
        shutil.copy2(ROOT / "compute" / name, APP / "py" / "compute" / name)
    shutil.copy2(SRC / "bridge.py", APP / "py" / "bridge.py")
    for name in ("pyworker.js", "static-api.js", "history-page.js"):
        shutil.copy2(SRC / name, APP / name)
    shutil.copytree(ROOT / "web" / "app" / "static", APP / "static")
    for name in ("index.html", "history.html"):
        shutil.copy2(SRC / name, OUT / name)
    (OUT / ".nojekyll").touch()
    print("GitHub Pages:", OUT)


if __name__ == "__main__":
    main()
