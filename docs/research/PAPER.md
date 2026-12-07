# Abstention in a growing agent memory: holding a false-retrieval rate as the memory grows, and what it cost the rules tested

Drachev Peter

Technical report, 2026-12-07. Branch `research/scale-free-abstention`. Not published, not
peer reviewed.

The plan, the pre-registered rules and every amendment are in
[`PROPOSAL.md`](PROPOSAL.md); §n points to one of its sections. This report can be read without it: the terms it needs are defined here, and Appendix A maps each name used here to the
proposal's code and section. Proofs are in [`PROOFS.md`](PROOFS.md). Every table and
figure is generated from committed result files, and a checker compares the numbers in
the text with those files (Section 11).

## Introduction

An assistant with a long-term memory answers a question by searching what it has stored
and passing the best matches on. A search always has a best match. If the user asks about
something that was never stored, the search still returns its top results, and the
assistant may answer from material that has nothing to do with the question. The memory
needs a way to say "nothing relevant is stored" and return nothing. That is called
abstention.

The obvious fix is a cut-off on the score. Every search result comes with a similarity
score. Pick a number, and return results only when the best score is above it. To pick
the number, collect queries that are known to have nothing relevant in the memory, and
set the cut-off so that only a small share of them get past it: for example 0.05, which
is one such query in every twenty. That share is the false-retrieval rate. A cut-off is
cheap, needs no second model, and works with any search engine.

The difficulty is that a memory grows. Every added item is one more chance for something
unrelated to score high by accident, so the best unrelated score creeps up as the memory
fills. A cut-off that let one in twenty through on a small memory lets more through on a large
one. A memory that grows a hundredfold would need its cut-off set again and again, each
time with fresh examples of queries that have nothing relevant in a memory of the new
size.

This report tests what can be done about that from the scores alone. It takes a public
benchmark of long conversations, builds memories from a few hundred items to tens of
thousands, and measures three kinds of rule. The first is a fixed cut-off. The second is
a cut-off that is raised by a formula as the memory grows and is calibrated on small
memories only. The third kind looks at the gap between the best score and the scores
just below it, which should depend less on the size; one such rule comes with a proof,
under an assumption about the scores, that its false-retrieval rate cannot exceed the
chosen one, and it needs no calibration at all. The main rules, their pass marks and the main
analysis were fixed in writing before the final data were read. Three analyses were added
afterwards and are marked post hoc. Outcomes that went
against the plan are reported with the rest.

The answer, in brief. A fixed cut-off fails as feared: set for a false-retrieval rate of
0.05, it reaches 0.639 at a hundred times the size, on the main search model. The rate
can be held. The corrected cut-off stayed near 0.05 on two of the three neural search
models, on evidence that is wide rather than tight, and on all three the rule with the proof
never exceeded its rate. But holding the rate was expensive for every rule tested. With the
rate near 0.05, on the main search model, the corrected cut-off kept about two thirds of the questions that plain
search answers correctly with its top result on a small memory, and about a quarter at a
hundred times the size. At the larger sizes, on the neural search models, it did not answer
detectably more often than a simple margin between the top two scores, and the rule with the proof almost never answered. An analysis added after the
results were known (post hoc) suggests that accepting a rate of 0.20 buys back part of
the loss, not all of it. These results come from one benchmark, for the rules tested,
with success judged by the single top result.

## Summary

This report tests rules that decide "nothing related is stored" from retrieval scores
alone, at a false-retrieval rate (FRR) fixed in advance, while the memory grows a
hundredfold. The data are LongMemEval-S [1], four scorers, and one pre-registered read of
the held-out questions. The scorer bge-small decides; two other dense scorers are
replications.

- **What held.**
  - The gap test, which reads the gap between the best score and the next 20 and uses no
    labelled data, never exceeded its level on the three dense scorers.
  - A fixed threshold, calibrated once at the native memory size, loses its level as the
    memory grows. Its FRR goes from 0.052 to 0.639 at 100x on the deciding scorer. The
    growth prediction made before the run stayed within its pre-registered band at every
    size on that scorer (0.641 predicted at 100x), with the observed rate below the
    prediction at every grown size.
  - A size-corrected threshold kept the FRR inside the pre-registered band around 0.05,
    $[0.025, 0.075]$, on two of the three dense scorers (0.0405 at 10x and 0.0578 at 100x
    on bge-small). The evidence for this is limited. At 100x the 95% interval of the
    whole procedure is $[0.019, 0.091]$ on bge-small and $[0.033, 0.098]$ on MiniLM, and
    both reach beyond the band. In a simulation made before the run, a calibration procedure
    biased to an average FRR of 0.09 still passed in 0.134 to 0.266 of runs, and a
    threshold whose own FRR is exactly 0.09 in 0.036 to 0.094.
- **What did not hold.** The gap test answers too rarely to be useful. On the dense
  scorers, at 10x and 100x, the size-corrected threshold does not answer detectably more
  often than a margin between the top two scores, whether the margin is matched to its
  FRR or calibrated once. On the third dense scorer, e5-base, its FRR fell below the band at 100x.
- **What the size-corrected threshold adds.** It fires about as often as a threshold
  recalibrated with labels at each size (a little less often in every dense cell), and it
  needs a labelled library about as large
  as the target memory. Its only advantage is that every memory in that library has the
  native size (Section 2.4).
- **Main finding, for the rules tested.** Holding the FRR near 0.05 cost every rule
  tested a substantial share of the questions that plain retrieval gets right with its
  single top item. For the thresholds on the top score the share lost is larger at 100x
  than at the native size; the margin and the gap test keep a small share at every size,
  and it does not always fall. On the deciding scorer the
  size-corrected threshold keeps 0.66 of that top-1 ceiling at the native size and 0.24
  at 100x, and no rule tested at this level reaches half of the ceiling at 10x on a dense
  scorer. Success is judged by the top item only; retrieval of several items was not
  tested. A **post hoc** analysis with in-sample thresholds finds a cost at every level
  from 0.01 to 0.20; for a threshold on the top score it grows with the size at each
  level. How large it is depends on the level: at 100x on bge-small a top-score threshold keeps 0.21 of the ceiling at an FRR
  of 0.05 and 0.56 at 0.20 (Section 4.1).
- **BM25.** The gap test's FRR sits close to its level at every size: an observation,
  with no verdict attached.
- **Meta-recognition, post hoc.** As published, meta-recognition [2] does not match the
  gap test, because it has no fixed FRR: it fires on 0.201 to 0.268 of the dense null
  cases, the gap test on 0.007 to 0.019. With its threshold set on labelled null cases to
  the gap test's FRR, it answers about as rarely as the gap test on dense scores. The gap
  test adds a level known without labels and is too weak to use, so the contribution of
  this report reduces to the propositions and the measurements; it does not include a
  method that improves on [2] in practice.

Three analyses were made after the held-out outputs existed and are marked **post hoc**
wherever they appear: a recheck of the gap test's validity, the meta-recognition
baseline, and the trade-off curves of Section 4.1.

## 1. Setting

**Data.** LongMemEval-S, pinned by hash, split by a hash of the question id into 199
development and 301 held-out questions (§7.2). A memory item is one conversation turn.
Each question comes with its own haystack of sessions, which serves as a memory.

**What is measured** (§3, §5.1).

- A *null case* (Category I) is a query against a memory that holds nothing related to
  it. It is built by pairing a question with another question's haystack (I-a), five per
  question, which gives 1,505 held-out null cases per size. The *false-retrieval rate*
  (FRR) is the share of null cases on which a rule fires, that is, reports "something
  related is stored". A second construction, which removes every session that holds
  the answer from the question's own haystack (I-b), was compared with the first in the
  pilot on development data and did not differ materially by the pilot's rule
  (`research/abstention/results/step2/SUMMARY.md`). On held-out data it was scored and
  stored but not analysed (Section 9).
- An *answerable case* (Category III) is a question against its own haystack: 282
  held-out cases. The *strict answer rate* of a rule is the share of answerable cases on
  which the rule fires and the top item is evidence. The *top-1 ceiling* is the share
  whose top item is evidence, with no abstention rule. No rule's strict answer rate can
  exceed it.
- A *related-unanswerable case* (Category II) has related content in memory but not the
  answer. The dataset's own abstention questions are of this kind (II-a); 19 are
  held-out. No guarantee is claimed for them.

**Sizes.** A memory starts as one haystack, its *native size* (N0), and grows by whole
sessions from other held-out haystacks to 3x, 10x, 30x and 100x its native number of
items. The sizes are nested, with one draw per memory (§8.2.8).

Table 1. Items per held-out null-case memory.

<!-- table:sizes -->
| size | memories | fewest items | median | most items |
|---|---|---|---|---|
| native | 1,505 | 396 | 490 | 602 |
| 3x | 1,505 | 1,192 | 1,476 | 1,817 |
| 10x | 1,505 | 3,962 | 4,908 | 6,033 |
| 30x | 1,505 | 11,884 | 14,705 | 18,068 |
| 100x | 1,505 | 39,609 | 49,006 | 60,206 |
<!-- /table:sizes -->

**Scorers** (§8.2.8). bge-small is the *deciding scorer*: its results set the verdicts.
MiniLM and e5-base are replications. These three are dense (embedding) scorers. BM25,
with corpus statistics frozen per split, is a scope statement with no verdict.

**Rules.** Each rule reads the top 21 scores of a query,
$s_{(1)}\ge\dots\ge s_{(21)}$, and fires or abstains. The gap test (§5.1) uses
$D_i=i\,(s_{(i)}-s_{(i+1)})$, $R_k=D_1\big/\tfrac{1}{k-1}\sum_{i=2}^{k}D_i$ and
$p_k=(1+R_k/(k-1))^{-(k-1)}$, with $k=20$; $R_k$ is called the *gap statistic* below. The
*margin* is $s_{(1)}-s_{(2)}$. The *calibration pairs* are the 39,316 pairs of a
development question and another development question's haystack, at the native size,
that are eligible under §8.1; they cover 87,631 items. The level $\alpha$ is the FRR a
rule aims at.

