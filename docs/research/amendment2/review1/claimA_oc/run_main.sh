#!/bin/sh
# Primary run: 400 draws per world, B = 2000 bootstrap resamples, base seed 20261206. Run from repo root.
D=docs/research/amendment2/review1/claimA_oc
for w in A B S; do
  ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I $D/claimA_oc.py $w 0 400 2000 20261206 > $D/run_$w.log 2>&1
    echo "exit $?" >> $D/run_$w.log ) &
done
wait
