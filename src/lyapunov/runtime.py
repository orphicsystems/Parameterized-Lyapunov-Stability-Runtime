"""Evaluate a certificate at a live (x, theta, theta_dot). This is the runtime."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from .certificates import AffineCertificate, Certificate, QuadraticCertificate
from .constitution import MARGIN_LOW_MULTIPLE, MIN_DECREASE_MARGIN
from .equation import decrease_matrix, decrease_resolution
from .linalg import Array, as_vector, hermitian_eigvals
from .plants import AffinePlant, LinearPlant, Plant
from .statuses import (
    CERTIFICATE_NOT_POSITIVE,
    CERTIFIED_WITH_MARGIN,
    CERTIFYING_STATUSES,
    DECREASE_NOT_DEFINITE,
    MARGIN_LOW,
    NOT_CERTIFIED,
    NUMERICAL_INCONCLUSIVE,
    OUTSIDE_LEVEL_SET,
    OUTSIDE_PARAMETER_BOX,
    STATUS_BUCKET,
    require_status,
)


@dataclass(frozen=True)
class CertificateSample:
    value: float
    decrease: float
    decrease_matrix: Array
    P: Array
    A: Array
    theta: Array | None
    theta_dot: Array | None
    P_rate: Array | None
    """The ``Pdot`` actually added to the decrease form.

    Zero for a constant ``P``, where it is zero by construction, and
    ``None`` in discrete time, where the law admits no rate term at all.
    Recording it keeps the common-quadratic case honest: the plant may
    declare a ``theta_dot`` box, and with a constant ``P`` that box does
    not enter the arithmetic. A silent ``None`` read as though it had.
    """
    min_P: float
    max_decrease: float
    resolution: float
    """Worst-case float64 noise on ``max_decrease``, from the same A and P.

    ``max_decrease`` is read off a matrix that floating-point arithmetic
    built, so its sign stops being information once it is smaller than
    this. Carried on the sample because it is a property of the arithmetic
    that produced the sample, not of the policy applied to it.
    """


@dataclass(frozen=True)
class Verdict:
    """One sample, classified, in a vocabulary a monitor can key on.

    ``code`` is the contract: a ``runtime-status-v1`` code, listed in
    ``statuses.py`` and documented in docs/RUNTIME-STATUS-v1.md. ``status``
    is the coarse bucket the earlier call sites read and is derived from
    the code, so the two can never drift apart.

    A shadow-mode monitor keys on ``code``. ``certified`` answers the
    narrower mathematical question -- did the certificate inequality hold
    here -- and is true for MARGIN_LOW as well, because the inequality did
    hold; what MARGIN_LOW withholds is room, not the inequality.
    """

    code: str
    sample: CertificateSample | None
    details: str
    resolution: float = 0.0
    """The float64 noise floor on ``max eig(M)`` at this A and P."""
    required_margin: float = 0.0
    """The allowance the caller declared, in the units of ``max eig(M)``."""

    def __post_init__(self) -> None:
        require_status(self.code)
        if self.code != OUTSIDE_PARAMETER_BOX and self.sample is None:
            raise ValueError(f"{self.code} must carry the sample it classified")

    @property
    def status(self) -> str:
        """The coarse bucket. Lossy on purpose; a monitor reads ``code``."""
        return STATUS_BUCKET[self.code]

    @property
    def certified(self) -> bool:
        return self.code in CERTIFYING_STATUSES

    @property
    def margin(self) -> float:
        """``-max eig(M)``: how negative the decrease form came out.

        Zero when there is no sample, which is the honest reading -- no
        evaluation happened.
        """
        if self.sample is None:
            return 0.0
        return -self.sample.max_decrease

    @property
    def margin_ratio(self) -> float:
        """The margin in multiples of the float64 resolution.

        This is the number that makes the defect visible. It was a constant
        45 across three decades of scaling, which is what a sign test looks
        like from the outside: the same answer whatever the arithmetic could
        actually see.
        """
        if self.resolution <= 0.0:
            return float("inf") if self.margin > 0.0 else 0.0
        return self.margin / self.resolution

    @property
    def meets_declared_margin(self) -> bool:
        """Did the decrease clear the allowance the caller declared?"""
        return self.margin > self.required_margin


def _plant_matrix(plant: Plant, theta: ArrayLike | None) -> Array:
    if isinstance(plant, LinearPlant):
        return plant.matrix(theta)
    if theta is None:
        raise ValueError(f"{plant.name} requires theta")
    return plant.matrix(theta)


def _certificate_matrix(certificate: Certificate, theta: ArrayLike | None) -> Array:
    if isinstance(certificate, QuadraticCertificate):
        return certificate.matrix(theta)
    if theta is None:
        raise ValueError(f"{certificate.name} requires theta")
    return certificate.matrix(theta)


def _parameter_rate(certificate: Certificate, theta_dot: ArrayLike | None) -> Array | None:
    if isinstance(certificate, QuadraticCertificate):
        # Common quadratic: Pdot is zero because P does not depend on theta,
        # not because a rate was ignored. Return the zero matrix explicitly
        # so the sample records what entered the form.
        return np.zeros_like(certificate.P)
    if theta_dot is None:
        raise ValueError(f"{certificate.name} requires theta_dot in continuous time")
    rate = as_vector(theta_dot, "theta_dot")
    if rate.size != certificate.n_parameters:
        raise ValueError("theta_dot does not match the certificate")
    total = np.zeros_like(certificate.P0)
    for weight, term in zip(rate, certificate.terms, strict=True):
        total = total + weight * term
    return total


def evaluate(
    plant: Plant,
    certificate: Certificate,
    x: ArrayLike,
    *,
    theta: ArrayLike | None = None,
    theta_dot: ArrayLike | None = None,
) -> CertificateSample:
    """Return V and the quadratic decrease form at one sample.

    The decrease is the certificate form, not a finite difference of V
    along a simulated trajectory.
    """
    if certificate.dim != plant.dim:
        raise ValueError("certificate and plant dimensions differ")
    state = as_vector(x, "x")
    if state.size != plant.dim:
        raise ValueError("state dimension does not match the plant")
    if isinstance(plant, AffinePlant) and theta is not None:
        plant.require_theta(theta)
        if theta_dot is not None:
            plant.require_rate(theta_dot)
    A = _plant_matrix(plant, theta)
    P = _certificate_matrix(certificate, theta)
    P_rate = None
    if plant.time == "continuous":
        P_rate = _parameter_rate(certificate, theta_dot)
    elif theta_dot is not None and np.asarray(theta_dot).size:
        raise ValueError("discrete plants do not take theta_dot")
    form = decrease_matrix(A, P, time=plant.time, P_rate=P_rate)
    value = float(state @ P @ state)
    decrease = float(state @ form @ state)
    theta_vec = None if theta is None else as_vector(theta, "theta")
    rate_vec = None if theta_dot is None else as_vector(theta_dot, "theta_dot")
    return CertificateSample(
        value=value,
        decrease=decrease,
        decrease_matrix=form,
        P=P,
        A=A,
        theta=theta_vec,
        theta_dot=rate_vec,
        P_rate=P_rate,
        min_P=float(np.min(hermitian_eigvals(P))),
        max_decrease=float(np.max(hermitian_eigvals(form))),
        resolution=decrease_resolution(A, P, time=plant.time, P_rate=P_rate, form=form),
    )


def _require_declared_margin(value: float) -> float:
    """A declared margin may only tighten the test, never loosen it.

    MIN_DECREASE_MARGIN stays frozen at 0.0. This is the caller's own
    allowance on top of it, so a negative one -- which would certify a
    decrease that is not negative -- is refused rather than clipped, the
    same way ``checks._require_tightening`` refuses a negative ``atol``.
    """
    if isinstance(value, bool) or not isinstance(
        value, (int, float, np.floating, np.integer)
    ):
        raise ValueError(
            f"required_margin must be a real number; got {type(value).__name__}"
        )
    number = float(value)
    if not np.isfinite(number) or number < 0.0:
        raise ValueError(
            f"required_margin must be finite and non-negative; got {value!r}"
        )
    return number


def verdict(
    plant: Plant,
    certificate: Certificate,
    x: ArrayLike,
    *,
    theta: ArrayLike | None = None,
    theta_dot: ArrayLike | None = None,
    level: float | None = None,
    required_margin: float = 0.0,
) -> Verdict:
    """Classify one sample against the certificate inequalities.

    The result carries a ``runtime-status-v1`` code, so a monitor keys on
    an enumerated outcome rather than on an exception message or on a bare
    boolean. CERTIFIED_WITH_MARGIN means this sample is inside the claimed
    decrease and positivity with room to spare. It is not a global proof
    unless the sample set is the declared vertex set of an affine problem
    whose inequalities are jointly convex in the usual LPV sense.

    Two floors apply, and they are different in kind:

    * the float64 resolution of the arithmetic that formed the decrease
      matrix. Below it the sign of ``max eig(M)`` is not information, and
      the answer is NUMERICAL_INCONCLUSIVE. This is not a policy choice and
      cannot be turned off.
    * ``required_margin``, the allowance the caller declares against model
      error, discretisation, or anything else it knows about and this
      package does not. It may only tighten: MIN_DECREASE_MARGIN stays 0.0.
    """
    required_margin = _require_declared_margin(required_margin)
    if isinstance(plant, AffinePlant):
        outside = None
        if theta is not None and not plant.theta_in_box(theta):
            outside = f"theta={np.asarray(theta, dtype=float).tolist()}"
        elif theta_dot is not None and not plant.rate_in_box(theta_dot):
            outside = f"theta_dot={np.asarray(theta_dot, dtype=float).tolist()}"
        if outside is not None:
            # No sample: evaluating outside the declared box would produce a
            # number about a plant nobody declared.
            return Verdict(
                code=OUTSIDE_PARAMETER_BOX,
                sample=None,
                details=f"{plant.name}: {outside} is outside the declared box",
                required_margin=required_margin,
            )
    sample = evaluate(plant, certificate, x, theta=theta, theta_dot=theta_dot)
    resolution = sample.resolution
    common = {"resolution": resolution, "required_margin": required_margin}
    if sample.min_P <= 0.0:
        return Verdict(
            code=CERTIFICATE_NOT_POSITIVE,
            sample=sample,
            details=f"P is not positive definite; min eig={sample.min_P:.3e}",
            **common,
        )
    if sample.value < 0.0:
        return Verdict(
            code=CERTIFICATE_NOT_POSITIVE,
            sample=sample,
            details=f"V={sample.value:.3e} is negative",
            **common,
        )
    if level is not None and sample.value > level:
        return Verdict(
            code=OUTSIDE_LEVEL_SET,
            sample=sample,
            details=f"V={sample.value:.3e} exceeds level {level:.3e}",
            **common,
        )
    margin = -sample.max_decrease
    ratio = margin / resolution if resolution > 0.0 else float("inf")
    # The scalar x^T M x carries the same perturbation as the matrix, scaled
    # by the Rayleigh denominator: for symmetric E, |x^T E x| <= ||E||_2
    # ||x||^2, and ``resolution`` already bounds ||E||_2. So the scalar floor
    # costs nothing extra and needs no second constant.
    state = as_vector(x, "x")
    scalar_floor = resolution * float(state @ state)
    if sample.decrease > scalar_floor:
        # The strongest negative result there is: at this very sample the
        # certificate resolvably fails to decrease. Checked first, because a
        # live monitor cares about this x before it cares about the form.
        return Verdict(
            code=NOT_CERTIFIED,
            sample=sample,
            details=(
                f"x^T M x={sample.decrease:.3e} is positive beyond its "
                f"resolution {scalar_floor:.3e}; V does not decrease here"
            ),
            **common,
        )
    if margin > max(resolution, MIN_DECREASE_MARGIN):
        if margin <= required_margin or margin < MARGIN_LOW_MULTIPLE * resolution:
            return Verdict(
                code=MARGIN_LOW,
                sample=sample,
                details=(
                    f"V={sample.value:.3e}, decrease={sample.decrease:.3e}, "
                    f"max eig(M)={sample.max_decrease:.3e} at {ratio:.3g}x "
                    f"resolution, declared margin {required_margin:.3e}"
                ),
                **common,
            )
        return Verdict(
            code=CERTIFIED_WITH_MARGIN,
            sample=sample,
            details=(
                f"V={sample.value:.3e}, decrease={sample.decrease:.3e}, "
                f"max eig(M)={sample.max_decrease:.3e} at {ratio:.3g}x resolution"
            ),
            **common,
        )
    if sample.max_decrease > resolution:
        # The form is resolvably not negative definite, but this sample did
        # not resolvably fail. Neither yes nor no, and saying so is the point.
        return Verdict(
            code=DECREASE_NOT_DEFINITE,
            sample=sample,
            details=(
                f"decrease matrix is not negative definite; max eig(M)="
                f"{sample.max_decrease:.3e}, yet x^T M x={sample.decrease:.3e} "
                "at this sample"
            ),
            **common,
        )
    # What is left is an eigenvalue smaller than the error in forming the
    # matrix it was read off. Its sign is rounding -- including at the origin
    # of a marginal plant, where the form is exactly zero and there is
    # nothing to certify.
    return Verdict(
        code=NUMERICAL_INCONCLUSIVE,
        sample=sample,
        details=(
            f"max eig(M)={sample.max_decrease:.3e} is within the float64 "
            f"resolution {resolution:.3e} of forming M; the sign is not "
            "information at this scale"
        ),
        **common,
    )
