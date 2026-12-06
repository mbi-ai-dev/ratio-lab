#!/usr/bin/env bash
# Release: checks, `cz bump`, then push main and the tag (which runs release.yml).
#
#   scripts/release.sh            check, bump, show the changelog section, ask, push
#   scripts/release.sh --no-push  stop after the bump (push later with this script)
#   scripts/release.sh --yes      push without asking (no terminal, e.g. `! cmd` in Claude Code)
#
# If a release tag (vX.Y.Z) is already on main but not on origin, for example after
# --no-push, the script offers to push it instead of bumping again.
# Pushing the tag publishes the image to ghcr.io and creates the GitHub release.
set -euo pipefail

push=1
yes=0
for arg in "$@"; do
  case "$arg" in
    --no-push) push=0 ;;
    --yes) yes=1 ;;
    -h | --help) sed -n '2,10s/^# \{0,1\}//p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done
(( push || ! yes )) || { echo "--yes and --no-push exclude each other" >&2; exit 2; }

cd "$(git rev-parse --show-toplevel)"
die() { echo "release: $*" >&2; exit 1; }
step() { printf '\n== %s\n' "$*"; }

# ── preconditions ──────────────────────────────────────────────────────────────
[[ "$(git branch --show-current)" == main ]] || die "not on main"
[[ -z "$(git status --porcelain)" ]] || die "working tree not clean"
git fetch --quiet --tags origin main
[[ -z "$(git rev-list HEAD..origin/main)" ]] || die "main is behind origin/main: pull first"

# release tags on main's history that origin does not have
remote_tags=$(git ls-remote --tags --refs origin 'v*' | sed 's#.*refs/tags/##')
pending=()
for tag in $(git tag --merged HEAD --list 'v*' --sort=version:refname); do
  grep -qxF "$tag" <<<"$remote_tags" || pending+=("$tag")
done
(( ${#pending[@]} <= 1 )) || die "several unpushed release tags: ${pending[*]}"

# ── checks, as in .github/workflows/ci.yml ─────────────────────────────────────
step "checks"
uv sync --frozen --quiet
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
uv run pytest -q

# ── bump, unless a bumped release is waiting ───────────────────────────────────
if (( ${#pending[@]} == 1 )); then
  tag=${pending[0]}
  step "$tag is bumped but not on origin: no new bump"
else
  step "bump"
  uv run cz bump --yes
  tag="v$(uv run cz version --project)"
  [[ "$(git tag --points-at HEAD)" == *"$tag"* ]] || die "cz bump did not tag HEAD as $tag"
fi

step "changelog $tag"
awk -v head="## $tag " 'index($0, head) == 1 {on = 1; print; next} on && /^## / {exit} on' CHANGELOG.md

if (( ! push )); then
  step "not pushed (--no-push); run scripts/release.sh again to push $tag"
  exit 0
fi

step "push"
echo "This pushes main and $tag to origin. The tag runs release.yml: image on ghcr.io"
echo "and a GitHub release with the changelog section above."
if (( yes )); then
  answer=y
  echo "Push? yes (--yes)"
else
  read -r -p "Push? [y/N] " answer || answer=""  # no input (EOF): no push, not an error
fi
[[ "$answer" == [yY] ]] || { echo "not pushed"; exit 0; }
# the tags are lightweight, so --follow-tags would leave them behind: name the tag
git push --atomic origin main "refs/tags/$tag"
echo "pushed $tag: $(git remote get-url origin)"
