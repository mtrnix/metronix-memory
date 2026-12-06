# Design (final): Amendment 2 freeze builder and held-out runner

Design only. Nothing here was written into the repository, no held-out question was read,
no dataset loader was imported or called, no experiment `main()` was run, and no encoder
was loaded. Every source read was code, the PROPOSAL, committed development outputs
(`research/abstention/results/amend2_dev/readings.json`, `manifest.json`, `versions.json`)
and design scratch under `docs/research/amendment2/`. One timing run on synthetic data of
real calibration size (`bench/time_tau.py` in this folder, no data read, run with
`PYTHONDONTWRITEBYTECODE=1`) gives the compute figures in section 9.

Spec references are to `docs/research/PROPOSAL.md` at `2d218ad` (HEAD when this final
version was finished; no working-tree change). `2d218ad` adds only the dated result of the
rerun to 8.2.9 and status lines; no rule changed since `e2f0296`. Quotes are verbatim. Since the first draft
(written against `7d0ad8d`), `761a18d` committed the rerun code (stored depth,
`resamples.py`, `amend2_dev_compare.py`) and `e2f0296` added a dated precision to 8.2.9
Rerun step 3 (the full fit's 200 must-equal values at $\alpha=0.05$; F5 at $\alpha=0.10$ of
bge-small and MiniLM may only rise; guard uses keep $t$, $m$ and the second-guard count; the
renamed first-guard count is 0 at every use) and the matching sentence of 8.2.14. The rerun
ran at `e2f0296` and was committed at `2d218ad` (gate passed, equality check passed, $k$
28 / 28 / 25 / 25); its outputs were not read for this design beyond the PROPOSAL's result
note. `critique.md` in this folder lists the points raised against
the first draft; the appendix "Changes after critique" maps each change to its sections.

---

## 0. Ground rules for the implementation

- **New files only.** No existing module changes, so the code that produced the frozen
  numbers (`estimator.py`, `dev_analysis.py`, `rows.py`, `memories.py`, `bm25.py`,
  `resamples.py`, `amend2_dev.py`) is byte-identical in the freeze commit to the rerun
  commit. The freeze builder enforces this (3.2 step 4): it refuses if any existing file
  under the code pathspec was modified, deleted or renamed since the rerun's code commit.
  The only edit to an existing file outside the package is two `Makefile` targets
  (`research-amend2-freeze`, `research-amend2-heldout`).
- Python 3.13, `from __future__ import annotations`, frozen dataclasses, full type hints,
  numpy, functions under 50 lines, files under 800 lines, ruff (99), strict mypy via
  `make research-check`.
- Every random stream is `cell_rng(...)` with the key recorded in the config
  (`stream_keys`). Every draw is `bootstrap_draws`. The procedure draws are
  `resamples.procedure_draws`.
- Every row read back from a CSV is parsed by `heldout_stats.memory_table`, whose boolean
  parser accepts only `"True"` and `"False"`. `amend2_dev._memory_rows` is never given CSV
  rows: it computes `bool(r["top_is_evidence"])`, and `bool("False")` is `True`.
- No guard uses `assert`; every check raises (`RunStopped` or `ValueError`), so `python -O`
  changes nothing.
- Tests use toy data only (`tests/unit/research/abstention_toy_data.py`, fake encoders as in
  `test_amend2_dev_stage.py`). No test imports `benchmarks.longmemeval.scripts.dataset`.
  The runner imports it lazily inside `main()`, as `amend2_dev.main` does, and only after
  every development-only guard has passed (7.6).

---

## 1. Module layout

| File | Kind | Est. lines | Contents |
|---|---|---|---|
| `research/abstention/amendment2/freeze.py` | pure | 300 | config schema constants, canonical JSON and seal, code digest, draw digests, held-out output detection, rerun checks, recomputation checks (frozen values, gate cross-fit, depth), `build_freeze` |
| `research/abstention/experiments/amend2_freeze.py` | IO | 150 | CLI: git and file reads, writes `research/abstention/config/amendment2_frozen.json` |
| `research/abstention/amendment2/chains.py` | pure | 80 | first step: grow every held-out memory's chain, list every unbuildable memory, counts and headroom |
| `research/abstention/amendment2/heldout_pairs.py` | pure | 120 | held-out pair reading (s01, s02, counts above each frozen τ̂_m), FRR̂ from counts, N0 rates on pairs |
| `research/abstention/amendment2/heldout_stats.py` | pure | 480 | strict row parser, weighted resample engine (point = unit weights), bootstrap of 8.2.7, procedure interval and F5 resamples, development side |
| `research/abstention/amendment2/verdicts.py` | pure | 280 | bands, FRR component, F5 outcome, comparisons, Holm, F4, claim labels, replications, role-aware scorer readings, 8.2.5 sentence readings, hub diagnostic |
| `research/abstention/experiments/amend2_heldout.py` | IO | 460 | guards, single-run guard, first step, one scoring pass, outputs, resume, refusal to overwrite, `main()` |
| `research/abstention/experiments/amend2_heldout_report.py` | pure render | 100 | `SUMMARY.md` from `readings.json` (labels first; must be in the freeze commit, see U31) |
| **Total** | | **~1,970** | |

The task names `verdicts.py` as the verdict/statistics module "split further if a file
would pass 800 lines". Verdicts and statistics together would be about 760 lines, close to
the ceiling and over the 50-line-function discipline's comfort; they are split into
`heldout_stats.py` (numbers from rows) and `verdicts.py` (labels from numbers).

### Reuse map (nothing below is reimplemented)

| Need | Reused |
|---|---|
| item table, memories, pairs, unbuilt detection | `amend2_dev.ItemTable`, `amend2_dev.index_split`, `amend2_dev.memory_records` |
| first-step chains (every memory, separately) | `memories.grow`, `memories._own_memories`, `memories.MemoryTooSmall`, `data.memories.foreign_haystacks`, `data.memories.haystack`, `data.memories.CorpusIndex` |
| memory rows (s01..s21, tie rule, `top_item_sha`) | `amend2_dev.score_split` on `dataclasses.replace(split, pairs=())` |
| dense and BM25 scores, cache key counts, frozen BM25 statistics of the held-out pool | `amend2_dev.dense_scores`, `amend2_dev.bm25_scores` |
| Section 3 count | `amend2_dev.section3_check` |
| manifest skeleton | `amend2_dev._manifest` (key `development_questions` replaced by `heldout_questions`, `purpose` replaced; a new dict, nothing mutated) |
| package committed check | `amend2_dev.ensure_code_committed` (stricter than guard 1; see U27) |
| library versions | `amend2_dev._versions` |
| calibration from pair rows | `amend2_dev._calibration` (pair rows hold no boolean, so it is safe on CSV rows) |
| MemoryRows from rows | `dev_analysis.MemoryRows`, built by `heldout_stats.memory_table` from parsed CSV rows; never `amend2_dev._memory_rows` on CSV rows |
| τ̂_m, FRR̂, guards, t_low, k, folds, cross-fit, the b̂ product | `estimator.tau_hat`, `frr_hat`, `guard_report`, `depth_floor`, `stored_depth`, `fold_of`, `gate`, `_survival` |
| frozen values (recheck), frozen thresholds per rule and size, point rates | `dev_analysis.frozen_values`, `dev_analysis.threshold_of`, `dev_analysis.development_readings` (point cross-check), `SIDE_RULES`, `FACTORS`, `SIZES`, `GAP_K`, `GAP_J` |
| procedure draws | `resamples.procedure_draws`, `resamples.development_draws`, `PROCEDURE_RESAMPLES` |
| bootstrap draws, matched rule, percentile interval | `step2_analysis.bootstrap_draws`, `matched_threshold`, `percentile_interval` |
| gap statistic and p | `stats.block_statistic`, `stats.block_pvalue` |
| seeds, files, git revision, environment | `common.cell_rng`, `BASE_SEED`, `write_json`, `write_csv_gz`, `read_csv_gz`, `git_revision`, `environment` |
| encoder specs | `embed.BGE_SMALL`, `MINILM`, `E5_BASE`, `EncoderSpec`, `sentence_transformer_encoder`, `default_device`, `DEFAULT_CACHE` |
| dataset | `data.longmemeval.VARIANT`, `build_corpus`, `development_ids` (inside `main()` only, after guard 5) |
| design-script reference for F5 | `claimA_core.f5_bootstrap` (semantics only: observed and predicted both at the refitted τ̂₁*; percentile 2.5/97.5; fails if the interval excludes 0) |

