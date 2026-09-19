"""Parameterized Lyapunov Stability Runtime.

This package owns certificate structure ``V``. Linearization
``A = J_f(x*)`` is an input, formed in JSPT or supplied by the caller.
"""

from .benchmarks import CaseResult, run_suite
from .certificates import (
    AffineCertificate,
    QuadraticCertificate,
    affine_quadratic,
    quadratic,
)
from .charts import LinearChart, push_certificate, push_plant
from .linalg import NumericalOverflow
from .claims import (
    CHART_INVARIANCE,
    CHART_PUSH_REFUSED,
    CLAIM_CODES,
    CLAIM_CODES_VERSION,
    DECLARED_SAMPLES_ONLY,
    EQUATION_RESIDUAL,
    FORBIDDEN_CLAIMS,
    SAMPLE_DECREASE,
    SPECTRUM_DIAGNOSTIC,
    SUFFICIENT_COMMON_QUADRATIC,
)
from .checks import (
    CheckResult,
    check_chart_invariance,
    check_decrease,
    check_equation_residual,
    check_spectrum_agrees_with_certificate,
    check_vertices,
    spectral_abscissa,
    spectral_radius,
)
from .constitution import (
    DECREASE_RESOLUTION_FACTOR,
    MAX_KRONECKER_DIM,
    MIN_DECREASE_MARGIN,
    SYMMETRY_RELATIVE,
)
from .equation import (
    certificate_for_plant,
    decrease_matrix,
    decrease_resolution,
    solve_lyapunov,
)
from .plants import (
    AffinePlant,
    LinearPlant,
    affine_box_plant,
    constant_plant,
    plant_from_jacobian,
)
from .record import (
    COMPANION_RECORD_VERSION,
    MATURITY,
    as_companion_record,
    record_digest,
    verify_record,
)
from .reference_plants import door_closer_lpv, reference_catalogue
from .statuses import (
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
from .discrete_guest import (
    CLAIM_SCOPE as GUEST_CLAIM_SCOPE,
    GuestRefuse,
    GuestStatement,
    run_developable_defect,
    run_developable_star,
    run_discrete_decrease,
    run_fixture_suite,
    run_jacobi_steps,
    run_v_push,
)
from .host_callback import CallbackResult, Receipt, attach, attach_fixture_suite, public_values
from .runtime import CertificateSample, Verdict, evaluate, verdict

__all__ = [
    "AffineCertificate",
    "AffinePlant",
    "CERTIFICATE_NOT_POSITIVE",
    "CERTIFIED_WITH_MARGIN",
    "CHART_INVARIANCE",
    "CHART_PUSH_REFUSED",
    "CLAIM_CODES",
    "CLAIM_CODES_VERSION",
    "COMPANION_RECORD_VERSION",
    "CallbackResult",
    "CaseResult",
    "CertificateSample",
    "CheckResult",
    "DECLARED_SAMPLES_ONLY",
    "DECREASE_NOT_DEFINITE",
    "DECREASE_RESOLUTION_FACTOR",
    "EQUATION_RESIDUAL",
    "FORBIDDEN_CLAIMS",
    "GUEST_CLAIM_SCOPE",
    "GuestRefuse",
    "GuestStatement",
    "HOST_OWNED_STATUSES",
    "INEQUALITY_HELD_STATUSES",
    "LinearChart",
    "LinearPlant",
    "MARGIN_LOW",
    "MATURITY",
    "MAX_KRONECKER_DIM",
    "MIN_DECREASE_MARGIN",
    "NOT_CERTIFIED",
    "NUMERICAL_INCONCLUSIVE",
    "NUMERICAL_OVERFLOW",
    "NumericalOverflow",
    "OUTSIDE_LEVEL_SET",
    "OUTSIDE_PARAMETER_BOX",
    "QuadraticCertificate",
    "RUNTIME_STATUSES",
    "RUNTIME_STATUS_VERSION",
    "Receipt",
    "SAMPLE_DECREASE",
    "SPECTRUM_DIAGNOSTIC",
    "SUFFICIENT_COMMON_QUADRATIC",
    "SYMMETRY_RELATIVE",
    "Verdict",
    "affine_box_plant",
    "affine_quadratic",
    "as_companion_record",
    "attach",
    "attach_fixture_suite",
    "certificate_for_plant",
    "check_chart_invariance",
    "check_decrease",
    "check_equation_residual",
    "check_spectrum_agrees_with_certificate",
    "check_vertices",
    "constant_plant",
    "decrease_matrix",
    "decrease_resolution",
    "door_closer_lpv",
    "evaluate",
    "plant_from_jacobian",
    "public_values",
    "push_certificate",
    "push_plant",
    "quadratic",
    "record_digest",
    "reference_catalogue",
    "require_status",
    "run_developable_defect",
    "run_developable_star",
    "run_discrete_decrease",
    "run_fixture_suite",
    "run_jacobi_steps",
    "run_suite",
    "run_v_push",
    "solve_lyapunov",
    "spectral_abscissa",
    "spectral_radius",
    "verdict",
    "verify_record",
]

__version__ = "0.1.0rc1"
