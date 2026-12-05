#!/bin/zsh
cd .
D=docs/research/amendment2
for cfg in "W1H H 100 5 v2" "W2H H 100 5 v2" "W0H H 100 5 v2" "WEH H 100 5 v2"; do
  set -- ${=cfg}
  .venv/bin/python $D/a6_sim.py $@ > $D/log_${1}_${2}_${4}_v2.txt 2>&1 &
done
wait
echo ALLDONE
