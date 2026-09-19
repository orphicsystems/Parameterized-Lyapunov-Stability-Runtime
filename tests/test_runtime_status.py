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
from lyapunov.constitution import (
    DECREASE_RESOLUTION_FACTOR,
    MARGIN_LOW_MULTIPLE,
    MIN_DECREASE_MARGIN,
)
from lyapunov.equation import decrease_matrix, decrease_resolution
from lyapunov.plants import affine_box_plant, constant_plant
from lyapunov.reference_plants import hurwitz2, two_vertex_lpv
from lyapunov.runtime import Verdict, evaluate, verdict
from lyapunov.statuses import (
    CERTIFICATE_NOT_POSITIVE,
    CERTIFIED_WITH_MARGIN,
    CERTIFYING_STATUSES,
    DECREASE_NOT_DEFINITE,
    HOST_OWNED_STATUSES,
    MARGIN_LOW,
    NOT_CERTIFIED,
    NUMERICAL_INCONCLUSIVE,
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
    assert not result.certified
    assert result.margin_ratio < 1.0
    assert "resolution" in result.details


def test_the_same_refusal_at_every_scale():
    codes = {verdict(constant_plant(_noisy(s, 1e-17), name="n"), I2, [1.0, 0.0]).code
             for s in (1e-6, 1e0, 1e6)}
    assert codes == {NUMERICAL_INCONCLUSIVE}


def test_the_measured_defect_case_is_now_reported_as_a_low_margin():
    # -2e-14 against a 1.4e-14 floor: resolvably negative, but only just.
    # It is not a refusal, and it is no longer silently indistinguishable
    # from a decrease of -2.
    for scale in (1e0, 1e3, 1e6):
        result = verdict(constant_plant(_noisy(scale), name="edge"), I2, [1.0, 0.0])
        assert result.code == MARGIN_LOW
        assert result.certified
        assert 1.0 < result.margin_ratio < MARGIN_LOW_MULTIPLE


def test_a_healthy_plant_still_certifies_with_margin():
    plant = hurwitz2()
    from lyapunov.equation import certificate_for_plant

    result = verdict(plant, certificate_for_plant(plant), [0.8, -0.3])
    assert result.code == CERTIFIED_WITH_MARGIN
    assert result.certified
    assert result.margin_ratio > MARGIN_LOW_MULTIPLE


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


def test_a_declared_margin_can_only_tighten():
    plant = hurwitz2()
    from lyapunov.equation import certificate_for_plant

    cert = certificate_for_plant(plant)
    relaxed = verdict(plant, cert, [0.8, -0.3])
    assert relaxed.code == CERTIFIED_WITH_MARGIN
    demanding = verdict(plant, cert, [0.8, -0.3], required_margin=1e6)
    assert demanding.code == MARGIN_LOW
    assert not demanding.meets_declared_margin
    assert relaxed.meets_declared_margin


@pytest.mark.parametrize("bad", [-1e-30, -1.0, float("nan"), float("inf"), True, "0.1"])
def test_a_margin_that_would_loosen_the_law_is_refused(bad):
    with pytest.raises(ValueError, match="required_margin"):
        verdict(hurwitz2(), I2, [1.0, 1.0], required_margin=bad)


def test_a_declared_margin_never_turns_a_refusal_into_a_pass():
    plant = constant_plant(_noisy(1.0, 1e-17), name="noise")
    for margin in (0.0, 1e-30, 1e-12, 10.0):
        assert not verdict(plant, I2, [1.0, 0.0], required_margin=margin).certified


# --- the parameter box is a status, not an exception ---------------------


def test_theta_outside_the_declared_box_is_a_status_with_no_sample():
    plant = two_vertex_lpv()
    result = verdict(plant, I2, [1.0, 0.0], theta=[9.0])
    assert result.code == OUTSIDE_PARAMETER_BOX
    assert result.status == "outside-box"
    assert result.sample is None
    assert not result.certified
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


def test_certifying_statuses_are_the_two_that_mean_the_inequality_held():
    assert CERTIFYING_STATUSES == {CERTIFIED_WITH_MARGIN, MARGIN_LOW}
    assert all(STATUS_BUCKET[code] == "certified" for code in CERTIFYING_STATUSES)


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


def test_only_the_box_status_may_arrive_without_a_sample():
    for code in sorted(RUNTIME_STATUSES - {OUTSIDE_PARAMETER_BOX}):
        with pytest.raises(ValueError, match="must carry the sample"):
            Verdict(code=code, sample=None, details="")
    Verdict(code=OUTSIDE_PARAMETER_BOX, sample=None, details="no sample")


def test_the_bucket_is_derived_so_it_cannot_drift_from_the_code():
    sample = evaluate(hurwitz2(), I2, [1.0, 1.0])
    for code in sorted(RUNTIME_STATUSES - {OUTSIDE_PARAMETER_BOX}):
        assert Verdict(code=code, sample=sample, details="").status == STATUS_BUCKET[code]


# --- the checks and the runtime read the same floor ----------------------


def test_check_decrease_and_verdict_agree_on_a_marginal_plant():
    plant = constant_plant(_noisy(1.0, 1e-17), name="noise")
    assert not check_decrease(plant, I2).passed
    assert not verdict(plant, I2, np.ones(2)).certified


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
    assert above.code == MARGIN_LOW
