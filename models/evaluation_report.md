# DeployRisk baseline model evaluation

> **Synthetic data only.** These metrics do not represent real-world performance.

## Dataset and split

- Dataset size: 5000
- Unique repositories: 2000
- Class balance: `{'succeeded': 3255, 'failed': 1745}`
- Repository counts (train/validation/test): 1200/400/400
- Feature schema version: 1.1

## Held-out test metrics

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| sigmoid_calibrated_logistic_regression | 0.780 | 0.725 | 0.560 | 0.632 | 0.833 | 0.733 | 0.153 |

## Validation calibration comparison

Calibration candidates use logistic regression with repository-grouped cross-validation. Candidate selection uses validation ROC-AUC minus Brier score; the held-out test is reserved for the selected model.

| Candidate | ROC-AUC | Brier | ECE |
|---|---:|---:|---:|
| uncalibrated_logistic_regression | 0.812 | 0.175 | 0.091 |
| sigmoid_calibrated_logistic_regression | 0.812 | 0.166 | 0.025 |
| isotonic_calibrated_logistic_regression | 0.811 | 0.167 | 0.036 |

Selected using validation metrics: `sigmoid_calibrated_logistic_regression` (ROC-AUC - Brier = 0.647).

### uncalibrated_logistic_regression

- Brier score: 0.1746
- Calibration summary: `{"expected_calibration_error": 0.09112823863178153, "maximum_bin_error": 0.17871994549244508, "populated_bins": 10}`

Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.07046064607774248,
    "observed_failure_rate": 0.024096385542168676,
    "sample_count": 83
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.1488536870032821,
    "observed_failure_rate": 0.11834319526627218,
    "sample_count": 169
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.24801700099139729,
    "observed_failure_rate": 0.16,
    "sample_count": 125
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3499343453430706,
    "observed_failure_rate": 0.2231404958677686,
    "sample_count": 121
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.4464398237165153,
    "observed_failure_rate": 0.2765957446808511,
    "sample_count": 94
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5485960178366545,
    "observed_failure_rate": 0.5333333333333333,
    "sample_count": 75
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6475049263037786,
    "observed_failure_rate": 0.5454545454545454,
    "sample_count": 88
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7453866121591117,
    "observed_failure_rate": 0.5666666666666667,
    "sample_count": 90
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8518382033649411,
    "observed_failure_rate": 0.7752808988764045,
    "sample_count": 89
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9407784411024666,
    "observed_failure_rate": 0.8382352941176471,
    "sample_count": 68
  }
]
```

### sigmoid_calibrated_logistic_regression

- Brier score: 0.1655
- Calibration summary: `{"expected_calibration_error": 0.02462454801524851, "maximum_bin_error": 0.09202783540515674, "populated_bins": 10}`

Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.06638354494917803,
    "observed_failure_rate": 0.08040201005025126,
    "sample_count": 199
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.1471120989166736,
    "observed_failure_rate": 0.16062176165803108,
    "sample_count": 193
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.24800385664991637,
    "observed_failure_rate": 0.25,
    "sample_count": 148
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3477492028098296,
    "observed_failure_rate": 0.3645833333333333,
    "sample_count": 96
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.4511820411380531,
    "observed_failure_rate": 0.5432098765432098,
    "sample_count": 81
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5495929380396439,
    "observed_failure_rate": 0.5061728395061729,
    "sample_count": 81
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6441455715657869,
    "observed_failure_rate": 0.6557377049180327,
    "sample_count": 61
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7485466110052862,
    "observed_failure_rate": 0.7846153846153846,
    "sample_count": 65
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.847719842627852,
    "observed_failure_rate": 0.8,
    "sample_count": 55
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9442516299265479,
    "observed_failure_rate": 0.9130434782608695,
    "sample_count": 23
  }
]
```

### isotonic_calibrated_logistic_regression

