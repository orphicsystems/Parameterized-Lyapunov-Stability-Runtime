"""Acceptance tests for certificate structure, not derivative estimates."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from .certificates import AffineCertificate, Certificate, QuadraticCertificate
from .claims import (
    CHART_INVARIANCE,
    CHART_PUSH_REFUSED,
    DECLARED_SAMPLES_ONLY,
    EQUATION_RESIDUAL,
    SAMPLE_DECREASE,
    SPECTRUM_DIAGNOSTIC,
    SUFFICIENT_COMMON_QUADRATIC,
    require_claim,
)
from .charts import LinearChart, push_certificate, push_plant
from .constitution import MIN_DECREASE_MARGIN, RESIDUAL_BACKWARD_FACTOR
from .equation import decrease_matrix
from .linalg import NumericalOverflow, hermitian_eigvals
from .plants import AffinePlant, LinearPlant, Plant
from .runtime import evaluate


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    residual: float
    details: str
    extra: dict[str, float]
    claim: str
    """What passing this check actually asserts, as a code from claims.py.

    ``passed=True`` on its own invites the reader to supply the claim, and
    the one they supply is usually larger than the one that was made.
    """

    def __post_init__(self) -> None:
        require_claim(self.claim)

    def raise_for_failure(self) -> None:
        if not self.passed:
            raise AssertionError(f"{self.name} failed: {self.details}")


def _require_tightening(atol: float) -> float:
    """``atol`` may only tighten a test, never loosen one.

    GATE.md: no backend may expose the identities as kwargs that change the
    law. A negative ``atol`` would turn a refusal into a pass, so it is
    refused rather than clipped.
    """
    if isinstance(atol, bool) or not isinstance(atol, (int, float, np.floating, np.integer)):
        raise ValueError(f"atol must be a real number; got {type(atol).__name__}")
    value = float(atol)
    if not np.isfinite(value) or value < 0.0:
        raise ValueError(f"atol must be finite and non-negative; got {atol!r}")
    return value


# There is deliberately no absolute atol on either scale-relative check.
# An ADDITIVE absolute term can only ever loosen a relative law, so it cannot
# be a tightening knob, and as a default it silently swallowed the problem:
# with atol = 1e-8, check_equation_residual published
# "[PASS] EQUATION_RESIDUAL" for a P that was three times wrong, because at
# ||Q|| = 1e-10 the floor was larger than the whole equation. rtol is the only
# dial and it tightens.
DEFAULT_EQUATION_RTOL = 1e-8
DEFAULT_CHART_RTOL = 1e-9


def _require_no_looser(value: float, default: float, name: str) -> float:
    """A tolerance may be made stricter, never weaker than its declared default.

    ``check_equation_residual(..., rtol=1e300)`` would otherwise report
    passed=True for any P at all, which is a kwarg that changes the law.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, np.floating, np.integer)):
        raise ValueError(f"{name} must be a real number; got {type(value).__name__}")
    number = float(value)
    if not np.isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be finite and non-negative; got {value!r}")
    if number > default:
        raise ValueError(
            f"{name}={number:.3e} is looser than the declared {default:.3e}; "
            "a tolerance may only tighten a test"
        )
    return number


def check_decrease(
    plant: Plant,
    certificate: Certificate,
    *,
    theta: ArrayLike | None = None,
    theta_dot: ArrayLike | None = None,
    atol: float = 0.0,
) -> CheckResult:
    """Require the decrease matrix to be negative definite at one parameter.

    ``atol`` only tightens the margin. A negative ``atol`` is refused.
    """
    atol = _require_tightening(atol)
    dummy = np.ones(plant.dim)
    try:
        sample = evaluate(plant, certificate, dummy, theta=theta, theta_dot=theta_dot)
    except NumericalOverflow as exc:
        # Reported, not raised, for the same reason a refused chart push is:
        # check_vertices sweeps corners, and one corner whose arithmetic
        # overflows is a failed corner rather than the end of the sweep.
        return CheckResult(
            name=f"decrease:{plant.name}:{certificate.name}",
            passed=False,
            residual=float("inf"),
            details=f"decrease not evaluable: {exc}",
            extra={"min_P": float("nan"), "max_decrease": float("nan"),
                   "resolution": float("inf")},
            claim=SAMPLE_DECREASE,
        )
    residual = sample.max_decrease + atol
    # The same floor ``verdict`` applies, for the same reason: below the
    # float64 resolution of forming M the sign of max eig(M) is rounding,
    # not a decrease. ``atol`` stacks on top and may only tighten further.
    floor = max(MIN_DECREASE_MARGIN, sample.resolution) + atol
    passed = sample.min_P > 0.0 and sample.max_decrease < -floor
    return CheckResult(
        name=f"decrease:{plant.name}:{certificate.name}",
        passed=passed,
        residual=residual,
        details=(
            f"min eig(P)={sample.min_P:.3e}, max eig(M)={sample.max_decrease:.3e}, "
            f"resolution={sample.resolution:.3e}"
        ),
        extra={
            "min_P": sample.min_P,
            "max_decrease": sample.max_decrease,
            "resolution": sample.resolution,
        },
        claim=SAMPLE_DECREASE,
    )