`amend2_dev.deepen_pairs` is not used by the runner: "Held-out pairs need no stored depth:
per held-out pair, 8.2.8 stores the count of items above each frozen $\hat\tau_m$,
$\hat\tau_1$ included and at both $\alpha$, counted on every item, and `items`." (8.2.14,
gate review). The freeze builder rechecks its outputs with `depth_floor` and `stored_depth`
instead.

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
  "schema": "amendment2-frozen/2",
  "amendment_commit": "<40 hex: last commit touching docs/research/PROPOSAL.md at build time>",
  "proofs_commit": "<40 hex: last commit touching docs/research/PROOFS.md at build time>",   # U48
  "code": {"commit": "<HEAD at build time>", "digest": "<freeze.code_digest at HEAD>"},       # U45
  "rerun": {
    "folder": "research/abstention/results/amend2_dev_rerun",
    "code_commit": manifest.git.commit, "tracked_changes": false,
    "readings_sha256", "manifest_sha256", "compare_sha256", "versions_sha256",
    "gate_passed": true, "equality_check_stop": false,
    "cache_keys": {scorer: [before, after]}, "embedded_nothing": bool,          # U26
    "regression": {"within_tolerance", "max_abs_score_difference", "matched_rows"},  # U48
    "section3": readings.section3,                                              # U48
    "environment": manifest.environment, "libraries": versions.libraries        # U43, U44
  },
  "first_run": {"folder": "research/abstention/results/amend2_dev",
                "commit": "<40 hex, starts 122ab8a>", "readings_sha256"},     # U48
  "dataset": versions.json["dataset"]  (variant, sha256, upstream_ref, question_count),
  "development_ids": {"path": "research/abstention/results/step2/dev_question_ids.txt",
                      "count": 199, "file_sha256": ...},
  "constants": {
    "alphas": ["0.05", "0.1"], "deciding_alpha": "0.05",
    "sizes": ["N0","3x","10x","30x","100x"], "factors": {"N0":1,"3x":3,"10x":10,"30x":30,"100x":100},
    "gap_k": 20, "gap_j": 1,
    "expected_counts": {"heldout_questions": 301, "ia_rows_per_size": 1505,
                        "iii_memories": 282, "ii_a_memories": 19},    # recorded against; not a stop (U13)
    "holm_family": 16, "f4_level": "1/120", "hub_limit": "0.10",
    "scorer_order": ["bge-small","minilm","e5-base","bm25"],
    "stream_keys": {"bge-small":"bge-small","minilm":"minilm","e5-base":"e5-base","bm25":"bm25"},
    "roles": {"bge-small":"decides","minilm":"replication","e5-base":"replication","bm25":"scope"}
  },
  "bands": {
    "frr_component": {"0.05": ["0.025","0.075"], "0.1": ["0.05","0.15"]},
    "u_transfer_n0": ["0.025","0.075"],
    "deployed_margin_sentence": ["0.025","0.075"],
    "gate": ["0.020","0.100"]
  },
  "seeds": {"base_seed": 20261205,
            "bootstrap": ["amend2-bootstrap", "<stream key>"], "bootstrap_resamples": 10000,
            "procedure": ["amend2-procedure", "<stream key>"], "procedure_resamples": 2000,
            "ia": ["step2-ia", "<question_id>"],
            "growth": ["step2-tenfold", "<category>", "<query_id>", "<haystack_id>"]},
  "draw_digests": {"<scorer>": {"bootstrap", "procedure_development", "procedure_heldout"}},  # U44
  "scorers": {
    "<dense name>": {
      "kind": "dense", "spec": asdict(EncoderSpec), "cache_name": spec.cache_name,
      "calibration_pairs": {"path": ".../amend2_dev_rerun/calibration_pairs_<s>.csv.gz",
                            "sha256": ..., "rows": 39316, "questions": 199},
      "development_rows": {"path": ".../amend2_dev_rerun/rows_<s>.csv.gz", "sha256": ...},  # O-dev source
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
              ...same calibration_pairs / development_rows / stored_depth / frozen / gate / guards keys }
  },
  "predictions": {
    "<scorer>": {"f5_u": frozen.f5_prediction, "f5_own_haystack": frozen.f5_own_haystack,
                 "c_cross_fit": {"10x": pooled frr, "100x": pooled frr}}
  },
  "quoted_predictions": [ {"source": "PROPOSAL.md 8.2.5", "rule", "size", "text"} ... ],  # U28
  "content_sha256": "<sha256 of canonical JSON of everything else>"
}
```

`frozen` and `gate_cross_fit` are copied from the rerun's `readings.json` only after the
builder has recomputed them from the hashed files and found them equal (3.1,
`recheck_frozen`, `recheck_gate`), so `dev_analysis.threshold_of(frozen, rule, size, alpha)`
and `development_readings` read `frozen` directly. Keys follow the dev stage: `"0.05"`,
`"0.1"`; factors `"1"`, `"3"`, ...

---

## 3. Piece 1: the freeze builder

### 3.1 `research/abstention/amendment2/freeze.py` (pure)

Constants: `FREEZE_SCHEMA`, `FRR_BANDS`, `U_TRANSFER_BAND`, `SENTENCE_BAND`,
`BOOTSTRAP_RESAMPLES = 10_000`, `BOOTSTRAP_STREAM = "amend2-bootstrap"`,
`PROCEDURE_STREAM = "amend2-procedure"`, `HOLM_FAMILY = 16`, `F4_LEVEL = Fraction(1, 120)`,
`HUB_LIMIT = Fraction(1, 10)`, `EXPECTED_COUNTS`, `ROLES`, `STREAM_KEYS`,
`QUOTED_PREDICTIONS`, `CODE_ROOTS = ("research/abstention/", "benchmarks/longmemeval/scripts/")`,
`CODE_EXCLUDED = ("research/abstention/results/", "research/abstention/config/")`,
`HELDOUT_FOLDER_PREFIX = "research/abstention/results/amend2_heldout"`,
`FIRST_RUN_COMMIT_PREFIX = "122ab8a"`.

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
def code_digest(ls_tree_lines: Sequence[str]) -> str
```
Input: the lines of `git ls-tree -r --full-tree <commit>` (`mode type blob<TAB>path`).
Keeps the entries whose path starts with one of `CODE_ROOTS` and with none of
`CODE_EXCLUDED`, sorts them by path and returns the SHA-256 of the joined lines. The digest
names the code that produces numbers: the package (results and config excluded) and the
dataset loader. Recorded by the builder; compared by the runner (U30) and by resume (U29).
(U45)

```python
def draw_digests(stream_key: str, development: int = 199, heldout: int = 301) -> dict[str, str]
```
**(addition, U44)** SHA-256 of the little-endian int64 bytes of
`bootstrap_draws(heldout, BOOTSTRAP_RESAMPLES, cell_rng(BOOTSTRAP_STREAM, stream_key))` and
of each array of `procedure_draws(stream_key, development, heldout)`. Seeds and counts only;
no data.

```python
def heldout_scores_present(disk: Iterable[str], committed: Iterable[str],
                           resumed: str | None = None) -> list[str]
```
Every path among `disk` and `committed` that names a `rows_*` or `heldout_pairs_*` file in a
folder starting with `HELDOUT_FOLDER_PREFIX`, less the files of `resumed` (the partial folder
being resumed). A folder holding only a first-step stop has no such file. Used by the
runner's single-run guard and by the builder's `--replace` (U43).

```python
def check_rerun(readings: Mapping[str, Any], manifest: Mapping[str, Any],
                compare: Mapping[str, Any]) -> None
```
Raises unless `readings["gate_passed"]`, `readings["all_memories_built"]`, every scorer's
`gate.passed` (which includes `guards_ok` at the full fit and both folds),
`manifest["git"]["tracked_changes"] is False`, `compare["must_equal"]["differences"] == []`
and `compare["stop"] is False` (U41; `amend2_dev_compare.py` at `761a18d` implements the
precision of `e2f0296`). Spec, 8.2.9 Rerun step 4: "The gate rule of step 4 above is applied
to the rerun as written. The work goes on to the freeze only if the gate is passed and the
equality check passes."

```python
def recheck_frozen(cal: Calibration, rows: MemoryRows, frozen: Mapping[str, Any]) -> None
```
`dev_analysis.frozen_values(cal, rows) == frozen`, deep and exact (`==` on floats and on
`not_computed` strings), from the hashed pair file and the hashed development rows file:
C and U at both alphas and every m, the deployed margin, O-dev at every size, bound
inversion, P3-shift, own-haystack, the F5 predictions and the own-haystack form. Raises
with the first differing path. Spec: "Only numbers produced by the fixed procedures may be
set on development data" (8.2.10); this ties every copied number to files whose hashes the
config records (U47). `rows` comes from `heldout_stats.memory_table` (strict parser);
`frozen_values` reads `top` and the cells only.

```python
def recheck_gate(cal: Calibration, rows: MemoryRows, reading: Mapping[str, Any]) -> None
```
`estimator.gate(cal, {s: (rows.query_id[i], rows.top[i, 0]) for s, i in the I-a cells at
10x and 100x})`; its `directions` (each `fit_fold`, `apply_fold`, `fit_questions`, and per
size `m`, `tau`, `rows`, `fires`, `frr`) and `pooled` must equal the rerun's exactly. Spec,
8.2.5: "Added at the freeze by fixed procedures ... the gate's cross-fit values (8.2.9)."
(U47)

