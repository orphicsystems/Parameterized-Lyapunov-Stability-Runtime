"""The numerical-resolution floor and the runtime-status-v1 vocabulary.

The defect these pin: ``verdict`` read only the SIGN of ``max eig(M)``, so
a decrease indistinguishable from the rounding error of forming ``M`` was
certified, and certified identically at every scale. Measured before the
fix, with ``A = [[-1e-14, 1], [-1, -1e-14]] * s`` and ``P = I``::

    ||A||=1e0   max eig(M) = -2.000e-14   verdict = certified
    ||A||=1e3   max eig(M) = -2.000e-11   verdict = certified
    ||A||=1e6   max eig(M) = -2.000e-08   verdict = certified

The constant answer across three decades is the symptom: nothing in the
logic knew what scale it was working at.
"""

from __future__ import annotations

import numpy as np
import pytest

from lyapunov.certificates import quadratic
from lyapunov.checks import check_decrease
from lyapunov.constitution import DECREASE_RESOLUTION_FACTOR, MIN_DECREASE_MARGIN
from lyapunov.equation import decrease_matrix, decrease_resolution
from lyapunov.plants import affine_box_plant, constant_plant
from lyapunov.reference_plants import hurwitz2, two_vertex_lpv
from lyapunov.runtime import SAMPLELESS_STATUSES as SAMPLELESS, Verdict, evaluate, verdict
from lyapunov.statuses import (
    CERTIFICATE_NOT_POSITIVE,
    CERTIFIED_WITH_MARGIN,
    DECREASE_NOT_DEFINITE,
    HOST_OWNED_STATUSES,
    INEQUALITY_HELD_STATUSES,
    MARGIN_LOW,
    NOT_CERTIFIED,
    NUMERICAL_INCONCLUSIVE,
    NUMERICAL_OVERFLOW,
    OUTSIDE_LEVEL_SET,
    OUTSIDE_PARAMETER_BOX,
    RUNTIME_STATUS_VERSION,
    RUNTIME_STATUSES,
    STATUS_BUCKET,
    require_status,
)

I2 = quadratic(np.eye(2), name="P=I")


def _noisy(scale: float, epsilon: float = 1e-14) -> np.ndarray:
    return np.array([[-epsilon, 1.0], [-1.0, -epsilon]]) * scale


# --- the resolution floor ------------------------------------------------


def test_the_resolution_scales_with_the_problem_not_with_a_constant():
    ratios = []
    for scale in (1e0, 1e3, 1e6):
        A = _noisy(scale)
        form = decrease_matrix(A, np.eye(2))
        resolution = decrease_resolution(A, np.eye(2), form=form)
        max_decrease = float(np.max(np.linalg.eigvalsh(form)))
        assert resolution > 0.0
        ratios.append(-max_decrease / resolution)
    # One ratio, three decades: the floor moves with the arithmetic. A fixed
    # floor would give ratios three orders of magnitude apart.
    assert ratios[0] == pytest.approx(ratios[1], rel=1e-9)
    assert ratios[1] == pytest.approx(ratios[2], rel=1e-9)


def test_a_decrease_under_the_floor_is_refused_not_certified():
    # 1e-17 on the diagonal puts max eig(M) at -2e-17, well under a floor of
    # about 1.4e-14. Before the fix this was "certified".
    plant = constant_plant(_noisy(1.0, 1e-17), name="noise")
    result = verdict(plant, I2, [1.0, 0.0])
    assert result.code == NUMERICAL_INCONCLUSIVE
    assert not result.inequality_certified
    assert result.margin_ratio < 1.0
    assert "resolution" in result.details


def test_the_same_refusal_at_every_scale():
    codes = {verdict(constant_plant(_noisy(s, 1e-17), name="n"), I2, [1.0, 0.0]).code
             for s in (1e-6, 1e0, 1e6)}
    assert codes == {NUMERICAL_INCONCLUSIVE}


