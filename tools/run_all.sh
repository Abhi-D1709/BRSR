#!/usr/bin/env bash
# Run a symbol list in N parallel batches, then publish results/ for the dashboard.
#   tools/run_all.sh symbols.txt [jobs]
set -e
LIST=${1:-config/symbols.txt}; JOBS=${2:-4}
mapfile -t SYMS < <(grep -v '^\s*#' "$LIST" | tr ' ' '\n' | grep -v '^$')
rm -rf output/batch_*
for ((j=0; j<JOBS; j++)); do
  part=(); for ((i=j; i<${#SYMS[@]}; i+=JOBS)); do part+=("${SYMS[i]}"); done
  python3 run.py --out "output/batch_$j" --symbol "${part[@]}" > "output/batch_$j.log" 2>&1 &
done
wait
python3 tools/publish.py output/batch_*
