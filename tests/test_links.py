"""Every link to a heading inside this repository must reach a heading that exists."""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BLOB = "https://github.com/iceroot-network/programs/blob/prod/"


def slug(heading):
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


def anchors(path):
    found, fenced = set(), False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            fenced = not fenced
        match = None if fenced else re.match(r"#{1,6}\s+(.*)", line)
        if match:
            found.add(slug(match.group(1)))
    return found


class Links(unittest.TestCase):
    def check(self, source, target, fragment, failures):
        path = (source.parent / target).resolve() if target else source
        if not path.is_file() or path.suffix != ".md":
            return
        if fragment not in anchors(path):
            failures.append(f"{source.relative_to(REPO)} -> {target}#{fragment}")

    def test_markdown_anchors_resolve(self):
        failures = []
        for source in sorted(REPO.rglob("*.md")):
            if ".git" in source.parts:
                continue
            for target, fragment in re.findall(r"\]\(([^)#\s]*)#([^)\s]+)\)", source.read_text(encoding="utf-8")):
                if not re.match(r"[a-z]+:", target):
                    self.check(source, target, fragment, failures)
        self.assertEqual(failures, [])

    def test_program_rules_links_resolve(self):
        failures = []
        for path in sorted(REPO.glob("programs/**/*.json")):
            url = json.loads(path.read_text(encoding="utf-8"))["rules"]
            if url.startswith(BLOB):
                target, _, fragment = url[len(BLOB):].partition("#")
                self.check(REPO / target, "", fragment, failures) if fragment else None
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
