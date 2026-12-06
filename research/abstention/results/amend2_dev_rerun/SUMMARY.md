# Amendment 2: development stage and gate

Development questions only (PROPOSAL.md 8.2.9). No held-out question was read.

**Gate (every scorer, every memory built): passed.**

## Inputs

- Development questions: 199; distinct items: 87631; calibration pairs: 39316
- Memories by category and size: I-a 100x 995, I-a 10x 995, I-a 30x 995, I-a 3x 995, I-a N0 995, I-b N0 188, II-a 100x 11, II-a 10x 11, II-a 30x 11, II-a 3x 11, II-a N0 11, III 100x 188, III 10x 188, III 30x 188, III 3x 188, III N0 188
- Device: mps
- Git: `e2f0296e63ee4561f1cf9de36aedc38c066ff6ed`

## Checks

- Every memory built: yes
- Section 3: 9 of 199 development questions have no flagged turn; all end in `_abs`: yes
- Regression against the pilot (bge-small): 2554 of 2554 rows matched, largest score difference 0 (tolerance 1e-12), item-count mismatches 0: yes; `top_is_evidence` changes: 0

## Scorers

### bge-small: gate passed

| Fit fold | Size | tau | Rows | Fires | FRR |
|---|---|---|---|---|---|
| 0 | 10x | 0.7672 | 450 | 30 | 0.0667 |
| 0 | 100x | 0.8145 | 450 | 35 | 0.0778 |
| 1 | 10x | 0.7847 | 545 | 10 | 0.0183 |
| 1 | 100x | 0.8315 | 545 | 15 | 0.0275 |
| pooled | 10x | | 995 | 40 | 0.0402 (in [0.02, 0.1]: yes) |
| pooled | 100x | | 995 | 50 | 0.0503 (in [0.02, 0.1]: yes) |

- FRR in band at 10x and 100x: yes
- 8.2.3 guards, fold 0 fit: every use holds (2 uses)
- 8.2.3 guards, fold 1 fit: every use holds (2 uses)
- 8.2.3 guards, full fit: every use holds (16 uses)
- Every memory built: yes

Calibration pairs: 39316 rows over 199 questions (194-198 per question).

Stored depth (8.2.3): t_low 0.676170, k 28 (smallest tau_1 at alpha 0.1 over the full fit, both folds and 2000 procedure resamples); pairs needing more than 21 scores 9; largest count above t_low 27.

| alpha | U = tau_1 | tau_3 | tau_10 | tau_30 | tau_100 | deployed margin |
|---|---|---|---|---|---|---|
| 0.05 | 0.7113 | 0.7483 | 0.7763 | 0.8013 | 0.8205 | 0.0473 |
| 0.1 | 0.6890 | 0.7260 | 0.7563 | 0.7766 | 0.8013 | 0.0367 |

F5 prediction for U at alpha 0.05 (FRR_hat(tau_1; m)): 3x 0.1555, 10x 0.3157, 30x 0.4683, 100x 0.6414

Development rates at alpha 0.05 (descriptive; matched rules fitted in-sample):

