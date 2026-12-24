# Module 10 dataset summary

- Records: 7132 raw, 314 after dropping exact duplicate (features, label) rows.
- Split: 251 train / 63 test (stratified: True, random_state 42).
- Features: 41 pre-execution columns.

## Label

| value | records | after dedup |
|---|---|---|
| 2xx | 3160 | 134 |
| 4xx | 3021 | 161 |
| 5xx | 951 | 19 |

## Source (project_id)

| value | records | after dedup |
|---|---|---|
| 4 | 178 | 57 |
| 5 | 104 | 57 |
| 6 | 2670 | 0 |
| 7 | 3118 | 6 |
| 8 | 89 | 0 |
| 9 | 116 | 40 |
| 12 | 232 | 2 |
| 13 | 116 | 52 |
| 14 | 139 | 40 |
| 16 | 14 | 5 |
| 17 | 35 | 17 |
| 18 | 206 | 7 |
| 19 | 40 | 20 |
| 20 | 34 | 8 |
| 21 | 41 | 3 |

## Test category

| value | records | after dedup |
|---|---|---|
| boundary | 970 | 47 |
| multi_step | 1778 | 51 |
| negative | 3267 | 121 |
| positive | 1117 | 95 |

## Test-set metrics

| model | accuracy | precision (macro) | recall (macro) | F1 (macro) |
|---|---|---|---|---|
| Random Forest | 0.6032 | 0.4212 | 0.4286 | 0.4246 |
| Majority class | 0.5079 | 0.1693 | 0.3333 | 0.2246 |

## Stratified 5-fold cross-validation (deduplicated rows)

| model | accuracy (mean ± std) | F1 macro (mean ± std) |
|---|---|---|
| Random Forest | 0.532 ± 0.0384 | 0.3963 ± 0.0224 |
| Majority class | 0.5128 ± 0.0097 | 0.226 ± 0.0028 |
