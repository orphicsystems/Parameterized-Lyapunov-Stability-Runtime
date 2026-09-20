#!/usr/bin/env python3
"""Metamorphic sweep of the float64 oracle.

The suite pins the binding laws on fixtures. A fixture shows a law holds
once. These are the same laws stated as relations that must hold for every
admissible input, checked over randomly drawn plants, certificates and
charts:

  chart-invariance   V'(Tx) = V(x) and the scalar decrease is unchanged
  chart-composition  pushing through T1 then T2 equals pushing through T2 T1
  solve-round-trip   a solved P satisfies its own equation, and is PD
  verdict-agreement  verdict() and check_decrease() never disagree
  vertex-sufficiency a constant P is bounded by the corners of the box
  spectrum-consistency a certified plant is Hurwitz / a contraction
  refusal-stability  a refusal does not depend on an irrelevant rescaling
  status-scale-free  rescaling A and P by powers of two keeps the status
  box-is-exact       box membership agrees with exact rational comparison
  chart-conclusion   an accepted chart never inverts the conclusion
  state-scale-free   scaling x by a power of two never changes the verdict

A refusal is a legitimate outcome everywhere: the instrument is allowed to
say no, and the sweep only requires that when it says yes, the relation
holds. Refusal counts are reported so a property that is silently never
exercised cannot look like a pass.

    python tools/property_sweep.py                  # 2000 draws per property
    python tools/property_sweep.py --draws 20000 --seed 7

Exit status is 0 only when every property holds on every draw it reached.
NumPy only, no new dependency.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lyapunov.certificates import quadratic  # noqa: E402
from lyapunov.charts import LinearChart, push_certificate, push_plant  # noqa: E402
from lyapunov.checks import check_decrease, check_vertices  # noqa: E402
from lyapunov.equation import decrease_matrix, solve_lyapunov  # noqa: E402
from lyapunov.plants import affine_box_plant, constant_plant  # noqa: E402
from lyapunov.runtime import evaluate, verdict  # noqa: E402


class Skip(Exception):
    """This draw was refused, which is an allowed outcome."""


def congruence_tolerance(*charts: np.ndarray) -> float:
    """How much relative error a congruence is allowed to lose.

    ``P' = T^-T P T^-1`` has condition number about ``cond(T)**2``, so the
    achievable relative accuracy is ``eps * cond(T)**2`` and a fixed
    threshold is simply wrong. A first run flagged a composition at
    ``cond = 1.2e6`` for a relative difference of 1.0e-5, against an
    expected loss of 3.3e-4 -- the arithmetic was thirty times better than
    the bound, and the threshold was the defect.
    """
    worst = max(float(np.linalg.cond(T)) for T in charts)
    return max(1e-9, 64.0 * float(np.finfo(float).eps) * worst**2)


def spd(rng: np.random.Generator, dim: int) -> np.ndarray:
    root = rng.normal(size=(dim, dim))
    return root @ root.T + dim * np.eye(dim)


def stable(rng: np.random.Generator, dim: int, time: str) -> np.ndarray:
    A = rng.normal(size=(dim, dim))
    eigs = np.linalg.eigvals(A)
    if time == "continuous":
        shift = float(np.max(np.real(eigs))) + rng.uniform(0.1, 2.0)
        return A - shift * np.eye(dim)
    radius = float(np.max(np.abs(eigs)))
    return A * (rng.uniform(0.1, 0.95) / max(radius, 1e-12))


def invertible(rng: np.random.Generator, dim: int) -> np.ndarray:
    scale = 10.0 ** rng.uniform(-4, 4)
    T = rng.normal(size=(dim, dim)) * scale
    if np.linalg.matrix_rank(T) < dim:
        raise Skip
    return T


def prop_chart_invariance(rng: np.random.Generator) -> None:
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    plant = constant_plant(stable(rng, dim, time), name="A", time=time)
    cert = quadratic(spd(rng, dim), name="P")
    try:
        chart = LinearChart(name="T", T=invertible(rng, dim))
        moved_plant = push_plant(plant, chart)
        moved_cert = push_certificate(cert, chart)
    except ValueError as exc:
        raise Skip from exc
    x = rng.normal(size=dim)
    here = evaluate(plant, cert, x)
    there = evaluate(moved_plant, moved_cert, chart.T @ x)
    allowed = congruence_tolerance(chart.T)
    # The decrease is x^T (A^T P + P A) x, a difference of comparable terms,
    # so its VALUE can sit arbitrarily close to zero while the form itself is
    # O(1). Dividing by the value would then report a huge relative error for
    # ordinary rounding. Measure against the natural magnitude of the form,
    # ||M|| ||x||^2, which is what the arithmetic actually works with. V needs
    # no such treatment: P is positive definite, so x^T P x does not cancel.
    natural = float(np.max(np.abs(here.decrease_matrix))) * float(x @ x)
    # V is read off one pushed object, P'. The decrease is built from TWO,
    # the similarity A' and the congruence P', each already carrying
    # eps*cond(T)^2, so its bound has to be the looser one. The factor is
    # headroom on the same cond^2 law, not a blanket pass: raising it does
    # not make the property hold at a worse conditioning, only at the same
    # conditioning with a realistic constant.
    for name, a, b, floor, room in (
        ("V", here.value, there.value, 0.0, 1.0),
        ("decrease", here.decrease, there.decrease, natural, 16.0),
    ):
        scale = max(abs(a), abs(b), floor, 1e-300)
        relative = abs(a - b) / scale
        if relative > allowed * room:
            raise AssertionError(
                f"{name} moved by {relative:.2e}, allowed {allowed * room:.2e} "
                f"at cond(T)={float(np.linalg.cond(chart.T)):.2e}"
            )


def prop_chart_conclusion(rng: np.random.Generator) -> None:
    """An accepted chart may cost resolution. It may not invert the conclusion.

    The general property, stated at the strength it actually holds. A
    congruence preserves inertia exactly in real arithmetic, so the SIGN of
    the decrease cannot change -- but ``P' = T^-T P T^-1`` has condition about
    ``cond(T)**2``, so how well float64 can RESOLVE that sign does change.
    Degrading a certificate to NUMERICAL_INCONCLUSIVE at high conditioning is
    the instrument being honest about what it can still see, and the sweep
    found that boundary at cond(T) ~ 2e5 on the first run.

    What must never happen is an inversion: a certificate becoming a
    violation, or a violation becoming a certificate. Below a conditioning
    where ``eps * cond(T)**2`` is comfortably small, the code must be
    preserved exactly.
    """
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    magnitude = float(10.0 ** rng.uniform(-8, 8))
    plant = constant_plant(stable(rng, dim, time), name="A", time=time)
    cert = quadratic(spd(rng, dim) * magnitude, name="P")
    try:
        chart = LinearChart(name="T", T=invertible(rng, dim))
        moved_plant = push_plant(plant, chart)
        moved_cert = push_certificate(cert, chart)
    except ValueError as exc:
        raise Skip from exc
    x = rng.normal(size=dim)
    here = verdict(plant, cert, x)
    there = verdict(moved_plant, moved_cert, chart.T @ x)
    condition = float(np.linalg.cond(chart.T))
    certifying = {"CERTIFIED_WITH_MARGIN", "MARGIN_LOW"}

    if here.code in certifying and there.code == "NOT_CERTIFIED":
        raise AssertionError(
            f"cond(T)={condition:.2e} turned a certificate into a violation: "
            f"{here.code} -> {there.code}"
        )
    if here.code == "NOT_CERTIFIED" and there.code in certifying:
        raise AssertionError(
            f"cond(T)={condition:.2e} manufactured a certificate from a "
            f"violation: {here.code} -> {there.code}"
        )
    # Nothing stronger is claimed, and two attempts at a stronger clause
    # were both refuted by this sweep. Preservation cannot be predicted from
    # cond(T): a congruence SPREADS the spectrum of M, and what decides
    # resolvability afterwards is max|M'| against the smallest surviving
    # eigenvalue, not the chart's condition number. The witness found here
    # was a discrete draw at cond(T) = 3.1e3 where a certificate with 1.3e13
    # headroom became NUMERICAL_INCONCLUSIVE: the push took max|A| up 1.9e3
    # and max|P| up 2.1e6, so the discrete a^2 p term lifted the floor by
    # 5e12, while max eig(M) moved only from -2.2e5 to -8.0e4. The
    # instrument refusing there is correct, and no threshold on cond(T)
    # separates that case from one that survives.


def prop_state_scale_free(rng: np.random.Generator) -> None:
    """Scaling x by any finite power of two must not change the verdict code.

    The property the homogeneous scaling exists to guarantee. Powers of two
    keep the rescaling exact, so any change is the instrument's.
    """
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    A = stable(rng, dim, time) if rng.random() < 0.7 else rng.normal(size=(dim, dim))
    plant = constant_plant(A, name="A", time=time)
    cert = quadratic(spd(rng, dim), name="P")
    x = rng.normal(size=dim)
    base = verdict(plant, cert, x)
    factor = float(np.ldexp(1.0, int(rng.integers(-1000, 1001))))
    scaled = verdict(plant, cert, x * factor)
    if base.code != scaled.code:
        raise AssertionError(
            f"scaling x by 2**{int(np.log2(factor))} changed the conclusion: "
            f"{base.code} -> {scaled.code}"
        )
    if base.sample.scaled_decrease and scaled.sample.scaled_decrease:
        if np.sign(base.sample.scaled_decrease) != np.sign(scaled.sample.scaled_decrease):
            raise AssertionError("the sign of the scalar decrease moved with the scale")


def prop_chart_composition(rng: np.random.Generator) -> None:
    dim = int(rng.integers(2, 4))
    cert = quadratic(spd(rng, dim), name="P")
    try:
        T1 = invertible(rng, dim)
        T2 = invertible(rng, dim)
        step = push_certificate(push_certificate(cert, LinearChart("T1", T1)), LinearChart("T2", T2))
        direct = push_certificate(cert, LinearChart("T2T1", T2 @ T1))
    except ValueError as exc:
        raise Skip from exc
    x = rng.normal(size=dim)
    moved = (T2 @ T1) @ x
    a, b = float(moved @ step.P @ moved), float(moved @ direct.P @ moved)
    scale = max(abs(a), abs(b), 1e-300)
    relative = abs(a - b) / scale
    allowed = congruence_tolerance(T1, T2, T2 @ T1)
    if relative > allowed:
        raise AssertionError(
            f"T2 after T1 differs from T2 T1 by {relative:.2e}, allowed "
            f"{allowed:.2e} at cond(T2 T1)={float(np.linalg.cond(T2 @ T1)):.2e}"
        )


def prop_solve_round_trip(rng: np.random.Generator) -> None:
    dim = int(rng.integers(1, 6))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    A = stable(rng, dim, time)
    Q = spd(rng, dim)
    try:
        cert = solve_lyapunov(A, Q, time=time)
    except ValueError as exc:
        raise Skip from exc
    if float(np.min(np.linalg.eigvalsh(cert.P))) <= 0.0:
        raise AssertionError("solve returned a P that is not positive definite")
    residual = decrease_matrix(A, cert.P, time=time) + Q
    scale = max(float(np.max(np.abs(Q))), float(np.max(np.abs(cert.P))) * float(np.max(np.abs(A))))
    if float(np.max(np.abs(residual))) / max(scale, 1e-300) > 1e-6:
        raise AssertionError("a solve that was accepted does not satisfy its own equation")


def prop_verdict_agreement(rng: np.random.Generator) -> None:
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    A = stable(rng, dim, time) if rng.random() < 0.7 else rng.normal(size=(dim, dim))
    plant = constant_plant(A, name="A", time=time)
    cert = quadratic(spd(rng, dim), name="P")
    ones = np.ones(dim)
    certified = verdict(plant, cert, ones).inequality_certified
    passed = check_decrease(plant, cert).passed
    if certified != passed:
        sample = evaluate(plant, cert, ones)
        raise AssertionError(
            f"verdict certified={certified} but check_decrease passed={passed} "
            f"(max eig(M)={sample.max_decrease:.3e})"
        )


def prop_vertex_sufficiency(rng: np.random.Generator) -> None:
    dim = 2
    time = "continuous" if rng.random() < 0.5 else "discrete"
    A0, A1 = rng.normal(size=(dim, dim)), rng.normal(size=(dim, dim))
    lo, hi = 0.0, float(rng.uniform(0.5, 2.0))
    plant = affine_box_plant(A0, [A1], [lo], [hi], name="A(theta)", time=time)
    cert = quadratic(spd(rng, dim), name="P")
    corners = check_vertices(plant, cert, include_rates=False)
    if corners.extra["sufficient_for_box"] != 1.0:
        raise Skip
    worst = corners.extra["worst"]
    for theta in rng.uniform(lo, hi, 24):
        inside = evaluate(plant, cert, np.ones(dim), theta=[float(theta)]).max_decrease
        if inside > worst + 1e-9 * max(1.0, abs(worst)):
            raise AssertionError(
                f"interior theta={theta:.6f} exceeds the corner bound: "
                f"{inside:.6e} > {worst:.6e}, yet sufficient_for_box is 1"
            )


def prop_spectrum_consistency(rng: np.random.Generator) -> None:
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    plant = constant_plant(stable(rng, dim, time), name="A", time=time)
    cert = quadratic(spd(rng, dim), name="P")
    if not check_decrease(plant, cert).passed:
        raise Skip
    eigs = np.linalg.eigvals(plant.A)
    if time == "continuous":
        if float(np.max(np.real(eigs))) >= 0.0:
            raise AssertionError("certified in continuous time but not Hurwitz")
    elif float(np.max(np.abs(eigs))) >= 1.0:
        raise AssertionError("certified in discrete time but not a contraction")


def prop_refusal_stability(rng: np.random.Generator) -> None:
    """Certification must not depend on the units the state is written in."""
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    plant = constant_plant(stable(rng, dim, time), name="A", time=time)
    cert = quadratic(spd(rng, dim), name="P")
    x = rng.normal(size=dim)
    base = verdict(plant, cert, x)
    scaled = verdict(plant, cert, x * float(10.0 ** rng.uniform(-6, 6)))
    if base.inequality_certified != scaled.inequality_certified:
        raise AssertionError(
            f"rescaling x changed the verdict: {base.code} -> {scaled.code}"
        )


def prop_status_scale_free(rng: np.random.Generator) -> None:
    """The runtime status must not depend on the units A and P are in.

    This is the property the old sign-only logic failed. Certifying on the
    sign of ``max eig(M)`` alone made the status a function of the number's
    sign and nothing else, so an eigenvalue of -2e-14 read the same as one
    of -2. Scaling by powers of two keeps the rescaling exact in binary
    floating point, so the decrease matrix is exactly ``s * t`` times the
    original and any change in the status is the instrument's, not the
    arithmetic's.
    """
    dim = int(rng.integers(2, 5))
    time = "continuous" if rng.random() < 0.5 else "discrete"
    A = stable(rng, dim, time) if rng.random() < 0.7 else rng.normal(size=(dim, dim))
    P = spd(rng, dim)
    x = rng.normal(size=dim)
    s = float(2.0 ** int(rng.integers(-20, 21)))
    t = float(2.0 ** int(rng.integers(-20, 21)))
    base = verdict(constant_plant(A, name="A", time=time), quadratic(P, name="P"), x)
    if time == "discrete":
        # A^T P A - P scales as t only when A is left alone: scaling A
        # changes the problem rather than its units.
        s = 1.0
    scaled = verdict(
        constant_plant(A * s, name="A", time=time),
        quadratic(P * t, name="P"),
        x,
    )
    if base.code != scaled.code:
        raise AssertionError(
            f"scaling A by {s:g} and P by {t:g} changed the status: "
            f"{base.code} -> {scaled.code} (ratio {base.margin_ratio:.4g} -> "
            f"{scaled.margin_ratio:.4g})"
        )


def prop_box_is_exact(rng: np.random.Generator) -> None:
    """Box membership must agree with the exact rational comparison.

    ``theta_min <= theta <= theta_max`` has an exact answer for float
    bounds and a float theta, so this property has a real oracle rather
    than a second floating-point opinion. The absolute ``1e-15`` the box
    used to carry fails it wherever the bounds are far from unity: at 1e-9
    it admitted values a part in a million outside, at 1e5 it never fired.
    """
    magnitude = float(10.0 ** rng.uniform(-12, 12))
    lo = float(rng.normal()) * magnitude
    hi = lo + abs(float(rng.normal())) * magnitude
    plant = affine_box_plant(
        np.diag([-1.0, -1.0]), [np.diag([0.1, 0.0])], [lo], [hi],
        rate_min=[lo], rate_max=[hi], name="box",
    )
    span = hi - lo
    probes = [lo, hi,
              float(np.nextafter(lo, -np.inf)), float(np.nextafter(hi, np.inf)),
              float(np.nextafter(lo, np.inf)), float(np.nextafter(hi, -np.inf)),
              lo + 0.5 * span, lo - span, hi + span,
              lo + 1e-15, hi + 1e-15, lo - 1e-15, hi - 1e-15]
    for theta in probes:
        if not np.isfinite(theta):
            continue
        exact = Fraction(lo) <= Fraction(theta) <= Fraction(hi)
        for predicate, name in ((plant.theta_in_box, "theta"), (plant.rate_in_box, "rate")):
            if predicate([theta]) != exact:
                raise AssertionError(
                    f"{name}_in_box({theta!r}) on [{lo!r}, {hi!r}] said "
                    f"{predicate([theta])}, exact arithmetic says {exact}"
                )


PROPERTIES = (
    ("chart-invariance", prop_chart_invariance),
    ("chart-composition", prop_chart_composition),
    ("solve-round-trip", prop_solve_round_trip),
    ("verdict-agreement", prop_verdict_agreement),
    ("vertex-sufficiency", prop_vertex_sufficiency),
    ("spectrum-consistency", prop_spectrum_consistency),
    ("refusal-stability", prop_refusal_stability),
    ("status-scale-free", prop_status_scale_free),
    ("box-is-exact", prop_box_is_exact),
    ("chart-conclusion", prop_chart_conclusion),
    ("state-scale-free", prop_state_scale_free),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20260918)
    parser.add_argument("--show", type=int, default=3)
    args = parser.parse_args()

    print(f"{args.draws} draws per property, seed {args.seed}\n")
    failures_total = 0
    for name, check in PROPERTIES:
        rng = np.random.default_rng(args.seed)
        held = skipped = 0
        failures: list[str] = []
        for _ in range(args.draws):
            try:
                check(rng)
                held += 1
            except Skip:
                skipped += 1
            except AssertionError as exc:
                failures.append(str(exc))
        vacuous = held < max(1, args.draws // 20)
        mark = "FAIL" if failures or vacuous else "ok  "
        print(
            f"  {mark} {name:<21} held {held:>6}  refused {skipped:>6}  "
            f"broken {len(failures):>5}"
        )
        if vacuous:
            # A property that is almost always refused reports "ok" while
            # checking nearly nothing. That is the failure mode a sweep is
            # most likely to hide, so it is a failure here rather than a note.
            print(
                f"       only {held} of {args.draws} draws reached this property; "
                "it is passing vacuously"
            )
            failures_total += 1
        for message in failures[: args.show]:
            print(f"       {message}")
        failures_total += len(failures)

    print()
    if failures_total:
        print(f"{failures_total} violations")
        return 1
    print("every property held on every draw it reached")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
