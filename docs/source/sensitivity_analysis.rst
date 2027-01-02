.. _sensitivity-analysis-intro:

Introduction to sensitivity analysis
=====================================

Uncertainty quantification (UQ) asks how uncertain the output of a model is.
Sensitivity analysis (SA) asks which uncertain inputs, or interactions between
inputs, contribute to that uncertainty. For instance, if a simulation result is
highly uncertain because of one poorly constrained parameter, measuring that
parameter more accurately may be more useful than refining all inputs equally.

A sensitivity analysis is conditional on the model, quantity of interest (QoI),
and distributions chosen for the inputs. A parameter that contributes little
variance over a narrow range may be important over a wider one. Results do not
establish causation or validate the model against observations.

Local and global sensitivity
----------------------------

A local analysis investigates a model around a specified input vector, often
using derivatives (or finite differences). It is informative near that vector,
but can miss nonlinear effects and interactions elsewhere in the input space.
A global analysis instead investigates the full specified distributions. This
introduction focuses on variance-based global sensitivity analysis and assumes
independent inputs, a deterministic model, and a scalar output with finite,
nonzero variance.

Variance decomposition and Sobol indices
----------------------------------------

Let :math:`Y=f(X_1,\ldots,X_d)` be a scalar model output. With independent inputs,
the variance decomposition partitions :math:`V=\operatorname{Var}(Y)` into
nonnegative contributions from each input, each pair, and higher-order
interactions [Sobol1993]_.

The first-order index is

.. math::

   S_i = \frac{\operatorname{Var}_{X_i}(\operatorname{E}[Y\mid X_i])}{V}.

It is the fraction of variance attributable to input :math:`i` alone, after
averaging over all the other inputs. The second-order index for a pair
:math:`i,j` is

.. math::

   S_{ij} = \frac{\operatorname{Var}(\operatorname{E}[Y\mid X_i,X_j])}{V}
            - S_i - S_j.

The total-order index measures the contribution of input :math:`i` including
all interactions involving that input [HommaSaltelli1996]_. Writing
:math:`X_{\sim i}` for all inputs except :math:`X_i`,

.. math::

   S_{T_i} = 1 - \frac{\operatorname{Var}(\operatorname{E}[Y\mid X_{\sim i}])}{V}.

In the exact independent-input decomposition:

* All indices lie between zero and one.
* First-order indices sum to at most one. Any shortfall is due to interactions.
* A total-order index is at least its first-order counterpart. Their difference
  measures the combined contribution of interactions involving that input.
* Total-order indices can sum to more than one because shared interactions are
  counted for each participating input. They should not be normalised to sum to
  one.

An additive model has no interactions and hence equal first- and total-order
indices. An input with small first-order but large total-order index cannot be
safely screened out on the basis of the first-order index alone. Conversely,
a small total-order index suggests that fixing the input might have little
impact on output variance under the assumed distributions (not necessarily on
extremes, thresholds, or other QoIs).

A worked EasyVVUQ example
-------------------------

Consider the deliberately simple polynomial with independent
:math:`X_1,X_2,X_3\sim\mathcal{U}(-1,1)`:

.. math::

   Y=2X_1 + X_2 + 3X_1X_2.

This example contains two main effects, a genuine interaction, and one inactive
input (:math:`X_3`). Because each input has mean zero and variance :math:`1/3`,
the three nonzero terms are mutually uncorrelated. The output variance is
:math:`4/3+1/3+9(1/3)^2=8/3`. The interaction contributes :math:`1/(8/3)=3/8`.

We use a degree-two polynomial chaos expansion (PCE) with Gaussian tensor
quadrature. Here the model itself is a polynomial of degree two, so the PCE
can represent it exactly up to floating-point error. The sampler uses three
quadrature points per dimension, giving :math:`3^3=27` evaluations. This is
not a claim that 27 evaluations are sufficient for arbitrary models.

The following script implements the usual EasyVVUQ workflow: set input
probability distributions with Chaospy, define a campaign and its in-process
model action, draw and evaluate the samples, collate the results, and analyse
the QoI. No external simulator, input data or HPC system is required. Run it
from a checkout with EasyVVUQ installed:

.. code-block:: bash

   python tutorials/sensitivity_analysis_intro.py

.. literalinclude:: ../../tutorials/sensitivity_analysis_intro.py
   :language: python

.. note::

   With EasyVVUQ 1.3.0.1, Chaospy 4.3.21 and numpoly 1.3.9, the optional
   derivative-based calculation can print an assertion traceback even when
   the Sobol analysis completes successfully. This example does not use
   derivative-based indices; the variance and Sobol results below are checked
   against the analytical solution.

The analytical and PCE results should agree to numerical precision:

.. list-table:: Exact sensitivity indices
   :header-rows: 1
   :widths: 20 40 40

   * - Input
     - First-order
     - Total-order
   * - :math:`X_1`
     - 0.500
     - 0.875
   * - :math:`X_2`
     - 0.125
     - 0.500
   * - :math:`X_3`
     - 0.000
     - 0.000

The first-order sum is 0.625; the remaining 0.375 is the
:math:`X_1 X_2` interaction. The total-order sum is 1.375 since that
interaction is counted twice. Although :math:`X_2` contributes only 12.5% of
variance alone, it participates in effects accounting for 50% of variance.
:math:`X_3` has no effect. For a scalar QoI, the EasyVVUQ results store a
one-element array per input; for vector QoIs, the indices are reported at
individual output coordinates.

Choosing a method and checking the estimates
--------------------------------------------

EasyVVUQ supports both sampling-based methods and surrogate-based approaches
such as PCE and stochastic collocation. The choice depends on simulation cost,
number and type of uncertain inputs, and output smoothness. Sampling-based
Sobol estimators use structured samples and paired evaluations (rather than
arbitrarily pairing unrelated Monte Carlo runs) [Jansen1999]_. A surrogate
method approximates the model before estimating indices; approximation error
is an additional uncertainty source. Tensor-product quadrature grows rapidly
with dimension, and sparse or adaptive alternatives may be appropriate.

For realistic models:

* Document the QoI, units, input distributions and dependence assumptions.
  Standard independent-input Sobol interpretations must not be applied
  uncritically to correlated inputs.
* Check convergence of indices as sample size or polynomial order is
  increased; validate a surrogate on additional model evaluations where
  possible. For sampling-based estimates, quantify estimation uncertainty.
  Finite-sample estimates may be slightly negative or exceed one; do not
  silently clip or renormalise them as a substitute for checking convergence.
* A genuinely constant output has zero variance and normalised Sobol indices
  are undefined. Report that fact rather than ranking inputs from them.
* Revisit rankings if input distributions, QoIs or numerical model settings
  change. A sensitivity analysis is not a substitute for verification or
  validation against measurements.

Next, try the nonlinear Ishigami examples in :doc:`tutorials`, which illustrate
sampling-based and surrogate-based methods on a model with stronger
nonlinearity and interactions. For details on samplers and analysis elements,
see :ref:`samplers` and :ref:`analysis`.

References
----------

.. [Sobol1993] I. M. Sobol. Sensitivity estimates for nonlinear mathematical
   models. *Mathematical Modelling and Computational Experiments*, 1:407–414,
   1993.

.. [HommaSaltelli1996] T. Homma and A. Saltelli. Importance measures in global
   sensitivity analysis of nonlinear models. *Reliability Engineering & System
   Safety*, 52(1):1–17, 1996.

.. [Jansen1999] M. J. W. Jansen. Analysis of variance designs for model output.
   *Computer Physics Communications*, 117(1–2):35–43, 1999.
