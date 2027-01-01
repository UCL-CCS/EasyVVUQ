import numpy as np
import pytest
import chaospy as cp
from scipy.stats import qmc
import easyvvuq as uq
from easyvvuq.actions import Actions, ExecutePython


def test_lhc():
    vary = {'a': cp.Uniform(-5, 3), 'b': cp.Uniform(2, 10)}
    sampler = uq.sampling.quasirandom.LHCSampler(vary, max_num=10)
    for sample in sampler:
        assert (sample['a'] >= -5.0)
        assert (sample['a'] <= 3.0)
        assert (sample['b'] >= 2.0)
        assert (sample['b'] <= 10.0)
    assert (sampler.n_samples() == 10)


def test_halton():
    vary = {'a': cp.Uniform(-5, 3), 'b': cp.Uniform(2, 10)}
    sampler = uq.sampling.quasirandom.HaltonSampler(vary, max_num=10)
    for sample in sampler:
        assert (sample['a'] >= -5.0)
        assert (sample['a'] <= 3.0)
        assert (sample['b'] >= 2.0)
        assert (sample['b'] <= 10.0)
    assert (sampler.n_samples() == 10)


def test_halton_matches_scipy_qmc_reference():
    vary = {'a': cp.Uniform(-5, 3), 'b': cp.Normal(10, 2), 'c': cp.Beta(2, 5)}
    n = 16
    samples = list(uq.sampling.quasirandom.HaltonSampler(vary, max_num=n))
    assert len(samples) == n
    # Reference Halton sequence from scipy.stats.qmc with burn-in = max(2, 3, 5) = 5
    engine = qmc.Halton(d=3, scramble=False)
    engine.fast_forward(6)
    u_ref = engine.random(n)
    expected = np.column_stack([dist.inv(u_ref[:, i]) for i, dist in enumerate(vary.values())])
    actual = np.array([[s['a'], s['b'], s['c']] for s in samples])
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)
    assert len({tuple(row) for row in actual}) == n


def test_halton_infinite_resume_and_edge_cases():
    vary = {'a': cp.Uniform(0, 1), 'b': cp.Uniform(0, 1)}
    finite = list(uq.sampling.quasirandom.HaltonSampler(vary, max_num=12))
    infinite = uq.sampling.quasirandom.HaltonSampler(vary)
    assert not infinite.is_finite()
    assert [next(infinite) for _ in range(12)] == finite
    assert list(uq.sampling.quasirandom.HaltonSampler(vary, count=5, max_num=12)) == finite[5:]
    assert list(uq.sampling.quasirandom.HaltonSampler(vary, count=12, max_num=12)) == []
    one_d = list(uq.sampling.quasirandom.HaltonSampler({'x': cp.Uniform(0, 1)}, max_num=4))
    np.testing.assert_allclose([s['x'] for s in one_d], [0.75, 0.125, 0.625, 0.375])
    disc = list(uq.sampling.HaltonSampler({'k': cp.DiscreteUniform(1, 5)}, max_num=10))
    assert all(isinstance(s['k'], int) and 1 <= s['k'] <= 5 for s in disc)
    assert uq.sampling.HaltonSampler is uq.sampling.quasirandom.HaltonSampler
    with pytest.raises(ValueError):
        uq.sampling.HaltonSampler(vary, count=-1)


def test_lhc_exact_marginal_stratification_and_options():
    vary = {'a': cp.Uniform(-5, 3), 'b': cp.Normal(10, 2), 'c': cp.Beta(2, 5)}
    n = 25
    np.random.seed(123)
    samples = list(uq.sampling.LHCSampler(vary, max_num=n))
    assert len(samples) == n
    for key, dist in vary.items():
        u = dist.fwd(np.array([s[key] for s in samples]))
        assert sorted(np.floor(u * n).astype(int).tolist()) == list(range(n))

    seeded1 = list(uq.sampling.LHCSampler(vary, max_num=n, seed=123))
    assert seeded1 == list(uq.sampling.LHCSampler(vary, max_num=n, seed=123))
    assert list(uq.sampling.LHCSampler(vary, count=10, max_num=n, seed=123)) == seeded1[10:]
    assert list(uq.sampling.LHCSampler(vary, count=n, max_num=n, seed=123)) == []

    disc = list(uq.sampling.LHCSampler({'k': cp.DiscreteUniform(1, 5)}, max_num=10, seed=7))
    assert all(isinstance(s['k'], int) and 1 <= s['k'] <= 5 for s in disc)
    with pytest.raises(ValueError):
        next(uq.sampling.LHCSampler(vary))
    with pytest.raises(ValueError):
        uq.sampling.LHCSampler(vary, max_num=-1)


def test_quasirandom_campaign_batches_and_integration(tmp_path):
    params = {
        'x': {'type': 'float', 'min': 0.0, 'max': 1.0, 'default': 0.5},
        'y': {'type': 'float', 'min': 0.0, 'max': 1.0, 'default': 0.5},
    }
    vary = {'x': cp.Uniform(0.0, 1.0), 'y': cp.Uniform(0.0, 1.0)}
    actions = Actions(ExecutePython(lambda inp: {'f': inp['x'] ** 2 + inp['y']}))

    np.random.seed(42)
    camp_lhc = uq.Campaign(name='lhc_batch', work_dir=tmp_path)
    camp_lhc.add_app(name='app', params=params, actions=actions)
    camp_lhc.set_sampler(uq.sampling.LHCSampler(vary=vary, count=100))
    camp_lhc.execute(nsamples=32, sequential=True).collate()
    df_lhc = camp_lhc.get_collation_result()
    for col in ['x', 'y']:
        bins = sorted(np.floor(df_lhc[(col, 0)].values * 32).astype(int).tolist())
        assert bins == list(range(32))

    camp_halton = uq.Campaign(name='halton_batch', work_dir=tmp_path)
    camp_halton.add_app(name='app', params=params, actions=actions)
    camp_halton.set_sampler(uq.sampling.HaltonSampler(vary=vary))
    camp_halton.execute(nsamples=16, sequential=True).collate()
    reloaded = uq.Campaign(name='halton_batch', db_location=camp_halton.db_location)
    reloaded.execute(nsamples=16, sequential=True).collate()
    df_h = reloaded.get_collation_result()

    engine = qmc.Halton(d=2, scramble=False)
    engine.fast_forward(4)
    actual_xy = np.column_stack([df_h[('x', 0)].values, df_h[('y', 0)].values])
    np.testing.assert_allclose(actual_xy, engine.random(32), rtol=1e-12, atol=1e-12)
    # Exact integral of x^2 + y over [0, 1]^2 is 1/3 + 1/2 = 5/6
    assert abs(df_h[('f', 0)].mean() - (5.0 / 6.0)) < 0.03
