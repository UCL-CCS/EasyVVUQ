"""A deterministic introduction to first-, second- and total-order Sobol indices."""

from tempfile import TemporaryDirectory

import chaospy as cp
import easyvvuq as uq


def model(params):
    """Evaluate the illustrative polynomial model (x3 is inactive)."""
    x1, x2 = params["x1"], params["x2"]
    return {"y": 2 * x1 + x2 + 3 * x1 * x2}


def run_example(work_dir):
    """Run a PCE campaign and return its sample count and analysis results."""
    vary = {name: cp.Uniform(-1, 1) for name in ("x1", "x2", "x3")}
    params = {
        name: {"type": "float", "min": -1.0, "max": 1.0, "default": 0.0}
        for name in vary
    }
    actions = uq.actions.Actions(uq.actions.ExecutePython(model))
    campaign = uq.Campaign(name="sensitivity_intro", work_dir=work_dir)
    campaign.add_app(name="polynomial", params=params, actions=actions)

    # Degree two captures the linear terms and the x1*x2 interaction exactly.
    sampler = uq.sampling.PCESampler(vary=vary, polynomial_order=2)
    campaign.set_sampler(sampler)
    campaign.execute(sequential=True).collate()
    results = campaign.analyse(qoi_cols=["y"])
    return len(campaign.get_collation_result()), results


def main():
    """Print the estimated sensitivity indices using a temporary campaign directory."""
    with TemporaryDirectory() as work_dir:
        sample_count, results = run_example(work_dir)
        print(f"Model evaluations: {sample_count}")
        print(f"Output variance: {results.describe('y', 'var')[0]:.6f}")
        print("Input  First-order  Total-order")
        first = results.sobols_first("y")
        total = results.sobols_total("y")
        for name in first:
            print(f"{name:5s}  {first[name][0]:11.6f}  {total[name][0]:11.6f}")
        interaction = results.sobols_second("y", "x1")["x2"][0]
        print(f"x1-x2 interaction: {interaction:.6f}")


if __name__ == "__main__":
    main()