| Rule | Fires when | Threshold set on |
|---|---|---|
| Gap test | $p_k\le\alpha$ | nothing: no labels, no calibration |
| Fixed threshold (U) | $s_{(1)}>\hat\tau_1$ | the $1-\alpha$ quantile of the top score over the calibration pairs, once |
| Size-corrected threshold (C) (§8.2.3) | $s_{(1)}>\hat\tau_m$ at size factor $m$ | the smallest threshold whose estimated FRR at $m$ times the native size is at most $\alpha$; the estimate treats added items as draws without replacement from the same question's other calibration items |
| Fixed margin | $s_{(1)}-s_{(2)}>\tau$ | the calibration pairs, once, at the native size |
| Matched margin; matched gap statistic | as the margin; $R_k>r$ | the held-out null cases at each size, to fire on at most as many of them as the size-corrected threshold |
| Threshold recalibrated at each size (O-dev) | $s_{(1)}>t$ | 995 development null cases built at each size, with labels; applied unchanged to held-out data |
| In-sample oracle (O-ho) | $s_{(1)}>t$ | the held-out null cases themselves at each size, with labels, to fire on at most 0.05 of them; a reference point, not a rule that could be deployed |

**Claims and verdicts** (§8.2.1, §8.2.6). The level $\alpha=0.05$ decides; $\alpha=0.10$
is secondary. The proposal's claim was read as two claims, each with its own verdict.
"Verdict" and "label" below mean the pre-registered outcome of a claim (met, not met,
replicated, not replicated); "labels" on data mean that the null cases are known to be
null.

- *Rate claim* (Claim A): the size-corrected threshold's held-out FRR lies in the band
  $[0.025, 0.075]$ at 10x and 100x, and the growth prediction for the fixed threshold
  holds (the growth-prediction check below).
- *Advantage claim* (Claim B): the size-corrected threshold's strict answer rate exceeds
  that of the matched margin and of the matched gap statistic at 10x and 100x, each with
  the 2.5th percentile of a paired bootstrap above 0.

**Checks** (§8). The proposal listed in advance the outcomes that would count as
failures. This report calls each one a check and says that it passed when the failure
did not occur. One more, a stop if the gap test over-fired in the pilot, did not occur
(Table 6).

- *Conservativeness check* (F2): on development null cases at the native size, the gap
  test's FRR is not below $0.6$ of its level at both levels. If it is, the test is valid but conservative.
- *Weakness check* (F3): at the native size and $\alpha=0.05$, on development data, the gap
  test fires on at least 0.80 times as many answerable cases as a margin matched to its
  FRR. If not, the test is too weak to be useful.
- *Validity check* (F4): on held-out null cases the gap test's FRR does not rise above its
  level. For each scorer the check covers six cells: the native size, 10x and 100x, at
  both levels. In each cell its p-value is the share of bootstrap resamples with the FRR
  at or below $\alpha$, and the check fails if that is below $0.05/6$ in any cell.
- *Growth-prediction check* (F5): the fixed threshold's observed FRR stays within the
  bootstrap band of the prediction at every size but at most one. The proposal's row also
  covers the answer-rate law of Proposition 4, which was not evaluated (Section 9).
- *Baseline check* (F6): meta-recognition [2] does not match the gap test on FRR and
  answer rate at every size. If it matched, the method would add nothing over [2].

**Stages.** The work ran as a synthetic study (Step 1); a pilot on development data
(Step 2), in which two checks failed and stopped the work for review; an amended plan
(Amendment 2, §8.2), which made the size-corrected threshold the primary line; a
development stage with a gate; a freeze; and one held-out run.

**Statistics.** Held-out intervals are cluster bootstraps over the held-out questions,
10,000 resamples. The procedure intervals and the bands of the growth-prediction check
also resample the development questions, and the pilot's intervals resample only those;
each uses 2,000 resamples (§8.2.7). Thresholds, seeds and analysis code were frozen in
commit `0d817d0` before the single read of the held-out questions (§8.2.10). That run was
stopped once and resumed (Section 8).

## 2. What held

### 2.1 Proposition 2 and the validity of the gap test

**Statement.** If the null scores of a query are independent draws from a distribution
whose upper tail has an increasing hazard rate, then, when the top $k+1$ scores lie in that
tail, $\Pr(p_k\le\alpha)\le\alpha$ at every memory size. With an exponential tail the
p-value is exactly uniform (Proposition 1); with a decreasing hazard rate the inequality
reverses. Proofs: `PROOFS.md`, Sections 2 to 4; the repository records no review of them
from outside this project.

**Synthetic study.** Over 16 families with exponential or increasing-hazard tails, sizes
up to one million and three values of $k$, no sample broke the pathwise inequality and no
cell over-fired significantly at a family-wise level of 0.01. The five decreasing-hazard
families over-fired, as the proposition says: by up to 4.94 times the level in the cells
its summary tabulates ($k=20$, $\alpha=0.05$). The pre-registered checkpoint for
Proposition 1 failed (Section 8).

**Held-out scores.**

Table 2. The gap test on held-out null cases: FRR by size, the smallest p-value of the
validity check, and the slope of logit FRR on $\log_{10}$ of the size factor.

<!-- table:gap-test -->
| scorer | level | native | 3x | 10x | 30x | 100x | 95% interval at 100x | smallest p-value of the validity check | slope [95%] |
|---|---|---|---|---|---|---|---|---|---|
| bge-small | 0.05 | 0.007 | 0.009 | 0.015 | 0.013 | 0.014 | [0.007, 0.022] | 1.0000 | 0.36 [0.02, 0.75] |
| bge-small | 0.1 | 0.026 | 0.036 | 0.039 | 0.039 | 0.050 | [0.037, 0.064] | 1.0000 | 0.30 [0.10, 0.50] |
| MiniLM | 0.05 | 0.007 | 0.012 | 0.019 | 0.017 | 0.018 | [0.010, 0.027] | 1.0000 | 0.47 [0.12, 0.87] |
| MiniLM | 0.1 | 0.031 | 0.029 | 0.038 | 0.042 | 0.045 | [0.033, 0.058] | 1.0000 | 0.24 [0.05, 0.43] |
| e5-base | 0.05 | 0.014 | 0.009 | 0.011 | 0.015 | 0.013 | [0.007, 0.020] | 1.0000 | 0.07 [-0.28, 0.40] |
| e5-base | 0.1 | 0.033 | 0.031 | 0.035 | 0.034 | 0.033 | [0.023, 0.044] | 1.0000 | 0.02 [-0.20, 0.23] |
| BM25 | 0.05 | 0.044 | 0.049 | 0.051 | 0.049 | 0.043 | [0.031, 0.057] | 0.4487 | -0.01 [-0.21, 0.19] |
| BM25 | 0.1 | 0.080 | 0.095 | 0.099 | 0.092 | 0.082 | [0.064, 0.102] | 0.5477 | 0.01 [-0.15, 0.16] |

Largest count of resamples with FRR above the level in any cell (post hoc recheck): bge-small 0 of 10,000; MiniLM 0 of 10,000; e5-base 0 of 10,000; BM25 5514 of 10,000. Largest resampled FRR over the 18 dense cells (post hoc recheck): 0.0372 at level 0.05; 0.0757 at level 0.1.
<!-- /table:gap-test -->

On the dense scorers the FRR is below the level in every cell. **The validity check, as
amended (§8), passed on every dense scorer:** the gap test's FRR did not rise above its
level. The check's p-value, the share of resamples with the FRR at or below $\alpha$, is
1.0000 in all 18 cells (three scorers by six cells). **Post hoc** recheck from the committed rows, with independent
code (`research/abstention/results/posthoc_f4/`): in each of the 18 cells no resample has
an FRR above $\alpha$; the largest resampled FRR is 0.0372 at $\alpha=0.05$ and 0.0757 at
$\alpha=0.10$; every point FRR and p-value equals the run's.

Three qualifications.

- Valid is not exact. At $\alpha=0.05$ the dense FRRs are 0.007 to 0.019, less than half
  of the level. That is the weakness of Section 3.1.
- The proposition's assumptions were not verified on real scores. An exploratory fit on
  development null cases gave a tail-shape estimate of 6.68, a bounded tail lighter than
  exponential (§8.2.12).
- On bge-small and MiniLM the FRR rises towards the level as the memory grows (the slope
  intervals exclude 0). The validity check first read "rises with the size" and would
  have failed; it was changed to "rises above the level" after the pilot had shown the
  rise (Section 8).

### 2.2 A fixed threshold drifts

Proposition 3 says that a threshold calibrated to level $\alpha$ at one size has an FRR
of at least $\alpha$ at any larger size, and gives a formula for it when the added items
follow the same null distribution as the items of the native memory. Table 3 calls that
the *formula first proposed*. In this protocol the added items come from other
haystacks, so the amended plan replaced it with a *growth law* that treats them as draws
from the pool of other haystacks (§8.2.2). The *growth prediction* is that law
evaluated at the fixed threshold on development pairs.

![Figure 1. False-retrieval rate of the fixed threshold against memory size, observed and predicted, per scorer](paper/figures/drift.svg)

Figure 1. FRR of the fixed threshold on held-out null cases against memory size,
$\alpha=0.05$, one panel per scorer. Solid line: observed, with its 95% interval as a
band. Dashed line: the growth prediction, estimated on development pairs and frozen
before the run; at the native size it is 0.05 by calibration. Dotted line: the target
rate. The figure plots the numbers of Table 3
(`docs/research/paper/figures/drift.csv`).

Table 3. The fixed threshold on held-out null cases, $\alpha=0.05$. "Predicted" is the
growth law of §8.2.2, estimated on development pairs and frozen before the run.

