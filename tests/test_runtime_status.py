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

from dataclasses import replace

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
        verdict(constant_plant(np.diag([-1e200, -1e200]), name="o"),
                quadratic(np.eye(2) * 1e200, name="huge"), [1.0, 1.0]),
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


def test_there_is_no_coarse_status_alias_beside_the_code():
    """The alias mapped MARGIN_LOW to "certified".

    A consumer could read inequality_certified=True,
    meets_required_margin=False, operationally_acceptable=False and
    status="certified" on the same verdict. A one-word summary that
    disagrees with the three fields next to it is worse than no summary.
    """
    import lyapunov.statuses as statuses

    plant = hurwitz2()
    from lyapunov.equation import certificate_for_plant

    result = verdict(plant, certificate_for_plant(plant), [0.8, -0.3], required_margin=1e6)
    assert result.code == MARGIN_LOW
    assert not result.operationally_acceptable
    assert not hasattr(result, "status"), "the coarse bucket must not come back"
    assert not hasattr(statuses, "STATUS_BUCKET")


def test_the_held_statuses_are_the_two_that_mean_the_inequality_held():
    assert INEQUALITY_HELD_STATUSES == {CERTIFIED_WITH_MARGIN, MARGIN_LOW}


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


def test_a_verdict_carries_the_code_it_was_given_and_no_alias():
    sample = evaluate(hurwitz2(), I2, [1.0, 1.0])
    for code in sorted(RUNTIME_STATUSES - SAMPLELESS):
        assert Verdict(code=code, sample=sample, details="").code == code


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


def test_an_overflowing_x_still_reaches_the_right_conclusion():
    """What the homogeneous scaling buys.

    At ||x|| ~ 1e160 the unscaled V and x^T M x both reach infinity. An
    earlier draft read one as CERTIFIED_WITH_MARGIN with V = inf and the
    other as DECREASE_NOT_DEFINITE for a genuinely violating direction,
    because the scalar failure test compares against ``resolution * (x @ x)``
    and that is infinite too. Refusing both was the next draft, and safe --
    but unnecessary, because quadratic classification is homogeneous. The
    conclusion is read at x / s with s a power of two, so it is exact; only
    the reported number does not fit, and that is said rather than refused.
    """
    decreasing = constant_plant(np.diag([-1.0, -1.0]), name="stable")
    violating = constant_plant(np.diag([-1.0, 0.5]), name="unstable-in-x2")
    for x in ([1e160, 1e160], [1e200, 1e200], [1e308, 1e308],
              [np.finfo(float).max, np.finfo(float).max]):
        good = verdict(decreasing, I2, x)
        assert good.code == CERTIFIED_WITH_MARGIN, x
        assert good.sample.value_out_of_range, "V should not have fitted"
        assert np.isfinite(good.sample.scaled_value)
        assert good.sample.scaled_value > 0.0
        bad = verdict(violating, I2, [0.0, x[0]])
        assert bad.code == NOT_CERTIFIED, x
        assert not bad.operationally_acceptable


def test_the_state_scale_is_a_power_of_two_so_the_rescale_is_exact():
    from lyapunov.runtime import _state_scale_exponent

    for peak in (1.0, 3.7, 1e-320, 5e-324, 1e160, 1e308, np.finfo(float).max):
        x = np.array([peak, peak / 3.0])
        e = _state_scale_exponent(x)
        scale = float(np.ldexp(1.0, e))
        assert np.isfinite(scale) and scale > 0.0, peak
        assert np.frexp(scale)[0] == 0.5, f"{scale!r} is not a power of two"
        assert np.all((x / scale) * scale == x), peak      # nothing is lost
        assert 1.0 <= float(np.max(np.abs(x / scale))) < 2.0, peak


def test_zero_is_handled_without_consulting_frexp():
    # frexp(0) returns (0.0, 0); the zero state takes its own branch so no
    # part of the scaling depends on that.
    from lyapunov.runtime import _state_scale_exponent

    assert _state_scale_exponent(np.zeros(2)) == 0
    sample = evaluate(constant_plant(np.diag([-1.0, -1.0]), name="s"), I2, [0.0, 0.0])
    assert sample.state_scale == 1.0
    assert sample.scaled_value == 0.0
    assert not sample.value_out_of_range


def test_a_state_at_the_largest_double_does_not_silently_become_the_origin():
    # 2**frexp(peak)[1] OVERFLOWS for a peak near the largest finite double,
    # and an infinite scale divides the state to exactly zero -- classifying
    # the origin while claiming to classify the sample.
    from lyapunov.runtime import _state_scale_exponent

    x = np.array([np.finfo(float).max, np.finfo(float).max])
    assert np.isfinite(float(np.ldexp(1.0, _state_scale_exponent(x))))
    sample = evaluate(constant_plant(np.diag([-1.0, -1.0]), name="s"), I2, x)
    assert sample.scaled_value > 0.0, "the scaled state must not be the origin"


