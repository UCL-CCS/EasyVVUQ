import os
import easyvvuq as uq
import numpy as np
import chaospy as cp
import pytest
import logging
import pandas as pd
import math
from easyvvuq.analysis.pce_analysis import PCEAnalysisResults

def my_func1(x):
    # for the function, the exact (1st-order)
    # derivative indices are known analytically

    assert(len(x) == 2)
    
    f = x[0]**2 +2*x[0]*x[1] + 4*x[1]**2

    #df_dx1 = 2*x[0] + 2*x[1]
    #df_dx2 = 2*x[0] + 8*x[1]

    return f


@pytest.fixture
def sampler():
    # Create the sampler
    vary = {
        "x1": cp.Normal(0.0, 1.0),
        "x2": cp.Normal(0.0, 1.0)
    }

    nominal_value = {
        "x1": 1.,
        "x2": 1.
    }

    s = uq.sampling.PCESampler(vary=vary, polynomial_order=3, nominal_value=nominal_value, regression=True, relative_analysis=False)
    return s

@pytest.fixture
def sampler_relative():
    # Create the sampler
    vary = {
        "x1": cp.Normal(0.0, 1.0),
        "x2": cp.Normal(0.0, 1.0)
    }

    nominal_value = {
        "x1": 1.,
        "x2": 1.
    }

    s = uq.sampling.PCESampler(vary=vary, polynomial_order=3, nominal_value=nominal_value, regression=True, relative_analysis=True)
    return s

@pytest.fixture
def data(sampler):
    # fix random seed to make this test deterministic
    np.random.seed(10000000)
    
    data = {('run_id', 0): [], ('x1', 0): [], ('x2', 0): [], ('f', 0): []}
    for run_id, sample in enumerate(sampler):
        data[('run_id', 0)].append(run_id)
        data[('x1', 0)].append(sample['x1'])
        data[('x2', 0)].append(sample['x2'])

        f = my_func1([sample['x1'], sample['x2']])
        data[('f', 0)].append(f)
    df = pd.DataFrame(data)
    return sampler, df


@pytest.fixture
def data_vectors(sampler):
    np.random.seed(10000000)
    
    data = {('run_id', 0): [], ('x1', 0): [], ('x2', 0): [],
            ('g', 0): [], ('g', 1): [], ('g', 2): [], ('h', 0): [], ('h', 1): []}
    for run_id, sample in enumerate(sampler):
        data[('run_id', 0)].append(run_id)
        data[('x1', 0)].append(sample['x1'])
        data[('x2', 0)].append(sample['x2'])

        f = my_func1([sample['x1'], sample['x2']])
        data[('g', 0)].append(f)
        data[('g', 1)].append(f + 5)
        data[('g', 2)].append(f + 10)
        data[('h', 0)].append(2*f)
        data[('h', 1)].append(4*f)
    df = pd.DataFrame(data)
    return sampler, df

@pytest.fixture
def data_vectors_relative(sampler_relative):
    np.random.seed(10000000)
    
    data = {('run_id', 0): [], ('x1', 0): [], ('x2', 0): [],
            ('g', 0): [], ('g', 1): [], ('g', 2): [], ('h', 0): [], ('h', 1): []}
    for run_id, sample in enumerate(sampler_relative):
        data[('run_id', 0)].append(run_id)
        data[('x1', 0)].append(sample['x1'])
        data[('x2', 0)].append(sample['x2'])

        f = my_func1([sample['x1'], sample['x2']])
        data[('g', 0)].append(f)
        data[('g', 1)].append(f + 5)
        data[('g', 2)].append(f + 10)
        data[('h', 0)].append(2*f)
        data[('h', 1)].append(4*f)
    df = pd.DataFrame(data)
    return sampler_relative, df


@pytest.fixture
def results(data):
    # Post-processing analysis
    mc_sampler, df = data
    analysis = uq.analysis.PCEAnalysis(sampler=mc_sampler, qoi_cols=['f'])
    results = analysis.analyse(df)
    return results


@pytest.fixture
def results_vectors(data_vectors):
    # Post-processing analysis
    sampler, df = data_vectors
    analysis = uq.analysis.PCEAnalysis(sampler=sampler, qoi_cols=['g', 'h'])
    results = analysis.analyse(df)
    return results


@pytest.fixture
def results_vectors_relative(data_vectors_relative):
    # Post-processing analysis
    sampler, df = data_vectors_relative
    analysis = uq.analysis.PCEAnalysis(sampler=sampler, qoi_cols=['g', 'h'])
    results = analysis.analyse(df)
    return results