<!-- table:drift -->
| scorer | size | observed FRR of the fixed threshold | predicted | formula first proposed | 95% band of observed minus predicted |
|---|---|---|---|---|---|
| bge-small | native | 0.052 | 0.050 (by calibration) |  |  |
| bge-small | 3x | 0.131 | 0.155 | 0.122 | [-0.060, 0.009] |
| bge-small | 10x | 0.265 | 0.316 | 0.263 | [-0.112, 0.006] |
| bge-small | 30x | 0.432 | 0.468 | 0.420 | [-0.111, 0.033] |
| bge-small | 100x | 0.639 | 0.641 | 0.587 | [-0.086, 0.069] |
| MiniLM | native | 0.058 | 0.050 (by calibration) |  |  |
| MiniLM | 3x | 0.128 | 0.160 | 0.125 | [-0.065, 0.004] |
| MiniLM | 10x | 0.283 | 0.335 | 0.278 | [-0.106, 0.017] |
| MiniLM | 30x | 0.482 | 0.501 | 0.451 | [-0.091, 0.056] |
| MiniLM | 100x | 0.674 | 0.682 | 0.628 | [-0.076, 0.062] |
| e5-base | native | 0.052 | 0.050 (by calibration) |  |  |
| e5-base | 3x | 0.124 | 0.158 | 0.124 | [-0.063, 0.003] |
| e5-base | 10x | 0.266 | 0.329 | 0.272 | [-0.116, -0.003]; observed below prediction |
| e5-base | 30x | 0.454 | 0.504 | 0.449 | [-0.122, 0.026] |
| e5-base | 100x | 0.656 | 0.685 | 0.633 | [-0.101, 0.051] |
| BM25 | native | 0.059 | 0.050 (by calibration) |  |  |
| BM25 | 3x | 0.124 | 0.135 | 0.115 | [-0.045, 0.031] |
| BM25 | 10x | 0.272 | 0.270 | 0.233 | [-0.059, 0.075] |
| BM25 | 30x | 0.445 | 0.403 | 0.368 | [-0.034, 0.121] |
| BM25 | 100x | 0.642 | 0.549 | 0.508 | [0.011, 0.159] |
<!-- /table:drift -->

At the native size the threshold transfers to held-out data (0.052 to 0.059). At 100x its
FRR is 0.639 to 0.674 on the dense scorers.

The growth-prediction check, as amended for Proposition 3 (§8), counts the prediction as
failed at a size if the 95% band of observed minus predicted excludes 0, and the check
fails if that happens at more than one size. **At $\alpha=0.05$ the prediction held on
every dense scorer:** at every size on bge-small and MiniLM, and at every size but one on
e5-base (10x).

The fit is not exact. At every grown size every dense point estimate is below the
prediction, the direction §8.2.2 gave in advance. In point estimates the formula first proposed is
closer to the observed rate than the growth law in 9 of the 12 dense grown cells of
Table 3; the growth law is closer at 100x on bge-small and at 30x and 100x on MiniLM. No
check was registered for the first formula on held-out data, and the switch was made on
the pilot's observation (Section 8). At the secondary level, which no
verdict uses, the check failed for bge-small and e5-base (the prediction failed at 3x and
10x, with the observed rate below it both times). What was tested is this protocol's
growth law, not the formula of Proposition 3 as first stated (Section 8).

### 2.3 The size-corrected threshold keeps the FRR in its band on bge-small and MiniLM

Table 4. Frozen thresholds, $\alpha=0.05$.

<!-- table:thresholds -->
| scorer | fixed threshold (native size) | corrected for 3x | for 10x | for 30x | for 100x | fixed margin |
|---|---|---|---|---|---|---|
| bge-small | 0.7113 | 0.7483 | 0.7763 | 0.8013 | 0.8205 | 0.0473 |
| MiniLM | 0.5326 | 0.6029 | 0.6603 | 0.7050 | 0.7360 | 0.0946 |
| e5-base | 0.8297 | 0.8460 | 0.8586 | 0.8683 | 0.8799 | 0.0222 |
| BM25 | 23.54 | 29.44 | 34.23 | 38.28 | 43.19 | 5.91 |
<!-- /table:thresholds -->

Table 5. The size-corrected threshold on held-out null cases, $\alpha=0.05$. The first
interval takes the frozen threshold as given; the second also resamples development
questions and refits it. The verdict on the FRR is per scorer and is printed on the 10x
and 100x rows.

<!-- table:corrected -->
| scorer | size | fires | FRR of the size-corrected threshold | 95% interval, frozen threshold | 95% interval, whole procedure | rate in the band at 10x and 100x |
|---|---|---|---|---|---|---|
| bge-small | 3x | 75 of 1505 | 0.0498 | [0.035, 0.066] | [0.031, 0.072] |  |
| bge-small | 10x | 61 of 1505 | 0.0405 | [0.026, 0.057] | [0.021, 0.067] | met |
| bge-small | 30x | 67 of 1505 | 0.0445 | [0.028, 0.063] | [0.025, 0.078] |  |
| bge-small | 100x | 87 of 1505 | 0.0578 | [0.037, 0.081] | [0.019, 0.091] | met |
| MiniLM | 3x | 66 of 1505 | 0.0439 | [0.031, 0.059] | [0.031, 0.066] |  |
| MiniLM | 10x | 76 of 1505 | 0.0505 | [0.035, 0.067] | [0.029, 0.080] | met |
| MiniLM | 30x | 67 of 1505 | 0.0445 | [0.028, 0.063] | [0.024, 0.078] |  |
| MiniLM | 100x | 91 of 1505 | 0.0605 | [0.039, 0.084] | [0.033, 0.098] | met |
| e5-base | 3x | 55 of 1505 | 0.0365 | [0.024, 0.050] | [0.023, 0.058] |  |
| e5-base | 10x | 60 of 1505 | 0.0399 | [0.027, 0.054] | [0.023, 0.060] | not met |
| e5-base | 30x | 50 of 1505 | 0.0332 | [0.020, 0.049] | [0.013, 0.059] |  |
| e5-base | 100x | 28 of 1505 | 0.0186 | [0.009, 0.030] | [0.007, 0.068] | not met |
| BM25 | 3x | 62 of 1505 | 0.0412 | [0.028, 0.055] | [0.023, 0.068] |  |
| BM25 | 10x | 80 of 1505 | 0.0532 | [0.037, 0.072] | [0.024, 0.082] | no label |
| BM25 | 30x | 89 of 1505 | 0.0591 | [0.039, 0.081] | [0.028, 0.100] |  |
| BM25 | 100x | 86 of 1505 | 0.0571 | [0.035, 0.080] | [0.018, 0.124] | no label |
<!-- /table:corrected -->

**The rate claim is met on bge-small:** the size-corrected threshold's FRR is 0.0405 at
10x and 0.0578 at 100x, inside the band though not always below 0.05, and the growth
prediction held for the fixed threshold. **It is replicated on MiniLM** (0.0505 and
0.0605) **and not on e5-base** (Section 3.3). At the secondary level every scorer is
inside that level's band, $[0.05, 0.15]$, at every size (Table B5).

What "met" does not mean:

- The verdict is a rule on point estimates. At 100x the procedure intervals reach beyond
  the band on both scorers: $[0.019, 0.091]$ and $[0.033, 0.098]$.
- In the simulation of §8.2.6, made before the run, a procedure with a true FRR of 0.09 is
  still labelled "met" in 0.134 to 0.266 of runs, depending on the simulated world.
- No theorem bounds the size-corrected threshold's FRR; the correction is an empirical
  estimate (§8.2.2).

### 2.4 What the size-corrected threshold adds

It adds one thing, and it is a matter of convenience. A threshold recalibrated at each
size needs labelled null cases built at that size: here 995 development memories at each
size, up to 100x. The size-corrected threshold reaches about the same operating point
from native-size memories only.

- *It fires about as often, and a little less.* On bge-small its held-out FRR is 0.0405
  at 10x and 0.0578 at 100x, and the recalibrated threshold's is 0.0498 and 0.0631. On
  the dense scorers its FRR is below the recalibrated threshold's in all 12 grown cells
  (Table B6); the largest gap is 0.0505 against 0.0664, at 10x on MiniLM.
- *It answers no more often.* Its strict answer rate is equal to or below the
  recalibrated threshold's in every dense cell: on bge-small 0.131 against 0.152 at 10x
  and 0.057 against 0.057 at 100x.
- *It does not need less labelled data.* Its thresholds come from 39,316 labelled null
  pairs over 87,631 items, and a 100x memory holds a median of 49,006 items. The library
  is about as large as the memory it is corrected for, and the correction was not tested
  beyond that.

Its only advantage is that every memory in that library has the native size, so no
memory of the target size has to be built or labelled. It does not beat a margin
calibrated once (Section 3.2), and no theorem bounds its FRR. No interval was computed
for the differences from the recalibrated threshold, so "about as often" is a statement
about point estimates.

## 3. What did not hold

### 3.1 The gap test is too weak

Table 6. The gap test on development null cases, bge-small (the pilot).

<!-- table:pilot -->
| size | level | fires | FRR | 95% interval | FRR / level |
|---|---|---|---|---|---|
| native | 0.05 | 9 of 995 | 0.009 | [0.004, 0.015] | 0.18 |
| native | 0.1 | 20 of 995 | 0.020 | [0.012, 0.029] | 0.20 |
| 10x | 0.05 | 12 of 995 | 0.012 | [0.006, 0.019] | 0.24 |
| 10x | 0.1 | 29 of 995 | 0.029 | [0.019, 0.040] | 0.29 |
<!-- /table:pilot -->

- **The conservativeness check failed.** At the native size the FRR was 0.18 and 0.20 of
  the level, below the pre-registered $0.6$. The claim changes from "exact" to "valid but
  conservative".
- **The weakness check failed.** With a margin matched to the gap test's own FRR, the gap
  test fired on 6 of the 188 answerable development cases and the margin on 21: a ratio
  of 0.286, 95% interval $[0.091, 0.474]$, below the pre-registered 0.80.
- A variant that corrects for the tail shape did not repair this: ratio 0.364, interval
  $[0.220, 0.550]$, in one exploratory run on development rows (§8.2.12).

Both failures stopped the work for review, and the amended plan made the size-corrected
threshold the primary line. Held-out data agree: on the dense scorers the gap test's
strict answer rate is 0.007 to 0.035 (Table 9).

### 3.2 The size-corrected threshold does not beat the margin (the advantage claim)

Table 7. Strict answer rate of the size-corrected threshold minus that of the matched
rule, $\alpha=0.05$. Holm p-values are over all 16 comparisons.

