# SPDX-FileCopyrightText: 2027 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""The images of the first blog post (blog/same-exam-different-marks.md):
HTML pages with inline SVG, rendered to PNG by headless Chrome (macOS).

    python3 blog/images/make.py blog/images <folder for the HTML pages>

The numbers come from experiments/feasibility/GPU-RESULTS.md, the parity
results in experiments/parity-core*/RESULTS.md and Pape et al. (2026)."""

import subprocess
import sys
from pathlib import Path

OUT = Path(sys.argv[1])
WORK = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, NEUTRAL = "#257de0", "#f47230", "#d4d4d4"
FONT = "-apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif"


def page(name, width, height, svg):
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;background:#fff}} svg{{display:block;font-family:{FONT}}}
</style></head><body><svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"
viewBox="0 0 {width} {height}">{svg}</svg></body></html>"""
    src = WORK / f"{name}.html"
    src.write_text(html)
    subprocess.run(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            "--force-device-scale-factor=2",
            f"--screenshot={OUT / (name + '.png')}",
            src.as_uri(),
        ],
        check=True,
        capture_output=True,
    )


def t(x, y, s, size=15, color=TEXT, weight="normal", anchor="start"):
    s = s.replace("&", "&amp;").replace("<", "&lt;")
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{s}</text>'
    )


def lines(x, y, rows, size=15, color=TEXT2, anchor="start", gap=1.45):
    return "".join(
        t(x, y + i * size * gap, r, size, color, anchor=anchor)
        for i, r in enumerate(rows)
    )


# 1. The headline numbers.
W, H = 1200, 430
s = t(W / 2, 62, "The exam room changes the mark", 32, weight="bold", anchor="middle")
stats = [
    (
        "16.6",
        "points",
        [
            "how far one model's score moved",
            "between five inference engines,",
            "same questions and settings",
        ],
    ),
    (
        "1 in 3",
        "papers",
        ["that ran models themselves", "said which engine they used", "(820 of 2,257)"],
    ),
    (
        "91%",
        "of answers",
        [
            "worded differently across ten",
            "identical runs of 500 maths",
            "questions on one engine",
        ],
    ),
]
for i, (big, unit, rows) in enumerate(stats):
    x = 200 + i * 400
    s += t(x, 190, big, 76, BLUE, "bold", "middle")
    s += t(x, 232, unit, 21, TEXT, anchor="middle")
    s += lines(x, 285, rows, 17, anchor="middle")
s += t(
    W / 2,
    410,
    "Sources: Pape et al. (2026); hermeval's GPU experiments (vLLM, RTX 4090, Qwen2.5-1.5B, GSM8K).",
    13,
    TEXT2,
    anchor="middle",
)
page("01-numbers", W, H, s)


# 2. Ten identical runs of 500 questions (7B on vLLM).
def waffle(x0, y0, counts, cell=17):
    out, colors = "", []
    for color, n in counts:
        colors += [color] * n
    for k, color in enumerate(colors):
        r, c = divmod(k, 25)
        out += (
            f'<rect x="{x0 + c * cell}" y="{y0 + r * cell}" width="{cell - 3}" '
            f'height="{cell - 3}" rx="3" fill="{color}"/>'
        )
    return out


W, H = 1100, 640
s = t(
    40,
    50,
    "The same 500 maths questions, asked ten times. Nothing was changed.",
    26,
    weight="bold",
)
s += t(40, 80, "Each square is one question.", 16, TEXT2)
for x, title, sub, counts in [
    (40, "Default settings", "score 90.2%", [(NEUTRAL, 79), (BLUE, 391), (ORANGE, 30)]),
    (600, "Deterministic mode switched on", "score 88.8%", [(NEUTRAL, 500)]),
]:
    s += t(x, 130, title, 20, weight="bold") + t(x, 155, sub, 15, TEXT2)
    s += waffle(x, 172, counts)
legend = [
    (NEUTRAL, "the same answer, word for word, all ten times"),
    (BLUE, "worded differently in some run, but right or wrong never changed"),
    (ORANGE, "right in one run, wrong in another"),
]
for i, (color, label) in enumerate(legend):
    y = 540 + i * 26
    s += (
        f'<rect x="40" y="{y - 13}" width="15" height="15" rx="3" fill="{color}"/>'
        + t(64, y, label, 15)
    )
s += t(600, 540, "Default settings: 79 unchanged, 391 reworded, 30 flipped.", 15, TEXT)
s += t(
    600,
    566,
    "vLLM, Qwen2.5-7B-Instruct, RTX 4090, GSM8K, 32 questions at a time.",
    13,
    TEXT2,
)
page("01-ten-runs", W, H, s)


# 3. Answers worded differently across ten identical runs.
rows = [
    ("vLLM, 1.5B model", 90.8),
    ("vLLM, 7B model", 84.2),
    ("SGLang, 1.5B model", 79.6),
    ("SGLang, 7B model", 78.4),
]
W, H = 1100, 560
x0, x1, top = 230, 1000, 150
scale = (x1 - x0) / 100
s = t(
    40,
    50,
    "Share of answers worded differently across ten identical runs",
    25,
    weight="bold",
)
s += t(40, 80, "500 maths questions, 32 at a time, RTX 4090", 16, TEXT2)
for i, (color, label) in enumerate(
    [(ORANGE, "default settings"), (BLUE, "deterministic mode on")]
):
    x = 40 + i * 200
    s += f'<rect x="{x}" y="{107}" width="15" height="15" rx="3" fill="{color}"/>' + t(
        x + 23, 120, label, 15
    )
