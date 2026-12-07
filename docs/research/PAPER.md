# Abstention in a growing agent memory: what a score threshold can guarantee, and what the guarantee costs

Drachev Peter

Technical report, 2026-12-07. Branch `research/scale-free-abstention`. Not published, not
peer reviewed.

The plan, the pre-registered rules and every amendment are in
[`PROPOSAL.md`](PROPOSAL.md); §n points to one of its sections. Proofs are in
[`PROOFS.md`](PROOFS.md). Every table is generated from committed result files, and a
checker compares the numbers in the text with those files (Section 11).

## Summary

A memory system should be able to say "nothing related to this is stored". This report
tests rules that decide this from retrieval scores alone, at a false-retrieval rate (FRR)
fixed in advance, while the memory grows a hundredfold. The data are LongMemEval-S [1],
four scorers, and one pre-registered read of the held-out questions.

- **Holds.** A test on the gap between the best score and the next 20 never exceeded its
  level on the three dense scorers. A threshold calibrated at one size loses its level as
  the memory grows: its FRR goes from 0.052 to 0.639 on the deciding scorer. A threshold
  corrected for size kept the FRR near 0.05 on two of the three dense scorers.
- **Does not hold.** The gap test answers too rarely to be useful. At 10x and 100x the
  corrected threshold does not answer detectably more often than a top-1 margin, whether
  the margin is matched to its FRR or calibrated once. On the third dense scorer it fell
  below the pre-registered band at the largest size.
- **Main finding.** Holding the FRR near 0.05 costs a large share of the questions that
  plain top-1 retrieval gets right, and a larger one at 100x than at the native size. On
  the deciding scorer the corrected threshold keeps 0.66 of the top-1 ceiling at the
  native size and 0.24 at 100x, and no rule tested reaches half of the ceiling at 10x on a
  dense scorer.
- **BM25.** The gap test's FRR sits close to its level at every size: an observation, with
  no label.
- **Meta-recognition (F6, post hoc).** As published, meta-recognition [2] does not match
  the gap test, because it has no fixed FRR: it fires on 0.201 to 0.268 of the dense
  nulls, the gap test on 0.007 to 0.019. F6 does not hold as worded. With its threshold
  set on labelled nulls to the gap test's FRR, it answers about as rarely as the gap
  test on dense scores. The gap test adds a level known without labels and is too weak
  to use, so the contribution of this report reduces to the propositions and the
  measurements; it does not include a method that improves on [2] in practice.

Two analyses, a recheck of failure row F4 and the baseline of failure row F6, were made
after the held-out outputs existed and are marked **post hoc** wherever they appear.

## 1. Setting

**Data.** LongMemEval-S, pinned by hash, split by a hash of the question id into 199
development and 301 held-out questions (§7.2). A memory item is one conversation turn;
each question has its own haystack of sessions. The FRR is the probability of reporting
"something related" for a query with nothing related in memory (§5.1).

**Categories** (§3).

- *I, nothing related:* a question against another question's haystack, five per question,
  1,505 held-out memories per size. The FRR is measured here.
- *III, answerable:* a question against its own haystack, 282 held-out memories. The
  *strict answer rate* is the share on which a rule fires and the top item is evidence;
  the *top-1 ceiling* is the share whose top item is evidence, with no abstention rule.
- *II, related but not answering:* the dataset's 19 held-out abstention questions. No
  guarantee is claimed here.

**Sizes.** A memory starts as one haystack (N0) and grows by whole sessions from other
held-out haystacks to 3x, 10x, 30x and 100x its N0 items; nested, one draw per memory
(§8.2.8).

Table 1. Items per held-out Category I memory.

<!-- table:sizes -->
| size | memories | fewest items | median | most items |
|---|---|---|---|---|
| N0 | 1,505 | 396 | 490 | 602 |
| 3x | 1,505 | 1,192 | 1,476 | 1,817 |
| 10x | 1,505 | 3,962 | 4,908 | 6,033 |
| 30x | 1,505 | 11,884 | 14,705 | 18,068 |
| 100x | 1,505 | 39,609 | 49,006 | 60,206 |
<!-- /table:sizes -->

**Scorers** (§8.2.8). bge-small decides the labels; MiniLM and e5-base are replications;
BM25, with corpus statistics frozen per split, is a scope statement with no label.

**Rules.** Each reads the top 21 scores of a query, $s_{(1)}\ge\dots\ge s_{(21)}$. The
gap test (§5.1) uses $D_i=i\,(s_{(i)}-s_{(i+1)})$,
$R_k=D_1\big/\tfrac{1}{k-1}\sum_{i=2}^{k}D_i$ and $p_k=(1+R_k/(k-1))^{-(k-1)}$, with
$k=20$. The calibration pairs are the 39,316 pairs of a development question and a foreign
development haystack at N0 that is eligible under §8.1, over 87,631 items.

| Rule | Fires when | Threshold set on |
|---|---|---|
| Gap test | $p_k\le\alpha$ | nothing: no labels, no calibration |
| U, uncorrected | $s_{(1)}>\hat\tau_1$ | the $1-\alpha$ quantile of the top score over the calibration pairs |
| C, corrected (§8.2.3) | $s_{(1)}>\hat\tau_m$ at size factor $m$ | the smallest threshold whose estimated FRR at $mN_0$ is at most $\alpha$; the estimate treats added items as draws without replacement from the same question's other calibration items |
| Margin, deployed | $s_{(1)}-s_{(2)}>\tau$ | the calibration pairs, once, at N0 |
| Margin, matched; gap, matched | as the margin; $R_k>r$ | the held-out nulls at each size, to fire on at most as many of them as C |
| O-dev | $s_{(1)}>t$ | development memories at each size, with labels |
| O-ho | $s_{(1)}>t$ | the held-out nulls at each size, with labels |

**Labels** (§8.2.6). $\alpha=0.05$ decides; $\alpha=0.10$ is secondary.

- *Claim A, calibration:* C's held-out FRR lies in $[0.025, 0.075]$ at 10x and 100x, and
  failure row F5 does not hold for U.
- *Claim B, power:* C's strict answer rate exceeds that of the matched margin and of the
  matched gap test at 10x and 100x, each with the 2.5th percentile of a paired bootstrap
  above 0.

Held-out intervals are cluster bootstraps over the held-out questions, 10,000 resamples.
The procedure intervals and the F5 bands also resample the development questions, and the
pilot's intervals resample only those; each uses 2,000 resamples (§8.2.7). Thresholds,
seeds and analysis code were frozen in commit `0d817d0` before the single read of the
held-out questions (§8.2.10). That run was stopped once and resumed (Section 8).

## 2. What holds

### 2.1 Proposition 2 and the validity of the gap test

**Statement.** If the null scores of a query are independent draws from a distribution
whose upper tail has an increasing hazard rate, then, when the top $k+1$ scores lie in that
tail, $\Pr(p_k\le\alpha)\le\alpha$ at every memory size. With an exponential tail the
p-value is exactly uniform (Proposition 1); with a decreasing hazard rate the inequality
reverses. Proofs: `PROOFS.md`, Sections 2 to 4; the repository records no review of them
from outside this project.

**Synthetic check** (Step 1). Over 16 families with exponential or increasing-hazard
tails, sizes up to one million and three values of $k$, no sample broke the pathwise
inequality and no cell over-fired significantly at a family-wise level of 0.01. The five
decreasing-hazard families over-fired, as the proposition says: by up to 4.94 times the
level in the cells its summary tabulates ($k=20$, $\alpha=0.05$). The pre-registered checkpoint for Proposition 1 failed (Section 8).

