"""Verify the B4 prospective archive: hash chain, missed weeks and late archives, in one line.

uv run python scripts/verify_archive.py DIR              # manifests already on disk (manifest_*.json)
uv run python scripts/verify_archive.py --releases       # download every predictions-* release's manifest (gh CLI)

Prints `chain ok N weeks; gaps: [..]; late: [..]` and exits 0, or `chain BROKEN ...` with each problem and exits 1.
A missed week is legal (it stays missing: no back-fill, see docs/growth/B4_PROSPECTIVE.md); a broken link is not.
A manifest that declares gap_weeks must declare exactly the weeks that are missing before it.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

_S = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("archive_predictions", _S / "archive_predictions.py")
assert _spec and _spec.loader
ap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ap)

REPO = "SpiliosDimakopoulos/fintwin"


def check(paths: list[Path]) -> dict:
    """Pure check over manifest files: problems, weeks, missed weeks and late archives."""
    ms = {json.loads(p.read_text(encoding="utf-8"))["week"]: json.loads(p.read_text(encoding="utf-8")) for p in paths}
    problems = ap.verify_chain(paths)
    weeks = sorted(ms)
    gaps: list[str] = []
    for prev, week in zip(weeks, weeks[1:], strict=False):
        missing = ap.weeks_between(prev, week)
        gaps += missing
        declared = ms[week].get("gap_weeks")
        if declared is not None and declared != missing:
            problems.append(f"{week}: declares gap_weeks {declared} but {missing} are missing")
    late = [w for w in weeks if ms[w].get("late")]
    return {"problems": problems, "weeks": weeks, "gaps": gaps, "late": late}


def summary(r: dict) -> str:
    head = "chain ok" if not r["problems"] else "chain BROKEN"
    line = f"{head} {len(r['weeks'])} weeks; gaps: {r['gaps']}; late: {r['late']}"
    return "\n".join([line, *(f"  - {p}" for p in r["problems"])])


def download_manifests(dest: Path, repo: str = REPO) -> list[Path]:
    tags = subprocess.run(
        ["gh", "api", "--paginate", f"repos/{repo}/releases?per_page=100", "--jq", ".[].tag_name"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    for tag in sorted(t for t in tags if t.startswith("predictions-")):
        d = dest / tag
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["gh", "release", "download", tag, "-R", repo, "-p", "manifest_*.json", "-D", str(d)], check=True
        )
    return sorted(dest.glob("*/manifest_*.json"))


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("dir", nargs="?", type=Path, help="folder with manifest_*.json (searched recursively)")
    a.add_argument("--releases", action="store_true", help="download the manifests of every predictions-* release")
    a.add_argument("--repo", default=REPO)
    args = a.parse_args(argv)
    if args.releases:
        paths = download_manifests(Path(tempfile.mkdtemp(prefix="b4-")), args.repo)
    elif args.dir:
        paths = sorted(args.dir.rglob("manifest_*.json"))
    else:
        a.error("give DIR or --releases")
    if not paths:
        print("chain BROKEN 0 weeks: no manifests found")
        return 1
    r = check(paths)
    print(summary(r))
    return 1 if r["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
