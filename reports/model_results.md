# Model Results

_Generated from `reports/metrics_*.json`. Time-based split: train on incidents opened before 2016-05-11, test on those opened on/after. Model selection uses a validation slice (latest 15% of the training period); test rows are shown for every candidate for comparison only._

## SLA breach - `creation` snapshot

Rows: {'train': 16943, 'validation': 2990, 'test': 4985}. Test positive (breach) rate: 23.0%. Selected: **xgboost** (validation PR-AUC).

| model | val PR-AUC | test ROC-AUC | test PR-AUC | precision | recall | F1 | accuracy | threshold |
|---|---|---|---|---|---|---|---|---|
| baseline_prior | 0.223 | 0.500 | 0.230 | 0.000 | 0.000 | 0.000 | 0.770 | 0.500 |
| logistic_regression | 0.512 | 0.779 | 0.522 | 0.453 | 0.591 | 0.513 | 0.741 | 0.490 |
| random_forest | 0.532 | 0.791 | 0.548 | 0.356 | 0.857 | 0.503 | 0.610 | 0.370 |
| xgboost | 0.539 | 0.747 | 0.464 | 0.341 | 0.847 | 0.486 | 0.588 | 0.290 |

Confusion matrix (selected model, test): TN=1,960 FP=1,878 FN=176 TP=971

Top features:

| feature | importance |
|---|---|
| cat__subcategory_Subcategory 43 | 0.0862 |
| cat__initial_assignment_group_Group 70 | 0.0293 |
| cat__u_symptom_Symptom 534 | 0.0260 |
| cat__initial_assignment_group_Group 64 | 0.0211 |
| cat__category_Category 40 | 0.0183 |
| cat__initial_assignment_group_Group 9 | 0.0172 |
| cat__location_Location 188 | 0.0164 |
| cat__initial_assignment_group_Unassigned | 0.0133 |
| cat__subcategory_Subcategory 28 | 0.0127 |
| cat__category_Category 51 | 0.0110 |

## SLA breach - `inflight` snapshot

Rows: {'train': 10389, 'validation': 1834, 'test': 2540}. Test positive (breach) rate: 43.5%. Selected: **xgboost** (validation PR-AUC).

| model | val PR-AUC | test ROC-AUC | test PR-AUC | precision | recall | F1 | accuracy | threshold |
|---|---|---|---|---|---|---|---|---|
| baseline_prior | 0.429 | 0.500 | 0.435 | 0.435 | 1.000 | 0.606 | 0.435 | 0.500 |
| logistic_regression | 0.611 | 0.690 | 0.636 | 0.482 | 0.938 | 0.637 | 0.535 | 0.230 |
| random_forest | 0.616 | 0.716 | 0.659 | 0.510 | 0.911 | 0.654 | 0.581 | 0.370 |
| xgboost | 0.642 | 0.681 | 0.609 | 0.519 | 0.874 | 0.651 | 0.593 | 0.280 |

Confusion matrix (selected model, test): TN=540 FP=896 FN=139 TP=965

Top features:

| feature | importance |
|---|---|
| cat__subcategory_Subcategory 43 | 0.0386 |
| cat__group_at_snapshot_Group 9 | 0.0228 |
| cat__group_at_snapshot_Group 24 | 0.0172 |
| cat__initial_assignment_group_Group 10 | 0.0163 |
| cat__initial_assignment_group_Group 9 | 0.0143 |
| cat__group_at_snapshot_Group 39 | 0.0130 |
| num__priority | 0.0125 |
| cat__group_at_snapshot_Group 10 | 0.0109 |
| num__urgency | 0.0107 |
| num__impact | 0.0102 |

## Resolution time - `creation` snapshot

Rows: {'train': 15763, 'validation': 2782, 'test': 4817}. Selected: **random_forest** (validation R2 on log1p(hours)).

| model | val R2(log) | test MAE h | test median AE h | test RMSE h | test R2 (hours) | test R2 (log) |
|---|---|---|---|---|---|---|
| baseline_median | -0.192 | 137.033 | 24.950 | 461.057 | -0.059 | -0.150 |
| linear_regression | 0.257 | 125.248 | 17.654 | 427.621 | 0.089 | 0.252 |
| random_forest | 0.282 | 123.252 | 21.272 | 425.651 | 0.097 | 0.245 |
| xgboost | 0.266 | 124.928 | 18.348 | 427.550 | 0.089 | 0.273 |

## Resolution time - `inflight` snapshot

Rows: {'train': 10387, 'validation': 1834, 'test': 2539}. Selected: **random_forest** (validation R2 on log1p(hours)).

| model | val R2(log) | test MAE h | test median AE h | test RMSE h | test R2 (hours) | test R2 (log) |
|---|---|---|---|---|---|---|
| baseline_median | -0.091 | 229.798 | 81.750 | 610.691 | -0.065 | -0.065 |
| linear_regression | 0.124 | 211.395 | 69.427 | 563.953 | 0.092 | 0.128 |
| random_forest | 0.126 | 206.920 | 59.830 | 566.014 | 0.085 | 0.173 |
| xgboost | 0.124 | 211.172 | 62.403 | 571.552 | 0.067 | 0.169 |

