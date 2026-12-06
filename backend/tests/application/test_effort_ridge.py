import numpy as np
import pytest

from app.application.estimation.ridge import RidgeRegression


def test_learns_a_clear_linear_pattern():
    features = [[d] for d in (1, 2, 3, 4, 5) for _ in range(4)]
    targets = [0.1 * row[0] for row in features]

    model = RidgeRegression(alpha=0.01).fit(features, targets)

    assert model.predict([[1], [5]]) == pytest.approx([0.1, 0.5], abs=0.01)


def test_no_signal_predicts_the_prior():
    features = [[3.0, 20.0]] * 6
    targets = [0.4] * 6

    # Constant features carry no signal; a heavy penalty keeps the
    # intercept at the prior too.
    model = RidgeRegression(alpha=1e6).fit(features, targets, prior=-0.2)

    assert model.predict([[3.0, 20.0]])[0] == pytest.approx(-0.2, abs=1e-3)


def test_stronger_penalty_stays_closer_to_the_prior():
    features = [[d] for d in (1, 2, 3, 4, 5)]
    targets = [0.3 * d for d in (1, 2, 3, 4, 5)]

    weak = RidgeRegression(alpha=0.1).fit(features, targets).predict([[5]])
    strong = RidgeRegression(alpha=50).fit(features, targets).predict([[5]])

    assert abs(strong[0]) < abs(weak[0])


def test_handles_constant_feature_columns():
    features = [[3, d] for d in (1, 2, 3, 4)]
    targets = [0.0, 0.1, 0.2, 0.3]

    prediction = RidgeRegression().fit(features, targets).predict([[3, 2]])

    assert np.isfinite(prediction).all()


def test_rejects_mismatched_rows():
    with pytest.raises(ValueError):
        RidgeRegression().fit([[1], [2]], [0.1])

    with pytest.raises(ValueError):
        RidgeRegression().fit([], [])


def test_predict_before_fit_fails():
    with pytest.raises(RuntimeError):
        RidgeRegression().predict([[1]])


def test_alpha_must_be_positive():
    with pytest.raises(ValueError):
        RidgeRegression(alpha=0)
