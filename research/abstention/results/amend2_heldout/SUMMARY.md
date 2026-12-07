# Amendment 2, the held-out run (PROPOSAL.md 8.2.10)

Run label: **pre-registered**. Every number is copied from `readings.json` and `manifest.json`.

## Labels (8.2.6)

- **Claim A, calibration** (bge-small): **met**
  - C's FRR component at alpha 0.05: met; F5 for U: does not hold
- **Claim B, power** (bge-small): **not met**
  - margin/10x: lower 2.5th percentile -0.0284, does not pass
  - margin/100x: lower 2.5th percentile -0.0364, does not pass
  - gap/10x: lower 2.5th percentile 0.0180, passes
  - gap/100x: lower 2.5th percentile -0.0141, does not pass

Replications, each claim separately (8.2.6):

- minilm: Claim A replicated; Claim B not replicated
- e5-base: Claim A not replicated; Claim B not replicated
- bm25: reported with no label (scope statement, 8.2.6)

Claim A and Claim B are separate labels; no combined label is given (8.2.6).

## C's false-refusal rate (I-a)

| scorer | alpha | size | fires | rows | FRR | 95% interval (conditional) |
|---|---|---|---|---|---|---|
| bge-small | 0.05 | 10x | 61 | 1505 | 0.0405 | [0.0259, 0.0571] |
| bge-small | 0.05 | 100x | 87 | 1505 | 0.0578 | [0.0372, 0.0811] |
| bge-small | 0.1 | 10x | 122 | 1505 | 0.0811 | [0.0605, 0.1030] |
| bge-small | 0.1 | 100x | 139 | 1505 | 0.0924 | [0.0651, 0.1223] |
| minilm | 0.05 | 10x | 76 | 1505 | 0.0505 | [0.0352, 0.0671] |
| minilm | 0.05 | 100x | 91 | 1505 | 0.0605 | [0.0385, 0.0844] |
| minilm | 0.1 | 10x | 158 | 1505 | 0.1050 | [0.0817, 0.1296] |
| minilm | 0.1 | 100x | 144 | 1505 | 0.0957 | [0.0684, 0.1249] |
| e5-base | 0.05 | 10x | 60 | 1505 | 0.0399 | [0.0266, 0.0538] |
| e5-base | 0.05 | 100x | 28 | 1505 | 0.0186 | [0.0086, 0.0299] |
| e5-base | 0.1 | 10x | 108 | 1505 | 0.0718 | [0.0525, 0.0924] |
| e5-base | 0.1 | 100x | 128 | 1505 | 0.0850 | [0.0598, 0.1123] |
| bm25 | 0.05 | 10x | 80 | 1505 | 0.0532 | [0.0365, 0.0718] |
| bm25 | 0.05 | 100x | 86 | 1505 | 0.0571 | [0.0352, 0.0804] |
| bm25 | 0.1 | 10x | 144 | 1505 | 0.0957 | [0.0738, 0.1189] |
| bm25 | 0.1 | 100x | 213 | 1505 | 0.1415 | [0.1076, 0.1767] |

## Strict answer rates on III at alpha 0.05, with the top-1 ceiling

