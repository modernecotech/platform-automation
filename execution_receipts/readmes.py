"""Write an offline catalogue of tracked README files, with links to each repository's main branch."""

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from .workspace import OWNERS


def tracked(repo):
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=repo).decode("utf-8")
    return sorted(
        {Path(name) for name in files.split("\0") if Path(name).name.lower().split(".")[0] == "readme"}
    )


def heading(path):
    """Two archived sourcing packets wrap the full Markdown document in a JSON string."""
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            if line.startswith('"# '):
                line = json.loads(line).splitlines()[0]
            title = re.match(r"^#\s+(.+)", line.strip())
            if title:
                return title[1].rstrip("# ").strip()
    return path.parent.name


def domain(path):
    folders = path.parts[:-1]
    if not folders:
        return "Overview"
    if folders[:2] == ("cities", "catalogue"):
        return "/".join(folders[:3])
    if folders[0] == "cities" or folders[:2] in (("docs", "design-engine"), ("docs", "archives")):
        return "/".join(folders[:2])
    return folders[0]


def catalogue(root):
    repos = {}
    for repo in ("cylinder_seal", *OWNERS):
        groups = defaultdict(list)
        paths = tracked(root / repo)
        if not paths:
            raise ValueError(f"No tracked READMEs in {repo}")
        for path in paths:
            title = heading(root / repo / path)
            title = re.sub(r"([\\\[\]*`<>])", r"\\\1", title)
            url = f"https://github.com/modernecotech/{repo}/blob/main/{quote(path.as_posix())}"
            groups[domain(path)].append(f"- [{title}]({url}) · `{path.as_posix()}`")
        repos[repo] = groups

    counts = {repo: sum(map(len, groups.values())) for repo, groups in repos.items()}
    lines = [
        "# Iraq national study and companion projects",
        "",
        (
            f"{sum(counts.values()):,} tracked READMEs across {len(repos)} repositories. "
            "Titles come from local files. Links open the corresponding paths on GitHub main."
        ),
        "",
        "Search by city, subject or directory. Archived and generated studies retain their own scope.",
        "",
    ]
    for repo, count in counts.items():
        lines.append(f"- [{repo}](#{repo.lower()}) · {count}")
    for repo, groups in repos.items():
        lines.extend(["", f"## {repo}", ""])
        ordered = sorted(
            groups, key=lambda name: (name != "Overview", name != "national", name.casefold())
        )
        anchors = {name: f"{repo.lower()}-{i}" for i, name in enumerate(ordered)}
        for name in ordered:
            lines.append(f"- [{name}](#{anchors[name]}) · {len(groups[name])}")
        for name in ordered:
            lines.extend(
                [
                    "",
                    f'<a id="{anchors[name]}"></a>',
                    "",
                    f"### {name}",
                    "",
                    *groups[name],
                    "",
                    f"[Back to {repo}](#{repo.lower()})",
                ]
            )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory containing all five sibling Git checkouts")
    args = parser.parse_args()
    try:
        sys.stdout.write(catalogue(args.root.resolve()))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Cannot build README index: {exc}\n")


if __name__ == "__main__":
    main()