def test_the_measured_defect_case_is_resolvable_and_says_how_narrowly():
    # -2e-14 against its floor: resolvably negative, but only just. The
    # status does not encode "only just" -- no global multiple of the
    # resolution decides that -- margin_ratio reports it and the consumer
    # reads it. What must not happen is the old behaviour, where a ratio of
    # 1.4 and a ratio of 1e14 produced the same answer with no way to tell.
    ratios = []
    for scale in (1e0, 1e3, 1e6):
        result = verdict(constant_plant(_noisy(scale), name="edge"), I2, [1.0, 0.0])
        assert result.code == CERTIFIED_WITH_MARGIN
        assert result.inequality_certified
        assert result.margin_ratio > 1.0
        ratios.append(result.margin_ratio)
    assert max(ratios) - min(ratios) < 1e-9, "the ratio must not depend on scale"
    assert ratios[0] < 10.0, "this case sits just above its floor"
    # a host that wants that flagged declares a margin, and gets MARGIN_LOW
    flagged = verdict(
        constant_plant(_noisy(1.0), name="edge"), I2, [1.0, 0.0], required_margin=1e-10
    )
    assert flagged.code == MARGIN_LOW
    assert flagged.inequality_certified
    assert not flagged.meets_required_margin
    assert not flagged.operationally_acceptable


def test_a_healthy_plant_still_certifies_with_margin():
    plant = hurwitz2()
    from lyapunov.equation import certificate_for_plant

    result = verdict(plant, certificate_for_plant(plant), [0.8, -0.3])
    assert result.code == CERTIFIED_WITH_MARGIN
    assert result.inequality_certified
    assert result.operationally_acceptable
    assert result.margin_ratio > 1e10


def test_the_floor_is_carried_on_the_sample_that_produced_it():
    sample = evaluate(hurwitz2(), I2, [1.0, 1.0])
    assert sample.resolution == decrease_resolution(
        sample.A, sample.P, time="continuous", P_rate=sample.P_rate
    )


def test_the_discrete_floor_is_larger_because_the_products_are_chained():
    A = np.array([[0.5, 0.1], [0.0, 0.4]])
    P = np.eye(2)
    assert decrease_resolution(A, P, time="discrete") > 0.0
    with pytest.raises(ValueError, match="continuous"):
        decrease_resolution(A, P, time="sometimes")
    with pytest.raises(ValueError, match="same shape"):
        decrease_resolution(np.eye(3), P)


def test_the_floor_is_not_a_policy_margin():
    # MIN_DECREASE_MARGIN stays frozen at zero. The floor is what float64
    # can see, not how much decrease anybody requires.
    assert MIN_DECREASE_MARGIN == 0.0
    assert DECREASE_RESOLUTION_FACTOR > 0.0


# --- the declared margin, which may only tighten -------------------------


def test_a_declared_margin_changes_acceptance_not_only_the_code():
    """The contradiction this pins: a declared margin must move a boolean.

    An earlier draft put MARGIN_LOW inside the certifying set AND reported
    a failed required_margin as MARGIN_LOW, so declaring a margin changed
    the code and left ``certified`` true. A caller branching on the boolean
    got the same answer whether or not its own requirement was met. The
    three fields exist so that cannot recur.
    """
    plant = hurwitz2()
    from lyapunov.equation import certificate_for_plant

    cert = certificate_for_plant(plant)
    relaxed = verdict(plant, cert, [0.8, -0.3])
    assert relaxed.code == CERTIFIED_WITH_MARGIN
    assert (relaxed.inequality_certified, relaxed.meets_required_margin) == (True, True)
    assert relaxed.operationally_acceptable

    demanding = verdict(plant, cert, [0.8, -0.3], required_margin=1e6)
    assert demanding.code == MARGIN_LOW
    # mathematics unchanged, policy failed, acceptance withdrawn
    assert demanding.inequality_certified
    assert not demanding.meets_required_margin
    assert not demanding.operationally_acceptable