**Held-out scores.**

Table 2. The gap test on held-out Category I: FRR by size, the smallest p-value of F4, and
the slope of logit FRR on $\log_{10}$ of the size factor.

<!-- table:gap-test -->
| scorer | alpha | N0 | 3x | 10x | 30x | 100x | 95% interval at 100x | smallest p_F4 | slope [95%] |
|---|---|---|---|---|---|---|---|---|---|
| bge-small | 0.05 | 0.007 | 0.009 | 0.015 | 0.013 | 0.014 | [0.007, 0.022] | 1.0000 | 0.36 [0.02, 0.75] |
| bge-small | 0.1 | 0.026 | 0.036 | 0.039 | 0.039 | 0.050 | [0.037, 0.064] | 1.0000 | 0.30 [0.10, 0.50] |
| minilm | 0.05 | 0.007 | 0.012 | 0.019 | 0.017 | 0.018 | [0.010, 0.027] | 1.0000 | 0.47 [0.12, 0.87] |
| minilm | 0.1 | 0.031 | 0.029 | 0.038 | 0.042 | 0.045 | [0.033, 0.058] | 1.0000 | 0.24 [0.05, 0.43] |
| e5-base | 0.05 | 0.014 | 0.009 | 0.011 | 0.015 | 0.013 | [0.007, 0.020] | 1.0000 | 0.07 [-0.28, 0.40] |
| e5-base | 0.1 | 0.033 | 0.031 | 0.035 | 0.034 | 0.033 | [0.023, 0.044] | 1.0000 | 0.02 [-0.20, 0.23] |
| bm25 | 0.05 | 0.044 | 0.049 | 0.051 | 0.049 | 0.043 | [0.031, 0.057] | 0.4487 | -0.01 [-0.21, 0.19] |
| bm25 | 0.1 | 0.080 | 0.095 | 0.099 | 0.092 | 0.082 | [0.064, 0.102] | 0.5477 | 0.01 [-0.15, 0.16] |

Largest count of resamples with FRR above alpha in any cell (post hoc recheck): bge-small 0 of 10,000; minilm 0 of 10,000; e5-base 0 of 10,000; bm25 5514 of 10,000. Largest resampled FRR over the 18 dense cells (post hoc recheck): 0.0372 at alpha 0.05; 0.0757 at alpha 0.1.
<!-- /table:gap-test -->

On the dense scorers the FRR is below the level in every cell. Failure row F4, as amended
(§8), does not hold for any dense scorer: its p-value, the share of resamples with the FRR
at or below $\alpha$, is 1.0000 in all 18 cells. **Post hoc** recheck from the committed
rows, with independent code (`research/abstention/results/posthoc_f4/`): in each of the 18
cells no resample has an FRR above $\alpha$; the largest resampled FRR is 0.0372 at
$\alpha=0.05$ and 0.0757 at $\alpha=0.10$; every point FRR and p-value equals the run's.

Three qualifications.

- Valid is not exact. At $\alpha=0.05$ the dense FRRs are 0.007 to 0.019, less than half
  of the level. That is the weakness of Section 3.1.
- The proposition's assumptions were not verified on real scores. An exploratory fit on
  development nulls gave a tail-shape estimate of 6.68, a bounded tail lighter than
  exponential (§8.2.12).
- On bge-small and MiniLM the FRR rises towards the level as the memory grows (the slope
  intervals exclude 0). F4 first read "rises with the size" and would have held; it was
  changed to "rises above the level" after the pilot had shown the rise (Section 8).

### 2.2 A fixed threshold drifts

Table 3. U on held-out Category I, $\alpha=0.05$. "Predicted" is the growth law of §8.2.2,
estimated on development pairs and frozen before the run.

<!-- table:drift -->
| scorer | size | observed FRR of U | predicted (growth law) | own-haystack form | 95% band of observed minus predicted |
|---|---|---|---|---|---|
| bge-small | N0 | 0.052 | 0.050 (by calibration) |  |  |
| bge-small | 3x | 0.131 | 0.155 | 0.122 | [-0.060, 0.009] |
| bge-small | 10x | 0.265 | 0.316 | 0.263 | [-0.112, 0.006] |
| bge-small | 30x | 0.432 | 0.468 | 0.420 | [-0.111, 0.033] |
| bge-small | 100x | 0.639 | 0.641 | 0.587 | [-0.086, 0.069] |
| minilm | N0 | 0.058 | 0.050 (by calibration) |  |  |
| minilm | 3x | 0.128 | 0.160 | 0.125 | [-0.065, 0.004] |
| minilm | 10x | 0.283 | 0.335 | 0.278 | [-0.106, 0.017] |
| minilm | 30x | 0.482 | 0.501 | 0.451 | [-0.091, 0.056] |
| minilm | 100x | 0.674 | 0.682 | 0.628 | [-0.076, 0.062] |
| e5-base | N0 | 0.052 | 0.050 (by calibration) |  |  |
| e5-base | 3x | 0.124 | 0.158 | 0.124 | [-0.063, 0.003] |
| e5-base | 10x | 0.266 | 0.329 | 0.272 | [-0.116, -0.003]; observed below prediction |
| e5-base | 30x | 0.454 | 0.504 | 0.449 | [-0.122, 0.026] |
| e5-base | 100x | 0.656 | 0.685 | 0.633 | [-0.101, 0.051] |
| bm25 | N0 | 0.059 | 0.050 (by calibration) |  |  |
| bm25 | 3x | 0.124 | 0.135 | 0.115 | [-0.045, 0.031] |
| bm25 | 10x | 0.272 | 0.270 | 0.233 | [-0.059, 0.075] |
| bm25 | 30x | 0.445 | 0.403 | 0.368 | [-0.034, 0.121] |
| bm25 | 100x | 0.642 | 0.549 | 0.508 | [0.011, 0.159] |
<!-- /table:drift -->

At N0 the threshold transfers to held-out data (0.052 to 0.059). At 100x its FRR is 0.639
to 0.674 on the dense scorers.

By failure row F5, as amended for Proposition 3 (§8), the law fails at a size if the 95%
band of observed minus predicted excludes 0, and F5 holds if it fails at more than one
size. At $\alpha=0.05$ it does not hold for any dense scorer: no size fails on bge-small
or MiniLM, and one fails on e5-base (10x).

The fit is not exact. At every grown size every dense point estimate is below the
prediction, the direction §8.2.2 gave in advance. At the secondary level, which no label
uses, F5 holds for bge-small and e5-base (3x and 10x fail, both below the prediction). What
was tested is this protocol's growth law, not the formula of Proposition 3 as first stated
(Section 8).

### 2.3 The corrected threshold keeps the FRR in its band on bge-small and MiniLM

Table 4. Frozen thresholds, $\alpha=0.05$.

<!-- table:thresholds -->
| scorer | U = tau_1 | tau_3 | tau_10 | tau_30 | tau_100 | deployed margin |
|---|---|---|---|---|---|---|
| bge-small | 0.7113 | 0.7483 | 0.7763 | 0.8013 | 0.8205 | 0.0473 |
| minilm | 0.5326 | 0.6029 | 0.6603 | 0.7050 | 0.7360 | 0.0946 |
| e5-base | 0.8297 | 0.8460 | 0.8586 | 0.8683 | 0.8799 | 0.0222 |
| bm25 | 23.54 | 29.44 | 34.23 | 38.28 | 43.19 | 5.91 |
<!-- /table:thresholds -->