def check_vertices(
    plant: AffinePlant,
    certificate: Certificate,
    *,
    include_rates: bool = True,
    atol: float = 0.0,
) -> CheckResult:
    """Evaluate positivity and decrease at every declared (theta, theta_dot) corner.

    With a constant ``P`` the largest eigenvalue of the decrease family is
    convex in ``theta``, so it attains its box maximum at a corner and the
    corners are a sufficient common-quadratic test. That holds in discrete
    time too, where the form is quadratic in ``theta`` but the maximum is
    still a maximum of convex functions -- the degree in ``theta`` is not
    what decides it. With an ``AffineCertificate`` the convexity is lost and
    the corners are only the declared sample set, not a sufficient test for
    the box. That limit is reported, never hidden.
    """
    atol = _require_tightening(atol)
    worst = -np.inf
    worst_label = ""
    failures = 0
    checked = 0
    for theta in plant.vertices():
        rates: tuple[ArrayLike | None, ...]
        if plant.time == "continuous" and include_rates and isinstance(certificate, AffineCertificate):
            rates = plant.rate_vertices()
        else:
            rates = (None,)
        for theta_dot in rates:
            checked += 1
            result = check_decrease(
                plant,
                certificate,
                theta=theta,
                theta_dot=theta_dot,
                atol=atol,
            )
            if result.extra["max_decrease"] > worst:
                worst = result.extra["max_decrease"]
                worst_label = f"theta={np.asarray(theta).tolist()} rate={None if theta_dot is None else np.asarray(theta_dot).tolist()}"
            if not result.passed:
                failures += 1
    passed = failures == 0 and checked > 0
    sufficient = isinstance(certificate, QuadraticCertificate)
    code = SUFFICIENT_COMMON_QUADRATIC if sufficient else DECLARED_SAMPLES_ONLY
    # A constant P has Pdot = 0 by construction, so a declared rate box
    # cannot enter the decrease form at all. Say that, rather than letting
    # the bound look as though it was used.
    rate_note = ""
    if sufficient and isinstance(plant, AffinePlant):
        if float(np.max(np.abs(plant.rate_max - plant.rate_min))) > 0.0:
            rate_note = (
                "; the declared theta_dot box does not enter: a constant P has "
                "Pdot = 0"
            )
    return CheckResult(
        name=f"vertices:{plant.name}:{certificate.name}",
        passed=passed,
        residual=worst,
        details=(
            f"{checked} corners, {failures} failed; worst {worst_label} "
            f"max eig(M)={worst:.3e}{rate_note}"
        ),
        extra={
            "corners": float(checked),
            "failures": float(failures),
            "worst": worst,
            "sufficient_for_box": float(sufficient),
        },
        claim=code,
    )


