#!/usr/bin/env python3
"""Anonymised copy of the repository for double-blind review, on the branch `review`.

    scripts/review_branch.py              build from main, check, commit, push
    scripts/review_branch.py --no-push    build, check and commit only
    scripts/review_branch.py --test       also run the test suite on the copy
    scripts/review_branch.py --out DIR    only write the copy to DIR (no commit)

The copy is main without its history: files reviewers do not need are left out, names of
people, institutions, hosts and accounts are replaced, and the build fails if any of them
is still found. Each run adds one commit by "Anonymous" on top of `review` (no commit if
nothing changed), so Anonymous GitHub (anonymous.4open.science), set to follow that branch,
updates itself.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BRANCH = "review"
AUTHOR = {
    "GIT_AUTHOR_NAME": "Anonymous",
    "GIT_AUTHOR_EMAIL": "anonymous@example.invalid",
    "GIT_COMMITTER_NAME": "Anonymous",
    "GIT_COMMITTER_EMAIL": "anonymous@example.invalid",
}

# not needed for review, or identifying through what they describe
DROP = [
    "deploy",
    "CHANGELOG.md",
    "docs/paper.md",
    "docs/plain-language.md",
    "docs/plain-language.de.md",
    "docs/publication.md",
    ".github/workflows/release.yml",
    "scripts/release.sh",
    "scripts/review_branch.py",
]

# README sections (level 2 headings) left out: hosting, releases
README_DROP = {"Run with containers", "fly.io", "Continuous integration", "Commits and releases"}

# applied in order to every text file; longer and more specific patterns first
REPLACE: list[tuple[str, str]] = [
    (r"^# vfgh-llm-bench: ratio-lab$", "# court-bench"),
    (r"Copyright \(c\) (\d{4}) .*", r"Copyright (c) \1 Anonymous"),
    (r'    assert "SIRTFI" not in html\n', ""),
    (r"https://github\.com/mbi-ai-dev/[\w.-]+", "https://anonymous.4open.science"),
    (r"ghcr\.io/mbi-ai-dev/academic-ai-bridge", "ghcr.io/anonymous/ai-bridge"),
    (r"ghcr\.io/mbi-ai-dev/[\w.-]+", "ghcr.io/anonymous/bench"),
    (r"(github\.com/)?mbi-ai-dev/academic-ai-bridge", "ai-bridge"),
    (r"ratio-lab\.mbi-ai\.dev", "bench.example.org"),
    (r"mbi-ai\.dev", "example.org"),
    (r"mbi-ai-dev", "anonymous"),
    (r"MBI GPUs", "own GPUs"),
    (r"\bMBI\b", "our institute"),
    (r"academic-ai-bridge", "ai-bridge"),
    (r"AAI_BRIDGE", "AI_BRIDGE"),
    (r"AAI bridge", "AI bridge"),
    (r"University of Vienna u:ai", "a university AI platform"),
    (r"members of the University of Vienna", "members of some universities"),
    (r"University of Vienna", "the university"),
    (r"Universität Wien", "Universität"),
    (r"Uni Wien", "university"),
    (r"bridge-univie", "bridge-uni"),
    (r"\bunivie\b", "uni"),
    (r"UAI_API_KEY", "UNIAI_API_KEY"),
    (r"u:ai", "uni-ai"),
    (r"\buai\b", "uniai"),
    (r"vfgh-law-bench", "bench-app"),
    (r"vfgh-llm-bench", "court-bench"),
    (r"vfgh-bench", "bench-app"),
    (r"ratio-lab", "court-bench"),
    (r"CERN Application Portal", "the identity provider's portal"),
    (r"https://application-portal\.web\.cern\.ch", "https://idp.example.org"),
    (r"https://auth\.cern\.ch/auth/realms/cern", "https://idp.example.org/realms/x"),
    (r"\(e\.g\. CERN SSO\)", "(e.g. an SSO)"),
    (r"CERN SSO works", "an institutional SSO works"),
    (r"CERN SSO", "an institutional SSO"),
    (r"run by CERN", "run by a research organisation"),
]

# none of these may be left in the copy (case-insensitive)
FORBIDDEN = [
    r"dietrich",
    r"\bliko\b",
    r"oeaw",
    r"mbi-ai",
    r"\bMBI\b",
    r"\bCERN\b",
    r"univie",
    r"uni(versität)? wien",
    r"university of vienna",
    r"\bu:ai\b",
    r"\buai\b",
    r"\bZID\b",
    r"ratio-lab",
    r"vfgh-bench",
    r"vfgh-llm-bench",
    r"vfgh-law-bench",
    r"academic-ai-bridge",
    r"edugain",
    r"sirtfi",
]


def run(*cmd: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    out = subprocess.run(
        cmd,
        cwd=cwd,
        env={**os.environ, **(env or {})},
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def readme(text: str) -> str:
    out, keep = [], True
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            keep = line[3:].strip() not in README_DROP
        if keep:
            out.append(line)
    text = "".join(out)
    # the document table and the remark on old names point at files left out
    text = re.sub(r"^\| \[docs/(paper|plain-language|publication)\.md\].*\n", "", text, flags=re.M)
    text = re.sub(r" The repository, image and fly apps keep\ntheir old names;.*\n", "\n", text)
    text = text.replace(" and `docs/publication.md`", "")
    text = text.replace(", see *Commits and releases*", "")
    return text


def build(ref: str, root: Path, dest: Path) -> None:
    archive = subprocess.run(
        ["git", "archive", "--format=tar", ref], cwd=root, check=True, capture_output=True
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)
    for path in DROP:
        target = dest / path
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)
    patterns = [(re.compile(p, re.M), r) for p, r in REPLACE]
    for file in sorted(p for p in dest.rglob("*") if p.is_file()):
        try:
            text = file.read_text()
        except UnicodeDecodeError:
            continue  # images
        new = readme(text) if file == dest / "README.md" else text
        for pattern, replacement in patterns:
            new = pattern.sub(replacement, new)
        if new != text:
            file.write_text(new)


def leftovers(dest: Path) -> list[str]:
    found = []
    pattern = re.compile("|".join(FORBIDDEN), re.I)
    for file in sorted(p for p in dest.rglob("*") if p.is_file()):
        rel = file.relative_to(dest)
        if pattern.search(str(rel)):
            found.append(f"{rel}: in the path")
        try:
            lines = file.read_text().splitlines()
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(lines, 1):
            if m := pattern.search(line):
                found.append(f"{rel}:{n}: {m.group(0)!r} in {line.strip()[:100]}")
    return found


def commit(root: Path, dest: Path, ref: str) -> str | None:
    """Commit the copy on top of `review`; None if nothing changed."""
    source = run("git", "rev-parse", "--short", ref, cwd=root)
    with tempfile.TemporaryDirectory() as tmp:
        env = {**AUTHOR, "GIT_INDEX_FILE": str(Path(tmp) / "index"), "GIT_WORK_TREE": str(dest)}
        run("git", "add", "--all", ".", cwd=dest, env={**env, "GIT_DIR": str(root / ".git")})
        tree = run("git", "write-tree", cwd=root, env=env)
    parent = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{BRANCH}"],
        cwd=root,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if parent and run("git", "rev-parse", f"{parent}^{{tree}}", cwd=root) == tree:
        return None
    # the message does not name the source commit: its id would lead to the original
    args = ["git", "commit-tree", tree, "-m", "Anonymised snapshot for review"]
    if parent:
        args += ["-p", parent]
    new = run(*args, cwd=root, env=AUTHOR)
    run("git", "update-ref", f"refs/heads/{BRANCH}", new, cwd=root)
    print(f"{BRANCH}: {new[:7]} (from {ref} {source})")
    return new


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default="main", help="commit to anonymise (default: main)")
    parser.add_argument("--no-push", action="store_true", help="do not push the branch")
    parser.add_argument("--test", action="store_true", help="run the tests on the copy")
    parser.add_argument("--out", type=Path, help="only write the copy here")
    args = parser.parse_args()
    root = Path(run("git", "rev-parse", "--show-toplevel"))

    with tempfile.TemporaryDirectory() as tmp:
        dest = args.out or Path(tmp) / "copy"
        dest.mkdir(parents=True, exist_ok=True)
        if any(dest.iterdir()):
            print(f"{dest} is not empty", file=sys.stderr)
            return 1
        build(args.ref, root, dest)
        if found := leftovers(dest):
            print("identifying text left in the copy:", *found, sep="\n  ", file=sys.stderr)
            return 1
        print("copy checked: no identifying text found")
        if args.test:
            subprocess.run(["uv", "run", "--frozen", "pytest", "-q", "-x"], cwd=dest, check=True)
            shutil.rmtree(dest / ".venv", ignore_errors=True)
            for cache in [".pytest_cache", ".mypy_cache", ".ruff_cache"]:
                shutil.rmtree(dest / cache, ignore_errors=True)
            for pyc in list(dest.rglob("__pycache__")):
                shutil.rmtree(pyc)
        if args.out:
            return 0
        commit(root, dest, args.ref)
    if not args.no_push:
        subprocess.run(["git", "push", "origin", f"refs/heads/{BRANCH}"], cwd=root, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
