#!/bin/bash
# usage: scripts/lighthouse/run.sh BASE OUTDIR [paths...]
BASE=$1; OUT=$2; shift 2
PATHS=${@:-"/ /services /how-we-work /pricing /about /audit /roi-calculator /contact /automations /try"}
mkdir -p "$OUT"
for p in $PATHS; do
  n=$(echo "$p" | tr '/' '_'); [ "$n" = "_" ] && n=_home
  for mode in mobile desktop; do
    extra=""; [ $mode = desktop ] && extra="--preset=desktop"
    CHROME_PATH=/usr/bin/google-chrome npx -y lighthouse@12 "$BASE$p" $extra --quiet --output=json --output-path="$OUT/$n.$mode.json" \
      --chrome-flags="--headless=new --no-sandbox --disable-gpu" --only-categories=performance,accessibility,best-practices,seo >/dev/null 2>&1
  done
done
python3 "$(dirname "$0")/summary.py" "$OUT"