Table 5. C on held-out Category I, $\alpha=0.05$. The first interval takes the frozen
threshold as given; the second also resamples development questions and refits it. The
component label is per scorer and is printed on the 10x and 100x rows.

<!-- table:corrected -->
| scorer | size | fires | FRR of C | 95% interval, frozen threshold | 95% interval, procedure | FRR component |
|---|---|---|---|---|---|---|
| bge-small | 3x | 75 of 1505 | 0.0498 | [0.035, 0.066] | [0.031, 0.072] |  |
| bge-small | 10x | 61 of 1505 | 0.0405 | [0.026, 0.057] | [0.021, 0.067] | met |
| bge-small | 30x | 67 of 1505 | 0.0445 | [0.028, 0.063] | [0.025, 0.078] |  |
| bge-small | 100x | 87 of 1505 | 0.0578 | [0.037, 0.081] | [0.019, 0.091] | met |
| minilm | 3x | 66 of 1505 | 0.0439 | [0.031, 0.059] | [0.031, 0.066] |  |
| minilm | 10x | 76 of 1505 | 0.0505 | [0.035, 0.067] | [0.029, 0.080] | met |
| minilm | 30x | 67 of 1505 | 0.0445 | [0.028, 0.063] | [0.024, 0.078] |  |
| minilm | 100x | 91 of 1505 | 0.0605 | [0.039, 0.084] | [0.033, 0.098] | met |
| e5-base | 3x | 55 of 1505 | 0.0365 | [0.024, 0.050] | [0.023, 0.058] |  |
| e5-base | 10x | 60 of 1505 | 0.0399 | [0.027, 0.054] | [0.023, 0.060] | not met |
| e5-base | 30x | 50 of 1505 | 0.0332 | [0.020, 0.049] | [0.013, 0.059] |  |
| e5-base | 100x | 28 of 1505 | 0.0186 | [0.009, 0.030] | [0.007, 0.068] | not met |
| bm25 | 3x | 62 of 1505 | 0.0412 | [0.028, 0.055] | [0.023, 0.068] |  |
| bm25 | 10x | 80 of 1505 | 0.0532 | [0.037, 0.072] | [0.024, 0.082] | no label |
| bm25 | 30x | 89 of 1505 | 0.0591 | [0.039, 0.081] | [0.028, 0.100] |  |
| bm25 | 100x | 86 of 1505 | 0.0571 | [0.035, 0.080] | [0.018, 0.124] | no label |
<!-- /table:corrected -->

**Claim A is met on bge-small:** C's FRR is 0.0405 at 10x and 0.0578 at 100x, inside the
band though not always below 0.05, and F5 does not hold for U. **It is replicated on MiniLM** (0.0505 and 0.0605) **and not on e5-base**
(Section 3.3). At the secondary level every scorer is inside that level's band,
$[0.05, 0.15]$, at every size (Table A5). On the dense scorers C fires no more often than
O-dev at any grown size (Table A6).

What "met" does not mean:

- The label is a rule on point estimates. At 100x the procedure intervals reach beyond the
  band on both scorers: $[0.019, 0.091]$ and $[0.033, 0.098]$.
- In the simulation of §8.2.6, made before the run, a procedure with a true FRR of 0.09 is
  still labelled "met" in 0.134 to 0.266 of runs, depending on the simulated world.
- No theorem bounds C's FRR; the correction is an empirical estimate (§8.2.2).

## 3. What does not hold

### 3.1 The gap test is too weak (F2 and F3)

Table 6. The gap test on development Category I, bge-small (Step 2 pilot).

<!-- table:pilot -->
| size | alpha | fires | FRR | 95% interval | FRR / alpha |
|---|---|---|---|---|---|
| N0 | 0.05 | 9 of 995 | 0.009 | [0.004, 0.015] | 0.18 |
| N0 | 0.1 | 20 of 995 | 0.020 | [0.012, 0.029] | 0.20 |
| 10x | 0.05 | 12 of 995 | 0.012 | [0.006, 0.019] | 0.24 |
| 10x | 0.1 | 29 of 995 | 0.029 | [0.019, 0.040] | 0.29 |
<!-- /table:pilot -->

- **F2 held.** At N0 the FRR was 0.18 and 0.20 of the level, below the pre-registered
  $0.6$. The claim changes from "exact" to "valid but conservative".
- **F3 held.** With a top-1 margin matched to the gap test's own FRR, the gap test fired
  on 6 of the 188 answerable development memories and the margin on 21: a ratio of 0.286,
  95% interval $[0.091, 0.474]$, below the pre-registered 0.80.
- A variant that corrects for the tail shape did not repair this: ratio 0.364, interval
  $[0.220, 0.550]$, in one exploratory run on development rows (§8.2.12).

Both rows stopped the work for review, and Amendment 2 (§8.2) made the corrected threshold
the primary line. Held-out data agree: on the dense scorers the gap test's strict answer
rate is 0.007 to 0.035 (Table 9).

### 3.2 The corrected threshold does not beat the margin (Claim B)

Table 7. Strict answer rate of C minus that of the matched rule, $\alpha=0.05$. Holm
p-values are over all 16 comparisons.

<!-- table:claim-b -->
| scorer | comparison | difference | 95% interval | one-sided p | Holm p | reading |
|---|---|---|---|---|---|---|
| bge-small | margin/10x | +0.021 | [-0.028, 0.070] | 0.2263 | 1.0000 | does not pass |
| bge-small | margin/100x | -0.007 | [-0.036, 0.029] | 0.6148 | 1.0000 | does not pass |
| bge-small | gap/10x | +0.060 | [0.018, 0.119] | 0.0036 | 0.0468 | passes |
| bge-small | gap/100x | +0.025 | [-0.014, 0.053] | 0.1206 | 0.9647 | does not pass |
| minilm | margin/10x | +0.004 | [-0.039, 0.039] | 0.5105 | 1.0000 | does not pass |
| minilm | margin/100x | -0.014 | [-0.039, 0.011] | 0.8752 | 1.0000 | does not pass |
| minilm | gap/10x | +0.028 | [-0.007, 0.064] | 0.0665 | 0.6649 | does not pass |
| minilm | gap/100x | -0.004 | [-0.028, 0.022] | 0.6291 | 1.0000 | does not pass |
| e5-base | margin/10x | +0.032 | [-0.011, 0.071] | 0.0823 | 0.7406 | does not pass |
| e5-base | margin/100x | +0.004 | [-0.029, 0.046] | 0.3748 | 1.0000 | does not pass |
| e5-base | gap/10x | +0.082 | [0.040, 0.125] | 0.0001 | 0.0016 | passes |
| e5-base | gap/100x | +0.028 | [-0.004, 0.059] | 0.0574 | 0.6313 | does not pass |
| bm25 | margin/10x | +0.064 | [0.014, 0.114] | 0.0074 | 0.0888 | no label |
| bm25 | margin/100x | +0.028 | [-0.018, 0.073] | 0.1228 | 0.9647 | no label |
| bm25 | gap/10x | +0.160 | [0.105, 0.218] | 0.0001 | 0.0016 | no label |
| bm25 | gap/100x | +0.074 | [0.028, 0.120] | 0.0013 | 0.0182 | no label |
<!-- /table:claim-b -->

