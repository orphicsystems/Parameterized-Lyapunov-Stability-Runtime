#!/usr/bin/env python3
"""What DECREASE_RESOLUTION_FACTOR costs, measured against exact arithmetic.

Every other number in the resolution bound is derived: Higham's product
bound, Weyl, the LAPACK backward error. The factor is not. It covers the
eigensolver's polynomial ``p(n)``, which LAPACK guarantees only to be
"modestly growing", so it is a conservative implementation choice and has
to be published as one -- with its price attached, because it decides
whether a result can certify.

The ground truth here is exact, not a second floating-point opinion. For a
float ``A`` and ``P``, every entry of ``M = A^T P + P A`` is a finite sum of
products of binary fractions, so ``M`` has an exact rational value. Whether
that exact ``M`` is negative definite is then decided by rational LDL^T:
``-M`` is positive definite exactly when every pivot of its elimination is
positive, and with ``fractions.Fraction`` that test has no tolerance in it
at all. So for each draw we know, with certainty, which answer the
instrument should have given.

Two populations:

  boundary   drawn so that ``|max eig(M)|`` lands within a few multiples of
             the floor, where the choice of factor actually decides
  ordinary   random stable plants with a solved certificate, the population
             a monitor would really see, to measure how often a correct
             decrease is refused in practice

The number that must be zero is the false certification: the instrument
certifying a decrease that exact arithmetic says is not there. Over-refusal
is the price, and it is reported rather than hidden.

What this study can and cannot support. ``p(n) = n**2`` is a conservative
MODEL of the LAPACK symmetric eigensolver's backward error, not a theorem:
LAPACK guarantees only that the polynomial is "modestly growing". So the
defensible claim is "no false certification in the declared population, at
the declared dimensions, in the declared environment" -- which the record
below states explicitly. "Factor one is universally sufficient" is NOT
supported and is not claimed anywhere. Both the population and the
environment are written into the record so a reader can see the edge of the
evidence rather than infer it.

    python tools/resolution_sensitivity.py
    python tools/resolution_sensitivity.py --draws 400 --seed 7

Exit status is 0 only when no factor produced a false certification at or
above the shipped one, and when the shipped factor's own row is clean.
NumPy and the standard library only.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lyapunov.certificates import quadratic  # noqa: E402
from lyapunov.constitution import DECREASE_RESOLUTION_FACTOR  # noqa: E402
from lyapunov.equation import (  # noqa: E402
    certificate_for_plant,
    decrease_matrix,
    decrease_resolution,
)
from lyapunov.linalg import NumericalOverflow  # noqa: E402
from lyapunov.plants import constant_plant  # noqa: E402
from lyapunov.record import as_companion_record  # noqa: E402


def environment() -> dict:
    """What the measurement was made on. The bound is portable; the
    eigensolver's actual backward error is not necessarily."""
    import platform
    import sys

    config = {}
    try:  # numpy >= 2 reports the linked BLAS/LAPACK as dicts
        built = np.__config__.show(mode="dicts").get("Build Dependencies", {})
        for name in ("blas", "lapack"):
            info = built.get(name) or {}
            if info:
                config[name] = f"{info.get('name', '?')} {info.get('version', '?')}"
    except Exception:  # pragma: no cover - reporting must never fail the study
        config = {}
    return {
        "numpy": np.__version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "linear_algebra": config or "unreported",
    }

FACTORS = (1.0, 2.0, 4.0, 8.0, 16.0)
# Up to MAX_KRONECKER_DIM, the largest plant the solve accepts. The earlier
# range stopped at 8 while ``verdict`` has no dimension cap at all, so the
# study declared a population narrower than the one the package serves --
# and the bound is O(n^3), so the high end is exactly where it is stressed.
DIMENSIONS = (2, 3, 4, 6, 8, 12, 16, 24)