| Size | Rule | FRR (I-a) | strict (III) | plain (III) | fire (II-a) |
|---|---|---|---|---|---|
| N0 | top-1, no abstention (III) | | 0.4894 | | |
| N0 | C | 0.0452 | 0.3138 | 0.5479 | 0.1818 |
| N0 | U | 0.0452 | 0.3138 | 0.5479 | 0.1818 |
| N0 | O-dev | 0.0492 | 0.3191 | 0.5532 | 0.1818 |
| N0 | margin_deployed | 0.0422 | 0.1755 | 0.2287 | 0.1818 |
| N0 | margin_matched | 0.0452 | 0.1755 | 0.2287 | 0.1818 |
| N0 | gap_deployed | 0.0090 | 0.0319 | 0.0319 | 0.0000 |
| N0 | gap_matched | 0.0452 | 0.0691 | 0.0798 | 0.0000 |
| N0 | bound_inversion | 0.0452 | 0.3138 | 0.5479 | 0.1818 |
| N0 | p3_shift | 0.0452 | 0.3138 | 0.5479 | 0.1818 |
| N0 | own_haystack | 0.0452 | 0.3138 | 0.5479 | 0.1818 |
| 3x | top-1, no abstention (III) | | 0.4521 | | |
| 3x | C | 0.0422 | 0.2128 | 0.3830 | 0.1818 |
| 3x | U | 0.1196 | 0.3138 | 0.5691 | 0.1818 |
| 3x | O-dev | 0.0482 | 0.2181 | 0.3989 | 0.1818 |
| 3x | margin_deployed | 0.0452 | 0.1489 | 0.2128 | 0.2727 |
| 3x | margin_matched | 0.0422 | 0.1223 | 0.1809 | 0.1818 |
| 3x | gap_deployed | 0.0070 | 0.0372 | 0.0479 | 0.0000 |
| 3x | gap_matched | 0.0422 | 0.0638 | 0.0798 | 0.1818 |
| 3x | bound_inversion | 0.0513 | 0.2181 | 0.4043 | 0.1818 |
| 3x | p3_shift | 0.0462 | 0.2181 | 0.3989 | 0.1818 |
| 3x | own_haystack | 0.0553 | 0.2181 | 0.4096 | 0.1818 |
| 10x | top-1, no abstention (III) | | 0.4096 | | |
| 10x | C | 0.0382 | 0.1223 | 0.2606 | 0.1818 |
| 10x | U | 0.2633 | 0.2926 | 0.6117 | 0.1818 |
| 10x | O-dev | 0.0492 | 0.1383 | 0.2819 | 0.1818 |
| 10x | margin_deployed | 0.0402 | 0.1330 | 0.2021 | 0.0909 |
| 10x | margin_matched | 0.0382 | 0.1117 | 0.1809 | 0.0909 |
| 10x | gap_deployed | 0.0121 | 0.0319 | 0.0585 | 0.0000 |
| 10x | gap_matched | 0.0382 | 0.0798 | 0.1223 | 0.0000 |
| 10x | bound_inversion | 0.0342 | 0.1170 | 0.2553 | 0.1818 |
| 10x | p3_shift | 0.0543 | 0.1436 | 0.2926 | 0.1818 |
| 10x | own_haystack | 0.0513 | 0.1383 | 0.2819 | 0.1818 |
| 30x | top-1, no abstention (III) | | 0.3298 | | |
| 30x | C | 0.0342 | 0.0585 | 0.1702 | 0.0909 |
| 30x | U | 0.4352 | 0.2500 | 0.6489 | 0.2727 |
| 30x | O-dev | 0.0482 | 0.0851 | 0.2287 | 0.1818 |
| 30x | margin_deployed | 0.0513 | 0.0638 | 0.1223 | 0.0909 |
| 30x | margin_matched | 0.0342 | 0.0479 | 0.0851 | 0.0909 |
| 30x | gap_deployed | 0.0131 | 0.0319 | 0.0426 | 0.0000 |
| 30x | gap_matched | 0.0342 | 0.0479 | 0.0638 | 0.0000 |
| 30x | bound_inversion | 0.0241 | 0.0532 | 0.1543 | 0.0909 |
| 30x | p3_shift | 0.0432 | 0.0851 | 0.2287 | 0.1818 |
| 30x | own_haystack | 0.0412 | 0.0745 | 0.1915 | 0.1818 |
| 100x | top-1, no abstention (III) | | 0.2181 | | |
| 100x | C | 0.0432 | 0.0479 | 0.1383 | 0.0909 |
| 100x | U | 0.6211 | 0.1968 | 0.7553 | 0.3636 |
| 100x | O-dev | 0.0492 | 0.0479 | 0.1489 | 0.0909 |
| 100x | margin_deployed | 0.0382 | 0.0426 | 0.0957 | 0.1818 |
| 100x | margin_matched | 0.0432 | 0.0479 | 0.1064 | 0.1818 |
| 100x | gap_deployed | 0.0201 | 0.0266 | 0.0372 | 0.0909 |
| 100x | gap_matched | 0.0432 | 0.0372 | 0.0691 | 0.0909 |
| 100x | bound_inversion | 0.0261 | 0.0266 | 0.0957 | 0.0909 |
| 100x | p3_shift | 0.0633 | 0.0532 | 0.1649 | 0.0909 |
| 100x | own_haystack | 0.0543 | 0.0532 | 0.1543 | 0.0909 |

### minilm: gate passed