| scorer | size | strict/C | strict/margin_matched | strict/gap_matched | strict/margin_deployed | strict/U | strict/O-ho | top-1 ceiling |
|---|---|---|---|---|---|---|---|---|
| bge-small | N0 | 0.3191 | 0.1738 | 0.0780 | 0.1809 | 0.3191 | 0.3191 | 0.4858 |
| bge-small | 3x | 0.2021 | 0.1596 | 0.0816 | 0.1667 | 0.3121 | 0.2021 | 0.4610 |
| bge-small | 10x | 0.1312 | 0.1099 | 0.0709 | 0.1241 | 0.2695 | 0.1525 | 0.3865 |
| bge-small | 30x | 0.0674 | 0.0745 | 0.0603 | 0.0887 | 0.2447 | 0.0816 | 0.3298 |
| bge-small | 100x | 0.0567 | 0.0638 | 0.0319 | 0.0532 | 0.1950 | 0.0496 | 0.2340 |
| minilm | N0 | 0.1667 | 0.1064 | 0.0532 | 0.1028 | 0.1667 | 0.1667 | 0.3582 |
| minilm | 3x | 0.1170 | 0.0851 | 0.0461 | 0.0957 | 0.1596 | 0.1277 | 0.3227 |
| minilm | 10x | 0.0745 | 0.0709 | 0.0461 | 0.0851 | 0.1525 | 0.0745 | 0.2482 |
| minilm | 30x | 0.0426 | 0.0567 | 0.0390 | 0.0603 | 0.1348 | 0.0461 | 0.1738 |
| minilm | 100x | 0.0284 | 0.0426 | 0.0319 | 0.0390 | 0.1064 | 0.0284 | 0.1135 |
| e5-base | N0 | 0.3440 | 0.1489 | 0.0496 | 0.1418 | 0.3440 | 0.3404 | 0.5248 |
| e5-base | 3x | 0.2057 | 0.1170 | 0.0461 | 0.1312 | 0.3404 | 0.2234 | 0.4823 |
| e5-base | 10x | 0.1241 | 0.0922 | 0.0426 | 0.1135 | 0.2943 | 0.1312 | 0.3972 |
| e5-base | 30x | 0.0922 | 0.0816 | 0.0390 | 0.0957 | 0.2624 | 0.1028 | 0.3191 |
| e5-base | 100x | 0.0496 | 0.0461 | 0.0213 | 0.0674 | 0.2199 | 0.0745 | 0.2624 |
| bm25 | N0 | 0.4149 | 0.3191 | 0.1277 | 0.2943 | 0.4149 | 0.4149 | 0.5638 |
| bm25 | 3x | 0.3262 | 0.2340 | 0.1028 | 0.2801 | 0.4113 | 0.3511 | 0.5284 |
| bm25 | 10x | 0.2589 | 0.1950 | 0.0993 | 0.2518 | 0.3972 | 0.2589 | 0.4858 |
| bm25 | 30x | 0.2092 | 0.1702 | 0.0993 | 0.2128 | 0.3865 | 0.1986 | 0.4433 |
| bm25 | 100x | 0.1631 | 0.1348 | 0.0887 | 0.1702 | 0.3440 | 0.1525 | 0.3582 |

## Answer-rate comparisons, strict/C minus strict/matched (alpha 0.05)

| scorer | comparison | point | 95% interval | one-sided p | Holm p | reading |
|---|---|---|---|---|---|---|
| bge-small | margin/10x | 0.0213 | [-0.0284, 0.0702] | 0.2263 | 1.0000 | does not pass |
| bge-small | margin/100x | -0.0071 | [-0.0364, 0.0290] | 0.6148 | 1.0000 | does not pass |
| bge-small | gap/10x | 0.0603 | [0.0180, 0.1193] | 0.0036 | 0.0468 | passes |
| bge-small | gap/100x | 0.0248 | [-0.0141, 0.0534] | 0.1206 | 0.9647 | does not pass |
| minilm | margin/10x | 0.0035 | [-0.0390, 0.0390] | 0.5105 | 1.0000 | does not pass |
| minilm | margin/100x | -0.0142 | [-0.0391, 0.0109] | 0.8752 | 1.0000 | does not pass |
| minilm | gap/10x | 0.0284 | [-0.0070, 0.0643] | 0.0665 | 0.6649 | does not pass |
| minilm | gap/100x | -0.0035 | [-0.0278, 0.0216] | 0.6291 | 1.0000 | does not pass |
| e5-base | margin/10x | 0.0319 | [-0.0106, 0.0714] | 0.0823 | 0.7406 | does not pass |
| e5-base | margin/100x | 0.0035 | [-0.0287, 0.0458] | 0.3748 | 1.0000 | does not pass |
| e5-base | gap/10x | 0.0816 | [0.0396, 0.1250] | 0.0001 | 0.0016 | passes |
| e5-base | gap/100x | 0.0284 | [-0.0036, 0.0590] | 0.0574 | 0.6313 | does not pass |
| bm25 | margin/10x | 0.0638 | [0.0141, 0.1143] | 0.0074 | 0.0888 | no label |
| bm25 | margin/100x | 0.0284 | [-0.0177, 0.0734] | 0.1228 | 0.9647 | no label |
| bm25 | gap/10x | 0.1596 | [0.1051, 0.2179] | 0.0001 | 0.0016 | no label |
| bm25 | gap/100x | 0.0745 | [0.0285, 0.1201] | 0.0013 | 0.0182 | no label |

## F5 for U: observed minus predicted at the refitted tau_1 (alpha 0.05)

