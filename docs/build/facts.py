"""Фактичні дані для документів КР, зчитані з результатів вимірювань (docs/evidence)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs" / "evidence"
DIAGRAMS = ROOT / "docs" / "diagrams" / "png"
SHOTS = ROOT / "docs" / "screenshots"
BPMN = ROOT / "docs" / "bpmn"
PROTOTYPES = ROOT / "docs" / "prototypes"

STUDENT = "Мальцева Софія"
STUDENT_FULL = "Мальцева Софія"
STUDENT_SHORT = "Софія МАЛЬЦЕВА"
GROUP = "ІП-41"
SUPERVISOR = "Світлана ПОПЕРЕШНЯК"
TOPIC = "Веб-сервіс для розв’язання математичних задач"
CIPHER_TZ = "КПІ.ІП-41.045440.01.91"
CIPHER_PZ = "КПІ.ІП-41.045440.02.81"
CIPHER_PT = "КПІ.ІП-41.045440.03.12"
YEAR = "2026"


def load(name: str) -> dict:
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def coverage() -> dict:
    """Покриття за модулями з pytest_report.txt."""
    text = (EVIDENCE / "pytest_report.txt").read_text(encoding="utf-8")
    rows = {}
    for m in re.finditer(r"^(\S+\.py)\s+(\d+)\s+(\d+)\s+(\d+)%", text, re.M):
        rows[m.group(1).replace("\\", "/")] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
    total = re.search(r"^TOTAL\s+(\d+)\s+(\d+)\s+(\d+)%", text, re.M)
    passed = re.search(r"(\d+) passed", text)
    return {"modules": rows, "total": tuple(int(x) for x in total.groups()), "passed": int(passed.group(1))}


def radon_cc() -> dict:
    text = (EVIDENCE / "radon_cc.txt").read_text(encoding="utf-8")
    grades = {g: len(re.findall(rf" - {g} \(", text)) for g in "ABCDEF"}
    blocks = int(re.search(r"(\d+) blocks", text).group(1))
    avg = float(re.search(r"Average complexity: \w \(([\d.]+)\)", text).group(1))
    worst = []
    module = None
    for line in text.splitlines():
        if line and not line.startswith(" "):
            module = line.strip().replace("\\", "/")
        m = re.match(r"\s+[FMC] \d+:\d+ (\S+) - ([C-F]) \((\d+)\)", line)
        if m:
            worst.append((module, m.group(1), m.group(2), int(m.group(3))))
    return {"grades": grades, "blocks": blocks, "avg": avg, "worst": worst}


def radon_mi() -> list[tuple[str, str, float]]:
    out = []
    for line in (EVIDENCE / "radon_mi.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"(\S+) - (\w) \(([\d.]+)\)", line.strip())
        if m:
            out.append((m.group(1).replace("\\", "/"), m.group(2), float(m.group(3))))
    return out


def radon_raw() -> dict:
    text = (EVIDENCE / "radon_raw.txt").read_text(encoding="utf-8")
    total = text.split("** Total **")[1]
    get = lambda k: int(re.search(rf"{k}: (\d+)", total).group(1))
    return {k: get(k) for k in ("LOC", "LLOC", "SLOC", "Comments", "Blank")}


def load_tests() -> dict:
    names = {
        "baseline": "load_test_baseline.json",
        "u100_r2": "load_test_100users_2replicas.json",
        "u100_r4": "load_test_100users_4replicas.json",
        "stress_r2": "load_test_stress.json",
        "stress_r4": "load_test_stress_4replicas.json",
    }
    out = {}
    for key, f in names.items():
        d = load(f)
        ok = d["status_counts"].get("200", 0)
        d["ok"] = ok
        d["throughput"] = ok / d["duration_s"]
        out[key] = d
    return out


def fmt(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")

REPO_URL = "https://github.com/Weruu/mathsolve"
PAGES_URL = "https://weruu.github.io/mathsolve/"