| Fit fold | Size | tau | Rows | Fires | FRR |
|---|---|---|---|---|---|
| 0 | 10x | 0.6414 | 450 | 32 | 0.0711 |
| 0 | 100x | 0.7118 | 450 | 60 | 0.1333 |
| 1 | 10x | 0.6813 | 545 | 11 | 0.0202 |
| 1 | 100x | 0.7582 | 545 | 7 | 0.0128 |
| pooled | 10x | | 995 | 43 | 0.0432 (in [0.02, 0.1]: yes) |
| pooled | 100x | | 995 | 67 | 0.0673 (in [0.02, 0.1]: yes) |

- FRR in band at 10x and 100x: yes
- 8.2.3 guards, fold 0 fit: every use holds (2 uses)
- 8.2.3 guards, fold 1 fit: every use holds (2 uses)
- 8.2.3 guards, full fit: every use holds (16 uses)
- Every memory built: yes

Calibration pairs: 39316 rows over 199 questions (194-198 per question).

Stored depth (8.2.3): t_low 0.456567, k 28 (smallest tau_1 at alpha 0.1 over the full fit, both folds and 2000 procedure resamples); pairs needing more than 21 scores 13; largest count above t_low 27.

| alpha | U = tau_1 | tau_3 | tau_10 | tau_30 | tau_100 | deployed margin |
|---|---|---|---|---|---|---|
| 0.05 | 0.5326 | 0.6029 | 0.6603 | 0.7050 | 0.7360 | 0.0946 |
| 0.1 | 0.4819 | 0.5636 | 0.6196 | 0.6667 | 0.7081 | 0.0737 |

F5 prediction for U at alpha 0.05 (FRR_hat(tau_1; m)): 3x 0.1600, 10x 0.3350, 30x 0.5008, 100x 0.6822

Development rates at alpha 0.05 (descriptive; matched rules fitted in-sample):