def test_the_three_fields_answer_three_different_questions():
    """The whole truth table, because the leak was in the gaps between rows."""
    plant = hurwitz2()
    from lyapunov.equation import certificate_for_plant

    cert = certificate_for_plant(plant)
    indefinite = constant_plant(np.diag([-1.0, 0.5]), name="indefinite")
    verdicts = [
        verdict(plant, cert, [0.8, -0.3]),
        verdict(plant, cert, [0.8, -0.3], required_margin=1e6),
        verdict(constant_plant(_noisy(1.0, 1e-17), name="n"), I2, [1.0, 0.0]),
        verdict(indefinite, I2, [0.0, 1.0]),
        verdict(indefinite, I2, [1.0, 0.0]),
        verdict(plant, cert, [0.8, -0.3], level=1e-9),
        verdict(two_vertex_lpv(), I2, [1.0, 0.0], theta=[9.0]),
        verdict(constant_plant(np.diag([-1.0, -1.0]), name="o"), I2, [1e200, 1e200]),
    ]
    table = {
        v.code: (v.inequality_certified, v.meets_required_margin, v.operationally_acceptable)
        for v in verdicts
    }
    assert table == {
        CERTIFIED_WITH_MARGIN: (True, True, True),
        # the mathematics held; the caller's own allowance did not
        MARGIN_LOW: (True, False, False),
        # the mathematics held and so did the allowance; the LEVEL did not.
        # A code-derived inequality_certified would say False here, which
        # reads as "the inequality failed" when nobody asked.
        OUTSIDE_LEVEL_SET: (True, True, False),
        NUMERICAL_INCONCLUSIVE: (False, False, False),
        NOT_CERTIFIED: (False, False, False),
        DECREASE_NOT_DEFINITE: (False, False, False),
        OUTSIDE_PARAMETER_BOX: (False, False, False),
        NUMERICAL_OVERFLOW: (False, False, False),
    }
    for v in verdicts:
        assert not hasattr(v, "certified"), (
            "a single 'certified' boolean is what leaked; it must not come back"
        )


def test_a_margin_under_the_floor_never_reports_a_requirement_as_met():
    # required_margin defaults to 0.0, and a raw ``margin > 0`` comparison
    # would call a decrease of 2e-17 on a 1.4e-14 floor "met".
    refused = verdict(constant_plant(_noisy(1.0, 1e-17), name="n"), I2, [1.0, 0.0])
    assert refused.margin > 0.0
    assert refused.required_margin == 0.0
    assert not refused.meets_required_margin


@pytest.mark.parametrize("bad", [-1e-30, -1.0, float("nan"), float("inf"), True, "0.1"])
def test_a_margin_that_would_loosen_the_law_is_refused(bad):
    with pytest.raises(ValueError, match="required_margin"):
        verdict(hurwitz2(), I2, [1.0, 1.0], required_margin=bad)


def test_a_declared_margin_never_turns_a_refusal_into_a_pass():
    plant = constant_plant(_noisy(1.0, 1e-17), name="noise")
    for margin in (0.0, 1e-30, 1e-12, 10.0):
        assert not verdict(plant, I2, [1.0, 0.0], required_margin=margin).inequality_certified


# --- the parameter box is a status, not an exception ---------------------


def test_theta_outside_the_declared_box_is_a_status_with_no_sample():
    plant = two_vertex_lpv()
    result = verdict(plant, I2, [1.0, 0.0], theta=[9.0])
    assert result.code == OUTSIDE_PARAMETER_BOX
    assert result.status == "outside-box"
    assert result.sample is None
    assert not result.inequality_certified
    assert result.margin == 0.0
    assert result.margin_ratio == 0.0


def test_theta_dot_outside_the_declared_rate_box_is_the_same_status():
    plant = affine_box_plant(
        np.diag([-1.0, -1.0]),
        [np.diag([0.1, 0.0])],
        [0.0],
        [1.0],
        rate_min=[-0.5],
        rate_max=[0.5],
        name="rate-boxed",
    )
    result = verdict(plant, I2, [1.0, 0.0], theta=[0.5], theta_dot=[9.0])
    assert result.code == OUTSIDE_PARAMETER_BOX
    assert result.sample is None


def test_the_box_predicate_and_the_box_refusal_ask_the_same_question():
    plant = two_vertex_lpv()
    for theta in ([-1.0], [0.0], [0.5], [1.0], [1.0000001], [0.5, 0.5]):
        inside = plant.theta_in_box(theta)
        try:
            plant.require_theta(theta)
            raised = False
        except ValueError:
            raised = True
        assert inside != raised, theta


# --- the vocabulary itself -----------------------------------------------


def test_every_status_has_exactly_one_bucket():
    assert set(STATUS_BUCKET) == set(RUNTIME_STATUSES)
    assert set(STATUS_BUCKET.values()) == {
        "certified",
        "violated",
        "inconclusive",
        "outside-level",
        "outside-box",
    }


def test_the_held_statuses_are_the_two_that_mean_the_inequality_held():
    assert INEQUALITY_HELD_STATUSES == {CERTIFIED_WITH_MARGIN, MARGIN_LOW}
    assert all(STATUS_BUCKET[code] == "certified" for code in INEQUALITY_HELD_STATUSES)


def test_host_owned_statuses_are_refused_with_the_reason_they_are_out_of_reach():
    assert not (set(HOST_OWNED_STATUSES) & RUNTIME_STATUSES)
    for code, reason in HOST_OWNED_STATUSES.items():
        assert reason
        with pytest.raises(ValueError, match="belongs to the monitor host"):
            require_status(code)


