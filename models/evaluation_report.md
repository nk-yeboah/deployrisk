# DeployRisk baseline model evaluation

> **Synthetic data only.** These metrics do not represent real-world performance.

## Dataset and split

- Dataset size: 5000
- Unique repositories: 2000
- Class balance: `{'succeeded': 3255, 'failed': 1745}`
- Repository counts (train/validation/test): 1200/400/400
- Feature schema version: 1.0

## Held-out test metrics

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| sigmoid_calibrated_logistic_regression | 0.782 | 0.727 | 0.566 | 0.637 | 0.833 | 0.733 | 0.152 |

## Validation calibration comparison

Calibration candidates use logistic regression with repository-grouped cross-validation. Candidate selection uses validation ROC-AUC minus Brier score; the held-out test is reserved for the selected model.

| Candidate | ROC-AUC | Brier | ECE |
|---|---:|---:|---:|
| uncalibrated_logistic_regression | 0.812 | 0.175 | 0.091 |
| sigmoid_calibrated_logistic_regression | 0.812 | 0.166 | 0.026 |
| isotonic_calibrated_logistic_regression | 0.812 | 0.166 | 0.038 |

Selected using validation metrics: `sigmoid_calibrated_logistic_regression` (ROC-AUC - Brier = 0.647).

### uncalibrated_logistic_regression

- Brier score: 0.1745
- Calibration summary: `{"expected_calibration_error": 0.09114180204843168, "maximum_bin_error": 0.18253354017112444, "populated_bins": 10}`

Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.07013470943330675,
    "observed_failure_rate": 0.024390243902439025,
    "sample_count": 82
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.149432054205612,
    "observed_failure_rate": 0.11560693641618497,
    "sample_count": 173
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.24985761833612885,
    "observed_failure_rate": 0.16129032258064516,
    "sample_count": 124
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3512981224083291,
    "observed_failure_rate": 0.21666666666666667,
    "sample_count": 120
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.4475391485106456,
    "observed_failure_rate": 0.2903225806451613,
    "sample_count": 93
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.550799192075916,
    "observed_failure_rate": 0.5384615384615384,
    "sample_count": 78
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6499801608553415,
    "observed_failure_rate": 0.5402298850574713,
    "sample_count": 87
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7457519309757221,
    "observed_failure_rate": 0.5632183908045977,
    "sample_count": 87
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8510303110533955,
    "observed_failure_rate": 0.7777777777777778,
    "sample_count": 90
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9408570141356976,
    "observed_failure_rate": 0.8382352941176471,
    "sample_count": 68
  }
]
```

### sigmoid_calibrated_logistic_regression

- Brier score: 0.1655
- Calibration summary: `{"expected_calibration_error": 0.025807067954028536, "maximum_bin_error": 0.10580987638574146, "populated_bins": 10}`

Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.06654260615872355,
    "observed_failure_rate": 0.08,
    "sample_count": 200
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.14726514430298246,
    "observed_failure_rate": 0.16145833333333334,
    "sample_count": 192
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.2470143524127544,
    "observed_failure_rate": 0.2413793103448276,
    "sample_count": 145
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3473644474972078,
    "observed_failure_rate": 0.37,
    "sample_count": 100
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.4511521489307142,
    "observed_failure_rate": 0.5569620253164557,
    "sample_count": 79
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.550332407506935,
    "observed_failure_rate": 0.5176470588235295,
    "sample_count": 85
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6466252230733595,
    "observed_failure_rate": 0.6379310344827587,
    "sample_count": 58
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7480649269463924,
    "observed_failure_rate": 0.7846153846153846,
    "sample_count": 65
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8468434266310356,
    "observed_failure_rate": 0.7962962962962963,
    "sample_count": 54
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9422771700144589,
    "observed_failure_rate": 0.9166666666666666,
    "sample_count": 24
  }
]
```

### isotonic_calibrated_logistic_regression