| Size | Rule | FRR (I-a) | strict (III) | plain (III) | fire (II-a) |
|---|---|---|---|---|---|
| N0 | top-1, no abstention (III) | | 0.4202 | | |
| N0 | C | 0.0503 | 0.2340 | 0.4521 | 0.2727 |
| N0 | U | 0.0503 | 0.2340 | 0.4521 | 0.2727 |
| N0 | O-dev | 0.0492 | 0.2287 | 0.4468 | 0.2727 |
| N0 | margin_deployed | 0.0492 | 0.0745 | 0.1330 | 0.0909 |
| N0 | margin_matched | 0.0503 | 0.0798 | 0.1383 | 0.1818 |
| N0 | gap_deployed | 0.0111 | 0.0213 | 0.0266 | 0.0909 |
| N0 | gap_matched | 0.0503 | 0.0213 | 0.0532 | 0.0909 |
| N0 | bound_inversion | 0.0503 | 0.2340 | 0.4521 | 0.2727 |
| N0 | p3_shift | 0.0503 | 0.2340 | 0.4521 | 0.2727 |
| N0 | own_haystack | 0.0503 | 0.2340 | 0.4521 | 0.2727 |
| 3x | top-1, no abstention (III) | | 0.3723 | | |
| 3x | C | 0.0432 | 0.1383 | 0.2660 | 0.1818 |
| 3x | U | 0.1347 | 0.2234 | 0.4787 | 0.3636 |
| 3x | O-dev | 0.0492 | 0.1383 | 0.2713 | 0.1818 |
| 3x | margin_deployed | 0.0603 | 0.0745 | 0.1223 | 0.1818 |
| 3x | margin_matched | 0.0432 | 0.0745 | 0.1223 | 0.1818 |
| 3x | gap_deployed | 0.0171 | 0.0213 | 0.0319 | 0.0909 |
| 3x | gap_matched | 0.0432 | 0.0213 | 0.0426 | 0.0909 |
| 3x | bound_inversion | 0.0513 | 0.1436 | 0.2819 | 0.1818 |
| 3x | p3_shift | 0.0422 | 0.1383 | 0.2660 | 0.1818 |
| 3x | own_haystack | 0.0573 | 0.1596 | 0.3032 | 0.1818 |
| 10x | top-1, no abstention (III) | | 0.3085 | | |
| 10x | C | 0.0362 | 0.0798 | 0.2021 | 0.1818 |
| 10x | U | 0.2945 | 0.2021 | 0.5426 | 0.5455 |
| 10x | O-dev | 0.0492 | 0.0957 | 0.2181 | 0.1818 |
| 10x | margin_deployed | 0.0603 | 0.0745 | 0.1489 | 0.1818 |
| 10x | margin_matched | 0.0362 | 0.0745 | 0.1383 | 0.1818 |
| 10x | gap_deployed | 0.0171 | 0.0160 | 0.0266 | 0.1818 |
| 10x | gap_matched | 0.0362 | 0.0319 | 0.0585 | 0.1818 |
| 10x | bound_inversion | 0.0362 | 0.0851 | 0.2074 | 0.1818 |
| 10x | p3_shift | 0.0362 | 0.0851 | 0.2074 | 0.1818 |
| 10x | own_haystack | 0.0452 | 0.0904 | 0.2128 | 0.1818 |
| 30x | top-1, no abstention (III) | | 0.2447 | | |
| 30x | C | 0.0452 | 0.0585 | 0.1702 | 0.2727 |
| 30x | U | 0.4442 | 0.1862 | 0.6649 | 0.5455 |
| 30x | O-dev | 0.0482 | 0.0585 | 0.1755 | 0.2727 |
| 30x | margin_deployed | 0.0503 | 0.0426 | 0.1011 | 0.2727 |
| 30x | margin_matched | 0.0452 | 0.0426 | 0.1011 | 0.1818 |
| 30x | gap_deployed | 0.0151 | 0.0160 | 0.0266 | 0.0909 |
| 30x | gap_matched | 0.0452 | 0.0266 | 0.0585 | 0.2727 |
| 30x | bound_inversion | 0.0362 | 0.0479 | 0.1436 | 0.2727 |
| 30x | p3_shift | 0.0503 | 0.0585 | 0.1755 | 0.2727 |
| 30x | own_haystack | 0.0503 | 0.0585 | 0.1755 | 0.2727 |
| 100x | top-1, no abstention (III) | | 0.1915 | | |
| 100x | C | 0.0442 | 0.0319 | 0.1064 | 0.1818 |
| 100x | U | 0.6523 | 0.1596 | 0.7766 | 0.5455 |
| 100x | O-dev | 0.0492 | 0.0372 | 0.1223 | 0.2727 |
| 100x | margin_deployed | 0.0291 | 0.0319 | 0.0851 | 0.0909 |
| 100x | margin_matched | 0.0442 | 0.0372 | 0.1011 | 0.3636 |
| 100x | gap_deployed | 0.0121 | 0.0106 | 0.0266 | 0.0909 |
| 100x | gap_matched | 0.0442 | 0.0213 | 0.0851 | 0.0909 |
| 100x | bound_inversion | 0.0362 | 0.0319 | 0.0957 | 0.0909 |
| 100x | p3_shift | 0.0332 | 0.0319 | 0.0904 | 0.0909 |
| 100x | own_haystack | 0.0583 | 0.0372 | 0.1383 | 0.2727 |

### e5-base: gate passed

| Fit fold | Size | tau | Rows | Fires | FRR |
|---|---|---|---|---|---|
| 0 | 10x | 0.8562 | 450 | 30 | 0.0667 |
| 0 | 100x | 0.8801 | 450 | 17 | 0.0378 |
| 1 | 10x | 0.8616 | 545 | 15 | 0.0275 |
| 1 | 100x | 0.8799 | 545 | 25 | 0.0459 |
| pooled | 10x | | 995 | 45 | 0.0452 (in [0.02, 0.1]: yes) |
| pooled | 100x | | 995 | 42 | 0.0422 (in [0.02, 0.1]: yes) |

- FRR in band at 10x and 100x: yes
- 8.2.3 guards, fold 0 fit: every use holds (2 uses)
- 8.2.3 guards, fold 1 fit: every use holds (2 uses)
- 8.2.3 guards, full fit: every use holds (16 uses)
- Every memory built: yes

Calibration pairs: 39316 rows over 199 questions (194-198 per question).

Stored depth (8.2.3): t_low 0.814171, k 25 (smallest tau_1 at alpha 0.1 over the full fit, both folds and 2000 procedure resamples); pairs needing more than 21 scores 3; largest count above t_low 24.

| alpha | U = tau_1 | tau_3 | tau_10 | tau_30 | tau_100 | deployed margin |
|---|---|---|---|---|---|---|
| 0.05 | 0.8297 | 0.8460 | 0.8586 | 0.8683 | 0.8799 | 0.0222 |
| 0.1 | 0.8194 | 0.8365 | 0.8495 | 0.8606 | 0.8685 | 0.0171 |

