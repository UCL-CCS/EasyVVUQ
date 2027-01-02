import warnings
import chaospy as cp
import numpy as np
import pandas as pd
import pytest

import easyvvuq as uq
from easyvvuq.actions import Actions, ExecutePython


def _make_row(run_id, iteration, x1, value, x2=None, chain_id=0):
    data = {
        ('run_id', 0): [run_id],
        ('chain_id', 0): [chain_id],
        ('iteration', 0): [iteration],
        ('x1', 0): [x1],
        ('value', 0): [value],
    }
    if x2 is not None:
        data[('x2', 0)] = [x2]
    return pd.DataFrame(data)


def _q2d(x):
    return cp.J(cp.Normal(x['x1'], 1.0), cp.Normal(x['x2'], 1.0))


def test_mcmc_log_likelihood_underflow_rejects_worse_proposal():
    """Low log-likelihoods (< -745) must not underflow exp to 0 and force acceptance."""
    init = {'x1': [0.0], 'x2': [0.0]}
    sampler = uq.sampling.MCMCSampler(init, _q2d, 'value', n_chains=1)

    sampler.update(_make_row(1, 0, 0.0, -1000.0, x2=0.0), pd.DataFrame())
    np.random.seed(0)
    ignored = sampler.update(_make_row(2, 1, 100.0, -6000.0, x2=100.0), pd.DataFrame())
    assert ignored == [2]
    assert sampler.x[0]['x1'] == 0.0
    assert sampler.x[0]['x2'] == 0.0


