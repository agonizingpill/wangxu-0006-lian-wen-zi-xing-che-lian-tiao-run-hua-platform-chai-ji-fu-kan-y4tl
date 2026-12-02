"""Fit an RBF one-class SVM to a single frozen fixture reference profile."""
import hashlib
import json

from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

from domain.signals import feature_vector

DIGEST_FIELDS = ("trace_code", "batch_code", "rpm", "tension_n", "start_nm", "steady_nm", "ripple_nm")


def fit(reference):
    estimator = make_pipeline(RobustScaler(), OneClassSVM(nu=0.1, kernel="rbf", gamma="scale"))
    estimator.fit([feature_vector(row) for row in reference])
    return estimator


def margins(estimator, observations):
    if not observations:
        return []
    return [float(value) for value in estimator.decision_function(
        [feature_vector(row) for row in observations]
    )]


def profile_digest(reference):
    canonical = [{field: row[field] for field in DIGEST_FIELDS} for row in reference]
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def novelty(reference, observed):
    estimator = fit(reference)
    margin = margins(estimator, [observed])[0]
    return margin, profile_digest(reference)