def test_the_five_host_statuses_are_named_and_cannot_quietly_shrink():
    # Named in the industrial-readiness ask. Each one needs a sensor or a
    # clock, and this package has neither, so it must not invent them.
    assert set(HOST_OWNED_STATUSES) == {
        "MODEL_MISMATCH",
        "STALE_STATE",
        "INVALID_SENSOR_DATA",
        "CERTIFICATE_EXPIRED",
        "RUNTIME_FAULT",
    }


def test_an_unknown_status_is_refused():
    with pytest.raises(ValueError, match="unknown runtime status"):
        require_status("PROBABLY_FINE")
    assert RUNTIME_STATUS_VERSION == "runtime-status-v1"


def test_a_verdict_cannot_carry_a_status_outside_the_vocabulary():
    sample = evaluate(hurwitz2(), I2, [1.0, 1.0])
    with pytest.raises(ValueError, match="unknown runtime status"):
        Verdict(code="SAFE", sample=sample, details="")
    with pytest.raises(ValueError, match="belongs to the monitor host"):
        Verdict(code="STALE_STATE", sample=sample, details="")


def test_only_the_sampleless_statuses_may_arrive_without_a_sample():
    for code in sorted(RUNTIME_STATUSES - SAMPLELESS):
        with pytest.raises(ValueError, match="must carry the sample"):
            Verdict(code=code, sample=None, details="")
    for code in sorted(SAMPLELESS):
        Verdict(code=code, sample=None, details="no sample")


def test_the_bucket_is_derived_so_it_cannot_drift_from_the_code():
    sample = evaluate(hurwitz2(), I2, [1.0, 1.0])
    for code in sorted(RUNTIME_STATUSES - SAMPLELESS):
        assert Verdict(code=code, sample=sample, details="").status == STATUS_BUCKET[code]


# --- the checks and the runtime read the same floor ----------------------


def test_check_decrease_and_verdict_agree_on_a_marginal_plant():
    plant = constant_plant(_noisy(1.0, 1e-17), name="noise")
    assert not check_decrease(plant, I2).passed
    assert not verdict(plant, I2, np.ones(2)).inequality_certified


def test_check_decrease_publishes_the_resolution_it_used():
    result = check_decrease(hurwitz2(), I2)
    assert result.extra["resolution"] > 0.0
    assert "resolution=" in result.details


def test_the_remaining_outcomes_are_still_reachable():
    reached = {
        verdict(hurwitz2(), I2, [1.0, 1.0]).code,
        verdict(constant_plant(np.diag([-1.0, 0.5]), name="i"), I2, [1.0, 0.0]).code,
        verdict(constant_plant(np.diag([-1.0, 0.5]), name="i"), I2, [0.0, 1.0]).code,
        verdict(constant_plant(_noisy(1.0, 1e-17), name="n"), I2, [1.0, 0.0]).code,
        verdict(two_vertex_lpv(), I2, [1.0, 0.0], theta=[9.0]).code,
        verdict(hurwitz2(), I2, [1.0, 1.0], level=1e-9).code,
    }
    assert reached == {
        CERTIFIED_WITH_MARGIN,
        DECREASE_NOT_DEFINITE,
        NOT_CERTIFIED,
        NUMERICAL_INCONCLUSIVE,
        OUTSIDE_PARAMETER_BOX,
        OUTSIDE_LEVEL_SET,
    }
    # The seventh is defence in depth: a certificate is validated positive
    # definite at construction, so no public path reaches it.
    assert CERTIFICATE_NOT_POSITIVE in RUNTIME_STATUSES


def test_a_rate_of_the_wrong_length_is_outside_the_box_not_a_crash():
    plant = affine_box_plant(
        np.diag([-1.0, -1.0]), [np.diag([0.1, 0.0])], [0.0], [1.0],
        rate_min=[-0.5], rate_max=[0.5], name="rate-boxed",
    )
    assert plant.rate_in_box([0.1]) is True
    assert plant.rate_in_box([0.1, 0.1]) is False
    assert plant.theta_in_box([0.1, 0.1]) is False


