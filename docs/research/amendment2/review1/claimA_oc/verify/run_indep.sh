#!/bin/sh
# Verification: fully independent Claim A OC, 400 draws per world in two halves, B = 2000, seed 777002. Repo root.
D=docs/research/amendment2/review1/claimA_oc/verify
for w in A B S; do
  for h in "0 200" "200 400"; do
    set -- $h
    ( perl -e 'alarm 540; exec @ARGV' .venv/bin/python -I -B $D/indep_oc.py $w $1 $2 2000 777002 > $D/indep_${w}_$1_$2.log 2>&1
      echo "exit $?" >> $D/indep_${w}_$1_$2.log ) &
  done
done
wait
