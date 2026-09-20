"""No absolute tolerance on a quantity whose units this package does not know.

The signature defect of this project, found three times and fixed three times:
a constant with units applied to a quantity whose scale the package cannot see.
First in the decrease (certifying on the sign of ``max eig(M)``), then in the
declared parameter box (an absolute ``1e-15`` of slack), and then in these four
places, which are pinned here.

The two directions are equally wrong, and both are pinned for each constant:
too tight at large scale refuses something correct, too loose at small scale
accepts something false.
"""

from __future__ import annotations

import numpy as np
import pytest

from lyapunov.certificates import quadratic
from lyapunov.charts import LinearChart
from lyapunov.checks import check_chart_invariance, check_equation_residual
from lyapunov.constitution import SYMMETRY_RELATIVE
from lyapunov.equation import decrease_matrix, solve_lyapunov
from lyapunov.linalg import require_symmetric
from lyapunov.plants import constant_plant

EPS = float(np.finfo(float).eps)


# --- symmetry ------------------------------------------------------------


def test_a_P_symmetric_to_a_quarter_ulp_is_accepted_at_any_magnitude():
    """The case that motivated the fix: an ordinary lightly damped servo.

    ``A = [[0, 1], [-1e6, -2]]`` is a w = 1e3 rad/s axis. Its certificate has
    ``max|P| = 2.5e5``, and expressing that P in another basis -- the ordinary
    thing a neighbouring repository does before handing it across -- leaves a
    skew of 1.455e-11, which is 0.26 ULP relative. An absolute 1e-12 refused
    it at every front door.
    """
    A = np.array([[0.0, 1.0], [-1e6, -2.0]])
    P = np.asarray(solve_lyapunov(A, np.eye(2), name="P").P)
    handed = np.array([[1.0, 0.3], [-0.2, 1.1]]).T @ P @ np.array([[1.0, 0.3], [-0.2, 1.1]])
    skew = float(np.max(np.abs(handed - handed.T)))
    magnitude = float(np.max(np.abs(handed)))
    assert skew > 1e-12, "the case must actually exceed the old absolute bound"
    assert skew / (EPS * magnitude) < 1.0, "and be under one ULP relative"
    require_symmetric(handed, "P")            # must not raise
    quadratic(handed, name="P")               # nor at the front door
    decrease_matrix(A, handed)
    solve_lyapunov(A, handed, name="V")
    decrease_matrix(A, np.eye(2), P_rate=handed)


@pytest.mark.parametrize("magnitude", [1e-12, 1e-6, 1.0, 1e6, 1e12])
def test_symmetry_is_judged_relatively_in_both_directions(magnitude):
    base = np.array([[2.0, 1.0], [1.0, 3.0]]) * magnitude
    # rounding-level asymmetry is accepted at every magnitude
    fine = base.copy()
    fine[0, 1] = fine[1, 0] * (1.0 + 4.0 * EPS)
    require_symmetric(fine, "P")
    # a visibly asymmetric matrix is refused at every magnitude
    coarse = base.copy()
    coarse[0, 1] = coarse[1, 0] * 1.3           # 30% asymmetric
    with pytest.raises(ValueError, match="symmetric"):
        require_symmetric(coarse, "P")


def test_the_symmetry_constant_is_unchanged_at_unit_scale():
    # Making it relative must not recalibrate it, only transport it.
    assert SYMMETRY_RELATIVE == 1e-12
    unit = np.array([[1.0, 0.0], [0.0, 1.0]])
    assert SYMMETRY_RELATIVE * float(np.max(np.abs(unit))) == 1e-12


# --- the equation residual, which published a false PASS -----------------


@pytest.mark.parametrize("q_scale", [1e0, 1e-4, 1e-8, 1e-12, 1e-16])
def test_a_wrong_P_never_passes_the_equation_check_at_any_scale(q_scale):
    """The worst failure mode this package had: a PASS with a claim code.

    With an absolute ``atol = 1e-8``, once ``|Q| <= 1e-8`` the floor was
    larger than the whole equation, so ``check_equation_residual`` published
    ``[PASS] EQUATION_RESIDUAL`` for a P that was three times wrong, with a
    residual of 2.0 x |Q|.
    """
    A = np.diag([-1.0, -2.0])
    Q = np.eye(2) * q_scale
    plant = constant_plant(A, name="a")
    exact = np.asarray(solve_lyapunov(A, Q, name="P").P)
    assert check_equation_residual(plant, quadratic(exact, name="P"), Q).passed
    for factor in (0.5, 2.0, 3.0):
        wrong = check_equation_residual(
            plant, quadratic(exact * factor, name=f"P x {factor}"), Q
        )
        assert not wrong.passed, f"|Q|={q_scale:g}, P scaled by {factor}"