def test_the_extremes_stay_distinguishable_from_zero():
    stable = constant_plant(np.diag([-1.0, -1.0]), name="s")
    for peak in (np.finfo(float).max, 5e-324, np.finfo(float).tiny):
        sample = evaluate(stable, I2, [peak, peak])
        assert sample.scaled_value > 0.0, peak
        assert sample.scaled_decrease < 0.0, peak
        mantissa, _ = sample.value_mantissa_exponent()
        assert mantissa != 0.0, peak
    origin = evaluate(stable, I2, [0.0, 0.0])
    assert origin.scaled_value == 0.0
    assert origin.value_mantissa_exponent()[0] == 0.0


@pytest.mark.parametrize("exponent", [-1060, -600, -100, -1, 0, 1, 100, 600, 1020])
def test_scaling_the_state_by_a_power_of_two_never_changes_the_code(exponent):
    """The property the whole scaling exists to guarantee."""
    factor = float(np.ldexp(1.0, exponent))
    cases = [
        (constant_plant(np.diag([-1.0, -1.0]), name="stable"), [1.0, 0.5]),
        (constant_plant(np.diag([-1.0, 0.5]), name="indefinite"), [1.0, 0.0]),
        (constant_plant(np.diag([-1.0, 0.5]), name="indefinite"), [0.0, 1.0]),
        (constant_plant(_noisy(1.0, 1e-17), name="under-the-floor"), [1.0, 0.0]),
    ]
    for plant, x in cases:
        base = verdict(plant, I2, x)
        scaled = verdict(plant, I2, [value * factor for value in x])
        assert base.code == scaled.code, (plant.name, x, exponent)


@pytest.mark.parametrize("exponent", [-1000, -300, 0, 300, 1000])
def test_the_sign_of_the_scalar_decrease_survives_every_exponent(exponent):
    factor = float(np.ldexp(1.0, exponent))
    indefinite = constant_plant(np.diag([-1.0, 0.5]), name="indefinite")
    decreasing = evaluate(indefinite, I2, [1.0 * factor, 0.0])
    growing = evaluate(indefinite, I2, [0.0, 1.0 * factor])
    assert decreasing.scaled_decrease < 0.0, exponent
    assert growing.scaled_decrease > 0.0, exponent
    assert decreasing.decrease_mantissa_exponent()[0] < 0.0
    assert growing.decrease_mantissa_exponent()[0] > 0.0


def test_an_unbalanced_state_keeps_the_conclusion_its_exact_arithmetic_has():
    """Tiny components underflow after normalisation. They must not matter.

    ``M = diag(-2, +1)``: the positive direction only reaches the scalar
    through the small component, so if normalisation could silently flip the
    answer this is where it would. Checked against the exact rational sign.
    """
    from fractions import Fraction

    indefinite = constant_plant(np.diag([-1.0, 0.5]), name="indefinite")
    for big, small in [(1.0, 1.0), (1.0, 1e-8), (1.0, 1e-160), (1.0, 1e-300),
                       (1e300, 1.0), (1e300, 1e150), (1e-300, 1e-320),
                       (1e-8, 1.0), (1e-160, 1.0)]:
        exact = -2 * Fraction(big) ** 2 + 1 * Fraction(small) ** 2
        exact_sign = (exact > 0) - (exact < 0)      # never float(): it overflows
        computed = evaluate(indefinite, I2, [big, small]).scaled_decrease
        assert int(np.sign(computed)) == exact_sign, (big, small)


def test_the_mantissa_exponent_form_is_exact_where_the_float_field_is_not():
    stable = constant_plant(np.diag([-1.0, -1.0]), name="stable")
    for x in ([1e200, 1e200], [1e-200, 1e-200], [1.0, 1.0]):
        sample = evaluate(stable, I2, x)
        mantissa, exponent = sample.value_mantissa_exponent()
        assert 0.5 <= abs(mantissa) < 1.0
        if not sample.value_out_of_range:
            assert float(np.ldexp(mantissa, exponent)) == pytest.approx(sample.value)
    # and where the float field gave up, the pair still carries the magnitude
    overflowed = evaluate(stable, I2, [1e200, 1e200])
    assert not np.isfinite(overflowed.value)
    assert overflowed.value_mantissa_exponent()[1] > 1024
    underflowed = evaluate(stable, I2, [1e-200, 1e-200])
    assert underflowed.value == 0.0
    assert underflowed.value_mantissa_exponent()[1] < -1024


