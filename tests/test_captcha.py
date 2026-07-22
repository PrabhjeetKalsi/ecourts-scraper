"""Smoke test for the ddddocr captcha solver against real captured samples.

Fixtures live in ../samples/. A file named `<answer>.png` (6-char stem) encodes
its ground-truth answer so we can measure real decode accuracy; other `captcha_*.png`
files are only checked for output shape (6 alphanumeric chars).

Run: python -m pytest tests/test_captcha.py -v   (or just: python tests/test_captcha.py)
"""

from __future__ import annotations

import re
from pathlib import Path

from ecourts_scraper.captcha import DdddocrSolver, looks_valid

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
_LABEL_RE = re.compile(r"^[a-z0-9]{6}$")


def _labeled_samples():
    """Yield (png_path, expected_answer) for fixtures whose stem is a 6-char label."""
    for png in sorted(SAMPLES.glob("*.png")):
        if _LABEL_RE.match(png.stem):
            yield png, png.stem


def test_solver_imports_and_runs():
    solver = DdddocrSolver()
    any_png = next(iter(sorted(SAMPLES.glob("*.png"))), None)
    assert any_png is not None, "no captcha samples present"
    out = solver.solve(any_png.read_bytes())
    assert isinstance(out, str)


def test_output_shape_is_valid_captcha():
    solver = DdddocrSolver()
    for png in sorted(SAMPLES.glob("*.png")):
        out = solver.solve(png.read_bytes())
        assert looks_valid(out), f"{png.name}: expected 6 alphanumeric chars, got {out!r}"


def test_known_answer_accuracy():
    """The labeled fixture(s) must decode exactly — anchors real OCR accuracy."""
    solver = DdddocrSolver()
    labeled = list(_labeled_samples())
    assert labeled, "no labeled fixtures (name a sample '<answer>.png')"
    for png, expected in labeled:
        got = solver.solve(png.read_bytes()).lower()
        assert got == expected, f"{png.name}: expected {expected!r}, got {got!r}"


if __name__ == "__main__":
    solver = DdddocrSolver()
    for png in sorted(SAMPLES.glob("*.png")):
        print(f"{png.name:20s} -> {solver.solve(png.read_bytes())!r}")