def test_the_equation_check_still_admits_a_backward_stable_solve():
    # The floor is the rounding of forming the residual, not a constant, so
    # tightening rtol all the way to zero still admits a real solve.
    A = np.array([[0.0, 1.0], [-2.0, -3.0]])
    cert = solve_lyapunov(A, np.eye(2), name="P")
    assert check_equation_residual(constant_plant(A, name="a"), cert, np.eye(2),
                                   rtol=0.0).passed


# --- chart invariance, which went vacuous at small scale -----------------


@pytest.mark.parametrize("magnitude", [1e0, 1e-4, 1e-8, 1e-12])
def test_chart_invariance_is_not_vacuous_at_small_scale(magnitude):
    # At |P| ~ 1e-12 an absolute atol of 1e-10 was fifty times V itself, so
    # the check reported PASS while testing nothing.
    A = np.array([[-1.0, 0.3], [0.0, -2.0]])
    chart = LinearChart(name="T", T=np.array([[1.0, 2.0], [0.5, 3.0]]))
    plant = constant_plant(A, name="a")
    result = check_chart_invariance(plant, quadratic(np.eye(2) * magnitude, name="P"),
                                    chart, [1.0, 1.0])
    assert result.passed
    V = 2.0 * magnitude
    assert result.residual <= 1e-9 * V, "the honest gap must stay relative to V"


def test_a_chart_that_loses_relative_accuracy_is_caught_at_small_scale():
    """A gap the relative test rejects and an absolute 1e-10 floor passed.

    At ``|P| = 1e-6`` this shear pushes the certificate far enough that the
    round trip loses relative accuracy: the gap is 5.6e-15 against a
    tolerance of ``rtol * V = 2.0e-15``. The old absolute floor of 1e-10 was
    forty-five thousand times larger, so it reported PASS.
    """
    from lyapunov.checks import DEFAULT_CHART_RTOL

    A = np.array([[-1.0, 0.3], [0.0, -2.0]])
    T = np.array([[1.0, 20169.764575392204],
                  [-0.00039926696850156596, 1.4014743567289214]])
    result = check_chart_invariance(
        constant_plant(A, name="a"), quadratic(np.eye(2) * 1e-6, name="P"),
        LinearChart(name="shear", T=T), [1.0, 1.0],
    )
    V = 2e-6
    assert DEFAULT_CHART_RTOL * V < result.residual < 1e-10, result.residual
    assert not result.passed, "a gap larger than rtol * V must not pass"


# --- the solve gate's own floor ------------------------------------------


@pytest.mark.parametrize("q_scale", [1e0, 1e-6, 1e-12])
def test_the_solve_gate_scales_with_Q(q_scale):
    from lyapunov.constitution import RESIDUAL_CAP_RELATIVE, RESIDUAL_FLOOR_RELATIVE

    A = np.array([[-1.0, 0.3], [0.0, -2.0]])
    Q = np.eye(2) * q_scale
    cert = solve_lyapunov(A, Q, name="P")           # must not raise
    residual = float(np.max(np.abs(decrease_matrix(A, np.asarray(cert.P)) + Q)))
    # the gate the solve applied is relative to |Q|, so the accepted residual
    # is small COMPARED WITH Q rather than small in absolute terms
    assert residual <= RESIDUAL_CAP_RELATIVE * q_scale or residual == 0.0
    assert RESIDUAL_FLOOR_RELATIVE * q_scale < 1.0


def test_a_small_Q_does_not_buy_an_absolute_floor_of_one():
    # q_scale = max(1.0, max|Q|) made the gate's tolerance 1e4 x |Q| at
    # |Q| = 1e-12: a gate that is not gating.
    import inspect

    from lyapunov import equation

    source = inspect.getsource(equation.solve_lyapunov)
    assert "max(1.0, float(np.max(np.abs(Q_mat))))" not in source, (
        "the solve gate must not floor ||Q|| at one"
    )
    assert "q_scale = float(np.max(np.abs(Q_mat)))" in source


# --- the symmetry contract has both terms, and the crossover is stated ----


