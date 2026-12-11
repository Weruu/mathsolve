"""Заповнення шаблону ч0: титульний аркуш, завдання, календарний план, анотація, відомість."""

from __future__ import annotations

import json
import sys
import os
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

import facts as F
from kr_lib import set_paragraph_text

TEMPLATE = Path(os.environ.get("KR_TEMPLATES", Path.home() / "Downloads")) / "КР_шаблон_ч0_Титул_завдання_2025.docx"
OUT = F.ROOT.parent / "Титул_завдання_анотація_КР_Мальцева_ІП-41.docx"

# Кількість аркушів (оцінка за макетом; уточнюється після відкриття документів у Word)
PAGES = {"task": 2, "tz": 17, "pz": 94, "pt": 77}

CALENDAR = [
    ("Вивчення рекомендованої літератури, аналіз предметної області та аналогів", "12.10.2026"),
    ("Розробка та погодження технічного завдання, прототипів екранних форм", "19.10.2026"),
    ("Моделювання бізнес-процесів (BPMN), діаграма варіантів використання", "26.10.2026"),
    ("Розробка функціональних і нефункціональних вимог", "30.10.2026"),
    ("Проєктування архітектури (C4, UML), обґрунтування засобів розробки", "06.11.2026"),
    ("Проєктування бази даних, розробка REST API та автентифікації", "16.11.2026"),
    ("Розробка обчислювального мікросервісу (парсер, SymPy, RK4, Ньютон, симплекс)", "27.11.2026"),
    ("Розробка веб-інтерфейсу (LaTeX, графіки, історія)", "02.12.2026"),
    ("Модульне, системне та навантажувальне тестування, виправлення помилок", "07.12.2026"),
    ("Контейнеризація, підготовка інсталяційної версії та інструкцій", "09.12.2026"),
    ("Оцінка якості коду, контрольний приклад", "10.12.2026"),
    ("Оформлення пояснювальної записки", "14.12.2026"),
    ("Подання КР на основний захист", "16.12.2026"),
]

GRAPHIC = [
    "Схеми бізнес-процесів (BPMN 2.0)",
    "Діаграма варіантів використання",
    "Діаграми архітектури C4 (контекст, контейнери, компоненти)",
    "Діаграми UML: послідовності, класів, пакетів, розгортання; ER-діаграма",
    "Схеми алгоритмів (розбір виразу, метод Рунге–Кутти, симплекс-метод)",
    "Екранні форми та результати тестування",
]

KEYWORDS = ("ВЕБ-СЕРВІС, МІКРОСЕРВІСНА АРХІТЕКТУРА, СИМВОЛЬНІ ОБЧИСЛЕННЯ, ЧИСЛОВІ МЕТОДИ, МЕТОД РУНГЕ–КУТТИ, "
            "МЕТОД НЬЮТОНА, СИМПЛЕКС-МЕТОД, SYMPY, FLASK, POSTGRESQL, DOCKER, NGINX")