F5 prediction for U at alpha 0.05 (FRR_hat(tau_1; m)): 3x 0.1579, 10x 0.3294, 30x 0.5044, 100x 0.6846

Development rates at alpha 0.05 (descriptive; matched rules fitted in-sample):

| Size | Rule | FRR (I-a) | strict (III) | plain (III) | fire (II-a) |
|---|---|---|---|---|---|
| N0 | top-1, no abstention (III) | | 0.4840 | | |
| N0 | C | 0.0402 | 0.3457 | 0.6064 | 0.1818 |
| N0 | U | 0.0402 | 0.3457 | 0.6064 | 0.1818 |
| N0 | O-dev | 0.0492 | 0.3564 | 0.6436 | 0.1818 |
| N0 | margin_deployed | 0.0503 | 0.1862 | 0.2234 | 0.0909 |
| N0 | margin_matched | 0.0402 | 0.1436 | 0.1755 | 0.0000 |
| N0 | gap_deployed | 0.0181 | 0.0266 | 0.0266 | 0.0000 |
| N0 | gap_matched | 0.0402 | 0.0479 | 0.0479 | 0.0000 |
| N0 | bound_inversion | 0.0402 | 0.3457 | 0.6064 | 0.1818 |
| N0 | p3_shift | 0.0402 | 0.3457 | 0.6064 | 0.1818 |
| N0 | own_haystack | 0.0402 | 0.3457 | 0.6064 | 0.1818 |
| 3x | top-1, no abstention (III) | | 0.4521 | | |
| 3x | C | 0.0452 | 0.2500 | 0.4362 | 0.1818 |
| 3x | U | 0.1156 | 0.3298 | 0.6223 | 0.1818 |
| 3x | O-dev | 0.0492 | 0.2553 | 0.4468 | 0.1818 |
| 3x | margin_deployed | 0.0492 | 0.1436 | 0.1809 | 0.0909 |
| 3x | margin_matched | 0.0452 | 0.1383 | 0.1755 | 0.0909 |
| 3x | gap_deployed | 0.0141 | 0.0213 | 0.0213 | 0.0000 |
| 3x | gap_matched | 0.0452 | 0.0585 | 0.0638 | 0.0000 |
| 3x | bound_inversion | 0.0523 | 0.2553 | 0.4468 | 0.1818 |
| 3x | p3_shift | 0.0482 | 0.2553 | 0.4468 | 0.1818 |
| 3x | own_haystack | 0.0573 | 0.2606 | 0.4574 | 0.1818 |
| 10x | top-1, no abstention (III) | | 0.4149 | | |
| 10x | C | 0.0442 | 0.1596 | 0.2926 | 0.1818 |
| 10x | U | 0.2714 | 0.3085 | 0.6755 | 0.2727 |
| 10x | O-dev | 0.0492 | 0.1702 | 0.3138 | 0.1818 |
| 10x | margin_deployed | 0.0472 | 0.1383 | 0.1809 | 0.1818 |
| 10x | margin_matched | 0.0442 | 0.1383 | 0.1809 | 0.1818 |
| 10x | gap_deployed | 0.0161 | 0.0372 | 0.0426 | 0.0909 |
| 10x | gap_matched | 0.0442 | 0.0585 | 0.0745 | 0.0909 |
| 10x | bound_inversion | 0.0452 | 0.1596 | 0.2979 | 0.1818 |
| 10x | p3_shift | 0.0503 | 0.1702 | 0.3245 | 0.1818 |
| 10x | own_haystack | 0.0503 | 0.1702 | 0.3245 | 0.1818 |
| 30x | top-1, no abstention (III) | | 0.3298 | | |
| 30x | C | 0.0402 | 0.1011 | 0.2128 | 0.1818 |
| 30x | U | 0.4754 | 0.2500 | 0.7340 | 0.5455 |
| 30x | O-dev | 0.0492 | 0.1011 | 0.2128 | 0.1818 |
| 30x | margin_deployed | 0.0472 | 0.0957 | 0.1330 | 0.1818 |
| 30x | margin_matched | 0.0402 | 0.0904 | 0.1277 | 0.1818 |
| 30x | gap_deployed | 0.0151 | 0.0372 | 0.0426 | 0.0909 |
| 30x | gap_matched | 0.0402 | 0.0479 | 0.0532 | 0.0909 |
| 30x | bound_inversion | 0.0302 | 0.0904 | 0.1755 | 0.1818 |
| 30x | p3_shift | 0.0553 | 0.1011 | 0.2234 | 0.1818 |
| 30x | own_haystack | 0.0472 | 0.1011 | 0.2128 | 0.1818 |
| 100x | top-1, no abstention (III) | | 0.2394 | | |
| 100x | C | 0.0422 | 0.0638 | 0.1436 | 0.0909 |
| 100x | U | 0.6673 | 0.2074 | 0.7979 | 0.9091 |
| 100x | O-dev | 0.0492 | 0.0638 | 0.1489 | 0.0909 |
| 100x | margin_deployed | 0.0613 | 0.0638 | 0.1117 | 0.0909 |
| 100x | margin_matched | 0.0422 | 0.0426 | 0.0851 | 0.0000 |
| 100x | gap_deployed | 0.0211 | 0.0266 | 0.0372 | 0.0000 |
| 100x | gap_matched | 0.0422 | 0.0426 | 0.0585 | 0.0000 |
| 100x | bound_inversion | 0.0281 | 0.0479 | 0.1277 | 0.0909 |
| 100x | p3_shift | 0.0553 | 0.0691 | 0.1596 | 0.1818 |
| 100x | own_haystack | 0.0503 | 0.0691 | 0.1543 | 0.0909 |