**Claim B is not met on bge-small**, and by the same rule it is not met on MiniLM or
e5-base (label: "not replicated"). Against
the matched margin C is ahead by 0.021 at 10x and behind by 0.007 at 100x; both intervals
contain 0. Against the matched gap test it passes at 10x only. §8.2.5 predicted this
outcome from development data (Table A1).

For this outcome §8.2.5 also fixed a sentence in advance: "the paper's main finding is
that a margin calibrated once needs no correction and answers as often." Each half may be
used only as far as named readings support it (Table 8).

Table 8. The readings behind that sentence (no decision attached).

<!-- table:sentence -->
| scorer | size | FRR of the deployed margin | in [0.025, 0.075] | C minus matched margin [95%] | deployed margin minus C [95%] | direction | sentence applies |
|---|---|---|---|---|---|---|---|
| bge-small | 10x | 0.0505 (76 of 1505) | yes | +0.021 [-0.028, +0.070] | -0.007 [-0.049, +0.035] | no difference detected | yes |
| bge-small | 100x | 0.0518 (78 of 1505) | yes | -0.007 [-0.036, +0.029] | -0.004 [-0.032, +0.025] | no difference detected | yes |
| minilm | 10x | 0.0611 (92 of 1505) | yes | +0.004 [-0.039, +0.039] | +0.011 [-0.028, +0.047] | no difference detected | yes |
| minilm | 100x | 0.0419 (63 of 1505) | yes | -0.014 [-0.039, +0.011] | +0.011 [-0.014, +0.036] | no difference detected | yes |
| e5-base | 10x | 0.0558 (84 of 1505) | yes | +0.032 [-0.011, +0.071] | -0.011 [-0.049, +0.025] | no difference detected | no |
| e5-base | 100x | 0.0352 (53 of 1505) | yes | +0.004 [-0.029, +0.046] | +0.018 [-0.011, +0.047] | no difference detected | no |
<!-- /table:sentence -->

On bge-small and MiniLM the readings support both halves: the deployed margin's FRR stays
inside the band with one threshold set at N0 (0.0505 and 0.0518 on bge-small), and no
difference between the margin and C was detected at either size. That is not equivalence;
no equivalence margin was set. The sentence does not apply to e5-base, by its own
conditions, and does not extend to BM25, where the deployed margin's FRR rises from 0.050
at N0 to 0.092 at 10x (Table A2). No result in `PROOFS.md` explains a stable margin.

This report leads with the cost table of Section 4 instead. The author chose that
emphasis after the results were known (Section 8).

### 3.3 e5-base is not replicated at 100x

C's FRR on e5-base at 100x is 0.0186 (28 fires in 1,505 memories), below the band's lower
limit of 0.025. By §8.2.6 that is "not met (over-conservative)": the rule fires too
rarely, not too often. At 10x it is inside the band (0.0399). Two descriptive readings,
neither of which changes the label:

- O-dev, recalibrated with labels at that size, shows the same shortfall (0.0206), and so
  does the growth law refitted on the held-out pairs (0.0209) (Table A6). This suggests a
  difference between development and held-out scores at that depth of the tail rather
  than a fault in the form of the correction. It was not tested.
- The hub diagnostic triggers on e5-base only: one stored item is the top item in 4 of the
  28 false fires (Table A4). Without them the FRR is 0.0160.

## 4. Main finding: the cost of the guarantee

No rule's strict answer rate can exceed the top-1 ceiling. §8.2.6 fixed the ceiling before
the held-out run as a descriptive reading with no decision attached.

Table 9. Strict answer rates on the 282 held-out answerable memories, $\alpha=0.05$,
beside the top-1 ceiling. "C / ceiling" is a ratio of point estimates and has no interval.
U is shown with its FRR because it does not hold the level.

<!-- table:cost -->
| scorer | size | top-1 ceiling [95%] | C | C / ceiling | margin, deployed | gap test | O-ho (in-sample oracle) | U (its FRR) |
|---|---|---|---|---|---|---|---|---|
| bge-small | N0 | 0.486 [0.428, 0.544] | 0.319 | 0.66 | 0.181 | 0.018 | 0.319 | 0.319 (0.052) |
| bge-small | 3x | 0.461 [0.404, 0.519] | 0.202 | 0.44 | 0.167 | 0.021 | 0.202 | 0.312 (0.131) |
| bge-small | 10x | 0.387 [0.331, 0.443] | 0.131 | 0.34 | 0.124 | 0.025 | 0.152 | 0.270 (0.265) |
| bge-small | 30x | 0.330 [0.276, 0.385] | 0.067 | 0.20 | 0.089 | 0.035 | 0.082 | 0.245 (0.432) |
| bge-small | 100x | 0.234 [0.186, 0.284] | 0.057 | 0.24 | 0.053 | 0.007 | 0.050 | 0.195 (0.639) |
| minilm | N0 | 0.358 [0.301, 0.414] | 0.167 | 0.47 | 0.103 | 0.014 | 0.167 | 0.167 (0.058) |
| minilm | 3x | 0.323 [0.269, 0.378] | 0.117 | 0.36 | 0.096 | 0.025 | 0.128 | 0.160 (0.128) |
| minilm | 10x | 0.248 [0.198, 0.300] | 0.074 | 0.30 | 0.085 | 0.021 | 0.074 | 0.152 (0.283) |
| minilm | 30x | 0.174 [0.130, 0.217] | 0.043 | 0.24 | 0.060 | 0.032 | 0.046 | 0.135 (0.482) |
| minilm | 100x | 0.113 [0.078, 0.151] | 0.028 | 0.25 | 0.039 | 0.018 | 0.028 | 0.106 (0.674) |
| e5-base | N0 | 0.525 [0.467, 0.584] | 0.344 | 0.66 | 0.142 | 0.028 | 0.340 | 0.344 (0.052) |
| e5-base | 3x | 0.482 [0.424, 0.541] | 0.206 | 0.43 | 0.131 | 0.032 | 0.223 | 0.340 (0.124) |
| e5-base | 10x | 0.397 [0.341, 0.454] | 0.124 | 0.31 | 0.113 | 0.028 | 0.131 | 0.294 (0.266) |
| e5-base | 30x | 0.319 [0.266, 0.374] | 0.092 | 0.29 | 0.096 | 0.028 | 0.103 | 0.262 (0.454) |
| e5-base | 100x | 0.262 [0.213, 0.315] | 0.050 | 0.19 | 0.067 | 0.014 | 0.074 | 0.220 (0.656) |
| bm25 | N0 | 0.564 [0.505, 0.622] | 0.415 | 0.74 | 0.294 | 0.110 | 0.415 | 0.415 (0.059) |
| bm25 | 3x | 0.528 [0.470, 0.586] | 0.326 | 0.62 | 0.280 | 0.106 | 0.351 | 0.411 (0.124) |
| bm25 | 10x | 0.486 [0.427, 0.545] | 0.259 | 0.53 | 0.252 | 0.096 | 0.259 | 0.397 (0.272) |
| bm25 | 30x | 0.443 [0.385, 0.502] | 0.209 | 0.47 | 0.213 | 0.082 | 0.199 | 0.387 (0.445) |
| bm25 | 100x | 0.358 [0.302, 0.414] | 0.163 | 0.46 | 0.170 | 0.082 | 0.152 | 0.344 (0.642) |
<!-- /table:cost -->

