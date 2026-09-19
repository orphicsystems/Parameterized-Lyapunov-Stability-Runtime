"""What the runtime is allowed to say about one sample, as a code.

A monitor cannot key on an exception message and cannot key on a bare
``certified`` boolean either. It needs a small, versioned set of outcomes
that covers what actually happens at a sample, so the code emitted here is
the contract, and ``Verdict.status`` is only the coarse bucket the older
call sites read.

The vocabulary is deliberately short, because most of what an operational
monitor wants to report is not something this package is in a position to
know. This package receives numbers. It never sees a sensor, a clock, or a
plant, so it cannot tell a stale sample from a fresh one, cannot tell a
model that has drifted from one that never fitted, and cannot tell that a
certificate has expired. Those statuses belong to the host that owns the
sensor and the clock; they are listed in :data:`HOST_OWNED_STATUSES` so the
boundary is testable rather than only written down.

Adding a code is a new version. Changing what a code means is not allowed
at all.
"""

from __future__ import annotations

RUNTIME_STATUS_VERSION = "runtime-status-v1"

#: The decrease form is negative definite at this sample, resolvably so,
#: and by more than any margin the caller declared. This is the only
#: status a monitor should treat as quiet.
CERTIFIED_WITH_MARGIN = "CERTIFIED_WITH_MARGIN"

#: The decrease form is negative definite and the sign is resolvable, but
#: the margin does not clear the margin the caller declared. The inequality
#: holds; the room the caller asked for does not.
#:
#: This fires only against a declared margin. An earlier draft also fired
#: it whenever the margin was within a fixed multiple of the float64
#: resolution, which made a public status turn on a constant with no
#: mathematical content. ``Verdict.margin_ratio`` reports that distance and
#: the consumer decides what it means.
MARGIN_LOW = "MARGIN_LOW"

#: The decrease form is resolvably NOT negative definite at this sample.
NOT_CERTIFIED = "NOT_CERTIFIED"

#: The decrease form is resolvably NOT negative definite, yet at this
#: sample the scalar ``x^T M x`` is resolvably negative. The sample
#: decreases; the certificate does not cover the space it lives in. Neither
#: a yes nor a no, and the honest third outcome.
DECREASE_NOT_DEFINITE = "DECREASE_NOT_DEFINITE"

#: The arithmetic left float64 before a sample could be read: forming the
#: decrease matrix, ``V``, or ``x^T M x`` overflowed to a non-finite value
#: even though every declared input was finite. No sample is produced,
#: because there is no number in it that means anything.
NUMERICAL_OVERFLOW = "NUMERICAL_OVERFLOW"

#: ``|max eig(M)|`` is at or below the float64 resolution of forming ``M``.
#: The instrument cannot tell a decrease from rounding, so it says so. This
#: is a refusal, not a failure of the plant and not a certificate.
NUMERICAL_INCONCLUSIVE = "NUMERICAL_INCONCLUSIVE"

#: ``theta`` or ``theta_dot`` is outside the box the plant declared. No
#: sample is produced: evaluating there would be a number about a plant
#: nobody declared.
OUTSIDE_PARAMETER_BOX = "OUTSIDE_PARAMETER_BOX"

#: ``V(x)`` exceeds the level set the caller declared. Says nothing about
#: the decrease, which may well hold there.
OUTSIDE_LEVEL_SET = "OUTSIDE_LEVEL_SET"

#: ``P`` is not positive definite at this parameter, so there is no
#: certificate to evaluate.
CERTIFICATE_NOT_POSITIVE = "CERTIFICATE_NOT_POSITIVE"

RUNTIME_STATUSES = frozenset(
    {
        CERTIFIED_WITH_MARGIN,
        MARGIN_LOW,
        NOT_CERTIFIED,
        DECREASE_NOT_DEFINITE,
        NUMERICAL_INCONCLUSIVE,
        NUMERICAL_OVERFLOW,
        OUTSIDE_PARAMETER_BOX,
        OUTSIDE_LEVEL_SET,
        CERTIFICATE_NOT_POSITIVE,
    }
)

#: The statuses under which the certificate inequality resolvably held at
#: the sample. ``MARGIN_LOW`` is one of them: the inequality held, and what
#: it withholds is the room the caller declared, not the inequality.
#:
#: The name says "inequality held", not "certified", on purpose.
#: ``Verdict`` exposes ``inequality_certified``, ``meets_required_margin``
#: and ``operationally_acceptable`` as three separate questions, because a
#: single ``certified`` boolean cannot answer them and the version of it
#: that tried returned True for a sample that had failed the caller's own
#: declared margin.
INEQUALITY_HELD_STATUSES = frozenset({CERTIFIED_WITH_MARGIN, MARGIN_LOW})

#: Statuses a deployed monitor needs and this package must never emit,
#: with the reason each one is out of reach from here. A caller that wants
#: these composes them around a verdict; it does not ask this package to
#: invent them.
HOST_OWNED_STATUSES: dict[str, str] = {
    "MODEL_MISMATCH": (
        "needs a measured trajectory to compare against A; this package "
        "receives A as numbers and never observes the plant"
    ),
    "STALE_STATE": "needs a clock and an arrival time; neither is an input here",
    "INVALID_SENSOR_DATA": (
        "needs a sensor; x arrives already reduced to a vector of floats"
    ),
    "CERTIFICATE_EXPIRED": (
        "needs a clock and an issuance policy, both of which live with the "
        "host that issued the certificate"
    ),
    "RUNTIME_FAULT": (
        "is a property of the process running the monitor, not of the "
        "evaluation it asked for"
    ),
}

#: The coarse bucket each code falls in, kept so older call sites and the
#: published reports keep reading one word. The bucket is lossy on purpose:
#: a monitor reads the code.
STATUS_BUCKET: dict[str, str] = {
    CERTIFIED_WITH_MARGIN: "certified",
    MARGIN_LOW: "certified",
    NOT_CERTIFIED: "violated",
    CERTIFICATE_NOT_POSITIVE: "violated",
    DECREASE_NOT_DEFINITE: "inconclusive",
    NUMERICAL_INCONCLUSIVE: "inconclusive",
    NUMERICAL_OVERFLOW: "inconclusive",
    OUTSIDE_LEVEL_SET: "outside-level",
    OUTSIDE_PARAMETER_BOX: "outside-box",
}


def require_status(code: str) -> str:
    """Admit only a code this package is in a position to emit."""
    if code in HOST_OWNED_STATUSES:
        raise ValueError(
            f"{code!r} belongs to the monitor host, not to the certificate "
            f"evaluator: it {HOST_OWNED_STATUSES[code]} ({RUNTIME_STATUS_VERSION})"
        )
    if code not in RUNTIME_STATUSES:
        raise ValueError(f"unknown runtime status {code!r} ({RUNTIME_STATUS_VERSION})")
    return code
