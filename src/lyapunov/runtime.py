"""Evaluate a certificate at a live (x, theta, theta_dot). This is the runtime."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from .certificates import AffineCertificate, Certificate, QuadraticCertificate
from .constitution import MIN_DECREASE_MARGIN
from .equation import decrease_matrix, decrease_resolution
from .linalg import Array, NumericalOverflow, as_vector, hermitian_eigvals, require_finite_result
from .plants import AffinePlant, LinearPlant, Plant
from .statuses import (
    CERTIFICATE_NOT_POSITIVE,
    CERTIFIED_WITH_MARGIN,
    DECREASE_NOT_DEFINITE,
    INEQUALITY_HELD_STATUSES,
    MARGIN_LOW,
    NOT_CERTIFIED,
    NUMERICAL_INCONCLUSIVE,
    NUMERICAL_OVERFLOW,
    OUTSIDE_LEVEL_SET,
    OUTSIDE_PARAMETER_BOX,
    require_status,
)

#: Codes that arrive without a sample, because no readable evaluation
#: happened: the parameter was outside the declared box, or the arithmetic
#: left float64 before any number could be read off it.
SAMPLELESS_STATUSES = frozenset({OUTSIDE_PARAMETER_BOX, NUMERICAL_OVERFLOW})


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
    state_scale_exponent: int
    """The exponent of the power of two the state was divided by.

    The authoritative field. ``state_scale`` is ``2 ** state_scale_exponent``
    and exists for convenience; the exponent is what a consumer should carry,
    because the scaled representation
    ``(state_scale_exponent, scaled_value, scaled_decrease)`` is exact for
    every state while the reconstructed ``value`` is not.
    """
    state_scale: float
    """The power of two the state was divided by before evaluation.

    Quadratic classification is homogeneous: ``V(cx) = c^2 V(x)`` and
    ``(cx)^T M (cx) = c^2 x^T M x``, so for ``c > 0`` the SIGNS are
    invariant. Evaluating at ``x / s`` with ``s`` a power of two -- so the
    division is exact -- keeps the conclusion reachable for a state whose
    unscaled ``V`` overflows float64.
    """
    scaled_value: float
    """``V`` at the scaled state. Always finite; the classification reads this."""
    scaled_decrease: float
    """``x^T M x`` at the scaled state. Always finite."""
    value_out_of_range: bool
    """True when the REPORTED ``value`` or ``decrease`` is not representable.

    Either direction: overflowed to infinity, or underflowed to zero while
    the scaled value says it is not zero.

    A different thing from NUMERICAL_OVERFLOW. The conclusion still stands --
    it was reached on the scaled state -- and only the number a caller would
    print does not fit. Distinguishing the two is the point: "too big to
    write down" is not "too small to tell apart".
    """
    resolution: float
    """Worst-case float64 noise on ``max_decrease``, from the same A and P.

    ``max_decrease`` is read off a matrix that floating-point arithmetic
    built, so its sign stops being information once it is smaller than
    this. Carried on the sample because it is a property of the arithmetic
    that produced the sample, not of the policy applied to it.
    """


    def value_mantissa_exponent(self) -> tuple[float, int]:
        """``V`` as ``(mantissa, exponent)`` with ``V = mantissa * 2**exponent``.

        Exact for every state, including the ones where the reconstructed
        ``value`` field is infinity or zero. ``V = s**2 * scaled_value`` and
        ``s = 2**state_scale_exponent``, so the exponent is just shifted by
        ``2 * state_scale_exponent`` and nothing is ever squared.
        """
        mantissa, exponent = np.frexp(self.scaled_value)
        return float(mantissa), int(exponent) + 2 * self.state_scale_exponent

    def decrease_mantissa_exponent(self) -> tuple[float, int]:
        """``x^T M x`` as ``(mantissa, exponent)``. Exact, and signed."""
        mantissa, exponent = np.frexp(self.scaled_decrease)
        return float(mantissa), int(exponent) + 2 * self.state_scale_exponent


@dataclass(frozen=True)
class Verdict:
    """One sample, classified, in a vocabulary a monitor can key on.

    ``code`` is the contract: a ``runtime-status-v1`` code, listed in
    ``statuses.py`` and documented in docs/RUNTIME-STATUS-v1.md. There is no
    coarse ``status`` alias beside it -- the one that existed mapped
    MARGIN_LOW to "certified", so a single verdict could report
    ``operationally_acceptable=False`` and ``status="certified"`` at once.

    There is deliberately no single ``certified`` boolean. There were three
    different questions hiding inside one, and the draft that answered them
    all with one field returned True for a sample that had failed the
    caller's own declared margin -- so a declared margin changed the code
    and changed nothing a caller was likely to branch on. They are now
    separate:

    ``inequality_certified``
        did ``x^T M x < 0`` hold here, resolvably? Mathematics. This
        package owns it.
    ``meets_required_margin``
        did the margin clear the allowance the caller declared? Policy.
        The caller owns the number; this package only compares.
    ``operationally_acceptable``
        the conjunction, offered for a host that wants one field. It is
        still not an authorization: nothing here authorizes anything, and
        a host has its own statuses -- staleness, sensor validity, model
        agreement -- that this package cannot see.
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
        if self.code not in SAMPLELESS_STATUSES and self.sample is None:
            raise ValueError(f"{self.code} must carry the sample it classified")

    @property
    def inequality_certified(self) -> bool:
        """Did the decrease inequality resolvably hold at this sample?

        Mathematics only, and read off the arithmetic rather than off the
        code. That distinction matters at OUTSIDE_LEVEL_SET, where the
        classifier stops before it ever asks about the decrease: a
        code-derived answer would report False there, which reads as "the
        inequality failed" when the truth is "nobody asked". Here it
        reports what the decrease form actually did, and the code says
        which question governed the verdict.

        True for MARGIN_LOW as well, because the inequality did hold
        there; what MARGIN_LOW withholds is the room the caller asked for.
        """
        if self.sample is None or self.sample.min_P <= 0.0:
            return False
        return self.margin > max(self.resolution, MIN_DECREASE_MARGIN)

    @property
    def meets_required_margin(self) -> bool:
        """Did the margin clear the declared allowance, resolvably?

        Both floors, because either one alone lies. Against
        ``required_margin`` only, a margin of 2e-17 on a floor of 1.4e-14
        "meets" a declared allowance of zero, and a field that says a
        requirement was met on a number whose sign is rounding is a trap
        however carefully the conjunction downstream is written.
        """
        if self.sample is None:
            return False
        return self.margin > max(self.required_margin, self.resolution)

    @property
    def operationally_acceptable(self) -> bool:
        """The one status a monitor may treat as quiet, and nothing more.

        Deliberately not the conjunction of the two fields above: a sample
        outside the declared level set can satisfy both and is still not
        acceptable, because the caller asked a further question and the
        answer was no.

        Not an authorization. A host composes this with the statuses this
        package cannot produce -- staleness, sensor validity, model
        agreement -- before anything acts on it.
        """
        return self.code == CERTIFIED_WITH_MARGIN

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

        Reported rather than thresholded. This is the number that made the
        original defect visible -- it was a constant 45 across three
        decades of scaling, which is what a sign test looks like from the
        outside -- and it is the number a consumer uses to decide what
        "close to the floor" means for its own problem.
        """
        if self.resolution <= 0.0:
            return float("inf") if self.margin > 0.0 else 0.0
        return self.margin / self.resolution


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


def _state_scale_exponent(state: Array) -> int:
    """The exponent of the power of two to divide the state by.

    A power of two so that ``state / scale`` is exact: no bit of the state is
    lost to the rescaling, and the scaled evaluation is therefore a faithful
    evaluation of the same sample rather than of a nearby one. ``1.0`` for the
    zero state, where there is nothing to scale.
    """
    peak = float(np.max(np.abs(state)))
    if peak == 0.0 or not np.isfinite(peak):
        # The zero state is handled here rather than by frexp, so no part of
        # the scaling depends on what frexp does with a zero.
        return 0
    # frexp returns e with peak = m * 2**e and 0.5 <= m < 1, so 2**e >= peak
    # and 2**e OVERFLOWS when peak is near the largest finite double -- an
    # infinite scale divides the state to exactly zero and quietly classifies
    # the origin instead. Take e-1, so 2**(e-1) <= peak is always
    # representable and the scaled state lands in [1, 2).
    return int(np.frexp(peak)[1]) - 1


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
    # Evaluate at a scaled state. Quadratic classification is homogeneous, so
    # dividing x by a positive s leaves every SIGN alone, and taking s to be a
    # power of two makes the division exact. At ||x|| ~ 1e160 the unscaled V
    # and x^T M x both reach infinity; an earlier draft read one as a
    # certificate and the other as merely "not definite", because the scalar
    # failure test compares against ``resolution * (x @ x)`` and that is
    # infinite too. Refusing those was safe but unnecessary: the conclusion is
    # perfectly resolvable, it is only the number that will not fit.
    exponent = _state_scale_exponent(state)
    scale = float(np.ldexp(1.0, exponent))
    unit = state / scale
    scaled = require_finite_result(
        np.array([unit @ P @ unit, unit @ form @ unit, unit @ unit]),
        "V and the scalar decrease at the scaled state",
    )
    scaled_value = float(scaled[0])
    scaled_decrease = float(scaled[1])
    # The reported, unscaled numbers. These MAY leave float64, and that is
    # recorded rather than refused: the conclusion was not read from them.
    with np.errstate(over="ignore", invalid="ignore"):
        squared = scale * scale
        value = float(squared * scaled_value)
        decrease = float(squared * scaled_decrease)
    # Not representable, in either direction: overflowed to infinity, or
    # underflowed to zero while the scaled value says it is not zero.
    value_out_of_range = bool(
        not (np.isfinite(value) and np.isfinite(decrease))
        or (value == 0.0 and scaled_value != 0.0)
        or (decrease == 0.0 and scaled_decrease != 0.0)
    )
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
        state_scale_exponent=exponent,
        state_scale=scale,
        scaled_value=scaled_value,
        scaled_decrease=scaled_decrease,
        value_out_of_range=value_out_of_range,
        resolution=decrease_resolution(A, P, time=plant.time, P_rate=P_rate, form=form),
    )


def _exceeds_level(sample: CertificateSample, level: float) -> bool:
    """Is ``V(x) > level``, decided through the scaling rather than around it?

    ``V = s**2 * scaled_value``, so the question is ``scaled_value >
    level / s**2``. Both degenerate cases are handled rather than left to
    produce a NaN comparison that silently answers "no": ``s**2`` infinite
    makes the threshold zero, and ``s**2`` underflowed to zero means ``V`` is
    smaller than any positive level.
    """
    if level < 0.0:
        return True  # V >= 0 for a positive definite P
    if level == 0.0:
        return sample.scaled_value > 0.0
    squared = sample.state_scale * sample.state_scale
    if not np.isfinite(squared):
        return sample.scaled_value > 0.0
    if squared == 0.0:
        return False
    return sample.scaled_value > level / squared


def _require_declared_level(value: float) -> float:
    """A declared level must be a real, finite number.

    ``level=nan`` made ``sample.value > level`` false for every sample, so
    the level gate silently vanished and the verdict came back certified --
    exactly the kwarg-that-changes-the-law pattern GATE.md forbids, and the
    easiest one to reach by accident from an unparsed configuration field.
    ``level=inf`` is the same gate disabled more politely; ``None`` is how a
    caller says there is no level.
    """
    if isinstance(value, bool) or not isinstance(
        value, (int, float, np.floating, np.integer)
    ):
        raise ValueError(f"level must be a real number; got {type(value).__name__}")
    number = float(value)
    if not np.isfinite(number):
        raise ValueError(
            f"level must be finite; got {value!r}. Pass level=None for no level, "
            "rather than a value that disables the gate"
        )
    return number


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
    if level is not None:
        level = _require_declared_level(level)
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
    try:
        sample = evaluate(plant, certificate, x, theta=theta, theta_dot=theta_dot)
    except NumericalOverflow as exc:
        # Narrow on purpose: only the arithmetic running out becomes a
        # status. A dimension mismatch or a non-finite input is the
        # caller's error and still raises.
        return Verdict(
            code=NUMERICAL_OVERFLOW,
            sample=None,
            details=str(exc),
            required_margin=required_margin,
        )
    resolution = sample.resolution
    common = {"resolution": resolution, "required_margin": required_margin}
    if sample.min_P <= 0.0:
        return Verdict(
            code=CERTIFICATE_NOT_POSITIVE,
            sample=sample,
            details=f"P is not positive definite; min eig={sample.min_P:.3e}",
            **common,
        )
    if sample.scaled_value < 0.0:
        return Verdict(
            code=CERTIFICATE_NOT_POSITIVE,
            sample=sample,
            details=f"V={sample.value:.3e} is negative",
            **common,
        )
    if level is not None and _exceeds_level(sample, level):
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
    # Both sides at the scaled state, so this stays finite for any x.
    unit = as_vector(x, "x") / sample.state_scale
    scalar_floor = resolution * float(unit @ unit)
    if sample.scaled_decrease > scalar_floor:
        # The strongest negative result there is: at this very sample the
        # certificate resolvably fails to decrease. Checked first, because a
        # live monitor cares about this x before it cares about the form.
        return Verdict(
            code=NOT_CERTIFIED,
            sample=sample,
            details=(
                f"x^T M x={sample.scaled_decrease:.3e} (scaled) is positive beyond its "
                f"resolution {scalar_floor:.3e}; V does not decrease here"
            ),
            **common,
        )
    if margin > max(resolution, MIN_DECREASE_MARGIN):
        # MARGIN_LOW fires against a margin the caller declared, and
        # nothing else. There is no global multiple of the resolution that
        # decides "low": margin_ratio is reported and the consumer reads it.
        if margin <= required_margin:
            return Verdict(
                code=MARGIN_LOW,
                sample=sample,
                details=(
                    f"V={sample.value:.3e}, decrease={sample.decrease:.3e}, "
                    f"max eig(M)={sample.max_decrease:.3e} at {ratio:.3g}x "
                    f"resolution, short of the declared margin "
                    f"{required_margin:.3e}"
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
