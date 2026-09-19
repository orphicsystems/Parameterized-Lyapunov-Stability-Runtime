"""The companion record: what another repository binds, and nothing more.

A consumer binds a digest. It does not import this package, does not call
JSPT, and does not run SP1. That is the whole attachment, and keeping it
that narrow is what lets two instruments share a toolkit without sharing an
ontology.

For a digest to be bindable it has to be stable. ``results/cross_reference.json``
carried a ``generated_at`` stamp, so the sha256 of the file changed on every
regeneration even when not one number moved, and a consumer that pinned it
would see the bind break for no reason. The digest here covers the
substantive content and skips the fields that are about the run rather than
the result.

Every companion record carries the same refuse fields, so a consumer reads
one shape whatever produced it:

    record_schema   companion-record-v1
    record_kind     which runner wrote it
    claim_scope     computational-integrity-only
    may_authorize   false, always
    confirmed_out_of_development
    record_digest   sha256 over the content, excluding the volatile fields

The record says what was evaluated. It does not say the plant is stable, and
it cannot be a disposition in anybody's world.
"""

from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
import json
from typing import Any

COMPANION_RECORD_VERSION = "companion-record-v1"

CLAIM_SCOPE = "computational-integrity-only"

#: Maturity, as four axes instead of one boolean.
#:
#: ``confirmed_out_of_development: false`` is true and nearly useless: it
#: says one thing about a package whose numerical laws are pinned and
#: measured, whose public surface is still moving, and which has never been
#: connected to a physical system. A reader who saw the tests pass could
#: reasonably take the single flag as the only thing standing between this
#: and a servo. These four cannot be read that way.
#:
#: ``kernel_api``            frozen | changing
#: ``numerical_validation``  passed | failing | not_started
#: ``physical_validation``   passed | in_progress | not_started
#: ``deployment_authorization`` always prohibited
MATURITY: dict[str, str] = {
    # The runtime status vocabulary and the Verdict fields changed after
    # review. Frozen means a consumer can pin them; that is not true today.
    "kernel_api": "changing",
    # 226 tests, 62/62 mutations, 9 metamorphic properties, the resolution
    # bound measured against exact rational arithmetic.
    "numerical_validation": "passed",
    # Nothing here has been connected to a plant. No servo, no encoder, no
    # held-out trajectory, no measured model residual.
    "physical_validation": "not_started",
    # Not a status that can change by making tests greener.
    "deployment_authorization": "prohibited",
}

#: The one axis that is a prohibition rather than a report.
REQUIRED_DEPLOYMENT_AUTHORIZATION = "prohibited"

#: Facts about the run or the host, not about the result. Excluded from the
#: digest so the same numbers bind to the same digest on another machine and
#: on another day. ``cargo_prove_available`` is a property of the host's
#: toolchain; binding it would make an identical record hash differently
#: wherever cargo-prove happens to be installed.
VOLATILE_FIELDS = frozenset(
    {"generated_at", "record_digest", "cargo_prove_available", "guest_manifest"}
)


def record_digest(payload: Mapping[str, Any]) -> str:
    """sha256 over the record's content, skipping the volatile fields."""
    stable = {key: value for key, value in payload.items() if key not in VOLATILE_FIELDS}
    encoded = json.dumps(stable, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode("utf-8")).hexdigest()


def as_companion_record(kind: str, body: Mapping[str, Any]) -> dict[str, Any]:
    """Stamp the fields every companion record carries, then seal it.

    ``kind`` names the runner, so a consumer can tell a cross-reference
    record from a guest suite without parsing the body.
    """
    if not kind or not isinstance(kind, str):
        raise ValueError("a companion record must name the runner that wrote it")
    record: dict[str, Any] = {
        "record_schema": COMPANION_RECORD_VERSION,
        "record_kind": kind,
        "claim_scope": CLAIM_SCOPE,
        "may_authorize": False,
        **dict(body),
    }
    record.setdefault("confirmed_out_of_development", False)
    record.setdefault("maturity", dict(MATURITY))
    if record["may_authorize"] is not False:
        raise ValueError("a companion record may never authorize anything")
    if record["claim_scope"] != CLAIM_SCOPE:
        raise ValueError(f"claim_scope must be {CLAIM_SCOPE!r}")
    maturity = record["maturity"]
    if set(maturity) != set(MATURITY):
        raise ValueError(f"maturity must report exactly {sorted(MATURITY)}")
    if maturity["deployment_authorization"] != REQUIRED_DEPLOYMENT_AUTHORIZATION:
        raise ValueError(
            "deployment_authorization is a prohibition, not a field a record "
            f"may set; it must stay {REQUIRED_DEPLOYMENT_AUTHORIZATION!r}"
        )
    record["record_digest"] = record_digest(record)
    return record


def verify_record(record: Mapping[str, Any]) -> bool:
    """Recompute the digest a consumer bound, without importing anything else.

    A consumer does not need this function -- twenty lines of stdlib will do,
    and that is the point. It is here so the repository tests the contract it
    publishes.
    """
    claimed = record.get("record_digest")
    return isinstance(claimed, str) and claimed == record_digest(record)