1. **The ceiling falls as the memory grows.** With no abstention, bge-small puts evidence
   first on 0.486 of the answerable memories at N0 and 0.234 at 100x.
2. **Holding the FRR near 0.05 takes a further share, larger at 100x than at N0.** On
   bge-small C keeps 0.66 of the ceiling at N0, 0.34 at 10x and 0.24 at 100x; on e5-base
   0.66, 0.31 and 0.19; on MiniLM 0.47, 0.30 and 0.25. The fall is not monotone (0.20 at
   30x on bge-small). On e5-base at 100x part of the loss is over-conservatism: C's FRR
   there is 0.0186, and O-ho keeps a strict rate of 0.074 against C's 0.050.
3. **A better-fitted threshold does not remove the cost.** O-ho, fitted on the held-out
   nulls themselves, is at or a little above C in most cells and still under half of the
   ceiling at 10x on every dense scorer (0.152 against 0.387 on bge-small). So is the
   deployed margin. No rule tested at this FRR reaches half of the ceiling at 10x on a
   dense scorer.
4. **The alternative is no guarantee.** U keeps a strict rate of 0.195 at 100x on
   bge-small, with an FRR of 0.639.
5. **BM25 pays less.** C keeps 0.74 of its ceiling at N0 and 0.46 at 100x, and its ceiling
   is the highest of the four scorers at every size.

Limits of this reading: 282 answerable memories, one dataset, one draw per memory.
Proposition 4 predicts a cost of this kind for the gap test under an exponential tail; it
was not compared with these data (Section 9), so the table is an observation, not a test
of it.

## 5. BM25: an observation, descriptive only

BM25 was included as the scorer most likely to break the gap test's assumptions (§7.4). It
carries no label, and no hypothesis about it was registered.

- The gap test's FRR is close to its level at every size: 0.043 to 0.051 at $\alpha=0.05$
  and 0.080 to 0.099 at $\alpha=0.10$, with slopes near 0 (Table 2). Its strict answer
  rate, 0.082 to 0.110, is higher than on any dense scorer at every size.
- C is inside the band at 10x and 100x (0.0532, 0.0571) and ahead of both matched rules
  in all four comparisons of Table 7, three of them with intervals above 0. At the
  secondary level it reaches 0.1415 at 100x.
- U at 100x fires more often than the growth law predicts, and the deployed margin's FRR
  drifts upward.

A near-exponential tail of BM25 scores would produce the first item. That is a conjecture:
no tail was fitted. This is one implementation, with frozen statistics, on one dataset.

## 6. Meta-recognition baseline (F6), post hoc

Failure row F6 asks whether meta-recognition [2] matches the gap test on FRR and answer
rate at every size. It was computed after the run from the committed rows, with no new
read of the dataset, by code written after the outputs existed. Every number in this
section is **post hoc**.

After Algorithm 1 of [2], a Weibull is fitted to ranks 2 to 21 and the rule fires when the
fitted distribution function at the top score exceeds $\delta$. §7.5 fixes only the ranks;
the other choices, and the rule for "matches", were made after the outputs existed
(`research/abstention/results/posthoc_f6/SUMMARY.md`).

Table 10 (**post hoc**). Meta-recognition and the gap test on the held-out rows,
$\alpha=0.05$. The answer rate here is the plain one, the share of answerable memories on
which the rule fires, as F6 is worded; the rest of this report uses the strict rate.

<!-- table:f6 -->
| scorer | size | FRR, meta at delta 0.95 | FRR, meta at delta 1 - 1e-8 | FRR, gap test | answer rate, meta matched to the gap test's FRR | answer rate, gap test | difference [95%] |
|---|---|---|---|---|---|---|---|
| bge-small | N0 | 0.998 | 0.201 | 0.007 | 0.018 | 0.021 | -0.004 [-0.011, +0.007] |
| bge-small | 3x | 0.999 | 0.233 | 0.009 | 0.021 | 0.025 | -0.004 [-0.014, +0.000] |
| bge-small | 10x | 0.999 | 0.220 | 0.015 | 0.028 | 0.028 | +0.000 [-0.014, +0.018] |
| bge-small | 30x | 0.999 | 0.241 | 0.013 | 0.043 | 0.050 | -0.007 [-0.022, +0.010] |
| bge-small | 100x | 0.999 | 0.268 | 0.014 | 0.011 | 0.025 | -0.014 [-0.029, -0.003] |
| minilm | N0 | 0.999 | 0.211 | 0.007 | 0.011 | 0.025 | -0.014 [-0.029, +0.000] |
| minilm | 3x | 1.000 | 0.218 | 0.012 | 0.021 | 0.039 | -0.018 [-0.049, -0.004] |
| minilm | 10x | 1.000 | 0.224 | 0.019 | 0.039 | 0.035 | +0.004 [-0.021, +0.014] |
| minilm | 30x | 0.999 | 0.252 | 0.017 | 0.032 | 0.039 | -0.007 [-0.022, +0.007] |
| minilm | 100x | 0.999 | 0.248 | 0.018 | 0.025 | 0.035 | -0.011 [-0.032, +0.007] |
| e5-base | N0 | 1.000 | 0.240 | 0.014 | 0.018 | 0.028 | -0.011 [-0.025, +0.000] |
| e5-base | 3x | 1.000 | 0.262 | 0.009 | 0.014 | 0.032 | -0.018 [-0.032, -0.004] |
| e5-base | 10x | 0.998 | 0.246 | 0.011 | 0.025 | 0.028 | -0.004 [-0.011, +0.000] |
| e5-base | 30x | 1.000 | 0.251 | 0.015 | 0.028 | 0.032 | -0.004 [-0.011, +0.000] |
| e5-base | 100x | 1.000 | 0.248 | 0.013 | 0.025 | 0.028 | -0.004 [-0.021, +0.025] |
| bm25 | N0 | 0.987 | 0.062 | 0.044 | 0.043 | 0.128 | -0.085 [-0.121, -0.051] |
| bm25 | 3x | 0.991 | 0.051 | 0.049 | 0.057 | 0.138 | -0.082 [-0.112, -0.046] |
| bm25 | 10x | 0.988 | 0.060 | 0.051 | 0.057 | 0.124 | -0.067 [-0.099, -0.035] |
| bm25 | 30x | 0.983 | 0.056 | 0.049 | 0.050 | 0.110 | -0.060 [-0.094, -0.025] |
| bm25 | 100x | 0.976 | 0.047 | 0.043 | 0.060 | 0.106 | -0.046 [-0.074, -0.010] |
<!-- /table:f6 -->

With $\delta=1-\alpha$ meta-recognition fires on almost every null (FRR 0.976 or more);
with the $\delta$ suggested in [2], on 0.201 to 0.268 of dense nulls and 0.047 to 0.062 of
BM25 nulls. It has no stated level, so by the post hoc rule **F6 does not hold for any
scorer**. With a threshold refitted on labels to the gap test's FRR, its answer rate on
the dense scorers is close to the gap test's and mostly below it: 13 of the 15 point
differences favour the gap test, by at most 0.018, and of the 15 intervals three lie
below 0, five end at 0 and seven extend above it. On BM25 the gap test answers more often
at every size. The gap test therefore adds a known level without calibration, and on
dense scores little power. The Weibull is fitted to 20 scores here; [2] uses longer
tails.

**The outcome against F6, in plain words.** §8 words the row as "Meta-recognition matches
the gap test on FRR and answer rate at every size", with the consequence "The method adds
nothing over Scheirer et al. The contribution reduces to the propositions and the two
laws".