def test_the_parameter_rate_guard_refuses_a_rate_that_does_not_match_P():
    # Defence in depth, and unreachable through ``evaluate``: P(theta) is
    # formed before the rate is, so a mismatched length is refused by the
    # certificate first. Pinned directly, because a guard nothing exercises
    # is a guard nothing protects.
    from lyapunov.certificates import affine_quadratic
    from lyapunov.runtime import _parameter_rate

    cert = affine_quadratic(np.eye(2), [np.zeros((2, 2))])
    with pytest.raises(ValueError, match="theta_dot does not match the certificate"):
        _parameter_rate(cert, [0.0, 0.0])
    assert np.allclose(_parameter_rate(cert, [0.0]), np.zeros((2, 2)))


def test_a_published_report_prints_a_box_refusal_without_inventing_a_sample():
    from lyapunov.reports import format_verdicts

    refused = verdict(two_vertex_lpv(), I2, [1.0, 0.0], theta=[9.0])
    text = format_verdicts("Runtime samples", [refused])
    assert OUTSIDE_PARAMETER_BOX in text
    assert "V=" not in text


def _at_the_floor() -> float:
    """The delta where the margin lands exactly on the resolution.

    ``A = [[-d, 1], [-1, -d]]`` with ``P = I`` gives ``M = diag(-2d, -2d)``
    exactly: the off-diagonals cancel to zero and the doubling is exact, so
    the decrease matrix carries no rounding and the tie is reproducible
    rather than a property of one BLAS. Located by bisection instead of
    written down, so it stays correct if the bound is ever restated.
    """
    def margin_minus_resolution(d: float) -> float:
        A = np.array([[-d, 1.0], [-1.0, -d]])
        form = decrease_matrix(A, np.eye(2))
        return -float(np.max(np.linalg.eigvalsh(form))) - decrease_resolution(
            A, np.eye(2), form=form
        )

    lo, hi = 1e-16, 1e-13
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if margin_minus_resolution(mid) < 0.0:
            lo = mid
        else:
            hi = mid
    assert margin_minus_resolution(hi) == 0.0
    return hi


def test_a_margin_exactly_on_the_floor_is_refused_not_certified():
    # The boundary is closed downwards: at the resolution the sign is still
    # not information, and one representable step above it is.
    tie = _at_the_floor()
    at_floor = verdict(constant_plant(_noisy(1.0, tie), name="tie"), I2, [1.0, 0.0])
    assert at_floor.code == NUMERICAL_INCONCLUSIVE
    assert at_floor.margin_ratio == pytest.approx(1.0, abs=0.0)
    above = verdict(
        constant_plant(_noisy(1.0, float(np.nextafter(tie, 1.0))), name="tie+1ulp"),
        I2,
        [1.0, 0.0],
    )
    assert above.code == CERTIFIED_WITH_MARGIN
    assert above.margin_ratio > 1.0


# --- refusing rather than raising ----------------------------------------


def test_overflow_in_forming_the_decrease_form_is_a_status():
    from lyapunov.linalg import NumericalOverflow

    plant = constant_plant(np.diag([-1e200, -1e200]), name="overflow")
    cert = quadratic(np.eye(2) * 1e200, name="huge")
    result = verdict(plant, cert, [1.0, 1.0])
    assert result.code == NUMERICAL_OVERFLOW
    assert result.sample is None
    assert not result.inequality_certified
    # evaluate() is the lower-level call and still raises: its caller asked
    # for the numbers, not for a classification.
    with pytest.raises(NumericalOverflow, match="not finite"):
        evaluate(plant, cert, [1.0, 1.0])
    # and a check reports it as a failed check, so a vertex sweep survives
    assert not check_decrease(plant, cert).passed


def test_an_overflowing_x_cannot_certify_or_escape_a_violation():
    """The escape this closes.

    At ||x|| ~ 1e160 both V and x^T M x reach infinity. The scalar failure
    test compares against ``resolution * (x^T x)``, which is infinite too,
    so it was vacuous: a decreasing direction read as CERTIFIED_WITH_MARGIN
    with V = inf, and a genuinely violating one read as
    DECREASE_NOT_DEFINITE rather than as a violation.
    """
    decreasing = constant_plant(np.diag([-1.0, -1.0]), name="stable")
    violating = constant_plant(np.diag([-1.0, 0.5]), name="unstable-in-x2")
    for plant, x in ((decreasing, [1e200, 1e200]), (violating, [0.0, 1e200])):
        result = verdict(plant, I2, x)
        assert result.code == NUMERICAL_OVERFLOW, plant.name
        assert result.sample is None
        assert not result.operationally_acceptable
    # below the overflow the same directions classify normally
    assert verdict(decreasing, I2, [1e100, 1e100]).code == CERTIFIED_WITH_MARGIN
    assert verdict(violating, I2, [0.0, 1e100]).code == NOT_CERTIFIED


