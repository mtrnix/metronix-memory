# Scale-free abstention for agent memory

Research proposal. Status: agreed direction, nothing built yet. Date: 2026-12-05.
Branch: `research/scale-free-abstention` (from `origin/main` at `dc5012d`).

## 1. Summary

**Question.** When an agent asks its memory a question, can the memory system decide
"nothing related to this is stored" with a false-retrieval rate that is known in advance
and does not change as the memory grows, without relevance labels and for any encoder?

**Claim in one sentence.** A test on the gap between the best score and the next $k$
scores has a closed-form null distribution that does not involve the memory size $N$,
the score scale or the encoder; it is exact when the null score tail is exponential and
never over-fires when the tail is log-concave, whereas any fixed score threshold
(including one calibrated by conformal prediction at one memory size) drifts towards
always firing as $N$ grows.

**Three results the work would deliver**, each of which an experiment can refute:

1. *Validity at every size.* The false-retrieval rate of the gap test stays at or below
   the target $\alpha$ from $N \approx 500$ to $N \approx 2\times10^5$ (Propositions 1–2).
2. *Drift law.* The false-retrieval rate of a threshold calibrated at size $N_0$ is
   $1-\mathbb{E}_q[a_q^{N/N_0}]$, bounded by $1-(1-\alpha)^{N/N_0}$, and can be predicted
   at $100\times$ from data at $N_0$ (Proposition 3).
3. *Capacity law.* The fraction of answerable queries the test lets through at size $N$
   is a fixed function of per-query hardness measured at $N_0$; in the large-$k$ limit a
   level-$\alpha$ guarantee costs the same as retrieving from a memory $1/\alpha$ times
   larger (Proposition 4).

No LLM and no paid API are used. Everything runs on one Apple M4 laptop with 16 GB.

## 2. Why it matters

Agent-memory systems return the top-$k$ records for every query. They have no principled
way to return nothing. In this repository:

- `MemorySearchService.hybrid_search` min-max normalises dense scores inside the
  candidate pool, so the best hit always scores 1.0, and the blended rank-1 score is
  0.75 for an exact match, an unrelated query and a random string alike (issue #453;
  `src/metronix/memory/search.py`, `_min_max_normalize`).