def test_results(results):
    assert (isinstance(results, PCEAnalysisResults))

    derivatives_first_x1 = results._get_derivatives_first('f', 'x1')
    derivatives_first_x2 = results._get_derivatives_first('f', 'x2')
    assert (derivatives_first_x1 == pytest.approx(4.0, 0.001))
    assert (derivatives_first_x2 == pytest.approx(10.0, 0.001))

def test_results_vec(results_vectors):
    assert (isinstance(results_vectors, PCEAnalysisResults))
    
    # Different access modes
    assert (results_vectors.derivatives_first()['g']['x1'][0] == pytest.approx(results_vectors.derivatives_first('g')['x1'][0]))
    assert (results_vectors.derivatives_first()['g']['x1'][0] == pytest.approx(results_vectors.derivatives_first('g', 'x1')[0]))

    # Numerical values
    assert (results_vectors.derivatives_first('g')['x1'][0] == pytest.approx(4.0))
    assert (results_vectors.derivatives_first('g')['x2'][0] == pytest.approx(10.0))
    assert (results_vectors.derivatives_first('g')['x1'][1] == pytest.approx(4.0))
    assert (results_vectors.derivatives_first('g')['x2'][1] == pytest.approx(10.0))
    assert (results_vectors.derivatives_first('g')['x1'][2] == pytest.approx(4.0))
    assert (results_vectors.derivatives_first('g')['x2'][2] == pytest.approx(10.0))

    # since h[0] = my_func1(p)*2
    assert (results_vectors.derivatives_first('h')['x1'][0] == pytest.approx(2*4.0))
    assert (results_vectors.derivatives_first('h')['x2'][0] == pytest.approx(2*10.0))
    # since h[0] = my_func1(p)*4
    assert (results_vectors.derivatives_first('h')['x1'][1] == pytest.approx(4*4.0))
    assert (results_vectors.derivatives_first('h')['x2'][1] == pytest.approx(4*10.0))


def test_results_vec_relative(results_vectors_relative, sampler_relative):
    assert (isinstance(results_vectors_relative, PCEAnalysisResults))
    
    # Different access modes
    assert (results_vectors_relative.derivatives_first()['g']['x1'][0] == pytest.approx(results_vectors_relative.derivatives_first('g')['x1'][0]))
    assert (results_vectors_relative.derivatives_first()['g']['x1'][0] == pytest.approx(results_vectors_relative.derivatives_first('g', 'x1')[0]))

    # Numerical values
    assert (results_vectors_relative.derivatives_first('g')['x1'][0] == pytest.approx(4.0))
    assert (results_vectors_relative.derivatives_first('g')['x2'][0] == pytest.approx(10.0))
    assert (results_vectors_relative.derivatives_first('g')['x1'][1] == pytest.approx(4.0))
    assert (results_vectors_relative.derivatives_first('g')['x2'][1] == pytest.approx(10.0))
    assert (results_vectors_relative.derivatives_first('g')['x1'][2] == pytest.approx(4.0))
    assert (results_vectors_relative.derivatives_first('g')['x2'][2] == pytest.approx(10.0))


    assert (results_vectors_relative.derivatives_first('h')['x1'][0] == pytest.approx(2*4.0))
    assert (results_vectors_relative.derivatives_first('h')['x2'][0] == pytest.approx(2*10.0))
    assert (results_vectors_relative.derivatives_first('h')['x1'][1] == pytest.approx(4*4.0))
    assert (results_vectors_relative.derivatives_first('h')['x2'][1] == pytest.approx(4*10.0))


@pytest.mark.parametrize("regression", [False, True])
def test_derivatives_3d_analytical(regression):
    """Verify exact partial derivatives of a 3D cubic polynomial."""
    vary = {
        "x1": cp.Uniform(-2.0, 2.0),
        "x2": cp.Uniform(-1.0, 3.0),
        "x3": cp.Uniform(-2.0, 1.0),
    }
    # Intentionally pass nominal_value keys in a different order than vary
    nominal = {"x3": -0.5, "x1": 1.0, "x2": 2.0}
    s = uq.sampling.PCESampler(
        vary=vary, polynomial_order=3, nominal_value=nominal, regression=regression
    )
    rows = {("run_id", 0): [], ("x1", 0): [], ("x2", 0): [], ("x3", 0): [], ("g", 0): []}
    for i, sample in enumerate(s):
        x1, x2, x3 = sample["x1"], sample["x2"], sample["x3"]
        rows[("run_id", 0)].append(i)
        rows[("x1", 0)].append(x1)
        rows[("x2", 0)].append(x2)
        rows[("x3", 0)].append(x3)
        # g = 3*x1^2*x2 - 2*x2*x3 + 5*x3^2
        # dg/dx1 = 6*x1*x2 = 12.0, dg/dx2 = 3*x1^2 - 2*x3 = 4.0, dg/dx3 = -2*x2 + 10*x3 = -9.0
        rows[("g", 0)].append(3.0 * x1**2 * x2 - 2.0 * x2 * x3 + 5.0 * x3**2)
    res = uq.analysis.PCEAnalysis(
        sampler=s, qoi_cols=["g"], OutputDistributions=False
    ).analyse(pd.DataFrame(rows))
    assert res.derivatives_first("g", "x1").shape == (1,)
    assert res.derivatives_first("g", "x1")[0] == pytest.approx(12.0, abs=1e-6)
    assert res.derivatives_first("g", "x2")[0] == pytest.approx(4.0, abs=1e-6)
    assert res.derivatives_first("g", "x3")[0] == pytest.approx(-9.0, abs=1e-6)


