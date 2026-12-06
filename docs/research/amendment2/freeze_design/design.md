# Design: Amendment 2 freeze builder and held-out runner

Design only. Nothing here was written into the repository, no held-out question was read,
no dataset loader was imported or called, no experiment `main()` was run, and no encoder
was loaded. Every source read was code, the PROPOSAL, committed development outputs
(`research/abstention/results/amend2_dev/readings.json`, `manifest.json`, `versions.json`)
and design scratch under `docs/research/amendment2/`. One timing run on synthetic data of
real calibration size (`bench/time_tau.py` in this folder, no data read, run with
`PYTHONDONTWRITEBYTECODE=1`) gives the compute figures in section 9.

Spec references are to `docs/research/PROPOSAL.md`. Quotes are verbatim. While this design
was written, the gate-review edits were committed as `7d0ad8d` ("docs(research): gate review
of 2026-12-06; ..."), with more text than the working tree first read: a new runner guard on
$t_{\mathrm{low}}$ (8.2.10), the held-out pair columns (8.2.8), and the resample-guard
sentence of 8.2.3. Every quote and decision below is against `7d0ad8d`.

---

## 0. Ground rules for the implementation

- **New files only.** No existing module changes, so the code that produced the frozen
  numbers (`estimator.py`, `dev_analysis.py`, `rows.py`, `memories.py`, `amend2_dev.py`) is
  byte-identical in the freeze commit to the rerun commit. The only edit to an existing file
  is two `Makefile` targets (`research-amend2-freeze`, `research-amend2-heldout`).
- Python 3.13, `from __future__ import annotations`, frozen dataclasses, full type hints,
  numpy, functions under 50 lines, files under 800 lines, ruff (99), strict mypy via
  `make research-check`.
- Every random stream is `cell_rng(...)`. Every draw is `bootstrap_draws`. The procedure
  draws are `resamples.procedure_draws`.
- Tests use toy data only (`tests/unit/research/abstention_toy_data.py`, fake encoders as in
  `test_amend2_dev_stage.py`). No test imports `benchmarks.longmemeval.scripts.dataset`.
  The runner imports it lazily inside `main()`, as `amend2_dev.main` does.

---

## 1. Module layout

| File | Kind | Est. lines | Contents |
|---|---|---|---|
| `research/abstention/amendment2/freeze.py` | pure | 200 | config schema constants, canonical JSON and seal, rerun checks, recomputation checks, `build_freeze` |
| `research/abstention/experiments/amend2_freeze.py` | IO | 110 | CLI: git and file reads, writes `research/abstention/config/amendment2_frozen.json` |
| `research/abstention/amendment2/heldout_pairs.py` | pure | 120 | held-out pair reading (s01, s02, counts above each frozen τ̂_m), FRR̂ from counts, N0 rates on pairs |
| `research/abstention/amendment2/heldout_stats.py` | pure | 450 | weighted resample engine (point = unit weights), bootstrap of 8.2.7, procedure interval and F5 resamples, development side |
| `research/abstention/amendment2/verdicts.py` | pure | 250 | bands, FRR component, F5 outcome, comparisons, Holm, F4, claim labels, replications, 8.2.5 sentence readings, hub diagnostic |
| `research/abstention/experiments/amend2_heldout.py` | IO | 400 | guards, first step, one scoring pass, outputs, resume, refusal to overwrite, `main()` |
| `research/abstention/experiments/amend2_heldout_report.py` | pure render | 100 | `SUMMARY.md` from `readings.json` (labels first; must be in the freeze commit, see U31) |
| **Total** | | **~1,630** | |

The task names `verdicts.py` as the verdict/statistics module "split further if a file
would pass 800 lines". Verdicts and statistics together would be about 700 lines, close to
the ceiling and over the 50-line-function discipline's comfort; they are split into
`heldout_stats.py` (numbers from rows) and `verdicts.py` (labels from numbers).

### Reuse map (nothing below is reimplemented)

| Need | Reused |
|---|---|
| item table, memories, pairs, unbuilt detection | `amend2_dev.ItemTable`, `amend2_dev.index_split`, `amend2_dev.memory_records` |
| memory rows (s01..s21, tie rule, `top_item_sha`) | `amend2_dev.score_split` on `dataclasses.replace(split, pairs=())` |
| dense and BM25 scores, cache key counts, frozen BM25 statistics of the held-out pool | `amend2_dev.dense_scores`, `amend2_dev.bm25_scores` |
| Section 3 count | `amend2_dev.section3_check` |
| manifest skeleton | `amend2_dev._manifest` (key `development_questions` replaced by `heldout_questions`, `purpose` replaced) |
| package committed check | `amend2_dev.ensure_code_committed` (stricter than guard 1; see U27) |
| library versions | `amend2_dev._versions` |
| calibration from pair rows | `amend2_dev._calibration` |
| MemoryRows from rows | `amend2_dev._memory_rows` (for the cross-check test and point readings) |
| τ̂_m, FRR̂, guards, t_low, k, folds | `estimator.tau_hat`, `frr_hat`, `guard_report`, `depth_floor`, `stored_depth`, `fold_of` |
| frozen thresholds per rule and size, point rates of every frozen and matched rule | `dev_analysis.threshold_of`, `dev_analysis.development_readings` (point cross-check), `SIDE_RULES`, `FACTORS`, `SIZES`, `GAP_K`, `GAP_J` |
| procedure draws | `resamples.procedure_draws`, `resamples.development_draws`, `PROCEDURE_RESAMPLES` |
| bootstrap draws, matched rule, percentile interval | `step2_analysis.bootstrap_draws`, `matched_threshold`, `percentile_interval` |
| gap statistic and p | `stats.block_statistic`, `stats.block_pvalue` |
| seeds, files, git revision, environment | `common.cell_rng`, `write_json`, `write_csv_gz`, `read_csv_gz`, `git_revision`, `environment` |
| encoder specs | `embed.BGE_SMALL`, `MINILM`, `E5_BASE`, `EncoderSpec`, `sentence_transformer_encoder`, `default_device`, `DEFAULT_CACHE` |
| dataset | `data.longmemeval.VARIANT`, `build_corpus`, `development_ids` (inside `main()` only) |
| design-script reference for F5 | `claimA_core.f5_bootstrap` (semantics only: observed and predicted both at the refitted τ̂₁*; percentile 2.5/97.5; fails if the interval excludes 0) |

`amend2_dev.deepen_pairs` is not used by the runner: "Held-out pairs need no stored depth:
8.2.8 already stores, per held-out pair, the count of items above each frozen threshold,
counted on every item." (8.2.14, gate review). The freeze builder rechecks its outputs with
`depth_floor` and `stored_depth` instead.

---

## 2. The frozen config: `research/abstention/config/amendment2_frozen.json`

Spec, 8.2.10: "The JSON contains: scorer specs and revisions, and the stop-list hash; every
$\hat\tau_m$, the deployed margin thresholds and the O-dev thresholds; the freeze-time
predictions and the band limits; the seeds and $B$; *gate review of 2026-12-06:* per
scorer, $t_{\mathrm{low}}$ and the stored depth $k$ (8.2.3)." and "Only numbers produced
by the fixed procedures may be set on development data, plus logged bug fixes."

Shape (all floats written by `json.dumps`, which round-trips exactly; band limits and
levels as decimal strings so they convert to exact `Fraction`s):

```text
{
  "schema": "amendment2-frozen/1",
  "amendment_commit": "<40 hex: last commit touching docs/research/PROPOSAL.md at build time>",
  "rerun": {
    "folder": "research/abstention/results/amend2_dev_rerun",
    "code_commit": manifest.git.commit, "tracked_changes": false,
    "readings_sha256", "manifest_sha256", "compare_sha256", "versions_sha256",
    "gate_passed": true, "equality_check_stop": false,
    "cache_keys": {scorer: [before, after]}, "embedded_nothing": bool          # U26
  },
  "dataset": versions.json["dataset"]  (variant, sha256, upstream_ref, question_count),
  "development_ids": {"path": "research/abstention/results/step2/dev_question_ids.txt",
                      "count": 199, "file_sha256": ...},
  "constants": {
    "alphas": ["0.05", "0.1"], "deciding_alpha": "0.05",
    "sizes": ["N0","3x","10x","30x","100x"], "factors": {"N0":1,"3x":3,"10x":10,"30x":30,"100x":100},
    "gap_k": 20, "gap_j": 1,
    "expected_counts": {"heldout_questions": 301, "ia_rows_per_size": 1505,
                        "iii_memories": 282, "ii_a_memories": 19},              # U13
    "holm_family": 16, "f4_level": "1/120", "hub_limit": "0.10",
    "scorer_order": ["bge-small","minilm","e5-base","bm25"],
    "procedure_stream_keys": {"bge-small":"bge-small","minilm":"minilm","e5-base":"e5-base","bm25":"bm25"},
    "roles": {"bge-small":"decides","minilm":"replication","e5-base":"replication","bm25":"scope"}
  },
  "bands": {
    "frr_component": {"0.05": ["0.025","0.075"], "0.1": ["0.05","0.15"]},
    "u_transfer_n0": ["0.025","0.075"],
    "deployed_margin_sentence": ["0.025","0.075"],
    "gate": ["0.020","0.100"]
  },
  "seeds": {"base_seed": 20261205,
            "bootstrap": ["amend2-bootstrap", "<scorer>"], "bootstrap_resamples": 10000,
            "procedure": ["amend2-procedure", "<scorer>"], "procedure_resamples": 2000,
            "ia": ["step2-ia", "<question_id>"],
            "growth": ["step2-tenfold", "<category>", "<query_id>", "<haystack_id>"]},
  "scorers": {
    "<dense name>": {
      "kind": "dense", "spec": asdict(EncoderSpec), "cache_name": spec.cache_name,
      "calibration_pairs": {"path": ".../amend2_dev_rerun/calibration_pairs_<s>.csv.gz",
                            "sha256": ..., "rows": 39316, "questions": 199},
      "stored_depth": {"t_low", "k", "alpha": 0.1, "resamples": 2000,
                       "pairs_needing_more_than_21", "largest_count_above_t_low"},
      "frozen": { "c", "margin_deployed", "o_dev", "bound_inversion", "p3_shift",
                  "own_haystack", "f5_prediction", "f5_own_haystack" },   # same keys as
                                                                          # dev_analysis.frozen_values
      "gate_cross_fit": {"directions": [{fit_fold, apply_fold, fit_questions,
                                         sizes: {10x|100x: {m, tau, rows, fires, frr}}}],
                         "pooled": {10x|100x: {rows, fires, frr, in_band}}},
      "guards": {"full_fit_ok", "folds_ok", "stored_depth": k}
    },
    "bm25": { "kind": "bm25", "stop_list_sha256": ..., "k1": 1.2, "b": 0.75, "n_ref": 87631,
              "stop_words": 33, "development_statistics": {"n", "avgdl"},     # U25
              ...same calibration_pairs / stored_depth / frozen / gate / guards keys }
  },
  "predictions": {
    "<scorer>": {"f5_u": frozen.f5_prediction, "f5_own_haystack": frozen.f5_own_haystack,
                 "c_cross_fit": {"10x": pooled frr, "100x": pooled frr}}
  },
  "quoted_predictions": [ {"source": "PROPOSAL.md 8.2.5", "rule", "size", "text"} ... ],  # U28
  "content_sha256": "<sha256 of canonical JSON of everything else>"
}
```

`frozen` is copied unchanged from the rerun's `readings.json` (`scorers/<s>/frozen`), so
`dev_analysis.threshold_of(frozen, rule, size, alpha)` and `development_readings` read it
directly. Keys follow the dev stage: `"0.05"`, `"0.1"`; factors `"1"`, `"3"`, ...

---

## 3. Piece 1: the freeze builder

### 3.1 `research/abstention/amendment2/freeze.py` (pure)

Constants: `FREEZE_SCHEMA`, `FRR_BANDS`, `U_TRANSFER_BAND`, `SENTENCE_BAND`,
`BOOTSTRAP_RESAMPLES = 10_000`, `BOOTSTRAP_STREAM = "amend2-bootstrap"`,
`PROCEDURE_STREAM = "amend2-procedure"`, `HOLM_FAMILY = 16`, `F4_LEVEL = Fraction(1, 120)`,
`HUB_LIMIT = Fraction(1, 10)`, `EXPECTED_COUNTS`, `ROLES`, `QUOTED_PREDICTIONS`.

```python
def canonical_json(payload: Mapping[str, Any]) -> bytes
```
`json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
allow_nan=False).encode()`. Implements the "config hash" of 8.2.10 ("The config hash
matches.") independently of file formatting.

```python
def content_sha256(payload: Mapping[str, Any]) -> str
def seal(payload: Mapping[str, Any]) -> dict[str, Any]
def verify_seal(config: Mapping[str, Any]) -> None
```
`seal` returns a new dict with `content_sha256` over every other key; `verify_seal`
recomputes and raises `ValueError` on mismatch or a missing key. Spec: "The config hash
matches." (8.2.10, runner guards).

```python
def check_rerun(readings: Mapping[str, Any], manifest: Mapping[str, Any],
                compare: Mapping[str, Any]) -> None
```
Raises unless `readings["gate_passed"]`, `readings["all_memories_built"]`, every scorer's
`gate.passed` (which includes `guards_ok` at the full fit and both folds),
`manifest["git"]["tracked_changes"] is False`, `compare["must_equal"]["differences"] == []`
and `compare["stop"] is False` (U41). Spec, 8.2.9 Rerun step 4: "The gate rule of step 4
above is applied to the rerun as written. The work goes on to the freeze only if the gate is
passed and the equality check passes."

```python
def recheck_frozen(cal: Calibration, frozen: Mapping[str, Any]) -> None
```
Recomputes from the hashed pair file, exact equality (`==` on floats): `tau_hat(cal, m, a)`
for every `a ∈ {0.05, 0.10}`, `m ∈ {1,3,10,30,100}`; `matched_rule_threshold(z1 - z2, a)`;
`frr_hat(cal, tau_1, m)` for the F5 predictions. Raises on any difference. Spec: "Only
numbers produced by the fixed procedures may be set on development data" (8.2.10) — this ties
each copied number to the file whose hash the runner checks.

```python
def recheck_depth(cal: Calibration, depth: Mapping[str, Any], scorer: str) -> None
```
`depth_floor(cal, development_draws(scorer, 199)) == depth["t_low"]`; `cal.top.shape[1] ==
depth["k"]`; `cal.top[:, -1].max() <= t_low`; `stored_depth(counts) == depth["k"]` where
`counts[j] = #{i ≤ k: z_{j,i} > t_low}` (exact because the k-th stored score is at or below
t_low). The runner repeats the first three checks as its fifth guard (7.1); doing them here
too means a freeze that would fail that guard is never written. Spec, 8.2.3: "**How many are
stored:** $k$ is the smallest depth, at least 21, at which every calibration row's $k$-th
score is at or below $t_{\mathrm{low}}$."

This function is shared with the runner: it lives in `freeze.py` and the runner imports it.

```python
def scorer_entry(name: str, spec: EncoderSpec | None, reading: Mapping[str, Any],
                 pair_file: PairFile, bm25_stats: Mapping[str, Any] | None) -> dict[str, Any]
```
`PairFile` is a frozen dataclass `(path: str, sha256: str, rows: int, questions: int)`.
Copies `frozen`, `stored_depth`, gate directions/pooled, guard flags. Spec: as section 2.

```python
def build_freeze(*, readings: Mapping[str, Any], manifest: Mapping[str, Any],
                 versions: Mapping[str, Any], compare: Mapping[str, Any],
                 entries: Mapping[str, Mapping[str, Any]], file_hashes: Mapping[str, str],
                 dev_ids_sha256: str, amendment_commit: str, rerun_folder: str) -> dict[str, Any]
```
Assembles section 2 and returns `seal(payload)`. Pure; no git, no file reads.

`QUOTED_PREDICTIONS`: a tuple of `{"rule", "size", "text"}` with `text` copied character for
character from 8.2.5, e.g. `"expected 0.051–0.057"` (C, 10x), `"expected 0.052–0.062"`
(C, 100x), `"0.28–0.33 [SIM]"` (U, 10x), `"0.56–0.71 [SIM]"` (U, 100x), the five answer-rate
rows (`"0.138 [0.091, 0.196]"`, ...), the predicted strict differences (`"$+0.000$ $[-0.053,+0.063]$"`; a value whose text a
line break splits in the PROPOSAL is stored as two substrings), the deployed-margin FRR
predictions `"Predicted: 0.049 and 0.056"`, and the deployed-minus-C predictions
(`"$+0.000$ $[-0.066,+0.053]$ and $+0.031$ $[-0.008,+0.063]$"`). Spec, 8.2.13 review: "the predictions of 8.2.5 beside the held-out readings".

### 3.2 `research/abstention/experiments/amend2_freeze.py` (IO)

```python
CONFIG = REPO_ROOT / "research/abstention/config/amendment2_frozen.json"
RERUN = REPO_ROOT / "research/abstention/results/amend2_dev_rerun"
DEV_IDS = REPO_ROOT / "research/abstention/results/step2/dev_question_ids.txt"
PROPOSAL = REPO_ROOT / "docs/research/PROPOSAL.md"

def amendment_commit(run: Callable[..., str] = _git) -> str
def check_committed(paths: Sequence[str], run: Callable[..., str] = _git) -> None
def file_sha256(path: Path) -> str
def main(argv: list[str] | None = None) -> None
```

`main()` order:
1. Refuse if `CONFIG` exists (`FileExistsError`).
2. `check_committed([PROPOSAL, RERUN, DEV_IDS, "research/abstention"])`:
   `git status --porcelain -- <paths>` empty (untracked included) and every rerun file listed
   by `git ls-files`.
3. `amendment_commit()` = `git log -1 --format=%H -- docs/research/PROPOSAL.md` (U9).
4. Read `readings.json`, `manifest.json`, `versions.json`, `compare.json` of the rerun;
   `check_rerun`.
5. Per scorer in `SCORERS` order: `sha256` of `calibration_pairs_<s>.csv.gz`;
   `cal = amend2_dev._calibration(read_csv_gz(path))`; assert `cal.questions ==` the sorted
   ids of `DEV_IDS`; `recheck_frozen`; `recheck_depth`; `scorer_entry(...)`.
6. `build_freeze(...)`; `write_json(CONFIG, config)`.

Development data only. Expected run time: under a minute per scorer (`depth_floor` is 2,003
`tau_hat` calls at m = 1, about 0.003 s each; section 9).

---

## 4. `research/abstention/amendment2/heldout_pairs.py` (pure)

Spec, 8.2.8: "Held-out pairs (diagnostic only): every eligible held-out pair at $N_0$; per
row: $s_{(1)}$, $s_{(2)}$, and the count of items above each frozen $\hat\tau_m$." and its
gate-review edit: "'each frozen $\hat\tau_m$' means $m\in\{1,3,10,30,100\}$ at
$\alpha=0.05$ and $0.10$, so U's $\hat\tau_1$ is included; each count is taken over every
item of the pair. Each row also stores `items` ($N_{0,j}$), which the growth-law prediction
of 8.2.10 needs."

```python
COUNT_FACTORS = (1, 3, 10, 30, 100)

def count_column(alpha_key: str, m: int) -> str          # "above_0.05_m1", ..., "above_0.1_m100"
def pair_thresholds(frozen: Mapping[str, Any]) -> dict[str, float]
```
Column → `frozen["c"][alpha][str(m)]` for both alphas and every `m` in `COUNT_FACTORS`
(10 columns; `m = 1` is U).

```python
def heldout_pair_reading(scores: FloatArray, texts: Sequence[str],
                         thresholds: Mapping[str, float]) -> dict[str, object]
```
Returns `{"s01", "s02", "items", "memory_sha", <10 count columns>}`; `s01`, `s02` the two
largest scores (with multiplicity), each count `np.count_nonzero(scores > tau)` over all
items. Validates as `rows._checked_scores` does (finite, 1-D, length = texts).

```python
@dataclass(frozen=True)
class HeldoutPairs:
    query_id: StrArray; n0: IntArray; s1: FloatArray; s2: FloatArray
    above: Mapping[str, IntArray]; thresholds: Mapping[str, float]
    @classmethod
    def from_rows(cls, rows: Sequence[Mapping[str, str]], thresholds: Mapping[str, float]) -> HeldoutPairs
```

```python
def frr_hat_from_counts(pairs: HeldoutPairs, column: str, m: int) -> float
```
8.2.3's estimator at `t = pairs.thresholds[column]` with `K_q(t) = Σ_h above_{qh}` (exact
counts), `n_q = Σ_h N0_qh`, `d_j = (m-1)N0_j`,
`b_j = Π_{i<K_q} max(0, 1 − d_j/(n_q − N0_j − i))` on rows with `s1 ≤ t`, and
`1 − (1/|Q|) Σ_q (1/R_q) Σ_h 1{s1 ≤ t} b_j`. Spec, 8.2.10 discussion: "The growth-law
prediction recomputed on those pairs."

```python
def draws_guard(pairs: HeldoutPairs, m: int) -> int
```
Rows with `d_j ≥ n_q − N0_j` (8.2.3's second guard), recorded, never a stop (U22).

```python
def n0_rates(pairs: HeldoutPairs, frozen: Mapping[str, Any], alpha: float) -> dict[str, Any]
```
For every frozen threshold at `alpha` (C's τ̂_m for every m including U, O-dev at every size,
the deployed margin on `s1 − s2`, each side rule at every m unless `not_computed`): the pooled
fraction of pairs that fire and the question-weighted rate `mean_q (1/R_q) Σ_h fire`. Spec,
8.2.10: "Each frozen threshold's held-out $N_0$ rate, measured on all eligible held-out pairs."
(U21)

```python
def growth_law_on_pairs(pairs: HeldoutPairs) -> dict[str, Any]
```
Per alpha: `{"u": {m: frr_hat_from_counts(pairs, above_<a>_m1, m)}, "c": {m:
frr_hat_from_counts(pairs, above_<a>_m<m>, m)}, "draws_guard": {m: draws_guard(pairs, m)}}`
for `m ∈ {3,10,30,100}`. (U22)

---

## 5. `research/abstention/amendment2/heldout_stats.py` (pure)

### 5.1 Weighted engine (one code path for point and resamples)

Every reading is a function of question weights `w ∈ ℕ^{301}` over the sorted held-out ids:
`w = 1` is the point estimate, a bootstrap resample is `np.bincount(draw, minlength=301)`.
A row's weight is `w[question(row)]`. Spec, 8.2.7: "Each resample takes all rows of the
drawn ids at every size: 5 I-a rows per id, the III row of answerable ids, the II-a row of
abstention ids." and "All methods use the same resamples."

```python
FROZEN_TOP_RULES = ("C", "U", "O-dev", *SIDE_RULES)
DEPLOYED_RULES = ("margin_deployed", "gap_deployed")
REFIT_RULES = ("O-ho", "margin_matched", "gap_matched")

@dataclass(frozen=True)
class Cell:                                  # one category at one size
    question: IntArray                       # index into the sorted held-out ids
    s1: FloatArray; margin: FloatArray
    gap: FloatArray                          # R_k (k=20, j=1); NaN -> -inf
    p_value: FloatArray
    evidence: BoolArray                      # top_is_evidence
    top_sha: StrArray

@dataclass(frozen=True)
class SizeCells:
    size: str; alpha: float
    null: Cell; answer: Cell; abstain: Cell
    frozen_fired: Mapping[str, tuple[BoolArray, BoolArray, BoolArray]]   # null, answer, abstain

def cells(rows: Sequence[Mapping[str, str]], clusters: Sequence[str], frozen: Mapping[str, Any],
          size: str, alpha: float, keep: BoolArray | None = None) -> SizeCells
```
Builds the three cells from committed rows (read back from CSV) and the frozen masks:
top-score rules `s1 > threshold_of(frozen, rule, size, alpha)` (side rules skipped if
`not_computed`), `margin > frozen["margin_deployed"][a]`, gap deployed
`nan_to_num(p, nan=2.0) <= alpha` (as `dev_analysis._fires`). `keep` drops rows (hub
variant). Spec, 8.2.7: "Frozen in every resample: C, U, the deployed margin and O-dev."

```python
def weighted_matched_threshold(values: FloatArray, weights: FloatArray, allowed: float) -> float
```
The smallest value of a row with positive weight such that the weight of rows strictly above
it is at most `allowed`. Equals `step2_analysis.matched_threshold(np.repeat(values,
weights), allowed)`. Spec, 8.1: "the smallest observed I-a margin at $N_0$ such that the
fraction of I-a rows with a margin strictly above it is at most $f$"; 8.2.4: "Matched
thresholds are fitted in-sample on the nulls they are scored on". (U5)

```python
def size_reading(cells: SizeCells, weights: FloatArray) -> dict[str, float]
```
Flat keys: `null_rows`, `answer_rows`, `abstain_rows`, `null_fires/<rule>`, `frr/<rule>`,
`plain/<rule>`, `strict/<rule>`, `abstention/<rule>`, `threshold/<refit rule>`, `top1`.
- O-ho: `weighted_matched_threshold(null.s1, w, floor(alpha * Σw_null))`. Spec, 8.2.4:
  "held-out I-a rows at size $m$, in-sample, at most $\lfloor0.05\times1505\rfloor=75$ rows
  above".
- Margin and gap matched: allowance = weighted C fires on the null cell. Spec, 8.2.4:
  "held-out I-a rows at size $m$, in-sample, at most as many fires as C"; gap: "$R_k>r$ ...
  an undefined $p$ does not fire".
- `strict/<rule> = Σ w·fired·evidence / Σ w` on III. Spec, 8.2.6:
  "$\mathrm{AR}_{\mathrm{strict}}(X,m)$: the fraction of the 282 held-out Category III
  memories at size $m$ on which $X$ fires and the top item is evidence (tie rule, 8.2.8)."
- `top1 = Σ w·evidence / Σ w` on III. Spec, 8.2.6 (gate review): "the top-1 rate on Category
  III with no abstention. That is the share of the Category III memories whose top item is
  evidence, by the tie rule of 8.2.8."
- A zero denominator gives NaN (U4).

### 5.2 Bootstrap of 8.2.7

```python
def bootstrap_weights(scorer: str, clusters: int, resamples: int = BOOTSTRAP_RESAMPLES) -> IntArray
```
`bootstrap_draws(clusters, resamples, cell_rng("amend2-bootstrap", scorer))` turned into
`(B, 301)` multiplicities. Spec, 8.2.7: "Clusters: the 301 held-out question ids.
$B=10{,}000$, seed `cell_rng("amend2-bootstrap", scorer)`."

```python
@dataclass(frozen=True)
class Resampled:
    point: Mapping[str, float]               # unit weights
    star: Mapping[str, FloatArray]           # one value per resample, same keys

def resample(cells: SizeCells, weights: IntArray) -> Resampled
def interval(values: FloatArray) -> dict[str, float | int]   # lo, hi (percentile_interval), undefined
def summarize(res: Resampled) -> dict[str, dict[str, float | int | None]]
```
`summarize` gives `point`, `ci_low`, `ci_high`, `undefined` per key, plus
`interval_kind`: `"conditional on the frozen threshold"` for frozen and deployed rules,
`"threshold refitted in every resample"` for refit rules. Spec, 8.2.7: "FRR intervals are
labelled 'conditional on the frozen threshold'."

```python
def paired_delta(res: Resampled, minuend: str, subtrahend: str) -> tuple[float, FloatArray]
def one_sided_p(deltas: FloatArray) -> float          # (1 + #{Δ* ≤ 0}) / (B_defined + 1)   (U1)
def f4_p(fires: FloatArray, rows: FloatArray, alpha: Fraction) -> float
                                                       # (1 + #{fires/rows ≤ α}) / (B + 1), exact
def logit_slope(rates: Sequence[float], factors: Sequence[int] = (1, 3, 10, 30, 100)) -> float
                                                       # OLS of logit(rate) on log10(m); NaN if a rate ∉ (0,1)  (U17)
```
Specs: 8.2.6 "A comparison passes if the 2.5th percentile of its paired bootstrap
distribution (8.2.7) is above 0."; F4 amended "In each cell,
$p_{F4}=(1+\#\{b:\mathrm{FRR}^*_b\le\alpha\})/(B+1)$ over the $B=10{,}000$ resamples of
8.2.7."; F4 amended "the slope of logit FRR on $\log_{10}(N/N_0)$ with its interval".

### 5.3 Procedure interval and F5 (two-sample, 2,000 resamples)

```python
@dataclass(frozen=True)
class DevelopmentSide:
    taus: FloatArray          # (2000, 2, 5): tau_hat(cal, m, a, w_r), m in 1,3,10,30,100
    predictions: FloatArray   # (2000, 2, 4): frr_hat(cal, taus[r,a,0], m, w_r), m in 3..100
    guard_failures: int       # resamples with any 8.2.3 guard not ok (recorded, U19)
    max_rows_last_stored_above: int
    max_rows_d_not_below_other_items: int

def development_side(cal: Calibration, draws: IndexArray, alphas: Sequence[float] = (0.05, 0.10)
                     ) -> DevelopmentSide
```
`w_r = {cal.questions[i]: count}` from `np.bincount(draws[r])`; guards per resample:
`guard_report(cal, [(τ_m*, m) for m>1] + [(τ_1*, m) for m>1])` at both alphas, recorded.
Spec, 8.2.7 (gate review): "first a $2{,}000\times199$ array of indices into the sorted
development ids, then a $2{,}000\times301$ array of indices into the sorted held-out ids";
8.2.3 stored depth: "the development side of each of the 2,000 procedure resamples of 8.2.7,
which F5 shares"; 8.2.10 runner guards: "In the run, the 8.2.3 guards are also recorded at
every refitted threshold."

```python
def procedure_and_f5(side: DevelopmentSide, heldout_weights: IntArray,
                     ia: Mapping[str, Cell], frozen: Mapping[str, Any]) -> dict[str, Any]
```
`heldout_weights` from the second array of `procedure_draws(scorer, 199, 301)`. Per alpha:
- Procedure interval (U15): C at `m ∈ {3,10,30,100}`: held-out FRR at `τ_m*` on the drawn
  I-a rows at size m; U at all five sizes at `τ_1*`. Reported as percentile intervals with no
  decision. Spec, 8.2.7: "Beside them, with no decision: a two-sample interval for the
  procedure. It also resamples development ids and refits $\hat\tau_m$ (2,000 resamples,
  seed `cell_rng("amend2-procedure", scorer)`)."
- F5 for U at `m ∈ {3x,10x,30x,100x}`: `diff_r = observed_r(τ_1*) − predictions[r,a,m]`;
  band = `percentile_interval(diff)`; point observed (frozen τ̂₁) and point prediction
  (frozen `f5_prediction`) beside; own-haystack form (frozen) beside. Spec, 8.2.10: "the band
  is the 95% two-sample bootstrap interval of observed minus predicted; the law fails at a
  size if that interval excludes 0" and "$\hat\tau_1$ is refitted in each resample, and
  observed and predicted are both taken at the refitted $\hat\tau_1^*$."
- Guard record: `side.guard_failures`, `side.max_rows_last_stored_above`,
  `side.max_rows_d_not_below_other_items`.

Observed rates use per-question fire counts cached by threshold value
(`dict[float, IntArray]`), so each distinct τ* is scored once.

---

## 6. `research/abstention/amendment2/verdicts.py` (pure)

```python
Band = tuple[Fraction, Fraction]

def band_side(fires: int, rows: int, band: Band) -> str            # "below" | "in" | "above"
def frr_component(sides: Mapping[str, str]) -> str                  # sizes 10x and 100x
```
"met" if in at both; "failed" if above at either; else "not met". Exact `Fraction(fires,
rows)` against `Fraction("0.025")`, `Fraction("0.075")` (gate precedent: `Fraction` in
`estimator._pooled`). Spec, 8.2.6: "*Met:* $\mathrm{FRR}_C\in[0.025,0.075]$ at both
$10\times$ and $100\times$ ... *Failed (over-fires):* $\mathrm{FRR}_C>0.075$ at either size.
*Not met (over-conservative):* $\mathrm{FRR}_C<0.025$ at either size, and above 0.075 at
neither." α = 0.10 uses `[0.05, 0.15]` and is returned under `secondary` (U24).

```python
def f5_outcome(bands: Mapping[str, tuple[float, float]]) -> dict[str, Any]
```
Per size `{"fails": lo > 0 or hi < 0, "side": "observed above prediction" | "observed below
prediction" | None}`; `"holds": #fails > 1`. Spec, 8.2.10: "F5 holds if it fails at more than
one of $3\times$, $10\times$, $30\times$ and $100\times$"; 8.2.6: "F5 holds / does not hold,
with the side of each size where the law fails."

```python
def comparison(point: float, deltas: FloatArray) -> dict[str, Any]
```
`{"point", "ci_low", "ci_high", "lower_2_5", "passes": lower_2_5 > 0, "p_one_sided",
"undefined"}`. Spec, 8.2.7: "each comparison is tested at one-sided 0.025 with no adjustment,
and all must pass."

```python
def holm(p_values: Mapping[str, float], family: int = HOLM_FAMILY) -> dict[str, float]
```
Step-down Holm, monotone, capped at 1; raises unless `len(p_values) == family`. Spec, 8.2.7:
"A comparison quoted alone carries a Holm-adjusted $p$ over the 16 answer-rate comparisons
(4 scorers × 4). *Kept at the review of 2026-12-06: the family stays 16, BM25 included,
although only bge-small decides.*"

```python
def answer_rate_component(comparisons: Mapping[str, Mapping[str, Any]]) -> str   # "met" | "not met"
def claim_a(frr: str, f5: Mapping[str, Any]) -> str                               # "met" | "not met"
def claim_b(component: str) -> str
def replication(frr: str, f5: Mapping[str, Any], component: str) -> dict[str, Any]
def labels(per_scorer: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]
```
`labels` returns `{"claim_a": {"scorer": "bge-small", "label", "frr_component", "f5",
"f5_sides"}, "claim_b": {"scorer": "bge-small", "label", "comparisons"}, "replications":
{"minilm": {"claim_a": "replicated"|"not replicated", "claim_b": ..., "parts": {...}},
"e5-base": ...}, "scope": {"bm25": "reported with no label"}}`. No other key; no overall
label. Specs, 8.2.6 (review): "**Claim A, calibration**, decided on bge-small: *met* if C's
FRR component is met and F5 does not hold for U (8.2.10); *not met* otherwise"; "**Claim B,
power**, decided on bge-small: the answer-rate component, *met* or *not met*, with its four
comparisons."; "**Replications**, MiniLM and e5, each scorer and each claim separately:
*replicated* if the claim is met on that scorer by the same rules"; "**BM25 with frozen
statistics** is a scope statement: its FRRs, answer rates and F5 reading are reported with no
label."; "No other label is used; there is no overall CONFIRMED or NOT CONFIRMED."

```python
def f4_outcome(p_cells: Mapping[tuple[str, str], float], level: Fraction = F4_LEVEL) -> dict[str, Any]
```
`{"cells": {...p}, "holds": any(Fraction(p) < level)}`. Spec, F4 amended: "Six cells: sizes
$\{N_0,10\times,100\times\}$ by $\alpha\in\{0.05,0.10\}$." and "F4 holds for the scorer if
$p_{F4}<0.05/6$ in any cell." (U16)

```python
def sentence_readings(*, margin_frr: Mapping[str, tuple[int, int]], delta_margin:
                      Mapping[str, Mapping[str, Any]], deployed_minus_c: Mapping[str,
                      Mapping[str, Any]], claim_a: str, claim_b: str) -> dict[str, Any]
```
Per size 10x and 100x: `margin_frr_in_band`, both intervals, `direction` ∈ {"margin answered
more often", "C answered more often", "no difference detected", "both directions" (U23)},
`sentence_not_used` (Δ_margin passes). Overall `applies = claim_a == "met" and claim_b ==
"not met"`. No label. Spec, 8.2.5: "the deployed margin's held-out FRR lies in
$[0.025,0.075]$ at both $10\times$ and $100\times$"; "$\Delta_{\text{margin}}$ at $10\times$
and $100\times$ with its 95% interval, and beside it the deployed margin's strict rate minus
C's"; the "Direction, per size" bullet; "If $\Delta_{\text{margin}}$ passes (8.2.6) at a size
... the sentence is not used for that size, and not at all if it passes at both sizes."

```python
def hub_diagnostic(top_sha: StrArray, false_fire: BoolArray) -> dict[str, Any]
```
`{"false_fires", "hub_sha", "hub_count", "share", "tied": [...], "above_limit": share >
0.10}`; share `None` with no false fire. Spec, 8.2.7: "Per scorer: the share of $100\times$
I-a false fires whose top item (`top_item_sha`) is the single most frequent one. If it is
above 0.10, results are also reported without those rows. The verdict does not change." (U20)

---

## 7. Piece 2: the runner, `research/abstention/experiments/amend2_heldout.py`

```python
OUT = RESULTS / "amend2_heldout"
CONFIG = REPO_ROOT / "research/abstention/config/amendment2_frozen.json"
DEV_IDS = RESULTS / "step2" / "dev_question_ids.txt"
SCORERS = amend2_dev.SCORERS              # same order: bge-small, minilm, e5-base, bm25

class RunStopped(RuntimeError): ...       # a stop the PROPOSAL names; written to the manifest
```

### 7.1 Guards (8.2.10, in order)

```python
def guard_clean_tree(run: Callable[..., str] = _git) -> None
```
`git status --porcelain --untracked-files=no` must be empty; then
`amend2_dev.ensure_code_committed(run)` (U27). Spec: "No tracked changes (`git status
--porcelain --untracked-files=no`)."

```python
def freeze_commit(run: Callable[..., str] = _git) -> str
def guard_ancestors(amendment: str, freeze: str, run: Callable[..., str] = _git) -> None
```
`freeze_commit`: `git log --diff-filter=A --format=%H -- research/abstention/config/
amendment2_frozen.json` must give exactly one commit; that commit must also hold this
runner, `verdicts.py`, `heldout_stats.py` and their tests (`git cat-file -e
<freeze>:<path>`). `guard_ancestors`: `git merge-base --is-ancestor <c> HEAD` for both.
Spec: "The amendment and freeze commits are ancestors of HEAD." (U8, U9)

```python
def guard_config(raw_bytes: bytes, freeze: str, run: Callable[..., str] = _git) -> Mapping[str, Any]
```
`verify_seal(json.loads(raw_bytes))`; the config blob at HEAD equals the blob at the freeze
commit (`git rev-parse <freeze>:<path>` = `git rev-parse HEAD:<path>`); every code constant
the config records equals the config (encoder specs via `asdict`, `stop_list_sha()`, seeds,
B, alphas, k, j, sizes, bands, expected counts); `file_sha256` of `DEV_IDS` and of each
`calibration_pairs` file equals the config. Spec: "The config hash matches." (U10)

```python
def heldout_ids(all_ids: Sequence[str], dev_ids: Sequence[str], expected: int = 301) -> tuple[str, ...]
```
Guard 4. Sorted complement; raises unless `len(dev_ids) == 199`, `set(dev_ids) ⊂
set(all_ids)` and the complement has `expected` ids. Spec: "The held-out ids are the
complement of the development list, asserted to be 301." and 8.2.8: "Held-out: the other 301
ids, computed as the complement at run time and asserted to be 301." (U11)

```python
def load_calibrations(config: Mapping[str, Any]) -> dict[str, Calibration]
def guard_depth(config: Mapping[str, Any], calibrations: Mapping[str, Calibration]) -> None
```
Guard 5. `load_calibrations` reads each calibration file whose SHA-256 guard 3 checked
(`amend2_dev._calibration`). `guard_depth` calls `freeze.recheck_depth(cal,
config.scorers[s].stored_depth, config.constants.procedure_stream_keys[s])` for every scorer
and raises `RunStopped` on any difference: `depth_floor` over the full fit, both folds and
`development_draws(key, 199)` must equal the frozen `t_low` exactly, every row's last stored
score must be at or below it, and the column count must equal the frozen `k`. Development
data only. Spec, 8.2.10 (gate review): "from the frozen development calibration pairs (file
hashes in the freeze) and the development side of the procedure draws of 8.2.7, drawn with
the scorer keys recorded in the freeze (`bge-small`, `minilm`, `e5-base`, `bm25`), the
smallest $\hat\tau_1$ at $\alpha=0.10$ over the full fit, the two folds and the 2,000
resamples equals the frozen $t_{\mathrm{low}}$ exactly, and every calibration row's last
stored score is at or below it. Otherwise the run stops."; 8.2.14: "the held-out runner
checks $t_{\mathrm{low}}$ and the stored depth before reading held-out data".

```python
def development_sides(calibrations: Mapping[str, Calibration], keys: Mapping[str, str]
                      ) -> dict[str, DevelopmentSide]
```
`development_side(cal, development_draws(key, 199))` per scorer; the guard counts go to the
readings, no stop (U19). Computed after guard 5 and before the held-out read, since it needs
development data only.

### 7.2 First step

```python
def first_step(corpus: Corpus, ids: Sequence[str], raw: Sequence[Mapping[str, Any]],
               dev_session_ids: frozenset[str], expected: Mapping[str, int]
               ) -> tuple[ItemTable, Split, dict[str, Any]]
```
`table = ItemTable.build(corpus)`; `split = index_split(corpus, ids, table)`;
`section3_check(raw, ids)`; per-category memory counts (`memory_records`); held-out pair
count; sessions shared with the development split (`len(set(corpus.sessions) &
dev_session_ids)`); minimum headroom (pool sessions vs sessions added at 100x). Raises
`RunStopped("first step")` if `split.unbuilt` or a count differs from `expected` (U13).
No scorer is constructed before it returns. Spec, 8.2.10: "First, before any text is
embedded or scored: build every held-out memory's session chain from ids alone; count the
held-out questions with no flagged `has_answer` turn, and check that each id ends in `_abs`
(Section 3); record both in the manifest. If a memory cannot reach $100N_0$, the run stops
here, before any score exists." (U12, U14)

### 7.3 One scoring pass

```python
def score_scorer(name: str, spec: EncoderSpec | None, split: Split, table: ItemTable,
                 context: tuple[Corpus, Sequence[str], Path], encode_for: Callable[[EncoderSpec], Encode],
                 thresholds: Mapping[str, float]) -> tuple[list[Row], list[Row], Row]
```
Scores via `dense_scores` / `bm25_scores` (held-out pool statistics, recorded); memory rows
via `score_split(replace(split, pairs=()), table, score_of, require_positive_top=spec is
None)`; pair rows via `heldout_pair_reading(score_of(q)[p.rows], _Texts(table, p.rows),
thresholds)`. Spec, 8.2.10: "Then one pass: all scorers, categories, sizes and held-out
pairs."; 8.2.8 Committed results: "`rows_<scorer>.csv.gz` (s01..s21 float64,
`top_is_evidence`, `n_top_ties`, `evidence_best_score`, `evidence_best_rank`,
`top_item_sha`)" and "Held-out only: `heldout_pairs_<scorer>.csv.gz`."

### 7.4 Analysis (from the rows read back from disk)

```python
def analyse_scorer(name: str, config: Mapping[str, Any], rows: Sequence[Mapping[str, str]],
                   pairs: Sequence[Mapping[str, str]], cal: Calibration, side: DevelopmentSide,
                   clusters: Sequence[str]) -> dict[str, Any]
```
Per alpha and size: `cells` → `resample(cells, bootstrap_weights(name, 301))` →
`summarize`. Then: top-1 ceiling per size; the four comparisons (α 0.05; `strict/C −
strict/<b>_matched` at 10x, 100x); deployed-minus-C at 10x, 100x; FRR component (0.05) and
secondary band (0.10); U at N0 against `[0.025,0.075]`; F4 (six cells, slope at both
alphas over five sizes); `procedure_and_f5(side, procedure_draws(name, 199, 301)[1] as
weights, ...)`; `f5_outcome` per alpha; hub (C at 0.05 at 100x; every rule's share beside)
and, if above the limit, the 100x readings and claim parts again with `keep` dropping the hub
rows; `n0_rates`, `growth_law_on_pairs`; frozen predictions and quoted predictions beside.
Spec, 8.2.10: "Verdicts are computed by code."; 8.2.13: Steps 3–7 "are computed from the
committed rows".

```python
def analyse(config: Mapping[str, Any], per_scorer: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]
```
Holm over the 16 `p_one_sided` values, `labels(...)`, `sentence_readings` per scorer
(bge-small's is the one the paper uses).

### 7.5 Outputs, resume, refusal

```python
def refuse_existing(out: Path) -> None
def partial_dir(out: Path) -> Path                                   # out.with_name(out.name + ".partial")
def resume_state(partial: Path, head: str, config_sha: str) -> dict[str, str]
def write_atomic_csv(path: Path, rows: Sequence[Row]) -> str          # tmp + rename; returns sha256
def finish(partial: Path, out: Path) -> None                          # os.replace(partial, out)
```
`refuse_existing`: `FileExistsError` if `out` exists. Work goes to `<out>.partial/` with
`state.json = {"head", "config_sha256", "dataset_sha256", "files": {name: sha256}}`. On a
restart, `resume_state` refuses unless head and config match ("with unchanged code"), then
reuses every file whose sha matches; the embedding cache supplies vectors. Spec, 8.2.10: "A
crash may be resumed from deterministic caches, with unchanged code." (U29)

```python
def run_heldout(*, config: Mapping[str, Any], calibrations: Mapping[str, Calibration],
                sides: Mapping[str, DevelopmentSide],
                load_raw: Callable[[], Sequence[Mapping[str, Any]]], dev_ids: Sequence[str],
                out: Path, cache: Path, scorers: Mapping[str, EncoderSpec | None],
                encode_for: Callable[[EncoderSpec], Encode], head: str, device: str) -> dict[str, Any]
```
Everything after the guards, injectable for toy tests.

### 7.6 Order of operations in `main()`

```text
main(argv):
  0. args: --out (default results/amend2_heldout), --cache (DEFAULT_CACHE), --config (CONFIG), --post-hoc
     refuse_existing(out)                                     # nothing overwritten
  1. guard_clean_tree()                                       # 8.2.10 guard 1 (+ package committed)
  2. raw_bytes = CONFIG.read_bytes(); config = json.loads(raw_bytes)
     freeze = freeze_commit(); guard_ancestors(config["amendment_commit"], freeze)   # guard 2
  3. guard_config(raw_bytes, freeze)                          # guard 3: seal, blob, constants, file hashes
     code_unchanged = git diff --quiet <freeze> HEAD -- research/abstention ':(exclude)research/abstention/results'
     if not code_unchanged and not --post-hoc: stop;  label = "post hoc, not pre-registered" if --post-hoc  (U30)
  4. from benchmarks.longmemeval.scripts import dataset       # lazy import, only here
     raw = dataset.load_dataset(VARIANT)                      # sha verified by the loader
     all_ids = [e["question_id"] for e in raw]; dev = DEV_IDS lines
     assert development_ids(raw) == tuple(dev)                # ids and question types only
     ids = heldout_ids(all_ids, dev, 301)                     # guard 4
  5. calibrations = load_calibrations(config)                 # development data, hashes checked in 3
     guard_depth(config, calibrations)                        # guard 5: t_low exact, last stored <= t_low, k
     sides = development_sides(calibrations, keys)            # dev side of 2,000 draws; guards recorded
  6. heldout_raw = [e for e in raw if e["question_id"] in set(ids)]   # held-out data read from here on
     dev_sessions = {sid for e in raw if e["question_id"] in set(dev) for sid in e["haystack_session_ids"]}
     corpus = build_corpus(heldout_raw, frozenset(ids))
  7. first_step(...) -> write memories.csv.gz and manifest (first_step block) into <out>.partial
     on RunStopped: write manifest with "stopped": reason into <out>; exit non-zero; no score exists
  8. for name, spec in SCORERS (resume skips finished files):
        thresholds = pair_thresholds(config.scorers[name].frozen)
        rows, pairs, info = score_scorer(...); write rows_<name>, heldout_pairs_<name>; record info
  9. for name: rows, pairs = read_csv_gz(...)  (read back)
        per_scorer[name] = analyse_scorer(...)
 10. readings = analyse(config, per_scorer)
 11. write readings.json, manifest.json (first step, scoring, cache keys, freeze and amendment
     commits, config sha, label, git_revision, environment), versions.json, SUMMARY.md
 12. finish(partial, out)
```

The guards run in the order 8.2.10 lists them (clean tree, ancestors, config hash,
complement, $t_{\mathrm{low}}$), and every one of them, and the development side of the
procedure draws, precedes the first read of a held-out entry beyond its id and type.

### 7.7 Committed results (8.2.8), folder `research/abstention/results/amend2_heldout/`

`manifest.json`, `memories.csv.gz`, `rows_<scorer>.csv.gz` (4), `heldout_pairs_<scorer>.csv.gz`
(4: `query_id, haystack_id, s01, s02, items, memory_sha, above_0.05_m1 … above_0.1_m100`),
`readings.json`, `versions.json`, `SUMMARY.md`. No text, no vectors. Spec: "**Committed
results.** No text and no vectors."

---

## 8. `readings.json` shape (abridged)

```text
{
  "label": "pre-registered" | "post hoc, not pre-registered",
  "config_sha256", "freeze_commit", "amendment_commit",
  "labels": {claim_a, claim_b, replications, scope},          # verdicts.labels
  "holm": {"<scorer>/<margin|gap>/<10x|100x>": adjusted p}  (16 entries),
  "scorers": {
    "<s>": {
      "role": "decides" | "replication" | "scope",
      "sizes": {"0.05"|"0.1": {"N0".."100x": summarize(...)}},
      "top1_ceiling": {"N0".."100x": {point, ci_low, ci_high}},
      "comparisons": {"margin/10x", "margin/100x", "gap/10x", "gap/100x"},
      "answer_rate_component": "met" | "not met",
      "frr_component": {"0.05": {sides, component}, "secondary_0.1": {sides, component}},
      "u_transfer_n0": {fires, rows, frr, side},
      "f5": {"0.05": {sizes: {observed, predicted, own_haystack, band, fails, side}, holds},
             "0.1": {... secondary}},
      "procedure_interval": {"0.05"|"0.1": {"C": {m: ci}, "U": {size: ci}}},
      "procedure_guards": {guard_failures, max_rows_last_stored_above},
      "f4": {"cells", "holds", "point_frr": {size: ci}, "slope": {"0.05"|"0.1": {point, ci, undefined}}},
      "hub": {...}, "without_hub": {...} | null,
      "sentence": {...},
      "discussion": {"n0_rates_on_pairs", "growth_law_on_pairs"},
      "predictions": {frozen f5_u, f5_own_haystack, c_cross_fit}, "quoted_predictions": [...]
    }
  }
}
```

---

## 9. Compute

- Synthetic timing at real calibration size (199 questions × 197 rows × depth 28; this
  folder's `bench/time_tau.py`): `tau_hat` at m = 1 with weights 0.003 s; four `tau_hat` at
  m > 1 0.053 s; F5 (τ̂₁* and four `frr_hat`) 0.015 s per resample. Development side
  (2,000 × 2 alphas): about 3.5 + 1 min per scorer, in the runner only. Guard 5 and the
  freeze's `recheck_depth` (2,003 `tau_hat` at m = 1): about 6 s per scorer each.
- Bootstrap: 10,000 × 5 sizes × 2 alphas `size_reading` calls on ≤1,806 rows each, three
  weighted matched thresholds per call; estimated under 2 min per scorer (not measured).
- Embedding: held-out texts not in the cache, per dense scorer; by the development timing
  (e5 2,637 s for 87,830 texts) about 1 h for e5, under 20 min for the other two [RSN].
- Memory: about 0.35 GB of item indices for the 1,806 grown memories and 0.2 GB for about
  89,000 held-out pairs (301 × ~296 × ~490 int32) [RSN].

---

## 10. Tests (all toy data, Arrange-Act-Assert, named for the behaviour)

### `tests/unit/research/test_amend2_freeze.py`
1. `test_content_hash_ignores_key_order_and_formatting` — two dicts with permuted keys give
   one hash.
2. `test_sealed_config_verifies_and_any_changed_value_fails_verification`.
3. `test_build_freeze_copies_every_frozen_value_of_each_scorer_unchanged` — toy readings in
   the dev-stage shape; every leaf under `frozen`, `stored_depth`, gate directions/pooled
   equals the source leaf.
4. `test_every_number_in_the_freeze_is_from_readings_a_named_constant_or_a_hash` — flatten
   the config; each numeric leaf's path is in an allow-list of copied paths or constants.
5. `test_build_freeze_refuses_a_rerun_whose_gate_did_not_pass`.
6. `test_build_freeze_refuses_when_the_equality_check_stopped`.
7. `test_recheck_frozen_passes_on_values_computed_from_the_same_pairs` and
   `test_recheck_frozen_fails_when_one_threshold_differs_in_the_last_bit`
   (`np.nextafter`).
8. `test_recheck_depth_recovers_k_from_the_stored_scores_by_hand` — toy calibration where
   the hand-computed largest count above t_low is 23 → k = 24; and 21 when all counts ≤ 20.
9. `test_band_limits_are_exact_fractions_of_8_2_6` — `Fraction("0.025") == Fraction(1, 40)`.
10. `test_quoted_predictions_appear_verbatim_in_the_proposal` — reads `PROPOSAL.md` text,
    each `text` is a substring (data-free).
11. `test_freeze_refuses_to_overwrite_an_existing_config` (tmp_path, fake git).
12. `test_amendment_commit_is_the_last_commit_touching_the_proposal` (fake git runner
    asserting the exact argv).

### `tests/unit/research/test_amend2_heldout_pairs.py`
1. `test_pair_reading_counts_every_item_above_each_threshold` — brute force
   `sum(s > t for s in scores)` per column.
2. `test_pair_reading_stores_s1_s2_with_ties_items_and_memory_sha` — hand vector with a tie
   at the top.
3. `test_pair_reading_holds_no_text`.
4. `test_frr_hat_from_counts_equals_estimator_frr_hat_with_every_score_stored` — toy
   calibration storing all N0 scores (depth = N0, so counts are exact); equal to
   `estimator.frr_hat` within 1e-15 at m ∈ {1,3,10} for three thresholds.
5. `test_frr_hat_from_counts_at_m1_is_one_minus_the_question_mean_share_below` — hand.
6. `test_n0_rates_pooled_and_question_weighted_by_hand` — 2 questions with 1 and 3 pairs.
7. `test_margin_n0_rate_uses_s1_minus_s2`.
8. `test_draws_guard_counts_rows_whose_draw_reaches_the_other_items` — hand.

### `tests/unit/research/test_amend2_heldout_stats.py`
1. `test_weighted_matched_threshold_equals_matched_threshold_on_repeated_values` — 200 random
   toy cases, brute force with `np.repeat`.
2. `test_weighted_matched_threshold_never_returns_an_undrawn_value`.
3. `test_unit_weights_reproduce_development_readings` — toy rows; `size_reading` with
   `w = 1` equals `dev_analysis.development_readings` for every shared rule and rate.
4. `test_resample_reading_equals_reading_on_explicitly_repeated_rows` — draw → `rows_of`
   materialised table, unweighted reading equals the weighted one (brute force).
5. `test_oho_leaves_floor_alpha_rows_above_by_hand` — 40 null rows, α = 0.05 → 2 above.
6. `test_matched_rules_allow_as_many_fires_as_c_in_the_same_resample`.
7. `test_undefined_gap_statistic_never_fires_in_deployed_or_matched_gap`.
8. `test_frozen_thresholds_are_the_same_in_every_resample` — C's fired mask independent of w.
9. `test_bootstrap_weights_follow_the_amend2_bootstrap_stream_over_sorted_ids` — equals
   `bincount` of `bootstrap_draws(301, B, cell_rng("amend2-bootstrap", s))`.
10. `test_interval_is_numpy_linear_2_5_and_97_5_percentiles_over_defined_values` — hand.
11. `test_one_sided_p_counts_non_positive_deltas_plus_one` — `[-0.1, 0, 0.2, 0.3]` → 3/5.
12. `test_f4_p_counts_resamples_at_or_below_alpha_exactly` — fires `[3,4,5]`, rows 80,
    α = 0.05 (= 4/80) → (1+2)/4.
13. `test_logit_slope_recovers_a_known_slope_and_is_nan_at_a_zero_rate`.
14. `test_top1_ceiling_bounds_every_strict_rate_in_every_resample`.
15. `test_development_side_refits_tau_on_the_drawn_multiset` — brute force `tau_hat(cal, m,
    a, weights)` from `np.bincount` for three resamples.
16. `test_f5_band_takes_observed_and_predicted_at_the_refitted_tau1` — brute force on toy
    calibration and toy held-out I-a rows, compared with a hand loop.
17. `test_development_side_records_guards_at_every_refitted_threshold_without_stopping` —
    toy calibration built with one row whose last stored score is above every τ₁* →
    `guard_failures == R`, no exception.

### `tests/unit/research/test_amend2_verdicts.py`
1. `test_frr_component_by_band_at_both_sizes_by_hand` — 1505 rows: 37 → below, 38 → in,
   112 → in, 113 → above; (in, in) met, (in, above) failed, (below, in) not met, (below,
   above) failed.
2. `test_band_limits_are_inclusive` — fires/rows exactly 1/40 and 3/40 are "in".
3. `test_secondary_alpha_band_is_reported_and_never_labels_a_claim`.
4. `test_f5_holds_only_when_the_law_fails_at_two_or_more_sizes` — 0, 1, 2 failures.
5. `test_f5_side_names_the_side_of_each_failure`.
6. `test_claim_a_needs_frr_met_and_f5_not_holding` — four combinations.
7. `test_comparison_passes_only_when_the_lower_2_5_percentile_is_above_zero` — exactly 0
   fails.
8. `test_claim_b_needs_all_four_comparisons`.
9. `test_replications_are_judged_claim_by_claim` — MiniLM replicates A not B.
10. `test_bm25_has_numbers_but_no_label_and_there_is_no_combined_label` — key audit.
11. `test_holm_adjusts_by_hand_and_needs_sixteen` — `[0.005, 0.01, 0.03, 0.04]` with family
    4 → `[0.02, 0.03, 0.06, 0.06]`; 15 values raise for family 16.
12. `test_f4_holds_if_any_cell_is_below_0_05_over_6` — `1/120` exactly does not hold.
13. `test_sentence_direction_rules_per_size` — the four cases plus "both directions".
14. `test_sentence_is_not_used_at_a_size_where_delta_margin_passes`.
15. `test_hub_share_by_hand_with_ties_and_none_without_false_fires`.

### `tests/unit/research/test_amend2_heldout_runner.py` (toy corpus, fake encoder, fake git)
1. `test_guard_refuses_tracked_changes`.
2. `test_guard_refuses_untracked_package_files`.
3. `test_freeze_commit_is_the_single_commit_that_added_the_config` (0 or 2 → refuse).
4. `test_guard_refuses_when_the_freeze_or_amendment_commit_is_not_an_ancestor`.
5. `test_guard_refuses_a_config_whose_seal_or_blob_differs`.
6. `test_guard_refuses_when_a_code_constant_differs_from_the_config` (e.g. B).
7. `test_guard_refuses_when_a_calibration_file_hash_differs`.
8. `test_dataset_is_not_loaded_when_an_earlier_guard_fails` — spy `load_raw` never called.
9. `test_heldout_ids_are_the_sorted_complement_and_must_number_the_expected_count`.
9a. `test_guard_depth_stops_when_recomputed_t_low_differs_from_the_freeze` — frozen
    `t_low` moved by one ulp.
9b. `test_guard_depth_stops_when_a_last_stored_score_is_above_t_low`.
9c. `test_guard_depth_draws_with_the_scorer_keys_recorded_in_the_freeze` — a config with a
    different key gives a different floor on toy data and stops.
9d. `test_no_heldout_corpus_is_built_when_guard_depth_stops` — spy `build_corpus`.
10. `test_no_heldout_entry_is_read_before_the_complement_check` — entries wrapped in a
    Mapping that raises on any key but `question_id`/`question_type` until the check passed.
11. `test_first_step_stops_before_any_score_when_a_memory_cannot_reach_100x` — spy encoder
    and BM25 never called; manifest records the stop.
12. `test_first_step_records_section3_chain_counts_and_shared_sessions`.
13. `test_one_pass_writes_rows_and_heldout_pairs_for_every_scorer`.
14. `test_heldout_pairs_hold_s01_s02_items_sha_and_ten_counts`.
15. `test_outputs_hold_no_item_text` — scan every written file for toy texts.
16. `test_runner_refuses_to_overwrite_existing_outputs`.
17. `test_resume_reuses_finished_files_and_refuses_after_a_code_change`.
18. `test_changed_code_since_freeze_needs_post_hoc_and_is_labelled_so`.
19. `test_readings_are_computed_from_the_rows_read_back_from_disk` — tamper a written row,
    reading changes accordingly.
20. `test_summary_lists_claim_a_and_claim_b_separately_with_no_overall_verdict`.

---

## 11. Unspecified points

Each item: what the PROPOSAL leaves open, the most literal reading, and why. Items marked
**(addition)** add a check or a stop the PROPOSAL does not state; the author should confirm
or strike them at the freeze review.

**U1. One-sided p for Holm from a bootstrap.** 8.2.7 asks for "a Holm-adjusted $p$" but does
not define the unadjusted p. Reading: `p = (1 + #{b: Δ*_b ≤ 0}) / (B + 1)` over the 10,000
paired resamples. Why: it is the bootstrap-p form the same amendment writes for F4 ("$p_{F4}
=(1+\#\{b:\mathrm{FRR}^*_b\le\alpha\})/(B+1)$"), and it agrees with the IUT pass rule (2.5th
percentile above 0) up to the interpolation and the +1. The decision uses the percentile, never
this p (8.2.6); the p is used only when a comparison is quoted alone.

**U2. Holm details.** Family = the 16 comparisons Δ_b(m), b ∈ {margin, gap}, m ∈ {10x,
100x}, four scorers, at α = 0.05 only; step-down Holm with the running maximum, capped at 1.
BM25's four are in the family ("BM25 included"), though BM25 carries no label.

**U3. Percentile convention.** NumPy's default linear interpolation, through
`step2_analysis.percentile_interval` (`np.nanpercentile` at 2.5 and 97.5), for every interval
and for the 2.5th percentile of the IUT. Why: the repository's committed convention (Step 2,
`claimA_core.f5_bootstrap` uses `np.percentile` with the same default).

**U4. Undefined resample values.** A resample with no III or no II-a row has an undefined
rate (NaN). Reading: intervals are taken over defined resamples (`nanpercentile`) and the
count of undefined resamples is reported, as in Step 2. For the IUT, the 2.5th percentile is
over defined values. With 282 III memories in 301 clusters an all-abstention resample has
probability about (19/301)^301; II-a (19 of 301) can be empty with probability about
e^{-19}. F4 and FRR rates are always defined (1,505 rows per resample).

**U5. How O-ho and matched thresholds are refitted per resample.** On the drawn rows with
multiplicity: a row drawn twice counts twice above a candidate and twice in a fire count;
candidates are values of drawn rows only; O-ho's allowance is `floor(α × drawn I-a rows)`,
which is 75 (α 0.05) and 150 (α 0.10) since every resample has 1,505 rows; the matched margin
and matched gap allow C's weighted fires on the same drawn rows at the same α. Why: "Refitted
in every resample: the matched thresholds and O-ho" plus the in-sample rule of 8.1, applied to
the resample as the data.

**U6. Side rules and deployed gap in the bootstrap.** 8.2.7 lists "C, U, the deployed margin
and O-dev" as frozen. Bound inversion, P3-shift and own-haystack are also frozen numbers, and
the deployed gap test has no threshold. Reading: all of them keep their frozen thresholds in
every resample and get intervals labelled "conditional on the frozen threshold". Why: "All
methods use the same resamples."

**U7. Zero-fire cases.**
- C fires on no I-a row (at a size or in a resample): matched allowance 0, so the matched
  margin and gap threshold is the largest null value, and they fire only above it; FRR_C = 0
  gives the FRR component "below".
- A logit slope with an FRR of 0 or 1 at any size is undefined (NaN), excluded from the
  interval and counted.
- Hub with no false fire: share `None`, no exclusion.
- BM25: "The top-score rule cannot fire at $s_{(1)}=0$" holds automatically since every
  threshold is ≥ 0 and firing is strict.
- F5 and the procedure: τ̂₁* always exists (the largest candidate gives FRR̂ = 0).

**U8. How the runner identifies its own freeze commit.** The single commit that added
`research/abstention/config/amendment2_frozen.json`
(`git log --diff-filter=A --format=%H -- <path>`, exactly one), which must also hold the
runner, the two statistics modules and their tests. The config cannot name its own commit.
Literal alternative: the last commit touching the config; rejected because a later edit to the
config would then become "the freeze".

**U9. How the amendment commit is identified.** The freeze builder records the last commit
that touched `docs/research/PROPOSAL.md` at build time and requires the file to be clean, so
the recorded commit holds every dated edit, the gate review included. The runner checks
`merge-base --is-ancestor`. The original amendment (`d3cdc08`) and the review (`1cf698f`) are
its ancestors. Not checked: whether PROPOSAL.md changed after the amendment commit; the
manifest records it (`proposal_changed_since_amendment`).

**U10. What "the config hash matches" compares.** Two checks: the self-seal (`content_sha256`
over canonical JSON of the other keys) and byte equality of the config blob at HEAD and at the
freeze commit. Why: the seal alone only proves internal consistency; the blob check ties it to
the reviewed freeze. Alternative: a hash constant in the runner source, committed with the
config. Not chosen, because it ties code to data and changes the runner after any rebuild.

**U11. Guard 4 needs the dataset file.** "Held-out data are read only after these checks",
but the complement needs every question id. Reading: the verified file is loaded; before guard
4 passes only `question_id` and `question_type` of each entry are read (the latter for
`development_ids`, to confirm it equals the committed list). Test 10 of the runner suite
enforces this. Guard 4 also asserts the committed list has 199 ids.

**U12. "Build every held-out memory's session chain from ids alone."** Deduplication, the
eligibility of foreign haystacks and the forbidden sessions need turn texts and flags.
Reading: texts are read and compared but nothing is embedded or scored. Why: the development
precedent (`data_eng/feasibility_dev.py`, "ids only, no scores", built with texts) is the
regime 8.2.10 cites. `index_split` stops at the first memory that cannot be built and reports
it; reporting every unbuildable memory would need a second loop (not built, see U14).

**U13. Expected counts.** 8.2.6 and 8.2.4 are written for "1,505 rows per size", "the 282
held-out Category III memories" and `floor(0.05×1505)=75`; 8.2.8 states 19 held-out II-a.
**(addition)** Reading: the first step stops before any score if a count differs. Why: the
rules are written for those denominators, the stop comes before any score exists (as 8.2.10
allows for the sizes), and a different count means the split code differs from what the
amendment assumed. Literal alternative: record only.

**U14. Stops in the first step.** Only "If a memory cannot reach $100N_0$, the run stops
here" is stated. A failed Section 3 check is recorded, not a stop. Only the first unbuildable
memory is named (reuse of `index_split`).

**U15. What the procedure interval reports.** The held-out FRR of the procedure (fit on the
drawn development multiset, apply to the drawn held-out rows): C at 3x, 10x, 30x, 100x with
τ̂_m*, U at all five sizes with τ̂₁*, at α 0.05 and 0.10; 95% percentile intervals, no
decision. O-dev and the deployed margin are development-fitted too, but 8.2.7 names only
"refits $\hat\tau_m$", so they get no procedure interval.

**U16. F4's six cells.** The deployed gap test (k = 20, j = 1, fires iff p ≤ α, undefined p
never fires), held-out I-a at N0, 10x and 100x by α ∈ {0.05, 0.10}; FRR*_b from the same
10,000 draws as every other interval; `FRR* ≤ α` and `p < 1/120` compared exactly as
fractions. Reported beside, no decision: point FRRs at all five sizes with intervals, and the
slope. F4 is computed for all four scorers, BM25 included: Section 8 says "each scorer
separately", and 8.2.6's no-label list for BM25 names "its FRRs, answer rates and F5 reading"
but not F4. The author may prefer BM25's F4 reported without "holds".

**U17. F4's slope.** OLS of logit(FRR_s) on log10(m_s) over the five nominal sizes (1, 3, 10,
30, 100), per α, point and 95% percentile interval over the 10,000 resamples. Why: "slope of
logit FRR on $\log_{10}(N/N_0)$ with a bootstrap interval" (7.7) with N/N0 read as the nominal
factor that names the size (8.2.8: "Size $m$ is the state when the deduplicated count first
reaches $mN_0$"). Alternatives: row-level logistic regression; actual N/N0 per memory.

**U18. F5 at α = 0.10.** Computed with the same 2,000 resamples and reported as secondary;
Claim A reads α = 0.05 only (8.2.1: "$\alpha=0.10$ is secondary and never enters the
verdict"). The own-haystack form is reported beside as its frozen value; no interval for it.

**U19. The 8.2.3 guards at refitted thresholds: stop or record.** 8.2.3 says "If either
fails, the work stops", but for the resample uses the committed text is specific: "At the
resample uses, where it was never computed, the held-out runner checks it before reading
held-out data (8.2.10, Runner guards)", and 8.2.10's guard is the $t_{\mathrm{low}}$ check,
followed by "In the run, the 8.2.3 guards are also recorded at every refitted threshold."
Reading: the stop is guard 5 (t_low exact, every last stored score at or below it, k equal);
at the 2,000 × 2 × 8 refitted uses both guards are computed on every calibration row and
recorded (`guard_failures`, the two maxima), with no stop. Why: guard 5 makes the first
guard hold at every refitted threshold by construction (every τ* ≥ t_low), and the second
guard (d_j < n_q − N0_j) does not depend on the weights, so it equals the full fit's, which
held at the gate. A recorded failure would therefore show a code fault, reported as such
(8.2.10: "if the bug invalidates the run, the result is 'not obtained (protocol
deviation)'"). An earlier draft of this design also froze a digest of the refitted τ* and
stopped on a mismatch; dropped, since guard 5 with the hashed files and unchanged code already
fixes the development side.

**U19a. Where the guard-5 recomputation sits.** 8.2.10 lists the $t_{\mathrm{low}}$ check
after the complement check, and both before "Held-out data are read only after these
checks." The runner keeps that order (guard 4 needs the dataset's ids, so the dataset file is
opened before guard 5, but no held-out entry is read beyond its id and type, U11). The
freeze builder runs the same check once more at build time (`recheck_depth`), which is an
**(addition)**: it prevents writing a freeze that the runner would refuse.

**U20. Hub diagnostic.** "False fires" without a named rule. Reading: C at α = 0.05 (the
rule the claim is about) triggers "reported without those rows"; every other rule's share at
both α is reported beside. "Those rows": every 100x I-a row whose `top_item_sha` is the hub,
fired or not (dropping only fired rows would lower the FRR by construction). This is an extra
report beside the full results, not an exclusion: 8.2.10 says "No question, haystack or row
is excluded after the freeze." "Results" without
them: the 100x readings of every rule with their intervals, and C's FRR component and the two
100x comparisons recomputed, labelled "without hub rows", never changing a label. Ties for
the most frequent item: the share is the same for any of them; all tied items' rows are
dropped.

**U21. Held-out N0 rate on pairs.** "Each frozen threshold" read as: C's τ̂_m for every m
(including U), O-dev at every size, the deployed margin (on s(1)−s(2), which is why s(2) is
stored), and the side rules, at both α. "Rate measured on all eligible held-out pairs" is
reported both pooled over pairs (literal) and question-weighted (the form FRR̂(t;1) targets).

**U22. Growth-law prediction on held-out pairs.** FRR̂ of 8.2.3 on the held-out pairs at the
frozen τ̂₁ for m ∈ {3,10,30,100} (the F5 prediction recomputed), and at C's frozen τ̂_m with
its own m (the counts above every τ̂_m exist for this), both α; counts are exact (counted on
every item). The second guard (d_j < n_q − N0_j) is recorded on these pairs, never a stop.

**U23. 8.2.5 sentence: conflicting directions.** If Δ_margin's interval lies wholly below 0
and deployed-minus-C wholly below 0 at the same size, both direction rules fire. Reading:
report "both directions" with both intervals; no tie-break. "Wholly below/above" means the
95% interval's upper end < 0 / lower end > 0. The readings are computed for every scorer;
the paper's sentence uses bge-small's (it is about the decided claims).

**U24. Band comparisons.** Exact: `Fraction(fires, rows)` against `Fraction("0.025")` and
`Fraction("0.075")`, inclusive, as the gate does. α = 0.10's band [0.05, 0.15] is computed
and reported under `secondary`, never in a label. U at N0 against [0.025, 0.075] as a
transfer check, no decision.

**U25. BM25 "frozen statistics" in the config.** 8.2.8: "computed once per split from that
split's growth pool, at the start of that split's run". So the held-out run uses statistics of
the held-out pool, computed by `bm25_scores` at run start and recorded in the manifest. The
config records the rule (stop-list hash, k1, b, n_ref) and the development statistics (n,
avgdl) for reference only.

**U26. "Nothing should be" embedded in the rerun.** 8.2.9 Rerun step 1 says the cache key
counts show it but sets no stop. Reading: the freeze records `embedded_nothing`; it does not
refuse.

**U27. Untracked files.** Guard 1 is `--untracked-files=no`. **(addition)** The runner also
calls `ensure_code_committed` (no changed or untracked file under `research/abstention`,
results excluded), as the development runner does, because an untracked module could be
imported. Untracked files outside `research/abstention` are outside both checks.

**U28. Quoted 8.2.5 predictions in the config.** They are committed text, not "numbers ...
set on development data", so the "fixed procedures" sentence does not cover them. Reading:
stored as quoted strings with their source, under a separate key, and a test checks each
string occurs in PROPOSAL.md. They never enter a computation.

**U29. Resume.** "Deterministic caches" read as the embedding cache plus per-scorer row and
pair files in `<out>.partial/`, each with its SHA-256 in `state.json`. "Unchanged code" read
as the same HEAD commit. The final folder appears only by atomic rename, so a finished run is
never overwritten and a crashed run never looks finished.

**U30. Post-hoc runs.** 8.2.10: "a corrected rerun is labelled 'post hoc, not
pre-registered'". **(addition)** Reading: if any file under `research/abstention` (results
excluded) differs between the freeze commit and HEAD, the runner refuses unless `--post-hoc`
is given, and then writes that label into the manifest and readings, into a new `--out`.
Literal minimum: record `code_unchanged_since_freeze` only.

**U31. Code after the freeze.** Because of U30, the summary renderer and every helper must be
in the freeze commit; nothing in `research/abstention` may be added between the freeze review
and the run without becoming post hoc.

**U32. Constants: code or config.** The runner uses its code constants and asserts each equals
the config value (seeds, B, alphas, k, j, sizes, bands, specs, stop-list hash, expected
counts). Why: the config is the reviewed authority, and the code is what runs; a mismatch is a
stop before any held-out read.

**U33. Held-out pair columns.** 8.2.8 now names s(1), s(2), the ten counts and `items`;
it does not name `memory_sha` or the pair keys. Reading: `query_id` and `haystack_id` are
kept (the rows must be identifiable), `memory_sha` is kept to match the calibration pair
files ("All see identical memories (`memory_sha`)"), and no other rank is stored. Column
names `above_<alpha key>_m<m>` with the dev stage's alpha keys `0.05`, `0.1`.

**U34. Point estimates.** Computed through the weighted engine with unit weights (one code
path for point and resamples) and cross-checked by test against
`dev_analysis.development_readings`. FRR "on point estimates as in F1–F3" (8.2.6).

**U35. "The freeze-time predictions".** Read as 8.2.5's list "Added at the freeze by fixed
procedures": FRR̂(τ̂₁; m) and the gate's cross-fit values, with the own-haystack form beside
(8.2.10). The gate's cross-fit values stored are each direction's τ̂₁₀, τ̂₁₀₀, rows, fires
and FRR, and the pooled rates.

**U36. "Every τ̂_m at α 0.05 and 0.10".** Includes m = 1 (U), as the dev stage's `c` block
does; C at N0 is U.

**U37. Top-1 ceiling.** On III only (II-a has no answer), every scorer and size, no α,
interval from the same 10,000 resamples. Reported next to the strict rates; it enters no
label.

**U38. F6 and the Step 3–7 readings.** Not computed by the runner (meta-recognition is not
built). Step 3–7 readings, I-b and the Section 7.7 secondary family are computed later from the
committed rows, as 8.2.10 says. The runner commits the rows they need (I-b included).

**U39. Second review [DECISION 12].** Procedural; the runner does not check for an approval.

**U40. Rounding.** None. JSON and CSV floats are written with `repr`, which round-trips; the
freeze's recomputation check is exact equality.

**U41. Which equality outcome the freeze requires.** 8.2.9 Rerun step 3 adds a second stop
("Any other difference or addition is reported and also stops the work. This second stop goes
beyond the author's decision (8.2.14)"), and 8.2.14 says "The author confirms or drops it at
the freeze review." Reading: the builder requires `compare["stop"] is False`, which includes
the second stop, because that is the committed text; it records the must-equal result and the
other differences separately, so if the author drops the second stop the builder's check
narrows to `must_equal.differences == []` by a dated edit and a one-line code change made
before the freeze commit.

**U42. Order of guard 4 and the dataset.** See U11 and U19a: the dataset file is opened for
guard 4 before guard 5 runs; this follows the listed order. The alternative (guard 5 first,
then the dataset) would read no less development data and change nothing else; the listed
order is kept because the task and 8.2.10 give it.