def plural(n: int, one: str, few: str, many: str) -> str:
    """Узгодження числівника з іменником: 1 таблиця, 2 таблиці, 5 таблиць."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {few}"
    return f"{n} {many}"


def annotation(stats: dict) -> list[str]:
    return [
        f"Пояснювальна записка курсової роботи складається з п’яти розділів, містить "
        f"{plural(stats['tables_total'], 'таблицю', 'таблиці', 'таблиць')}, "
        f"{plural(stats['figures_total'], 'рисунок', 'рисунки', 'рисунків')}, "
        f"{plural(stats['sources'], 'джерело', 'джерела', 'джерел')} і 5 додатків – загалом "
        f"{plural(PAGES['pz'], 'сторінку', 'сторінки', 'сторінок')}.",
        "Курсова робота присвячена розробці веб-сервісу MathSolve для розв’язання символьних і числових "
        "математичних задач. Мета – підвищення доступності та прозорості обчислень для студентів і фахівців.",
        "У розділі 1 проаналізовано предметну область, аналоги та алгоритми, змодельовано бізнес-процеси. "
        "Розділ 2 містить варіанти використання та вимоги. У розділі 3 спроєктовано мікросервісну "
        "архітектуру (C4, UML), описано безпечний розбір виразів, методи Рунге–Кутти, Ньютона та симплекс-"
        f"метод. Розділ 4 присвячено метрикам якості, {F.coverage()['passed']} автотестам і навантажувальному тестуванню "
        "(100 користувачів). Розділ 5 описує розгортання в Docker Compose та роботу користувача.",
        "Рекомендовано додати адаптивний крок RK4, системи ОДУ та моніторинг доступності.",
    ]


def _replace_t(el, old: str, new: str) -> bool:
    for t in el.iter(qn("w:t")):
        if t.text and old in t.text:
            t.text = t.text.replace(old, new)
            return True
    return False


def _cell_set(tc, text: str):
    p = Paragraph(tc.find(qn("w:p")), None)
    set_paragraph_text(p, text)


def build(out: Path = OUT):
    stats = json.loads((F.ROOT / "docs" / "build" / "pz_stats.json").read_text(encoding="utf-8"))
    doc = Document(str(TEMPLATE))
    b = list(doc.element.body)
    P = lambda i: Paragraph(b[i], doc)

    # --- титульний аркуш
    t22 = b[22]
    rows = t22.findall(qn("w:tr"))
    _cell_set(rows[0].findall(qn("w:tc"))[1], f"«{F.TOPIC}»")
    r3 = rows[3].findall(qn("w:tc"))
    _cell_set(r3[1], F.GROUP)
    _cell_set(r3[2], F.STUDENT_FULL)
    _cell_set(rows[5].findall(qn("w:tc"))[1], F.SUPERVISOR)
    for ri in (7, 9):
        _cell_set(rows[ri].findall(qn("w:tc"))[1], "")
    set_paragraph_text(P(31), f"Київ – {F.YEAR}")

    # --- завдання
    _replace_t(b[41], "Максим ГОЛОВЧЕНКО", F.SUPERVISOR)
    set_paragraph_text(P(42), f"“___”_____________{F.YEAR} р.")
    _cell_set(b[46].find(".//" + qn("w:tc")), "Мальцевій Софії")
    t48 = b[48].findall(qn("w:tr"))
    _cell_set(t48[0].findall(qn("w:tc"))[1], F.TOPIC)
    _cell_set(t48[1].findall(qn("w:tc"))[1], "Поперешняк Світлана")
    set_paragraph_text(P(49), "2. Термін подання студентом роботи «16» грудня 2026 року")
    set_paragraph_text(P(50), "3. Вихідні дані до роботи: технічне завдання КПІ.ІП-41.045440.01.91")
    contents = ["Вступ. 1 Передпроєктне обстеження предметної області. 2 Аналіз вимог до програмного "
                "забезпечення.",
                "3 Конструювання та розробка програмного забезпечення. 4 Аналіз якості та тестування "
                "програмного забезпечення.",
                "5 Розгортання та супровід програмного забезпечення. Висновки. Список використаних джерел. "
                "Додатки."]
    for i, text in zip((52, 53, 54), contents):
        set_paragraph_text(P(i), text)
    for i, text in zip(range(56, 62), GRAPHIC):
        set_paragraph_text(P(i), f"{i - 55}) {text}")
    set_paragraph_text(P(64), "7. Дата видачі завдання «8» жовтня 2026 року")

    # --- календарний план
    cal = Table(b[66], doc)
    for ri, (name, date) in enumerate(CALENDAR, start=1):
        cells = cal.rows[ri].cells
        set_paragraph_text(cells[1].paragraphs[0], name)
        set_paragraph_text(cells[2].paragraphs[0], date)
    sig = Table(b[69], doc)
    set_paragraph_text(sig.rows[0].cells[3].paragraphs[0], F.STUDENT_SHORT)
    set_paragraph_text(sig.rows[2].cells[3].paragraphs[0], F.SUPERVISOR)

    # --- анотація
    texts = annotation(stats)
    for i, text in zip((71, 72, 73, 74), texts):
        set_paragraph_text(P(i), text)
    for i in (75, 76):
        b[i].getparent().remove(b[i])
    set_paragraph_text(P(77), f"КЛЮЧОВІ СЛОВА: {KEYWORDS}.")
    length = len(" ".join(texts))

    # --- відомість
    sheet = Table(b[80], doc)
    data = [("1", "А4", "", "Завдання на курсову роботу", str(PAGES["task"])),
            ("2", "А4", F.CIPHER_TZ, "Технічне завдання", str(PAGES["tz"])),
            ("3", "А4", F.CIPHER_PZ, "Пояснювальна записка", str(PAGES["pz"])),
            ("4", "А4", F.CIPHER_PT, "Текст програми", str(PAGES["pt"]))]
    for ri, row in enumerate(data, start=2):
        for ci, value in enumerate(row):
            set_paragraph_text(sheet.rows[ri].cells[ci].paragraphs[0], value)
    doc.save(str(out))
    return out, length


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT))
