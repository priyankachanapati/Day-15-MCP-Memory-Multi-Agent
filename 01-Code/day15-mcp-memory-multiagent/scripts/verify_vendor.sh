#!/usr/bin/env bash
# Verify that every file in vendor/ is a byte-identical copy of the completed Day 12-14 deliverables.
#
# The manifests (vendor/*.sha256) were generated from the ORIGINAL repositories' pushed commits:
#   Day 12  day12-policy-qa-rag            b366fc8   -> vendor/rag/      (src/, data/policies/, tests/)
#   Day 13  Day-13-Evaluated-RAG-Assistant 7862f39   -> vendor/rag/      (rag_v2/ subset, tests_v2/ subset)
#   Day 14  Day-14-Agent-Development       ef4f1fa   -> vendor/helpdesk/ (lab_it_helpdesk/, tests/lab/, results/lab/ official run 1)
#
# Checks (read-only with respect to Days 12-14):
#   [1] Day 15 vendor copies  == manifest
#   [2] original git commit   == manifest   (skipped with a note if the original repo is not on this machine)
#   [3] original working tree == manifest   (skipped likewise)
#   [4] no unlisted files in vendor/
# Usage (from the project root):  bash scripts/verify_vendor.sh      Exit code 0 only if every check passes.

set -u
cd "$(dirname "$0")/.."
W="$(cd ../../.. && pwd)"
fail=0

check() { # name manifest vendor_dir repo_dir commit prefix_in_repo working_dir
  local name=$1 m=$2 vdir=$3 repo=$4 commit=$5 prefix=$6 wdir=$7 n
  n=$(wc -l < "$m" | tr -d ' ')
  echo "== $name  ($m, $n files, origin commit $commit)"
  if (cd "$vdir" && shasum -a 256 -c --quiet "../$(basename "$m")"); then echo "   [1] vendor copy      PASS"; else echo "   [1] vendor copy      FAIL"; fail=1; fi
  if [ -d "$repo/.git" ]; then
    local bad=0
    while read -r h p; do
      a=$(git -C "$repo" show "$commit:$prefix$p" 2>/dev/null | shasum -a 256 | cut -d' ' -f1)
      [ "$a" = "$h" ] || { echo "       MISMATCH vs commit: $p"; bad=$((bad + 1)); }
    done < "$m"
    if [ $bad -eq 0 ]; then echo "   [2] original commit  PASS"; else echo "   [2] original commit  FAIL ($bad)"; fail=1; fi
    if (cd "$wdir" && shasum -a 256 -c --quiet "$OLDPWD/$m"); then echo "   [3] original files   PASS"; else echo "   [3] original files   FAIL"; fail=1; fi
  else
    echo "   [2][3] original repository not found at $repo - skipped (vendor check [1] still applies)"
  fi
}

check "Day 12 RAG v1"      vendor/day12-b366fc8.sha256 vendor/rag      "$W/Day-12/01-Code/policy-qa-rag" b366fc8 ""                            "$W/Day-12/01-Code/policy-qa-rag"
check "Day 13 RAG v2"      vendor/day13-7862f39.sha256 vendor/rag      "$W/Day-13"                       7862f39 "01-Code/policy-qa-rag-v2/"   "$W/Day-13/01-Code/policy-qa-rag-v2"
check "Day 14 helpdesk"    vendor/day14-ef4f1fa.sha256 vendor/helpdesk "$W/Day-14"                       ef4f1fa "01-Code/day14-agent-development/" "$W/Day-14/01-Code/day14-agent-development"

echo "== [4] unlisted files in vendor/"
listed=$( { sed 's|^[0-9a-f]*  |rag/|' vendor/day12-b366fc8.sha256; sed 's|^[0-9a-f]*  |rag/|' vendor/day13-7862f39.sha256;
            sed 's|^[0-9a-f]*  |helpdesk/|' vendor/day14-ef4f1fa.sha256; } | sort)
actual=$(cd vendor && find rag helpdesk -type f -not -path '*/__pycache__/*' -not -path '*/.chroma*' -not -name '.DS_Store' | sort)
extra=$(comm -13 <(echo "$listed") <(echo "$actual"))
if [ -z "$extra" ]; then echo "   PASS ($(echo "$actual" | wc -l | tr -d ' ') files, all listed)"; else echo "   FAIL - unlisted:"; echo "$extra"; fail=1; fi

echo
[ $fail -eq 0 ] && echo "RESULT: ALL VENDOR CHECKS PASSED" || echo "RESULT: VENDOR VERIFICATION FAILED"
exit $fail