<!-- table:claim-b -->
| scorer | compared with | difference | 95% interval | one-sided p | Holm p | reading |
|---|---|---|---|---|---|---|
| bge-small | matched margin, 10x | +0.021 | [-0.028, 0.070] | 0.2263 | 1.0000 | does not pass |
| bge-small | matched margin, 100x | -0.007 | [-0.036, 0.029] | 0.6148 | 1.0000 | does not pass |
| bge-small | matched gap statistic, 10x | +0.060 | [0.018, 0.119] | 0.0036 | 0.0468 | passes |
| bge-small | matched gap statistic, 100x | +0.025 | [-0.014, 0.053] | 0.1206 | 0.9647 | does not pass |
| MiniLM | matched margin, 10x | +0.004 | [-0.039, 0.039] | 0.5105 | 1.0000 | does not pass |
| MiniLM | matched margin, 100x | -0.014 | [-0.039, 0.011] | 0.8752 | 1.0000 | does not pass |
| MiniLM | matched gap statistic, 10x | +0.028 | [-0.007, 0.064] | 0.0665 | 0.6649 | does not pass |
| MiniLM | matched gap statistic, 100x | -0.004 | [-0.028, 0.022] | 0.6291 | 1.0000 | does not pass |
| e5-base | matched margin, 10x | +0.032 | [-0.011, 0.071] | 0.0823 | 0.7406 | does not pass |
| e5-base | matched margin, 100x | +0.004 | [-0.029, 0.046] | 0.3748 | 1.0000 | does not pass |
| e5-base | matched gap statistic, 10x | +0.082 | [0.040, 0.125] | 0.0001 | 0.0016 | passes |
| e5-base | matched gap statistic, 100x | +0.028 | [-0.004, 0.059] | 0.0574 | 0.6313 | does not pass |
| BM25 | matched margin, 10x | +0.064 | [0.014, 0.114] | 0.0074 | 0.0888 | no label |
| BM25 | matched margin, 100x | +0.028 | [-0.018, 0.073] | 0.1228 | 0.9647 | no label |
| BM25 | matched gap statistic, 10x | +0.160 | [0.105, 0.218] | 0.0001 | 0.0016 | no label |
| BM25 | matched gap statistic, 100x | +0.074 | [0.028, 0.120] | 0.0013 | 0.0182 | no label |
<!-- /table:claim-b -->

**The advantage claim is not met on bge-small**, and by the same rule it is not met on
MiniLM or e5-base (verdict: "not replicated"). Against the matched margin the
size-corrected threshold is ahead by 0.021 at 10x and behind by 0.007 at 100x; both
intervals contain 0. Against the matched gap statistic it passes at 10x only. §8.2.5
predicted this outcome from development data (Table B1).

For this outcome §8.2.5 also fixed a sentence in advance: "the paper's main finding is
that a margin calibrated once needs no correction and answers as often." Each half may be
used only as far as named readings support it (Table 8).

Table 8. The readings behind that sentence (no decision attached).

<!-- table:sentence -->
| scorer | size | FRR of the fixed margin | in [0.025, 0.075] | size-corrected threshold minus matched margin [95%] | fixed margin minus size-corrected threshold [95%] | direction | sentence applies |
|---|---|---|---|---|---|---|---|
| bge-small | 10x | 0.0505 (76 of 1505) | yes | +0.021 [-0.028, +0.070] | -0.007 [-0.049, +0.035] | no difference detected | yes |
| bge-small | 100x | 0.0518 (78 of 1505) | yes | -0.007 [-0.036, +0.029] | -0.004 [-0.032, +0.025] | no difference detected | yes |
| MiniLM | 10x | 0.0611 (92 of 1505) | yes | +0.004 [-0.039, +0.039] | +0.011 [-0.028, +0.047] | no difference detected | yes |
| MiniLM | 100x | 0.0419 (63 of 1505) | yes | -0.014 [-0.039, +0.011] | +0.011 [-0.014, +0.036] | no difference detected | yes |
| e5-base | 10x | 0.0558 (84 of 1505) | yes | +0.032 [-0.011, +0.071] | -0.011 [-0.049, +0.025] | no difference detected | no |
| e5-base | 100x | 0.0352 (53 of 1505) | yes | +0.004 [-0.029, +0.046] | +0.018 [-0.011, +0.047] | no difference detected | no |
<!-- /table:sentence -->

On bge-small and MiniLM the readings support both halves: the fixed margin's FRR stays
inside the band with one threshold set at the native size (0.0505 and 0.0518 on
bge-small), and no difference between the margin and the size-corrected threshold was
detected at either size. That is not equivalence; no equivalence margin was set. The
sentence does not apply to e5-base, by its own conditions, and does not extend to BM25,
where the fixed margin's FRR rises from 0.050 at the native size to 0.092 at 10x
(Table B2). No result in `PROOFS.md` explains a stable margin.

This report leads with the cost table of Section 4 instead. The author chose that
emphasis after the results were known (Section 8).

### 3.3 e5-base is not replicated at 100x

The size-corrected threshold's FRR on e5-base at 100x is 0.0186 (28 fires in 1,505
null cases), below the band's lower limit of 0.025. By §8.2.6 that is "not met
(over-conservative)": the rule fires too rarely, not too often. At 10x it is inside the
band (0.0399). Two descriptive readings, neither of which changes the verdict:

- The threshold recalibrated with labels at that size shows the same shortfall (0.0206),
  and so does the growth law refitted on the held-out pairs (0.0209) (Table B6). This
  suggests a difference between development and held-out scores at that depth of the tail
  rather than a fault in the form of the correction. It was not tested.
- The hub diagnostic triggers on e5-base only: one stored item is the top item in 4 of the
  28 false fires (Table B4). Without them the FRR is 0.0160.

## 4. Main finding: what holding the FRR near 0.05 cost the rules tested

**Scope.** The cost is measured for the rules of Section 1 and no others. It is measured
at the pre-registered level 0.05 (Table 9, Figure 2) and, post hoc and with in-sample
thresholds, at levels from 0.01 to 0.20 (Section 4.1). Success is judged by the single
top item: a case counts as answered only if the rule fires and the top item is evidence.
Retrieval of several items was not tested (Section 7).

No rule's strict answer rate can exceed the top-1 ceiling. §8.2.6 fixed the ceiling before
the held-out run as a descriptive reading with no decision attached.

![Figure 2. Top-1 ceiling and strict answer rate of each rule against memory size, per scorer](paper/figures/cost.svg)

Figure 2. The top-1 ceiling and the strict answer rate of each rule on the 282 held-out
answerable cases against memory size, $\alpha=0.05$, one panel per scorer. The fixed
threshold is drawn for reference; it does not hold the rate (Figure 1). Intervals are not
drawn; Table 9 gives the ceiling's. The figure plots the numbers of Table 9
(`docs/research/paper/figures/cost.csv`).

Table 9. Strict answer rates on the 282 held-out answerable cases, $\alpha=0.05$, beside
the top-1 ceiling. "Share of the ceiling" is the size-corrected threshold's rate over the
ceiling, a ratio of point estimates with no interval. The fixed threshold is shown with
its FRR because it does not hold the level.

<!-- table:cost -->
| scorer | size | top-1 ceiling [95%] | size-corrected threshold | share of the ceiling | fixed margin | gap test | in-sample oracle | fixed threshold (its FRR) |
|---|---|---|---|---|---|---|---|---|
| bge-small | native | 0.486 [0.428, 0.544] | 0.319 | 0.66 | 0.181 | 0.018 | 0.319 | 0.319 (0.052) |
| bge-small | 3x | 0.461 [0.404, 0.519] | 0.202 | 0.44 | 0.167 | 0.021 | 0.202 | 0.312 (0.131) |
| bge-small | 10x | 0.387 [0.331, 0.443] | 0.131 | 0.34 | 0.124 | 0.025 | 0.152 | 0.270 (0.265) |
| bge-small | 30x | 0.330 [0.276, 0.385] | 0.067 | 0.20 | 0.089 | 0.035 | 0.082 | 0.245 (0.432) |
| bge-small | 100x | 0.234 [0.186, 0.284] | 0.057 | 0.24 | 0.053 | 0.007 | 0.050 | 0.195 (0.639) |
| MiniLM | native | 0.358 [0.301, 0.414] | 0.167 | 0.47 | 0.103 | 0.014 | 0.167 | 0.167 (0.058) |
| MiniLM | 3x | 0.323 [0.269, 0.378] | 0.117 | 0.36 | 0.096 | 0.025 | 0.128 | 0.160 (0.128) |
| MiniLM | 10x | 0.248 [0.198, 0.300] | 0.074 | 0.30 | 0.085 | 0.021 | 0.074 | 0.152 (0.283) |
| MiniLM | 30x | 0.174 [0.130, 0.217] | 0.043 | 0.24 | 0.060 | 0.032 | 0.046 | 0.135 (0.482) |
| MiniLM | 100x | 0.113 [0.078, 0.151] | 0.028 | 0.25 | 0.039 | 0.018 | 0.028 | 0.106 (0.674) |
| e5-base | native | 0.525 [0.467, 0.584] | 0.344 | 0.66 | 0.142 | 0.028 | 0.340 | 0.344 (0.052) |
| e5-base | 3x | 0.482 [0.424, 0.541] | 0.206 | 0.43 | 0.131 | 0.032 | 0.223 | 0.340 (0.124) |
| e5-base | 10x | 0.397 [0.341, 0.454] | 0.124 | 0.31 | 0.113 | 0.028 | 0.131 | 0.294 (0.266) |
| e5-base | 30x | 0.319 [0.266, 0.374] | 0.092 | 0.29 | 0.096 | 0.028 | 0.103 | 0.262 (0.454) |
| e5-base | 100x | 0.262 [0.213, 0.315] | 0.050 | 0.19 | 0.067 | 0.014 | 0.074 | 0.220 (0.656) |
| BM25 | native | 0.564 [0.505, 0.622] | 0.415 | 0.74 | 0.294 | 0.110 | 0.415 | 0.415 (0.059) |
| BM25 | 3x | 0.528 [0.470, 0.586] | 0.326 | 0.62 | 0.280 | 0.106 | 0.351 | 0.411 (0.124) |
| BM25 | 10x | 0.486 [0.427, 0.545] | 0.259 | 0.53 | 0.252 | 0.096 | 0.259 | 0.397 (0.272) |
| BM25 | 30x | 0.443 [0.385, 0.502] | 0.209 | 0.47 | 0.213 | 0.082 | 0.199 | 0.387 (0.445) |
| BM25 | 100x | 0.358 [0.302, 0.414] | 0.163 | 0.46 | 0.170 | 0.082 | 0.152 | 0.344 (0.642) |
<!-- /table:cost -->

1. **The ceiling falls as the memory grows.** With no abstention, bge-small puts evidence
   first on 0.486 of the answerable cases at the native size and 0.234 at 100x.