### bm25: gate passed

| Fit fold | Size | tau | Rows | Fires | FRR |
|---|---|---|---|---|---|
| 0 | 10x | 32.5190 | 450 | 34 | 0.0756 |
| 0 | 100x | 39.3924 | 450 | 50 | 0.1111 |
| 1 | 10x | 36.7424 | 545 | 9 | 0.0165 |
| 1 | 100x | 46.0812 | 545 | 12 | 0.0220 |
| pooled | 10x | | 995 | 43 | 0.0432 (in [0.02, 0.1]: yes) |
| pooled | 100x | | 995 | 62 | 0.0623 (in [0.02, 0.1]: yes) |

- FRR in band at 10x and 100x: yes
- 8.2.3 guards, fold 0 fit: every use holds (2 uses)
- 8.2.3 guards, fold 1 fit: every use holds (2 uses)
- 8.2.3 guards, full fit: every use holds (16 uses)
- Every memory built: yes

Calibration pairs: 39316 rows over 199 questions (194-198 per question).

Stored depth (8.2.3): t_low 18.725196, k 25 (smallest tau_1 at alpha 0.1 over the full fit, both folds and 2000 procedure resamples); pairs needing more than 21 scores 2; largest count above t_low 24.

| alpha | U = tau_1 | tau_3 | tau_10 | tau_30 | tau_100 | deployed margin |
|---|---|---|---|---|---|---|
| 0.05 | 23.5432 | 29.4371 | 34.2263 | 38.2803 | 43.1853 | 5.9076 |
| 0.1 | 20.4408 | 25.1885 | 30.1148 | 33.8083 | 37.2980 | 4.3985 |

F5 prediction for U at alpha 0.05 (FRR_hat(tau_1; m)): 3x 0.1353, 10x 0.2697, 30x 0.4034, 100x 0.5490

Development rates at alpha 0.05 (descriptive; matched rules fitted in-sample):