def test_derivatives_uniform_midpoint_shape_and_constant_qoi():
    """Verify 1D shape for Uniform midpoint evaluation and zero derivative for unused inputs."""
    vary = {
        "x1": cp.Uniform(0.0, 2.0),
        "x2": cp.Uniform(1.0, 5.0),
    }
    s = uq.sampling.PCESampler(vary=vary, polynomial_order=2, regression=False)
    rows = {
        ("run_id", 0): [],
        ("x1", 0): [],
        ("x2", 0): [],
        ("q", 0): [],
        ("q", 1): [],
        ("q", 2): [],
    }
    for i, sample in enumerate(s):
        x1, x2 = sample["x1"], sample["x2"]
        rows[("run_id", 0)].append(i)
        rows[("x1", 0)].append(x1)
        rows[("x2", 0)].append(x2)
        rows[("q", 0)].append(x1**2)
        rows[("q", 1)].append(5.0)
        rows[("q", 2)].append(0.0)
    res = uq.analysis.PCEAnalysis(
        sampler=s, qoi_cols=["q"], OutputDistributions=False
    ).analyse(pd.DataFrame(rows))
    # Midpoint is (x1=1.0, x2=3.0) -> d(x1^2)/dx1 = 2.0, d(x1^2)/dx2 = 0.0
    dx1 = res.derivatives_first("q", "x1")
    dx2 = res.derivatives_first("q", "x2")
    assert dx1.shape == (3,)
    assert dx2.shape == (3,)
    assert np.allclose(dx1, [2.0, 0.0, 0.0], atol=1e-8)
    assert np.allclose(dx2, [0.0, 0.0, 0.0], atol=1e-8)


def test_derivatives_1d_uniform_shape():
    """Verify 1D Uniform PCE derivative returns shape (1,) instead of (1, 1)."""
    s = uq.sampling.PCESampler({"x1": cp.Uniform(0.0, 1.0)}, polynomial_order=2)
    rows = {("run_id", 0): [], ("x1", 0): [], ("f", 0): []}
    for i, sample in enumerate(s):
        rows[("run_id", 0)].append(i)
        rows[("x1", 0)].append(sample["x1"])
        rows[("f", 0)].append(sample["x1"] ** 2)
    res = uq.analysis.PCEAnalysis(
        sampler=s, qoi_cols=["f"], OutputDistributions=False
    ).analyse(pd.DataFrame(rows))
    dx1 = res.derivatives_first("f", "x1")
    assert dx1.shape == (1,)
    assert dx1[0] == pytest.approx(1.0, abs=1e-8)


def test_derivatives_polynomial_order_zero_2d():
    """Verify polynomial_order=0 in 2D returns zero derivatives without ValueError."""
    vary = {
        "x1": cp.Uniform(0.0, 1.0),
        "x2": cp.Uniform(0.0, 1.0),
    }
    s = uq.sampling.PCESampler(vary=vary, polynomial_order=0, regression=False)
    rows = {("run_id", 0): [], ("x1", 0): [], ("x2", 0): [], ("f", 0): [], ("f", 1): []}
    for i, sample in enumerate(s):
        rows[("run_id", 0)].append(i)
        rows[("x1", 0)].append(sample["x1"])
        rows[("x2", 0)].append(sample["x2"])
        rows[("f", 0)].append(5.0)
        rows[("f", 1)].append(2.0)
    res = uq.analysis.PCEAnalysis(
        sampler=s, qoi_cols=["f"], OutputDistributions=False
    ).analyse(pd.DataFrame(rows))
    dx1 = res.derivatives_first("f", "x1")
    dx2 = res.derivatives_first("f", "x2")
    assert dx1.shape == (2,)
    assert dx2.shape == (2,)
    assert np.allclose(dx1, [0.0, 0.0], atol=1e-12)
    assert np.allclose(dx2, [0.0, 0.0], atol=1e-12)
