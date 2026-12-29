import importlib
import subprocess
import sys
import textwrap
from unittest.mock import MagicMock

import chaospy as cp

import easyvvuq.actions as actions_mod
import easyvvuq.actions.action_statuses as action_statuses_mod
from easyvvuq import Campaign
from easyvvuq.actions import ActionPool, Actions, ExecutePython
from easyvvuq.sampling import RandomSampler


def _block_package(monkeypatch, package_name):
    """Block a package and all of its already-imported submodules."""
    for mod_name in list(sys.modules):
        if mod_name == package_name or mod_name.startswith(f"{package_name}."):
            monkeypatch.setitem(sys.modules, mod_name, None)
    monkeypatch.setitem(sys.modules, package_name, None)


def test_optional_backends_fallback_to_none_when_missing(monkeypatch):
    """Test that optional execution backends fall back to None on ImportError."""
    _block_package(monkeypatch, "qcg")
    _block_package(monkeypatch, "kubernetes")
    monkeypatch.delitem(sys.modules, "easyvvuq.actions.execute_qcgpj", raising=False)
    monkeypatch.delitem(sys.modules, "easyvvuq.actions.execute_kubernetes", raising=False)
    monkeypatch.setitem(sys.modules, "easyvvuq.actions.execute_slurm", None)

    reloaded = importlib.reload(actions_mod)
    try:
        assert reloaded.QCGPJPool is None
        assert reloaded.EasyVVUQBasicTemplate is None
        assert reloaded.EasyVVUQParallelTemplate is None
        assert reloaded.ExecuteKubernetes is None
        assert reloaded.ExecuteSLURM is None
        assert reloaded.ExecuteLocal is not None
        assert reloaded.ExecutePython is not None
        assert reloaded.Actions is not None
        assert reloaded.ActionPool is not None
    finally:
        monkeypatch.undo()
        importlib.reload(actions_mod)


def test_action_statuses_dask_client_fallback_when_missing(monkeypatch):
    """Test that ActionPool module imports cleanly when dask.distributed is unavailable."""
    _block_package(monkeypatch, "dask")

    reloaded = importlib.reload(action_statuses_mod)
    try:
        assert reloaded.Client is None
        assert reloaded.ActionPool is not None
    finally:
        monkeypatch.undo()
        importlib.reload(action_statuses_mod)


def test_action_pool_collate_when_optional_pools_are_none(monkeypatch, tmp_path):
    """Test ActionPool.collate succeeds when QCGPJPool and dask Client are None."""
    monkeypatch.setattr(action_statuses_mod, "QCGPJPool", None)
    monkeypatch.setattr(action_statuses_mod, "Client", None)

    def model(params):
        return {"y": params["x"] * 2.0}

    actions = Actions(ExecutePython(model))
    sampler = RandomSampler({"x": cp.Uniform(0, 1)})
    campaign = Campaign(
        name="optional_backend_test",
        params={"x": {"type": "float", "default": 0.0}},
        actions=actions,
        work_dir=str(tmp_path),
    )
    campaign.set_sampler(sampler)

    action_pool = campaign.execute(nsamples=3)
    action_pool.collate()
    df = campaign.get_collation_result()
    assert len(df) == 3
    assert action_pool.progress() == {"ready": 0, "active": 0, "finished": 3, "failed": 0}


def test_action_pool_collate_sequential_when_optional_pools_are_none(monkeypatch):
    """Test sequential ActionPool.collate succeeds when QCGPJPool and dask Client are None."""
    monkeypatch.setattr(action_statuses_mod, "QCGPJPool", None)
    monkeypatch.setattr(action_statuses_mod, "Client", None)

    campaign = MagicMock()
    actions = MagicMock()
    actions.start.side_effect = lambda init: {
        "run_id": init["run_id"],
        "collated": True,
        "result": {"y": init["run_id"] + 1},
    }
    inits = [{"run_id": 1}, {"run_id": 2}]

    pool = ActionPool(campaign, actions, inits, sequential=True)
    pool.start()
    pool.collate()

    assert campaign.campaign_db.store_result.call_count == 2
    campaign.campaign_db.session.commit.assert_called_once()


def test_fresh_process_import_and_campaign_without_optional_backends(tmp_path):
    """Test clean import and local execution in a fresh Python process without QCG/K8s/Dask."""
    script = textwrap.dedent(
        f"""
        import sys
        for mod in ("qcg", "qcg.pilotjob", "kubernetes", "dask", "dask.distributed"):
            sys.modules[mod] = None

        import chaospy as cp
        import easyvvuq as uq
        from easyvvuq.actions import Actions, ExecutePython
        from easyvvuq.sampling import RandomSampler

        assert uq.actions.QCGPJPool is None
        assert uq.actions.EasyVVUQBasicTemplate is None
        assert uq.actions.EasyVVUQParallelTemplate is None
        assert uq.actions.ExecuteKubernetes is None
        assert uq.actions.action_statuses.Client is None

        def model(params):
            return {{"y": params["x"] + 1.0}}

        campaign = uq.Campaign(
            name="minimal_env",
            params={{"x": {{"type": "float", "default": 0.0}}}},
            actions=Actions(ExecutePython(model)),
            work_dir={str(tmp_path)!r},
        )
        campaign.set_sampler(RandomSampler({{"x": cp.Uniform(0, 1)}}))
        campaign.execute(nsamples=2).collate()
        result = campaign.get_collation_result()
        assert len(result) == 2
        """
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