def check_chart_invariance(
    plant: LinearPlant,
    certificate: QuadraticCertificate,
    chart: LinearChart,
    x: ArrayLike,
    *,
    rtol: float = DEFAULT_CHART_RTOL,
) -> CheckResult:
    """V and the scalar decrease must be invariant under x' = T x.

    A chart this package accepts can still push a certificate out of float64:
    at a high condition number the computed ``P'`` may not be positive
    definite even though the exact congruence is. That is a refusal, and it
    is reported here as a failed check rather than raised, so a caller
    sweeping charts sees it the same way as any other failure. The refusal
    itself still stands in ``push_certificate``.
    """
    rtol = _require_no_looser(rtol, DEFAULT_CHART_RTOL, "rtol")
    sample = evaluate(plant, certificate, x)
    try:
        primed_plant = push_plant(plant, chart)
        primed_cert = push_certificate(certificate, chart)
    except ValueError as exc:
        return CheckResult(
            name=f"chart:{plant.name}:{chart.name}",
            passed=False,
            residual=float("inf"),
            details=f"chart push refused: {exc}",
            extra={
                "value_gap": float("inf"),
                "decrease_gap": float("inf"),
                "P_frobenius_ratio": float("nan"),
            },
            claim=CHART_PUSH_REFUSED,
        )
    x_prime = chart.T @ np.asarray(x, dtype=float)
    primed = evaluate(primed_plant, primed_cert, x_prime)
    value_gap = abs(sample.value - primed.value)
    decrease_gap = abs(sample.decrease - primed.decrease)
    residual = max(value_gap, decrease_gap)
    # No absolute floor: at ||P|| ~ 1e-12 an atol of 1e-10 was fifty times V
    # itself, so the check passed a real 1e-11 invariance break.
    scale = max(abs(sample.value), abs(sample.decrease))
    passed = residual <= rtol * scale
    return CheckResult(
        name=f"chart:{plant.name}:{chart.name}",
        passed=passed,
        residual=residual,
        details=(
            f"V gap={value_gap:.3e}, decrease gap={decrease_gap:.3e}; "
            f"unscaled ||P||_F={float(np.linalg.norm(certificate.P, 'fro')):.3e} "
            f"vs ||P'||_F={float(np.linalg.norm(primed_cert.P, 'fro')):.3e}"
        ),
        extra={
            "value_gap": value_gap,
            "decrease_gap": decrease_gap,
            "P_frobenius_ratio": float(
                np.linalg.norm(primed_cert.P, "fro")
                / max(np.linalg.norm(certificate.P, "fro"), 1e-16)
            ),
        },
        claim=CHART_INVARIANCE,
    )


def check_equation_residual(
    plant: LinearPlant,
    certificate: QuadraticCertificate,
    Q: ArrayLike,
    *,
    rtol: float = DEFAULT_EQUATION_RTOL,
) -> CheckResult:
    rtol = _require_no_looser(rtol, DEFAULT_EQUATION_RTOL, "rtol")
    Q_mat = np.asarray(Q, dtype=float)
    residual_matrix = decrease_matrix(plant.A, certificate.P, time=plant.time) + Q_mat
    residual = float(np.max(np.abs(residual_matrix)))
    scale = float(np.max(np.abs(Q_mat)))
    # The floor is the rounding of forming the residual itself, the same
    # backward-error term solve_lyapunov uses, not a constant with units.
    backward = (
        RESIDUAL_BACKWARD_FACTOR
        * float(np.finfo(float).eps)
        * float(np.max(np.abs(plant.A)))
        * float(np.max(np.abs(certificate.P)))
    )
    passed = residual <= max(rtol * scale, backward)
    return CheckResult(
        name=f"equation:{plant.name}:{certificate.name}",
        passed=passed,
        residual=residual,
        details=f"max |A-form + Q|={residual:.3e}",
        extra={"relative": residual / scale},
        claim=EQUATION_RESIDUAL,
    )


def spectral_radius(A: ArrayLike) -> float:
    return float(np.max(np.abs(np.linalg.eigvals(np.asarray(A, dtype=float)))))


def spectral_abscissa(A: ArrayLike) -> float:
    return float(np.max(np.real(np.linalg.eigvals(np.asarray(A, dtype=float)))))


def check_spectrum_agrees_with_certificate(
    plant: LinearPlant,
    certificate: QuadraticCertificate,
) -> CheckResult:
    """Spectrum is a diagnostic. The certificate is the claim.

    A certified continuous plant must have negative spectral abscissa.
    A certified discrete plant must have spectral radius < 1. The
    converse is not checked: a Hurwitz A without a supplied P is not a
    certificate.
    """
    form = decrease_matrix(plant.A, certificate.P, time=plant.time)
    max_decrease = float(np.max(hermitian_eigvals(form)))
    if plant.time == "continuous":
        diagnostic = spectral_abscissa(plant.A)
        consistent = not (max_decrease < 0.0 and diagnostic >= 0.0)
        details = f"abscissa={diagnostic:.3e}, max eig(M)={max_decrease:.3e}"
    else:
        diagnostic = spectral_radius(plant.A)
        consistent = not (max_decrease < 0.0 and diagnostic >= 1.0)
        details = f"radius={diagnostic:.3e}, max eig(M)={max_decrease:.3e}"
    return CheckResult(
        name=f"spectrum:{plant.name}",
        passed=consistent,
        residual=diagnostic,
        details=details,
        extra={"diagnostic": diagnostic, "max_decrease": max_decrease},
        claim=SPECTRUM_DIAGNOSTIC,
    )