- Brier score: 0.1667
- Calibration summary: `{"expected_calibration_error": 0.03637979210696361, "maximum_bin_error": 0.1516320343035229, "populated_bins": 10}`

Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.04865979514560162,
    "observed_failure_rate": 0.060810810810810814,
    "sample_count": 148
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.12987887216505475,
    "observed_failure_rate": 0.16030534351145037,
    "sample_count": 262
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.2506677913865797,
    "observed_failure_rate": 0.2482758620689655,
    "sample_count": 145
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.35171059915311786,
    "observed_failure_rate": 0.32142857142857145,
    "sample_count": 56
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.44748050886664137,
    "observed_failure_rate": 0.5538461538461539,
    "sample_count": 130
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5434355863043423,
    "observed_failure_rate": 0.47619047619047616,
    "sample_count": 42
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6505341214232748,
    "observed_failure_rate": 0.6329113924050633,
    "sample_count": 79
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7566588093496378,
    "observed_failure_rate": 0.7333333333333333,
    "sample_count": 30
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.846715758122855,
    "observed_failure_rate": 0.8333333333333334,
    "sample_count": 78
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9641320343035229,
    "observed_failure_rate": 0.8125,
    "sample_count": 32
  }
]
```


## Confusion matrices

### sigmoid_calibrated_logistic_regression

Rows = actual [succeeded, failed]; columns = predicted.

`[[571, 69], [143, 182]]`

Per-class metrics:

```json
{
  "succeeded": {
    "precision": 0.7997198879551821,
    "recall": 0.8921875,
    "f1-score": 0.843426883308715,
    "support": 640.0
  },
  "failed": {
    "precision": 0.7250996015936255,
    "recall": 0.56,
    "f1-score": 0.6319444444444444,
    "support": 325.0
  },
  "accuracy": 0.7803108808290156,
  "macro avg": {
    "precision": 0.7624097447744038,
    "recall": 0.72609375,
    "f1-score": 0.7376856638765796,
    "support": 965.0
  },
  "weighted avg": {
    "precision": 0.7745887034292692,
    "recall": 0.7803108808290156,
    "f1-score": 0.7722022277326652,
    "support": 965.0
  }
}
```
Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.06537424091437694,
    "observed_failure_rate": 0.046242774566473986,
    "sample_count": 173
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.14740584904182177,
    "observed_failure_rate": 0.1179245283018868,
    "sample_count": 212
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.2515055309000915,
    "observed_failure_rate": 0.2601626016260163,
    "sample_count": 123
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.34966118159179893,
    "observed_failure_rate": 0.30097087378640774,
    "sample_count": 103
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.455055950473994,
    "observed_failure_rate": 0.4563106796116505,
    "sample_count": 103
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5501722879732195,
    "observed_failure_rate": 0.6338028169014085,
    "sample_count": 71
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.648571150184503,
    "observed_failure_rate": 0.5740740740740741,
    "sample_count": 54
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7550761824789952,
    "observed_failure_rate": 0.7894736842105263,
    "sample_count": 57
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8528166255060683,
    "observed_failure_rate": 0.8431372549019608,
    "sample_count": 51
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9289977584673365,
    "observed_failure_rate": 1.0,
    "sample_count": 18
  }
]
```
Calibration summary:

```json
{
  "expected_calibration_error": 0.0305304639279123,
  "maximum_bin_error": 0.08363052892818901,
  "populated_bins": 10
}
```

## Selected model cross-validation

- Selected: `sigmoid_calibrated_logistic_regression`
- Validation selection score: `0.647` (maximize validation ROC-AUC minus validation Brier score)
- Group-aware CV:

```json
{
  "dummy": {
    "folds": 5,
    "roc_auc_mean": 0.5,
    "accuracy_mean": 0.6505026614687828
  },
  "logistic_regression": {
    "folds": 5,
    "roc_auc_mean": 0.8214404919389857,
    "accuracy_mean": 0.7500763914941742
  },
  "hist_gradient_boosting": {
    "folds": 5,
    "roc_auc_mean": 0.8024764260799235,
    "accuracy_mean": 0.7405119589388922
  }
}
```

## Category coverage and confidence

```json
{
  "level": "adequate",
  "minimum_examples_per_category_per_split": 20,
  "counts_by_split": {
    "train": {
      "dependency": 325,
      "configuration": 160,
      "docker": 166,
      "ci_workflow": 149,
      "database_migration": 127,
      "test_build": 133
    },
    "validation": {
      "dependency": 97,
      "configuration": 58,
      "docker": 51,
      "ci_workflow": 53,
      "database_migration": 49,
      "test_build": 52
    },
    "test": {
      "dependency": 104,
      "configuration": 46,
      "docker": 43,
      "ci_workflow": 51,
      "database_migration": 48,
      "test_build": 33
    }
  },
  "reasons": []
}
```