def test_the_symmetry_contract_is_a_floor_plus_a_relative_term():
    """``||P - P^T|| <= SYMMETRY_FLOOR + SYMMETRY_RELATIVE * ||P||``.

    The floor is the smallest positive normal double: the bottom of the
    representable range, not a quantity with units. A purely relative test
    has no guard as ``||P||`` approaches zero -- the tolerance underflows with
    it and the condition becomes exact symmetry, which is unreasonably strict
    for a matrix with a handful of bits left.
    """
    from lyapunov.constitution import SYMMETRY_FLOOR

    assert SYMMETRY_FLOOR == float(np.finfo(float).tiny)
    assert SYMMETRY_RELATIVE == 1e-12
    # the zero matrix is symmetric and must not be a division by zero
    require_symmetric(np.zeros((3, 3)), "P")


def test_the_window_the_floor_opens_is_stated_not_discovered():
    """Exactly where an absolute floor can admit a bad matrix, and why it is safe.

    The floor governs the tolerance below ``SYMMETRY_FLOOR /
    SYMMETRY_RELATIVE`` ~ 2.2e-296, but that is not where it admits anything:
    a skew of a given RELATIVE size is itself proportional to ``||P||``, so a
    30% asymmetry is only admitted once ``0.3 * ||P|| <= SYMMETRY_FLOOR`` --
    that is, ``||P||`` at the denormal boundary, around 7e-308.

    A P that small cannot carry a certificate anyone can use: V underflows to
    zero for any state of ordinary size. That is the whole window the floor
    opens, and it is recorded here rather than left to be discovered.
    """
    from lyapunov.constitution import SYMMETRY_FLOOR

    assert SYMMETRY_FLOOR / SYMMETRY_RELATIVE == pytest.approx(2.225e-296, rel=1e-3)

    def asymmetric(magnitude: float) -> np.ndarray:
        P = np.array([[2.0, 1.0], [1.0, 3.0]]) * magnitude
        P[0, 1] = P[1, 0] * 1.3
        return P

    admits_below = SYMMETRY_FLOOR / 0.3          # ~7.4e-308
    # a hundred times above that boundary the skew clears the floor and is
    # refused, even though the tolerance is still floor-governed
    with pytest.raises(ValueError, match="symmetric"):
        require_symmetric(asymmetric(admits_below * 100.0), "P")
    # and far above, the relative term governs and also refuses
    with pytest.raises(ValueError, match="symmetric"):
        require_symmetric(asymmetric(1.0), "P")
    # only at the denormal boundary itself does the floor admit it
    require_symmetric(asymmetric(admits_below / 100.0), "P")


def test_an_accepted_matrix_comes_back_symmetrised():
    # Part two of the contract: nothing downstream re-decides what
    # "symmetric enough" meant.
    P = np.array([[2.0, 1.0], [1.0, 3.0]])
    P[0, 1] = P[1, 0] * (1.0 + 8.0 * EPS)
    out = require_symmetric(P, "P")
    assert out[0, 1] == out[1, 0]
    assert np.array_equal(out, out.T)


def test_neither_provenance_admits_a_genuinely_nonsymmetric_form():
    """A declared P and a computed P' face the same contract.

    A caller-declared certificate must satisfy it outright. A congruence this
    package computed may acquire backward-error-scale skew, which the
    contract admits because it is stated in units of the matrix. Neither path
    silently accepts a quadratic form that is not symmetric.
    """
    from lyapunov.charts import LinearChart, push_certificate

    declared = np.array([[2.0, 1.0], [1.0, 3.0]])
    declared[0, 1] = declared[1, 0] * 1.05          # 5% -- not backward error
    with pytest.raises(ValueError, match="symmetric"):
        quadratic(declared, name="declared")

    # the computed path: a chart push must still produce something the
    # contract accepts on its own terms, with no local projection helping it
    cert = quadratic(np.array([[2.0, 0.5], [0.5, 1.0]]), name="P")
    for c in (1e1, 1e3, 1e5):
        pushed = push_certificate(cert, LinearChart(name="T", T=np.array([[1.0, c], [0.0, 1.0]])))
        skew = float(np.max(np.abs(np.asarray(pushed.P) - np.asarray(pushed.P).T)))
        magnitude = float(np.max(np.abs(pushed.P)))
        assert skew <= SYMMETRY_RELATIVE * magnitude, (
            "a computed congruence must satisfy the public contract, not a "
            "private relaxation of it"
        )
