# DeployRisk baseline model evaluation

> **Synthetic data only.** These metrics do not represent real-world performance.

## Dataset and split

- Dataset size: 500
- Unique repositories: 400
- Class balance: `{'succeeded': 331, 'failed': 169}`
- Repository counts (train/validation/test): 240/80/80
- Feature schema version: 1.0

## Held-out test metrics

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| dummy | 0.598 | 0.000 | 0.000 | 0.000 | 0.500 | 0.701 | 0.247 |
| logistic_regression | 0.701 | 0.625 | 0.641 | 0.633 | 0.773 | 0.683 | 0.194 |
| hist_gradient_boosting | 0.629 | 0.548 | 0.436 | 0.486 | 0.611 | 0.512 | 0.267 |

## Confusion matrices

### dummy

Rows = actual [succeeded, failed]; columns = predicted.

`[[58, 0], [39, 0]]`

Per-class metrics:

```json
{
  "succeeded": {
    "precision": 0.5979381443298969,
    "recall": 1.0,
    "f1-score": 0.7483870967741936,
    "support": 58.0
  },
  "failed": {
    "precision": 0.0,
    "recall": 0.0,
    "f1-score": 0.0,
    "support": 39.0
  },
  "accuracy": 0.5979381443298969,
  "macro avg": {
    "precision": 0.29896907216494845,
    "recall": 0.5,
    "f1-score": 0.3741935483870968,
    "support": 97.0
  },
  "weighted avg": {
    "precision": 0.3575300244446806,
    "recall": 0.5979381443298969,
    "f1-score": 0.44748919188560027,
    "support": 97.0
  }
}
```
Calibration bins:

```json
[
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.32258064516129037,
    "observed_failure_rate": 0.4020618556701031,
    "sample_count": 97
  }
]
```

### logistic_regression

Rows = actual [succeeded, failed]; columns = predicted.

`[[43, 15], [14, 25]]`

Per-class metrics:

```json
{
  "succeeded": {
    "precision": 0.7543859649122807,
    "recall": 0.7413793103448276,
    "f1-score": 0.7478260869565218,
    "support": 58.0
  },
  "failed": {
    "precision": 0.625,
    "recall": 0.6410256410256411,
    "f1-score": 0.6329113924050633,
    "support": 39.0
  },
  "accuracy": 0.7010309278350515,
  "macro avg": {
    "precision": 0.6896929824561404,
    "recall": 0.6912024756852344,
    "f1-score": 0.6903687396807925,
    "support": 97.0
  },
  "weighted avg": {
    "precision": 0.7023648037619822,
    "recall": 0.7010309278350515,
    "f1-score": 0.7016232716213993,
    "support": 97.0
  }
}
```
Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.07679129182715715,
    "observed_failure_rate": 0.0,
    "sample_count": 6
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.1577067215531692,
    "observed_failure_rate": 0.16666666666666666,
    "sample_count": 12
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.2536757282494893,
    "observed_failure_rate": 0.0,
    "sample_count": 11
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.3473415624902578,
    "observed_failure_rate": 0.4,
    "sample_count": 15
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.45987531760914047,
    "observed_failure_rate": 0.46153846153846156,
    "sample_count": 13
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5439243461785975,
    "observed_failure_rate": 0.4444444444444444,
    "sample_count": 9
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.638841911713496,
    "observed_failure_rate": 0.875,
    "sample_count": 8
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7620222428070252,
    "observed_failure_rate": 0.5,
    "sample_count": 14
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.848886907532807,
    "observed_failure_rate": 0.6,
    "sample_count": 5
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9344467191391451,
    "observed_failure_rate": 1.0,
    "sample_count": 4
  }
]
```

### hist_gradient_boosting

Rows = actual [succeeded, failed]; columns = predicted.

`[[44, 14], [22, 17]]`

Per-class metrics:

```json
{
  "succeeded": {
    "precision": 0.6666666666666666,
    "recall": 0.7586206896551724,
    "f1-score": 0.7096774193548387,
    "support": 58.0
  },
  "failed": {
    "precision": 0.5483870967741935,
    "recall": 0.4358974358974359,
    "f1-score": 0.4857142857142857,
    "support": 39.0
  },
  "accuracy": 0.6288659793814433,
  "macro avg": {
    "precision": 0.60752688172043,
    "recall": 0.5972590627763041,
    "f1-score": 0.5976958525345623,
    "support": 97.0
  },
  "weighted avg": {
    "precision": 0.6191109633078372,
    "recall": 0.6288659793814433,
    "f1-score": 0.6196303862416267,
    "support": 97.0
  }
}
```
Calibration bins:

```json
[
  {
    "lower_bound": 0.0,
    "upper_bound": 0.1,
    "mean_predicted_probability": 0.04537258663472698,
    "observed_failure_rate": 0.30434782608695654,
    "sample_count": 23
  },
  {
    "lower_bound": 0.1,
    "upper_bound": 0.2,
    "mean_predicted_probability": 0.15347409402230067,
    "observed_failure_rate": 0.5,
    "sample_count": 12
  },
  {
    "lower_bound": 0.2,
    "upper_bound": 0.3,
    "mean_predicted_probability": 0.2561832781067798,
    "observed_failure_rate": 0.15384615384615385,
    "sample_count": 13
  },
  {
    "lower_bound": 0.3,
    "upper_bound": 0.4,
    "mean_predicted_probability": 0.35693858892902625,
    "observed_failure_rate": 0.5714285714285714,
    "sample_count": 7
  },
  {
    "lower_bound": 0.4,
    "upper_bound": 0.5,
    "mean_predicted_probability": 0.4623383426272648,
    "observed_failure_rate": 0.2727272727272727,
    "sample_count": 11
  },
  {
    "lower_bound": 0.5,
    "upper_bound": 0.6,
    "mean_predicted_probability": 0.5623608473653561,
    "observed_failure_rate": 0.5,
    "sample_count": 8
  },
  {
    "lower_bound": 0.6,
    "upper_bound": 0.7,
    "mean_predicted_probability": 0.6360478403690253,
    "observed_failure_rate": 0.75,
    "sample_count": 4
  },
  {
    "lower_bound": 0.7,
    "upper_bound": 0.8,
    "mean_predicted_probability": 0.7500833517709322,
    "observed_failure_rate": 0.5,
    "sample_count": 10
  },
  {
    "lower_bound": 0.8,
    "upper_bound": 0.9,
    "mean_predicted_probability": 0.8514080617268149,
    "observed_failure_rate": 0.5,
    "sample_count": 8
  },
  {
    "lower_bound": 0.9,
    "upper_bound": 1.0,
    "mean_predicted_probability": 0.9388453065823392,
    "observed_failure_rate": 1.0,
    "sample_count": 1
  }
]
```

## Selected model cross-validation

- Selected: `logistic_regression`
- Validation ROC-AUC:

```json
{
  "dummy": 0.5,
  "logistic_regression": 0.7140092879256965,
  "hist_gradient_boosting": 0.6950464396284829
}
```
- Group-aware CV:

```json
{
  "dummy": {
    "folds": 5,
    "roc_auc_mean": 0.5,
    "accuracy_mean": 0.6903954802259887
  },
  "logistic_regression": {
    "folds": 5,
    "roc_auc_mean": 0.7552050024418445,
    "accuracy_mean": 0.7140677966101695
  },
  "hist_gradient_boosting": {
    "folds": 5,
    "roc_auc_mean": 0.728598125719435,
    "accuracy_mean": 0.7070621468926553
  }
}
```

## Category prediction

```json
{
  "dependency": {
    "precision": 0.18181818181818182,
    "recall": 0.14285714285714285,
    "f1-score": 0.16,
    "support": 14.0
  },
  "configuration": {
    "precision": 0.25,
    "recall": 0.14285714285714285,
    "f1-score": 0.18181818181818182,
    "support": 7.0
  },
  "docker": {
    "precision": 0.2857142857142857,
    "recall": 0.4,
    "f1-score": 0.3333333333333333,
    "support": 5.0
  },
  "ci_workflow": {
    "precision": 0.14285714285714285,
    "recall": 0.3333333333333333,
    "f1-score": 0.2,
    "support": 3.0
  },
  "database_migration": {
    "precision": 0.25,
    "recall": 0.16666666666666666,
    "f1-score": 0.2,
    "support": 6.0
  },
  "test_build": {
    "precision": 0.0,
    "recall": 0.0,
    "f1-score": 0.0,
    "support": 4.0
  },
  "accuracy": 0.1794871794871795,
  "macro avg": {
    "precision": 0.18506493506493504,
    "recall": 0.1976190476190476,
    "f1-score": 0.17919191919191915,
    "support": 39.0
  },
  "weighted avg": {
    "precision": 0.1962204462204462,
    "recall": 0.1794871794871795,
    "f1-score": 0.17895881895881896,
    "support": 39.0
  }
}
```

## Feature importance

```json
{
  "unpinned_dependency_count": 0.10359563807839671,
  "missing_env_var_count": 0.09622752726201,
  "workflow_has_tests": 0.027556734453286175,
  "has_lockfile": 0.02092543471853814,
  "recent_changed_file_count": 0.014294134983790174,
  "runs_as_root": 0.011641615089890959,
  "destructive_migration_count": 0.009431181844974934,
  "dependency_count": 0.007220748600058946,
  "unpinned_base_image": 0.005894488653109338,
  "infra_file_change_count": 0.0032419687592101973,
  "migration_count": 0.002210433244916025,
  "broad_version_constraint_count": 0.0010315355142941722,
  "env_var_count": 0.0010315355142941722,
  "has_dockerignore": 3.700743415417188e-17,
  "dockerfile_risk_count": -0.0005894488653109079,
  "recent_commit_count": -0.0005894488653109079,
  "workflow_has_dependency_caching": -0.0007368110816386627,
  "deployment_target": -0.0007368110816386627,
  "workflow_count": -0.001178897730621779,
  "pending_migration_count": -0.003241968759210123,
  "has_healthcheck": -0.006336575302092566
}
```

## Model and training details

- Model versions: `{"deployrisk": "deployrisk-baseline-1.0", "scikit_learn": "1.9.1", "python": "3.14.0"}`
- Hyperparameters: `{"dummy": {"strategy": "prior"}, "logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000}, "hist_gradient_boosting": {"max_iter": 100, "max_leaf_nodes": 15, "l2_regularization": 1.0, "class_imbalance": "balanced sample weights"}, "category_logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000}}`
- Feature names: `["dependency_count", "unpinned_dependency_count", "broad_version_constraint_count", "has_lockfile", "env_var_count", "missing_env_var_count", "dockerfile_risk_count", "unpinned_base_image", "runs_as_root", "has_healthcheck", "has_dockerignore", "workflow_count", "workflow_has_tests", "workflow_has_dependency_caching", "migration_count", "pending_migration_count", "destructive_migration_count", "recent_changed_file_count", "infra_file_change_count", "recent_commit_count", "deployment_target"]`

## Known limitations

- Rows are synthetic and not linked to actual deployment or CI outcomes.
- The generator encodes known static-risk relationships, so evaluation may favor those patterns.
- Repository grouping reduces leakage but does not model temporal or organization-level shifts.
- Confidence and calibration apply only to this synthetic distribution.

## Data provenance

The dataset is generated synthetically from static repository signals. It is not labeled from actual deployments or CI runs and must not be used to claim expected production performance.
