#!/usr/bin/env bash
# Run a symbol list in N parallel batches (resumable), then publish results/ for the dashboard.
#   tools/run_all.sh config/symbols.txt [jobs] [out_prefix]
# Re-running the same command resumes: companies with an existing <out>/<SYMBOL>.csv are not redone.
set -e
LIST=${1:-config/symbols.txt}; JOBS=${2:-4}; OUT=${3:-output/batch}
mapfile -t SYMS < <(grep -v '^\s*#' "$LIST" | tr ' ' '\n' | grep -v '^$')
EXTRA=(--skip-done); [ -f data/_listing.json ] && EXTRA+=(--listing data/_listing.json)
for ((j=0; j<JOBS; j++)); do
  part=(); for ((i=j; i<${#SYMS[@]}; i+=JOBS)); do part+=("${SYMS[i]}"); done
  python3 run.py --out "${OUT}_$j" "${EXTRA[@]}" --symbol "${part[@]}" > "${OUT}_$j.log" 2>&1 &
done
wait
python3 tools/publish.py "${OUT}"_*
