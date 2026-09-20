#!/usr/bin/env python3
"""Receive a declared model and emit one bound computational companion record.

Run against the installed public API. Defaults are synthetic demonstration
samples, not measurements, and no model or certificate is synthesized here.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import lyapunov as L


# Presentation belongs to the host. The raw runtime code remains authoritative.
PRESENTATION_CATEGORIES = {
    L.CERTIFIED_WITH_MARGIN: "computationally_acceptable",
    L.MARGIN_LOW: "margin_shortfall",
    L.NOT_CERTIFIED: "certificate_violation",
    L.NUMERICAL_INCONCLUSIVE: "numerical_refusal",
    L.NUMERICAL_OVERFLOW: "numerical_refusal",
    L.CERTIFICATE_NOT_POSITIVE: "certificate_invalid",
    L.DECREASE_NOT_DEFINITE: "decrease_not_definite",
    L.OUTSIDE_PARAMETER_BOX: "outside_declared_domain",
    L.OUTSIDE_LEVEL_SET: "outside_declared_domain",
}


def json_vector(text: str) -> list[float]:
    """Require a finite JSON vector; do not coerce strings or booleans."""
    try:
        values = json.loads(text)
        if not isinstance(values, list) or not values:
            raise ValueError("expected a nonempty JSON list")
        if any(type(value) not in (int, float) for value in values):
            raise ValueError("every coordinate must be a number")
        vector = [float(value) for value in values]
        if not all(math.isfinite(value) for value in vector):
            raise ValueError("every coordinate must be finite")
        return vector
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def midpoint(box: dict) -> list[float]:
    # Halve before adding to avoid overflow; clamp roundoff at subnormal bounds.
    return [max(lo, min(hi, lo / 2.0 + hi / 2.0))
            for lo, hi in zip(box["lower"], box["upper"], strict=True)]


def companion_record(artifact: L.ModelArtifact, x: list[float],
                     theta: list[float] | None,
                     theta_dot: list[float] | None) -> dict:
    declared = artifact.to_dict()
    result = artifact.verdict(x, theta=theta, theta_dot=theta_dot)
    sample = result.sample
    diagnostics = None
    if sample is not None:
        diagnostics = {
            "value": None if sample.value_out_of_range else sample.value,
            "decrease": None if sample.value_out_of_range else sample.decrease,
            "value_out_of_range": sample.value_out_of_range,
            "state_scale_exponent": sample.state_scale_exponent,
            "scaled_value": sample.scaled_value,
            "scaled_decrease": sample.scaled_decrease,
        }
    record = L.as_companion_record("model-artifact-evaluation", {
        "artifact_digest": artifact.artifact_digest,
        "artifact_schema": declared["artifact_schema"],
        "runtime_version": L.__version__,
        "runtime_status_schema": L.RUNTIME_STATUS_VERSION,
        "sample": {"x": x, "theta": theta, "theta_dot": theta_dot},
        "code": result.code,
        "presentation_category": PRESENTATION_CATEGORIES[result.code],
        "inequality_certified": result.inequality_certified,
        "meets_required_margin": result.meets_required_margin,
        "operationally_acceptable": result.operationally_acceptable,
        "required_margin": artifact.required_margin,
        "level": artifact.level,
        "details": result.details,
        "diagnostics": diagnostics,
        "proof_status": "NOT_CHECKED",
    })
    assert L.verify_record(record)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", nargs="?", type=Path,
                        default=Path("examples/models/continuous-affine.json"),
                        help="sealed model JSON; default is the repository example")
    parser.add_argument("--state", type=json_vector,
                        help="state JSON list in declared order (default: synthetic 0.1 per coordinate)")
    parser.add_argument("--theta", type=json_vector,
                        help="parameter JSON list (default: declared box midpoint)")
    parser.add_argument("--theta-dot", type=json_vector,
                        help="rate JSON list (default: zero if in box, otherwise box midpoint)")
    args = parser.parse_args(argv)
    try:
        artifact = L.load_model_artifact(args.artifact)
        declared = artifact.to_dict()
        plant = declared["plant"]
        x = args.state if args.state is not None else [0.1] * artifact.plant.dim
        if len(x) != artifact.plant.dim:
            raise ValueError("state length must match the declared state dimension")
        theta, theta_dot = args.theta, args.theta_dot
        if plant["kind"] == "affine":
            if theta is None:
                theta = midpoint(plant["parameter_box"])
            count = len(plant["parameters"])
            if len(theta) != count:
                raise ValueError("theta length must match declared parameter count")
            if declared["time"]["convention"] == "continuous":
                rate = plant["rate_box"]
                if theta_dot is None:
                    theta_dot = ([0.0] * count if all(
                        lo <= 0.0 <= hi for lo, hi in
                        zip(rate["lower"], rate["upper"], strict=True)
                    ) else midpoint(rate))
                if len(theta_dot) != count:
                    raise ValueError("theta-dot length must match declared parameter count")
            elif theta_dot is not None:
                raise ValueError("discrete models do not accept theta-dot")
        elif theta is not None or theta_dot is not None:
            raise ValueError("linear models do not accept theta or theta-dot")
        record = companion_record(artifact, x, theta, theta_dot)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(record, indent=2, sort_keys=True, allow_nan=False))
    # An emitted refusal or violation is a valid evaluation, not a CLI failure.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