```python
def recheck_depth(cal: Calibration, depth: Mapping[str, Any], stream_key: str) -> None
```
`depth_floor(cal, development_draws(stream_key, 199)) == depth["t_low"]`;
`cal.top.shape[1] == depth["k"]`; `cal.top[:, -1].max() <= t_low`; `stored_depth(counts) ==
depth["k"]` where `counts[j] = #{i ≤ k: z_{j,i} > t_low}` (exact because the k-th stored
score is at or below t_low). The runner repeats the first three checks as guard 5 (7.1);
doing them here too means a freeze that would fail that guard is never written. Spec, 8.2.3:
"**How many are stored:** $k$ is the smallest depth, at least 21, at which every
calibration row's $k$-th score is at or below $t_{\mathrm{low}}$." Checked: at $m=1$ the
estimate steps only at weighted $z_{j,1}$ values, so the deeper candidate set leaves every
$\hat\tau_1$ unchanged, and `depth_floor` on the deep pairs equals the value `deepen_pairs`
found on 21 scores.

The runner imports `recheck_depth`, `code_digest`, `draw_digests` and
`heldout_scores_present` from this module.

```python
def scorer_entry(name: str, spec: EncoderSpec | None, reading: Mapping[str, Any],
                 pair_file: HashedFile, rows_file: HashedFile,
                 bm25_stats: Mapping[str, Any] | None) -> dict[str, Any]
```
`HashedFile` is a frozen dataclass `(path: str, sha256: str, rows: int, questions: int)`.
Copies `frozen`, `stored_depth`, gate directions/pooled, guard flags. Spec: as section 2.

```python
def build_freeze(*, readings: Mapping[str, Any], manifest: Mapping[str, Any],
                 versions: Mapping[str, Any], compare: Mapping[str, Any],
                 entries: Mapping[str, Mapping[str, Any]], file_hashes: Mapping[str, str],
                 dev_ids_sha256: str, commits: Mapping[str, str], code: Mapping[str, str],
                 digests: Mapping[str, Mapping[str, str]], rerun_folder: str) -> dict[str, Any]
```
Assembles section 2 and returns `seal(payload)`. Pure; no git, no file reads. `commits`
holds `amendment`, `proofs` and `first_run`.

`QUOTED_PREDICTIONS`: a tuple of `{"rule", "size", "text"}` with `text` copied character for
character from 8.2.5, e.g. `"expected 0.051–0.057"` (C, 10x), `"expected 0.052–0.062"`
(C, 100x), `"0.28–0.33 [SIM]"` (U, 10x), `"0.56–0.71 [SIM]"` (U, 100x), the five answer-rate
rows (`"0.138 [0.091, 0.196]"`, ...), the predicted strict differences
(`"$+0.000$ $[-0.053,+0.063]$"`; a value whose text a line break splits in the PROPOSAL is
stored as two substrings), the deployed-margin FRR predictions `"Predicted: 0.049 and
0.056"`, and the deployed-minus-C predictions (`"$+0.000$ $[-0.066,+0.053]$ and $+0.031$
$[-0.008,+0.063]$"`). Spec, 8.2.13 review: "the predictions of 8.2.5 beside the held-out
readings".

### 3.2 `research/abstention/experiments/amend2_freeze.py` (IO)

```python
CONFIG = REPO_ROOT / "research/abstention/config/amendment2_frozen.json"
RERUN = REPO_ROOT / "research/abstention/results/amend2_dev_rerun"
FIRST_RUN = REPO_ROOT / "research/abstention/results/amend2_dev"
DEV_IDS = REPO_ROOT / "research/abstention/results/step2/dev_question_ids.txt"
PROPOSAL = REPO_ROOT / "docs/research/PROPOSAL.md"
PROOFS = REPO_ROOT / "docs/research/PROOFS.md"

def last_commit(path: str, run: Callable[..., str] = _git) -> str
def check_committed(paths: Sequence[str], run: Callable[..., str] = _git) -> None
def check_unchanged_since(commit: str, run: Callable[..., str] = _git) -> None
def file_sha256(path: Path) -> str
def main(argv: list[str] | None = None) -> None          # --replace
```

`main()` order:
1. If `CONFIG` exists, refuse (`FileExistsError`) unless `--replace` is given and
   `heldout_scores_present` finds no held-out score output on disk or in history (U43). A
   rebuild after held-out scores exist is never allowed.
2. `check_committed([PROPOSAL, PROOFS, RERUN, FIRST_RUN, DEV_IDS, "research/abstention",
   "benchmarks/longmemeval/scripts"])`: `git status --porcelain -- <paths>` empty (untracked
   included) and every rerun file listed by `git ls-files`.
