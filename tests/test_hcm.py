import numpy as np

from abitur_mathe.hcm import hare_niemeyer


def test_hare_niemeyer_sums_to_budget():
    w = np.array([1.0, 2.0, 3.0])
    b = 100
    r = hare_niemeyer(w, b)
    assert r.sum() == b
    assert len(r) == 3


def test_hare_niemeyer_zero_weights_fallback():
    w = np.zeros(4)
    r = hare_niemeyer(w, 10)
    assert r.sum() == 10
