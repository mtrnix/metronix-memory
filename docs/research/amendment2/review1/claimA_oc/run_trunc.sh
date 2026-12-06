#!/bin/sh
# Supplementary truncation diagnostic: 400 draws per world, B = 2000, base seed 20261206, L_EXT = 120. Repo root.
D=docs/research/amendment2/review1/claimA_oc
for w in A B S; do
  ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I $D/trunc_diag.py $w 0 400 2000 20261206 120 > $D/trunc_$w.log 2>&1
    echo "exit $?" >> $D/trunc_$w.log ) &
done
wait
