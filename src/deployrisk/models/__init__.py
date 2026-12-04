"""Machine-learning training, evaluation, and inference for deployment risk prediction."""

from deployrisk.models.dataset import FAILURE_CATEGORIES, MODEL_FEATURES, SCHEMA_VERSION
from deployrisk.models.predictor import predict_features
from deployrisk.models.synthetic_generator import generate_synthetic_dataset
from deployrisk.models.training import train_models

__all__ = [
    "FAILURE_CATEGORIES",
    "MODEL_FEATURES",
    "SCHEMA_VERSION",
    "generate_synthetic_dataset",
    "predict_features",
    "train_models",
]
