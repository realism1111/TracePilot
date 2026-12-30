import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_relative_paths():
    for doc in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
            if "://" in link or link.startswith("#"):
                continue
            target = (doc.parent / link.split("#")[0]).resolve()
            assert target.is_relative_to(ROOT) and target.exists(), (doc, link)