#: A study that measured almost nothing must not report "no false
#: certification". The property sweep refuses a vacuous property and the
#: differential harness refuses an unreached refusal kind; this is the same
#: guard for the same reason. A boundary population that is entirely on one
#: side of zero is not a boundary, and a factor that never refused anything
#: was never exercised.
MINIMUM_DRAWS = 50
MINIMUM_EACH_SIDE = 10


# --- exact ground truth ---------------------------------------------------


def exact_decrease_matrix(A: np.ndarray, P: np.ndarray) -> list[list[Fraction]]:
    """``A^T P + P A`` in exact rationals, from the same float entries."""
    n = A.shape[0]
    fa = [[Fraction(float(A[i, j])) for j in range(n)] for i in range(n)]
    fp = [[Fraction(float(P[i, j])) for j in range(n)] for i in range(n)]
    out = [[Fraction(0) for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for j in range(n):
            total = Fraction(0)
            for k in range(n):
                total += fa[k][i] * fp[k][j] + fp[i][k] * fa[k][j]
            out[i][j] = total
    return out


def exactly_negative_definite(M: list[list[Fraction]]) -> bool:
    """Is ``M`` negative definite? Decided exactly, with no tolerance.

    ``-M`` is positive definite exactly when symmetric Gaussian elimination
    on it produces a positive pivot at every step. A non-positive pivot
    cannot occur for a positive definite matrix, so the first one is a
    decision and not a numerical accident.
    """
    n = len(M)
    a = [[-M[i][j] for j in range(n)] for i in range(n)]
    for k in range(n):
        pivot = a[k][k]
        if pivot <= 0:
            return False
        for i in range(k + 1, n):
            multiplier = a[i][k] / pivot
            for j in range(k, n):
                a[i][j] -= multiplier * a[k][j]
    return True


# --- draws ----------------------------------------------------------------


def _spd(rng: np.random.Generator, n: int) -> np.ndarray:
    root = rng.normal(size=(n, n))
    return root @ root.T + n * np.eye(n)


def boundary_draw(rng: np.random.Generator, n: int) -> tuple[np.ndarray, np.ndarray]:
    """A plant whose ``max eig(M)`` sits within a few multiples of the floor.

    ``M(A - cI) = M(A) - 2cP`` is monotone decreasing in ``c`` for positive
    definite ``P``, so bisecting on ``c`` walks the largest eigenvalue onto
    any target. The target is drawn log-uniformly across the floor and on
    both sides of zero, which is where the factor decides the answer.
    """
    P = np.eye(n) if rng.random() < 0.5 else _spd(rng, n)
    A = rng.normal(size=(n, n))
    floor = decrease_resolution(A, P, factor=1.0)
    sign = 1.0 if rng.random() < 0.5 else -1.0
    target = sign * float(10.0 ** rng.uniform(-1.5, 1.7)) * floor

    def top(c: float) -> float:
        return float(np.max(np.linalg.eigvalsh(decrease_matrix(A - c * np.eye(n), P))))

    lo, hi = -1e3, 1e3
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if top(mid) > target:
            lo = mid
        else:
            hi = mid
    return A - 0.5 * (lo + hi) * np.eye(n), P


def ordinary_draw(rng: np.random.Generator, n: int) -> tuple[np.ndarray, np.ndarray] | None:
    """A random stable plant with a solved certificate: the real population."""
    root = rng.normal(size=(n, n))
    A = root - (float(np.max(np.real(np.linalg.eigvals(root)))) + rng.uniform(0.1, 2.0)) * np.eye(n)
    plant = constant_plant(A, name="A")
    try:
        cert = certificate_for_plant(plant)
    except ValueError:
        return None
    return A, np.asarray(cert.P, dtype=float)


# --- the classification under one factor ----------------------------------


def classify(A: np.ndarray, P: np.ndarray, factor: float) -> str:
    """certified / refused, using the shipped rule at this factor."""
    form = decrease_matrix(A, P)
    resolution = decrease_resolution(A, P, form=form, factor=factor)
    top = float(np.max(np.linalg.eigvalsh(form)))
    return "certified" if -top > max(resolution, 0.0) else "refused"


def run(draws: int, seed: int) -> dict:
    rows: list[dict] = []
    for population, draw in (("boundary", boundary_draw), ("ordinary", ordinary_draw)):
        tally = {f: {"false_certify": 0, "over_refuse": 0, "agree": 0} for f in FACTORS}
        truly_negative = 0
        total = 0
        tightest_certified = {f: float("inf") for f in FACTORS}
        rng = np.random.default_rng(seed)
        for index in range(draws):
            n = DIMENSIONS[index % len(DIMENSIONS)]
            made = draw(rng, n)
            if made is None:
                continue
            A, P = made
            try:
                truth = exactly_negative_definite(exact_decrease_matrix(A, P))
                form = decrease_matrix(A, P)
            except (NumericalOverflow, ValueError):
                continue
            total += 1
            truly_negative += int(truth)
            top = float(np.max(np.linalg.eigvalsh(form)))
            for factor in FACTORS:
                verdict = classify(A, P, factor)
                if verdict == "certified" and not truth:
                    tally[factor]["false_certify"] += 1
                elif verdict == "refused" and truth:
                    tally[factor]["over_refuse"] += 1
                else:
                    tally[factor]["agree"] += 1
                if verdict == "certified" and truth:
                    unit = decrease_resolution(A, P, form=form, factor=1.0)
                    tightest_certified[factor] = min(
                        tightest_certified[factor], -top / unit
                    )
        for factor in FACTORS:
            counts = tally[factor]
            rows.append(
                {
                    "population": population,
                    "factor": factor,
                    "draws": total,
                    "truly_negative": truly_negative,
                    "false_certify": counts["false_certify"],
                    "over_refuse": counts["over_refuse"],
                    "over_refuse_rate": (
                        counts["over_refuse"] / truly_negative if truly_negative else 0.0
                    ),
                    "tightest_certified_ratio": (
                        None
                        if tightest_certified[factor] == float("inf")
                        else round(tightest_certified[factor], 4)
                    ),
                }
            )
    return {"rows": rows}


def vacuity_complaints(result: dict) -> list[str]:
    """Reasons this study measured too little to report anything.

    Returned rather than raised, so the caller can print the table it did
    manage and then fail on the reason.
    """
    complaints: list[str] = []
    for population in ("boundary", "ordinary"):
        rows = [r for r in result["rows"] if r["population"] == population]
        if not rows:
            complaints.append(f"the {population} population produced no rows at all")
            continue
        drawn = rows[0]["draws"]
        negative = rows[0]["truly_negative"]
        if drawn < MINIMUM_DRAWS:
            complaints.append(
                f"only {drawn} {population} draws survived; {MINIMUM_DRAWS} is the "
                "least that says anything"
            )
        if population == "boundary":
            # A boundary population entirely on one side of zero is not a
            # boundary, and the factor decides nothing on it.
            if negative < MINIMUM_EACH_SIDE or drawn - negative < MINIMUM_EACH_SIDE:
                complaints.append(
                    f"the boundary population straddles nothing: {negative} truly "
                    f"negative and {drawn - negative} not, of {drawn}"
                )
            exercised = any(r["over_refuse"] > 0 for r in rows)
            if not exercised:
                complaints.append(
                    "no factor refused a single real decrease on the boundary "
                    "population, so none of them was exercised"
                )
    return complaints


def render(result: dict) -> str:
    env = result.get("environment", {})
    pop = result.get("dimensions", [])
    lines = [
        "# Resolution factor sensitivity",
        "",
        f"Dimensions: {', '.join(str(d) for d in pop) or 'unreported'}. "
        f"NumPy {env.get('numpy', '?')}, Python {env.get('python', '?')}, "
        f"{env.get('machine', '?')}, linear algebra: {env.get('linear_algebra', 'unreported')}.",
        "",
        "`p(n) = n**2` is a conservative model of the LAPACK symmetric",
        "eigensolver's backward error, not a theorem. The supported claim is",
        "\"no false certification in this population, at these dimensions, in",
        "this environment\" -- not that factor 1.0 is universally sufficient.",
        "",
        "Ground truth is exact rational LDL^T on the same float `A` and `P`,",
        "so `false_certify` counts decreases the instrument certified that are",
        "provably not negative definite, and `over_refuse` counts real",
        "decreases it refused. `tightest_certified_ratio` is the smallest",
        "`|max eig(M)|` that still certified, in multiples of the derived",
        "bound at factor 1.",
        "",
        "| population | factor | draws | truly ND | false certify | over-refuse | rate | tightest certified |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in result["rows"]:
        tightest = row["tightest_certified_ratio"]
        lines.append(
            f"| {row['population']} | {row['factor']:g} | {row['draws']} | "
            f"{row['truly_negative']} | {row['false_certify']} | "
            f"{row['over_refuse']} | {row['over_refuse_rate']:.3f} | "
            f"{'n/a' if tightest is None else f'{tightest:.3g}x'} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws", type=int, default=250)
    parser.add_argument("--seed", type=int, default=20260919)
    parser.add_argument("--write", action="store_true", help="write the results/ pin")
    args = parser.parse_args()

    result = run(args.draws, args.seed)
    result["environment"] = environment()
    result["dimensions"] = list(DIMENSIONS)
    print(render(result))

    complaints = vacuity_complaints(result)
    if complaints:
        print("\nthis study measured too little to report on:")
        for complaint in complaints:
            print(f"  {complaint}")
        return 1

    shipped = [r for r in result["rows"] if r["factor"] == DECREASE_RESOLUTION_FACTOR]
    failures = [r for r in result["rows"] if r["false_certify"] > 0]
    if args.write:
        record = as_companion_record(
            "resolution-sensitivity",
            {
                "status": "in-development",
                "seed": args.seed,
                "draws_per_population": args.draws,
                "dimensions": list(DIMENSIONS),
                "shipped_factor": DECREASE_RESOLUTION_FACTOR,
                "ground_truth": "exact rational LDL^T on A^T P + P A",
                "environment": environment(),
                "population": {
                    "boundary": (
                        "max eig(M) bisected onto a target drawn log-uniformly "
                        "across the floor on both sides of zero; P is the "
                        "identity or a random SPD matrix; A is standard normal"
                    ),
                    "ordinary": (
                        "random stable A with the certificate solved against "
                        "Q = I; the population a monitor would actually see"
                    ),
                },
                "claim": (
                    "no false certification in this population, at these "
                    "dimensions, in this environment. p(n) = n**2 is a "
                    "conservative model of the LAPACK eigensolver backward "
                    "error, not a theorem, so universal sufficiency of factor "
                    "1.0 is NOT claimed"
                ),
                "rows": result["rows"],
            },
        )
        target = ROOT / "results" / "resolution_sensitivity.json"
        target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        (ROOT / "results" / "resolution_sensitivity.md").write_text(
            render(result), encoding="utf-8"
        )
        print(f"wrote {target.name} and resolution_sensitivity.md")

    if failures:
        print("\nfactors that certified a decrease exact arithmetic denies:")
        for row in failures:
            print(f"  {row['population']} factor={row['factor']:g}: "
                  f"{row['false_certify']} false certifications")
        if any(r["factor"] >= DECREASE_RESOLUTION_FACTOR for r in failures):
            return 1
    if any(r["false_certify"] for r in shipped):
        return 1
    print("\nno false certification at or above the shipped factor "
          f"{DECREASE_RESOLUTION_FACTOR:g}, in this population and environment")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