def test_mcmc_log_likelihood_overflow_no_warnings_and_correct_decision():
    """Large log-likelihoods (> 709.78) must not overflow exp to inf/inf=nan."""
    init = {'x1': [0.0], 'x2': [0.0]}

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", RuntimeWarning)
        sampler = uq.sampling.MCMCSampler(init, _q2d, 'value', n_chains=1)
        sampler.update(_make_row(1, 0, 0.0, 800.0, x2=0.0), pd.DataFrame())
        np.random.seed(0)
        # Worse proposal: log_r = -50 -> exp(-50) ~ 1.93e-22 -> reject
        ignored = sampler.update(_make_row(2, 1, 10.0, 750.0, x2=10.0), pd.DataFrame())
        assert ignored == [2]
        assert sampler.x[0]['x1'] == 0.0

        # Better proposal: log_r = +100 -> accept
        ignored_better = sampler.update(_make_row(3, 2, 1.0, 900.0, x2=1.0), pd.DataFrame())
        assert ignored_better == []
        assert sampler.x[0]['x1'] == 1.0

    runtime_warnings = [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert runtime_warnings == []


def test_mcmc_acceptance_probability_matches_analytical_hastings_ratio():
    """Verify empirical acceptance rate against exact Metropolis-Hastings formula."""
    # Asymmetric proposal q(y | x) = N(x + 0.5, 1.0)
    # Current x = 0.0 (logL = -1000.0), proposal y = 1.0 (logL = -1000.2)
    # log q(x | y) = -0.5*(0 - 1.5)^2 + c, log q(y | x) = -0.5*(1 - 0.5)^2 + c
    # log_r = (-1000.2 - (-1000.0)) + (-0.5*2.25) - (-0.5*0.25) = -0.2 - 1.0 = -1.2
    expected_alpha = np.exp(-1.2)

    def q_asym(x):
        return cp.Normal(x['x1'] + 0.5, 1.0)

    n_trials = 4000
    np.random.seed(12345)
    accepted = 0
    for _ in range(n_trials):
        sampler = uq.sampling.MCMCSampler({'x1': [0.0]}, q_asym, 'value', n_chains=1)
        sampler.update(_make_row(1, 0, 0.0, -1000.0), pd.DataFrame())
        ignored = sampler.update(_make_row(2, 1, 1.0, -1000.2), pd.DataFrame())
        if not ignored:
            accepted += 1

    assert accepted / n_trials == pytest.approx(expected_alpha, abs=0.025)


def test_mcmc_zero_density_proposals_and_recovery():
    """Reject -inf proposals and allow escaping an -inf initialization."""
    def q1d(x):
        return cp.Normal(x['x1'], 1.0)

    sampler = uq.sampling.MCMCSampler({'x1': [0.0]}, q1d, 'value', n_chains=1)
    sampler.update(_make_row(1, 0, 0.0, -np.inf), pd.DataFrame())

    # Staying in zero-density region must be rejected
    assert sampler.update(_make_row(2, 1, 2.0, -np.inf), pd.DataFrame()) == [2]
    assert sampler.x[0]['x1'] == 0.0

    # Moving to finite log-density must be accepted
    assert sampler.update(_make_row(3, 2, 1.5, -5.0), pd.DataFrame()) == []
    assert sampler.x[0]['x1'] == 1.5

    # Proposing -inf from finite density must be rejected
    assert sampler.update(_make_row(4, 3, 9.0, -np.inf), pd.DataFrame()) == [4]
    assert sampler.x[0]['x1'] == 1.5


def test_mcmc_campaign_iterate_alignment_and_shift_invariance(tmp_path):
    """Campaign.iterate() must align each update with its just-collated iteration
    and produce identical chains under constant log-likelihood shifts."""
    def run_chain(work_dir, shift):
        work_dir.mkdir(parents=True, exist_ok=True)

        def model(inputs):
            x1 = float(inputs['x1'])
            x2 = float(inputs['x2'])
            return {'value': shift - 0.5 * (x1**2 + x2**2)}

        campaign = uq.Campaign(name=f'mcmc_{int(shift)}', work_dir=work_dir)
        params = {
            'x1': {'type': 'float', 'default': 0.0},
            'x2': {'type': 'float', 'default': 0.0},
            'chain_id': {'type': 'integer', 'default': 0},
        }
        campaign.add_app(name='app', params=params, actions=Actions(ExecutePython(model)))
        init = {'x1': [0.0], 'x2': [0.0]}

        np.random.seed(42)
        sampler = uq.sampling.MCMCSampler(init, _q2d, 'value', n_chains=1)
        seen = []
        orig_update = sampler.update

        def spy_update(res, inv):
            iters = [int(v) for v in res[('iteration', 0)].values] if len(res) else []
            seen.append((sampler.iteration, iters))
            return orig_update(res, inv)

        sampler.update = spy_update
        campaign.set_sampler(sampler)
        iterator = campaign.iterate(sequential=True)
        for _ in range(30):
            next(iterator).collate()

        df = campaign.get_collation_result()
        analysis = uq.analysis.MCMCAnalysis(sampler)
        return seen, analysis.analyse(df).chains[0]

    seen0, chain0 = run_chain(tmp_path / 'shift0', 0.0)
    seen_neg, chain_neg = run_chain(tmp_path / 'shift_neg', -1000.0)
    seen_pos, chain_pos = run_chain(tmp_path / 'shift_pos', 1000.0)

    # Every update call k evaluates exactly iteration k (not k - 1)
    assert seen0 == [(k, [k]) for k in range(29)]
    assert seen_neg == seen0
    assert seen_pos == seen0

    # Constant log-likelihood offsets must leave the reconstructed chain identical
    assert len(chain0) == 29
    pd.testing.assert_frame_equal(chain0, chain_neg)
    pd.testing.assert_frame_equal(chain0, chain_pos)


def test_mcmc_1d_end_to_end(tmp_path):
    """1D MCMCSampler must draw proposals and complete Campaign.iterate() without IndexError."""
    def model(inputs):
        x = float(inputs['x1'])
        return {'value': -0.5 * x**2}

    def q1d(x):
        return cp.Normal(x['x1'], 1.0)

    campaign = uq.Campaign(name='mcmc_1d', work_dir=tmp_path)
    params = {
        'x1': {'type': 'float', 'default': 0.0},
        'chain_id': {'type': 'integer', 'default': 0},
    }
    campaign.add_app(name='app', params=params, actions=Actions(ExecutePython(model)))
    np.random.seed(7)
    sampler = uq.sampling.MCMCSampler({'x1': [0.0]}, q1d, 'value', n_chains=1)
    campaign.set_sampler(sampler)
    iterator = campaign.iterate(sequential=True)
    for _ in range(15):
        next(iterator).collate()

    df = campaign.get_collation_result()
    results = uq.analysis.MCMCAnalysis(sampler).analyse(df)
    assert len(results.chains[0]) == 14
    assert ('x1', 0) in results.chains[0].columns


def test_mcmc_analysis_preserves_final_state_and_single_acceptance():
    """MCMCAnalysis must include the final accepted state through sampler.iteration,
    ignore unevaluated trailing proposals, and handle chains with only one accepted state."""
    init = {'x1': [0.0], 'x2': [0.0]}

    # Case 1: Only iteration 0 accepted out of 5 evaluated iterations
    sampler_one = uq.sampling.MCMCSampler(init, _q2d, 'value', n_chains=1)
    sampler_one.iteration = 5
    df_one = _make_row(0, 0, 0.25, 0.0, x2=-0.5)
    chain_one = uq.analysis.MCMCAnalysis(sampler_one).analyse(df_one).chains[0]
    assert len(chain_one) == 5
    assert list(chain_one[('x1', 0)]) == [0.25] * 5
    assert list(chain_one[('x2', 0)]) == [-0.5] * 5

    # Case 2: Accepted at iterations 0 and 2 out of 5 evaluated iterations,
    # plus an unevaluated trailing run at iteration 5 (which must not be appended)
    sampler_two = uq.sampling.MCMCSampler(init, _q2d, 'value', n_chains=1)
    sampler_two.iteration = 5
    df_two = pd.DataFrame({
        ('run_id', 0): [0, 2, 5],
        ('chain_id', 0): [0, 0, 0],
        ('iteration', 0): [0, 2, 5],
        ('x1', 0): [0.0, 1.5, 99.0],
        ('x2', 0): [0.0, -0.5, 99.0],
        ('value', 0): [0.0, 0.0, -1e6],
    })
    chain_two = uq.analysis.MCMCAnalysis(sampler_two).analyse(df_two).chains[0]
    assert len(chain_two) == 5
    assert list(chain_two[('x1', 0)]) == [0.0, 0.0, 1.5, 1.5, 1.5]
    assert list(chain_two[('x2', 0)]) == [0.0, 0.0, -0.5, -0.5, -0.5]


def test_mcmc_analysis_historical_dataframe_with_iteration_zero():
    """MCMCAnalysis must repeat across iteration gaps even when sampler.iteration == 0."""
    init = {'x1': [0.0], 'x2': [0.0]}
    sampler = uq.sampling.MCMCSampler(init, _q2d, 'value', n_chains=1)
    assert sampler.iteration == 0
    df_hist = pd.DataFrame({
        ('run_id', 0): [0, 3, 5],
        ('chain_id', 0): [0, 0, 0],
        ('iteration', 0): [0, 3, 5],
        ('x1', 0): [1.0, 2.0, 3.0],
        ('x2', 0): [-1.0, -2.0, -3.0],
        ('value', 0): [0.0, 0.0, 0.0],
    })
    chain = uq.analysis.MCMCAnalysis(sampler).analyse(df_hist).chains[0]
    assert len(chain) == 6
    assert list(chain[('x1', 0)]) == [1.0, 1.0, 1.0, 2.0, 2.0, 3.0]
    assert list(chain[('x2', 0)]) == [-1.0, -1.0, -1.0, -2.0, -2.0, -3.0]


def test_mcmc_nan_proposal_pdf_and_nan_log_ratio_reject(monkeypatch):
    """NaN proposal densities or NaN log-ratios must reject even if u == 0.0."""
    monkeypatch.setattr(np.random, 'random', lambda: 0.0)

    class _NanPdf:
        def __init__(self, q_val):
            self._q_val = q_val

        def pdf(self, vals):
            return self._q_val

    # NaN q_xy (reverse proposal density)
    sampler_qxy = uq.sampling.MCMCSampler(
        {'x1': [0.0]}, lambda x: _NanPdf(np.nan if x['x1'] == 1.0 else 0.5), 'value', n_chains=1
    )
    sampler_qxy.update(_make_row(1, 0, 0.0, -1.0), pd.DataFrame())
    assert sampler_qxy.update(_make_row(2, 1, 1.0, -0.5), pd.DataFrame()) == [2]
    assert sampler_qxy.x[0]['x1'] == 0.0

    # NaN q_yx (forward proposal density)
    sampler_qyx = uq.sampling.MCMCSampler(
        {'x1': [0.0]}, lambda x: _NanPdf(np.nan if x['x1'] == 0.0 else 0.5), 'value', n_chains=1
    )
    sampler_qyx.update(_make_row(1, 0, 0.0, -1.0), pd.DataFrame())
    assert sampler_qyx.update(_make_row(2, 1, 1.0, -0.5), pd.DataFrame()) == [2]
    assert sampler_qyx.x[0]['x1'] == 0.0

    # NaN log_r from +inf - (+inf)
    def q1d(x):
        return cp.Normal(x['x1'], 1.0)

    sampler_inf = uq.sampling.MCMCSampler({'x1': [0.0]}, q1d, 'value', n_chains=1)
    sampler_inf.update(_make_row(1, 0, 0.0, np.inf), pd.DataFrame())
    assert sampler_inf.update(_make_row(2, 1, 1.0, np.inf), pd.DataFrame()) == [2]
    assert sampler_inf.x[0]['x1'] == 0.0