- The document pipeline's only abstention control is `min_signal_score`, which defaults
  to 0.0 (off), over channel scores that are not on a common scale (issue #497).

The obvious repair is an absolute score threshold. Section 5 shows why that cannot be
right for a memory that grows: the best score among $N$ unrelated items rises with $N$,
so a threshold tuned today fires on nothing-related queries more and more often. This is
the multiple-comparisons problem that sequence search solved with E-values (BLAST); dense
retrieval has no counterpart in use.

## 3. Scope of the claim

The test addresses one question: **is anything related to the query in memory?** It does
not address: *something related is in memory, but it does not answer the question.* A
score-based statistic cannot separate those two, because a related-but-wrong record
scores high for the same reason a right one does. The evaluation keeps the two apart.

Counts below were read from the pinned local files on 2026-12-05
(`benchmarks/longmemeval/data/longmemeval_s_cleaned.json`,
`benchmarks/locomo/data/locomo10.json`).

| Category | Meaning | Items | Role |
|---|---|---|---|
| **I. Nothing related** | No stored item concerns the query | **I-a** foreign-query nulls: LongMemEval question $i$ scored against the haystack of question $j\ne i$; LoCoMo question from conversation A against conversation B. **I-b** evidence-removed nulls: each of the 470 answerable LongMemEval questions against its own haystack with every `answer_session_ids` session removed | The guarantee is claimed here |
| **II. Related, does not answer** | Related content is stored; the answer is not | **II-a** LongMemEval abstention questions: 30 (ids ending `_abs`); each lists 1–4 related sessions in `answer_session_ids`. **II-b** LoCoMo category 5: 446 adversarial questions. **II-c** LoCoMo answerable questions with only their evidence turns removed (the rest of the same two-person conversation stays) | No guarantee claimed. Measured and reported as the limit of the method |
| **III. Answerable** | The answer is stored | LongMemEval: 470 non-abstention questions as asked. LoCoMo categories 1–4: 1,540 questions | Power (how often the test lets a real answer through) |

Two caveats to settle at Checkpoint 2, before any result is read:

- I-b is Category I only if the sessions left after removal are unrelated to the query.
  The dataset is built from filler sessions, but this is checked: the null statistic on
  I-b is compared with I-a on the development split, and if they differ materially I-b
  is reported as its own row instead of being pooled.
- 21 LongMemEval questions have no turn flagged `has_answer`. For those the gold item is
  defined at session level (the best-scoring turn inside an evidence session).

A consequence worth stating early: the natural "unanswerable" items of both benchmarks
(II-a, II-b) are all Category II. A method that only looks at scores is expected to do
poorly on them, and the write-up will say so with numbers.

## 4. Related work and the gap

Checked this month from abstracts, search summaries or full text; I have not read every
paper end to end. Items marked *(from memory)* were not re-checked and need verifying
before submission.

- **Meta-recognition.** Scheirer et al.,
  [TPAMI 2010/2011](https://apps.dtic.mil/sti/tr/pdf/ADA534235.pdf): fit a Weibull to the
  top non-match scores of one query and test whether the best score is an outlier, for
  biometrics and image retrieval. **This is the closest method.** It has no closed-form
  null, no statement of when the test is valid, and no analysis in $N$.
- **Classical outlier tests.** Ratios of spacings for exponential samples are textbook
  material (Barnett & Lewis, *Outliers in Statistical Data*; Rényi 1953 for the spacing
  representation) *(from memory)*. The statistic in Section 5 is therefore not new
  mathematics; its use, its validity class and the two laws are what is proposed.
- **Index size and false positives.** Reimers & Gurevych,
  [ACL 2021](https://arxiv.org/abs/2012.14210): dense false positives grow with index
  size. Meivar & Avidan, [2026](https://arxiv.org/abs/2610.17986): rank of a positive is
  $1+\mathrm{Binomial}(N, x_q)$, with per-query tail fits, for *evaluating* image
  retrieval at scale. Neither gives a decision rule or an abstention guarantee. The
  hardness quantity $x_q$ used here is theirs.
- **Abstention with guarantees at a fixed corpus.** Bacellar,
  [2026](https://arxiv.org/abs/2609.22056): logistic confidence over score features with
  a risk-controlled threshold; corpus size is not modelled. Conformal RAG
  ([TRAQ](https://arxiv.org/abs/2307.04642), [C-RAG](https://arxiv.org/abs/2402.03181),
  [conformal snippet filtering](https://arxiv.org/abs/2511.17908)) assumes exchangeable
  calibration and test data, which a growing memory breaks.
- **Score-shape features.** Veselý et al.,
  [2026](https://arxiv.org/abs/2609.11646): a supervised classifier over 24 features
  (including top-1 margin) detects unanswerable queries; needs labels, states no error
  rate, does not vary $N$. Query-performance prediction (NQC, WIG;
  [coherence-based predictors](https://arxiv.org/abs/2310.11405)) uses similar features to
  predict ranking quality.
- **Tail fits for truncation.** Tail-Aware Adaptive-k,
  [ECML PKDD 2026](https://arxiv.org/abs/2606.11907): generalized-Pareto fits to choose
  how many passages to keep; explicitly a heuristic.
- **Extreme values and similarity search.** Amsaleg et al.,
  [KDD 2015](https://hal.archives-ouvertes.fr/hal-01159217) and Houle's local intrinsic
  dimensionality work tie the tail index of neighbour distances to intrinsic dimension.
  They do not test for the absence of a match.
- **Agent memory.** LongMemEval (Wu et al. 2024) and LoCoMo (Maharana et al. 2024)
  *(from memory)* include abstention items, 30 and 446, all Category II. A community
  study ([PR](https://github.com/gioalvari/agent-memory-layer/pull/1)) reports that
  absolute-score conformal thresholds on LongMemEval-S are wasteful; it is unreviewed.

**The gap.** I found no work that gives (a) a null distribution for the top hit that is
free of $N$ and of the score scale, with a stated class of score distributions for which
the test is valid; (b) a formula for how a calibrated threshold degrades as memory grows,
checked by extrapolation; (c) a capacity statement for abstention; or (d) an evaluation on
agent memory that separates "nothing related" from "related, does not answer".
Two searches per topic is not proof of absence; a reviewer may know a paper I missed.

## 5. Formal setup

### 5.1 Notation

- Memory $M=\{m_1,\dots,m_N\}$ of distinct items; query $q$; score
  $s_i=s(q,m_i)\in\mathbb{R}$ (cosine, dot product or BM25).
- Order statistics $s_{(1)}\ge s_{(2)}\ge\dots\ge s_{(N)}$.
- Tail size $k$ with $k+1\le N$. Normalised spacings
  $D_i = i\,(s_{(i)}-s_{(i+1)})$, $i=1,\dots,k$.
- **Gap ratio** $R_k = D_1 \Big/ \frac{1}{k-1}\sum_{i=2}^{k} D_i$.
- **p-value** $p_k = \left(1+\dfrac{R_k}{k-1}\right)^{-(k-1)}$.
- Decision at level $\alpha$: report "something related" if $p_k\le\alpha$, otherwise
  abstain. Equivalently $R_k \ge r_\alpha = (k-1)\,(\alpha^{-1/(k-1)}-1)$.
- **False-retrieval rate** $\mathrm{FRR}$: probability of reporting "something related"
  on a Category I query. **Answer rate**: the same probability on a Category III query.

### 5.2 Hypotheses and assumptions

- $H_0(q)$: every item in $M$ is unrelated to $q$.
- **A1 (exchangeable null).** Under $H_0(q)$ the scores are independent draws from a
  continuous distribution $F_q$, which may differ from query to query.
- **A2 (exponential tail).** Above some level $u_q$,
  $\bar F_q(u_q+x)/\bar F_q(u_q)=e^{-x/\sigma_q}$.
- **A2′ (log-concave tail).** The cumulative hazard $H_q=-\log\bar F_q$ is convex above
  $u_q$ (increasing hazard rate). A2 is the boundary case. Gaussian scores and the cosine
  of uniformly distributed directions satisfy A2′; mixtures of exponentials and
  power-law tails violate it.

### 5.3 Statements to be shown

**Proposition 1 (exact null).** Under A1 and A2, on the event $s_{(k+1)}\ge u_q$,
$R_k\sim F(2,\,2(k-1))$, so $p_k$ is uniform and $\mathrm{FRR}=\alpha$ exactly, for every
$N$, $\sigma_q$ and location.

*Sketch.* Given $s_{(k+1)}$, the exceedances $s_{(i)}-s_{(k+1)}$ are the order statistics
of $k$ independent $\mathrm{Exp}(\sigma_q)$ variables. By Rényi's representation the $D_i$
are independent $\mathrm{Exp}(\sigma_q)$. Then $2D_1/\sigma_q\sim\chi^2_2$ and
$2\sum_{i\ge2}D_i/\sigma_q\sim\chi^2_{2(k-1)}$ are independent, and their ratio per degree
of freedom is $F(2,2(k-1))$, whose survival function is $(1+r/(k-1))^{-(k-1)}$.

**Proposition 2 (validity under log-concave tails).** Under A1 and A2′, on the event
$s_{(k+1)}\ge u_q$, $\Pr(R_k\ge r)\le(1+r/(k-1))^{-(k-1)}$ for all $r$. Hence
$\mathrm{FRR}\le\alpha+\Pr(s_{(k+1)}<u_q)$ at every $N$, and the last term shrinks as $N$
grows. If the hazard rate is instead decreasing, the inequality reverses and the test
over-fires.

*Sketch.* Write $s_i=\varphi(E_i)$ with $E_i=H_q(s_i)\sim\mathrm{Exp}(1)$ and
$\varphi=H_q^{-1}$, which is increasing and, under A2′, concave on the tail. Order is
preserved, $s_{(i)}=\varphi(E_{(i)})$. Concavity gives
$s_{(1)}-s_{(2)}\le\varphi'(E_{(2)})\,(E_{(1)}-E_{(2)})$ and, for $i\ge2$,
$s_{(i)}-s_{(i+1)}\ge\varphi'(E_{(i)})\,(E_{(i)}-E_{(i+1)})\ge\varphi'(E_{(2)})\,(E_{(i)}-E_{(i+1)})$.
So the numerator of $R_k$ is at most, and every term of the denominator at least,
$\varphi'(E_{(2)})$ times its exponential counterpart: $R_k\le R_k^{\exp}$ on every
sample path, and $R_k^{\exp}\sim F(2,2(k-1))$ by Proposition 1.

**Proposition 3 (drift of a fixed threshold).** Under A1, a threshold $\tau$ has
$\mathrm{FRR}_\tau(N)=1-\mathbb{E}_q\!\left[F_q(\tau)^N\right]$. If $\tau$ is calibrated to
level $\alpha$ at size $N_0$ and $a_q=F_q(\tau)^{N_0}$, then for $N\ge N_0$

$$\alpha\;\le\;\mathrm{FRR}_\tau(N)=1-\mathbb{E}_q\!\left[a_q^{N/N_0}\right]\;\le\;1-(1-\alpha)^{N/N_0},$$

with the upper bound attained when all queries share one null distribution. At
$\alpha=0.05$ the bound is 0.40 at $10\times$ and 0.99 at $100\times$. With exact
duplicates, $N$ is the number of distinct items.

*Sketch.* The maximum of $N$ independent null scores is below $\tau$ with probability
$F_q(\tau)^N$. The bounds are Jensen's inequality and $a^{m}\le a$ on $[0,1]$.

**Proposition 4 (capacity).** Let an answerable query have one related item with score
$g_q$ in the exponential tail, and hardness $x_q=\bar F_q(g_q)$, the chance that one null
item outscores it. Under A1–A2 and for large $N$, the probability that the test fires
*and* the related item is ranked first is $\pi_{k,\alpha}(\lambda_q)$ with
$\lambda_q=(N-1)x_q$, a function of $k$ and $\alpha$ only. As $k\to\infty$,
$\pi_{k,\alpha}(\lambda)\to e^{-\lambda/\alpha}$. Hence

$$A_\alpha(N)=\mathbb{E}_q\!\left[\pi_{k,\alpha}\big((N-1)x_q\big)\right],\qquad
N^*(\alpha,\beta)=\sup\{N: A_\alpha(N)\ge 1-\beta\}.$$

Because top-1 retrieval succeeds with probability $e^{-\lambda}$, answering under a
level-$\alpha$ guarantee at size $N$ is, in the large-$k$ limit, as hard as plain top-1
retrieval at size $N/\alpha$.

*Sketch.* The number of null items above $g_q-t$ is approximately Poisson with mean
$\lambda_q e^{t/\sigma_q}$; the test fires when no null item lies within
$r_\alpha\hat\sigma$ of the related one. $\pi_{k,\alpha}$ has no simple closed form at
finite $k$ because $\hat\sigma$ is estimated from the same spacings; it will be tabulated
by simulation in Step 1.

**Extension (several related items).** $T_j=\frac{1}{j}\sum_{i\le j}D_i \big/ \frac{1}{k-j}\sum_{i=j+1}^{k}D_i\sim F(2j,\,2(k-j))$
under A1–A2. It tests whether the top $j$ items stand out as a group and avoids the
masking that occurs when two related items score alike. $j=1$ is primary.

### 5.4 What a throwaway check already showed

Before writing this section I ran a scratch simulation (not committed; Step 1 redoes it
as committed, tested code). It is recorded here because it changed the plan.

- Proposition 1 held: on exponential scores, FRR at $\alpha=0.05$ was 0.047–0.051 for
  $N\in\{10^2,10^3,10^4\}$ and $k\in\{10,20,50\}$.
- Proposition 2 held in direction: FRR at $\alpha=0.05$ was 0.015–0.019 for Gaussian
  scores, 0.003–0.006 for cosine in 16 dimensions and 0.013–0.020 in 64 dimensions, and
  0.22–0.24 for a Pareto tail. **Real embedding scores are therefore likely to make the
  plain test conservative, not exact.** That costs power, and Step 2 measures how much.
- Proposition 3 held: observed 0.14 and 0.41 against predicted 0.14 and 0.40 at
  $3\times$ and $10\times$.
- The large-$k$ limit in Proposition 4 was off by up to 0.11 at $k=50$, which is why the
  finite-$k$ function $\pi_{k,\alpha}$ is used instead.
- An earlier conjecture, that exact duplicates among unrelated items inflate FRR, was
  **not** supported: 0.045–0.052 at duplication rates up to 0.3. A duplicated top item
  forces $R_k=0$, which offsets the deflated denominator. Duplicates are kept as an
  ablation with a two-sided hypothesis, not as a claim.

## 6. Method

1. **Preprocess.** Remove items with identical normalised text within a memory (short
   turns such as "Thanks!" recur and would create zero spacings).
2. **Applicability.** If $N<k+1$ the test returns *not applicable*. Tiny memories, such as
   the 15-record store in issue #453, are outside the method; they would need a reference
   null from outside the memory, which is not part of this work.
3. **Score** the query against the memory and take the top $k+1$ scores. A vector-store
   top-$(k+1)$ query is enough; the full score list is not needed.
4. **Compute** $R_k$ and $p_k$ from Section 5.1. No fitting, no calibration data, no
   labels.
5. **Decide** at level $\alpha$.

Primary configuration, fixed now: $k=20$, $j=1$, $\alpha=0.05$.

**Shape-corrected variant (secondary).** If Step 2 shows the plain test is conservative,
a second statistic applies the gap ratio after the transform
$y\mapsto-\log(1-y/\hat y^*_q)$, with the tail endpoint $\hat y^*_q$ estimated from ranks
$2..k+1$ and the shape pooled across queries, wrapped in split-conformal calibration on
Category I queries at $N_0$. It is exact at $N_0$ by construction; whether it stays
calibrated at larger $N$ is an empirical question. Its details are fixed on the
development split only.

## 7. Experimental design

### 7.1 Data

- **LongMemEval-S**, Hugging Face `xiaowu0162/longmemeval-cleaned`, at the revision and
  SHA-256 already pinned by `benchmarks/longmemeval`. 500 questions. Haystacks hold 38–62
  sessions (median 48) and 396–616 turns (median 491). Across all haystacks there are
  19,195 distinct sessions and 199,509 turns.
- **LoCoMo**, `locomo10.json` at the commit and SHA-256 pinned by `benchmarks/locomo`.
  10 conversations of 369–689 turns (5,882 in total); 1,986 questions (282 / 321 / 96 /
  841 / 446 for categories 1–5). Licence CC BY-NC.
- Neither dataset is committed. Committed results contain ids and numbers, never text.

**Memory unit.** One conversation turn, truncated to 512 tokens. Session-level units give
$N\approx48$, too small for a tail of $k=20$.

### 7.2 Splits

- LongMemEval questions are assigned to **development (40%)** or **test (60%)** by the
  SHA-256 of `question_id`, stratified by question type and abstention flag.
- Every design choice (Step 2 go/no-go, the shape-corrected variant, baseline
  hyperparameters, calibration of label-using baselines) uses development only.
- Test is read once per experiment, after the code and configuration are committed.
- **LoCoMo is held out entirely** and used only for the replication in Step 8.

### 7.3 Memory sizes

- $N_0$: the native haystack (about 491 turns).
- Larger memories add whole distractor sessions drawn without replacement from the
  19,195-session pool, excluding the question's own haystack and evidence sessions, to
  reach $3\times$, $10\times$, $30\times$ and $100\times N_0$, plus the full pool (about
  $400\times$).
- LoCoMo: native conversation, then turns from the other nine conversations (up to
  about $10\times$).

### 7.4 Scorers

- Dense: `BAAI/bge-small-en-v1.5` (primary), `sentence-transformers/all-MiniLM-L6-v2`,
  `intfloat/e5-base-v2`, through `sentence-transformers`, which the repository already
  depends on. `nomic-embed-text`, the repository default, is added if it loads without
  the Ollama service.
- Sparse: BM25. Its scores are discrete and heavy-tailed, so it is the scorer most likely
  to violate A2′; it is included for that reason.

### 7.5 Baselines

All see the same queries, memories and scores. Label-using baselines are calibrated once,
on development Category I queries at $N_0$, to the same $\alpha$; this mirrors deployment,
where a threshold is set once and the memory then grows.

| Baseline | Uses labels | Notes |
|---|---|---|
| Fixed threshold on the top score | yes | Split-conformal quantile at $N_0$ |
| Top-1 margin $s_{(1)}-s_{(2)}$ | yes | Conformal threshold |
| NQC-style: (top score − mean of top $k$) / std | yes | Conformal threshold |
| Meta-recognition (Scheirer et al.) | no | Weibull fit to ranks $2..k+1$, same $k$ |
| Shape-feature classifier (after Veselý et al.) | yes | Logistic regression on top-$k$ shape features, development labels |
| Generalized-Pareto tail with estimated shape | no | Peaks-over-threshold on ranks $2..k+1$ |
| Oracle threshold | yes, at every $N$ | Recalibrated at each size; an upper bound, not deployable |

### 7.6 Metrics

- FRR on Category I at $\alpha\in\{0.01,0.05,0.10,0.20\}$, by size and scorer.
- Answer rate on Category III, and the stricter "fired and the top item is evidence".
- Fire rate on Category II, reported as its own table.
- p-value calibration: QQ plot against uniform and Kolmogorov–Smirnov distance.
- Predicted against observed curves for Propositions 3 and 4.
- AUROC of each statistic at each size, as a threshold-free summary.

### 7.7 Seeds and significance

- 10 seeds for each distractor draw; 5 foreign haystacks per question per seed for I-a.
- Confidence intervals: cluster bootstrap over questions, 2,000 resamples;
  Clopper–Pearson where a proportion comes from one draw.
- Method comparisons are paired on the same queries. The primary family is the gap test
  against each baseline, at the largest size, on (i) $|\mathrm{FRR}-\alpha|$ and (ii)
  answer rate at matched FRR; Holm correction across the family.
- Size stability: slope of logit FRR on $\log_{10}(N/N_0)$ with a bootstrap interval.

### 7.8 Ablations

- $k\in\{10,20,50,100\}$; $j\in\{1,2,3\}$ and their Bonferroni combination.
- With and without text deduplication; injected exact duplicates at rates 0.1 and 0.3,
  among unrelated items and of the evidence item, following the seeding idea of
  `scripts/audits/issue-488/reproduce_461_duplication.py`.
- Category I-a against I-b.
- Truncation length 256 against 512 tokens.
- Approximate nearest-neighbour retrieval of the top $k+1$ (one index type) against exact
  scoring.

## 8. What counts as failure

Fixed before any real data is scored.

| Id | Outcome | Consequence |
|---|---|---|
| F1 | Step 2: FRR point estimate above $1.5\alpha$ at $\alpha=0.05$ or $0.10$, at $N_0$ or $10\times$, with $k=20$, $j=1$, on development Category I-a | **No-go.** Stop and report. Real memory scores have decreasing-hazard tails and the plain test over-fires |
| F2 | Step 2: FRR point estimate on development I-a below $0.6\alpha$ at both $\alpha=0.05$ and $0.10$, at $N_0$ ($10\times$ reported beside it) | **Stop and report**, because the headline changes from "exact" to "valid but conservative". Proposed continuation: the shape-corrected variant becomes co-primary |
| F3 | Step 2: $\hat\rho=\mathrm{AR}_{\text{gap}}/\mathrm{AR}_{\text{margin}}<0.80$ at $N_0$ and $\alpha=0.05$, the top-1 margin threshold matched to the gap test's realised FRR (Section 8.1) | **Stop and report.** The plain test is valid but too weak to be useful as it stands |
| F4 | Test split: FRR of the gap test rises with $N$ (slope interval excludes 0) | Size invariance fails. Reported as the main negative result |
| F5 | Propositions 3 or 4: observed curve outside the bootstrap band of the prediction at more than one size | That law fails on real data. Reported as such, with the residual pattern |
| F6 | Meta-recognition matches the gap test on FRR and answer rate at every size | The method adds nothing over Scheirer et al. The contribution reduces to the propositions and the two laws |

Poor performance on Category II is expected and is not a failure of the claim. It is
reported in the limitations with its numbers.

A different $k$ passing where $k=20$ fails does not rescue Step 2; it is reported as F1
with a note.

### 8.1 The Step 2 numbers, fixed before any embedding

*Amendment of 2026-12-05.* Written and committed before any real embedding was computed.
It replaces the first version of F3 ("answer rate below half that of the top-score
threshold") with a sharper number against the top-1 margin, and pins every choice the
pilot makes, so that none is made after a score has been seen.

**The "too weak" number (F3).**

- Gap test: $k=20$, $j=1$; it fires when $p_k\le 0.05$.
- Margin baseline: it fires when $s_{(1)}-s_{(2)}>\tau$.
- FRR target $f$: the gap test's realised FRR on development I-a at $N_0$, the fraction
  of I-a rows on which it fires.
- $\tau$: the smallest observed I-a margin at $N_0$ such that the fraction of I-a rows
  with a margin strictly above it is at most $f$. This threshold is fitted on the same
  nulls it is scored on, while the gap test is fitted on nothing, so the comparison
  favours the baseline.
- $\mathrm{AR}_{\text{gap}}$ and $\mathrm{AR}_{\text{margin}}$: the fraction of
  answerable development questions (Category III, own haystack, $N_0$) on which each
  method fires.
- $\hat\rho=\mathrm{AR}_{\text{gap}}/\mathrm{AR}_{\text{margin}}$. **F3 holds if
  $\hat\rho<0.80$.** If $\mathrm{AR}_{\text{margin}}=0$, F3 does not hold and
  $\hat\rho$ is reported as undefined.
- Interval: 95% percentile interval from 2,000 cluster-bootstrap resamples over
  development question ids, with $f$ and $\tau$ recomputed in every resample. The
  decision uses the point estimate. If the interval contains 0.80, the report says the
  decision is not statistically clear.
- Reported beside $\hat\rho$, with no decision attached:
  - $\mathrm{AR}_{\text{gap}}-\mathrm{AR}_{\text{margin}}$, with its interval.
  - The strict rates: fired, and the top item is evidence.
  - The same comparison against a top-score threshold $s_{(1)}>\tau'$, matched the
    same way. This was the comparator of the first F3.
  - The margin threshold set to FRR 0.05 instead of the gap test's realised FRR.
  - At $10\times$: the FRR and answer rate of the gap test, and those of the margin and
    top-score thresholds carried over unchanged from $N_0$.

Why 0.80: the gap test needs no labels and its FRR does not drift as memory grows. The
margin needs a labelled calibration set and drifts (Proposition 3). That justifies giving
up some answers at the one size where the baseline is calibrated, but not many. Losing
more than one answer in five there counts as too weak.

**Pilot protocol.**

- *Data.* LongMemEval-S as pinned in `benchmarks/longmemeval/scripts/dataset.py`
  (sha256 `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`),
  verified on load. Only development questions and development haystacks are read.
- *Split.* Each stratum is one question type with one abstention flag (abstention means
  the id ends in `_abs`). Within each stratum, order ids by the SHA-256 hex digest of
  `question_id`; the first $\lfloor 0.4\,n+0.5\rfloor$ are development. The id list is
  committed with the results.
- *Memory items.* One item per turn, with the text `f"{role.capitalize()}: {content}"`.
  This is the line format of `format_session_text` in the repository's benchmark runner,
  which stores whole sessions; this study scores single turns, as Section 7.3 assumes.
  - Normalisation: strip, then collapse runs of whitespace to one space.
  - Turns whose content is empty after normalisation are dropped.
  - Within each constructed memory, exact duplicates of normalised text are kept once.
- *Evidence.* Turns flagged `has_answer` inside an `answer_session_ids` session. For
  the 21 questions with no such turn, every turn of their answer sessions. "Top item is
  evidence" means its normalised text equals an evidence text.
- *Encoder.*
  - Model: `BAAI/bge-small-en-v1.5` at revision
    `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, through `sentence-transformers`.
  - Settings: `max_seq_length` 512, float32, normalised embeddings.
  - Queries carry the prefix `Represent this sentence for searching relevant
    passages: `; items carry none.
  - Score: cosine similarity, computed as the dot product of normalised vectors.
  - Recorded in the manifest: device, library versions and embedding wall-clock time.
  - Embeddings are cached outside git, keyed by model revision and the SHA-256 of the
    exact input text.
- *Category I-a.*
  - Queries: every development question, abstention questions included.
  - Each query is scored against 5 foreign development haystacks, drawn uniformly
    without replacement from the eligible ones.
  - Eligible: the haystack contains none of the query's answer sessions, and no turn
    whose normalised text equals one of its evidence texts.
  - Seed: `cell_rng("step2-ia", question_id)`.
- *Category I-b.* Every answerable development question, scored against its own
  haystack with its answer sessions removed and any remaining evidence-text turn
  removed. $N_0$ only.
- *Category III.* Every answerable development question against its own haystack.
- *Sizes.*
  - $N_0$ is the constructed memory itself, after deduplication.
  - $10\times$ adds whole sessions, drawn in seeded random order from the union of
    development-haystack sessions, until the deduplicated memory holds at least 10
    times its $N_0$ item count.
  - Excluded from the draw: every session of the query's own haystack and of the
    target haystack, the query's answer sessions, and any session that contains one of
    its evidence texts. For Category III the target haystack is the query's own.
  - Seed: `cell_rng("step2-tenfold", category, question_id, haystack_id)`.
- *Readings.* All at $k=20$ and $j=1$; bootstrap seed `cell_rng("step2-bootstrap")`.
  - FRR on I-a at $\alpha\in\{0.01,0.05,0.10,0.20\}$, at $N_0$ and $10\times$, with 95%
    cluster-bootstrap intervals (2,000 resamples over query ids).
  - QQ plot of the I-a p-values against uniform, and the Kolmogorov–Smirnov distance.
  - I-a against I-b at $N_0$. I-b counts as materially different if
    $|\Delta\mathrm{FRR}|>0.02$ at $\alpha=0.05$, or if a two-sample KS test on the
    p-values gives $p<0.01$.
  - Answer rates, and the F3 comparison above.
- *Decision rules.* F1 to F3 use I-a only. I-b never enters them, whatever the
  comparison shows.

## 9. Build order

Each step ends with a checkpoint that is run, committed with its raw output, and read
before the next step starts.

| Step | Work | Checkpoint | Days |
|---|---|---|---|
| **1** | `research/abstention/` package skeleton; `stats.py` with $R_k$, $T_j$, $p_k$; full written proofs of Propositions 1–4 in `docs/research/`; synthetic study | **Numerical check of the exact null.** On exponential scores with $10^5$ trials per cell, $N\in\{10^2,10^3,10^4,10^5\}$, $k\in\{10,20,50\}$: FRR within Monte Carlo error of $\alpha$ and Kolmogorov–Smirnov test not rejecting at 0.01. Also: Gaussian, spherical-cosine and Pareto nulls reproduce the direction in Proposition 2; the drift formula matches simulation; $\pi_{k,\alpha}$ tabulated. If any proof step fails, stop and report | 2 |
| **2** | Data loaders (reusing the pinned hashes), the split, text deduplication, primary encoder embeddings, Category I-a and I-b construction | **One-day pilot, the go/no-go point.** Development split only, primary encoder, $k=20$, at $N_0$ and $10\times$: QQ plot of null p-values against uniform, FRR at four levels with intervals, I-a against I-b, answer rate against the calibrated top-score threshold. Outcomes F1, F2 and F3 stop the work until the result has been discussed. Only "FRR within $[0.6\alpha,1.5\alpha]$ and useful" proceeds without a pause | 1 |
| 3 | Full size sweep, all scorers, 10 seeds | Result 1: FRR by size and scorer on the test split, with the calibration figure | 2 |
| 4 | Baselines of Section 7.5 | Result 2: drift of calibrated baselines against the prediction of Proposition 3 | 2 |
| 5 | Hardness estimation at $N_0$; answer-rate curves | Result 3: predicted against observed answer rate up to $100\times$; $N^*$ table | 2 |
| 6 | Ablations of Section 7.8 | Ablation tables | 2 |
| 7 | Category II evaluation | Limitation table: fire rate on II-a, II-b, II-c | 1 |
| 8 | LoCoMo replication with frozen configuration | Replication table | 1 |
| 9 | `docs/research/PAPER.md`; reproduction commands run from a clean clone; appendix on wiring the p-value into `MemorySearchService` | Every number in the paper traced to a committed result file | 2 |

About 15 working days. Step 2 is deliberately early: it costs one day and decides whether
the remaining twelve are spent on this method.

**Code conventions.** A self-contained package at `research/abstention/`, with no import
from `src/metronix` and no service dependency. Tests under `tests/unit/research/`, so
`make test` runs them. `make lint` and `make typecheck` cover only `src/` and `tests/`
today; the package gets its own `make research-check` target (ruff and strict mypy)
instead of changing the existing targets. Plotting and BM25 dependencies go in an optional
`research` extra, so the default install is unchanged. Raw per-query results are committed
as compressed tables under `research/abstention/results/`.

## 10. Risks

1. **The null is not exchangeable.** Turns from one session share a topic, so top scores
   may come in clusters. The direction of the effect on FRR is unknown; Step 2 measures
   it.
2. **Mixture tails.** A memory that mixes topics gives each query a mixture of score
   distributions. Mixtures of exponentials have decreasing hazard, which is the F1 regime.
3. **Conservativeness.** If real tails are strongly log-concave, the plain test is valid
   but weak (F2, F3), and the shape-corrected variant gives up the label-free,
   calibration-free property.
4. **Category I may be too easy.** Distractor sessions come from other simulated users,
   so "nothing related" on these benchmarks is cleaner than in a real user's memory.
   LoCoMo II-c is the nearest available check, and it is Category II.
5. **Category II dominates in practice.** If real unanswerable questions are mostly
   near-misses, the guarantee covers the less common case. The paper must say this
   plainly.
6. **Closeness to Scheirer et al.** A reviewer may call the method meta-recognition with a
   different tail family. The answer has to be the propositions and results 2 and 3, not
   the statistic.
7. **Small development split.** About 190 answerable questions; go/no-go proportions at
   $\alpha=0.05$ have wide intervals. The pilot therefore also reads $\alpha=0.10$ and
   $0.20$ and the full QQ plot, and uses five foreign pairings per question.
8. **Benchmark artefacts.** Sessions shared between haystacks and repeated turns could
   leak structure. Deduplication and exclusion rules are fixed in Section 7.3; the
   deduplication ablation shows their effect.

## 11. Compute and reproducibility

- Hardware: Apple M4, 10 cores, 16 GB. No GPU server, no paid API, no Docker services.
- Dominant cost: embedding about 200k turns per encoder. I estimate under an hour for the
  small encoders and a few hours for the base-size one; **this is unmeasured** and is the
  first thing Step 2 times. Scoring is a matrix–vector product per query.
- Determinism: fixed seeds, pinned dataset hashes, pinned model revisions, results
  manifest with the git revision (reusing `benchmarks/_shared/manifest.py` where it fits).
- A reader reproduces every table with `uv sync --extra research`, the two existing
  dataset setup scripts, and one command per step.

## 12. Out of scope

- Any answer-level evaluation with an LLM reader or judge.
- Production changes to `src/metronix`; the integration is an appendix describing where
  the p-value would attach and what it needs (raw scores for the top $k+1$ records).
- Fusion of several channels into one significance value.
- Rank fusion as p-value combination (the "RRF as harmonic-mean p-value" idea), unless
  Steps 1–9 finish early.
- Category II detection by semantic models (cross-encoders, entailment).
