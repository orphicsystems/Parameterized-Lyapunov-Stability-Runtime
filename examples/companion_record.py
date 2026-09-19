"""Write a companion record another repository can bind by digest.

This is the whole attachment surface. A consumer binds `record_digest`. It
does not import `lyapunov`, does not call JSPT, does not run SP1, and does
not learn anything about a building from this file.

The plant is a door closer declared by hand in `lyapunov.reference_plants`:
an inertia, a spring, and an adjustable damping valve on a declared box.
None of it is formed from geometry. A certificate on it is a statement
about that matrix.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lyapunov.checks import check_vertices  # noqa: E402
from lyapunov.equation import solve_lyapunov  # noqa: E402
from lyapunov.record import as_companion_record  # noqa: E402
from lyapunov.reference_plants import door_closer_lpv  # noqa: E402
from lyapunov.reports import write_report  # noqa: E402


def build() -> dict:
    plant = door_closer_lpv()
    midpoint = [float(0.5 * (plant.theta_min[0] + plant.theta_max[0]))]
    certificate = solve_lyapunov(
        plant.matrix(midpoint), time=plant.time, name="V-door-closer"
    )
    corners = check_vertices(plant, certificate, include_rates=False)
    return as_companion_record(
        "declared-plant-vertex-check",
        {
            "plant": {
                "name": plant.name,
                "time": plant.time,
                "declared": plant.notes,
                "parameter_names": list(plant.parameter_names),
                "theta_box": [plant.theta_min.tolist(), plant.theta_max.tolist()],
                "rate_box": [plant.rate_min.tolist(), plant.rate_max.tolist()],
                "vertices": [corner.tolist() for corner in plant.vertices()],
                "A_at_vertices": [
                    plant.matrix(corner).tolist() for corner in plant.vertices()
                ],
            },
            "certificate": {
                "name": certificate.name,
                "P": certificate.P.tolist(),
                "solved_at_theta": midpoint,
                "notes": certificate.notes,
            },
            "check": {
                "claim": corners.claim,
                "passed": bool(corners.passed),
                "corners": int(corners.extra["corners"]),
                "failures": int(corners.extra["failures"]),
                "worst_max_eigenvalue": float(corners.extra["worst"]),
                "sufficient_for_box": bool(corners.extra["sufficient_for_box"]),
                "details": corners.details,
            },
            "notes": (
                "A is declared by hand, never formed from geometry or an IFC "
                "entity. The claim is the code above and nothing larger: it "
                "says a common quadratic holds at the declared corners of a "
                "declared box. It is not a disposition, not a fitness for "
                "any purpose, and not a statement about a door."
            ),
        },
    )


def main() -> None:
    record = build()
    target = ROOT / "results" / "door_closer.json"
    write_report(target, json.dumps(record, indent=2) + "\n")
    print(target)
    print("record_kind  ", record["record_kind"])
    print("claim        ", record["check"]["claim"])
    print("record_digest", record["record_digest"])
    print("may_authorize", record["may_authorize"])


if __name__ == "__main__":
    main()
