# Baseline model evaluation

> **Synthetic data only.** All metrics below describe the committed generated dataset and do not represent real-world deployment or CI performance.

## Dataset and split

- Dataset: 5,000 generated snapshots from 2,000 synthetic repository groups.
- Class balance: 3,255 successes and 1,745 failures (34.9% failures).
- Schema: 1.1; 20 numeric features and categorical `deployment_target`.
- SHA-256: `f1503e36f4cc6e4cf853134bce5018dcc85bb877a04065b7e84fb3ca64b853eb`.
- Train/validation/test: 1,200/400/400 repositories and 3,033/1,002/965 rows.
- The 400-repository test partition is held out from training and validation.

The split is deterministic and repository-grouped. The test set was evaluated once for the selected binary classifier after model/calibration selection on the validation partition. See the committed [full JSON report](../models/evaluation_report.json) and [full Markdown report](../models/evaluation_report.md).

## Candidate models and selection

Binary candidates were a `DummyClassifier(strategy="prior")`, balanced logistic regression (`C=1`, `max_iter=1000`), and a histogram gradient-boosting classifier (100 iterations, 15 max leaf nodes, L2 regularization 1.0, balanced sample weights). Numeric features use median imputation and standardization; `deployment_target` uses most-frequent imputation and one-hot encoding. Pipelines use grouped cross-validation on training repositories.

| Candidate | 5-fold mean ROC-AUC | 5-fold mean accuracy |
|---|---:|---:|
| Dummy prior | 0.500 | 0.651 |
| Logistic regression | 0.821 | 0.750 |
| Histogram gradient boosting | 0.802 | 0.741 |

Calibration methods (uncalibrated, sigmoid, isotonic) were compared on the validation set using ROC-AUC minus Brier score. The selected model is `sigmoid_calibrated_logistic_regression` (DeployRisk model version `deployrisk-baseline-1.2`, scikit-learn `1.9.1`). The held-out test set was not used for this selection.

## Validation calibration comparison

| Calibration candidate | Validation ROC-AUC | Brier score | Expected calibration error |
|---|---:|---:|---:|
| Uncalibrated logistic regression | 0.812 | 0.1746 | 0.0911 |
| Sigmoid-calibrated logistic regression | 0.812 | 0.1655 | 0.0246 |
| Isotonic-calibrated logistic regression | 0.811 | 0.1667 | 0.0364 |

Sigmoid calibration had the best validation ROC-AUC-minus-Brier selection score (0.647). These comparisons apply to the validation partition of this synthetic distribution.

## Selected model: held-out test metrics

| Accuracy | Precision (failure) | Recall (failure) | F1 (failure) | ROC-AUC | PR-AUC | Brier |
|---:|---:|---:|---:|---:|---:|---:|
| 0.780 | 0.725 | 0.560 | 0.632 | 0.833 | 0.733 | 0.153 |

At the 0.5 threshold, the confusion matrix is shown with actual labels as rows and predicted labels as columns (`success`, `failure`):

| Actual \ Predicted | Success | Failure |
|---|---:|---:|
| Success | 571 | 69 |
| Failure | 143 | 182 |

The failure class has 0.725 precision and 0.560 recall on this held-out synthetic test set. In this experiment, 143 of 325 synthetic failures were missed at the selected threshold; that count is not an estimate of real deployment misses.

## Calibration summary

The selected model's held-out Brier score is 0.1525. Its 10-bin expected calibration error is 0.0305 and maximum bin error is 0.0836. The smallest population bin shown in the calibration data contains only 18 examples, so per-bin rates are noisy. Calibration curves and bin counts are in the full evaluation reports.

## Failure-category prediction

The six-class classifier is evaluated over failed test rows only (325 samples). Its classification report is:

| Average | Precision | Recall | F1 |
|---|---:|---:|---:|
| Macro | 0.196 | 0.200 | 0.188 |
| Weighted | 0.226 | 0.191 | 0.194 |

Category prediction is weak in this synthetic evaluation and should not be used as a reliable diagnosis. Rule-based category evidence and findings remain separate and explainable.

## Feature importance

Permutation importance was computed on training rows for the selected binary model (three repeats). The five largest reported mean values were:

| Feature | Mean permutation importance |
|---|---:|
| `unpinned_dependency_count` | 0.1773 |
| `missing_env_var_count` | 0.0706 |
| `workflow_has_tests` | 0.0204 |
| `infra_file_change_count` | 0.0107 |
| `destructive_migration_count` | 0.0081 |

These are model-relative associations with the generated labels, not causal effects. The generator explicitly uses overlapping risk signals, and several other features have near-zero or slightly negative permutation importance.

## Interpretation and limitations

The binary model outperforms the prior dummy baseline on this dataset, while category prediction remains weak. Synthetic data is generated from risk features that are also used by the model; this creates a closed-world evaluation and can make metrics look more favorable than performance on real repositories. Grouping reduces leakage among repeated snapshots but does not test time-based, organization-level, language, framework, or infrastructure shifts.

Confidence and calibration apply only to this generated distribution. The score is not a probability that a particular real deployment will fail, and should not drive production decisions without independently collected, governed outcomes and external validation. See [data provenance and design](data.md) for the generation assumptions and [security guidance](security.md) for trusted model loading.
