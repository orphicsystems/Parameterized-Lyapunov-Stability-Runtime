#!/usr/bin/env python3
"""A shadow-mode monitor host, written against the installed public API only.

This file is the freeze test. It imports `lyapunov` and `numpy`, touches
nothing private, and is meant to stay byte-for-byte unchanged across the
release-candidate cycle. If it needs an edit, the interface moved.

Nothing here is physical. The plant is a set of numbers written down in this
file, in exactly the sense that any declared A is. The host statuses below
are composed HERE, by the host, because the evaluator receives numbers and
cannot see a sensor or a clock.
"""

from __future__ import annotations

import sys

import numpy as np

import lyapunov as L

# --- what a host owns, and the evaluator does not ------------------------

HOST_STATUSES = ("STALE_STATE", "INVALID_SENSOR_DATA", "MODEL_MISMATCH")


def host_gate(age_s: float, sensor_ok: bool, residual_norm: float,
              residual_bound: float) -> str | None:
    """The statuses the evaluator refuses to invent, composed by the host.

    A real host would derive `residual_bound` from held-out data. Here it is
    declared, because this file is a contract test and not an experiment.
    """
    if not sensor_ok:
        return "INVALID_SENSOR_DATA"
    if age_s > 0.02:
        return "STALE_STATE"
    if residual_norm > residual_bound:
        return "MODEL_MISMATCH"
    return None


def main() -> int:
    print(f"lyapunov {L.__version__}   {L.RUNTIME_STATUS_VERSION}   "
          f"{L.CLAIM_CODES_VERSION}   {L.COMPANION_RECORD_VERSION}")
    print(f"maturity: {L.MATURITY}\n")

    # A declared single-axis servo in closed loop. Every number is written
    # here by hand; none of it is measured and none of it is a Jacobian.
    inertia, damping = 0.012, 0.08
    kp, kd = 4.0, 0.35
    A_open = np.array([[0.0, 1.0], [0.0, -damping / inertia]])
    B = np.array([[0.0], [1.0 / inertia]])
    K = np.array([[-kp, -kd]])
    plant = L.constant_plant(A_open + B @ K, name="axis-1-closed-loop")
    certificate = L.certificate_for_plant(plant)

    # Offline, before anything runs: does the certificate hold at all?
    offline = L.check_decrease(plant, certificate)
    print(f"offline  [{'PASS' if offline.passed else 'FAIL'}] {offline.claim}")
    print(f"         {offline.details}\n")
    if not offline.passed:
        return 1

    level = 0.5
    required_margin = 1e-3
    samples = [
        # label,              x,                 age,   sensor, residual
        ("at rest",           [0.0, 0.0],        0.001, True,  0.0),
        ("small error",       [0.010, 0.0],      0.002, True,  1e-4),
        ("mid transient",     [0.050, -0.40],    0.002, True,  5e-4),
        ("late sample",       [0.012, -0.05],    0.050, True,  1e-4),
        ("encoder dropout",   [0.012, -0.05],    0.002, False, 1e-4),
        ("model has drifted", [0.012, -0.05],    0.002, True,  9e-1),
        ("beyond the level",  [2.0, 8.0],        0.002, True,  1e-3),
        ("absurd state",      [1e200, 1e200],    0.002, True,  1e-3),
    ]

    print(f"{'sample':<20}{'code':<24}{'ineq':>6}{'mrgn':>6}{'ok':>6}  host")
    codes, decided = set(), []
    for label, x, age, sensor_ok, residual in samples:
        verdict = L.verdict(plant, certificate, x, level=level,
                            required_margin=required_margin)
        host = host_gate(age, sensor_ok, residual, residual_bound=1e-2)
        codes.add(verdict.code)
        decided.append({"sample": label, "code": verdict.code,
                        "host_status": host,
                        "acceptable": bool(verdict.operationally_acceptable
                                           and host is None)})
        print(f"{label:<20}{verdict.code:<24}"
              f"{str(verdict.inequality_certified):>6}"
              f"{str(verdict.meets_required_margin):>6}"
              f"{str(verdict.operationally_acceptable):>6}  {host or '-'}")

    # The evaluator must refuse to speak for the host.
    for status in HOST_STATUSES:
        try:
            L.require_status(status)
        except ValueError:
            continue
        print(f"\nFAIL: the evaluator emitted the host-owned {status}")
        return 1

    record = L.as_companion_record("shadow-monitor-contract",
                                   {"samples": decided, "level": level,
                                    "required_margin": required_margin})
    assert L.verify_record(record)
    assert record["may_authorize"] is False
    assert record["maturity"]["physical_validation"] == "not_started"
    assert record["maturity"]["deployment_authorization"] == "prohibited"

    print(f"\ncodes reached: {len(codes)}")
    print("record sealed; it authorizes nothing and claims no physical validation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
