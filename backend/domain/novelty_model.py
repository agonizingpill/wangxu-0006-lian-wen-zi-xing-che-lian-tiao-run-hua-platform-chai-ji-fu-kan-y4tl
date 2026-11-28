"""Fit an RBF one-class SVM to a single frozen fixture reference profile."""
import hashlib
import json

from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

from domain.signals import feature_vector


def novelty(reference, observed):
    vectors = [feature_vector(row) for row in reference]
    estimator = make_pipeline(RobustScaler(), OneClassSVM(nu=0.1, kernel="rbf", gamma="scale"))
    estimator.fit(vectors)
    margin = float(estimator.decision_function([feature_vector(observed)])[0])
    digest = hashlib.sha256(json.dumps(reference, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return margin, digest
