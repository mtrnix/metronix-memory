#!/bin/sh
# Replays synth/est_oc.py's streams (seeds as recorded in synth/est_oc_{A,B,S}_120000.json). Run from repo root.
D=docs/research/amendment2/review1/claimA_oc
for pair in A:106 B:107 S:124; do
  w=${pair%%:*}; s=${pair##*:}
  ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I $D/replicate_est_oc.py $w 400 120000 $s > $D/replicate_est_oc_$w.log 2>&1
    echo "exit $?" >> $D/replicate_est_oc_$w.log ) &
done
wait
