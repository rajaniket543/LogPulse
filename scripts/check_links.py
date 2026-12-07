"""Fail on relative links or images in tracked Markdown that point nowhere or at ignored files."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")


def ignored(path: Path) -> bool:
    return subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=ROOT).returncode == 0


def main() -> int:
    files = [ROOT / "README.md", *ROOT.glob("docs/*.md"), *ROOT.glob("reports/*.md"),
             *ROOT.glob("reports/*/*.md")]
    files = [f for f in files if not ignored(f)]
    total, bad = 0, []
    for file in files:
        for target in LINK_RE.findall(file.read_text(encoding="utf-8")):
            if "://" in target or target.startswith(("#", "mailto:")):
                continue
            total += 1
            path = (file.parent / target.split("#")[0]).resolve()
            if not path.exists():
                bad.append(f"{file.relative_to(ROOT)}: missing {target}")
            elif ignored(path):
                bad.append(f"{file.relative_to(ROOT)}: git-ignored {target}")
    print(f"checked {total} relative links in {len(files)} Markdown files")
    print("\n".join(bad) or "no broken links")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
