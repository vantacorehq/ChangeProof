#!/usr/bin/env bash
set -Eeuo pipefail

REPO="${CHANGEPROOF_REPO:-vantacorehq/ChangeProof}"
VERSION="${1:-v0.1.0}"
DESCRIPTION="Prove whether changed tests distinguish a code change from its base revision."
TOPICS=(
  python pytest testing test-quality regression-testing test-coverage
  mutation-testing git developer-tools software-quality continuous-integration
  quality-assurance test-automation cli test-engineering
)

command -v git >/dev/null || { echo "git is required" >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI (gh) is required" >&2; exit 1; }
gh auth status >/dev/null

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git init -b main
fi

if ! git remote get-url origin >/dev/null 2>&1; then
  if gh repo view "$REPO" >/dev/null 2>&1; then
    git remote add origin "https://github.com/${REPO}.git"
  else
    gh repo create "$REPO" --public --source=. --remote=origin --push
  fi
fi

if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  git add .
  git commit -m "Release ${VERSION}: initial ChangeProof implementation"
fi

git push -u origin HEAD:main

if ! git rev-parse -q --verify "refs/tags/${VERSION}" >/dev/null; then
  git tag -a "$VERSION" -m "ChangeProof ${VERSION}"
fi
git push origin "refs/tags/${VERSION}"

gh repo edit "$REPO" --description "$DESCRIPTION"
for topic in "${TOPICS[@]}"; do
  gh repo edit "$REPO" --add-topic "$topic"
done

if ! gh release view "$VERSION" --repo "$REPO" >/dev/null 2>&1; then
  gh release create "$VERSION" --repo "$REPO" --title "ChangeProof ${VERSION#v}" \
    --notes-file CHANGELOG.md
fi

echo "Published https://github.com/${REPO} at ${VERSION}"
