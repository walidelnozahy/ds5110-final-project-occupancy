from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import pypandoc
import typst

SECTIONS_DIR = Path("reports/sections")
METRICS_PATH = Path("results/metrics.json")
OUT_PDF = Path("reports/final_report.pdf")
MAX_WORDS = 2500

SECTION_FILES = [
    "1-motivation.md",
    "2-data.md",
    "3-methods.md",
    "4-results.md",
    "5-september.md",
    "6-limits.md",
    "7-contributions.md",
]


def _flatten(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(_flatten(v, key))
        else:
            out[key] = v
    return out


def _fill_placeholders(text: str, flat: dict[str, Any]) -> str:
    missing: list[str] = []

    def repl(match: re.Match[str]) -> str:
        key, _, spec = match.group(1).strip().partition(":")
        if key not in flat:
            missing.append(key)
            return match.group(0)
        val = flat[key]
        if spec:
            return format(val, spec)
        if isinstance(val, float):
            return f"{val:.3f}"
        return str(val)
    filled = re.sub(r"\{\{([^}]+)\}\}", repl, text)
    if missing:
        raise KeyError(
            "Missing {{...}} placeholder keys in results/metrics.json: "
            + ", ".join(sorted(set(missing)))
        )
    return filled


def _count_body_words(md: str) -> int:
    cleaned = re.sub(r"```.*?```", " ", md, flags=re.DOTALL)
    cleaned = re.sub(r"(?m)^\s*\|.*\|.*$", " ", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", cleaned)
    cleaned = re.split(r"(?mi)^#{1,3}\s+references\b", cleaned)[0]
    cleaned = re.sub(r"`[^`]+`", " ", cleaned)
    cleaned = re.sub(r"(?m)^#+\s*", " ", cleaned)
    return len(re.findall(r"\b[\w'-]+\b", cleaned))


def main() -> None:
    if not METRICS_PATH.exists():
        sys.exit(f"ERROR: Missing {METRICS_PATH}")

    flat_metrics = _flatten(json.loads(METRICS_PATH.read_text(encoding="utf-8")))

    parts: list[str] = []
    for name in SECTION_FILES:
        p = SECTIONS_DIR / name
        if not p.exists():
            sys.exit(f"ERROR: Missing section file {p}")
        parts.append(p.read_text(encoding="utf-8").strip())

    combined = "\n\n".join(parts)
    filled = _fill_placeholders(combined, flat_metrics)

    word_count = _count_body_words(filled)
    print(f"Report body word count: {word_count} / {MAX_WORDS}")
    if word_count > MAX_WORDS:
        sys.exit(f"ERROR: Body word count ({word_count}) exceeds limit ({MAX_WORDS}).")

    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    typst_src = pypandoc.convert_text(
        filled,
        to="typst",
        format="markdown",
        extra_args=["--standalone"],
    )
    with tempfile.NamedTemporaryFile(mode="w", suffix=".typ", encoding="utf-8", delete=True, dir=".") as tmp:
        tmp.write(typst_src)
        tmp.flush()
        typst.compile(tmp.name, output=str(OUT_PDF))

    print(f"Built {OUT_PDF}")


if __name__ == "__main__":
    main()
