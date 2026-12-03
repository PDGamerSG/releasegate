#!/usr/bin/env bash
# Rejects AI-tool attribution in commit messages, pull request text and added lines.
# The owner requires that nothing in this repository credits an AI tool; see
# docs/BUILD_GUIDE.md section 7.
#
# Usage:
#   scripts/check_attribution.sh message <file>       check a commit message file
#   scripts/check_attribution.sh text                 check text on stdin
#   scripts/check_attribution.sh range <base> <head>  check commits and added lines
set -euo pipefail

AI='(claude|anthropic|chatgpt|openai|copilot|cursor|codex|gemini)'
PATTERN="co-authored-by:.*${AI}|noreply@anthropic\.com|generated (with|by) \[?${AI}|🤖 generated|claude\.ai/code|(written|authored) by ${AI}"

# Files allowed to contain the patterns because they define or explain this rule.
EXCLUDES=(
  ':!scripts/check_attribution.sh'
  ':!.githooks/commit-msg'
  ':!.github/workflows/attribution.yml'
  ':!docs/BUILD_GUIDE.md'
  ':!AGENTS.md'
)

fail() {
  echo "attribution check failed: $1" >&2
  echo "Remove AI attribution before committing or pushing. See docs/BUILD_GUIDE.md section 7." >&2
  exit 1
}

check_stream() {
  local label="$1" hits
  hits="$(grep -Ein "$PATTERN" || true)"
  if [[ -n "$hits" ]]; then
    echo "$hits" >&2
    fail "$label"
  fi
}

case "${1:-}" in
  message)
    # Ignore git's comment lines and anything below the scissors line of `commit -v`.
    awk '/^# -+ >8 -+$/ {exit} !/^#/' "$2" | check_stream "commit message"
    ;;
  text)
    check_stream "pull request text"
    ;;
  range)
    base="$2"
    head="$3"
    git log --format='%H%n%B' "${base}..${head}" | check_stream "commit messages in ${base}..${head}"
    git diff --unified=0 "${base}...${head}" -- . "${EXCLUDES[@]}" \
      | grep -E '^\+' | grep -Ev '^\+\+\+ ' | check_stream "added lines in ${base}...${head}"
    ;;
  *)
    echo "usage: $0 message <file> | text | range <base> <head>" >&2
    exit 2
    ;;
esac
echo "attribution check passed"
