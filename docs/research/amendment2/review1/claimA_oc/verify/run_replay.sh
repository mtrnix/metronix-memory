#!/bin/sh
# Verification: replay all 400 draws per world with the independent code (vcore.py). Run from repo root.
D=docs/research/amendment2/review1/claimA_oc/verify
for w in A B S; do
  ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I -B $D/replay_check.py $w 0 400 > $D/replay_$w.log 2>&1
    echo "exit $?" >> $D/replay_$w.log ) &
done
wait