| Size | Rule | FRR (I-a) | strict (III) | plain (III) | fire (II-a) |
|---|---|---|---|---|---|
| N0 | top-1, no abstention (III) | | 0.5213 | | |
| N0 | C | 0.0392 | 0.3617 | 0.5372 | 0.2727 |
| N0 | U | 0.0392 | 0.3617 | 0.5372 | 0.2727 |
| N0 | O-dev | 0.0492 | 0.3617 | 0.5479 | 0.3636 |
| N0 | margin_deployed | 0.0482 | 0.2074 | 0.2819 | 0.0909 |
| N0 | margin_matched | 0.0392 | 0.1915 | 0.2606 | 0.0909 |
| N0 | gap_deployed | 0.0322 | 0.0957 | 0.1064 | 0.0909 |
| N0 | gap_matched | 0.0392 | 0.0957 | 0.1117 | 0.0909 |
| N0 | bound_inversion | 0.0392 | 0.3617 | 0.5372 | 0.2727 |
| N0 | p3_shift | 0.0392 | 0.3617 | 0.5372 | 0.2727 |
| N0 | own_haystack | 0.0392 | 0.3617 | 0.5372 | 0.2727 |
| 3x | top-1, no abstention (III) | | 0.4894 | | |
| 3x | C | 0.0342 | 0.2926 | 0.4202 | 0.1818 |
| 3x | U | 0.1075 | 0.3617 | 0.5426 | 0.2727 |
| 3x | O-dev | 0.0492 | 0.3245 | 0.4628 | 0.1818 |
| 3x | margin_deployed | 0.0633 | 0.1968 | 0.2713 | 0.0000 |
| 3x | margin_matched | 0.0342 | 0.1596 | 0.1862 | 0.0000 |
| 3x | gap_deployed | 0.0503 | 0.1011 | 0.1170 | 0.0909 |
| 3x | gap_matched | 0.0342 | 0.0957 | 0.1011 | 0.0000 |
| 3x | bound_inversion | 0.0342 | 0.2926 | 0.4202 | 0.1818 |
| 3x | p3_shift | 0.0432 | 0.3191 | 0.4574 | 0.1818 |
| 3x | own_haystack | 0.0392 | 0.3191 | 0.4574 | 0.1818 |
| 10x | top-1, no abstention (III) | | 0.4574 | | |
| 10x | C | 0.0392 | 0.2394 | 0.3351 | 0.1818 |
| 10x | U | 0.2281 | 0.3511 | 0.5638 | 0.4545 |
| 10x | O-dev | 0.0482 | 0.2447 | 0.3511 | 0.1818 |
| 10x | margin_deployed | 0.0693 | 0.1809 | 0.2500 | 0.0000 |
| 10x | margin_matched | 0.0392 | 0.1436 | 0.1649 | 0.0000 |
| 10x | gap_deployed | 0.0412 | 0.0798 | 0.0904 | 0.0909 |
| 10x | gap_matched | 0.0392 | 0.0745 | 0.0851 | 0.0909 |
| 10x | bound_inversion | 0.0261 | 0.1915 | 0.2606 | 0.1818 |
| 10x | p3_shift | 0.0714 | 0.2713 | 0.3883 | 0.1818 |
| 10x | own_haystack | 0.0462 | 0.2394 | 0.3404 | 0.1818 |
| 30x | top-1, no abstention (III) | | 0.3936 | | |
| 30x | C | 0.0513 | 0.1915 | 0.2500 | 0.1818 |
| 30x | U | 0.3839 | 0.3351 | 0.6223 | 0.4545 |
| 30x | O-dev | 0.0482 | 0.1862 | 0.2447 | 0.1818 |
| 30x | margin_deployed | 0.0714 | 0.1702 | 0.2500 | 0.0000 |
| 30x | margin_matched | 0.0513 | 0.1543 | 0.2128 | 0.0000 |
| 30x | gap_deployed | 0.0392 | 0.0745 | 0.1223 | 0.0000 |
| 30x | gap_matched | 0.0513 | 0.0851 | 0.1436 | 0.0000 |
| 30x | bound_inversion | 0.0171 | 0.1064 | 0.1489 | 0.0909 |
| 30x | p3_shift | 0.0915 | 0.2394 | 0.3511 | 0.1818 |
| 30x | own_haystack | 0.0563 | 0.1915 | 0.2606 | 0.1818 |
| 100x | top-1, no abstention (III) | | 0.3511 | | |
| 100x | C | 0.0492 | 0.1330 | 0.2021 | 0.0909 |
| 100x | U | 0.5497 | 0.3085 | 0.6862 | 0.7273 |
| 100x | O-dev | 0.0492 | 0.1330 | 0.2021 | 0.0909 |
| 100x | margin_deployed | 0.0623 | 0.1383 | 0.2021 | 0.0909 |
| 100x | margin_matched | 0.0492 | 0.1223 | 0.1702 | 0.0000 |
| 100x | gap_deployed | 0.0412 | 0.0798 | 0.1064 | 0.0909 |
| 100x | gap_matched | 0.0492 | 0.0904 | 0.1277 | 0.0909 |
| 100x | bound_inversion | 0.0191 | 0.0638 | 0.1011 | 0.0000 |
| 100x | p3_shift | 0.1065 | 0.1862 | 0.2819 | 0.1818 |
| 100x | own_haystack | 0.0603 | 0.1543 | 0.2287 | 0.0909 |