- bge-small: 3x [-0.0599, 0.0086]; 10x [-0.1120, 0.0056]; 30x [-0.1110, 0.0334]; 100x [-0.0857, 0.0688]; holds: False
- minilm: 3x [-0.0652, 0.0038]; 10x [-0.1059, 0.0166]; 30x [-0.0910, 0.0562]; 100x [-0.0759, 0.0618]; holds: False
- e5-base: 3x [-0.0629, 0.0035]; 10x [-0.1163, -0.0028] observed below prediction; 30x [-0.1217, 0.0261]; 100x [-0.1012, 0.0512]; holds: False
- bm25: 3x [-0.0454, 0.0312]; 10x [-0.0585, 0.0747]; 30x [-0.0339, 0.1215]; 100x [0.0114, 0.1592]; no label

## F4: the deployed gap test (Section 8, each scorer separately)

- bge-small: holds False; N0/0.05 p=1.0000, N0/0.1 p=1.0000, 10x/0.05 p=1.0000, 10x/0.1 p=1.0000, 100x/0.05 p=1.0000, 100x/0.1 p=1.0000; slope at 0.05 0.3618 [0.0201, 0.7451]
- minilm: holds False; N0/0.05 p=1.0000, N0/0.1 p=1.0000, 10x/0.05 p=1.0000, 10x/0.1 p=1.0000, 100x/0.05 p=1.0000, 100x/0.1 p=1.0000; slope at 0.05 0.4677 [0.1179, 0.8727]
- e5-base: holds False; N0/0.05 p=1.0000, N0/0.1 p=1.0000, 10x/0.05 p=1.0000, 10x/0.1 p=1.0000, 100x/0.05 p=1.0000, 100x/0.1 p=1.0000; slope at 0.05 0.0671 [-0.2812, 0.3982]
- bm25: no label; N0/0.05 p=0.8654, N0/0.1 p=0.9952, 10x/0.05 p=0.4487, 10x/0.1 p=0.5477, 100x/0.05 p=0.8457, 100x/0.1 p=0.9618; slope at 0.05 -0.0070 [-0.2124, 0.1901]

## Hub diagnostic (C at alpha 0.05, 100x I-a false fires; 8.2.7)

- bge-small: 87 false fires, hub share 0.0460, above the 0.10 limit: False; 5 tied, combined share 0.2299
- minilm: 91 false fires, hub share 0.0659, above the 0.10 limit: False; 1 tied, combined share 0.0659
- e5-base: 28 false fires, hub share 0.1429, above the 0.10 limit: True; 1 tied, combined share 0.1429; reported again without hub rows (4 rows dropped, no label changed)
- bm25: 86 false fires, hub share 0.0465, above the 0.10 limit: False; 3 tied, combined share 0.1395

## Readings behind the sentence of 8.2.5 (no decision)

- bge-small: applies True
  - 10x: no difference detected; deployed margin FRR 0.0505 (76 of 1505), in [0.025, 0.075]: True; sentence not used at this size: False
  - 100x: no difference detected; deployed margin FRR 0.0518 (78 of 1505), in [0.025, 0.075]: True; sentence not used at this size: False
- minilm: applies True
  - 10x: no difference detected; deployed margin FRR 0.0611 (92 of 1505), in [0.025, 0.075]: True; sentence not used at this size: False
  - 100x: no difference detected; deployed margin FRR 0.0419 (63 of 1505), in [0.025, 0.075]: True; sentence not used at this size: False
- e5-base: applies False
  - 10x: no difference detected; deployed margin FRR 0.0558 (84 of 1505), in [0.025, 0.075]: True; sentence not used at this size: False
  - 100x: no difference detected; deployed margin FRR 0.0352 (53 of 1505), in [0.025, 0.075]: True; sentence not used at this size: False

## First step (8.2.10)

- Every held-out memory built: True
- Section 3: 12 of 301 held-out questions have no flagged turn; all end in `_abs`: True
- Sessions shared with the development split: 2025
- Counts differing from the expected ones (recorded, not a stop): none

## Run

- Label: pre-registered
- Freeze commit 0d817d0d4ec9e5ffafc6e597e33914b6a11ff697, amendment commit 810ba39ea6c46e85d1551fadfda294d3f236ee0a
- Config SHA-256 f5e95f51b8cee794660c1da9e879c1feec052d7c60d31aee700388ca7684bec3; code digest 6a2e6dee35cf2673d027033885aafd1c4e54e2ce05984d9112aaf574c473ab3f (unchanged since the freeze: True)
- Commit 0d817d0d4ec9e5ffafc6e597e33914b6a11ff697; held-out questions 301
- Earlier held-out score outputs: 0
