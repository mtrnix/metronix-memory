#!/bin/sh
# Verification, second batch: S draws 200..399, B draws 100..399 (same script and seed 777003 as run_trunc_exact.sh).
D=docs/research/amendment2/review1/claimA_oc/verify
for job in "S 200 250" "S 250 300" "S 300 350" "S 350 400" "B 100 150" "B 150 200" "B 200 250" "B 250 300" "B 300 350" "B 350 400"; do
  set -- $job
  ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I -B $D/trunc_exact.py $1 $2 $3 2000 777003 > $D/trunc_exact_$1_$2_$3.log 2>&1
    echo "exit $?" >> $D/trunc_exact_$1_$2_$3.log ) &
done
wait
