"""Генерація документа «Текст програми» (КПІ.ІП-41.045440.03.12) на шаблоні ч3.

Форматування заголовків файлів, описів і рядків коду копіюється з прикладів у шаблоні.
"""

from __future__ import annotations

import copy
import sys
import os
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

import facts as F
from kr_lib import set_paragraph_text

TEMPLATE = Path(os.environ.get("KR_TEMPLATES", Path.home() / "Downloads")) / "КР_шаблон_ч3_ТекстПрограми_2025.docx"
OUT = F.ROOT.parent / "Текст_програми_КР_Мальцева_ІП-41.docx"
REPO_NOTE = (f"Повний текст програмного коду розміщено в репозиторії GitHub: {F.REPO_URL}. "
             f"Браузерна версія сервісу, опублікована на GitHub Pages: {F.PAGES_URL}")

FILES = [
    ("compute/safe_parser.py", "Безпечний розбір математичного виразу за білим списком вузлів AST (F2, UC-5)"),
    ("compute/latex_input.py", "Перетворення введення у нотації LaTeX на синтаксис Python/SymPy (F2, UC-5)"),
    ("compute/errors.py", "Помилки вхідних даних обчислювального мікросервісу"),
    ("compute/recommend.py", "Рекомендація типу обчислень і методу розв’язання (F2, UC-6)"),
    ("compute/numeric.py", "Числові методи: Рунге–Кутти 4-го порядку, двофазний симплекс-метод (F3, UC-8)"),
    ("compute/engine.py", "Символьні обчислення, метод Ньютона, покрокові розв’язання, графіки (F3, F4, UC-7–UC-9)"),
    ("compute/worker.py", "Виконання задачі в ізольованому процесі з обмеженням часу і пам’яті (F3)"),
    ("compute/app.py", "HTTP-інтерфейс обчислювального мікросервісу: /health, /validate, /compute (F3)"),
    ("compute/requirements.txt", "Залежності обчислювального мікросервісу"),
    ("compute/Dockerfile", "Образ обчислювального мікросервісу"),
    ("web/app/__init__.py", "Фабрика веб-застосунку, конфігурація, логування, обробники помилок"),
    ("web/app/models.py", "Моделі даних users, computations, token_revocations (F1, F5)"),
    ("web/app/security.py", "Хешування паролів bcrypt, обмеження частоти спроб входу (F1)"),
    ("web/app/task_manager.py", "Менеджер задач: контроль паралельності, виклик обчислювача (F3)"),
    ("web/app/api.py", "REST API: автентифікація, розв’язання, валідація, історія (F1–F5)"),
    ("web/app/views.py", "Серверний рендеринг сторінок (F1, F4, F5)"),
    ("web/wsgi.py", "Точка входу WSGI"),
    ("web/requirements.txt", "Залежності веб-застосунку"),
    ("web/Dockerfile", "Образ веб-застосунку"),
    ("web/app/templates/base.html", "Базовий шаблон сторінок"),
    ("web/app/templates/index.html", "Головна сторінка (F1, UC-1)"),
    ("web/app/templates/auth.html", "Сторінки реєстрації та входу (F1, UC-2, UC-3)"),
    ("web/app/templates/solve.html", "Сторінка розв’язання задач (F2–F4, UC-5–UC-10)"),
    ("web/app/templates/history.html", "Сторінка історії обчислень (F5, UC-11, UC-12)"),
    ("web/app/templates/history_detail.html", "Перегляд збереженого запису (F5, UC-11)"),
    ("web/app/templates/error.html", "Сторінка помилки"),
    ("web/app/static/js/mathjax-config.js", "Конфігурація MathJax"),
    ("web/app/static/js/app.js", "Клієнтська логіка: валідація, рекомендації, результати, графіки, історія (F1–F5)"),
    ("web/app/static/css/style.css", "Стилі інтерфейсу"),
    ("nginx/nginx.conf", "Зворотний проксі: TLS, заголовки безпеки, балансування обчислювального сервісу"),
    ("docker-compose.yml", "Розгортання системи однією командою"),
    ("tests/conftest.py", "Спільні фікстури тестів"),
    ("tests/helpers.py", "Допоміжні функції тестів"),
    ("tests/test_safe_parser.py", "Тести безпечного парсера"),
    ("tests/test_input_features.py", "Тести LaTeX-введення, позиції помилки, рекомендацій"),
    ("tests/test_numeric.py", "Тести числових методів"),
    ("tests/test_engine.py", "Тести обчислювального ядра"),
    ("tests/test_compute_api.py", "Тести HTTP-інтерфейсу обчислювача"),
    ("tests/test_web_api.py", "Тести веб-застосунку та REST API"),
    ("loadtest/load_test.py", "Навантажувальне тестування"),
    ("loadtest/smoke_check.py", "Наскрізна перевірка розгорнутого сервісу через HTTPS"),
    ("pages/bridge.py", "Браузерна версія (GitHub Pages): міст між JavaScript і обчислювальним ядром у Pyodide"),
    ("pages/pyworker.js", "Браузерна версія: Web Worker, що завантажує Pyodide, SymPy, NumPy і модулі compute/"),
    ("pages/static-api.js", "Браузерна версія: заміна REST API /api/v1, ліміт часу, історія в localStorage"),
    ("pages/history-page.js", "Браузерна версія: сторінка історії обчислень"),
    ("pages/build_pages.py", "Збирання браузерної версії в каталог docs/ для GitHub Pages"),
]


