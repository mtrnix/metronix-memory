# Critique of `design.md` (freeze builder and held-out runner)

Read: `design.md` in full; `docs/research/PROPOSAL.md` as on disk (HEAD `e2f0296` when read, no
working-tree change; `2d218ad`, committed while this critique was written, adds only the
rerun's dated result note and status lines to 8.2.9 and was read too), Section 7.1-7.8, Section 8 rows F4/F5 with "F4, amended" and "F5,
amended", 8.1, and 8.2.1-8.2.14 with every "Review of 2026-12-06" and "Gate review of
2026-12-06" edit; the code the design reuses (`estimator.py`, `dev_analysis.py`,
`resamples.py`, `rows.py`, `memories.py`, `amend2_dev.py`, `amend2_dev_compare.py`,
`step2_analysis.py`, `common.py`, `data/longmemeval.py`, `embed.py`, `bm25.py`,
`claimA_core.py`). No held-out question, no dataset loader, no `main()`, no encoder. The
rerun folder `research/abstention/results/amend2_dev_rerun/` was being written during the
review (later committed at `2d218ad`: gate passed, equality check passed); its files were
listed, not read.

Severity: CRITICAL (a wrong verdict or a held-out read the PROPOSAL forbids), HIGH (a rule
of the PROPOSAL not met, or a hole through which a number can change after held-out data
are seen), MEDIUM (a literal reading missed with a practical consequence), LOW.