def test_a_non_finite_input_is_still_the_caller_s_error():
    # NumericalOverflow means the arithmetic ran out although the inputs
    # were finite. A non-finite input is a different thing and still raises.
    with pytest.raises(ValueError, match="must be finite"):
        verdict(constant_plant([[-1.0, np.inf], [0.0, -1.0]], name="bad"), I2, [1.0, 1.0])
    with pytest.raises(ValueError, match="x must be finite"):
        verdict(constant_plant(np.diag([-1.0, -1.0]), name="ok"), I2, [1.0, np.nan])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), "0.5", True])
def test_a_level_that_would_disable_the_gate_is_refused(bad):
    # level=nan made ``sample.value > level`` false for every sample, so the
    # level gate silently vanished and the verdict came back certified.
    plant = constant_plant(np.diag([-1.0, -1.0]), name="d")
    with pytest.raises(ValueError, match="level must be"):
        verdict(plant, I2, [1.0, 1.0], level=bad)
    # a real level still excludes, and None still means no level
    assert verdict(plant, I2, [1.0, 1.0], level=1.0).code == OUTSIDE_LEVEL_SET
    assert verdict(plant, I2, [1.0, 1.0], level=None).code == CERTIFIED_WITH_MARGIN


# --- the factor is a knob that may only tighten --------------------------


@pytest.mark.parametrize("bad", [0.999, 0.0, -1.0, float("nan"), float("inf"), True, "8"])
def test_the_resolution_factor_may_only_tighten(bad):
    with pytest.raises(ValueError, match="factor must be"):
        decrease_resolution(np.eye(2), np.eye(2), factor=bad)


def test_the_shipped_factor_adds_no_generic_headroom():
    from lyapunov.constitution import DECREASE_RESOLUTION_FACTOR

    assert DECREASE_RESOLUTION_FACTOR == 1.0
    A, P = np.diag([-1.0, -2.0]), np.eye(2)
    assert decrease_resolution(A, P, factor=1.0) == decrease_resolution(A, P)
    assert decrease_resolution(A, P, factor=4.0) == pytest.approx(
        4.0 * decrease_resolution(A, P)
    )


def test_the_floor_grows_with_the_dimension_rather_than_with_a_flat_factor():
    # The old formation term was O(n) under a flat multiplier of 8, which
    # crossed the derived O(n^2) worst case at n = 16 and sat below it
    # after that. verdict has no dimension cap, so the crossing was real.
    previous = 0.0
    for n in (2, 4, 8, 16, 32):
        current = decrease_resolution(np.eye(n), np.eye(n))
        assert current > previous
        previous = current
    small = decrease_resolution(np.eye(2), np.eye(2))
    large = decrease_resolution(np.eye(32), np.eye(32))
    assert large / small > 32.0, "the floor must grow faster than linearly in n"


def test_the_bound_says_nothing_once_the_dimension_exhausts_float64():
    from lyapunov.equation import _gamma

    u = 0.5 * float(np.finfo(float).eps)
    assert _gamma(4.0, u) == pytest.approx(4.0 * u, rel=1e-9)
    assert _gamma(1.0 / u, u) == float("inf")
    assert _gamma(1e30, u) == float("inf")


def test_decrease_matrix_itself_refuses_a_form_that_left_float64():
    """The guard in ``decrease_matrix``, pinned where it is load bearing.

    ``verdict`` would reach NUMERICAL_OVERFLOW anyway, because the scalar
    check downstream catches the infinities too. But ``decrease_matrix`` is
    a frozen public name that ``check_equation_residual`` and
    ``check_spectrum_agrees_with_certificate`` call directly, and they get
    a matrix of infinities rather than a refusal if it does not check.
    """
    from lyapunov.linalg import NumericalOverflow

    huge = np.diag([1e200, 1e200])
    for time in ("continuous", "discrete"):
        with pytest.raises(NumericalOverflow, match="decrease form is not finite"):
            decrease_matrix(huge, np.eye(2) * 1e200, time=time)
    # and a finite result is returned unchanged
    assert np.allclose(
        decrease_matrix(np.diag([-1.0, -2.0]), np.eye(2)), np.diag([-2.0, -4.0])
    )