## Category prediction

```json
{
  "dependency": {
    "precision": 0.34782608695652173,
    "recall": 0.15384615384615385,
    "f1-score": 0.21333333333333335,
    "support": 104.0
  },
  "configuration": {
    "precision": 0.16,
    "recall": 0.17391304347826086,
    "f1-score": 0.16666666666666666,
    "support": 46.0
  },
  "docker": {
    "precision": 0.15517241379310345,
    "recall": 0.20930232558139536,
    "f1-score": 0.1782178217821782,
    "support": 43.0
  },
  "ci_workflow": {
    "precision": 0.17647058823529413,
    "recall": 0.23529411764705882,
    "f1-score": 0.20168067226890757,
    "support": 51.0
  },
  "database_migration": {
    "precision": 0.2,
    "recall": 0.1875,
    "f1-score": 0.1935483870967742,
    "support": 48.0
  },
  "test_build": {
    "precision": 0.13793103448275862,
    "recall": 0.24242424242424243,
    "f1-score": 0.17582417582417584,
    "support": 33.0
  },
  "accuracy": 0.19076923076923077,
  "macro avg": {
    "precision": 0.1962333539112797,
    "recall": 0.20037998049618522,
    "f1-score": 0.18821184282867265,
    "support": 325.0
  },
  "weighted avg": {
    "precision": 0.2257170799215777,
    "recall": 0.19076923076923077,
    "f1-score": 0.1935228748877669,
    "support": 325.0
  }
}
```

## Feature importance

- Source: permutation importance on training rows
```json
{
  "unpinned_dependency_count": 0.17732294784623867,
  "missing_env_var_count": 0.07064362605871082,
  "workflow_has_tests": 0.020434194965365804,
  "infra_file_change_count": 0.010682579604535447,
  "destructive_migration_count": 0.008125735160516031,
  "has_lockfile": 0.007654276123899091,
  "dockerfile_risk_count": 0.00610139397590755,
  "unpinned_base_image": 0.0056715342660509,
  "runs_as_root": 0.0018005654958289652,
  "recent_changed_file_count": 0.0011898044991027017,
  "deployment_target": 0.0011145750652679458,
  "recent_commit_count": 0.0005723493578403774,
  "unapplied_or_risky_migration_count": 0.0005407912478842721,
  "dependency_count": 0.00044006031105455384,
  "migration_count": 0.00030458357639454964,
  "has_healthcheck": 0.00011204722878358868,
  "workflow_has_dependency_caching": 1.0519369985417804e-05,
  "workflow_count": -2.390765905727991e-06,
  "env_var_count": -3.857102327971725e-05,
  "has_dockerignore": -0.00014456164510201486,
  "broad_version_constraint_count": -0.0001453585670705415
}
```

## Model and training details

- Model versions: `{"deployrisk": "deployrisk-baseline-1.2", "scikit_learn": "1.9.1", "python": "3.14.0"}`
- Hyperparameters: `{"dummy": {"strategy": "prior"}, "logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000}, "hist_gradient_boosting": {"max_iter": 100, "max_leaf_nodes": 15, "l2_regularization": 1.0, "class_imbalance": "balanced sample weights"}, "category_logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000}}`
- Feature names: `["dependency_count", "unpinned_dependency_count", "broad_version_constraint_count", "has_lockfile", "env_var_count", "missing_env_var_count", "dockerfile_risk_count", "unpinned_base_image", "runs_as_root", "has_healthcheck", "has_dockerignore", "workflow_count", "workflow_has_tests", "workflow_has_dependency_caching", "migration_count", "unapplied_or_risky_migration_count", "destructive_migration_count", "recent_changed_file_count", "infra_file_change_count", "recent_commit_count", "deployment_target"]`

## Known limitations

- Rows are synthetic and not linked to actual deployment or CI outcomes.
- The generator encodes known static-risk relationships, so evaluation may favor those patterns.
- Repository grouping reduces leakage but does not model temporal or organization-level shifts.
- Confidence and calibration apply only to this synthetic distribution.

## Data provenance

The dataset is generated synthetically from static repository signals. It is not labeled from actual deployments or CI runs and must not be used to claim expected production performance.
