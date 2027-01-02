"""Check the introductory sensitivity analysis against its analytic solution."""

import numpy as np

from tutorials.sensitivity_analysis_intro import run_example


def test_sensitivity_analysis_intro(tmp_path):
    sample_count, results = run_example(str(tmp_path))
    assert sample_count == 27
    np.testing.assert_allclose(results.describe("y", "mean"), [0.0], atol=1e-10, rtol=0)
    np.testing.assert_allclose(results.describe("y", "var"), [8.0 / 3.0], atol=1e-10, rtol=0)

    first = results.sobols_first("y")
    total = results.sobols_total("y")
    second = results.sobols_second("y")
    for name, expected_first, expected_total in (
        ("x1", 0.5, 0.875),
        ("x2", 0.125, 0.5),
        ("x3", 0.0, 0.0),
    ):
        np.testing.assert_allclose(first[name], [expected_first], atol=1e-10, rtol=0)
        np.testing.assert_allclose(total[name], [expected_total], atol=1e-10, rtol=0)
    np.testing.assert_allclose(second["x1"]["x2"], [0.375], atol=1e-10, rtol=0)
    np.testing.assert_allclose(second["x1"]["x3"], [0.0], atol=1e-10, rtol=0)
    np.testing.assert_allclose(second["x2"]["x3"], [0.0], atol=1e-10, rtol=0)
