"""Fails when code, tests, or UI text use a term GLOSSARY.md says to avoid.

Every `_Avoid_:` term is banned, except the few that also carry a second, legitimate
meaning in code (listed in DUAL_MEANING). Identifiers are split on camelCase, snake_case,
and kebab-case, so `#suggestions` and `test_no_suggestion` are both caught.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("src", "tests", "scripts")
SUFFIXES = {".py", ".js", ".html", ".css", ".ps1", ".sh", ".cmd"}

# Avoided as names for a glossary concept, but also ordinary words for something else.
DUAL_MEANING = {
    "export": "the verb and the API call, not the name of the UVTT file",
    "tile": "a grid size that tiles the image exactly",
    "accept": "accepting a dialog or an input format",
    "gate": "export gating on sign-off",
    "scale": "the canvas zoom factor",
    "line of sight": "the UVTT `line_of_sight` field",
}


def avoided_terms(glossary: str) -> list[str]:
    terms = []
    for line in glossary.splitlines():
        if line.startswith("_Avoid_:"):
            terms += [t.strip().lower() for t in line.split(":", 1)[1].split(",") if t.strip()]
    return [t for t in terms if t not in DUAL_MEANING]


def words(text: str) -> str:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.sub(r"[_\-./#]", " ", text).lower()


def find_violations(root: Path) -> list[str]:
    terms = avoided_terms((root / "GLOSSARY.md").read_text(encoding="utf-8"))
    patterns = {t: re.compile(rf"\b{re.escape(t)}s?\b") for t in terms}
    found = []
    for folder in SCANNED:
        for path in sorted((root / folder).rglob("*")):
            if path.suffix not in SUFFIXES or path.name == Path(__file__).name:
                continue
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), 1):
                split = words(line)
                for term, pattern in patterns.items():
                    if pattern.search(split):
                        where = path.relative_to(root)
                        found.append(f"{where}:{number}: avoided term '{term}': {line.strip()}")
    return found


def main() -> int:
    violations = find_violations(ROOT)
    for violation in violations:
        print(violation)
    if violations:
        print("Use the glossary term instead (see GLOSSARY.md).")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