- *As published, meta-recognition does not match the gap test.* It has no fixed FRR. At
  the $\delta$ of [2] it fires on 0.201 to 0.268 of the dense nulls, where the gap test
  fires on 0.007 to 0.019. F6 does not hold as worded.
- *Calibrated on labels, it comes close on dense scores.* With its threshold set on
  labelled nulls to the gap test's FRR, the interval of the difference in answer rate
  includes 0 in 12 of the 15 dense cells, and the largest point difference is 0.018. It
  still matches at every size on no scorer: for each dense scorer one interval lies
  below 0, and on BM25 all five do.
- *What follows.* On dense scores the gap test adds over [2] a level that is known in
  advance without labelled nulls, and at most 0.018 in answer rate. It is also too weak
  to use (Section 3.1). So the consequence that F6 names is reached without F6: the
  contribution of this report reduces to the propositions and the measurements, and
  it does not include a method that improves on [2] in practice.
- The rule for "matches" and the label-calibrated comparison were both defined after
  the outputs existed. This reading is post hoc and decides nothing pre-registered.

## 7. Limits

- **Category II is not covered.** A score cannot separate "related but does not answer"
  from "answers", and all of the dataset's own unanswerable questions are of this kind.
  With 19 held-out memories, Table A3 is too small to rank the rules.
- **Synthetic distractors.** A null is a question paired with another simulated user's
  haystack, and growth adds other users' sessions. A real user's unrelated items share
  topics and style. 2,025 sessions occur in both the development and the held-out
  haystacks.
- **One dataset.** LoCoMo was not run (Section 9).
- **The calibration library is about as large as the target memory.** C's thresholds come
  from 39,316 labelled null pairs over 87,631 items; a 100x memory holds a median of
  49,006. The correction reached sizes of the same order as its library and no larger. A
  deployment would need null queries and unrelated items at about the scale it wants a
  guarantee for.
- **Also:** labels on point estimates with wide intervals (Section 2.3); one draw per
  memory; one tail size; no theorem for C or for the margin; retrieval only, with no
  answer generated or judged.

## 8. Disclosures, deviations and known issues

**The Step 1 checkpoint failed** (§8.2.13). The numerical check of Proposition 1 required
every $|z|$ to be at most 3 over 48 comparisons. Three exceeded it, all at one memory size
and sharing one set of draws: $z=-3.74$, $-3.15$, $-3.35$. A replication with fresh seeds
gave a largest $|z|$ of 1.43 and the verdict "chance". Its rule was written after the
failure, so it is a diagnostic; the checkpoint stays failed. The capacity check also
failed in one cell ($z=+3.09$; replication $+1.28$), with the same status.

**The pilot's drift observation is exploratory** (§8.2.13). In the pilot a top-score
threshold matched to an FRR of 0.009 at N0 fired on 0.0905 of the nulls at 10x. Comparing
that with Proposition 3, and making the corrected threshold the primary line because of
it, were not planned. It counts neither for nor against Proposition 3.

**Two failure rows were relaxed after data had been seen** (§8). F4 changed from "rises
with the size" to "rises above the level". F5 for Proposition 3 changed its prediction
from the own-haystack formula to the protocol's growth law, after that formula
under-predicted the pilot's 10x FRR.

**Development data examined before Amendment 2** are listed in §8.2.11. They informed the
choice of estimator and the prediction that Claim B would not be met.

**The development gate failed once** (Table A7). In the first run one guard failed for
bge-small and MiniLM, at a threshold that only the secondary-level F5 prediction uses
(0.6890 and 0.4819): one calibration row each had its last stored score above it, by
0.0086 and 0.0265. The author decided to store more scores per calibration pair and rerun;
nothing else changed. The rerun passed, and an equality check found every shared threshold
and pooled rate identical (§8.2.9). Both runs are committed.

**The emphasis of this report was chosen after the results.** §8.2.5 named a main finding
in advance for this outcome; Section 3.2 gives it with its readings.

**The held-out run was stopped once and resumed.** §8.2.10 allows a resume after a crash.
This was a deliberate stop by the author, during the first scorer's pass. The run was
resumed with unchanged code under the conditions of §8.2.15 (same device, libraries and
cache). The manifest shows the trace: bge-small's embedding cache
held 169,750 keys when the resumed run started, the other dense scorers' 87,830, so part
of the bge-small embeddings came from the stopped part. Readings and labels are computed
by code after all four scorers finish; none existed before the resume. The machine also
slept during the resumed run. Start, stop and elapsed times are in no committed file and
are not reported.

**Post hoc work.** The F4 recheck, the F6 baseline, and this report's table generator and
number checker were written after the held-out outputs existed. They are in
`research/posthoc/`, outside the frozen code; the manifest records that the frozen code
was unchanged at the run.

**Wording edits after the run.** On 2026-12-07 one sentence of `PROOFS.md`, Section 9,
which describes the review of its first draft, was reworded; no statement or proof
changed. The frozen config names the earlier version by commit (`11f5bf6`). Notes,
docstrings and header comments in the design scratch were reworded the same day, with
no change to code or logs (`docs/research/amendment2/README.md`). `PROPOSAL.md` was
not edited after the freeze.

**Other deviations, all fixed before the held-out read.** MiniLM runs at 256 tokens
(§8.2.8). Held-out memories grow from the held-out pool, and the full-pool size was not
run (§7.3). One draw per memory replaces ten seeds (§7.7). O-ho at the secondary level is
an addition to the proposal (§8.2.15).

**Known issues.**

- `amend2_dev._memory_rows` parses a flag with `bool("False")`, which is true. No
  committed number goes through that path (§8.2.15).
- The test that rebuilds the development split from the dataset is skipped, because it
  would parse held-out entries (§8.2.15).
- One table heading in the held-out `SUMMARY.md` names the FRR wrongly: it says "refusal"
  where §5.1 says "retrieval". The file comes from frozen code and is left as committed;
  the numbers under the heading are the FRR as defined here.
- The same wrong word is in the frozen code that writes that heading
  (`research/abstention/experiments/amend2_heldout_report.py`, line 67). It is left
  unchanged, because the code digest of the run covers the file.
- The committed `manifest.json` and `state.json` of the held-out run record the absolute
  path of the local embedding cache.

## 9. Not done

- **The LoCoMo replication** (Step 8). LoCoMo was not opened.
- **The ablations of §7.8:** other tail and block sizes, duplicates, truncation length,
  approximate retrieval, I-a against I-b on held-out data, the shape-corrected variant.
- The comparison of Proposition 4 with real answer rates (Step 5).
- The other baselines of §7.5: the NQC-style score, the shape-feature classifier, the
  generalised-Pareto tail.
- AUROC, held-out calibration plots, the levels 0.01 and 0.20 on held-out data, and any
  analysis of the committed held-out I-b rows.
- The appendix on wiring the test into the product's search service.
- A full reproduction from a clean clone (Section 11 lists what was run).

## 10. Related work

This follows §4. "Record": the bibliographic record was confirmed on 2026-12-07 against
the publisher, the ACL Anthology, arXiv or Crossref; the paper was not read in full.
"Unverified": as described in §4, not checked again for this report.

