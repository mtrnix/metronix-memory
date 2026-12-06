# Scale-free abstention for agent memory

Research proposal. Status: agreed direction, ~~nothing built yet~~ ~~*Steps 1–2 done; Section 8.2
awaiting the author's review (Amendment 2, 2026-12-06)*~~ *Steps 1–2 done; Section 8.2
reviewed by the author on 2026-12-06; ~~its development stage is next~~ its development
gate was not passed on 2026-12-06; ~~awaiting the author's review~~ at the gate review
of 2026-12-06 the author chose to store more scores per calibration pair and rerun the
gate (8.2.14); the rerun of 2026-12-06 passed the gate and the equality check (8.2.9); ~~the
freeze awaits the author's review~~ the held-out runner is built; the author's freeze
review of 2026-12-06 is recorded in 8.2.15; the config is built and awaits the author's
review*. Date: 2026-12-05.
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

*Amendment 2 (2026-12-06).* The primary line is now Section 8.2, ~~awaiting the author's
review~~ *reviewed by the author on 2026-12-06*: a top-score threshold calibrated at $N_0$
and corrected for $N$ with Proposition 3. *At the review the verdict was split into two
claims reported separately, calibration (A) and answer rate (B); bge-small decides, MiniLM
and e5 are replications, and BM25 is a scope statement.*
For the gap test, result 1 is tested from $N_0$ to $100\times$ (about $4.9\times10^4$),
because the full pool is not run (Section 7.3), and F4 is amended. For result 2, under this
study's growth protocol $1-(1-\alpha)^{N/N_0}$ is not an upper bound (Section 5.3, scope
note), and F5 tests the protocol's law (Section 8).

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

  *Correction (Amendment 2, 2026-12-06).* The 21 questions are all abstention questions
  (ids ending `_abs`). The session-level rule therefore never defines a gold item for
  Category III. It defines only the evidence of Category II-a and, through the
  evidence-text rule of Section 8.1, which foreign haystacks are eligible in Category I-a.
  Section 8.1 had already replaced "the best-scoring turn" with "every turn of their
  answer sessions". Checked by running, flags only, nothing scored. On development, 9 of
  the 11 abstention questions have no flagged turn and every answerable question has one
  (`docs/research/amendment2/section3_dev_count.log`). The whole-file count of 21, all
  `_abs`, comes from a count made during the Step 2 build whose output was not committed;
  the held-out run counts and records the held-out part before any score exists (Section
  8.2.10).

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

*Scope (Amendment 2, 2026-12-06).* The statement assumes that the items added as the
memory grows share the null distribution $F_q$ of the $N_0$ memory. Under the growth
protocol of Sections 7.3 and 8.1, an I-a memory starts as one foreign haystack and grows
from the split's pool, a mixture over haystacks. The law is then the one in Section 8.2.2:
the lower bound $\alpha$ still holds, but $1-(1-\alpha)^{N/N_0}$ is not an upper bound.
The proposition and its proof are unchanged.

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

*Amendment 2 (2026-12-06).* F2 held, and its stated continuation was to make this variant
co-primary. That continuation is not taken. The variant is run once, on development
questions, as an exploratory check (Section 8.2.12). Below $\hat\rho=0.80$ it becomes an
ablation.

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
- *Amendment 2 (2026-12-06).* The run of Section 8.2.10 is the only read of held-out
  LongMemEval in this study. Every later held-out reading (Steps 3–7) is computed from the
  rows that run commits. Anything those rows cannot supply is reported as not obtained.

### 7.3 Memory sizes

- $N_0$: the native haystack (about 491 turns).
- Larger memories add whole distractor sessions drawn without replacement from the
  19,195-session pool, excluding the question's own haystack and evidence sessions, to
  reach $3\times$, $10\times$, $30\times$ and $100\times N_0$, plus the full pool (about
  $400\times$).
- LoCoMo: native conversation, then turns from the other nine conversations (up to
  about $10\times$).
- *Amendment 2 (2026-12-06).* For the Section 8.2 line: sizes $N_0$, $3\times$,
  $10\times$, $30\times$ and $100\times$, nested; each split grows from its own pool
  (8.2.8), not from the 19,195-session pool; the full pool (about $400\times$) is not
  run.

### 7.4 Scorers

- Dense: `BAAI/bge-small-en-v1.5` (primary), `sentence-transformers/all-MiniLM-L6-v2`,
  `intfloat/e5-base-v2`, through `sentence-transformers`, which the repository already
  depends on. `nomic-embed-text`, the repository default, is added if it loads without
  the Ollama service.
- Sparse: BM25. Its scores are discrete and heavy-tailed, so it is the scorer most likely
  to violate A2′; it is included for that reason.
- *Amendment 2 (2026-12-06).* The scorers of the Section 8.2 line are fixed in 8.2.8:
  MiniLM at its published 256 tokens, and BM25 with statistics frozen per split.
  `nomic-embed-text` is not part of that line.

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

*Amendment 2 (2026-12-06), row "Oracle threshold".* There are two oracles (8.2.4):
(i) recalibrated with labels at each $N$ on development memories and applied unchanged to
held-out, the transfer reference; (ii) recalibrated in-sample on held-out nulls at each
$N$, the answer-rate ceiling. Neither enters the verdict.

### 7.6 Metrics

- FRR on Category I at $\alpha\in\{0.01,0.05,0.10,0.20\}$, by size and scorer.
- Answer rate on Category III, and the stricter "fired and the top item is evidence".
- Fire rate on Category II, reported as its own table.
- p-value calibration: QQ plot against uniform and Kolmogorov–Smirnov distance.
- Predicted against observed curves for Propositions 3 and 4.
- AUROC of each statistic at each size, as a threshold-free summary.

### 7.7 Seeds and significance

- ~~10 seeds for each distractor draw; 5 foreign haystacks per question per seed for I-a.~~
  *Amendment 2 (2026-12-06):* for the Section 8.2 line, one draw per memory and 5 foreign
  haystacks per question (8.2.8).
- Confidence intervals: cluster bootstrap over questions, 2,000 resamples;
  Clopper–Pearson where a proportion comes from one draw.
- Method comparisons are paired on the same queries. ~~The primary family is the gap test
  against each baseline, at the largest size, on (i) $|\mathrm{FRR}-\alpha|$ and (ii)
  answer rate at matched FRR; Holm correction across the family.~~ *Amendment 2
  (2026-12-06):* superseded as the primary family by Section 8.2. These comparisons are
  reported as secondary, at $100\times$, Holm-adjusted across the family as written.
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
- *Amendment 2 (2026-12-06).* The held-out run stores the top 21 scores per memory.
  Ablations that need anything else ($k>20$, injected duplicates, truncation, approximate
  retrieval) run on development only and are labelled so.
- *Amendment 2, result of 2026-12-06.* The shape-corrected variant of 8.2.12, after its
  exploratory development check gave $\hat\rho=16/44=0.364$ (Section 8.2.12, Result).

## 8. What counts as failure

Fixed before any real data is scored.

| Id | Outcome | Consequence |
|---|---|---|
| F1 | Step 2: FRR point estimate above $1.5\alpha$ at $\alpha=0.05$ or $0.10$, at $N_0$ or $10\times$, with $k=20$, $j=1$, on development Category I-a | **No-go.** Stop and report. Real memory scores have decreasing-hazard tails and the plain test over-fires |
| F2 | Step 2: FRR point estimate on development I-a below $0.6\alpha$ at both $\alpha=0.05$ and $0.10$, at $N_0$ ($10\times$ reported beside it) | **Stop and report**, because the headline changes from "exact" to "valid but conservative". Proposed continuation: the shape-corrected variant becomes co-primary |
| F3 | Step 2: $\hat\rho=\mathrm{AR}_{\text{gap}}/\mathrm{AR}_{\text{margin}}<0.80$ at $N_0$ and $\alpha=0.05$, the top-1 margin threshold matched to the gap test's realised FRR (Section 8.1) | **Stop and report.** The plain test is valid but too weak to be useful as it stands |
| F4 | ~~Test split: FRR of the gap test rises with $N$ (slope interval excludes 0)~~ **Amended 2026-12-06:** held-out (test) split: the FRR of the gap test rises above $\alpha$, by the rule below | ~~Size invariance fails. Reported as the main negative result~~ **Amended:** size validity fails for that scorer. Reported as the main negative result |
| F5 | Propositions 3 or 4: observed curve outside the bootstrap band of the prediction at more than one size *(Amendment 2: for Proposition 3 the prediction is fixed in the note below)* | That law fails on real data. Reported as such, with the residual pattern |
| F6 | Meta-recognition matches the gap test on FRR and answer rate at every size | The method adds nothing over Scheirer et al. The contribution reduces to the propositions and the two laws |

**F4, amended (Amendment 2, 2026-12-06).** The author's decision of 2026-12-05 replaces
"rises with $N$" by "rises above $\alpha$". Rule **[DECISION 7]**:

- $k=20$, $j=1$, held-out Category I-a, each scorer separately.
- Six cells: sizes $\{N_0,10\times,100\times\}$ by $\alpha\in\{0.05,0.10\}$.
- In each cell, $p_{F4}=(1+\#\{b:\mathrm{FRR}^*_b\le\alpha\})/(B+1)$ over the
  $B=10{,}000$ resamples of 8.2.7.
- F4 holds for the scorer if $p_{F4}<0.05/6$ in any cell.
- Reported with no decision attached: the point FRRs at all five sizes with intervals,
  and the slope of logit FRR on $\log_{10}(N/N_0)$ with its interval. The slope is the
  quantity of the original F4.
- Why: Proposition 2 bounds the FRR above by $\alpha+\Pr(s_{(k+1)}<u_q)$. It allows any
  FRR at or below $\alpha$, so only exceeding $\alpha$ contradicts it. Step 1 also observed
  the FRR rising towards $\alpha$ from below as $N$ grows for unbounded increasing-hazard
  nulls (Gaussian: FRR$/\alpha$ 0.13 at $N=100$ and 0.71 at $10^6$; spherical cosine in
  $d=384$: 0.12 and 0.65), but not for bounded-support ones (beta and uniform nulls stay
  at or below 0.08) [READ, Step 1 SUMMARY, Section 2]. The original wording would count
  that rise as failure.
- This relaxes a failure condition after data were seen, and is reported as such. The
  pilot showed the rise from $N_0$ to $10\times$: 0.009 to 0.012 at $\alpha=0.05$, and
  0.020 to 0.029 at $\alpha=0.10$ [READ, Step 2 SUMMARY].
- The original F4 was decided on an interval, so the amended rule is also an interval
  rule. The literal alternative, a point FRR above $\alpha$ in any cell, is listed in
  8.2.14.
- Operating characteristics of one $\alpha=0.05$ cell, simulated with $B=2{,}000$, 301×5
  rows and question ICC 0 to 0.3 [SIM, `docs/research/amendment2/statcritic/sim_f4.log`]:
  a false trigger in 0.003–0.004 of runs when FRR $=\alpha$; it detects $1.5\alpha$ in
  0.59–0.93 of runs and $2\alpha$ in 0.995–1.000. The $\alpha=0.10$ cells were not
  simulated. By the union bound, the chance of any false trigger over the six cells is at
  most about $6\times0.004=0.024$ when every cell sits exactly at $\alpha$.

**F5, amended for Proposition 3 (Amendment 2, 2026-12-06).** Row F5 keeps its wording.
For Proposition 3, "the prediction" is no longer the own-haystack form
$1-\mathbb E_q[a_q^{N/N_0}]$ but the protocol's growth law estimated on development
calibration pairs, $\widehat{\mathrm{FRR}}(\hat\tau_1;m)$ (8.2.3, 8.2.10)
**[DECISION 8]**, and the band is a two-sample bootstrap interval. The own-haystack form is
reported beside it. The change was made after the pilot, in which the query-level
own-haystack form under-predicted the observed $10\times$ FRR (0.18 against 0.28 at the
0.05 level [READ-d, `docs/research/amendment2/theorist/pilot_drift.log`]). It relaxes F5
for Proposition 3, and is reported as such.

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

### 8.2 Amendment 2: a corrected top-score threshold as the primary line

*Amendment of 2026-12-06, recording the author's decisions of 2026-12-05.* Written after
the Step 2 pilot (`53c513f`) and before any new data is touched: no new embedding, no
score on a memory larger than $10\times$, no held-out question embedded or scored, LoCoMo
not opened.

**Status:** ~~awaiting the author's review.~~ *Reviewed by the author on 2026-12-06. The
decisions are recorded in 8.2.14 ("Review of 2026-12-06") and as dated edits in 8.2.1,
8.2.5, 8.2.6, 8.2.7, 8.2.10, 8.2.11 and 8.2.13, committed before the development stage
(8.2.9) starts.* *Development stage run on 2026-12-06: the gate is not passed (8.2.9,
Result); the work stops for the author's review.* *Gate review of 2026-12-06: the
author's decisions are recorded in 8.2.14 ("Gate review of 2026-12-06") and as dated
edits in the number labels below and in 8.2.3, 8.2.6, 8.2.7, 8.2.8, 8.2.9, 8.2.10 and
8.2.13, committed before the gate is rerun.* *Gate rerun of 2026-12-06: the gate is
passed and the equality check passes (8.2.9, Result of the rerun); the freeze (8.2.10)
awaits the author's review.*

- This amendment is committed as drafted. Defaults are marked **[DECISION n]** and listed
  in 8.2.14.
- Nothing in the new primary line (8.2.1–8.2.10) runs until the author approves or
  changes those defaults. A change is a dated edit to this section, made before the
  development stage of 8.2.9 starts.
- The one run allowed before that review is the exploratory shape check of 8.2.12, on the
  committed pilot rows.

**Changes made in place**, with the original wording kept: the status line and Section 1,
Section 3 (correction), Section 5.3 (scope of Proposition 3), Section 6, Sections 7.2,
7.3, 7.4, 7.5, 7.7 and 7.8, rows F4 and F5 of Section 8 with their notes, and Section 9.

**Number labels.**

- [READ]: a committed file.
- [READ-d]: computed from committed development rows, or from the development corpus
  (ids, texts and flags only; nothing embedded or scored).
- [SIM]: a synthetic simulation.
- [SIM-d]: a simulation from a model fitted to committed development rows (added at the
  review of 2026-12-06).
- [RESCORE-d]: computed by scoring development pairs again with the development stage's
  own code: dense scores as dot products of its cached development embeddings (nothing
  embedded), BM25 scores from the development texts with the frozen statistics of 8.2.8
  (added at the gate review of 2026-12-06).
- [RSN]: reasoned.
- The design scripts behind every [SIM], [READ-d] and [RESCORE-d] number are committed with their logs
  under `docs/research/amendment2/`. They are design scratch, not package code. Its
  README maps each number to a file.

#### 8.2.1 Claim

Verbatim, the author's decision of 2026-12-05: "a top-score threshold calibrated at
$N_0$, then corrected for $N$ using Proposition 3, holds the false-retrieval rate at alpha
at $10\times$ and $100\times$, and keeps a higher answer rate than the gap test and the
margin."

Operational reading:

- $\alpha=0.05$ decides. $\alpha=0.10$ is secondary and never enters the verdict.
- "Holds at $\alpha$": the held-out FRR lies in the band of 8.2.6 at both $10\times$ and
  $100\times$. The claim is not reworded to "at or below $\alpha$" **[DECISION 4]**.
- "Higher answer rate": the strict answer rate at matched FRR, against the margin and the
  gap test, at both $10\times$ and $100\times$ **[DECISIONS 2, 3]**.
- ~~Scorers: bge-small, MiniLM, e5, and BM25 with frozen statistics (8.2.8)
  **[DECISIONS 5, 6]**.~~
- *Review of 2026-12-06.* Scorers (8.2.8) **[DECISIONS 5, 6]**:
  - bge-small decides;
  - MiniLM and e5 are replications, each reported as replicated or not replicated by the
    same rules;
  - BM25 with frozen statistics is a scope statement with no decision.
- *Review of 2026-12-06.* The claim is read as two claims, reported separately and never
  combined into one label (8.2.6):
  - **Claim A, calibration** ("holds the false-retrieval rate at alpha at $10\times$ and
    $100\times$"): the FRR component for C, plus the F5 reading for U (8.2.10), which
    tests the growth law that C's correction rests on;
  - **Claim B, power** ("keeps a higher answer rate than the gap test and the margin"):
    the answer-rate component.

#### 8.2.2 Growth law of the protocol, and what Proposition 3 gives

- An I-a row $(q,h)$ starts from one foreign haystack $h$. Growth adds whole sessions from
  the split's pool, a mixture over haystacks. At $100\times$ a development memory uses a
  median 0.56 of the pool sessions it can reach [READ-d, `data_eng/feasibility_dev.json`].
- Write $a_{qh}(\tau)=F_{qh}(\tau)^{N_0}$, and $n_{h'}$ for the items added from pool
  haystack $h'$, with $\sum_{h'}n_{h'}=(m-1)N_0$. Then
$$\mathrm{FRR}_\tau(mN_0)=1-\mathbb E\Big[a_{qh}(\tau)\prod_{h'}F_{qh'}(\tau)^{n_{h'}}\Big].$$
- If growth items are independent draws from the pool distribution
  $\bar F_q=\mathbb E_{h'}F_{qh'}$ (no haystack effect within the pool), this becomes
$$\mathrm{FRR}_\tau(mN_0)=1-\mathbb E_{q,h}\big[a_{qh}(\tau)\,\bar F_q(\tau)^{(m-1)N_0}\big],$$
  the form that C estimates (8.2.3). With independent random haystack effects,
  $\mathbb E\,F_{qh'}^{\,n_{h'}}\ge\bar F_q^{\,n_{h'}}$ by Jensen's inequality, so this form
  overstates the FRR of growth by whole sessions, and a threshold set by it errs towards
  firing less [RSN].
- Proposition 3 as stated is the case $F_{qh'}=F_{qh}$ for every pool haystack.
- Under the protocol, $\bar F_q^{N_0}\le\mathbb E_h a_{qh}$ by Jensen's inequality, so
  growth items fire more often than the $N_0$ maxima suggest [RSN]. As a result:
  - the lower bound $\alpha$ of Proposition 3 still holds;
  - $1-(1-\alpha)^m$ is not an upper bound;
  - a bound-inverting correction has no "FRR $\le\alpha$" guarantee;
  - the predictions of 8.2.5 are empirical.
- Development spread of $s_{(1)}$ at $N_0$: SD 0.0435 between questions, 0.0384 within a
  question between haystacks [READ-d].
- A remark stating this law is added to PROOFS.md Section 5 before the freeze.

#### 8.2.3 The corrected threshold C (default, [DECISION 1])

**Calibration set.**

- Every eligible pair of a development question and a foreign development haystack at
  $N_0$, with eligibility as in 8.1 and abstention questions included.
- 39,316 rows, 194–198 per question [READ-d]. No row is excluded. No seed is needed,
  because the pairs are enumerated.
- Row $j$ keeps $N_{0,j}$ and its top-21 scores $z_{j,1}\ge\dots\ge z_{j,21}$.
  *Gate review of 2026-12-06: its top $k$ scores, with one $k$ per scorer ("Stored
  depth", below).*

**Estimator.** For question $q$ with $R_q$ rows and $n_q=\sum_h N_{0,qh}$, threshold $t$
and size factor $m$:

- $K_q(t)=\sum_h\#\{i\le21: z_{qh,i}>t\}$.
- $d_j=(m-1)\,N_{0,j}$.
- $\hat b_j(t;m)=\prod_{i=0}^{K_q(t)-1}\max\!\big(0,\,1-d_j/(n_q-N_{0,j}-i)\big)$.
  - This is the chance that $d_j$ items drawn without replacement from the question's
    other calibration items include none above $t$. It is used only where row $j$ itself
    has none above $t$.
  - If the calibration items were independent draws from $\bar F_q$, $\hat b_j$ would be
    an unbiased estimate of $\bar F_q(t)^{d_j}$ (a U-statistic) [RSN]. Items within one
    haystack are not independent, which is one reason the predictions are empirical.
- $\widehat{\mathrm{FRR}}(t;m)=1-\frac1{|Q|}\sum_{q\in Q}\frac1{R_q}\sum_h\mathbf 1\{z_{qh,1}\le t\}\,\hat b_{qh}(t;m)$,
  where $Q$ is the set of calibration questions in use: all 199 for the frozen fit, one
  fold in the gate (8.2.9), the drawn multiset in a procedure resample (8.2.7). It does not
  increase as $t$ grows.
- $\hat\tau_m$ is the smallest of all calibration scores $z_{j,i}$ ($i\le21$, every row)
  with $\widehat{\mathrm{FRR}}(t;m)\le\alpha$, for $m\in\{3,10,30,100\}$. Since
  $\widehat{\mathrm{FRR}}$ changes only at these scores, this is also the smallest real $t$
  that meets the condition. $m$ is the nominal size factor; a built memory holds at least
  $mN_0$ items (8.2.8).
- At $m=1$, $\hat b\equiv1$ and $\hat\tau_1$ is the empirical quantile. That is the
  uncorrected threshold U.
- One value per (scorer, $\alpha$, $m$), frozen at 8.2.10.

**Guards.** If either fails, the work stops (8.2.9):

- no calibration row has $z_{j,21}>t$ at any threshold $t$ where
  $\widehat{\mathrm{FRR}}(t;m)$ is used with $m>1$: every $\hat\tau_m$, and $\hat\tau_1$
  at $\alpha=0.05$ and $0.10$ for the F5 prediction. Counts $K_q(t)$ from the stored top
  21 can only be too low, which only lowers $\widehat{\mathrm{FRR}}$; so if the guard holds
  at the chosen $\hat\tau_m$, the search returns what exact counts would give [RSN];
- $d_j<n_q-N_{0,j}$ for every row.

**Stored depth (gate review of 2026-12-06).** Added after the first development run
failed the first guard at one threshold, $\hat\tau_1$ at $\alpha=0.10$, for bge-small and
MiniLM (8.2.9, Result; four $(t,m)$ entries each, $m\in\{3,10,30,100\}$), before the rerun.

- Each calibration row stores its top $k$ scores $z_{j,1}\ge\dots\ge z_{j,k}$, one $k$
  per scorer, instead of 21. In this section the index 21 of $K_q(t)$, of the candidate
  set of $\hat\tau_m$ and of the first guard names the last stored score; it now reads
  $k$. The estimator, the guards' wording and use, the gate rule and every band are
  otherwise unchanged. P3-shift, a side rule, still reads ranks 1 to 21.
- Where the estimate is used. Every use of $\widehat{\mathrm{FRR}}(t;m)$ with $m>1$ is
  at a threshold $\hat\tau_m(\alpha;w)$ with $m\ge1$, $\alpha\in\{0.05,0.10\}$ and $w$
  a set of question weights:
  - the frozen fit (all 199 questions): every $\hat\tau_m$, and $\hat\tau_1$ for the F5
    prediction;
  - the two gate folds (8.2.9);
  - the development side of each of the 2,000 procedure resamples of 8.2.7, which F5
    shares (8.2.10). Their draws are fixed in 8.2.7 from development data alone.
- Since $\hat b\le1$, $\hat\tau_m(\alpha;w)\ge\hat\tau_1(\alpha;w)$; and
  $\hat\tau_1(0.05;w)\ge\hat\tau_1(0.10;w)$. So every use is at or above
  $t_{\mathrm{low}}=\min_w\hat\tau_1(0.10;w)$, the minimum over those 2,003 weight sets
  [RSN].
- **How many are stored:** $k$ is the smallest depth, at least 21, at which every
  calibration row's $k$-th score is at or below $t_{\mathrm{low}}$.
- **Why that is enough** [RSN]: every score of a row above $t_{\mathrm{low}}$ is then
  stored, so for every $t\ge t_{\mathrm{low}}$ the stored count above $t$ is the exact
  count, and $K_q(t)$ is exact at every use. The first guard then holds at every use by
  construction. It is still computed and checked at every use where it was before (the
  full fit and the gate folds). At the resample uses, where it was never computed, the
  held-out runner checks it before reading held-out data (8.2.10, Runner guards).
- Measured on the development pairs before this edit
  (`docs/research/amendment2/review2/depth_check.log`): $t_{\mathrm{low}}$ and
  $\hat\tau_1$ [READ-d, from the committed calibration pairs]; $k$ and the row counts
  [RESCORE-d]. The rescored rank 21 equals the committed value on all 39,316 pairs, for
  every scorer (the script asserts it):

  | | bge-small | MiniLM | e5 | BM25 |
  |---|---|---|---|---|
  | $t_{\mathrm{low}}$ | 0.676170 | 0.456567 | 0.814171 | 18.725196 |
  | full-fit $\hat\tau_1$ at $\alpha=0.10$ | 0.688973 | 0.481882 | 0.819390 | 20.440808 |
  | $k$ | 28 | 28 | 25 | 25 |
  | rows needing more than 21 scores (of 39,316) | 9 | 13 | 3 | 2 |

  The rerun computes $t_{\mathrm{low}}$ and $k$ by committed code and records them. The one
  row per scorer whose $z_{j,21}$ lay above $\hat\tau_1(0.10)$ has 24 (bge-small) and 22
  (MiniLM) items above it [RESCORE-d].
- **Why the guarded values cannot move** [RSN]. More stored scores can only raise
  $K_q(t)$, which lowers $\hat b$ and raises $\widehat{\mathrm{FRR}}$. So the 21-score
  estimate is never above the $k$-score estimate, and the two are equal at any $t$ where no
  row has $z_{j,21}>t$. Take $\hat\tau_m$ found with 21 scores where the guard held: both
  estimates are equal there and meet $\alpha$. At every smaller real $t$ the 21-score
  estimate is above $\alpha$: it is above $\alpha$ at each smaller 21-score candidate and
  constant between candidates, and below every candidate no row has $z_{j,1}\le t$, so it
  is 1. The $k$-score estimate, at least as high, is above $\alpha$ there too. The search
  with $k$ scores therefore returns the same $\hat\tau_m$ with the same estimate, and
  every threshold and gate rate whose guard held in the first run is unchanged.
  $\hat\tau_1$ uses no counts. The values that can change are the predictions
  $\widehat{\mathrm{FRR}}(\hat\tau_1;m)$ at the one threshold that failed, $\hat\tau_1$
  at $\alpha=0.10$, for bge-small and MiniLM (all four $m$). Exact counts there are at
  least as large, so those predictions cannot fall; they rise here, since both rows have
  more than 21 items above $\hat\tau_1$.

**Why this estimator** [SIM]:

- Worlds: the three worlds of the statistics review (`statcritic/world.py`):
  - A: question spread only;
  - B: fitted to the development ICC 0.563 and drift ratio 0.701 [READ-d];
  - S: fitted to the pilot point.
- Setup: calibration on $199\times194$ rows; held-out $301\times5$ rows; pool growth; 400
  calibration draws per world (`synth/est_oc.py`, `synth/log3_*.txt`).
- Population FRR of C: 0.051–0.057 at $10\times$ and 0.052–0.062 at $100\times$.
- In the same worlds:
  - bound inversion at $\alpha_m=1-(1-\alpha)^{1/m}$: 0.045–0.060 and 0.032–0.041;
  - a local-exponential tail shift ("P3-shift"): 0.030–0.051 and 0.013–0.053;
  - the development-recalibrated oracle: 0.050 and 0.049–0.051;
  - U: 0.28–0.33 and 0.56–0.71;
  - C with the approximation $\hat b\approx e^{-d_jK_q/n_q}$ ("POOL"): 0.052–0.057 and
    0.063–0.069;
  - a local-exponential mixture fit without the $N_0$ anchor ("DIRECT"): 0.031–0.055 and
    0.013–0.058.
- Band-met rates for $[0.025,0.075]$ at both sizes, in the worst world: C 0.6975, POOL
  0.60, bound inversion 0.465, DIRECT 0.015, P3-shift 0.0125. C has the best worst case
  among deployable candidates, and it uses no tail model. In worlds B and S, P3-shift
  (0.8475, 0.84) and DIRECT (0.8625, 0.775) meet the band more often than C (0.805,
  0.6975); both fall to about 0.013 at $100\times$ in world A.
- The worlds grow memories by independent pool items, the form C estimates (8.2.2).
- How development data entered: the estimator was not chosen by comparing candidates'
  development FRRs, but development data informed the choice. Worlds B and S are fitted to
  development statistics (S to the pilot's 0.009 to 0.0905 point); per-row tail
  extrapolation was rejected on development rows; and bound inversion's development
  $10\times$ FRR was seen before C was adopted (8.2.11).

**Reported beside C, with no decision attached:**

- bound inversion: on the same calibration pairs, the smallest observed $s_{(1)}$ with at
  most $\lfloor\alpha_m n\rfloor$ of the $n$ pairs above it ($\alpha_{10}=0.0051162$,
  $\alpha_{100}=0.00051280$). The simulation used the conformal rank
  $\lceil(n+1)(1-\alpha_m)\rceil$, which differs by about one pair at $n\approx39{,}000$;
  the development readings of 8.2.11 used two other conventions, named there;
- P3-shift;
- C with own-haystack growth.

**Scope, stated in the paper.** C uses only $N_0$ memories, but many: each development
question is scored against 194–198 foreign haystacks, about 95,000 items [RSN], the scale
of the growth pool. The correction needs a labelled library of native-size null memories,
not one calibration memory per query.

#### 8.2.4 Comparators

| Id | Fires when | Threshold set on |
|---|---|---|
| C | $s_{(1)}>\hat\tau_m$ | 8.2.3 |
| U (uncorrected) | $s_{(1)}>\hat\tau_1$ at every size | the same pairs, $m=1$ |
| O-dev (oracle i) | $s_{(1)}>t^{\mathrm{dev}}_m$ | development I-a 5-pair rows at size $m$ (995), matched rule of 8.1 at FRR $\alpha$; applied unchanged to held-out |
| O-ho (oracle ii) | $s_{(1)}>t^{\mathrm{ho}}_m$ | held-out I-a rows at size $m$, in-sample, at most $\lfloor0.05\times1505\rfloor=75$ rows above |
| Margin, deployed | $s_{(1)}-s_{(2)}>\tau$ | the calibration pairs at $N_0$, matched rule of 8.1 at FRR $\alpha$; carried to every size |
| Margin, matched | same | held-out I-a rows at size $m$, in-sample, at most as many fires as C |
| Gap test, deployed | $p_k\le\alpha$ ($k=20$, $j=1$) | nothing (label-free) |
| Gap, matched | $R_k>r$ | as the matched margin; an undefined $p$ does not fire. A labelled threshold, reported apart from the label-free test |

Matched thresholds are fitted in-sample on the nulls they are scored on, as in F3. This
favours the baselines.

#### 8.2.5 Predictions, committed now (held-out I-a, $\alpha=0.05$)

| Rule | $N_0$ | $10\times$ | $100\times$ | $3\times$, $30\times$ |
|---|---|---|---|---|
| C | equals U | **0.05**; expected 0.051–0.057 [SIM, independent growth] | **0.05**; expected 0.052–0.062 [SIM, independent growth] | 0.05; no simulated value; reported only |
| U | 0.05 | 0.28–0.33 [SIM]; the homogeneous 0.401 [RSN] is not a bound | 0.56–0.71 [SIM]; 0.994 [RSN] is not a bound | freeze-time value (below) |
| O-dev | 0.05 | about 0.05 [SIM] | about 0.05 [SIM] | not simulated |
| O-ho | at most $75/1505=0.0498$ by construction | same | same | same |
| Gap test | at most $\alpha+\Pr(s_{(k+1)}<u_q)$ under A2′ (Proposition 2); pilot 0.009 [READ] | same bound; pilot 0.012 [READ] | same bound | same bound |
| Margin | no prediction from Proposition 3 | none | none | none |

- **Tolerance and failure condition** for C: 8.2.6.
- Added at the freeze by fixed procedures; these never move the band:
  - $\widehat{\mathrm{FRR}}(\hat\tau_1;m)$ for $m\in\{3,10,30,100\}$, the F5 prediction for
    U;
  - the gate's cross-fit values (8.2.9).

**Answer rates, predicted before any new data** (added at the review of 2026-12-06;
bge-small, $\alpha=0.05$, development rows only; files under
`docs/research/amendment2/review1/answer_rates/`):

- $10\times$ is read from the committed pilot rows [READ-d, `read_10x.log`]. $100\times$ is
  simulated by growing the $10\times$ rows with a generalised Pareto tail per question,
  one shape pooled over questions ($\hat\xi=-0.10$) [SIM-d, `predict_100x_gpd.log`]: a
  model fitted to development rows, not a reading.
- C cannot be fitted yet, because its calibration pairs are first scored in the
  development stage. Its stand-in at each size is the in-sample top-score threshold with
  at most 49 of the 995 development I-a rows above it, so its FRR is 0.049 by
  construction. The real C will sit elsewhere: the held-out SD of its FRR at a frozen
  threshold is about 0.01 [SIM].
- The deployed margin is also a stand-in: matched at $N_0$ on the 995 I-a rows
  ($\tau=0.04542$), not on the calibration pairs.
- Brackets: 95% cluster-bootstrap intervals over the 199 development questions, every
  threshold refitted, 2,000 resamples. At $100\times$ they leave out model uncertainty,
  which is given below.

| Rule | strict $10\times$ | plain $10\times$ | strict $100\times$ | plain $100\times$ |
|---|---|---|---|---|
| C (stand-in) | 0.138 [0.091, 0.196] | 0.282 [0.221, 0.372] | 0.036 [0.011, 0.073] | 0.131 [0.086, 0.190] |
| Margin, matched | 0.138 [0.085, 0.190] | 0.207 [0.147, 0.293] | 0.060 [0.028, 0.098] | 0.134 [0.091, 0.185] |
| Gap, matched | 0.085 [0.047, 0.126] | 0.133 [0.085, 0.184] | 0.050 [0.025, 0.082] | 0.097 [0.067, 0.138] |
| Margin, deployed (FRR 0.049; $100\times$ 0.056 [0.035, 0.080]) | 0.138 | 0.207 | 0.067 | 0.146 |
| Gap test, deployed (FRR 0.012; $100\times$ 0.017) | 0.032 | 0.059 | 0.030 | 0.050 |

Predicted strict differences, with paired intervals [`summary.log`]:

- $\Delta_{\text{margin}}$: $+0.000$ $[-0.053,+0.063]$ at $10\times$; $-0.024$
  $[-0.056,+0.009]$ at $100\times$. On development at $10\times$ the matched and the
  deployed margin fire on the same Category III memories, so this is one comparison, not
  two.
- $\Delta_{\text{gap}}$: $+0.053$ $[+0.006,+0.109]$ at $10\times$; $-0.014$
  $[-0.046,+0.023]$ at $100\times$.
- **Predicted: Claim B is not met.** C is predicted not above the matched margin at
  either size, and not above the matched gap at $100\times$.

Limits of the $100\times$ numbers [SIM-d, `verify/v3_*.log`, `verify/v4_checks.log`]:

- Used to predict $10\times$ from $N_0$, the same model predicted every Category III rate
  too low (11 of 11), and the matched margin and matched gap significantly so (strict
  $-0.059$ and $-0.038$; `validate_10x_gpd.log`). The $100\times$ levels above are
  therefore likely low. Differences between rules are less affected, but at $10\times$ the
  model's differences leaned towards C ($+0.034$ against the margin, $+0.013$ against the
  gap).
- C's $100\times$ strict rate is 0.036–0.062 across treatments of the per-question tail
  scales, and 0.013–0.069 across tail families (`summary.log`). With the scales shrunk
  towards their mean,
  $\Delta_{\text{gap}}(100\times)$ is $-0.001$, and $+0.017$ with one common scale;
  $\Delta_{\text{margin}}(100\times)$ stays negative ($-0.016$ and $-0.012$).
- The deployed margin's predicted $100\times$ FRR is 0.056 under the chosen model and
  0.012–0.149 across all fitted models.
- The model-choice rule was written after a first comparison of the models with the
  $10\times$ readings had been seen. It fell back to its stated default.

**If Claim A holds and Claim B fails** (verbatim, the author's review of 2026-12-06): "the
paper's main finding is that a margin calibrated once needs no correction and answers as
often."

Each part of the sentence is used only as far as named held-out readings support it.
These readings carry no decision:

- *"Calibrated once needs no correction":* the deployed margin's held-out FRR lies in
  $[0.025,0.075]$ at both $10\times$ and $100\times$. Predicted: 0.049 and 0.056
  [READ-d, SIM-d]. If it lies outside at either size, the paper says so instead.
- *"Answers as often":* $\Delta_{\text{margin}}$ at $10\times$ and $100\times$ with its
  95% interval, and beside it the deployed margin's strict rate minus C's (predicted
  $+0.000$ $[-0.066,+0.053]$ and $+0.031$ $[-0.008,+0.063]$). No equivalence margin was set
  in advance, so the paper reports "no difference detected" with the intervals, not
  equivalence.
- Direction, per size. If $\Delta_{\text{margin}}$'s interval lies wholly below 0, or the
  deployed-minus-C interval wholly above 0, the paper says that margin answered more often
  at that size. If $\Delta_{\text{margin}}$'s interval lies wholly above 0, or the
  deployed-minus-C interval wholly below 0, C answered more often there, and "answers as
  often" is not claimed for that size.
- If $\Delta_{\text{margin}}$ passes (8.2.6) at a size, C answers more often than the
  matched margin there: the sentence is not used for that size, and not at all if it
  passes at both sizes. This covers Claim B failing only against the gap test.

#### 8.2.6 Decision rules

**FRR component**, per scorer, $\alpha=0.05$, held-out I-a with 1,505 rows per size, on
point estimates as in F1–F3 **[DECISION 4]**:

- *Met:* $\mathrm{FRR}_C\in[0.025,0.075]$ at both $10\times$ and $100\times$. That is
  $[0.5\alpha,1.5\alpha]$; $1.5\alpha$ is F1's limit.
- *Failed (over-fires):* $\mathrm{FRR}_C>0.075$ at either size.
- *Not met (over-conservative):* $\mathrm{FRR}_C<0.025$ at either size, and above 0.075 at
  neither.
- At $\alpha=0.10$ the band is $[0.05,0.15]$. Secondary.
- U at $N_0$ is reported against $[0.025,0.075]$ as a transfer check, with no decision.

**Answer-rate component**, per scorer, $\alpha=0.05$:

- $\mathrm{AR}_{\mathrm{strict}}(X,m)$: the fraction of the 282 held-out Category III
  memories at size $m$ on which $X$ fires and the top item is evidence (tie rule, 8.2.8).
- $\Delta_b(m)=\mathrm{AR}_{\mathrm{strict}}(C,m)-\mathrm{AR}_{\mathrm{strict}}(b\ \text{matched},m)$,
  for $b\in\{$margin, gap$\}$ and $m\in\{10\times,100\times\}$.
- A comparison passes if the 2.5th percentile of its paired bootstrap distribution
  (8.2.7) is above 0.
- The component is *met* if all four pass.
- None of these can stand in for that comparison: the plain rate, the deployed operating
  points, $\alpha=0.10$, or $10\times$ alone.

**Top-1 ceiling (gate review of 2026-12-06; descriptive, no decision; fixed before the
held-out run).**

- For every scorer and at every size ($N_0$, $3\times$, $10\times$, $30\times$,
  $100\times$): the top-1 rate on Category III with no abstention. That is the share of
  the Category III memories whose top item is evidence, by the tie rule of 8.2.8.
- Reported next to the strict answer rates, with its 95% percentile interval from the
  bootstrap of 8.2.7.
- Every rule's strict rate is at most this rate, so the cost of the guarantee is read
  against it. It enters no claim, label or test.
- The development stage reports it too (8.2.9).

~~**Verdict.**~~

- ~~CONFIRMED if every scorer in {bge-small, MiniLM, e5, BM25 with frozen statistics} meets
  both components **[DECISION 5]**.~~
- ~~Otherwise NOT CONFIRMED.~~
- ~~Under the verdict, for each scorer: FRR component met / failed / not met; answer-rate
  component met / not met. No other label is used.~~
- ~~Attribution diagnostics (8.2.10) appear in the discussion and never change the verdict.~~

**Verdict, review of 2026-12-06 [DECISION 5, changed].** The rules, band and tests above
are unchanged. There are two claims, each with its own label, reported separately and
never combined into one label:

- **Claim A, calibration**, decided on bge-small:
  - *met* if C's FRR component is met and F5 does not hold for U (8.2.10);
  - *not met* otherwise;
  - both parts are also reported alone: FRR component met / failed / not met; F5 holds /
    does not hold, with the side of each size where the law fails.
- **Claim B, power**, decided on bge-small: the answer-rate component, *met* or *not met*,
  with its four comparisons.
- **Replications**, MiniLM and e5, each scorer and each claim separately: *replicated* if
  the claim is met on that scorer by the same rules, otherwise *not replicated*. Beside
  each, the parts are reported as for bge-small: FRR component met / failed / not met, F5
  holds / does not hold, answer-rate component met / not met. A replication never changes
  a bge-small label.
- **BM25 with frozen statistics** is a scope statement: its FRRs, answer rates and F5
  reading are reported with no label.
- No other label is used; there is no overall CONFIRMED or NOT CONFIRMED.
- Attribution diagnostics (8.2.10) appear in the discussion and never change a label.

**Operating characteristics** [SIM; 400 calibration draws per world; held-out pool
120,000 items; `synth/est_oc_*_120000.json`]:

| | world A | world B | world S |
|---|---|---|---|
| C: FRR component met (one scorer) | 0.8875 | 0.805 | 0.6975 |
| C: failed (above 0.075 at either size) | 0.085 | 0.1625 | 0.28 |
| O-dev: met | 0.8725 | 0.795 | 0.8175 |
| Bound inversion: met | 0.8425 | 0.61 | 0.465 |
| U: met | 0 | 0 | 0 |

- The held-out pool of 120,000 items is a reasoned size: 199,509 turns in all, less 90,045
  development turns, leaves at least 109,464, plus sessions shared between the splits
  [RSN]. C was simulated at this size only. For the other rules, pools of 87,631 and
  199,509 change the held-out spread modestly (`statcritic/oc_report.txt`).
- The worlds grow by independent pool items; under growth by whole sessions with haystack
  effects C would fire less than they show (8.2.2) [RSN].
- A procedure biased to FRR 0.09 meets the band in 0.13–0.27 of runs [SIM,
  `statcritic/rules_table.txt`].
- The noise floor comes from calibrating on 199 questions:
  - the frozen threshold's population FRR has SD 0.008–0.016 across calibration draws
    [SIM];
  - held-out sampling at a fixed threshold adds SD 0.008–0.011 at FRR 0.05 [SIM,
    `statcritic/oc_report.txt`];
  - more rows or seeds do not reduce it.
- ~~With four scorers required, the chance that all meet the FRR component is at most $p$,
  and at least $p^4$ if the scorers' outcomes are positively associated, which is likely
  because they share questions and memories (not simulated). For $p$ above that range is
  0.24–0.89 [RSN from SIM]. In general the lower bound is only $\max(0,4p-3)$.~~ *Review of
  2026-12-06: no longer applies, because bge-small alone decides.*
- The answer-rate component is expected not to be met (8.2.11).

**Operating characteristics of Claim A**, recomputed at the review of 2026-12-06 for
bge-small deciding alone [SIM; 400 calibration draws per world with new seeds; held-out
$301\times5$ rows; pool 120,000 items; F5 bootstrap $B=2{,}000$;
`docs/research/amendment2/review1/claimA_oc/aggregate_main.log`]:

| | world A | world B | world S |
|---|---|---|---|
| C: FRR component met | 0.8925 | 0.8175 | 0.735 |
| F5 holds (a false alarm here: these worlds grow by independent items, so the law is true) | 0.035 | 0.0675 | 0.1125 |
| **Claim A met** | **0.870** | **0.7875** | **0.690** |
| C met, but F5 holds | 0.0225 | 0.030 | 0.045 |
| Claim A met, with the 8.2.3 guard applied as a stop | 0.8675 | 0 | 0 |

- Monte Carlo SE about 0.023 at most. With their recorded seeds, the C rows of the table
  above (0.8875, 0.805, 0.6975) reproduce exactly (`replicate_est_oc_*.log`). The new
  seeds' C-met rates agree with them within Monte Carlo error ($z=+0.23$, $+0.45$,
  $+1.18$; `aggregate_main.log`). In world S the new seeds' mean C FRR is 0.002–0.003
  lower ($z$ about $-2.1$ to $-2.6$; `verify/agg_replay.log`), so the committed S row (seed
  124) looks about 2 SE pessimistic: four new 400-draw sets give C met 0.720–0.760 (mean
  0.737) and Claim A met 0.6475–0.720 (mean 0.687) (`aggregate_main.log`,
  `trunc_aggregate.log`, `verify/agg_indep.log`, `verify/agg_trunc_exact.log`).
- F5's false-alarm rate is low in world A (0.035; per-size failure rates 0.035–0.05 against
  a nominal 0.05). It rises in B and S, almost entirely on the high side: in B about
  equally at $10\times$, $30\times$ and $100\times$, in S mostly at $30\times$ and
  $100\times$, where the low side almost vanishes in both. Their calibration rows carry
  haystack effects that their growth does not, so the prediction falls below the true FRR
  (by 0.016 and 0.043 at $100\times$).
- Under the real protocol, growth adds whole sessions, which by 8.2.2 moves the true FRR
  of U below the prediction, so F5 can also fail on the low side. The net sign on real
  data is unknown [RSN]. These rates are operating characteristics with the law true, not
  forecasts.
- **The guard.** In worlds B and S some calibration row has $z_{j,21}>\hat\tau_1$ in every
  draw (60 and 189 rows on average), and $z_{j,21}>\hat\tau_{10}$ in 0.54 and 0.955 of
  draws. There a haystack shift moves every rank alike: the within-question SD of rank 21,
  in units of the gap from rank 1 to rank 21, is 0.52 and 0.74 in B and S, 0.08 in A, and
  0.18 in the development pilot rows [SIM, READ-d, `verify/spread_check.log`]. On those
  995 committed development I-a rows at $N_0$, none has $s_{(21)}$ above the $\hat\tau_1$
  analog (0.7085 at $\alpha=0.05$, 0.6853 at $0.10$; largest $s_{(21)}$ 0.6665) [READ-d,
  `verify/dev_guard_check.log`]. With all 490 ranks against 21, at most 1 of 400 C, F5 or
  Claim A decisions changed in B and S (`verify/agg_trunc_exact.log`). Stated before the
  development stage: the guard is expected to hold at $\hat\tau_1$ for $\alpha=0.05$,
  with a small chance of failing at $\alpha=0.10$; the development stage settles it. The
  guard is kept as written, and a failure stops the work for review (8.2.9).
- Replications were not simulated.

#### 8.2.7 Statistics

**Bootstrap.**

- Clusters: the 301 held-out question ids. $B=10{,}000$, seed
  `cell_rng("amend2-bootstrap", scorer)`.
- Each resample takes all rows of the drawn ids at every size: 5 I-a rows per id, the III
  row of answerable ids, the II-a row of abstention ids.
- Frozen in every resample: C, U, the deployed margin and O-dev.
- Refitted in every resample: the matched thresholds and O-ho.
- All methods use the same resamples.

**Intervals.**

- FRR intervals are labelled "conditional on the frozen threshold".
- Beside them, with no decision: a two-sample interval for the procedure. It also
  resamples development ids and refits $\hat\tau_m$ (2,000 resamples, seed
  `cell_rng("amend2-procedure", scorer)`).
  - *Gate review of 2026-12-06:* the draws come from that generator in this order:
    first a $2{,}000\times199$ array of indices into the sorted development ids, then a
    $2{,}000\times301$ array of indices into the sorted held-out ids, each drawn as
    `bootstrap_draws` (`step2_analysis.py`) draws. The development side is therefore fixed
    by development data alone; it sets the stored depth of 8.2.3. F5 uses the same
    resamples (8.2.10).

**Multiplicity.**

- The claim is a conjunction. By intersection-union, each comparison is tested at
  one-sided 0.025 with no adjustment, and all must pass.
- A comparison quoted alone carries a Holm-adjusted $p$ over the 16 answer-rate
  comparisons (4 scorers × 4). *Kept at the review of 2026-12-06: the family stays 16,
  BM25 included, although only bge-small decides.*
- The FRR band is a decision rule, not a test; its error rates are in 8.2.6.
- Secondary readings are labelled and not adjusted.

**Hub diagnostic.**

- Per scorer: the share of $100\times$ I-a false fires whose top item (`top_item_sha`) is
  the single most frequent one.
- If it is above 0.10, results are also reported without those rows. The verdict does not
  change.

#### 8.2.8 Data, memories, scorers

**Splits and pools.**

- Development: `results/step2/dev_question_ids.txt` (199 ids).
- Held-out: the other 301 ids, computed as the complement at run time and asserted to be
  301.
- Growth pool:
  - every session of that split's haystacks, sorted by id;
  - less the forbidden sessions of 8.1: the query's haystack, the target haystack, the
    query's answer sessions, and any session holding one of its evidence texts.
- Held-out I-a foreign haystacks are held-out haystacks. Sessions shared between the
  splits are kept, and the manifest counts them.
- Deviation from 7.3, stated: held-out growth mirrors the development regime that the
  gate tests **[DECISION 9]**.

**Memories.**

- I-a: 5 eligible foreign haystacks per question, `cell_rng("step2-ia", question_id)`
  (8.1). 995 development rows and 1,505 held-out rows per size.
- I-b: answerable questions, own haystack less evidence, $N_0$ only.
- III: answerable questions, own haystack, every size.
- II-a: abstention questions, own haystack, every size; evidence is every turn of their
  answer sessions. 11 development, 19 held-out.
- Calibration pairs (development only): all 39,316 at $N_0$.
- Held-out pairs (diagnostic only):
  - every eligible held-out pair at $N_0$;
  - per row: $s_{(1)}$, $s_{(2)}$, and the count of items above each frozen
    $\hat\tau_m$.
  - *Gate review of 2026-12-06:* "each frozen $\hat\tau_m$" means $m\in\{1,3,10,30,100\}$
    at $\alpha=0.05$ and $0.10$, so U's $\hat\tau_1$ is included; each count is taken over
    every item of the pair. Each row also stores `items` ($N_{0,j}$), which the growth-law
    prediction of 8.2.10 needs.

**Sizes and growth.**

- One permutation per memory, `cell_rng("step2-tenfold", category, query_id,
  haystack_id)`. Whole sessions are added in that order.
- Size $m$ is the state when the deduplicated count first reaches $mN_0$, for
  $m\in\{3,10,30,100\}$ **[DECISION 11]**.
- The sizes are nested, and the development $10\times$ memories are the pilot's.
- A memory that cannot reach $100N_0$ stops the run, with no verdict.
- Development: all 1,183 I-a and III memories reach $100\times$, with minimum headroom
  1.45× [READ-d, `data_eng/feasibility_dev.json`]. The 11 development II-a memories were
  not in that check; the development stage builds them, and the gate fails if one cannot
  be built (8.2.9).
- Held-out: at least about 1.7× expected [RSN]. The held-out runner first builds every
  held-out session chain from ids alone, before any text is embedded or scored (8.2.10).

**One draw per memory.**

- Noise is per question: the SD is 0.0126 with 5 draws per question and 0.0128 with 50
  [SIM, `data_eng/sim_pool_calibration.json`].
- Two development $100\times$ memories share a median 0.58 of their items [READ-d].

**Scorers.** All see identical memories (`memory_sha`).

1. `BAAI/bge-small-en-v1.5` @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, as in 8.1.
2. `sentence-transformers/all-MiniLM-L6-v2` @ `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.
   - max_seq_length 256, its published configuration. A deviation from 7.1's 512
     **[DECISION 10]**.
   - No prefixes. Batch 64.
3. `intfloat/e5-base-v2` @ `f52bf8ec8c7124536f0efb74aca902b2995e5bcd`.
   - max_seq_length 512.
   - Prefixes `query: ` and `passage: `. Batch 32.
   - The two revisions and the configured lengths were read from the Hugging Face API on
     2026-12-05 (`docs/research/amendment2/encoder_configs.txt`); the pinned download at
     the development stage verifies them.
   - Common to the dense scorers: `sentence-transformers`, float32, normalised, cosine as
     a float64 dot product.
4. BM25, in the package (numpy/scipy):
   - Item text as in 8.1; the query is the question text.
   - Tokens: NFKC, casefold, `re.findall(r"\w+")`. No stemming. Query terms are the set
     of query tokens.
   - Stop words, exactly these 33: a an and are as at be but by for if in into is it no
     not of on or such that the their then there these they this to was will with.
   - $k_1=1.2$, $b=0.75$. Score
     $\sum_{t\in q}\mathrm{IDF}_t\,\frac{\mathrm{tf}(k_1+1)}{\mathrm{tf}+k_1(1-b+b\,\mathrm{dl}/\overline{\mathrm{dl}})}$.
   - **Frozen statistics [DECISION 6]:** df, $n$ and $\overline{\mathrm{dl}}$ are computed
     once per split from that split's growth pool, at the start of that split's run, and
     used for every memory and size.
   - $\mathrm{IDF}_t=\ln\!\big(1+\frac{n_{\mathrm{ref}}-d_t+0.5}{d_t+0.5}\big)$ with
     $d_t=\mathrm{df}_t\,n_{\mathrm{ref}}/n$ and $n_{\mathrm{ref}}=87{,}631$. The score
     scale therefore does not depend on pool size. On development this is the usual
     formula.
   - BM25 with statistics recomputed per memory is a stress test with no decision.
     Predicted direction: the correction under-corrects (SIMULATED on synthetic text with
     a bound-inversion correction, 8.2.11).
   - Zero scores: items with no query term score 0 and stay. A row with $D_2..D_k$ all
     zero has an undefined $p$ and does not fire. The top-score rule cannot fire at
     $s_{(1)}=0$.

**Ties (all scorers).**

- "Top item is evidence" holds only if an evidence item attains $s_{(1)}$, no
  non-evidence item ties it, and, for BM25, $s_{(1)}>0$.
- `n_top_ties` is recorded.
- The pilot's base-first order is dropped: it would favour the evidence in every exact tie
  at larger sizes.

**Embedding cache.**

- `EncoderSpec` gains `item_prefix`. The key is SHA-256 of model@revision and
  prefix+text.
- The cache name gets `-L{max_seq_length}` when the length is not 512.
- The manifest records cache key counts before and after each run.
- Held-out texts are embedded only in the approved held-out run.

**Committed results.** No text and no vectors.

- Per split: `manifest.json`; `memories.csv.gz` (category, size, query, haystack, items,
  sessions added, pool sessions, `memory_sha`); `rows_<scorer>.csv.gz` (s01..s21
  float64, `top_is_evidence`, `n_top_ties`, `evidence_best_score`, `evidence_best_rank`,
  `top_item_sha`).
- Development only: `calibration_pairs_<scorer>.csv.gz` (s01..s21, items,
  `memory_sha`). *Gate review of 2026-12-06: s01 to s$k$, with $k$ per scorer as in
  8.2.3.*
- Held-out only: `heldout_pairs_<scorer>.csv.gz`.
- Size: about 35 MB for four scorers [RSN]. *Gate review of 2026-12-06: the first
  development run's outputs are 39.1 MB, 35.0 MB of them calibration pairs [READ]; the
  rerun's are about 45–50 MB [RSN]. Both runs stay committed (8.2.9).*

**Compute.**

- About 2–3 h of new embedding on the M4 [RSN from 888.1 s for 87,830 texts, READ].
- Peak RAM under 4 GB [RSN].

#### 8.2.9 Development stage and gate (development data only; after the review)

1. Build every development memory and calibration pair above, for all four scorers.
   MiniLM and e5 embed the 87,631 development texts and 199 questions.
2. Regression check: the new bge-small rows for I-a and III at $N_0$ and $10\times$, and
   I-b at $N_0$, equal the 2,554 pilot rows within $10^{-12}$. Any `top_is_evidence`
   change caused by the new tie rule is listed.
3. Section 3 check, by committed code: count development questions with no `has_answer`
   turn, and confirm that each id ends in `_abs`.
4. Gate, per scorer, $\alpha=0.05$:
   - Two folds by parity of `int(SHA-256(question_id)[:8], 16)`. Fit C on one fold's
     calibration pairs and apply $\hat\tau_{10}$ and $\hat\tau_{100}$ to the other fold's
     I-a 5-pair rows at $10\times$ and $100\times$. Do both directions and pool.
   - Pass if:
     - the pooled FRR is in $[0.020,0.100]$ at both sizes;
     - the guards of 8.2.3 hold;
     - every memory is built.
   - A correct C passes in 0.993–1.000 of simulated runs [SIM, `synth/gate_*.txt`].
   - The development $10\times$ rows were already used in exploratory work (8.2.11). The
     gate is a stop rule, not a selection step.
5. Any gate failure stops the work for review. No estimator, scorer, size or setting
   changes because of it. A change is a further dated amendment, written before held-out
   data are touched.
6. Also before the freeze: the PROOFS.md remark (8.2.2).

**Result of 2026-12-06: the gate is not passed; the work stops for review (step 5).**
Run at `1cf698f` on the development split only; outputs in
`research/abstention/results/amend2_dev/` (`SUMMARY.md`, `readings.json`) [READ].

- Every memory was built: 1,183 memories at five sizes and 39,316 calibration pairs.
- Regression check: 2,554 of 2,554 pilot rows are equal (largest score difference 0, item
  counts equal, no `top_is_evidence` change). Section 3 check: 9 development questions
  have no flagged turn, all ending in `_abs`.
- Pooled cross-fit FRR at $10\times$ and $100\times$, all inside $[0.020,0.100]$:
  bge-small 0.040 and 0.050; MiniLM 0.043 and 0.067; e5 0.045 and 0.042; BM25 0.043 and
  0.062.
- Guards of 8.2.3: e5 and BM25 hold at every use. bge-small and MiniLM fail at one use
  each: $\hat\tau_1$ at $\alpha=0.10$, used only for the F5 prediction at the secondary
  level. One calibration row each has $z_{j,21}$ above it: bge-small question `6b7dfb22`,
  haystack `86f00804` (by 0.0086); MiniLM question `06f04340`, haystack `0bc8ad92` (by
  0.0265). Every guard at every $\hat\tau_m$, and at $\hat\tau_1$ for $\alpha=0.05$,
  holds for all four scorers.
- 8.2.6 stated before the run that the guard could fail at $\hat\tau_1$ for
  $\alpha=0.10$. As step 5 requires, no estimator, scorer, size or setting was changed,
  and nothing was frozen.

**Rerun (gate review of 2026-12-06).** Written before the rerun.

1. The development stage runs once more, on the same development data and embedding
   cache, with the stored depth of 8.2.3 and the top-1 ceiling of 8.2.6, into
   `research/abstention/results/amend2_dev_rerun/`. The manifest's cache key counts
   show whether anything was embedded; nothing should be.
2. Steps 1 to 4 above, as written; in step 1 the embeddings come from the cache.
3. Equality check against the first run, by committed code
   (`research/abstention/experiments/amend2_dev_compare.py`):
   - **must be equal, exactly:** every threshold at $\alpha=0.05$ (C's $\hat\tau_m$ and
     U; the deployed margin; O-dev at every size; bound inversion, P3-shift and
     own-haystack; each gate fold's $\hat\tau_{10}$ and $\hat\tau_{100}$; the matched
     margin and matched gap thresholds of the development readings), and every pooled
     gate rate (rows, fires and FRR at $10\times$ and $100\times$). The reasons: C's
     $\hat\tau_m$, each fold's thresholds and the pooled gate rates keep their values
     because their guards held in the first run (8.2.3, "Why the guarded values cannot
     move"); the other thresholds read nothing beyond rank 21 (U, bound inversion and
     own-haystack read $z_{j,1}$; the deployed margin $z_{j,1}-z_{j,2}$; P3-shift ranks 1
     to 21; O-dev the memory rows; the matched thresholds the memory rows and C's fires).
     If any of them differs, the work stops and the difference is reported;
   - **compared and reported:** everything else the two runs share (both readings, the
     memory list, the memory rows, and ranks 1 to 21 of the calibration pairs), and what
     the rerun adds. Expected to differ: the guard readings (with the renamed count
     `rows_last_stored_above_t` and the stored depth), the gate verdicts that follow from
     them (`guards_ok` and `passed` per scorer, and `gate_passed`), and the F5 predictions
     at $\hat\tau_1$ for $\alpha=0.10$ of bge-small and MiniLM. Expected additions: the
     stored depth (8.2.3) and the top-1 ceiling (8.2.6). Any other difference or
     addition is reported and also stops the work. This second stop goes beyond the
     author's decision (8.2.14).
   - **precision, 2026-12-06, written after code review and before the rerun:** the
     must-equal values include the gate's record of the full fit at $\alpha=0.05$ (the
     same $\hat\tau_m$ as C's), 200 values in all. The F5 predictions at $\alpha=0.10$ of
     bge-small and MiniLM may differ only upward, since a deeper store can only raise
     $\widehat{\mathrm{FRR}}$ (8.2.3); a fall, or a prediction missing or new, stops the
     work. In the guard readings only the first guard's count (renamed) and the `ok`
     flags may differ, and `stored_depth` is added; each use's $t$ and $m$, the second
     guard's count `rows_d_not_below_other_items` and the list of uses must be equal, and
     the renamed count must be 0 at every use, since every use is at or above
     $t_{\mathrm{low}}$. Anything else stops the work.
4. The gate rule of step 4 above is applied to the rerun as written. The work goes on to
   the freeze only if the gate is passed and the equality check passes.
5. The first run and its outputs stay committed, unchanged, and the paper reports them
   next to the rerun (8.2.13).

**Result of the rerun, 2026-12-06: the gate is passed and the equality check passes.**
Run at `e2f0296` on the development split only; outputs in
`research/abstention/results/amend2_dev_rerun/` (`SUMMARY.md`, `readings.json`,
`COMPARE.md`, `compare.json`) [READ].

- Nothing was embedded: each dense scorer's cache held 87,830 keys before and after.
- Stored depth (8.2.3), equal to the values measured before the rerun: $t_{\mathrm{low}}$
  0.676170 / 0.456567 / 0.814171 / 18.725196 and $k$ 28 / 28 / 25 / 25 (bge-small / MiniLM
  / e5 / BM25); 9 / 13 / 3 / 2 pairs need more than 21 scores.
- Guards of 8.2.3: every use holds for all four scorers, in both fold fits and in the full
  fit. The first guard's count is 0 at every use.
- Gate: passed for all four scorers. Pooled cross-fit FRR at $10\times$ and $100\times$,
  unchanged: bge-small 0.040 (40 of 995) and 0.050 (50 of 995); MiniLM 0.043 and 0.067;
  e5 0.045 and 0.042; BM25 0.043 and 0.062.
- Equality check (step 3): all 200 must-equal values are equal, and so are the memory
  list, every memory row and ranks 1 to 21 of every calibration pair (9 files). There is
  no other difference. Expected differences: the guard readings and the verdicts that
  follow from them, and three F5 predictions at $\alpha=0.10$, each a rise: bge-small at
  $3\times$ by $3.3\times10^{-7}$ and at $10\times$ by $2.7\times10^{-14}$, MiniLM at $3\times$
  by $3.7\times10^{-12}$. The other F5 predictions are unchanged. Added: the stored depth
  and the top-1 ceiling.
- Each rise is exactly what the deeper store gives [READ-d]. On the rerun pairs cut to 21
  scores, the estimator reproduces all 16 F5 predictions at $\alpha=0.10$ of the first run
  bit for bit. The formula of 8.2.3 written out in exact rational arithmetic matches both
  runs to within $1.4\times10^{-16}$ and gives the same rises
  (`docs/research/amendment2/review2/rerun_f5_check.py` and `.log`). So the first run's
  guard failure moved no number by more than $3.3\times10^{-7}$.
- Top-1 rate with no abstention on Category III (8.2.6, descriptive; 188 memories per
  size), at $N_0$, $3\times$, $10\times$, $30\times$, $100\times$: bge-small 0.489, 0.452, 0.410,
  0.330, 0.218; MiniLM 0.420, 0.372, 0.309, 0.245, 0.191; e5 0.484, 0.452, 0.415, 0.330,
  0.239; BM25 0.521, 0.489, 0.457, 0.394, 0.351.
- The first run's outputs stay committed, unchanged, in
  `research/abstention/results/amend2_dev/` (step 5).
- Next is the freeze (8.2.10). The held-out runner is built and committed first. Nothing
  is frozen and no held-out data is read before the author's review.

#### 8.2.10 Freeze, and the single held-out run

**Freeze.**

- The freeze commit holds `research/abstention/config/amendment2_frozen.json` and the
  held-out runner with its tests.
- The JSON contains:
  - scorer specs and revisions, and the stop-list hash;
  - every $\hat\tau_m$, the deployed margin thresholds and the O-dev thresholds;
  - the freeze-time predictions and the band limits;
  - the seeds and $B$;
  - *gate review of 2026-12-06:* per scorer, $t_{\mathrm{low}}$ and the stored depth $k$
    (8.2.3).
- Only numbers produced by the fixed procedures may be set on development data, plus
  logged bug fixes.
- **Second review point [DECISION 12]:** the author reviews the gate results and this file
  before the run.

**Runner guards.**

- No tracked changes (`git status --porcelain --untracked-files=no`).
- The amendment and freeze commits are ancestors of HEAD.
- The config hash matches.
- The held-out ids are the complement of the development list, asserted to be 301.
- *Gate review of 2026-12-06:* from the frozen development calibration pairs (file hashes
  in the freeze) and the development side of the procedure draws of 8.2.7, drawn with the
  scorer keys recorded in the freeze (`bge-small`, `minilm`, `e5-base`, `bm25`), the
  smallest $\hat\tau_1$ at $\alpha=0.10$ over the full fit, the two folds and the 2,000
  resamples equals the frozen $t_{\mathrm{low}}$ exactly, and every calibration row's last
  stored score is at or below it. Otherwise the run stops. In the run, the 8.2.3 guards
  are also recorded at every refitted threshold.
- *Freeze review of 2026-12-06 (8.2.15):* each scorer's development rows match their hash,
  and the frozen numbers and the gate's cross-fit values equal their recomputation from
  the hashed development files exactly; otherwise the run stops.
- Held-out data are read only after these checks.

**Running it.**

- First, before any text is embedded or scored:
  - build every held-out memory's session chain from ids alone;
  - count the held-out questions with no flagged `has_answer` turn, and check that each
    id ends in `_abs` (Section 3);
  - record both in the manifest. If a memory cannot reach $100N_0$, the run stops here,
    before any score exists. A dated amendment may then change the sizes or the pool; this
    is not a read of held-out scores.
- Then one pass: all scorers, categories, sizes and held-out pairs. Verdicts are computed
  by code.
- A crash may be resumed from deterministic caches, with unchanged code.
  *Freeze review of 2026-12-06 (8.2.15):* and with the same device, library versions and
  embedding cache, recorded per scorer.
- If a bug is found after held-out outputs exist:
  - the original outputs are kept and reported;
  - a corrected rerun is labelled "post hoc, not pre-registered";
  - if the bug invalidates the run, the result is "not obtained (protocol deviation)".
- No question, haystack or row is excluded after the freeze. A memory that cannot be built
  stops the run.
- LoCoMo (Step 8) cannot overturn the verdict.

**Discussion only.**

- Each frozen threshold's held-out $N_0$ rate, measured on all eligible held-out pairs.
- The growth-law prediction recomputed on those pairs.
- The hub diagnostic.

**Steps 3–7 after the run.** These are computed from the committed rows:

- F4, as amended (Section 8).
- F5, with its band made concrete for Proposition 3 **[DECISION 8]**:
  - the prediction for U is the freeze-time $\widehat{\mathrm{FRR}}(\hat\tau_1;m)$ of
    8.2.3, the independent-growth form of the 8.2.2 law;
  - the band is the 95% two-sample bootstrap interval of observed minus predicted;
  - the law fails at a size if that interval excludes 0;
  - F5 holds if it fails at more than one of $3\times$, $10\times$, $30\times$ and
    $100\times$;
  - the own-haystack form $1-\mathbb E[a^m]$ is reported beside it;
  - *review of 2026-12-06:* Claim A uses this reading, so the held-out runner computes it
    for every scorer: with the labels of 8.2.6 for bge-small, MiniLM and e5, and with no
    label for BM25, a scope statement (8.2.6). Its two-sample resamples are those of the
    procedure interval of 8.2.7 (2,000, seed `cell_rng("amend2-procedure", scorer)`),
    as in the simulation of 8.2.6: $\hat\tau_1$ is refitted in each resample, and observed
    and predicted are both taken at the refitted $\hat\tau_1^*$. With $\hat\tau_1$ frozen
    instead, the simulated Claim A met rate falls by 0.010, 0.0075 and 0.0225 in worlds A,
    B and S (`review1/claimA_oc/verify/f5_reading_*.log`).
- F6, as written.
- Ablations of 7.8 that need anything the run does not store run on development only
  (Section 7.8).

#### 8.2.11 Development data examined before this amendment

All of it used committed development rows (`research/abstention/results/step2/rows.csv.gz`)
or the development corpus (ids, texts and flags; no embedding). Nothing held-out was
scored. Paths are under `docs/research/amendment2/`.

| Script | What it computed | What it informed |
|---|---|---|
| `a1_describe.py`, `a3_calibrate.py`, `a4_calibrate_het.py`, `critic_data/het_check.py` | spread and tail shape of I-a $N_0$ rows: $D_1$ is on average 0.58 of the mean of $D_2..D_{20}$; between- and within-question SDs | simulated worlds |
| `dev_structure.py`, `statcritic/crossed_vc.py` | ICC of $s_{(1)}$ (0.563 at $N_0$, 0.717 at $10\times$); variance components; design effects | tolerance simulations |
| `dev_informal.py`, `dev_plain_power.py` | bound inversion fitted on the 995 pilot rows and applied to the $10\times$ rows (FRR 0.035); answer rates; power | endpoint disclosure; estimator choice |
| `theorist/pilot_drift.py`, `theorist/pilot_plugin.py`, `theorist/pilot_answer_preview.py`, `synth/pilot_drift_ci.py` | drift of matched top-score thresholds from $N_0$ to $10\times$; per-row tail plug-ins; III rates at fixed thresholds; the drift interval of 8.2.13 | estimator; disclosure |
| `a7_pilotcheck.py` | the pilot drift interval again, duplicating `synth/pilot_drift_ci.py` (no log kept) | 8.2.13 |
| `simcore.py`, `simcore2.py`, `a5_sim.py`, `a6_sim.py` | development item counts only, as inputs to simulated worlds | simulated worlds |
| `section3_dev_count.py` | development questions with no flagged `has_answer` turn (flags only) | Section 3 |
| `data_eng/feasibility_dev.py`, `data_eng/evidence_leak_check.py`, `data_eng/rows_dependence.py` | $100\times$ session chains for all 1,183 development memories (ids only, no scores); pair counts; overlap; near-exact copies of evidence left in the growth pool (0 of 199 questions) | sizes; pools |

Numbers that bear on the outcome (bge-small, development, $10\times$, $\alpha=0.05$)
[READ-d, `dev_informal.log`, `dev_plain_power.log`]:

- Top-score threshold recalibrated with labels on the $10\times$ rows (oracle, in-sample),
  FRR 0.049: strict 0.138, plain 0.282.
- Deployed margin at FRR 0.049: strict 0.138, plain 0.207.
- Deployed gap test at FRR 0.012: strict 0.032, plain 0.059.
- Bound inversion with at most $\lfloor\alpha_{10}\cdot995\rfloor=5$ of the 995 $N_0$
  rows above ($\tau_{10}=0.7770$), FRR 0.035 at $10\times$: strict 0.117 against 0.106
  (margin matched to its fires) and 0.074 (matched gap); plain 0.255 against 0.165 and
  0.117. The logs call this threshold "C"; it is not the C of 8.2.3.
- Plug-in power at 282 held-out questions, one comparison each, taking the development
  differences above as the truth (bound inversion, not C; $10\times$ only; bge-small)
  [RSN from READ-d]: strict vs margin 0.06; strict vs gap 0.34; plain vs margin 0.72;
  plain vs gap 0.83. The power of C's component, a conjunction of four comparisons per
  scorer over four scorers, was not computed; it is no higher than that of its weakest
  single comparison. *Review of 2026-12-06: Claim B is now decided on bge-small alone, a
  conjunction of its four comparisons. Its power was still not computed; 8.2.5 gives the
  predicted rates instead.*
- Category III strict rate at top-score thresholds 0.83 and 0.85: 0.037 and 0.027
  [READ-d, `theorist/pilot_answer_preview.log`]. The two bracket the bound-inversion
  $100\times$ threshold on the 995 $N_0$ rows, which allows no row above and so is their
  maximum, 0.8398 [READ-d, `a1_describe.log`].
- The same correction with an interpolated quantile, $\tau_{10}=0.7758$ (6 of 995 $N_0$
  fires, one more than the rule above allows): $10\times$ FRR 0.0402 [READ-d,
  `theorist/pilot_plugin.log`].
- Per-row exponential tail plug-ins predict an $N_0$ rate of 0.111 where 0.050 is
  observed, so per-row tail extrapolation is not used [READ-d,
  `theorist/pilot_plugin.log`].

Simulated BM25 stress test [SIM, `theorist/sim_bm25_*.log`, synthetic Zipf text]:
- 100,000 calibration pairs with $N_0=200$ documents, 10,000 evaluation pairs; the
  correction here is bound inversion ($\alpha_m$ above), not C.
- Statistics frozen: corrected FRR 0.047 at $10\times$ and 0.037 at $100\times$;
  uncorrected 0.393 and 0.980.
- Statistics recomputed per memory: corrected 0.180 and 0.413; uncorrected 0.552 at
  $10\times$, above its homogeneous value 0.396.
- The design notes quoted 0.17 and 0.37 from an earlier run whose seed was not recorded.
  The values above are from the committed logs (seeds 1 and 2).

Stated before the run: the strict answer-rate component is expected not to be met.

#### 8.2.12 Shape-corrected variant: exploratory check (development only, run once)

**Status.**

- Exploratory. Run once on the committed pilot rows; no new data.
- It uses I-a labels for its shape and threshold, so it is not label-free (Section 10,
  risk 3).
- This definition is committed before the run. Code:
  `research/abstention/shape.py` and
  `research/abstention/experiments/step2_shape.py`. The runner records the last commits
  of this text and of that code, the Python, NumPy and SciPy versions, and the SHA-256 of
  the input rows. It refuses to run if any of those files, the helpers it calls
  (`step2_analysis.py`, `common.py`, `step2_pilot.py`, `stats.py`) or the input rows
  have uncommitted changes, or if results already exist.

**V1. Ratios.** $k=20$, $t=s_{(21)}$, $d=s_{(2)}-s_{(21)}$.

- If $d\le0$, the statistic is undefined: the memory never fires and is left out of the
  pooling.
- $\delta_i=(s_{(2)}-s_{(i)})/d$ for $i=2..20$; $w_i=1-\delta_i$ for $i=3..20$.

**V2. Tail model.**

- Given $t$, the 20 scores above it are independent with survival
  $\big((y^*-y)/(y^*-t)\big)^\gamma$ on $(t,y^*)$.
- Rank 1 is censored at $s_{(2)}$, because it may be the related item.
- Then $-\log(y^*-s)$ has an exponential tail, which is where Proposition 1 is exact.
- $\gamma$ is shared by all memories; $y^*$ is per memory.

**V3. Pooled exponent.**

- $\hat\gamma=\arg\max_{\gamma\in\Gamma}\sum_r\log f_r(\gamma)$ over the 995 development
  I-a rows at $N_0$, with $\Gamma=\{10^{j/40}:j=0..160\}\cup\{\infty\}$. On ties, the
  first maximiser.
- $\log f_r(\gamma)=\log20!+19\log\gamma+\log\int_0^1u^{18}(1-u)^{2\gamma-1}\prod_{i=3}^{20}(1-u\,w_{r,i})^{\gamma-1}\,du$.
  This is the likelihood of the ratios $w$ with the endpoint integrated out, so it has no
  per-row unknowns.
- $\log f_r(\infty)=\log20!+\log18!-19\log(2+\sum_iw_{r,i})$, the exponential tail.
- The integral uses $u=x/(1+x)$ and an equal-weight sum over 701 equally spaced points of
  $\log x\in[-25,10]$ (700 steps of 0.05). It differs from the trapezoid rule only in the
  two endpoint terms, which are negligible [RSN].
- A joint maximum likelihood with a free endpoint per row is not used. In simulation it
  underestimated $\gamma$ (5 became 2.8) and left no finite 0.05 threshold in most runs
  of six of eight synthetic families [SIM, `sim_compare_all.log`].

**V4. Endpoint per memory.**

- With $\hat\gamma$ fixed, $\hat v$ maximises
  $\ell(v)=(\hat\gamma-1)\sum_{i=2}^{20}\log(v+\delta_i)+\hat\gamma\log v-20\hat\gamma\log(1+v)$,
  the likelihood of ranks 2..21 in units of $d$.
- Search: a grid of 221 points over $\log v\in[-10,12]$, then 40 golden-section steps
  around the best grid point.
- $\hat y^*=s_{(2)}+\hat v\,d$, and $\hat y^*=\infty$ if $\hat\gamma=\infty$.

**V5. Statistic.**

- $z_i=-\log(\hat y^*-s_{(i)})$ for $i=1..21$, and
  $R^{SC}=D_1\big/\frac1{19}\sum_{i=2}^{20}D_i$, with $D_i=i(z_i-z_{i+1})$.
- If $s_{(1)}\ge\hat y^*$, $R^{SC}=+\infty$.
- If the denominator is not positive, $R^{SC}$ is undefined and never fires.
- If $\hat\gamma=\infty$, $R^{SC}=R_k$.

**V6. Threshold.**

- Split-conformal at $\alpha=0.05$ on the same 995 rows, in-sample as in F3: $\hat t$ is
  the smallest observed value with at most $\lfloor0.05\times996\rfloor-1=48$ rows
  strictly above it; undefined values count as $-\infty$. Fire if $R^{SC}>\hat t$.
- If no finite value does this (49 or more rows beyond the endpoint, or 48 or fewer
  defined rows), the variant is *not calibratable*: it becomes an ablation and
  $\hat\rho$ is not computed.

**V7. $\hat\rho$, as in F3.**

- $c$ = the variant's fires on development I-a at $N_0$.
- Margin threshold: the rule of 8.1, matched to at most $c$ fires on the same rows.
- $\hat\rho$ = variant fires / margin fires on the 188 development Category III memories
  at $N_0$.
- Decided from the counts: the variant moves to the ablations (7.8) if
  (variant fires)/(margin fires) $<4/5$ as an exact fraction. If the margin fires on no
  Category III memory, $\hat\rho$ is undefined and, as in 8.1, this does not count as
  below 0.80.
- Interval: the pilot's 2,000 draws (`cell_rng("step2-bootstrap")`, sorted ids), refitting
  $\hat\gamma$, $\hat t$ and the margin threshold in each. The decision uses the point
  estimate. As in F3, if the interval contains 0.80 the report says the decision is not
  statistically clear.
- A resample with no finite threshold, or in which the margin fires on no Category III
  memory, is left out of the interval; the two counts are reported separately.

**V8. Beside $\hat\rho$, with no decision attached.**

- $\hat\gamma$ with its bootstrap quartiles (observed grid values; $\gamma=\infty$ is
  written `Infinity` in the JSON), and twice the log-likelihood gain over
  $\gamma=\infty$.
- Strict rates.
- The count of memories beyond the endpoint, in I-a at $N_0$ and $10\times$ and in III at
  $N_0$.
- FRR at $10\times$ with $\hat\gamma$, $\hat t$ and the margin threshold carried over.
- The plain $R_k$ under the same conformal threshold rule.
- All of these are reported even if the variant is not calibratable, except the strict
  rates and the $10\times$ FRR, which need a finite threshold.

**Outcomes.**

- $\hat\rho<0.80$, or not calibratable: the variant moves to 7.8 as an ablation.
- $\hat\rho\ge0.80$: an exploratory secondary method, never co-primary. On held-out it is
  reported from the committed rows, with $\hat\gamma$ and $\hat t$ frozen and no decision
  attached.
- Either way it is not part of the verdict of 8.2.6.

**Result (2026-12-06, EXPLORATORY)** [READ-d, `research/abstention/results/step2_shape/`].
One run, definition at `4660a28`, code at `b4220b4`, clean tree.

- $\hat\gamma=6.68$ (bootstrap quartiles 6.31–7.08). Twice the log-likelihood gain over
  $\gamma=\infty$ is 178.4, so the development null tails are bounded, not exponential.
- I-a at $N_0$: 48 of 995 fire; the margin matched to 48 fires on 44 of 188 Category III
  memories, the variant on 16.
- $\hat\rho=16/44=0.364$, 95% interval [0.220, 0.550]; no resample was left out. The
  decision is statistically clear.
- Beside it: the plain $R_k$ under the same conformal rule fires on 15 ($\rho=0.341$).
  Strict rates: variant 0.074, margin 0.181. Carried to $10\times$: variant FRR 0.065,
  margin 0.047.
- Outcome: $\hat\rho<0.80$, so the variant moves to 7.8 as an ablation. Correcting the
  tail shape barely changes the gap test's power (16 against 15 fires).

**Runs.** One run. A rerun is allowed only to fix a code error, and then both outputs are
reported.

**Expectation, stated before the run** [RSN from READ]:

- The margin at FRR 0.049 (49 of 995 I-a rows) fires on 44 of 188 III memories, so
  $\hat\rho\ge0.80$ needs about 36 variant fires. The run matches the margin to the
  variant's own I-a fires, at most 48, so the margin can fire on fewer than 44 and the bar
  can sit a little below 36.
- The plain test at $p\le0.20$ (FRR 0.068) fired on 19.
- In simulation the transform changed fire counts by about 5% [SIM, `sim_power.log`].
- An ablation is the likely result.

#### 8.2.13 Reporting duties (for `PAPER.md`)

**The Step 1 checkpoint failed, and the paper says so** [READ,
`research/abstention/results/step1/SUMMARY.md` and `diagnostics/SUMMARY.md`]:

- The full Step 1 run had 880 cells, at commit `2ce0b37`.
- Checkpoint 1 had 12 cells: $N\in\{10^2,10^3,10^4,10^5\}$ by $k\in\{10,20,50\}$, $10^5$
  trials each. That makes 48 rate comparisons and 12 KS tests.
- Criterion: every $|z|\le3$ and every KS $p\ge0.01$.
- Result FAIL: 3 of the 48 comparisons exceeded $|z|=3$, all at $N=10^4$ and
  $\alpha=0.05$: $z=-3.74$, $-3.15$, $-3.35$ for $k=10$, 20, 50. The three $k$ share one
  set of draws.
- About 0.13 failures were expected by chance. All 12 KS tests passed (smallest $p$
  0.142).
- Beyond the checkpoint: 168 comparisons over 42 cells, none above $|z|=3$ (0.5
  expected).
- The replication's rule was committed at `f7ceecb`, after the failure; its results are
  at `c480fd3`.
  - It used fresh seeds and three samplers: ziggurat ($10^6$ trials), inverse CDF
    ($3\times10^5$) and exact order statistics ($10^6$).
  - 36 comparisons, largest $|z|$ 1.43, verdict "chance".
  - It is a post hoc diagnostic, not a pass. The checkpoint stays FAIL.
- The capacity criterion also failed on exponential nulls: 1 of 27 comparisons, $z=+3.09$
  ($n=10^6$, $k=10$, $\lambda=0.2$). Its replication gave $z=+1.28$, with the same
  status.

**The pilot's drift observation is exploratory.**

- The pilot's top-score threshold was matched to FRR 0.009 at $N_0$: $\tau=0.7561$, 9 of
  995 rows, in 9 questions [READ, READ-d].
- At $10\times$ it fired on 0.0905: 90 rows in 47 questions, 95% cluster-bootstrap
  interval [0.064, 0.119] [READ-d, `synth/pilot_drift_ci.log`].
- The homogeneous value is $1-(1-9/995)^{10}=0.087$ (0.086 with the rounded 0.009, as the
  author quoted it), so the observed rate is 1.041 times it [READ-d,
  `theorist/pilot_drift.log`].
- 8.1 listed the reading as a side reading with no decision attached. Comparing it with
  Proposition 3, and choosing this line because of it, were not planned.
- It is not counted for or against Proposition 3.
- Candidate explanations, reported as hypotheses only:
  - growth from the pool mixture (8.2.2);
  - a threshold set in-sample at an order statistic with 9 events, whose fair homogeneous
    expectation is about 0.095 [RSN];
  - chance.
- At other $N_0$ levels (0.005 and 0.02 to 0.20) the same rows reach 0.67–0.71 of the
  homogeneous value [READ-d, `theorist/pilot_drift.log`].

**Also reported:** the gate results; $\hat\rho$ of the shape variant; the development
readings of 8.2.11; every deviation from this amendment.

*Review of 2026-12-06.* Claims A and B are reported separately, each under its own label,
never combined into one. Also: each replication by scorer and claim; BM25's numbers as a
scope statement; the predictions of 8.2.5 beside the held-out readings; the sentence of
8.2.5 only as stated there.

*Gate review of 2026-12-06.* The first development run, which failed the gate
(`research/abstention/results/amend2_dev/`, commit `122ab8a`), stays committed with its
outputs. The paper reports it next to the rerun: the threshold at which the guard failed,
by how much, what changed (the stored depth, the only change to values the two runs share;
the top-1 ceiling is added), and the equality check of 8.2.9. Also reported: the top-1
ceiling of 8.2.6, next to the strict answer rates.

- *Freeze review of 2026-12-06 (8.2.15):* a "Known issues" list names the
  `amend2_dev._memory_rows` flag parsing (`bool("False")` is true) and states that no
  committed number goes through it.

#### 8.2.14 Choices for the author's review

The amendment is committed with the defaults below. Each is confirmed or changed at
review, before the development stage starts.

1. *Estimator.* Default: C (8.2.3), which needs a library of labelled $N_0$ memories.
   Alternative: bound inversion, with the claim reworded to "at or below $\alpha$"; its
   simulated population FRR at $100\times$ is 0.032–0.041.
2. *Answer-rate endpoint.* Default: the strict rate at matched FRR. Alternative: the
   plain rate, the proposal's own definition (Section 7.6) and the F3 precedent. Both
   were seen on development (8.2.11): for bound inversion at $10\times$, one comparison,
   plug-in power against the margin is 0.06 for strict and 0.72 for plain. C's
   conjunction was not evaluated and has lower power. Whichever is chosen was informed by
   these numbers, and the paper says so.
3. *Answer-rate sizes.* Default: $10\times$ and $100\times$, as the claim says.
   Alternative: $10\times$ decisive and $100\times$ descriptive.
4. *FRR band.* Default: $[0.025,0.075]$ at both sizes, keeping "at $\alpha$".
   Alternatives: $[0.025,0.080]$ (C met in 0.775–0.925 of simulated runs, a 0.09-biased
   method in 0.21–0.34); or a one-sided "at or below $\alpha$", which rewords the claim.
5. *Confirmation set.* Default: all four scorers must meet both components, following
   "at least two more encoders and BM25". Alternatives: the three dense encoders decide
   and BM25 is reported separately; or bge-small decides and the others are scope
   statements.
6. *BM25.* Default: statistics frozen per split. Alternative: recomputed per memory, as
   deployed; its correction is predicted to fail.
7. *F4.* Default: the interval rule below row F4. Alternative: the literal point rule
   (point FRR above $\alpha$ in any cell), which an exactly valid test would trigger in
   about half of all cells [SIM, `statcritic/sim_f4.log`].
8. *F5.* Default: tested against the protocol's growth law (8.2.10), with the stated
   own-haystack form beside it. Alternative: test the own-haystack form, which is expected
   to under-predict under this protocol.
9. *Held-out growth pool.* Default: the split's own pool, as on development. Alternative:
   7.3's 19,195-session pool, which the development gate cannot reproduce.
10. *MiniLM length.* Default: 256 tokens. Alternative: 512, as 7.1 says, which uses
    positions the model was not fine-tuned on. About 35% of development texts exceed
    about 256 tokens [READ-d, approximate].
11. *Nested $3\times$ and $30\times$.* Default: included, reported only. They cannot be
    added later without a second held-out read.
12. *Second review at the freeze.* Default: yes (8.2.10).

**Review of 2026-12-06.** The author's decisions, recorded before the development stage:

- Confirmed as defaults: 1 (C), 2 (strict), 3, 4, 6 (frozen), 7, 8, 9, 10, 11 and 12.
- Changed, 5 (verbatim): "bge-small decides. MiniLM and e5 are replications, each
  reported as replicated or not replicated by the same rules. BM25 is a scope statement
  with no decision."
- Structural change (verbatim): "split the verdict of 8.2.6 into two, each reported
  separately and never combined into one label. Claim A, calibration: the FRR component
  for C, plus the F5 reading for U. Claim B, power: the answer-rate component. Keep every
  rule, band and test as written. Recompute the operating characteristics for Claim A
  under the new confirmation set and state them." Recorded in 8.2.1 and 8.2.6.
- Added to 8.2.5 before any new data: the predicted strict and plain answer rates of C,
  the matched margin and the matched gap test at $10\times$ and $100\times$, and the
  author's sentence for the case where Claim A holds and Claim B fails.
- Kept: the sentence of 8.2.11 that the strict component is expected not to be met.

How the review is read, stated here so that nothing is decided after the data:

- Claim A is met only when both of its parts hold: C's FRR component is met, and F5 does
  not hold for U. Each part is also reported alone.
- A replication is read per claim: a scorer can replicate Claim A and not Claim B.
- F5 for U is computed by the held-out runner (8.2.10).
- The Holm family of 8.2.7 stays at 16 comparisons.
- The sentence of 8.2.5 is tied to named readings, listed there.
- The 8.2.3 guard is expected to hold at $\hat\tau_1$ for $\alpha=0.05$ on the
  development pairs (8.2.6). It is not changed here; a failure stops the work for review
  (8.2.9).
- In the F5 bootstrap, $\hat\tau_1$ is refitted in each resample (8.2.10).

**Gate review of 2026-12-06.** After the first development run failed the gate (8.2.9,
Result), the author decided:

- Verbatim: "Option 2. Write it as a dated amendment before the freeze: Store enough
  scores per calibration pair that the counts the 8.2.3 guard protects are exact, at
  every threshold where the estimate is used. State how many are stored and why that is
  enough. The estimator, the guard's wording, the gate rule and every band stay as
  written. Rerun the gate. Every threshold at alpha = 0.05 and every pooled gate rate
  must equal this run's values, since their guards already held. Report the comparison,
  and stop if any of them differs. Keep this failed gate run and its outputs committed,
  and report it in the paper next to the rerun."
- Confirmed, verbatim: "I confirm the four readings in 8.2.14: Claim A needs C's FRR
  component met and F5 not holding; replications are judged claim by claim; F5 refits
  the uncorrected threshold in each resample; the Holm family stays at 16."
- Added, verbatim: "One addition, descriptive only and fixed before the held-out run:
  at every size and for every scorer, report the top-1 rate on Category III with no
  abstention (how often the evidence is ranked first), next to the strict answer rates,
  so the cost of the guarantee can be read against that ceiling."
- Then: build the held-out runner and stop at the freeze for the author's review.

Recorded in 8.2.3 (stored depth), 8.2.6 (top-1 ceiling), 8.2.7 (order of the procedure
draws), 8.2.8 (calibration pair files, held-out pair counts), 8.2.9 (rerun and equality
check), 8.2.10 (freeze contents, runner guard) and 8.2.13 (reporting); the label
[RESCORE-d] is added to the list in 8.2. How it is read, stated before the rerun:

- The guard keeps its wording, and its $z_{j,21}$ names the last stored score, now
  $z_{j,k}$. Read as the 21st score of the pair, the guard's outcome is a property of the
  data, and no amount of storage could change it.
- "Every threshold where the estimate is used" includes the development side of the
  procedure and F5 resamples. That is why 8.2.7 now fixes their draws from development
  data alone.
- Held-out pairs need no stored depth: per held-out pair, 8.2.8 stores the count of items
  above each frozen $\hat\tau_m$, $\hat\tau_1$ included and at both $\alpha$, counted on
  every item, and `items`. So the growth-law prediction recomputed on those pairs (8.2.10)
  uses exact counts. 8.2.8 now says so.
- Added, not in the decision: the rerun also stops on any difference or addition outside
  the values that must be equal and the expected differences and additions of 8.2.9
  (Rerun, step 3), with the precision written there before the rerun (F5 at 0.10 only
  upward; guard uses fixed; the renamed count 0). This is stricter than "stop if any of
  them differs". The author confirms or drops it at the freeze review.
- Added, not in the decision: the held-out runner checks $t_{\mathrm{low}}$ and the stored
  depth before reading held-out data (8.2.10, Runner guards).

#### 8.2.15 Freeze review of 2026-12-06

*Amendment of 2026-12-06, recording the author's decisions at the freeze review, after the
held-out runner was built (`aea5e6e`) and before the freeze. No held-out data were read.*

The author's decisions, verbatim:

1. "BM25 F4: confirmed, numbers with no label."
2. "Hub ties: break by lowest top_item_sha for the 0.10 trigger; also report the combined
   share of tied items. Do not drop all tied rows."
3. "O-ho at alpha = 0.10: keep, labelled as a secondary addition to the proposal."
4. "Recompute the frozen numbers from the development files before the dataset is opened;
   stop if any differs."
5. "Resume: record device, library versions and embedding cache state per scorer; refuse a
   resume when they differ."
6. "Corrected rerun: as built."
7. "Design additions accepted, on one condition: under U13 the 301-question assertion and
   'a memory cannot reach 100x' remain hard stops."
8. "Leave the dataset-split test excluded and mark it with a comment saying why. Leave the
   bool("False") bug alone until after the held-out run, and list it in the paper's known
   issues."
9. "Before the freeze, run the full held-out analysis path on the development rows as a
   timing dry run: all four scorers, 10,000 resamples, real sizes. Report wall-clock time
   and peak memory. Do not start the held-out run if it would not fit in memory."

How each is carried out:

1. BM25 (scope) keeps F4's cells, point FRRs and slope, without "holds"; `SUMMARY.md` prints
   "no label" (8.2.6, 8.2.14: "BM25 is a scope statement with no decision").
2. Hub diagnostic (8.2.7): the most frequent top item among C's 100x I-a false fires at
   $\alpha=0.05$, ties broken by the lowest `top_item_sha`; its share is the trigger
   ($>0.10$). The combined share of every tied item is reported beside it. The readings
   without hub rows drop only that item's false fires.
3. O-ho at $\alpha=0.10$ is refitted with $\lfloor 0.10 \times \text{weighted I-a
   rows}\rfloor$, as at 0.05, and `readings.json` labels it a secondary addition to the
   proposal. It enters no label.
4. Runner guards (8.2.10), before the dataset file is opened: each scorer's development
   rows must match their hash in the freeze, and the frozen numbers (C, U, deployed
   margin, O-dev, side rules, F5 predictions) and the gate's cross-fit values must equal
   their recomputation from the hashed calibration pairs and rows, exactly. Any
   difference stops the run.
5. The run's state records the device, the library versions and the resolved embedding
   cache path, and each scorer records them with its cache key counts. A resume is
   refused when the device, libraries or cache path differ, or when a finished dense
   scorer's cache no longer holds the key count its pass ended with.
6. Unchanged: once held-out outputs exist, the builder refuses any rebuild.
7. U13 touches neither stop. The 301-question check is guard 4 (the held-out ids are the
   complement of the development list, asserted to be 301), and a memory that cannot
   reach $100N_0$ stops the run in the first step (8.2.10). U13 only records the other
   counts beside their expected values. The equality check's second stop (8.2.9, Rerun
   step 3) is kept.
8. `test_pinned_dataset_gives_the_committed_development_split` is skipped, with a comment:
   it parses the whole LongMemEval-S file, held-out entries included. The bug in
   `amend2_dev._memory_rows` (`bool("False")` is true; no committed number goes through
   that path, and the new code parses the flag strictly) stays until after the held-out
   run; `PAPER.md` lists it under known issues (8.2.13).
9. Timing dry run [READ-d], 2026-12-06, on this machine (16 GiB RAM, CPU only), with the
   runner's code from the depth guard to `readings.json`: all four scorers; 10,000
   bootstrap and 2,000 procedure resamples; 301 clusters (the 199 development questions
   and renamed copies of 102 of them); 301 x 300 pair rows built from the calibration
   pairs. The numbers it produces are not readings. Wall clock 1,619 s:
   - the depth guard and the frozen-number recheck, 29 s;
   - the development side of the procedure draws, 1,445 s;
   - the analysis of the four scorers, 137 s.
   Peak resident memory 554 MiB; peak memory footprint 782 MiB. It fits in memory.
   Not covered: the scoring pass (embedding and scoring the held-out memories), which the
   development stage ran at the same sizes for 199 questions.
   Script and log: `docs/research/amendment2/freeze_review/`.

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

*Amendment 2 (2026-12-06).* After Step 2 the order is: review of Section 8.2; its
development stage and gate (8.2.9); a second review at the freeze; the single held-out run
(8.2.10). Steps 3–7 then read the rows that run commits, with no further held-out read.
Step 3's "10 seeds" is replaced by one draw per memory (Section 7.7).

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