2. **Holding the FRR near 0.05 took a further share; for the thresholds on the top score
   it is larger at 100x than at the native size.** On bge-small the size-corrected threshold keeps 0.66 of the ceiling at the
   native size, 0.34 at 10x and 0.24 at 100x; on e5-base 0.66, 0.31 and 0.19; on MiniLM
   0.47, 0.30 and 0.25. The fall is not monotone (0.20 at 30x on bge-small). On e5-base
   at 100x part of the loss is over-conservatism: the size-corrected threshold's FRR
   there is 0.0186, and the in-sample oracle keeps a strict rate of 0.074 against its
   0.050. The share kept by the in-sample oracle also falls from the native size to 100x
   on all four scorers. This is not true of every rule. On MiniLM the fixed margin keeps
   0.103 of a ceiling of 0.358 at the native size and 0.039 of 0.113 at 100x, a larger
   share at 100x. The gap test keeps a small share at every size: 0.007 to 0.035 against
   ceilings of 0.113 to 0.525 on the dense scorers.
3. **A better-fitted threshold did not remove the cost.** The in-sample oracle, fitted on
   the held-out null cases themselves, is at or a little above the size-corrected
   threshold in most cells and still under half of the ceiling at 10x on every dense
   scorer (0.152 against 0.387 on bge-small). So is the fixed margin. No rule tested at
   this FRR reaches half of the ceiling at 10x on a dense scorer.
4. **The alternative tested lets the FRR rise.** The fixed threshold keeps a strict rate of
   0.195 at 100x on bge-small, with an FRR of 0.639.
5. **BM25 paid less.** The size-corrected threshold keeps 0.74 of its ceiling at the
   native size and 0.46 at 100x, and its ceiling is the highest of the four scorers at
   every size.

Limits of this reading: 282 answerable cases, one dataset, one draw per memory, one way
of judging success (the top item). Proposition 4 predicts a cost of this kind for the gap
test under an exponential tail; it was not compared with these data (Section 9), so the
table is an observation, not a test of it.

### 4.1 How far the finding depends on the 0.05 level (post hoc)

Everything in this subsection is **post hoc**. It was computed after the held-out run
from its committed rows, with no new read of the dataset, by code written after the
outputs existed (`research/posthoc/tradeoff.py`).