| Work | Relation to this report | Checked |
|---|---|---|
| Meta-recognition [2] | The closest method: a Weibull fitted to the top non-match scores of one query, testing whether the best score is an outlier. No closed-form null, no analysis in the memory size | Record; Algorithm 1 read in a preprint and the authors' copy; reference implementation read; publisher's final version not opened |
| Barnett and Lewis [3]; Rényi [4] | Ratios of spacings of exponential samples are textbook material, and the spacing representation is attributed to Rényi. The gap statistic is not new mathematics | Records. That [3] covers these tests: unverified, the book was not opened. That [4] contains the representation: secondary sources only |
| Reimers and Gurevych [5] | Dense false positives grow with index size | Record |
| Meivar and Avidan, [arXiv:2610.17986](https://arxiv.org/abs/2610.17986) | Rank of a positive at scale | Unverified |
| TRAQ [6], C-RAG [7] | Conformal guarantees at a fixed corpus; they assume exchangeable calibration and test data, which a growing memory breaks | Records |
| Bacellar, [arXiv:2609.22056](https://arxiv.org/abs/2609.22056); conformal snippet filtering, [arXiv:2511.17908](https://arxiv.org/abs/2511.17908) | Abstention at a fixed corpus | Unverified |
| Veselý et al., [arXiv:2609.11646](https://arxiv.org/abs/2609.11646); coherence-based predictors, [arXiv:2310.11405](https://arxiv.org/abs/2310.11405) | Score-shape features, supervised or for ranking quality | Unverified |
| Tail-Aware Adaptive-k, [arXiv:2606.11907](https://arxiv.org/abs/2606.11907) | Tail fits for truncation | Unverified |
| Amsaleg et al. [8] | Extreme values and intrinsic dimension in similarity search | Record |
| LongMemEval [1] | 500 questions, 30 of them abstention questions | Record and counts; venue from the arXiv record |
| LoCoMo [9] | 446 adversarial questions among 1,986 | Record and counts |
| A community study ([pull request](https://github.com/gioalvari/agent-memory-layer/pull/1)) | Absolute-score conformal thresholds on LongMemEval-S | Unverified; unreviewed |

**What this report adds, within §4.** Of the four gaps §4 names, this report supplies (a)
a validity class for the gap test, with proofs and a held-out check of its level; (b) a
measured drift of a calibrated threshold, with a growth law that predicted it within the
pre-registered band at the deciding level; and (d) an evaluation that keeps "nothing
related" apart from "related, does not answer", on one dataset. It does not supply (c), a
capacity statement tested on real data. §4 rests on two searches per topic, which is not
proof that no such work exists.

## 11. Reproduction

Python 3.13. The held-out run used `torch` 2.13.0, `transformers` 5.14.1 and
`sentence-transformers` 6.2.0 on Apple silicon (`mps`). Model revisions and the dataset
hash are pinned in `research/abstention/config/amendment2_frozen.json`.

```bash
uv sync --extra research
# LongMemEval-S, pinned by SHA-256 (needs benchmarks/longmemeval/requirements-bench.txt):
python benchmarks/longmemeval/scripts/run_benchmark.py download --variant s

make research-step1               # synthetic study                 results/step1
.venv/bin/python -m research.abstention.experiments.step1_diagnostics  # step1/diagnostics
make research-step2               # pilot, development split        results/step2
make research-step2-shape         # exploratory shape variant       results/step2_shape
make research-amend2-dev          # development stage, first run    results/amend2_dev
make research-amend2-dev-rerun    # gate rerun                      results/amend2_dev_rerun
make research-amend2-dev-compare  # equality check of the two runs
make research-amend2-freeze       # frozen config
make research-amend2-heldout      # the held-out run                results/amend2_heldout
make research-posthoc-f4          # post hoc F4 recheck             results/posthoc_f4
make research-posthoc-f6          # post hoc F6 baseline            results/posthoc_f6
make research-paper               # the tables of this report, then the number check
```

Result folders are under `research/abstention/results/`.

- The held-out runner does not overwrite. A second run needs a clean tree and
  `--out research/abstention/results/amend2_heldout_<name> --post-hoc`, and is labelled
  "post hoc, not pre-registered".
- The embedding cache is `~/.cache/metronix-research`, or `ABSTENTION_EMBEDDING_CACHE`.
- **Run for this report on 2026-12-07:** the last three commands, `make research-check`
  and the tests under `tests/unit/research/`. The last three commands were also run in a
  fresh clone of the branch, with the same virtual environment. They reproduced every
  committed output; the four `.csv.gz` files of the F6 baseline have the same content
  and a different gzip timestamp, so git shows them as modified after a rerun.
- **Not rerun for this report:** every other command, including the dataset download.
  Their committed outputs are from the original runs, at the commits named in each
  `manifest.json`.

**What the number check covers.** `make research-paper` regenerates every table and fails
if a table in this file differs, or if a decimal number or an integer of 100 or more in
the text outside Sections 10 and 11 and the references occurs neither in a generated table
nor in `docs/research/paper/sources.json` (a committed file and a JSON path or quoted line
per number). Smaller integers are not checked. The check confirms that a number occurs in
the result files, not that a sentence uses it correctly.

## References

1. D. Wu, H. Wang, W. Yu, Y. Zhang, K.-W. Chang, D. Yu. LongMemEval: Benchmarking Chat
   Assistants on Long-Term Interactive Memory. arXiv:2410.10813, 2024; ICLR 2025 according
   to the arXiv record.
2. W. J. Scheirer, A. Rocha, R. J. Micheals, T. E. Boult. Meta-Recognition: The Theory and
   Practice of Recognition Score Analysis. IEEE TPAMI 33(8), 1689–1695, 2011.
   doi:10.1109/TPAMI.2011.54.
3. V. Barnett, T. Lewis. Outliers in Statistical Data, 3rd ed. Wiley, 1994.
4. A. Rényi. On the theory of order statistics. Acta Mathematica Academiae Scientiarum
   Hungaricae 4, 191–231, 1953. doi:10.1007/BF02127580.
5. N. Reimers, I. Gurevych. The Curse of Dense Low-Dimensional Information Retrieval for
   Large Index Sizes. ACL-IJCNLP 2021 (short papers), 605–611. arXiv:2012.14210.
6. S. Li et al. TRAQ: Trustworthy Retrieval Augmented Question Answering via Conformal
   Prediction. NAACL 2024. arXiv:2307.04642.
7. M. Kang et al. C-RAG: Certified Generation Risks for Retrieval-Augmented Language
   Models. ICML 2024. arXiv:2402.03181.
8. L. Amsaleg et al. Estimating Local Intrinsic Dimensionality. KDD 2015, 29–38.
   doi:10.1145/2783258.2783405.
9. A. Maharana, D.-H. Lee, S. Tulyakov, M. Bansal, F. Barbieri, Y. Fang. Evaluating Very
   Long-Term Conversational Memory of LLM Agents. ACL 2024, 13851–13870. arXiv:2402.17753.

## Appendix: further tables

Table A1. The answer-rate predictions of §8.2.5 (bge-small, development data) beside the
held-out readings.

<!-- table:predictions -->
| rule | rate | size | predicted (development) | held-out |
|---|---|---|---|---|
| C (stand-in) | strict | 10x | 0.138 [0.091, 0.196] | 0.131 [0.092, 0.172] |
| C (stand-in) | plain | 10x | 0.282 [0.221, 0.372] | 0.270 [0.219, 0.323] |
| C (stand-in) | strict | 100x | 0.036 [0.011, 0.073] | 0.057 [0.032, 0.085] |
| C (stand-in) | plain | 100x | 0.131 [0.086, 0.190] | 0.177 [0.134, 0.224] |
| Margin, matched | strict | 10x | 0.138 [0.085, 0.190] | 0.110 [0.069, 0.157] |
| Margin, matched | plain | 10x | 0.207 [0.147, 0.293] | 0.160 [0.100, 0.233] |
| Margin, matched | strict | 100x | 0.060 [0.028, 0.098] | 0.064 [0.029, 0.096] |
| Margin, matched | plain | 100x | 0.134 [0.091, 0.185] | 0.145 [0.081, 0.204] |
| Gap, matched | strict | 10x | 0.085 [0.047, 0.126] | 0.071 [0.028, 0.100] |
| Gap, matched | plain | 10x | 0.133 [0.085, 0.184] | 0.085 [0.035, 0.126] |
| Gap, matched | strict | 100x | 0.050 [0.025, 0.082] | 0.032 [0.011, 0.067] |
| Gap, matched | plain | 100x | 0.097 [0.067, 0.138] | 0.071 [0.039, 0.141] |
<!-- /table:predictions -->

Table A2. FRR of the two rules deployed unchanged at every size, $\alpha=0.05$.

<!-- table:deployed -->
| scorer | rule | N0 | 3x | 10x | 30x | 100x |
|---|---|---|---|---|---|---|
| bge-small | margin, deployed | 0.054 | 0.054 | 0.050 | 0.056 | 0.052 |
| bge-small | gap test | 0.007 | 0.009 | 0.015 | 0.013 | 0.014 |
| minilm | margin, deployed | 0.053 | 0.060 | 0.061 | 0.050 | 0.042 |
| minilm | gap test | 0.007 | 0.012 | 0.019 | 0.017 | 0.018 |
| e5-base | margin, deployed | 0.049 | 0.054 | 0.056 | 0.047 | 0.035 |
| e5-base | gap test | 0.014 | 0.009 | 0.011 | 0.015 | 0.013 |
| bm25 | margin, deployed | 0.050 | 0.066 | 0.092 | 0.089 | 0.090 |
| bm25 | gap test | 0.044 | 0.049 | 0.051 | 0.049 | 0.043 |
<!-- /table:deployed -->

Table A3. Fire rate on the 19 held-out Category II memories, $\alpha=0.05$.

<!-- table:category-two -->
| scorer | rule | N0 | 3x | 10x | 30x | 100x |
|---|---|---|---|---|---|---|
| bge-small | C | 0.16 | 0.00 | 0.00 | 0.00 | 0.00 |
| bge-small | margin, deployed | 0.16 | 0.11 | 0.05 | 0.05 | 0.00 |
| bge-small | gap, deployed | 0.00 | 0.00 | 0.00 | 0.11 | 0.00 |
| minilm | C | 0.32 | 0.05 | 0.05 | 0.05 | 0.05 |
| minilm | margin, deployed | 0.05 | 0.05 | 0.05 | 0.11 | 0.05 |
| minilm | gap, deployed | 0.00 | 0.00 | 0.00 | 0.00 | 0.05 |
| e5-base | C | 0.37 | 0.21 | 0.16 | 0.11 | 0.00 |
| e5-base | margin, deployed | 0.26 | 0.21 | 0.21 | 0.05 | 0.05 |
| e5-base | gap, deployed | 0.00 | 0.05 | 0.11 | 0.00 | 0.00 |
| bm25 | C | 0.32 | 0.16 | 0.05 | 0.00 | 0.00 |
| bm25 | margin, deployed | 0.16 | 0.11 | 0.05 | 0.05 | 0.00 |
| bm25 | gap, deployed | 0.05 | 0.11 | 0.00 | 0.05 | 0.00 |
<!-- /table:category-two -->

Table A4. Hub diagnostic (§8.2.7).

<!-- table:hub -->
| scorer | false fires of C at 100x | on the most frequent top item | share | items tied for most frequent | their combined share | above 0.10 | FRR of C at 100x without that item's false fires |
|---|---|---|---|---|---|---|---|
| bge-small | 87 | 4 | 0.046 | 5 | 0.230 | no |  |
| minilm | 91 | 6 | 0.066 | 1 | 0.066 | no |  |
| e5-base | 28 | 4 | 0.143 | 1 | 0.143 | yes | 0.0160 (24 of 1501) |
| bm25 | 86 | 4 | 0.047 | 3 | 0.140 | no |  |
<!-- /table:hub -->

Table A5. C on held-out Category I at the secondary level $\alpha=0.10$.

<!-- table:corrected-secondary -->
| scorer | 3x | 10x | 30x | 100x |
|---|---|---|---|---|
| bge-small | 0.0864 | 0.0811 | 0.0997 | 0.0924 |
| minilm | 0.0844 | 0.1050 | 0.0983 | 0.0957 |
| e5-base | 0.0791 | 0.0718 | 0.0804 | 0.0850 |
| bm25 | 0.0910 | 0.0957 | 0.1243 | 0.1415 |
<!-- /table:corrected-secondary -->

Table A6. C beside O-dev, and beside the growth law refitted on the 90,132 eligible
held-out pairs at C's frozen threshold (discussion only, §8.2.10).

<!-- table:transfer -->
| scorer | size | FRR of C | FRR of O-dev | growth law at C's threshold, held-out pairs |
|---|---|---|---|---|
| bge-small | 3x | 0.0498 | 0.0525 | 0.0489 |
| bge-small | 10x | 0.0405 | 0.0498 | 0.0560 |
| bge-small | 30x | 0.0445 | 0.0598 | 0.0531 |
| bge-small | 100x | 0.0578 | 0.0631 | 0.0651 |
| minilm | 3x | 0.0439 | 0.0465 | 0.0546 |
| minilm | 10x | 0.0505 | 0.0664 | 0.0538 |
| minilm | 30x | 0.0445 | 0.0452 | 0.0526 |
| minilm | 100x | 0.0605 | 0.0625 | 0.0679 |
| e5-base | 3x | 0.0365 | 0.0419 | 0.0468 |
| e5-base | 10x | 0.0399 | 0.0439 | 0.0462 |
| e5-base | 30x | 0.0332 | 0.0385 | 0.0419 |
| e5-base | 100x | 0.0186 | 0.0206 | 0.0209 |
| bm25 | 3x | 0.0412 | 0.0605 | 0.0514 |
| bm25 | 10x | 0.0532 | 0.0591 | 0.0611 |
| bm25 | 30x | 0.0591 | 0.0532 | 0.0657 |
| bm25 | 100x | 0.0571 | 0.0571 | 0.0629 |
<!-- /table:transfer -->

Table A7. The development gate of §8.2.9, first run and rerun.

<!-- table:gate -->
| run | scorer | pooled FRR 10x | pooled FRR 100x | 8.2.3 guards | gate |
|---|---|---|---|---|---|
| first run | bge-small | 0.040 | 0.050 | fail | not passed |
| first run | minilm | 0.043 | 0.067 | fail | not passed |
| first run | e5-base | 0.045 | 0.042 | hold | passed |
| first run | bm25 | 0.043 | 0.062 | hold | passed |
| rerun | bge-small | 0.040 | 0.050 | hold | passed |
| rerun | minilm | 0.043 | 0.067 | hold | passed |
| rerun | e5-base | 0.045 | 0.042 | hold | passed |
| rerun | bm25 | 0.043 | 0.062 | hold | passed |
<!-- /table:gate -->