- Brier score: 0.1663
- Calibration summary: `{"expected_calibration_error": 0.037715257095321926, "maximum_bin_error": 0.1517998083774479, "populated_bins": 10}`

Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.0517615952093607,
    "observed_failure_rate": 0.06875,
    "sample_count": 160
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.12941473570058448,
    "observed_failure_rate": 0.1606425702811245,
    "sample_count": 249
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.2506070973170338,
    "observed_failure_rate": 0.2571428571428571,
    "sample_count": 140
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3484868791937089,
    "observed_failure_rate": 0.2903225806451613,
    "sample_count": 62
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.450895098519306,
    "observed_failure_rate": 0.5488721804511278,
    "sample_count": 133
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5432399180732433,
    "observed_failure_rate": 0.4523809523809524,
    "sample_count": 42
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.646776264599585,
    "observed_failure_rate": 0.6486486486486487,
    "sample_count": 74
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.749032365460573,
    "observed_failure_rate": 0.75,
    "sample_count": 32
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8448907192032227,
    "observed_failure_rate": 0.8333333333333334,
    "sample_count": 78
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9642998083774479,
    "observed_failure_rate": 0.8125,
    "sample_count": 32
  }
]
```


## Confusion matrices

### sigmoid_calibrated_logistic_regression

Rows = actual [succeeded, failed]; columns = predicted.

`[[571, 69], [141, 184]]`

Per-class metrics:

```json
{
  "succeeded": {
    "precision": 0.8019662921348315,
    "recall": 0.8921875,
    "f1-score": 0.8446745562130178,
    "support": 640.0
  },
  "failed": {
    "precision": 0.7272727272727273,
    "recall": 0.5661538461538461,
    "f1-score": 0.6366782006920415,
    "support": 325.0
  },
  "accuracy": 0.7823834196891192,
  "macro avg": {
    "precision": 0.7646195097037793,
    "recall": 0.7291706730769231,
    "f1-score": 0.7406763784525296,
    "support": 965.0
  },
  "weighted avg": {
    "precision": 0.7768104283211695,
    "recall": 0.7823834196891192,
    "f1-score": 0.7746239701567306,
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
    "mean_predicted_probability": 0.06535207498199126,
    "observed_failure_rate": 0.046242774566473986,
    "sample_count": 173
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.14746110577001573,
    "observed_failure_rate": 0.1179245283018868,
    "sample_count": 212
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.25212747093327154,
    "observed_failure_rate": 0.25806451612903225,
    "sample_count": 124
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3513661416527314,
    "observed_failure_rate": 0.29523809523809524,
    "sample_count": 105
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.4557542906757076,
    "observed_failure_rate": 0.45918367346938777,
    "sample_count": 98
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5487515325729282,
    "observed_failure_rate": 0.6438356164383562,
    "sample_count": 73
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6480607371908321,
    "observed_failure_rate": 0.5925925925925926,
    "sample_count": 54
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7549877558316433,
    "observed_failure_rate": 0.7719298245614035,
    "sample_count": 57
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8525940011036179,
    "observed_failure_rate": 0.8431372549019608,
    "sample_count": 51
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.929029981517314,
    "observed_failure_rate": 1.0,
    "sample_count": 18
  }
]
```
Calibration summary:

```json
{
  "expected_calibration_error": 0.03025414676038339,
  "maximum_bin_error": 0.09508408386542799,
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
    "roc_auc_mean": 0.821303567126235,
    "accuracy_mean": 0.7500758477824718
  },
  "hist_gradient_boosting": {
    "folds": 5,
    "roc_auc_mean": 0.8042535630199513,
    "accuracy_mean": 0.7441401471283867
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
      "configuration": 161,
      "docker": 165,
      "ci_workflow": 151,
      "database_migration": 125,
      "test_build": 133
    },
    "validation": {
      "dependency": 97,
      "configuration": 59,
      "docker": 50,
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
    "precision": 0.37777777777777777,
    "recall": 0.16346153846153846,
    "f1-score": 0.22818791946308725,
    "support": 104.0
  },
  "configuration": {
    "precision": 0.15555555555555556,
    "recall": 0.15217391304347827,
    "f1-score": 0.15384615384615385,
    "support": 46.0
  },
  "docker": {
    "precision": 0.16393442622950818,
    "recall": 0.23255813953488372,
    "f1-score": 0.19230769230769232,
    "support": 43.0
  },
  "ci_workflow": {
    "precision": 0.16176470588235295,
    "recall": 0.21568627450980393,
    "f1-score": 0.18487394957983194,
    "support": 51.0
  },
  "database_migration": {
    "precision": 0.21739130434782608,
    "recall": 0.20833333333333334,
    "f1-score": 0.2127659574468085,
    "support": 48.0
  },
  "test_build": {
    "precision": 0.16666666666666666,
    "recall": 0.30303030303030304,
    "f1-score": 0.21505376344086022,
    "support": 33.0
  },
  "accuracy": 0.2,
  "macro avg": {
    "precision": 0.20718173940994788,
    "recall": 0.21254058365222347,
    "f1-score": 0.19783923934740566,
    "support": 325.0
  },
  "weighted avg": {
    "precision": 0.2390104842492583,
    "recall": 0.2,
    "f1-score": 0.20251018169194318,
    "support": 325.0
  }
}
```

## Feature importance

- Source: permutation importance on training rows
```json
{
  "unpinned_dependency_count": 0.17735992502558126,
  "missing_env_var_count": 0.07070753920059158,
  "workflow_has_tests": 0.020498267491640187,
  "infra_file_change_count": 0.010705052804049616,
  "destructive_migration_count": 0.00815330866062917,
  "has_lockfile": 0.007679937011287663,
  "dockerfile_risk_count": 0.006135183467375589,
  "unpinned_base_image": 0.005688588396178584,
  "runs_as_root": 0.0018407303630457728,
  "recent_changed_file_count": 0.001253558256589682,
  "deployment_target": 0.0011287602763087046,
  "recent_commit_count": 0.0005870127220622227,
  "dependency_count": 0.0004717778054044164,
  "pending_migration_count": 0.0003831600824973543,
  "migration_count": 0.0003348666112008569,
  "has_healthcheck": 0.00011380045711443613,
  "workflow_has_dependency_caching": 2.693596253825851e-05,
  "workflow_count": 2.0560586789564184e-05,
  "env_var_count": -1.9604280427354404e-05,
  "broad_version_constraint_count": -0.00011730691377627907,
  "has_dockerignore": -0.00014519918267685838
}
```

## Model and training details

- Model versions: `{"deployrisk": "deployrisk-baseline-1.1", "scikit_learn": "1.9.1", "python": "3.14.0"}`
- Hyperparameters: `{"dummy": {"strategy": "prior"}, "logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000}, "hist_gradient_boosting": {"max_iter": 100, "max_leaf_nodes": 15, "l2_regularization": 1.0, "class_imbalance": "balanced sample weights"}, "category_logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000}}`
- Feature names: `["dependency_count", "unpinned_dependency_count", "broad_version_constraint_count", "has_lockfile", "env_var_count", "missing_env_var_count", "dockerfile_risk_count", "unpinned_base_image", "runs_as_root", "has_healthcheck", "has_dockerignore", "workflow_count", "workflow_has_tests", "workflow_has_dependency_caching", "migration_count", "pending_migration_count", "destructive_migration_count", "recent_changed_file_count", "infra_file_change_count", "recent_commit_count", "deployment_target"]`

## Known limitations

- Rows are synthetic and not linked to actual deployment or CI outcomes.
- The generator encodes known static-risk relationships, so evaluation may favor those patterns.
- Repository grouping reduces leakage but does not model temporal or organization-level shifts.
- Confidence and calibration apply only to this synthetic distribution.

## Data provenance

The dataset is generated synthetically from static repository signals. It is not labeled from actual deployments or CI runs and must not be used to claim expected production performance.