**State of the repository since the design was written.** The design quotes and decides
against `7d0ad8d`. HEAD has moved: `761a18d` commits the rerun code (stored depth,
`resamples.py`, `amend2_dev_compare.py`), and `e2f0296` adds a dated precision to 8.2.9
Rerun step 3 ("the must-equal values include the gate's record of the full fit at
$\alpha=0.05$ ... 200 values in all. The F5 predictions at $\alpha=0.10$ of bge-small and
MiniLM may differ only upward ... a fall, or a prediction missing or new, stops the work
... the renamed count must be 0 at every use") and the matching sentence in 8.2.14. The
design's `check_rerun` (via `compare["stop"]`) already inherits it, because
`amend2_dev_compare.py` at `761a18d` implements it, but U41 and the header must cite it.

---

## (a) Rules the design omits or implements differently

**A1 (HIGH). BM25 carries the labels 8.2.6 says it must not carry.** 8.2.6: "**BM25 with
frozen statistics** is a scope statement: its FRRs, answer rates and F5 reading are
reported with no label." 8.2.10: "with the labels of 8.2.6 for bge-small, MiniLM and e5,
and with no label for BM25". The design's `readings.json` (section 8) gives every scorer
`answer_rate_component: "met" | "not met"`, `frr_component: {..., component}`,
`comparisons` with `passes`, and `f5: {..., fails, holds}`; only the top-level `labels`
says "reported with no label". Fix: role-aware per-scorer readings; for the scope scorer
only numbers and intervals (no component, `passes`, `fails`, `holds`, or sentence). F4
stays for every scorer (Section 8: "each scorer separately"; 8.2.6's no-label list does not
name F4; U16 kept).

**A2 (HIGH). The freeze rechecks only part of what it freezes.** 8.2.10: "Only numbers
produced by the fixed procedures may be set on development data". `recheck_frozen` recomputes
C/U, the deployed margin and the F5 predictions from the hashed pair file, but copies
unverified: O-dev (from the rerun's `rows_<scorer>.csv.gz`, whose hash is not even in the
config), bound inversion, P3-shift, own-haystack (including a `not_computed` entry),
`f5_own_haystack`, and the gate's cross-fit values, which 8.2.5 lists as freeze-time
predictions ("the gate's cross-fit values (8.2.9)"). Fix: recompute
`dev_analysis.frozen_values(cal, rows)` and `estimator.gate(cal, ia_s1)` from the hashed
pair and row files and require exact deep equality with the copied blocks; hash the rows
files in the config.

**A3 (MEDIUM). "Byte-identical code" is a ground rule but nothing enforces it.** Section 0
says the code that produced the frozen numbers is unchanged between the rerun commit and the
freeze. The runner reuses `estimator`, `dev_analysis`, `rows`, `memories`, `bm25`,
`amend2_dev`; a later edit to, e.g., `rows.nested_readings` would change held-out rows and
no guard would see it (guard 5 only covers `tau_hat` at m = 1). Fix: the builder refuses if
any existing file under the code pathspec was modified, deleted or renamed between the
rerun's `manifest.git.commit` and HEAD (additions allowed), and requires that commit to be
an ancestor of HEAD.

**A4 (MEDIUM). The first 8.2.3 guard at the resample uses is recorded, not checked.**
8.2.3: "**Guards.** If either fails, the work stops (8.2.9)" and, at the stored-depth edit,
"At the resample uses, where it was never computed, the held-out runner checks it before
reading held-out data (8.2.10, Runner guards)." The design (U19) computes both guards at the
2,000 x 2 x 8 refitted uses before the held-out read but never stops. Making it a stop costs
nothing (the development side is already computed before the read) and is what "checks it
... If either fails, the work stops" says. See C4.

**A5 (MEDIUM). A held-out question with fewer than 5 eligible foreign haystacks crashes the
run instead of stopping it with a record.** `memories.foreign_haystacks` raises
`ValueError("... only N eligible foreign haystacks")`; `amend2_dev.index_split` catches only
`MemoryTooSmall`. In the runner this surfaces as an uncaught exception in the first step,
not as the recorded stop of 8.2.10 ("A memory that cannot be built stops the run"; "record
... in the manifest"). Fix: the first step treats it as an unbuildable memory (C2).

**A6 (LOW). Hub: "results ... without those rows" covers only part of the results.** 8.2.7:
"If it is above 0.10, results are also reported without those rows." The design's 7.4 says
"the 100x readings and claim parts again", U20 says "C's FRR component and the two 100x
comparisons". F4's 100x cells and slope, F5's 100x observed side and the procedure interval
at 100x also use those rows and are left out. Fix: every reading that uses 100x I-a rows.

**A7 (LOW). PROOFS.md remark before the freeze is not checked.** 8.2.2: "A remark stating
this law is added to PROOFS.md Section 5 before the freeze."; 8.2.9 step 6: "Also before the
freeze: the PROOFS.md remark (8.2.2)." It exists (`11f5bf6`, PROOFS.md line 380), but the
builder neither checks nor records it. Fix: record the last commit touching
`docs/research/PROOFS.md` and require PROOFS.md clean.

**A8 (LOW). "The first run and its outputs stay committed, unchanged" is not checked.**
8.2.9 Rerun step 5 and 8.2.13 (gate review). The builder is the natural place. Fix: require
the last commit touching `research/abstention/results/amend2_dev` to be `122ab8a` (the
commit 8.2.13 names) and record its `readings.json` hash. Also record the rerun's regression
check (8.2.9 step 2, run again under Rerun step 2) and Section 3 result, which the design
drops.

**A9 (LOW). Stale citation.** See "State of the repository" above: header and U41 must cite
`e2f0296` and its precision.

---

## (b) Choices the design makes that the PROPOSAL fixes differently

**B1 (HIGH). `--config` lets the runner read a config that is not the frozen one.** 8.2.10:
"The config hash matches." The design's guard 3 checks the seal of the bytes it read
(self-consistency only) and that the git blob at HEAD equals the git blob at the freeze
commit. It never compares the bytes it read with either blob. With `--config other.json`, a
sealed config holding different thresholds passes guard 3. Fix: no `--config` option; the
bytes read from the fixed path must equal `git cat-file blob <freeze>:<path>`.

**B2 (LOW). Two key sets for one stream.** 8.2.10: guard 5 draws "with the scorer keys
recorded in the freeze". The design uses the recorded keys in guard 5 but `name` from
`SCORERS` for `procedure_draws` and the bootstrap in the analysis. Fix: one `stream_keys`
table in the config, used for every stream, asserted equal to the scorer names.

**B3 (MEDIUM). The freeze-commit rule leaves no path for changes asked at the freeze
review.** 8.2.10: "**Second review point [DECISION 12]:** the author reviews the gate results
and this file before the run." The design takes the freeze as the single commit that added
the config (U8) and requires the HEAD blob to equal it; a config change asked at review then
needs a rewritten (possibly pushed) commit, and a code change asked at review makes the run
post hoc (U30 diffs freeze..HEAD). Fix: the config records a digest of the code tree at build
time; the freeze commit is the last commit that changed the config; the runner needs the HEAD
code digest equal to the recorded one (else `--post-hoc`); and a new single-run guard (E1)
makes any config or code change after held-out scores exist post hoc. A review change is then
a rebuilt config in a new commit.

**B4 (LOW). The code-unchanged check misses the dataset loader.** U30 diffs only
`research/abstention`. `benchmarks/longmemeval/scripts/dataset.py` decides what is read and
verified. Fix: include `benchmarks/longmemeval/scripts` in the code digest.

---

## (c) Unspecified points whose reading is not the most literal

**C1 (U11, U19a, U42). Order of guard 4 and guard 5.** 8.2.10 lists the checks and then:
"Held-out data are read only after these checks." The design loads the whole dataset file
(every held-out question, haystack and text, into memory) at guard 4, before guard 5, and
justifies the order by the list. The list sets no execution order; "read only after these
checks" does. Guard 5 needs development files only. More literal: guards 1-3, then guard 5
and the development side, then open the dataset for guard 4, the one check that needs it.
(Also a (d) point.)

**C2 (U12, U14). "Build every held-out memory's session chain".** 8.2.10: "build every
held-out memory's session chain from ids alone; ... If a memory cannot reach $100N_0$, the
run stops here, before any score exists. A dated amendment may then change the sizes or the
pool". The design reuses `index_split`, which stops at the first failure and names one
memory. More literal: grow every chain, list every memory that cannot reach $100N_0$ (and
every question with too few foreign haystacks, A5), then stop. The amendment 8.2.10 allows
needs the full list.

**C3 (U13). Expected counts as a stop.** The design adds a stop if any of 301 / 1,505 / 282 /
19 differs (flagged as an addition). The PROPOSAL states these numbers; its only first-step
stop is an unbuildable memory. More literal: record the counts. Given guard 4, these counts
can differ only through an unbuildable memory, which C2 already stops on, so the addition
adds nothing.

**C4 (U19). Guards at refitted thresholds: stop, not record only.** See A4. Literal: check
(stop on failure) before the held-out read, and also record ("In the run, the 8.2.3 guards
are also recorded at every refitted threshold").

**C5 (U20). Hub: "those rows".** 8.2.7: "the share of $100\times$ I-a false fires whose top
item (`top_item_sha`) is the single most frequent one. If it is above 0.10, results are also
reported without those rows." The antecedent of "those rows" is those false fires. The design
drops every 100x I-a row with the hub item, fired or not, for a stated statistical reason.
More literal: drop the false-fire rows (of C at $\alpha=0.05$, the rule U20 already picks)
whose top item is the hub. The design's reading goes to the author as an alternative. The
verdict does not change either way.

**C6 (U29). "With unchanged code".** 8.2.10: "A crash may be resumed from deterministic
caches, with unchanged code." The design requires the same HEAD commit, so a docs-only
commit blocks a resume. More literal: the same code (the code digest of B3), config and
dataset. The design also does not say that a refused resume keeps the partial outputs; 8.2.10
requires "the original outputs are kept and reported".

**C7 (U8).** See B3.

Points checked and found literal (kept): U1-U7, U9, U10 (with B1), U15-U18, U21-U28, U32-U40.
U17 (nominal $m$ for $N/N_0$) is kept: 8.2.3 names $m$ "the nominal size factor".

---

## (d) Held-out data read before every guard has passed, or verdicts not computed by code

**D1 (CRITICAL). Read-back rows misparse `top_is_evidence`; strict rates become plain rates.**
The design computes every reading "from the rows read back from disk" (7.4, test 19) and
lists `amend2_dev._memory_rows` "for the cross-check test and point readings". That function
does `bool(r["top_is_evidence"])`; CSV rows hold the strings `"True"`/`"False"`, and
`bool("False")` is `True` (checked). Every III memory would count as "top item is evidence",
so every strict rate would equal the plain rate and the top-1 ceiling would be 1. Claim B's
four comparisons, the sentence of 8.2.5 and the ceiling would be computed wrongly by code.
The development stage avoided this only because it analysed in-memory rows, and its
regression check compares `== "True"` explicitly. Fix: a strict parser (`"True"` / `"False"`,
anything else raises) for every read-back row; never pass CSV rows to `_memory_rows`; a test
with a `"False"` row.

**D2 (HIGH). The dataset (held-out text included) is loaded before guard 5.** See C1.

**D3 (HIGH). `--config` substitutes the frozen numbers.** See B1.

**D4 (LOW). `assert` in a guard path.** 7.6 step 4 checks `development_ids(raw) ==
tuple(dev)` with `assert`, which `python -O` removes. Fix: explicit `raise RunStopped`.

**D5 (MEDIUM). Guard failure at a refitted threshold does not stop the run.** See A4/C4.

Checked: labels, the F5 outcome, F4, Holm, the sentence readings and SUMMARY.md are all
produced by code from `readings.json`; no verdict path needs a human step except "not
obtained (protocol deviation)", which 8.2.10 leaves to judgement.

---

## (e) Numbers that could be set after held-out data are seen

**E1 (HIGH). A second held-out run is not refused, and is labelled pre-registered.** 7.2:
"The run of Section 8.2.10 is the only read of held-out LongMemEval in this study"; 8.2.10:
"the single held-out run" and "a corrected rerun is labelled 'post hoc, not
pre-registered'". The design refuses only an existing `--out` folder; a second run into
another `--out` with unchanged code passes every guard and writes "pre-registered". With the
same code and config the numbers match, but not across a changed environment: the
`Generator` streams behind the 10,000 bootstrap draws and the procedure draws, the encoder
libraries and the device all decide numbers no guard pins (guard 5 covers only the
development side of the procedure draws). Someone who had seen the first run's results could
rerun in another environment and get different intervals under the same label. Fix:
(i) a single-run guard: before any held-out read, refuse unless `--post-hoc` if any
`amend2_heldout*` folder holding `rows_*` or `heldout_pairs_*` exists on disk (other than
the partial being resumed) or in any commit reachable from HEAD; (ii) **(addition)** the
config records SHA-256 digests of the bootstrap and procedure draw arrays (computable from
seeds and counts alone), and the runner recomputes them before the held-out read and stops
on a mismatch; (iii) the config records the rerun's environment and library versions, and the
runner records its own beside them (no stop; the PROPOSAL sets none).

**E2 (HIGH). Config substitution.** B1/D3.

**E3 (MEDIUM). Freeze identification.** With E1 in place, B3's rule ("last commit that
changed the config" plus code digest) cannot be used to re-freeze after held-out scores
exist without the post-hoc label.

Checked, no hole: C, U, deployed margin, O-dev and side rules are frozen and hashed; O-ho and
matched thresholds are refitted in-sample on held-out by rule (8.2.4, 8.2.7); BM25's
held-out pool statistics are computed at run start by rule (8.2.8, DECISION 6); the hub rule,
the sentence directions, percentile convention, Holm p and slope are fixed in code at the
freeze; quoted predictions never enter a computation.

---

## Smaller points (fixed in `design_final.md`)

- **S1 (LOW, DRY).** `heldout_pairs.frr_hat_from_counts` restates the $\hat b_j$ product;
  reuse `estimator._survival` (private imports already exist: `embed._load`,
  `longmemeval._answer_sessions`).
- **S2 (LOW).** A first-step stop writes its manifest to `<out>` while other files go to
  `<out>.partial`; write into the partial, then rename, so one folder holds the record.
- **S3 (LOW).** Resume must persist each finished scorer's scoring info (timing, cache key
  counts, BM25 statistics) in `state.json`, or the manifest loses it on resume.

## Verified as correct (no change)

- `depth_floor` on the deep pairs returns the same $t_{\mathrm{low}}$ as `deepen_pairs`
  computed on the 21-score pairs: at $m=1$ the estimate steps only at weighted $z_{j,1}$
  values, so extra candidates never change $\hat\tau_1$; guard 5's exact equality is sound.
- `development_draws(key, 199)` equals the first array of `procedure_draws(key, 199, 301)`
  (same generator, drawn first).
- F5 as designed matches `claimA_core.f5_bootstrap`: $\hat\tau_1^*$ refitted on the drawn
  development multiset, observed and predicted both at $\hat\tau_1^*$, percentile 2.5/97.5,
  fails if the interval excludes 0, holds at more than one failing size.
- Band arithmetic in tests (37/38/112/113 of 1,505; 1/120; Holm example; $p_{F4}$ example)
  is right.