3. `amendment_commit = last_commit("docs/research/PROPOSAL.md")` (U9); `proofs_commit =
   last_commit("docs/research/PROOFS.md")` (8.2.2: "A remark stating this law is added to
   PROOFS.md Section 5 before the freeze."; 8.2.9 step 6); `first_run_commit =
   last_commit("research/abstention/results/amend2_dev")`, which must start with `122ab8a`
   (8.2.9 Rerun step 5: "The first run and its outputs stay committed, unchanged"; 8.2.13
   names `122ab8a`). (U48)
4. Read `readings.json`, `manifest.json`, `versions.json`, `compare.json` of the rerun;
   `check_rerun`. Then `check_unchanged_since(manifest.git.commit)`: that commit is an
   ancestor of HEAD (`git merge-base --is-ancestor`) and `git diff --name-only
   --diff-filter=MDRT <commit> HEAD -- research/abstention
   ':(exclude)research/abstention/results' benchmarks/longmemeval/scripts` is empty, so the
   new modules are additions and the code that produced the frozen numbers is the code the
   runner imports (section 0, U47).
5. Per scorer in `SCORERS` order: `sha256` of `calibration_pairs_<s>.csv.gz` and of
   `rows_<s>.csv.gz`; `cal = amend2_dev._calibration(read_csv_gz(pairs))`; `rows =
   heldout_stats.memory_table(read_csv_gz(rows_file))`; raise unless `cal.questions ==` the
   sorted ids of `DEV_IDS`; `recheck_frozen`; `recheck_gate`; `recheck_depth(cal, depth,
   STREAM_KEYS[s])`; `scorer_entry(...)`.
6. `code = {"commit": HEAD, "digest": code_digest(git ls-tree -r --full-tree HEAD)}`;
   `digests = {s: draw_digests(STREAM_KEYS[s]) for s in SCORERS}`.
7. `build_freeze(...)`; `write_json(CONFIG, config)`.

Development data only. Expected run time: a few minutes per scorer: `depth_floor` is 2,003
`tau_hat` calls at m = 1, about 0.003 s each (section 9), plus one `frozen_values` and one
`gate` call per scorer, each as costly as in the development stage [RSN].

The runner and its tests are committed before the builder runs (step 2); the config is then
committed on its own, so that commit holds the config, the runner and its tests (8.2.10:
"The freeze commit holds ..."). A change asked at the freeze review is a new commit: code
changes first, then `amend2_freeze --replace` rebuilds the config, and the last commit that
changed the config is the freeze (U8). Sequence, as the rerun's result note in 8.2.9 states
it ("The held-out runner is built and committed first. Nothing is frozen and no held-out data
is read before the author's review."): runner, new modules and tests committed; the author's
review; the builder; the config commit; the review of the file (DECISION 12) before the run.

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
`1 − (1/|Q|) Σ_q (1/R_q) Σ_h 1{s1 ≤ t} b_j`. The product is `estimator._survival`
(reused, not restated). Spec, 8.2.10 discussion: "The growth-law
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

def memory_table(rows: Sequence[Mapping[str, str]]) -> MemoryRows
def cells(table: MemoryRows, top_sha: StrArray, clusters: Sequence[str],
          frozen: Mapping[str, Any], size: str, alpha: float,
          keep: BoolArray | None = None) -> SizeCells
```
`memory_table` parses committed rows read back from CSV: scores `float`,
`top_is_evidence` by `{"True": True, "False": False}[value]` (any other string raises
`ValueError`), and returns `dev_analysis.MemoryRows`. It replaces
`amend2_dev._memory_rows` for CSV input, which would read `"False"` as `True` and make
every strict rate equal the plain rate. `cells` builds the three cells from that table
and the frozen masks:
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
def bootstrap_weights(stream_key: str, clusters: int, resamples: int = BOOTSTRAP_RESAMPLES) -> IntArray
```
`bootstrap_draws(clusters, resamples, cell_rng("amend2-bootstrap", stream_key))` turned
into `(B, 301)` multiplicities; `stream_key` is `config.constants.stream_keys[scorer]`. Spec, 8.2.7: "Clusters: the 301 held-out question ids.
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
    guard_failures: int       # uses with an 8.2.3 guard not ok; > 0 stops the run (U19)
    max_rows_last_stored_above: int
    max_rows_d_not_below_other_items: int

def development_side(cal: Calibration, draws: IndexArray, alphas: Sequence[float] = (0.05, 0.10)
                     ) -> DevelopmentSide
```
`w_r = {cal.questions[i]: count}` from `np.bincount(draws[r])`; guards per resample:
`guard_report(cal, [(τ_m*, m) for m>1] + [(τ_1*, m) for m>1])` at both alphas, counted;
the runner stops on any failure before the dataset file is opened
(`guard_resample_uses`, U19).
Spec, 8.2.7 (gate review): "first a $2{,}000\times199$ array of indices into the sorted
development ids, then a $2{,}000\times301$ array of indices into the sorted held-out ids";
8.2.3 stored depth: "the development side of each of the 2,000 procedure resamples of 8.2.7,
which F5 shares"; 8.2.10 runner guards: "In the run, the 8.2.3 guards are also recorded at
every refitted threshold."

```python
def procedure_and_f5(side: DevelopmentSide, heldout_weights: IntArray,
                     ia: Mapping[str, Cell], frozen: Mapping[str, Any]) -> dict[str, Any]
```
`heldout_weights` from the second array of `procedure_draws(stream_key, 199, 301)`, whose
first array must equal the development side's draws (checked). Per alpha:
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
(`dict[float, IntArray]`), so each distinct τ* is scored once. With `keep` (the hub
variant, U20) the observed side drops those rows; the development side is unchanged.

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
def scorer_readings(role: str, numbers: Mapping[str, Any], parts: Mapping[str, Any]
                    ) -> dict[str, Any]
```
Role-aware per-scorer readings. `decides` and `replication`: the numbers plus the parts
with their labels (FRR component met / failed / not met, F5 holds / does not hold with the
side of each failing size, answer-rate component met / not met with each comparison's
`passes`, the secondary α = 0.10 component, the 8.2.5 sentence readings). `scope` (BM25):
numbers only: FRRs with intervals, answer rates with intervals, the four paired
differences with their intervals and Holm-adjusted p, U at N0 as fires/rows/FRR, and the
F5 interval of observed minus predicted per size; no `component`, `passes`, `fails`,
`holds`, band side or sentence key. F4 is kept for every scorer (Section 8: "each scorer
separately"; U16). Spec, 8.2.6: "**BM25 with frozen statistics** is a scope statement:
its FRRs, answer rates and F5 reading are reported with no label."; 8.2.10: "with the
labels of 8.2.6 for bge-small, MiniLM and e5, and with no label for BM25". (U46)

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
def hub_rows(top_sha: StrArray, false_fire: BoolArray, hub: Collection[str]) -> BoolArray
```
`{"false_fires", "hub_sha", "hub_count", "share", "tied": [...], "above_limit": share >
0.10}`; share `None` with no false fire. `hub_rows` marks "those rows": the 100x I-a rows
that are false fires of C at α = 0.05 and whose top item is a hub item (every tied item);
the runner's `keep` is its negation. Spec, 8.2.7: "Per scorer: the share of $100\times$
I-a false fires whose top item (`top_item_sha`) is the single most frequent one. If it is
above 0.10, results are also reported without those rows. The verdict does not change."
(U20)

---

## 7. Piece 2: the runner, `research/abstention/experiments/amend2_heldout.py`

```python
OUT = RESULTS / "amend2_heldout"
CONFIG = REPO_ROOT / "research/abstention/config/amendment2_frozen.json"   # fixed; no option
DEV_IDS = RESULTS / "step2" / "dev_question_ids.txt"
SCORERS = amend2_dev.SCORERS              # same order: bge-small, minilm, e5-base, bm25

class RunStopped(RuntimeError): ...       # a stop the PROPOSAL names; written to the manifest
```

### 7.1 Guards (8.2.10)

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
`freeze_commit`: `git log -1 --format=%H -- research/abstention/config/amendment2_frozen.json`,
the last commit that changed the config (U8). That commit must also hold this runner,
`chains.py`, `heldout_pairs.py`, `heldout_stats.py`, `verdicts.py`, `freeze.py`, the report
renderer and their tests (`git cat-file -e <freeze>:<path>`). `guard_ancestors`: `git
merge-base --is-ancestor <c> HEAD` for both. Spec: "The amendment and freeze commits are
ancestors of HEAD." (U8, U9)

```python
def guard_config(raw_bytes: bytes, freeze: str, run: Callable[..., bytes] = _git_bytes) -> Mapping[str, Any]
```
`raw_bytes` are read from the fixed `CONFIG` path (the runner has no `--config` option) and
must equal `git cat-file blob <freeze>:research/abstention/config/amendment2_frozen.json`
byte for byte; then `verify_seal(json.loads(raw_bytes))`; every code constant the config
records equals the config (encoder specs via `asdict`, `stop_list_sha()`, `BASE_SEED`,
seeds, B, alphas, k, j, sizes, bands, expected counts, `stream_keys` equal to the scorer
names); `file_sha256` of `DEV_IDS` and of each `calibration_pairs` file equals the config;
**(addition, U44)** `draw_digests(stream_keys[s])` equals the config's for every scorer.
Spec: "The config hash matches." (U10)

```python
def guard_code(config: Mapping[str, Any], post_hoc: bool, run: Callable[..., str] = _git) -> str
```
`code_digest(git ls-tree -r --full-tree HEAD)` against `config["code"]["digest"]`: equal
gives the label "pre-registered"; different stops unless `--post-hoc`, which gives "post
hoc, not pre-registered" (U30, U45).

```python
def guard_single_run(results: Path, out: Path, resuming: bool, post_hoc: bool,
                     run: Callable[..., str] = _git) -> None
```
Calls `freeze.heldout_scores_present(disk, committed, resumed)`: `disk` lists the files of
every folder under `results` whose name starts with `amend2_heldout` (the partial folder of
this run left out while it is resumed under U29); `committed` is `git log --format=
--name-only -- ':(glob)research/abstention/results/amend2_heldout*/**'`. If any held-out
score output exists, the run stops unless `--post-hoc`. Spec, 7.2: "The run of Section
8.2.10 is the only read of held-out LongMemEval in this study"; 8.2.10: "the single held-out
run", "a corrected rerun is labelled 'post hoc, not pre-registered'", and, after a
first-step stop, "this is not a read of held-out scores". (U43)

```python
def load_calibrations(config: Mapping[str, Any], dev_ids: Sequence[str]) -> dict[str, Calibration]
def guard_depth(config: Mapping[str, Any], calibrations: Mapping[str, Calibration]) -> None
```
Guard 5. `load_calibrations` reads each calibration file whose SHA-256 guard 3 checked
(`amend2_dev._calibration`) and raises unless `cal.questions` equals the 199 sorted ids of
`DEV_IDS`. `guard_depth` calls `freeze.recheck_depth(cal, config.scorers[s].stored_depth,
config.constants.stream_keys[s])` for every scorer and raises `RunStopped` on any
difference: `depth_floor` over the full fit, both folds and `development_draws(key, 199)`
must equal the frozen `t_low` exactly, every row's last stored score must be at or below
it, and the column count must equal the frozen `k`. Development data only; the dataset file
has not been opened. Spec, 8.2.10 (gate review): "from the frozen development calibration
pairs (file hashes in the freeze) and the development side of the procedure draws of 8.2.7,
drawn with the scorer keys recorded in the freeze (`bge-small`, `minilm`, `e5-base`,
`bm25`), the smallest $\hat\tau_1$ at $\alpha=0.10$ over the full fit, the two folds and the
2,000 resamples equals the frozen $t_{\mathrm{low}}$ exactly, and every calibration row's
last stored score is at or below it. Otherwise the run stops."; 8.2.14: "the held-out runner
checks $t_{\mathrm{low}}$ and the stored depth before reading held-out data".

```python
def development_sides(calibrations: Mapping[str, Calibration], keys: Mapping[str, str]
                      ) -> dict[str, DevelopmentSide]
def guard_resample_uses(sides: Mapping[str, DevelopmentSide]) -> None
```
`development_side(cal, development_draws(key, 199))` per scorer. `guard_resample_uses`
raises `RunStopped` if any of a scorer's 2,000 × 2 × 8 refitted uses fails either 8.2.3
guard; the counts go to the readings either way. Computed after guard 5 and before the
dataset file is opened, since it needs development data only. Spec, 8.2.3: "If either
fails, the work stops (8.2.9)" and "At the resample uses, where it was never computed, the
held-out runner checks it before reading held-out data (8.2.10, Runner guards)"; 8.2.10:
"In the run, the 8.2.3 guards are also recorded at every refitted threshold." (U19)

```python
def heldout_ids(all_ids: Sequence[str], dev_ids: Sequence[str], expected: int = 301) -> tuple[str, ...]
```
Guard 4, the one check that needs the dataset file. Sorted complement; raises `RunStopped`
unless `len(dev_ids) == 199`, `set(dev_ids) ⊂ set(all_ids)` and the complement has
`expected` ids. Spec: "The held-out ids are the complement of the development list,
asserted to be 301." and 8.2.8: "Held-out: the other 301 ids, computed as the complement at
run time and asserted to be 301." (U11)

### 7.2 First step

```python
# research/abstention/amendment2/chains.py
@dataclass(frozen=True)
class ChainReport:
    unbuildable: tuple[str, ...]          # every memory that cannot reach 100x; every question
                                          # with fewer than 5 eligible foreign haystacks
    counts: Mapping[str, int]             # memories per category, I-a rows per size
    min_headroom: float                   # pool sessions / sessions added at 100x, minimum
    pairs: int                            # eligible held-out pairs at N0

def chain_report(corpus: Corpus, ids: Sequence[str]) -> ChainReport
```
Grows every held-out memory's chain separately: per id, `foreign_haystacks(index, qid, ids)`
(its `ValueError` for fewer than 5 eligible haystacks is recorded as that question's
unbuildable I-a memories), `grow(...)` per I-a target, and `list(_own_memories(index,
question))` for I-b and III or II-a, each in its own `try`/`except MemoryTooSmall`. Nothing
is embedded or scored. Spec, 8.2.10: "build every held-out memory's session chain from ids
alone" and "If a memory cannot reach $100N_0$, the run stops here, before any score exists.
A dated amendment may then change the sizes or the pool". (U12, U14)

```python
def first_step(corpus: Corpus, ids: Sequence[str], raw: Sequence[Mapping[str, Any]],
               dev_session_ids: frozenset[str], expected: Mapping[str, int]
               ) -> tuple[ItemTable, Split, dict[str, Any]]
```
`report = chain_report(corpus, ids)`; `section3_check(raw, ids)`; sessions shared with the
development split (`len(set(corpus.sessions) & dev_session_ids)`); the counts recorded
beside `expected`, never a stop (U13). If `report.unbuildable` is non-empty, raises
`RunStopped("first step", report)` naming every unbuildable memory. Otherwise `table =
ItemTable.build(corpus)`; `split = index_split(corpus, ids, table)` (it cannot fail now, and
raises `RunStopped` if `split.unbuilt` anyway). No scorer is constructed before it returns.
Spec, 8.2.10: "First, before any text is embedded or scored: build every held-out memory's
session chain from ids alone; count the held-out questions with no flagged `has_answer`
turn, and check that each id ends in `_abs` (Section 3); record both in the manifest. If a
memory cannot reach $100N_0$, the run stops here, before any score exists."; "A memory that
cannot be built stops the run." (U12, U13, U14)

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
`table = memory_table(rows)` (strict parser, section 0); `key =
config.constants.stream_keys[name]`. Per alpha and size: `cells` → `resample(cells,
bootstrap_weights(key, 301))` → `summarize`. Then: top-1 ceiling per size; the four
comparisons (α 0.05; `strict/C − strict/<b>_matched` at 10x, 100x); deployed-minus-C at 10x,
100x; FRR component (0.05) and secondary band (0.10); U at N0 against `[0.025,0.075]`; F4
(six cells, slope at both alphas over five sizes); `procedure_and_f5(side,
procedure_draws(key, 199, 301)[1] as weights, ...)`; `f5_outcome` per alpha; hub (C at 0.05
at 100x; every rule's share beside) and, if above the limit, every reading that uses 100x
I-a rows again with `keep` dropping "those rows" (U20): the 100x readings of every rule at
both α with intervals, O-ho and the matched thresholds refitted, the two 100x comparisons,
C's FRR component, F4's two 100x cells and the slope, F5's 100x observed side and the
procedure interval at 100x, all labelled "without hub rows" and never changing a label;
`n0_rates`, `growth_law_on_pairs`; frozen predictions and quoted predictions beside;
`scorer_readings(role, ...)` shapes the result (U46). Spec, 8.2.10: "Verdicts are computed by
code."; 8.2.13: Steps 3–7 "are computed from the committed rows".

```python
def analyse(config: Mapping[str, Any], per_scorer: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]
```
Holm over the 16 `p_one_sided` values, `labels(...)`, `sentence_readings` for the three
labelled scorers (bge-small's is the one the paper uses; none for BM25, U46).

### 7.5 Outputs, resume, refusal

```python
def refuse_existing(out: Path) -> None
def partial_dir(out: Path) -> Path                                   # out.with_name(out.name + ".partial")
def resume_state(partial: Path, code: str, config_sha: str, dataset_sha: str) -> dict[str, Any]
def write_atomic_csv(path: Path, rows: Sequence[Row]) -> str          # tmp + rename; returns sha256
def finish(partial: Path, out: Path) -> None                          # os.replace(partial, out)
```
`refuse_existing`: `FileExistsError` if `out` exists. Work goes to `<out>.partial/` with
`state.json = {"code_digest", "config_sha256", "dataset_sha256", "files": {name: sha256},
"scoring": {scorer: info}}`, where `info` is each finished scorer's timing, cache key counts
and BM25 statistics. On a restart, `resume_state` refuses unless the code digest, config and
dataset match ("with unchanged code"; a docs-only commit does not block a resume), then
reuses every file whose sha matches; the embedding cache supplies vectors. A refused resume
leaves the partial folder in place: the runner never deletes it, it counts as an earlier
held-out output (U43), and it is committed and reported ("the original outputs are kept and
reported"). Spec, 8.2.10: "A crash may be resumed from deterministic caches, with unchanged
code." (U29)

```python
def run_heldout(*, config: Mapping[str, Any], calibrations: Mapping[str, Calibration],
                sides: Mapping[str, DevelopmentSide], dev_ids: Sequence[str],
                load_raw: Callable[[], Sequence[Mapping[str, Any]]],
                out: Path, cache: Path, scorers: Mapping[str, EncoderSpec | None],
                encode_for: Callable[[EncoderSpec], Encode], code: str, label: str,
                device: str) -> dict[str, Any]
```
Everything after the development-only guards, injectable for toy tests. `load_raw` is
called once, as its first action; guard 4 follows.

### 7.6 Order of operations in `main()`

```text
main(argv):
  0. args: --out (default results/amend2_heldout), --cache (DEFAULT_CACHE), --post-hoc   (no --config)
     refuse_existing(out)                                     # nothing overwritten
  1. guard_clean_tree()                                       # 8.2.10 guard 1 (+ package committed)
  2. raw_bytes = CONFIG.read_bytes(); config = json.loads(raw_bytes)
     freeze = freeze_commit(); guard_ancestors(config["amendment_commit"], freeze)   # guard 2
  3. guard_config(raw_bytes, freeze)                          # guard 3: bytes = freeze blob, seal,
                                                              #   constants, file hashes, draw digests
     label = guard_code(config, --post-hoc)                   # U30, U45
     guard_single_run(RESULTS, out, resuming, --post-hoc)     # U43
  4. dev = DEV_IDS lines (199; hash checked in 3)
     calibrations = load_calibrations(config, dev)            # development data
     guard_depth(config, calibrations)                        # guard 5: t_low exact, last stored <= t_low, k
     sides = development_sides(calibrations, stream_keys)     # dev side of the 2,000 draws
     guard_resample_uses(sides)                               # 8.2.3 guards at every refitted use (U19)
  5. from benchmarks.longmemeval.scripts import dataset       # lazy import, only here
     raw = dataset.load_dataset(VARIANT)                      # first opening of the dataset file;
                                                              #   sha verified by the loader
     if development_ids(raw) != tuple(dev): raise RunStopped  # ids and question types only
     ids = heldout_ids([e["question_id"] for e in raw], dev, 301)   # guard 4
  6. heldout_raw = [e for e in raw if e["question_id"] in set(ids)]   # held-out data read from here on
     dev_sessions = {sid for e in raw if e["question_id"] in set(dev) for sid in e["haystack_session_ids"]}
     corpus = build_corpus(heldout_raw, frozenset(ids))
  7. first_step(...) -> manifest (first_step block) and memories.csv.gz into <out>.partial
     on RunStopped("first step"): write the manifest with "stopped" and every unbuildable
     memory into <out>.partial, finish(partial, out), exit non-zero; no score exists
  8. for name, spec in SCORERS (resume skips finished files):
        thresholds = pair_thresholds(config.scorers[name].frozen)
        rows, pairs, info = score_scorer(...); write rows_<name>, heldout_pairs_<name>;
        record info in state.json
  9. for name: rows, pairs = read_csv_gz(...)  (read back; rows parsed by memory_table)
        per_scorer[name] = analyse_scorer(...)
 10. readings = analyse(config, per_scorer)
 11. write readings.json, manifest.json (first step, scoring, cache keys, freeze and amendment
     commits, config sha, code digest, label, git_revision, environment, and the rerun's
     environment and libraries beside this run's), versions.json, SUMMARY.md
 12. finish(partial, out)
```

Every guard of 8.2.10 but the complement, the code check, the single-run guard, the
development side and its guard check precede the first opening of the dataset file. Guard 4
(the complement) is the one check that needs that file, so it runs last, and only
`question_id` and `question_type` of each entry are read until it has passed. 8.2.10 lists
the checks without fixing their execution order; it fixes that "Held-out data are read only
after these checks" (U42).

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
  "config_sha256", "freeze_commit", "amendment_commit", "code_digest",
  "labels": {claim_a, claim_b, replications, scope},          # verdicts.labels
  "holm": {"<scorer>/<margin|gap>/<10x|100x>": adjusted p}  (16 entries),
  "scorers": {
    "<s>": {
      "role": "decides" | "replication" | "scope",
      "sizes": {"0.05"|"0.1": {"N0".."100x": summarize(...)}},
      "top1_ceiling": {"N0".."100x": {point, ci_low, ci_high}},
      "comparisons": {"margin/10x", "margin/100x", "gap/10x", "gap/100x"},  # point, interval, p;
                                                                          #   "passes" unless scope
      "answer_rate_component": "met" | "not met",                         # unless scope
      "frr_points": {"0.05"|"0.1": {"10x"|"100x": {fires, rows, frr}}},    # every scorer
      "frr_component": {"0.05": {sides, component}, "secondary_0.1": {sides, component}},
                                                                          # unless scope
      "u_transfer_n0": {fires, rows, frr, side},                          # no side for scope
      "f5": {"0.05": {sizes: {observed, predicted, own_haystack, band, fails, side}, holds},
             "0.1": {... secondary}},                                      # scope: band per size only
      "procedure_interval": {"0.05"|"0.1": {"C": {m: ci}, "U": {size: ci}}},
      "procedure_guards": {guard_failures, max_rows_last_stored_above, max_rows_d_not_below_other_items},
      "f4": {"cells", "holds", "point_frr": {size: ci}, "slope": {"0.05"|"0.1": {point, ci, undefined}}},
      "hub": {...}, "without_hub": {...} | null,
      "sentence": {...},                                                  # unless scope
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
- First step: `chain_report` grows every chain once before `index_split` grows them
  again; about the cost of the development feasibility pass, minutes [RSN].
- Freeze builder: one `frozen_values` and one `gate` call per scorer besides
  `recheck_depth`, as in the development stage [RSN]. Draw digests: 2,000 × 500 and
  10,000 × 301 integers per scorer, well under a second [RSN].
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
7. `test_recheck_frozen_passes_on_values_computed_from_the_same_pairs_and_rows` and
   `test_recheck_frozen_fails_when_one_threshold_differs_in_the_last_bit`
   (`np.nextafter`), for a C threshold, an O-dev threshold, a side rule and a
   `not_computed` entry.
7a. `test_recheck_gate_reproduces_the_cross_fit_values_and_fails_on_a_changed_fire_count`.
8. `test_recheck_depth_recovers_k_from_the_stored_scores_by_hand` — toy calibration where
   the hand-computed largest count above t_low is 23 → k = 24; and 21 when all counts ≤ 20.
9. `test_band_limits_are_exact_fractions_of_8_2_6` — `Fraction("0.025") == Fraction(1, 40)`.
10. `test_quoted_predictions_appear_verbatim_in_the_proposal` — reads `PROPOSAL.md` text,
    each `text` is a substring (data-free).
11. `test_freeze_refuses_to_overwrite_an_existing_config` (tmp_path, fake git).
12. `test_amendment_commit_is_the_last_commit_touching_the_proposal` (fake git runner
    asserting the exact argv).
13. `test_builder_refuses_when_a_package_file_changed_since_the_rerun_commit` (fake git:
    one `M` line refuses; only `A` lines pass).
14. `test_builder_refuses_when_the_first_run_folder_changed_after_122ab8a`.
15. `test_builder_records_the_proofs_commit_and_refuses_a_dirty_proofs_file`.
16. `test_code_digest_ignores_results_and_config_and_covers_the_dataset_loader`.
17. `test_draw_digests_change_with_the_stream_key_and_not_between_calls`.
18. `test_replace_refuses_once_any_heldout_score_output_exists`.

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
17. `test_development_side_counts_guard_failures_at_every_refitted_threshold` — toy
    calibration built with one row whose last stored score is above every τ₁* →
    `guard_failures` counts every use (the stop is the runner's; runner test 9e).
18. `test_memory_table_reads_false_as_false_so_strict_differs_from_plain` — CSV round trip
    of toy rows with `top_is_evidence` `"False"` on a fired III row.
19. `test_memory_table_refuses_an_unknown_flag_string`.
20. `test_bootstrap_and_procedure_streams_use_the_recorded_stream_key`.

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
10. `test_scope_scorer_readings_hold_numbers_only_and_there_is_no_combined_label` — key
    audit: no `component`, `passes`, `fails`, `holds`, band side or `sentence` under BM25;
    F4 present.
11. `test_holm_adjusts_by_hand_and_needs_sixteen` — `[0.005, 0.01, 0.03, 0.04]` with family
    4 → `[0.02, 0.03, 0.06, 0.06]`; 15 values raise for family 16.
12. `test_f4_holds_if_any_cell_is_below_0_05_over_6` — `1/120` exactly does not hold.
13. `test_sentence_direction_rules_per_size` — the four cases plus "both directions".
14. `test_sentence_is_not_used_at_a_size_where_delta_margin_passes`.
15. `test_hub_share_by_hand_with_ties_and_none_without_false_fires`.
16. `test_hub_rows_are_only_the_false_fires_whose_top_item_is_a_hub_item`.

### `tests/unit/research/test_amend2_heldout_runner.py` (toy corpus, fake encoder, fake git)
1. `test_guard_refuses_tracked_changes`.
2. `test_guard_refuses_untracked_package_files`.
3. `test_freeze_commit_is_the_last_commit_changing_the_config_and_must_hold_the_runner`.
4. `test_guard_refuses_when_the_freeze_or_amendment_commit_is_not_an_ancestor`.
5. `test_guard_refuses_a_config_whose_seal_differs_or_whose_bytes_differ_from_the_freeze_blob`.
5a. `test_runner_parser_has_no_config_option`.
6. `test_guard_refuses_when_a_code_constant_differs_from_the_config` (e.g. B).
7. `test_guard_refuses_when_a_calibration_file_hash_differs`.
7a. `test_guard_refuses_when_a_draw_digest_differs`.
8. `test_dataset_is_not_loaded_when_any_development_only_guard_fails` — spy `load_raw` never
   called for a failure of guard 1, 2, 3 or 5, the code check, the single-run guard or the
   resample-use guard.
9. `test_heldout_ids_are_the_sorted_complement_and_must_number_the_expected_count`.
9a. `test_guard_depth_stops_when_recomputed_t_low_differs_from_the_freeze` — frozen
    `t_low` moved by one ulp.
9b. `test_guard_depth_stops_when_a_last_stored_score_is_above_t_low`.
9c. `test_guard_depth_draws_with_the_scorer_keys_recorded_in_the_freeze` — a config with a
    different key gives a different floor on toy data and stops.
9d. `test_no_heldout_corpus_is_built_when_guard_depth_stops` — spy `build_corpus`.
9e. `test_a_guard_failure_at_a_refitted_use_stops_before_the_dataset_is_opened`.
9f. `test_development_ids_mismatch_raises_under_python_O` — run in a subprocess with `-O`;
    no `assert` in the guard path.
10. `test_no_heldout_entry_is_read_before_the_complement_check` — entries wrapped in a
    Mapping that raises on any key but `question_id`/`question_type` until the check passed.
11. `test_first_step_lists_every_unbuildable_memory_and_stops_before_any_score` — toy corpus
    with two memories that cannot reach 100x and one question with four eligible foreign
    haystacks; spy encoder and BM25 never called; the manifest names all three.
12. `test_first_step_records_section3_chain_counts_and_shared_sessions`.
12a. `test_first_step_counts_differing_from_expected_are_recorded_not_a_stop`.
13. `test_one_pass_writes_rows_and_heldout_pairs_for_every_scorer`.
14. `test_heldout_pairs_hold_s01_s02_items_sha_and_ten_counts`.
15. `test_outputs_hold_no_item_text` — scan every written file for toy texts.
16. `test_runner_refuses_to_overwrite_existing_outputs`.
17. `test_resume_reuses_finished_files_after_a_docs_commit_and_refuses_after_a_code_change`.
17a. `test_refused_resume_keeps_the_partial_folder`.
18. `test_changed_code_digest_needs_post_hoc_and_is_labelled_so`.
18a. `test_single_run_guard_refuses_after_heldout_scores_on_disk_or_in_history_unless_post_hoc`.
18b. `test_single_run_guard_allows_a_first_step_stop_folder_and_the_partial_being_resumed`.
19. `test_readings_are_computed_from_the_rows_read_back_from_disk` — tamper a written row,
    reading changes accordingly; a `"False"` evidence flag stays false.
20. `test_summary_lists_claim_a_and_claim_b_separately_with_no_overall_verdict`.
21. `test_hub_variant_recomputes_every_reading_that_uses_100x_ia_rows_and_changes_no_label`.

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

**U8. How the runner identifies its own freeze commit.** The last commit that changed
`research/abstention/config/amendment2_frozen.json` (`git log -1 --format=%H -- <path>`),
which must also hold the runner, the new modules and their tests. The config cannot name its
own commit. A change asked at the freeze review (DECISION 12) is then a new commit: code
first, then the config rebuilt with `--replace`, which is allowed only while no held-out
score output exists (U43). The first draft took the single commit that added the config;
that left no path for a review change but a rewritten commit, and a code change asked at
review made the run post hoc. A config or code change after held-out scores exist cannot
pass as pre-registered: the single-run guard (U43) then needs `--post-hoc`, and the code
digest (U45) binds the config to the code it was built with.

**U9. How the amendment commit is identified.** The freeze builder records the last commit
that touched `docs/research/PROPOSAL.md` at build time and requires the file to be clean, so
the recorded commit holds every dated edit, the gate review included. The runner checks
`merge-base --is-ancestor`. The original amendment (`d3cdc08`) and the review (`1cf698f`) are
its ancestors. Not checked: whether PROPOSAL.md changed after the amendment commit; the
manifest records it (`proposal_changed_since_amendment`).

**U10. What "the config hash matches" compares.** Two checks: the self-seal (`content_sha256`
over canonical JSON of the other keys) and byte equality of the bytes the runner read from the
fixed path (there is no `--config` option) with the config blob at the freeze commit. Why: the seal alone only proves internal consistency; the blob check ties it to
the reviewed freeze. Alternative: a hash constant in the runner source, committed with the
config. Not chosen, because it ties code to data and changes the runner after any rebuild.

**U11. Guard 4 needs the dataset file.** "Held-out data are read only after these checks",
but the complement needs every question id. Reading: the dataset file is opened only after
every other guard, the development side and its guard check have passed (U42); the verified
file is then loaded and, until guard 4 passes, only `question_id` and `question_type` of
each entry are read (the latter for `development_ids`, to confirm it equals the committed
list; a mismatch raises, no `assert`). Test 10 of the runner suite enforces the key
restriction, test 8 the order. Guard 4 also checks that the committed list has 199 ids.

**U12. "Build every held-out memory's session chain from ids alone."** Deduplication, the
eligibility of foreign haystacks and the forbidden sessions need turn texts and flags.
Reading: texts are read and compared but nothing is embedded or scored. Why: the development
precedent (`data_eng/feasibility_dev.py`, "ids only, no scores", built with texts) is the
regime 8.2.10 cites. "Every" is read literally: `chains.chain_report` grows every memory's
chain separately and lists every memory that cannot reach $100N_0$, including the I-a
memories of a question with fewer than 5 eligible foreign haystacks (`foreign_haystacks`
raises `ValueError` there, which `index_split` would not catch); the run then stops with the
full list, which a dated amendment changing "the sizes or the pool" needs. `index_split`
runs only after the report is clean.

**U13. Expected counts.** 8.2.6 and 8.2.4 are written for "1,505 rows per size", "the 282
held-out Category III memories" and `floor(0.05×1505)=75`; 8.2.8 states 19 held-out II-a.
Reading (literal): the counts are recorded beside the expected values and are not a stop.
The only first-step stop is the one 8.2.10 names, an unbuildable memory. Once guard 4 has
passed, the III and II-a counts follow from the ids, and the I-a count can fall short of
1,505 only through an unbuildable memory, which already stops the run (U12). The first draft
stopped on any differing count; that addition is listed for the author at the freeze review.

**U14. Stops in the first step.** Only "If a memory cannot reach $100N_0$, the run stops
here" and "A memory that cannot be built stops the run" are stated. A failed Section 3 check
is recorded, not a stop. Every unbuildable memory is named (U12).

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

**U19. The 8.2.3 guards at refitted thresholds: stop and record.** 8.2.3 says "If either
fails, the work stops" and, for the resample uses, "At the resample uses, where it was never
computed, the held-out runner checks it before reading held-out data (8.2.10, Runner
guards)"; 8.2.10 adds the $t_{\mathrm{low}}$ guard and "In the run, the 8.2.3 guards are also
recorded at every refitted threshold." Reading (literal): at the 2,000 × 2 × 8 refitted uses
both guards are computed on every calibration row before the dataset file is opened; any
failure stops the run (`guard_resample_uses`), and the counts (`guard_failures`, the two
maxima) are recorded either way. Guard 5 makes the first guard hold at every refitted use by
construction (every τ* ≥ t_low), and the second guard (d_j < n_q − N0_j) does not depend on
the weights, so it equals the full fit's, which held at the gate; a stop here would show a
code fault, before any held-out read. The first draft recorded without stopping.

**U19a. Where the guard-5 recomputation sits.** Guard 5, the development side and its guard
check run before the dataset file is opened (U42). The freeze builder runs the same depth
check once more at build time (`recheck_depth`), which is an **(addition)**: it prevents
writing a freeze that the runner would refuse.

**U20. Hub diagnostic.** "False fires" without a named rule. Reading: C at α = 0.05 (the
rule the claim is about) triggers "reported without those rows"; every other rule's share at
both α is reported beside. "Those rows" (literal): the 100x I-a rows that are C's false fires
at α = 0.05 and whose `top_item_sha` is the hub item, the antecedent of "those rows" in
8.2.7. "Results" without them: every reading that uses 100x I-a rows, with intervals (the
100x FRRs of every rule at both α, O-ho and the matched thresholds refitted, the two 100x
comparisons, C's FRR component, F4's 100x cells and slope, F5's 100x observed side, the
procedure interval at 100x), labelled "without hub rows", never changing a label. This is an
extra report beside the full results, not an exclusion: 8.2.10 says "No question, haystack or
row is excluded after the freeze." Ties for the most frequent item: the share is the same for
any of them; the false fires of every tied item are dropped. Alternative for the author at
the freeze review (the first draft's reading): drop every 100x I-a row whose top item is the
hub, fired or not, because dropping only fired rows lowers C's FRR by construction.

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
95% interval's upper end < 0 / lower end > 0. The readings are computed for the three
labelled scorers (none for BM25, U46); the paper's sentence uses bge-small's (it is about the decided claims).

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
literally as the same code digest (U45), config and dataset, not the same HEAD commit: a
docs-only commit does not block a resume. The final folder appears only by atomic rename, so
a finished run is never overwritten and a crashed run never looks finished. A refused resume
keeps the partial folder; it is committed and reported (8.2.10: "the original outputs are
kept and reported"), and any later run is post hoc (U43).

**U30. Post-hoc runs.** 8.2.10: "a corrected rerun is labelled 'post hoc, not
pre-registered'". **(addition)** Reading: if the code digest at HEAD (U45) differs from the
one the config records, the runner refuses unless `--post-hoc` is given, and then writes
that label into the manifest and readings, into a new `--out`. The same flag is needed after
any earlier held-out score output (U43). Literal minimum: record `code_unchanged_since_freeze`
only.

**U31. Code after the freeze.** Because of U30 and U45, the summary renderer and every helper
must be in the code the config was built against; nothing under `research/abstention`
(results and config excluded) or `benchmarks/longmemeval/scripts` may change between the
build and the run without a rebuilt config (before any held-out score) or the post-hoc label
(after).

**U32. Constants: code or config.** The runner uses its code constants and asserts each equals
the config value (seeds, stream keys, B, alphas, k, j, sizes, bands, specs, stop-list
hash, expected counts), each by an explicit check that raises. Why: the config is the reviewed authority, and the code is what runs; a mismatch is a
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
beyond the author's decision (8.2.14)"), made precise at `e2f0296` before the rerun (the full
fit's 200 must-equal values at $\alpha=0.05$; F5 at $\alpha=0.10$ of bge-small and MiniLM only
upward; guard uses keep $t$, $m$ and the second-guard count; the renamed count 0 at every use),
and 8.2.14 says "The author confirms or drops it at the freeze review." Reading: the builder
requires `compare["stop"] is False`, which includes the second stop with its precision
(implemented in `amend2_dev_compare.py` at `761a18d`), because that is the committed text; it
records the must-equal result and the other differences separately, so if the author drops the
second stop the builder's check narrows to `must_equal.differences == []` by a dated edit and a
one-line code change made before the config is built.

**U42. Order of guard 4 and the dataset.** 8.2.10 lists the checks (clean tree, ancestors,
config hash, complement, $t_{\mathrm{low}}$) and then fixes one order: "Held-out data are
read only after these checks." It does not fix the order of the checks among themselves.
Guard 5 needs development files only; guard 4 needs the dataset file, which holds every
held-out question and haystack. Reading: guards 1-3, the code check, the single-run guard,
guard 5, the development side and its guard check all run before the dataset file is opened;
guard 4 runs last, reading ids and question types only. The first draft opened the dataset at
guard 4, before guard 5, following the order of the list; a failing guard 5 would then have
stopped a run that had already loaded held-out text.

**U43. One held-out run (single-run guard).** 7.2: "The run of Section 8.2.10 is the only read
of held-out LongMemEval in this study"; 8.2.10 is titled "the single held-out run" and labels
a corrected rerun post hoc. Reading: before any held-out read, the runner looks for earlier
held-out score outputs (`rows_*` or `heldout_pairs_*` files in any
`research/abstention/results/amend2_heldout*` folder) on disk and in every commit reachable
from HEAD. If one exists, the run stops unless `--post-hoc`. Exempt: the partial folder of
this run while it is resumed under U29, and a folder holding only a first-step stop (8.2.10:
"this is not a read of held-out scores"). The freeze builder's `--replace` refuses on the same
test. Why: refusing one `--out` only would let a second run into another folder, after the
first run's results were seen, carry the label "pre-registered"; in a changed environment
(NumPy streams, encoder libraries, device) its numbers could differ.

**U44. Draw digests (addition).** The config records SHA-256 digests of the 10,000 × 301
bootstrap draws and of both arrays of the procedure draws, per stream key; the runner
recomputes them in guard 3 and stops on a mismatch, before any held-out read. They follow
from the seeds and the counts 199 and 301 alone. Why: guard 5 pins only the development side
of the procedure draws; a NumPy version whose `Generator.integers` stream differs would change
every held-out interval without any guard noticing. The config also records the rerun's
environment and library versions, and the runner records its own beside them (no stop; the
PROPOSAL sets none). The author confirms or strikes the digest stop at the freeze review.

**U45. Code digest.** SHA-256 of the sorted `git ls-tree -r --full-tree` entries under
`research/abstention/` (results and config excluded) and `benchmarks/longmemeval/scripts/`
(the loader that decides what is read and verified). Recorded by the builder; the runner
compares HEAD's digest with it (U30) and resume compares it with `state.json` (U29). It
replaces the first draft's `git diff <freeze> HEAD -- research/abstention`, which missed the
loader and made any code change asked at the freeze review post hoc.

**U46. BM25 has numbers, not labels.** 8.2.6: "its FRRs, answer rates and F5 reading are
reported with no label"; 8.2.10: "with no label for BM25". Reading: BM25's readings hold
points and intervals only: no FRR component, no answer-rate component, no `passes` on its
comparisons (their Holm-adjusted p stays, since the family of 16 includes BM25), no `fails` or
`holds` for F5, no 8.2.5 sentence, no band side for U at $N_0$. F4 is kept with its "holds"
(Section 8: "each scorer separately"; F4 is not in 8.2.6's no-label list; U16).

**U47. What the freeze recomputes.** Every number copied from the rerun is recomputed from
hashed files and must be equal: `frozen_values` (C, U, deployed margin, O-dev, bound
inversion, P3-shift, own-haystack, the F5 predictions and the own-haystack form) from the
calibration pair file and the development rows file, the gate's cross-fit values with
`gate`, and the stored depth with `depth_floor` and `stored_depth`. The builder also refuses
if an existing package file changed since the rerun's code commit (section 0). Spec, 8.2.10:
"Only numbers produced by the fixed procedures may be set on development data, plus logged
bug fixes." A logged bug fix in reused code would need a new rerun, since the frozen numbers
come from the rerun's code.

**U48. Before-freeze items the builder checks or records.** Checked (refuse otherwise): the
PROOFS.md remark of 8.2.2 is committed (last commit touching PROOFS.md, file clean), and the
first run's folder is unchanged since `122ab8a` (8.2.9 Rerun step 5, 8.2.13). Recorded: the
rerun's regression check (8.2.9 step 2) and Section 3 result, on which 8.2.9 sets no stop.

---

## Appendix: Changes after critique

Each change answers points of `critique.md` (ids in brackets).

1. **Strict parsing of read-back rows** [D1]. `heldout_stats.memory_table` parses `"True"` /
   `"False"` and refuses anything else; `amend2_dev._memory_rows` is never given CSV rows
   (`bool("False")` is `True`, which would have made every strict rate the plain rate).
   Sections 0, 1, 5.1, 7.4, 7.6; tests: stats 18-19, runner 19.
2. **Dataset opened only after every development-only check** [C1, D2]. Guard 5, the
   development side and its guard check run before `load_dataset`; guard 4 runs last.
   Sections 0, 7.1, 7.6; U11, U19a, U42; runner tests 8, 9e.
3. **No `--config`; the bytes read must equal the freeze blob** [B1, D3, E2]. Sections 7,
   7.1, 7.6; U10; runner tests 5, 5a.
4. **Single-run guard** [E1]. Earlier held-out score outputs on disk or in history need
   `--post-hoc`; the builder's `--replace` refuses after them. Sections 3.1, 3.2, 7.1, 7.6;
   U43; runner tests 18a, 18b; freeze test 18.
5. **Draw digests (addition, for the author to confirm)** [E1]. Config `draw_digests`,
   checked in guard 3. Sections 2, 3.1, 7.1; U44; freeze test 17, runner test 7a.
6. **Environment recorded beside the rerun's** [E1]. Config `rerun.environment`,
   `rerun.libraries`; manifest. Sections 2, 7.6; U44.
7. **Freeze commit = last commit changing the config; a code digest replaces the
   freeze..HEAD diff and covers the dataset loader** [B3, B4, C7, E3]. A review change is a
   new commit and a rebuilt config. Sections 2, 3.1, 3.2, 7.1, 7.6; U8, U30, U31, U45; freeze
   test 16, runner tests 3, 18.
8. **The 8.2.3 guards at resample uses stop the run before the held-out read** [A4, C4, D5].
   `guard_resample_uses`. Sections 5.3, 7.1, 7.6; U19; stats test 17, runner test 9e.
9. **First step builds every chain and names every unbuildable memory, including a question
   with too few foreign haystacks** [A5, C2]. New `chains.py`. Sections 1, 7.2; U12, U14;
   runner test 11.
10. **Expected counts recorded, not a stop** [C3]. Section 7.2; U13; runner test 12a. The
    first draft's stop is listed for the author.
11. **BM25 readings hold numbers only** [A1]. `verdicts.scorer_readings`. Sections 6, 7.4, 8;
    U23, U46; verdicts test 10.
12. **The freeze recomputes every frozen number and the cross-fit values; development rows
    hashed** [A2]. `recheck_frozen` (all of `frozen_values`), `recheck_gate`. Sections 2,
    3.1, 3.2; U47; freeze tests 7, 7a.
13. **Code unchanged since the rerun is enforced** [A3]. `check_unchanged_since`. Sections 0,
    3.2; U47; freeze test 13.
14. **Hub: literal "those rows", and every 100x reading without them** [A6, C5]. `hub_rows`.
    Sections 5.3, 6, 7.4; U20; verdicts test 16, runner test 21. The first draft's reading is
    listed for the author.
15. **Resume on the same code digest, config and dataset, not the same HEAD; partial outputs
    kept; scoring info persisted** [C6, S3]. Section 7.5; U29; runner tests 17, 17a.
16. **One stream-key table for every stream** [B2]. Sections 2, 5.2, 5.3, 7.1, 7.4; U32;
    stats test 20.
17. **PROOFS.md remark and the unchanged first run checked; regression and Section 3
    recorded** [A7, A8]. Sections 2, 3.2; U48; freeze tests 14, 15.
18. **No `assert` in guard paths** [D4]. Sections 0, 7.6; U32; runner test 9f.
19. **`frr_hat_from_counts` reuses `estimator._survival`** [S1]. Sections 1, 4.
20. **A first-step stop is written through the partial folder** [S2]. Section 7.6.
21. **Citations moved to `e2f0296`/`2d218ad`; U41 cites the precision of 8.2.9 Rerun step 3;
    3.2 states the build sequence of the rerun's result note** [A9]. Header, 3.1, 3.2, U41.
22. **Compute and module estimates updated** for `chains.py`, the builder's recomputations
    and the digests. Sections 1, 9.

Kept after checking: U1-U7, U9, U15-U18, U21-U22, U24-U28, U33-U40; the F5 semantics against
`claimA_core.f5_bootstrap`; guard 5's exact equality on the deep pairs.
