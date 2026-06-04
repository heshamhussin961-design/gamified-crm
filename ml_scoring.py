"""
🤖 ML Scoring Module — Pure Python Logistic Regression
Includes Stochastic Gradient Descent training, validation, and feature extraction.
Zero heavy dependencies (numpy/scikit-learn) required.
"""

import logging
import math
from datetime import datetime

logger = logging.getLogger(__name__)

# Feature keys for the model
FEATURE_KEYS = [
    'contact_count',
    'days_since_created',
    'inbound_messages_count',
    'outbound_messages_count',
    'project_present',
    'phone_present',
    'email_present',
    'source_present',
]

def sigmoid(z: float) -> float:
    """Standard sigmoid activation function."""
    try:
        if z < -500:
            return 0.0
        if z > 500:
            return 1.0
        return 1.0 / (1.0 + math.exp(-z))
    except OverflowError:
        return 0.0 if z < 0 else 1.0

def extract_features(lead: dict, inbound_count: int = 0, outbound_count: int = 0) -> list:
    """
    Extract numerical features from a lead record and message counts.
    Returns a list of floats matching FEATURE_KEYS.
    """
    # 1. Contact Count
    contact_count = float(lead.get('contact_count') or 0)

    # 2. Days since creation
    created_at_str = lead.get('created_at')
    days_since_created = 0.0
    if created_at_str:
        try:
            # Parse datetime string
            # Handle formats like "2026-06-04T16:16:30.123+00:00" or simple iso
            clean_date = created_at_str.split('+')[0].split('Z')[0]
            if '.' in clean_date:
                dt = datetime.strptime(clean_date, "%Y-%m-%dT%H:%M:%S.%f")
            else:
                dt = datetime.strptime(clean_date, "%Y-%m-%dT%H:%M:%S")
            days_since_created = max(0.1, (datetime.utcnow() - dt).days + ((datetime.utcnow() - dt).seconds / 86400.0))
        except Exception:
            days_since_created = 1.0

    # 3. Message Counts
    inbound = float(inbound_count)
    outbound = float(outbound_count)

    # 4. Presence binary indicators
    project_present = 1.0 if lead.get('project_id') else 0.0
    phone_present = 1.0 if lead.get('phone') or lead.get('phone_clean') else 0.0
    email_present = 1.0 if lead.get('email') else 0.0
    source_present = 1.0 if lead.get('source') else 0.0

    return [
        contact_count,
        days_since_created,
        inbound,
        outbound,
        project_present,
        phone_present,
        email_present,
        source_present,
    ]

class LogisticRegressionClassifier:
    def __init__(self, weights: list = None, bias: float = 0.0):
        self.weights = weights if weights else [0.0] * len(FEATURE_KEYS)
        self.bias = bias

    def predict(self, features: list) -> float:
        """Predict probability of conversion (0.0 to 1.0)."""
        if len(features) != len(self.weights):
            # Fallback if feature length mismatch
            return 0.5
        z = sum(w * x for w, x in zip(self.weights, features, strict=False)) + self.bias
        return sigmoid(z)

    def train(self, X: list, y: list, epochs: int = 1000, lr: float = 0.01) -> dict:
        """
        Train the model using Gradient Descent with Cross-Entropy Loss.
        X: list of lists (features)
        y: list of targets (0 or 1)
        """
        n_samples = len(X)
        if n_samples == 0:
            return {"error": "No training samples provided"}

        n_features = len(FEATURE_KEYS)
        self.weights = [0.0] * n_features
        self.bias = 0.0

        # Scaling: Z-score normalization params (mean, std) for better convergence
        means = [0.0] * n_features
        stds = [1.0] * n_features

        for j in range(n_features):
            col = [X[i][j] for i in range(n_samples)]
            means[j] = sum(col) / n_samples
            # Compute standard deviation
            variance = sum((x - means[j])**2 for x in col) / n_samples
            stds[j] = math.sqrt(variance) if variance > 1e-9 else 1.0

        # Normalize training features
        X_norm = []
        for i in range(n_samples):
            x_norm = [(X[i][j] - means[j]) / stds[j] for j in range(n_features)]
            X_norm.append(x_norm)

        # Gradient Descent Loop
        for _ in range(epochs):
            dw = [0.0] * n_features
            db = 0.0
            loss = 0.0

            for i in range(n_samples):
                xi = X_norm[i]
                yi = y[i]

                # Predict
                z = sum(w * x for w, x in zip(self.weights, xi, strict=False)) + self.bias
                pi = sigmoid(z)

                # Error
                error = pi - yi

                # Gradients
                for j in range(n_features):
                    dw[j] += error * xi[j]
                db += error

                # Add log loss (with clipping to prevent log(0))
                p_clipped = max(1e-15, min(1.0 - 1e-15, pi))
                loss += - (yi * math.log(p_clipped) + (1 - yi) * math.log(1 - p_clipped))

            # Update weights and bias
            for j in range(n_features):
                self.weights[j] -= lr * (dw[j] / n_samples)
            self.bias -= lr * (db / n_samples)

        # Calculate training performance metrics on normalized features
        correct = 0
        tp, fp, fn, tn = 0, 0, 0, 0
        for i in range(n_samples):
            xi = X_norm[i]
            yi = y[i]
            z = sum(w * x for w, x in zip(self.weights, xi, strict=False)) + self.bias
            pi = sigmoid(z)
            pred = 1 if pi >= 0.5 else 0
            if pred == yi:
                correct += 1
            if pred == 1 and yi == 1:
                tp += 1
            elif pred == 1 and yi == 0:
                fp += 1
            elif pred == 0 and yi == 1:
                fn += 1
            elif pred == 0 and yi == 0:
                tn += 1

        accuracy = correct / n_samples
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1_score = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        return {
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
            "f1_score": f1_score,
            "weights": self.weights,
            "bias": self.bias,
            "means": means,
            "stds": stds,
            "samples": n_samples,
            "trained_at": datetime.utcnow().isoformat()
        }

    def to_json(self, means: list, stds: list) -> dict:
        """Serialize weights and normalization parameters."""
        return {
            "weights": self.weights,
            "bias": self.bias,
            "means": means,
            "stds": stds,
            "feature_keys": FEATURE_KEYS
        }

    @classmethod
    def from_json(cls, data: dict):
        """Reconstruct model from serialized data."""
        if not data or "weights" not in data:
            return cls()
        model = cls(weights=data["weights"], bias=data.get("bias", 0.0))
        model.means = data.get("means", [0.0] * len(FEATURE_KEYS))
        model.stds = data.get("stds", [1.0] * len(FEATURE_KEYS))
        return model

    def predict_probability(self, features: list) -> float:
        """Predict conversion probability, applying scaling if means/stds exist."""
        means = getattr(self, "means", [0.0] * len(FEATURE_KEYS))
        stds = getattr(self, "stds", [1.0] * len(FEATURE_KEYS))

        # Normalize features
        norm_features = []
        for j in range(len(features)):
            val = (features[j] - means[j]) / stds[j] if j < len(stds) else features[j]
            norm_features.append(val)

        return self.predict(norm_features)
