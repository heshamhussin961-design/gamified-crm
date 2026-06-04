from datetime import datetime, timedelta

import pytest

import ml_scoring


def test_sigmoid():
    assert ml_scoring.sigmoid(0.0) == 0.5
    assert ml_scoring.sigmoid(100.0) > 0.99
    assert ml_scoring.sigmoid(-100.0) < 0.01

def test_extract_features():
    created_at = (datetime.utcnow() - timedelta(days=5)).isoformat()
    lead = {
        'contact_count': 3,
        'created_at': created_at,
        'project_id': 'proj-123',
        'phone': '971501234567',
        'email': 'client@example.com',
        'source': 'facebook'
    }

    features = ml_scoring.extract_features(lead, inbound_count=4, outbound_count=5)

    assert len(features) == len(ml_scoring.FEATURE_KEYS)
    # Check features matching FEATURE_KEYS:
    # 0: contact_count
    assert features[0] == 3.0
    # 1: days_since_created (should be approx 5)
    assert 4.9 < features[1] < 5.1
    # 2: inbound
    assert features[2] == 4.0
    # 3: outbound
    assert features[3] == 5.0
    # 4: project_present
    assert features[4] == 1.0
    # 5: phone_present
    assert features[5] == 1.0
    # 6: email_present
    assert features[6] == 1.0
    # 7: source_present
    assert features[7] == 1.0

def test_training_convergence():
    # Generate simple training data where y = 1 if feature_0 > 2 else 0
    X = []
    y = []
    for val in range(-5, 6):
        # We need to simulate the features list length
        features = [float(val)] + [0.0] * (len(ml_scoring.FEATURE_KEYS) - 1)
        X.append(features)
        y.append(1 if val > 0 else 0)

    classifier = ml_scoring.LogisticRegressionClassifier()
    metrics = classifier.train(X, y, epochs=500, lr=0.1)

    assert "error" not in metrics
    assert metrics["accuracy"] >= 0.8
    assert metrics["samples"] == len(X)

    # Test serialization
    data = classifier.to_json(metrics["means"], metrics["stds"])
    assert "weights" in data
    assert len(data["weights"]) == len(ml_scoring.FEATURE_KEYS)

    # Reconstruct and predict
    rebuilt = ml_scoring.LogisticRegressionClassifier.from_json(data)
    test_feature_pos = [3.0] + [0.0] * (len(ml_scoring.FEATURE_KEYS) - 1)
    test_feature_neg = [-3.0] + [0.0] * (len(ml_scoring.FEATURE_KEYS) - 1)

    assert rebuilt.predict_probability(test_feature_pos) > 0.5
    assert rebuilt.predict_probability(test_feature_neg) < 0.5
