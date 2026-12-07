#!/bin/sh
# Verification: 21 stored ranks vs exact counts (all 490 ranks), paired. S: 200 draws, B: 100 draws; B = 2000; seed 777003.
D=docs/research/amendment2/review1/claimA_oc/verify
for job in "S 0 50" "S 50 100" "S 100 150" "S 150 200" "B 0 50" "B 50 100"; do
  set -- $job
  ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I -B $D/trunc_exact.py $1 $2 $3 2000 777003 > $D/trunc_exact_$1_$2_$3.log 2>&1
    echo "exit $?" >> $D/trunc_exact_$1_$2_$3.log ) &
done
wait