def _clone_with_text(proto, text: str):
    el = copy.deepcopy(proto)
    runs = el.findall(qn("w:r"))
    rpr = copy.deepcopy(runs[0].find(qn("w:rPr"))) if runs and runs[0].find(qn("w:rPr")) is not None else None
    for child in list(el):
        if child.tag != qn("w:pPr"):
            el.remove(child)
    r = OxmlElement("w:r")
    if rpr is not None:
        r.append(rpr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    el.append(r)
    return el


def build(out: Path = OUT):
    doc = Document(str(TEMPLATE))
    body = doc.element.body
    elems = [c for c in body if c.tag != qn("w:sectPr")]
    proto_head, proto_link, proto_file, proto_desc, proto_code = (copy.deepcopy(elems[i]) for i in (30, 31, 33, 34, 36))
    for el in elems[30:]:
        body.remove(el)
    for p in doc.paragraphs:
        t = p.text.strip()
        if "ГОЛОВЧЕНКО" in t:
            set_paragraph_text(p, f"_______  {F.SUPERVISOR}")
        elif t.startswith("“___”"):
            set_paragraph_text(p, f"“___” _________________ {F.YEAR} р.")
        elif t == "ТЕМА КУРСОВОЇ РОБОТИ":
            set_paragraph_text(p, F.TOPIC)
        elif "03.12" in t:
            set_paragraph_text(p, F.CIPHER_PT)
        elif "Ім’я ПРІЗВИЩЕ" in t:
            set_paragraph_text(p, f"____________ {F.SUPERVISOR}")
        elif t.startswith("Київ"):
            set_paragraph_text(p, f"Київ – {F.YEAR}")
    for tbl in doc.tables:
        for cell in (c for r in tbl.rows for c in r.cells):
            for p in cell.paragraphs:
                if "ПРІЗВИЩЕ" in p.text:
                    set_paragraph_text(p, f"____________ {F.STUDENT_SHORT}")
    sect = body.find(qn("w:sectPr"))
    add = sect.addprevious
    add(_clone_with_text(proto_head, "Посилання на репозиторій з повним текстом програмного коду"))
    add(_clone_with_text(proto_link, REPO_NOTE))
    lines = 0
    for rel, desc in FILES:
        path = F.ROOT / rel
        add(_clone_with_text(proto_file, ""))           # порожній рядок-відступ між файлами
        add(_clone_with_text(proto_file, f"Файл  {rel}"))
        add(_clone_with_text(proto_desc, f"Реалізація функціональної задачі: {desc}"))
        text = path.read_text(encoding="utf-8").replace("\t", "    ").rstrip("\n")
        for line in text.split("\n"):
            add(_clone_with_text(proto_code, line if line else " "))
            lines += 1
    doc.save(str(out))
    return out, lines


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