def test_numerical_overflow_still_covers_the_form_arithmetic():
    """State-amplitude overflow is gone; matrix overflow is not.

    The scaling solves overflow coming from x. It does nothing about an
    extreme A, P, P_rate, or a discrete A^T P A, and NUMERICAL_OVERFLOW must
    stay reachable for those.
    """
    reached = set()
    reached.add(verdict(constant_plant(np.diag([-1e200, -1e200]), name="A"),
                        quadratic(np.eye(2) * 1e200, name="P"), [1.0, 1.0]).code)
    reached.add(verdict(constant_plant(np.diag([0.5, 0.5]) * 1e200, name="A", time="discrete"),
                        quadratic(np.eye(2) * 1e200, name="P"), [1.0, 1.0]).code)
    assert reached == {NUMERICAL_OVERFLOW}
    from lyapunov.equation import decrease_matrix
    from lyapunov.linalg import NumericalOverflow

    largest = float(np.finfo(float).max)
    with pytest.raises(NumericalOverflow):
        decrease_matrix(np.eye(2), np.eye(2) * (largest / 4.0),
                        P_rate=np.eye(2) * largest)


def test_the_level_comparison_is_exact_through_the_scaling():
    stable = constant_plant(np.diag([-1.0, -1.0]), name="stable")
    cases = [
        ([1e200, 1e200], 1.0, OUTSIDE_LEVEL_SET),   # V overflows, level finite
        ([1e308, 1e308], 1e300, OUTSIDE_LEVEL_SET),
        ([1e-200, 1e-200], 1.0, CERTIFIED_WITH_MARGIN),
        ([1e-200, 1e-200], 0.0, OUTSIDE_LEVEL_SET),  # V underflows but is > 0
        ([1.0, 1.0], 3.0, CERTIFIED_WITH_MARGIN),
        ([1.0, 1.0], 1.0, OUTSIDE_LEVEL_SET),
        ([0.0, 0.0], 0.0, CERTIFIED_WITH_MARGIN),    # V is exactly 0
    ]
    for x, level, expected in cases:
        assert verdict(stable, I2, x, level=level).code == expected, (x, level)


def test_a_negative_declared_level_excludes_every_sample():
    # V >= 0 for a positive definite P, so a negative level excludes
    # everything. Decided without touching the scaling, which is why it is
    # its own branch rather than a division that could produce a NaN.
    stable = constant_plant(np.diag([-1.0, -1.0]), name="stable")
    for x in ([0.0, 0.0], [1.0, 1.0], [1e200, 1e200], [1e-200, 1e-200]):
        assert verdict(stable, I2, x, level=-1e-30).code == OUTSIDE_LEVEL_SET, x
    # and the degenerate scale branches of the comparison itself
    from lyapunov.runtime import _exceeds_level

    sample = evaluate(stable, I2, [1.0, 1.0])
    infinite = replace(sample, state_scale=float(np.finfo(float).max))
    assert _exceeds_level(infinite, 1.0) is True      # s**2 overflows
    tiny = replace(sample, state_scale=5e-324)
    assert _exceeds_level(tiny, 1.0) is False         # s**2 underflows to zero


def test_a_reported_value_that_underflowed_is_recorded_as_out_of_range():
    # Both directions count as "the reported number does not fit". At
    # ||x|| ~ 1e-200 the unscaled V underflows to exactly 0 while the scaled
    # value says it is not zero, and a consumer printing V = 0.0 for a
    # strictly positive V should be able to tell.
    stable = constant_plant(np.diag([-1.0, -1.0]), name="stable")
    tiny = evaluate(stable, I2, [1e-200, 1e-200])
    assert tiny.value == 0.0
    assert tiny.scaled_value > 0.0
    assert tiny.value_out_of_range
    huge = evaluate(stable, I2, [1e200, 1e200])
    assert not np.isfinite(huge.value)
    assert huge.value_out_of_range
    ordinary = evaluate(stable, I2, [1.0, 1.0])
    assert ordinary.value == pytest.approx(2.0)
    assert not ordinary.value_out_of_range


# --- knobs that may only tighten, and the bound's own limits -------------


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), "0.5", True])
def test_a_level_that_would_disable_the_gate_is_refused(bad):
    # level=nan made ``sample.value > level`` false for every sample, so the
    # level gate silently vanished and the verdict came back certified.
    plant = constant_plant(np.diag([-1.0, -1.0]), name="d")
    with pytest.raises(ValueError, match="level must be"):
        verdict(plant, I2, [1.0, 1.0], level=bad)
    assert verdict(plant, I2, [1.0, 1.0], level=1.0).code == OUTSIDE_LEVEL_SET
    assert verdict(plant, I2, [1.0, 1.0], level=None).code == CERTIFIED_WITH_MARGIN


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
    # crossed the derived O(n^2) worst case at n = 16 and sat below it after
    # that. verdict has no dimension cap, so the crossing was real.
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
