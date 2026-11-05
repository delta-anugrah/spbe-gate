#!/usr/bin/env bash
# managed by project-template: change it upstream
set -euo pipefail

base="${1:?usage: flow-guard.sh BASE HEAD}"
head="${2:?usage: flow-guard.sh BASE HEAD}"

case "$base" in
  dev) [ "$head" != "staging" ] && exit 0 ;;
  main) case "$head" in hotfix/*) exit 0 ;; esac ;;
esac

echo "PRs into $base from $head are not allowed" >&2
exit 1
