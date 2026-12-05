#!/bin/zsh
cd .
D=docs/research/amendment2
for cfg in "W0H H 40 194" "W2H H 40 194" "WEH H 40 194" "W0H S 40 194" "W2H S 40 194" "W1H H 60 50" "W2H H 60 50"; do
  set -- ${=cfg}
  .venv/bin/python $D/a6_sim.py $@ > $D/log_${1}_${2}_${4}.txt 2>&1 &
done
wait
echo ALLDONE