For each scorer, at the native size, 10x and 100x, a threshold was set on each of three
statistics (the top score, the margin, the gap statistic) so that at most a chosen share
of the held-out null cases fire, and the strict answer rate was read at that threshold.
Every one of these thresholds is set in-sample, with labels, on the null cases it is
scored on. At 0.05 the top-score threshold is the in-sample oracle of Table 9, and the
script checks that its readings equal the run's. The curves show what a perfectly
calibrated threshold on each statistic gives on these rows. They assume a calibration that no deployed rule has: a
threshold set on other data does not land exactly on its target rate. They are not the
pre-registered rules. A deployed rule can show a higher answer rate where its FRR lands
above the target, as the size-corrected threshold does at 100x on bge-small (0.057 at an
FRR of 0.0578, against the oracle's 0.050 at 0.0498).

![Figure 3 (post hoc). Strict answer rate against false-retrieval rate for in-sample thresholds on the top score, the margin and the gap statistic](paper/figures/tradeoff.svg)

Figure 3 (**post hoc**). Strict answer rate against FRR for an in-sample threshold on the
top score, the margin and the gap statistic; rows are scorers, columns are the native
size, 10x and 100x. Horizontal line: the top-1 ceiling. Dotted vertical line: an FRR of
0.05. Each curve is read on a grid of 60 target rates from 0.005 to 0.300. Intervals are
not drawn; Table 10 gives them at four levels
(`docs/research/paper/figures/tradeoff.csv`).

Table 10 (**post hoc**). Share of the top-1 ceiling kept by an in-sample threshold on
each statistic, at four FRR levels. Intervals refit the threshold in each of the 10,000
resamples.

<!-- table:tradeoff -->
| scorer | size | threshold on the | top-1 ceiling | share at FRR 0.01 [95%] | share at FRR 0.05 [95%] | share at FRR 0.10 [95%] | share at FRR 0.20 [95%] |
|---|---|---|---|---|---|---|---|
| bge-small | native | top score | 0.486 | 0.30 [0.19, 0.43] | 0.66 [0.55, 0.74] | 0.76 [0.67, 0.83] | 0.89 [0.83, 0.95] |
| bge-small | native | margin | 0.486 | 0.19 [0.11, 0.28] | 0.34 [0.27, 0.45] | 0.50 [0.40, 0.58] | 0.64 [0.55, 0.72] |
| bge-small | native | gap statistic | 0.486 | 0.06 [0.02, 0.10] | 0.16 [0.09, 0.22] | 0.23 [0.14, 0.30] | 0.36 [0.28, 0.45] |
| bge-small | 10x | top score | 0.387 | 0.13 [0.05, 0.24] | 0.39 [0.27, 0.49] | 0.50 [0.40, 0.59] | 0.65 [0.55, 0.73] |
| bge-small | 10x | margin | 0.387 | 0.09 [0.03, 0.17] | 0.32 [0.23, 0.43] | 0.46 [0.36, 0.55] | 0.58 [0.49, 0.67] |
| bge-small | 10x | gap statistic | 0.387 | 0.06 [0.02, 0.10] | 0.18 [0.12, 0.26] | 0.29 [0.21, 0.38] | 0.44 [0.33, 0.54] |
| bge-small | 100x | top score | 0.234 | 0.12 [0.05, 0.23] | 0.21 [0.12, 0.33] | 0.33 [0.18, 0.46] | 0.56 [0.41, 0.69] |
| bge-small | 100x | margin | 0.234 | 0.11 [0.03, 0.21] | 0.23 [0.12, 0.36] | 0.35 [0.23, 0.49] | 0.58 [0.46, 0.69] |
| bge-small | 100x | gap statistic | 0.234 | 0.03 [0.00, 0.09] | 0.12 [0.04, 0.22] | 0.26 [0.15, 0.38] | 0.36 [0.26, 0.50] |
| MiniLM | native | top score | 0.358 | 0.27 [0.16, 0.39] | 0.47 [0.37, 0.56] | 0.61 [0.47, 0.73] | 0.82 [0.73, 0.89] |
| MiniLM | native | margin | 0.358 | 0.16 [0.09, 0.25] | 0.28 [0.19, 0.37] | 0.34 [0.25, 0.44] | 0.50 [0.40, 0.60] |
| MiniLM | native | gap statistic | 0.358 | 0.05 [0.01, 0.10] | 0.12 [0.05, 0.20] | 0.20 [0.12, 0.28] | 0.30 [0.21, 0.39] |
| MiniLM | 10x | top score | 0.248 | 0.14 [0.05, 0.27] | 0.30 [0.19, 0.41] | 0.41 [0.30, 0.53] | 0.59 [0.47, 0.70] |
| MiniLM | 10x | margin | 0.248 | 0.07 [0.01, 0.18] | 0.29 [0.18, 0.41] | 0.40 [0.29, 0.52] | 0.53 [0.39, 0.64] |
| MiniLM | 10x | gap statistic | 0.248 | 0.04 [0.00, 0.12] | 0.19 [0.09, 0.28] | 0.27 [0.17, 0.40] | 0.41 [0.29, 0.53] |
| MiniLM | 100x | top score | 0.113 | 0.03 [0.00, 0.21] | 0.25 [0.09, 0.41] | 0.34 [0.19, 0.54] | 0.50 [0.31, 0.67] |
| MiniLM | 100x | margin | 0.113 | 0.16 [0.03, 0.29] | 0.34 [0.19, 0.53] | 0.44 [0.26, 0.62] | 0.56 [0.41, 0.76] |
| MiniLM | 100x | gap statistic | 0.113 | 0.09 [0.00, 0.24] | 0.25 [0.08, 0.42] | 0.38 [0.21, 0.55] | 0.50 [0.33, 0.69] |
| e5-base | native | top score | 0.525 | 0.33 [0.21, 0.45] | 0.65 [0.48, 0.72] | 0.78 [0.69, 0.85] | 0.87 [0.82, 0.93] |
| e5-base | native | margin | 0.525 | 0.13 [0.07, 0.23] | 0.27 [0.20, 0.37] | 0.40 [0.32, 0.48] | 0.54 [0.45, 0.61] |
| e5-base | native | gap statistic | 0.525 | 0.05 [0.01, 0.09] | 0.09 [0.05, 0.14] | 0.14 [0.09, 0.20] | 0.26 [0.19, 0.34] |
| e5-base | 10x | top score | 0.397 | 0.20 [0.13, 0.29] | 0.33 [0.25, 0.44] | 0.51 [0.39, 0.60] | 0.64 [0.54, 0.74] |
| e5-base | 10x | margin | 0.397 | 0.14 [0.06, 0.23] | 0.26 [0.18, 0.36] | 0.38 [0.28, 0.47] | 0.54 [0.44, 0.63] |
| e5-base | 10x | gap statistic | 0.397 | 0.06 [0.02, 0.12] | 0.12 [0.06, 0.19] | 0.25 [0.16, 0.34] | 0.36 [0.27, 0.46] |
| e5-base | 100x | top score | 0.262 | 0.12 [0.06, 0.26] | 0.28 [0.17, 0.39] | 0.38 [0.26, 0.49] | 0.47 [0.36, 0.59] |
| e5-base | 100x | margin | 0.262 | 0.08 [0.02, 0.19] | 0.27 [0.18, 0.39] | 0.35 [0.24, 0.47] | 0.46 [0.35, 0.58] |
| e5-base | 100x | gap statistic | 0.262 | 0.05 [0.00, 0.12] | 0.18 [0.09, 0.27] | 0.27 [0.16, 0.39] | 0.35 [0.25, 0.47] |
| BM25 | native | top score | 0.564 | 0.51 [0.42, 0.63] | 0.74 [0.65, 0.79] | 0.81 [0.75, 0.87] | 0.88 [0.83, 0.93] |
| BM25 | native | margin | 0.564 | 0.28 [0.17, 0.36] | 0.52 [0.41, 0.61] | 0.61 [0.53, 0.68] | 0.70 [0.63, 0.78] |
| BM25 | native | gap statistic | 0.564 | 0.07 [0.03, 0.12] | 0.21 [0.14, 0.28] | 0.29 [0.22, 0.37] | 0.37 [0.30, 0.46] |
| BM25 | 10x | top score | 0.486 | 0.33 [0.19, 0.44] | 0.53 [0.46, 0.62] | 0.64 [0.57, 0.73] | 0.77 [0.70, 0.83] |
| BM25 | 10x | margin | 0.486 | 0.18 [0.12, 0.32] | 0.40 [0.31, 0.48] | 0.54 [0.45, 0.64] | 0.64 [0.57, 0.73] |
| BM25 | 10x | gap statistic | 0.486 | 0.07 [0.03, 0.13] | 0.19 [0.12, 0.27] | 0.29 [0.22, 0.37] | 0.41 [0.33, 0.49] |
| BM25 | 100x | top score | 0.358 | 0.17 [0.11, 0.32] | 0.43 [0.32, 0.53] | 0.53 [0.43, 0.63] | 0.68 [0.59, 0.77] |
| BM25 | 100x | margin | 0.358 | 0.19 [0.12, 0.31] | 0.37 [0.26, 0.46] | 0.53 [0.39, 0.66] | 0.65 [0.56, 0.75] |
| BM25 | 100x | gap statistic | 0.358 | 0.12 [0.06, 0.20] | 0.23 [0.15, 0.32] | 0.33 [0.24, 0.43] | 0.48 [0.38, 0.58] |
<!-- /table:tradeoff -->

What the curves say about the finding (**post hoc**, in-sample):

- **A cost appears at every level shown.** In every row of Table 10 the share kept is
  below 1 at each of the four levels, including the upper end of its interval.
- **Its size depends strongly on the level.** At 100x on bge-small the top-score
  threshold keeps 0.12 of the ceiling at an FRR of 0.01, 0.21 at 0.05, 0.33 at 0.10 and
  0.56 at 0.20. The sentence "no rule reaches half of the ceiling at 10x" belongs to the
  0.05 level. At 0.10 the top-score threshold is at about half at 10x on bge-small and
  e5-base (0.50 and 0.51), and at 0.20 it keeps 0.59 to 0.65 at 10x on the dense scorers.
- **For a threshold on the top score, the growth of the cost with the size does not
  depend on the level.** The share kept at 100x is below the share kept at the native size
  at each of the four levels on every scorer, in point estimates: on bge-small 0.30
  against 0.12 at 0.01 and 0.89 against 0.56 at 0.20.
- **This does not carry over to the other two statistics.** On MiniLM a threshold on the
  margin keeps the same share or more at 100x at all four levels (0.16, 0.28, 0.34 and
  0.50 at the native size; 0.16, 0.34, 0.44 and 0.56 at 100x). A threshold on the gap
  statistic does so on MiniLM, e5-base and BM25. Both keep less than the top-score
  threshold at the native size, so they have less to lose.
- **A fourfold higher FRR does not buy the ceiling back.** At an FRR of 0.20, one null
  query in five answered, the top-score threshold keeps 0.56, 0.50 and 0.47 of the
  ceiling at 100x on the three dense scorers.
- **The top score and the margin.** At the native size the top-score threshold keeps more
  than the margin at every level on every scorer. At 100x neither is
  ahead on every scorer: the margin is ahead at all four levels on MiniLM and the top
  score on e5-base, and the intervals overlap widely. This agrees with Section 3.2 and tests nothing.
- The intervals are wide where the ceiling is small: on MiniLM at 100x and an FRR of
  0.01 the share is 0.03 with an interval of $[0.00, 0.21]$.

So, on these rows, the existence of a cost does not depend on the choice of 0.05 for any
of the three statistics, and its growth with the memory does not depend on it for a
threshold on the top score. The particular shares in Section 4, and the statement about
half of the ceiling, do depend on it.

## 5. BM25: an observation, descriptive only

BM25 was included as the scorer most likely to break the gap test's assumptions (§7.4). It
carries no verdict, and no hypothesis about it was registered.

- The gap test's FRR is close to its level at every size: 0.043 to 0.051 at $\alpha=0.05$
  and 0.080 to 0.099 at $\alpha=0.10$, with slopes near 0 (Table 2). Its strict answer
  rate, 0.082 to 0.110, is higher than on any dense scorer at every size.
- The size-corrected threshold is inside the band at 10x and 100x (0.0532, 0.0571) and
  ahead of both matched rules in all four comparisons of Table 7, three of them with
  intervals above 0. At the secondary level it reaches 0.1415 at 100x.
- The fixed threshold at 100x fires more often than the growth law predicts, and the
  fixed margin's FRR drifts upward.

A near-exponential tail of BM25 scores would produce the first item. That is a conjecture:
no tail was fitted. This is one implementation, with frozen statistics, on one dataset.

## 6. The baseline check: meta-recognition, post hoc

The baseline check asks whether meta-recognition [2] matches the gap test on FRR and
answer rate at every size. It was computed after the run from the committed rows, with no
new read of the dataset, by code written after the outputs existed. Every number in this
section is **post hoc**.

After Algorithm 1 of [2], a Weibull is fitted to ranks 2 to 21 and the rule fires when the
fitted distribution function at the top score exceeds $\delta$. §7.5 fixes only the ranks;
the other choices, and the rule for "matches", were made after the outputs existed
(`research/abstention/results/posthoc_f6/SUMMARY.md`).

Table 11 (**post hoc**). Meta-recognition and the gap test on the held-out rows,
$\alpha=0.05$. The answer rate here is the plain one, the share of answerable cases on
which the rule fires, as the check is worded. Elsewhere this report uses the strict rate, except in the
weakness check (Section 3.1) and the rows marked plain in Table B1.

<!-- table:f6 -->
| scorer | size | FRR, meta at delta 0.95 | FRR, meta at delta 1 - 1e-8 | FRR, gap test | answer rate, meta matched to the gap test's FRR | answer rate, gap test | difference [95%] |
|---|---|---|---|---|---|---|---|
| bge-small | native | 0.998 | 0.201 | 0.007 | 0.018 | 0.021 | -0.004 [-0.011, +0.007] |
| bge-small | 3x | 0.999 | 0.233 | 0.009 | 0.021 | 0.025 | -0.004 [-0.014, +0.000] |
| bge-small | 10x | 0.999 | 0.220 | 0.015 | 0.028 | 0.028 | +0.000 [-0.014, +0.018] |
| bge-small | 30x | 0.999 | 0.241 | 0.013 | 0.043 | 0.050 | -0.007 [-0.022, +0.010] |
| bge-small | 100x | 0.999 | 0.268 | 0.014 | 0.011 | 0.025 | -0.014 [-0.029, -0.003] |
| MiniLM | native | 0.999 | 0.211 | 0.007 | 0.011 | 0.025 | -0.014 [-0.029, +0.000] |
| MiniLM | 3x | 1.000 | 0.218 | 0.012 | 0.021 | 0.039 | -0.018 [-0.049, -0.004] |
| MiniLM | 10x | 1.000 | 0.224 | 0.019 | 0.039 | 0.035 | +0.004 [-0.021, +0.014] |
| MiniLM | 30x | 0.999 | 0.252 | 0.017 | 0.032 | 0.039 | -0.007 [-0.022, +0.007] |
| MiniLM | 100x | 0.999 | 0.248 | 0.018 | 0.025 | 0.035 | -0.011 [-0.032, +0.007] |
| e5-base | native | 1.000 | 0.240 | 0.014 | 0.018 | 0.028 | -0.011 [-0.025, +0.000] |
| e5-base | 3x | 1.000 | 0.262 | 0.009 | 0.014 | 0.032 | -0.018 [-0.032, -0.004] |
| e5-base | 10x | 0.998 | 0.246 | 0.011 | 0.025 | 0.028 | -0.004 [-0.011, +0.000] |
| e5-base | 30x | 1.000 | 0.251 | 0.015 | 0.028 | 0.032 | -0.004 [-0.011, +0.000] |
| e5-base | 100x | 1.000 | 0.248 | 0.013 | 0.025 | 0.028 | -0.004 [-0.021, +0.025] |
| BM25 | native | 0.987 | 0.062 | 0.044 | 0.043 | 0.128 | -0.085 [-0.121, -0.051] |
| BM25 | 3x | 0.991 | 0.051 | 0.049 | 0.057 | 0.138 | -0.082 [-0.112, -0.046] |
| BM25 | 10x | 0.988 | 0.060 | 0.051 | 0.057 | 0.124 | -0.067 [-0.099, -0.035] |
| BM25 | 30x | 0.983 | 0.056 | 0.049 | 0.050 | 0.110 | -0.060 [-0.094, -0.025] |
| BM25 | 100x | 0.976 | 0.047 | 0.043 | 0.060 | 0.106 | -0.046 [-0.074, -0.010] |
<!-- /table:f6 -->

With $\delta=1-\alpha$ meta-recognition fires on almost every null case (FRR 0.976 or
more); with the $\delta$ suggested in [2], on 0.201 to 0.268 of dense null cases and
0.047 to 0.062 of BM25 null cases. It has no stated level, so by the post hoc rule
**meta-recognition does not match the gap test on any scorer, and the baseline check
passed as worded**. With a threshold refitted on labels to the gap test's FRR, its answer
rate on the dense scorers is close to the gap test's and mostly below it: 13 of the 15
point differences favour the gap test, by at most 0.018, and of the 15 intervals three
lie below 0, five end at 0 and seven extend above it. On BM25 the gap test answers more
often at every size. The gap test therefore adds a known level without calibration, and
on dense scores little power. The Weibull is fitted to 20 scores here; [2] uses longer
tails.

**The outcome against the check, in plain words.** §8 words the failure as
"Meta-recognition matches the gap test on FRR and answer rate at every size", with the
consequence "The method adds nothing over Scheirer et al. The contribution reduces to the
propositions and the two laws". The two laws are the drift formula of Proposition 3 and the
answer-rate law of Proposition 4.

- *As published, meta-recognition does not match the gap test.* It has no fixed FRR. At
  the $\delta$ of [2] it fires on 0.201 to 0.268 of the dense null cases, where the gap
  test fires on 0.007 to 0.019. The failure, as worded, did not occur.
- *Calibrated on labels, it comes close on dense scores.* With its threshold set on
  labelled null cases to the gap test's FRR, the interval of the difference in answer
  rate includes 0 in 12 of the 15 dense cells, and the largest point difference is 0.018.
  It still matches at every size on no scorer: for each dense scorer one interval lies
  below 0, and on BM25 all five do.
- *What follows.* On dense scores the gap test adds over [2] a level that is known in
  advance without labelled null cases, and at most 0.018 in answer rate. It is also too
  weak to use (Section 3.1). So the consequence that the check names is reached although
  the check passed: the contribution of this report reduces to the propositions and the
  measurements, and it does not include a method that improves on [2] in practice.
- The rule for "matches" and the label-calibrated comparison were both defined after
  the outputs existed. This reading is post hoc and decides nothing pre-registered.

## 7. Limits

- **Top-k retrieval was not tested.** Every answer rate in this report counts a case as
  answered only when the single top item is evidence. A system that passes several items
  on succeeds whenever evidence is among them. Its ceiling is at least as high as the
  top-1 ceiling, and the share of it lost to abstention may differ from the shares
  reported here, in a direction this report does not establish. The stored rows could
  support that analysis without a new read of the dataset. For every answerable case at
  every size they hold the rank of the best-ranked evidence item, without a cap, beside
  the top 21 scores. That gives, for any k, whether evidence is among the top k, and
  whether each rule tested here fires. They could not support rules that read scores
  beyond rank 21, or measures that need the rank of every evidence item.
- **Related-unanswerable cases are not covered.** A score cannot separate "related but
  does not answer" from "answers", and all of the dataset's own unanswerable questions
  are of this kind. With 19 held-out cases, Table B3 is too small to rank the rules.
- **Synthetic distractors.** A null case is a question paired with another simulated
  user's haystack, and growth adds other users' sessions. A real user's unrelated items
  share topics and style. 2,025 sessions occur in both the development and the held-out
  haystacks.
- **One dataset.** LoCoMo was not run (Section 9).
- **The calibration library is about as large as the target memory.** The size-corrected
  threshold's values come from 39,316 labelled null pairs over 87,631 items; a 100x
  memory holds a median of 49,006. The correction reached sizes of the same order as its
  library and no larger. A deployment would need null queries and unrelated items at
  about the scale at which it wants the rate held (Section 2.4).
- **The trade-off curves are in-sample.** The thresholds of Section 4.1 are set on the
  null cases they are scored on. A threshold set on other data would not sit exactly at
  its target rate, so the curves say less about deployable rules than Table 9 does.
- **Also:** verdicts on point estimates with wide intervals (Section 2.3); one draw per
  memory; one tail size; no theorem for the size-corrected threshold or for the margin;
  retrieval only, with no answer generated or judged.

## 8. Disclosures, deviations and known issues

**The synthetic study's checkpoint failed** (§8.2.13). The numerical check of
Proposition 1 required every $|z|$ to be at most 3 over 48 comparisons. Three exceeded
it, all at one memory size and sharing one set of draws: $z=-3.74$, $-3.15$, $-3.35$. A
replication with fresh seeds gave a largest $|z|$ of 1.43 and the verdict "chance". Its
rule was written after the failure, so it is a diagnostic; the checkpoint stays failed.
The capacity check, the synthetic study's check of Proposition 4, also failed in one cell ($z=+3.09$; replication $+1.28$), with the
same status.

**The pilot's drift observation is exploratory** (§8.2.13). In the pilot a top-score
threshold matched to an FRR of 0.009 at the native size fired on 0.0905 of the null cases
at 10x. Comparing that with Proposition 3, and making the size-corrected threshold the
primary line because of it, were not planned. It counts neither for nor against
Proposition 3.

**Two checks were relaxed after data had been seen** (§8). The validity check changed
from "rises with the size" to "rises above the level". The growth-prediction check for
Proposition 3 changed its prediction from the formula first proposed (Section 2.2) to the
protocol's growth law, after that formula under-predicted the pilot's 10x FRR.

**Development data examined before the amended plan** are listed in §8.2.11. They
informed the choice of estimator and the prediction that the advantage claim would not be
met.

**The development gate failed once** (Table B7). In the first run one guard failed for
bge-small and MiniLM, at a threshold that only the secondary-level growth prediction uses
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

**Post hoc work.** The recheck of the validity check, the meta-recognition baseline, the
trade-off curves of Section 4.1, and this report's table generator, figure generator and
number checker were written after the held-out outputs existed. They are in
`research/posthoc/`, outside the frozen code; the manifest records that the frozen code
was unchanged at the run. Figures 1 and 2 plot pre-registered readings of the run;
Figure 3 plots the post hoc curves. The plain names of this report were also chosen
after the run; Appendix A ties each to the proposal's code.

**Wording edits after the run.** On 2026-12-07 one sentence of `PROOFS.md`, Section 9,
which describes the review of its first draft, was reworded; no statement or proof
changed. The frozen config names the earlier version by commit (`11f5bf6`). Notes,
docstrings and header comments in the design scratch were reworded the same day, with
no change to code or logs (`docs/research/amendment2/README.md`). `PROPOSAL.md` was
not edited after the freeze.

**Other deviations, all fixed before the held-out read.** MiniLM runs at 256 tokens
(§8.2.8). Held-out memories grow from the held-out pool, and the full-pool size was not
run (§7.3). One draw per memory replaces ten seeds (§7.7). The in-sample oracle at the
secondary level is an addition to the proposal (§8.2.15).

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

- **The replication on a second dataset** (Step 8). LoCoMo was not opened.
- **The ablations of §7.8:** other tail and block sizes, duplicates, truncation length,
  approximate retrieval, the two constructions of the null case compared on held-out
  data, the shape-corrected variant.
- The comparison of the answer-rate law of Proposition 4 with real answer rates (Step 5).
- The other baselines of §7.5: the NQC-style score, the shape-feature classifier, the
  generalised-Pareto tail.
- **Top-k retrieval:** answer rates with success judged by evidence among the top k
  items (Section 7).
- AUROC, held-out calibration plots, and pre-registered readings at the levels 0.01 and
  0.20 on held-out data. Section 4.1 reads those two levels post hoc, with in-sample
  thresholds only.
- Any analysis of the committed held-out rows of the second null-case construction.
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
make research-posthoc-f4          # post hoc validity recheck       results/posthoc_f4
make research-posthoc-f6          # post hoc baseline check         results/posthoc_f6
make research-posthoc-tradeoff    # post hoc trade-off curves       results/posthoc_tradeoff
make research-paper               # tables and figures of this report, then the check
```

Result folders are under `research/abstention/results/`. Figures and their data are
under `docs/research/paper/figures/`.

- The held-out runner does not overwrite. A second run needs a clean tree and
  `--out research/abstention/results/amend2_heldout_<name> --post-hoc`, and is labelled
  "post hoc, not pre-registered".
- The embedding cache is `~/.cache/metronix-research`, or `ABSTENTION_EMBEDDING_CACHE`.
- **Run for this report on 2026-12-07:** the last four commands, `make research-check`
  and the tests under `tests/unit/research/`. The last four commands were also run in a
  fresh clone of the branch, with the same virtual environment. They reproduced every
  committed output; the four `.csv.gz` files of the baseline check have the same content
  and a different gzip timestamp, so git shows them as modified after a rerun.
- **Not rerun for this report:** every other command, including the dataset download.
  Their committed outputs are from the original runs, at the commits named in each
  `manifest.json`.

**What the check covers.** `make research-paper` regenerates every table and figure and
fails if any of the following is true.

- A table in this file differs from the generated one.
- A decimal number or an integer of 100 or more in the text outside Sections 10 and 11
  and the references occurs neither in a generated table nor in
  `docs/research/paper/sources.json` (a committed file and a JSON path or quoted line per
  number). Smaller integers are not checked.
- A figure's data file differs from a fresh generation from the result files, a figure's
  SVG does not carry the SHA-256 of its data file, or a figure is not embedded here.
- A code of the proposal appears outside Appendix A other than once in parentheses, the
  introduction uses a code or a section reference, or Appendix A omits a code.

The check confirms that a number occurs in the result files, not that a sentence uses it
correctly. It confirms that each SVG was drawn from its data file, not what the drawing
looks like.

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

## Appendix A: Glossary

Each name used in this report, the code the proposal uses for it, and the section of
`PROPOSAL.md` that defines it. Committed result files use the codes.

| Name in this report | Code in the proposal | Section | Meaning |
|---|---|---|---|
| null case | Category I | §3 | a query against a memory that holds nothing related to it |
| null case built from another question's memory | I-a | §3 | a question scored against another question's haystack; every FRR in this report |
| null case built by removing the evidence | I-b | §3 | a question scored against its own haystack with every answer session removed; compared with the first construction in the pilot; stored, not analysed, on held-out data |
| related-unanswerable case | Category II | §3 | related content is stored, the answer is not |
| related-unanswerable case of the dataset | II-a | §3 | the dataset's own abstention questions |
| answerable case | Category III | §3 | a question against its own haystack |
| false-retrieval rate, FRR | FRR | §5.1 | share of null cases on which a rule fires |
| strict answer rate | AR strict | §8.2.6 | share of answerable cases on which a rule fires and the top item is evidence |
| top-1 ceiling | top-1 ceiling | §8.2.6 | share of answerable cases whose top item is evidence, with no rule |
| native size | N0 | §7.3 | the number of items of one haystack, before growth |
| gap statistic | gap ratio $R_k$ | §5.1 | the top gap over the mean of the next gaps, each weighted by its rank |
| gap test | gap test, deployed | §5.1, §8.2.4 | fires when the p-value of the gap statistic is at most the level; no labels |
| fixed threshold | U | §8.2.4 | top-score threshold calibrated once at the native size |
| size-corrected threshold | C | §8.2.3 | top-score threshold raised for the size by the growth law, from native-size calibration pairs |
| threshold recalibrated at each size | O-dev | §8.2.4 | top-score threshold set on development null cases at each size |
| in-sample oracle | O-ho | §8.2.4 | top-score threshold set on the held-out null cases themselves |
| fixed margin | margin, deployed | §8.2.4 | margin threshold calibrated once at the native size |
| matched margin | margin, matched | §8.2.4 | margin threshold set in-sample to fire no more often than the size-corrected threshold |
| matched gap statistic | gap, matched | §8.2.4 | the same for a threshold on the gap statistic |
| rate claim | Claim A | §8.2.1, §8.2.6 | the size-corrected threshold holds the FRR in its band at 10x and 100x, and the growth-prediction check passes for the fixed threshold |
| advantage claim | Claim B | §8.2.1, §8.2.6 | it answers more often than the matched margin and the matched gap statistic |
| conservativeness check | F2 | §8 | failure: the gap test's FRR is far below its level |
| weakness check | F3 | §8 | failure: the gap test answers much less often than a matched margin |
| validity check | F4 | §8 | failure: the gap test's FRR rises above its level |
| growth-prediction check | F5 | §8 | failure: the observed FRR of the fixed threshold leaves the band of the prediction at more than one size; the row's half on Proposition 4 was not evaluated |
| growth law, growth prediction | growth law of the protocol | §8.2.2 | the FRR at a larger size when added items are draws from the pool of other haystacks; evaluated at the fixed threshold |
| formula first proposed | Proposition 3 as stated | §5.3, §8.2.2 | the FRR at a larger size when added items follow the native memory's own null distribution |
| baseline check | F6 | §8 | failure: meta-recognition matches the gap test |
| synthetic study | Step 1 | §9 | numerical checks of the propositions on simulated scores |
| pilot | Step 2 | §9, §8.1 | the gap test on development data, the go/no-go point |
| comparison of the answer-rate law with real answer rates | Step 5 | §9 | not done |
| replication on a second dataset | Step 8 | §9 | LoCoMo; not done |
| amended plan | Amendment 2 | §8.2 | the plan after the pilot, with the size-corrected threshold as the primary line |
| development gate | gate | §8.2.9 | the checks on development data that had to pass before the freeze |
| deciding scorer | bge-small decides | §8.2.1 | the scorer whose results set the verdicts |

## Appendix B: Further tables

Table B1. The answer-rate predictions of §8.2.5 (bge-small, development data) beside the
held-out readings. The predictions were made before the size-corrected threshold could
be fitted; its stand-in was an in-sample top-score threshold on the development null
cases. The held-out column reads the size-corrected threshold itself.

<!-- table:predictions -->
| rule | rate | size | predicted (development) | held-out |
|---|---|---|---|---|
| size-corrected threshold (stand-in) | strict | 10x | 0.138 [0.091, 0.196] | 0.131 [0.092, 0.172] |
| size-corrected threshold (stand-in) | plain | 10x | 0.282 [0.221, 0.372] | 0.270 [0.219, 0.323] |
| size-corrected threshold (stand-in) | strict | 100x | 0.036 [0.011, 0.073] | 0.057 [0.032, 0.085] |
| size-corrected threshold (stand-in) | plain | 100x | 0.131 [0.086, 0.190] | 0.177 [0.134, 0.224] |
| matched margin | strict | 10x | 0.138 [0.085, 0.190] | 0.110 [0.069, 0.157] |
| matched margin | plain | 10x | 0.207 [0.147, 0.293] | 0.160 [0.100, 0.233] |
| matched margin | strict | 100x | 0.060 [0.028, 0.098] | 0.064 [0.029, 0.096] |
| matched margin | plain | 100x | 0.134 [0.091, 0.185] | 0.145 [0.081, 0.204] |
| matched gap statistic | strict | 10x | 0.085 [0.047, 0.126] | 0.071 [0.028, 0.100] |
| matched gap statistic | plain | 10x | 0.133 [0.085, 0.184] | 0.085 [0.035, 0.126] |
| matched gap statistic | strict | 100x | 0.050 [0.025, 0.082] | 0.032 [0.011, 0.067] |
| matched gap statistic | plain | 100x | 0.097 [0.067, 0.138] | 0.071 [0.039, 0.141] |
<!-- /table:predictions -->

Table B2. FRR of the two rules deployed unchanged at every size, $\alpha=0.05$.

<!-- table:deployed -->
| scorer | rule | native | 3x | 10x | 30x | 100x |
|---|---|---|---|---|---|---|
| bge-small | fixed margin | 0.054 | 0.054 | 0.050 | 0.056 | 0.052 |
| bge-small | gap test | 0.007 | 0.009 | 0.015 | 0.013 | 0.014 |
| MiniLM | fixed margin | 0.053 | 0.060 | 0.061 | 0.050 | 0.042 |
| MiniLM | gap test | 0.007 | 0.012 | 0.019 | 0.017 | 0.018 |
| e5-base | fixed margin | 0.049 | 0.054 | 0.056 | 0.047 | 0.035 |
| e5-base | gap test | 0.014 | 0.009 | 0.011 | 0.015 | 0.013 |
| BM25 | fixed margin | 0.050 | 0.066 | 0.092 | 0.089 | 0.090 |
| BM25 | gap test | 0.044 | 0.049 | 0.051 | 0.049 | 0.043 |
<!-- /table:deployed -->

Table B3. Fire rate on the 19 held-out related-unanswerable cases, $\alpha=0.05$.

<!-- table:category-two -->
| scorer | rule | native | 3x | 10x | 30x | 100x |
|---|---|---|---|---|---|---|
| bge-small | size-corrected threshold | 0.16 | 0.00 | 0.00 | 0.00 | 0.00 |
| bge-small | fixed margin | 0.16 | 0.11 | 0.05 | 0.05 | 0.00 |
| bge-small | gap test | 0.00 | 0.00 | 0.00 | 0.11 | 0.00 |
| MiniLM | size-corrected threshold | 0.32 | 0.05 | 0.05 | 0.05 | 0.05 |
| MiniLM | fixed margin | 0.05 | 0.05 | 0.05 | 0.11 | 0.05 |
| MiniLM | gap test | 0.00 | 0.00 | 0.00 | 0.00 | 0.05 |
| e5-base | size-corrected threshold | 0.37 | 0.21 | 0.16 | 0.11 | 0.00 |
| e5-base | fixed margin | 0.26 | 0.21 | 0.21 | 0.05 | 0.05 |
| e5-base | gap test | 0.00 | 0.05 | 0.11 | 0.00 | 0.00 |
| BM25 | size-corrected threshold | 0.32 | 0.16 | 0.05 | 0.00 | 0.00 |
| BM25 | fixed margin | 0.16 | 0.11 | 0.05 | 0.05 | 0.00 |
| BM25 | gap test | 0.05 | 0.11 | 0.00 | 0.05 | 0.00 |
<!-- /table:category-two -->

Table B4. Hub diagnostic (§8.2.7).

<!-- table:hub -->
| scorer | false fires of the size-corrected threshold at 100x | on the most frequent top item | share | items tied for most frequent | their combined share | above 0.10 | FRR at 100x without that item's false fires |
|---|---|---|---|---|---|---|---|
| bge-small | 87 | 4 | 0.046 | 5 | 0.230 | no |  |
| MiniLM | 91 | 6 | 0.066 | 1 | 0.066 | no |  |
| e5-base | 28 | 4 | 0.143 | 1 | 0.143 | yes | 0.0160 (24 of 1501) |
| BM25 | 86 | 4 | 0.047 | 3 | 0.140 | no |  |
<!-- /table:hub -->

Table B5. The size-corrected threshold on held-out null cases at the secondary level
$\alpha=0.10$.

<!-- table:corrected-secondary -->
| scorer | 3x | 10x | 30x | 100x |
|---|---|---|---|---|
| bge-small | 0.0864 | 0.0811 | 0.0997 | 0.0924 |
| MiniLM | 0.0844 | 0.1050 | 0.0983 | 0.0957 |
| e5-base | 0.0791 | 0.0718 | 0.0804 | 0.0850 |
| BM25 | 0.0910 | 0.0957 | 0.1243 | 0.1415 |
<!-- /table:corrected-secondary -->

Table B6. The size-corrected threshold beside the threshold recalibrated at each size,
and beside the growth law refitted on the 90,132 eligible held-out pairs at the
size-corrected threshold's frozen value (discussion only, §8.2.10).

<!-- table:transfer -->
| scorer | size | FRR, size-corrected threshold | FRR, threshold recalibrated at each size | prediction refitted on the held-out pairs, at the same threshold | strict answer rate, size-corrected threshold | strict answer rate, threshold recalibrated at each size |
|---|---|---|---|---|---|---|
| bge-small | 3x | 0.0498 | 0.0525 | 0.0489 | 0.202 | 0.206 |
| bge-small | 10x | 0.0405 | 0.0498 | 0.0560 | 0.131 | 0.152 |
| bge-small | 30x | 0.0445 | 0.0598 | 0.0531 | 0.067 | 0.092 |
| bge-small | 100x | 0.0578 | 0.0631 | 0.0651 | 0.057 | 0.057 |
| MiniLM | 3x | 0.0439 | 0.0465 | 0.0546 | 0.117 | 0.121 |
| MiniLM | 10x | 0.0505 | 0.0664 | 0.0538 | 0.074 | 0.082 |
| MiniLM | 30x | 0.0445 | 0.0452 | 0.0526 | 0.043 | 0.046 |
| MiniLM | 100x | 0.0605 | 0.0625 | 0.0679 | 0.028 | 0.032 |
| e5-base | 3x | 0.0365 | 0.0419 | 0.0468 | 0.206 | 0.213 |
| e5-base | 10x | 0.0399 | 0.0439 | 0.0462 | 0.124 | 0.128 |
| e5-base | 30x | 0.0332 | 0.0385 | 0.0419 | 0.092 | 0.096 |
| e5-base | 100x | 0.0186 | 0.0206 | 0.0209 | 0.050 | 0.050 |
| BM25 | 3x | 0.0412 | 0.0605 | 0.0514 | 0.326 | 0.358 |
| BM25 | 10x | 0.0532 | 0.0591 | 0.0611 | 0.259 | 0.270 |
| BM25 | 30x | 0.0591 | 0.0532 | 0.0657 | 0.209 | 0.199 |
| BM25 | 100x | 0.0571 | 0.0571 | 0.0629 | 0.163 | 0.163 |
<!-- /table:transfer -->

Table B7. The development gate of §8.2.9, first run and rerun.

<!-- table:gate -->
| run | scorer | pooled FRR at 10x | pooled FRR at 100x | storage guards | development check |
|---|---|---|---|---|---|
| first run | bge-small | 0.040 | 0.050 | fail | not passed |
| first run | MiniLM | 0.043 | 0.067 | fail | not passed |
| first run | e5-base | 0.045 | 0.042 | hold | passed |
| first run | BM25 | 0.043 | 0.062 | hold | passed |
| rerun | bge-small | 0.040 | 0.050 | hold | passed |
| rerun | MiniLM | 0.043 | 0.067 | hold | passed |
| rerun | e5-base | 0.045 | 0.042 | hold | passed |
| rerun | BM25 | 0.043 | 0.062 | hold | passed |
<!-- /table:gate -->