for v in (0, 25, 50, 75, 100):
    x = x0 + v * scale
    s += (
        f'<line x1="{x}" y1="{top - 10}" x2="{x}" y2="{top + 4 * 80}" stroke="{GRID}"/>'
    )
    s += t(x, top + 4 * 80 + 22, f"{v}%", 14, TEXT2, anchor="middle")
for i, (label, value) in enumerate(rows):
    y = top + i * 80
    s += t(x0 - 16, y + 33, label, 16, anchor="end")
    s += f'<rect x="{x0}" y="{y}" width="{value * scale}" height="24" rx="4" fill="{ORANGE}"/>'
    s += t(x0 + value * scale + 10, y + 18, f"{value:.1f}%", 15)
    s += f'<rect x="{x0}" y="{y + 28}" width="5" height="24" rx="2" fill="{BLUE}"/>'
    s += t(x0 + 14, y + 46, "0%", 15)
s += t(
    40,
    H - 14,
    "Qwen2.5-1.5B and 7B Instruct on GSM8K; hermeval's GPU experiments.",
    13,
    TEXT2,
)
page("01-answers-changed", W, H, s)


# 4. hermeval and lm-evaluation-harness.
bench = [
    ("ARC-Challenge", 1172, 29.52),
    ("GSM8K", 1319, 34.65),
    ("MMLU", 14042, 47.74),
    ("Winogrande", 1267, 56.43),
    ("TruthfulQA MC1", 817, 25.46),
    ("TruthfulQA MC2", 817, 39.74),
]
W, H = 1150, 560
x0, base, top = 90, 440, 150
scale = (base - top) / 60
s = t(40, 50, "Same model, two tools, the same score", 25, weight="bold")
s += t(40, 80, "and the same verdict on every one of 18,617 questions", 16, TEXT2)
for i, (color, label) in enumerate(
    [(NEUTRAL, "lm-evaluation-harness"), (BLUE, "hermeval")]
):
    x = 40 + i * 230
    s += f'<rect x="{x}" y="{107}" width="15" height="15" rx="3" fill="{color}"/>' + t(
        x + 23, 120, label, 15
    )
for v in (0, 20, 40, 60):
    y = base - v * scale
    s += f'<line x1="{x0}" y1="{y}" x2="{W - 30}" y2="{y}" stroke="{GRID}"/>' + t(
        x0 - 12, y + 5, f"{v}%", 14, TEXT2, anchor="end"
    )
step = (W - 30 - x0) / len(bench)
for i, (name, n, score) in enumerate(bench):
    cx = x0 + step * (i + 0.5)
    h = score * scale
    s += f'<rect x="{cx - 46}" y="{base - h}" width="44" height="{h}" rx="4" fill="{NEUTRAL}"/>'
    s += f'<rect x="{cx + 2}" y="{base - h}" width="44" height="{h}" rx="4" fill="{BLUE}"/>'
    s += t(cx, base - h - 10, f"{score:.2f}%", 15, anchor="middle")
    s += t(cx, base + 26, name, 15, anchor="middle") + t(
        cx, base + 46, f"{n:,} questions", 13, TEXT2, anchor="middle"
    )
s += t(
    40,
    H - 14,
    "Qwen2.5-0.5B on hermeval's transformers reference engine (CPU, fp32); hermeval's parity results.",
    13,
    TEXT2,
)
page("01-parity", W, H, s)


# 5. The four levels.
levels = [
    (
        "Declared",
        ["Everything is written down: model,", "program, questions, settings."],
    ),
    (
        "Verified",
        ["Key facts checked, not trusted: the", "model loaded, questions, prompt."],
    ),
    ("Hermetic", ["The room is sealed, and every", "question asked twice matched."]),
    ("Reproduced", ["A second computer gave the same", "answers, letter for letter."]),
]
shades = ["#c9ddf6", "#8fbbee", "#4e97e6", "#1f63b5"]
W, H = 1200, 600
s = t(40, 50, "Every result says how sealed its exam room was", 26, weight="bold")
s += t(
    40,
    80,
    "Each step adds checks to the one before. None says a score is good, only what produced it.",
    16,
    TEXT2,
)
for i, ((name, rows), shade) in enumerate(zip(levels, shades)):
    x, y = 40 + i * 285, 460 - i * 100
    ink = "#ffffff" if i >= 2 else TEXT
    s += f'<rect x="{x}" y="{y}" width="270" height="124" rx="12" fill="{shade}"/>'
    s += t(x + 18, y + 38, f"{i + 1}   {name}", 21, ink, "bold")
    s += lines(x + 18, y + 72, rows, 13.5, ink, gap=1.5)
page("01-levels", W, H, s)
print("written to", OUT)
