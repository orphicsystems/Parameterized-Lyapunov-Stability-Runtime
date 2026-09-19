"""The declared parameter box is an exact closed interval.

The box used to be widened by an absolute ``1e-15`` on every side. That is
the same defect class as certifying on the sign of ``max eig(M)``: a
constant with units, applied to a quantity whose units the package does not
know. Measured before the fix, on a box declared as ``[0, hi]``:

    hi = 1e5   (Pascals)      slack 1e-20 relative -- never fires
    hi = 1     (unit box)     slack 1e-15 relative
    hi = 1e-9  (nano-units)   slack 1e-6  relative -- admits theta a part
                              in a million outside the declared domain

A parameter box is a model contract, not a numerically derived equality, so
there is nothing to derive a tolerance from. A host that needs room for
measurement uncertainty declares a guard band that narrows the usable box.
"""

from __future__ import annotations

from fractions import Fraction

import numpy as np
import pytest

from lyapunov.certificates import quadratic
from lyapunov.plants import affine_box_plant
from lyapunov.runtime import verdict
from lyapunov.statuses import OUTSIDE_PARAMETER_BOX

I2 = quadratic(np.eye(2), name="P=I")


def boxed(lo: float, hi: float, *, rate_lo: float = -1.0, rate_hi: float = 1.0):
    """A two-state affine plant on the declared box ``[lo, hi]``."""
    return affine_box_plant(
        np.diag([-1.0, -1.0]),
        [np.diag([0.0, 0.0])],
        [lo],
        [hi],
        rate_min=[rate_lo],
        rate_max=[rate_hi],
        name=f"box[{lo},{hi}]",
    )


# --- the interval is closed, and closed exactly --------------------------


@pytest.mark.parametrize(
    "lo,hi",
    [
        (0.0, 1.0),           # unit box
        (0.0, 1e5),           # Pascals
        (0.0, 1e-1),          # MPa, the same physical box in other units
        (0.0, 1e-9),          # nano-units
        (1e8, 1e8 + 1.0),     # translated far from the origin
        (-1.0, 1.0),          # straddling zero
        (2.5, 2.5),           # a declared point
    ],
)
def test_the_endpoints_are_inside_and_one_ulp_past_them_is_outside(lo, hi):
    plant = boxed(lo, hi)
    assert plant.theta_in_box([lo]), "the declared minimum must be inside"
    assert plant.theta_in_box([hi]), "the declared maximum must be inside"
    below = float(np.nextafter(lo, -np.inf))
    above = float(np.nextafter(hi, np.inf))
    assert not plant.theta_in_box([below]), f"{below!r} is below the declared minimum"
    assert not plant.theta_in_box([above]), f"{above!r} is above the declared maximum"


@pytest.mark.parametrize("lo,hi", [(0.0, 1.0), (0.0, 1e-9), (1e8, 1e8 + 1.0)])
def test_the_rate_box_follows_the_identical_policy(lo, hi):
    plant = boxed(0.0, 1.0, rate_lo=lo, rate_hi=hi)
    assert plant.rate_in_box([lo])
    assert plant.rate_in_box([hi])
    assert not plant.rate_in_box([float(np.nextafter(lo, -np.inf))])
    assert not plant.rate_in_box([float(np.nextafter(hi, np.inf))])


def test_no_absolute_slack_survives_at_any_scale():
    # The old 1e-15 was invisible at 1e5 and enormous at 1e-9. Neither
    # scale may admit anything past the declared maximum now.
    for hi in (1e-12, 1e-9, 1e-3, 1.0, 1e3, 1e5, 1e12):
        plant = boxed(0.0, hi)
        assert plant.theta_in_box([hi])
        assert not plant.theta_in_box([float(np.nextafter(hi, np.inf))])
        # the old slack, in absolute terms, must now be outside wherever it
        # is representable as a distinct number
        slacked = hi + 1e-15
        if slacked != hi:
            assert not plant.theta_in_box([slacked]), f"1e-15 past {hi} is still admitted"


# --- metamorphic: reparameterizing the box cannot change membership ------


DYADIC_SCALES = [2.0**k for k in (-30, -10, -1, 0, 1, 10, 30)]


def _maps_exactly(scale: float, theta: float, shift: float) -> bool:
    """Is ``scale * theta + shift`` computed without rounding?

    A power-of-two scale makes the product exact, but the addition still
    rounds: at ``s = t = 1024`` the probe one ULP past 3.0 maps to exactly
    4096.0, half an ULP below the true image, and lands back on the
    boundary. The metamorphic claim only holds where the map is exact, so
    that is checked rather than assumed.
    """
    return Fraction(scale) * Fraction(theta) + Fraction(shift) == Fraction(
        scale * theta + shift
    )


@pytest.mark.parametrize("scale", DYADIC_SCALES)
@pytest.mark.parametrize("shift", [0.0, 1.0, -0.5, 1024.0])
def test_an_exact_affine_reparameterization_preserves_membership(scale, shift):
    """theta -> s*theta + t, wherever that map is exact in float64.

    This is the statement the old absolute slack broke: it made membership
    depend on where the box happened to sit on the number line, so the same
    physical parameter was inside its box in one unit system and outside it
    in another.
    """
    lo, hi = -1.0, 3.0
    base = boxed(lo, hi)
    box_lo, box_hi = scale * lo + shift, scale * hi + shift
    if box_hi < box_lo:
        box_lo, box_hi = box_hi, box_lo
    if not (_maps_exactly(scale, lo, shift) and _maps_exactly(scale, hi, shift)):
        pytest.skip("the box endpoints themselves do not map exactly")
    moved = boxed(box_lo, box_hi)
    probes = [lo, hi, 0.0, 1.0, 2.9999,
              float(np.nextafter(lo, -np.inf)), float(np.nextafter(hi, np.inf)),
              lo - 1.0, hi + 1.0]
    checked = 0
    for theta in probes:
        if not _maps_exactly(scale, theta, shift):
            continue
        checked += 1
        assert base.theta_in_box([theta]) == moved.theta_in_box([scale * theta + shift]), (
            f"theta={theta!r} under s={scale!r}, t={shift!r} changed membership"
        )
    assert checked >= 5, f"only {checked} probes mapped exactly; the test is vacuous"


@pytest.mark.parametrize(
    "unit_a,unit_b,name",
    [(1.0, 1e-6, "Pa -> MPa"), (1.0, 1e9, "m -> nm"), (1.0, 1e-3, "mm -> m")],
)
def test_a_decimal_unit_change_preserves_membership_away_from_the_boundary(
    unit_a, unit_b, name
):
    """A real unit change is not exact in binary, so the endpoints may move
    by an ULP. Everything that is inside by more than a relative ULP must
    stay inside, and everything outside by more than that must stay out.
    """
    lo, hi = 0.0, 4.0
    a = boxed(lo * unit_a, hi * unit_a)
    b = boxed(lo * unit_b, hi * unit_b)
    margin = 1e-12  # far larger than a relative ULP, far smaller than the box
    for frac in (0.0 + margin, 0.25, 0.5, 1.0 - margin):
        theta = lo + frac * (hi - lo)
        assert a.theta_in_box([theta * unit_a]) is True, name
        assert b.theta_in_box([theta * unit_b]) is True, name
    for theta in (lo - (hi - lo) * margin, hi + (hi - lo) * margin):
        assert a.theta_in_box([theta * unit_a]) is False, name
        assert b.theta_in_box([theta * unit_b]) is False, name


# --- and the runtime reports it as a status, at every scale --------------


@pytest.mark.parametrize("hi", [1e-9, 1.0, 1e5])
def test_one_ulp_outside_the_box_is_a_status_at_every_scale(hi):
    plant = boxed(0.0, hi)
    inside = verdict(plant, I2, [1.0, 0.0], theta=[hi], theta_dot=[0.0])
    assert inside.code != OUTSIDE_PARAMETER_BOX
    outside = verdict(
        plant, I2, [1.0, 0.0], theta=[float(np.nextafter(hi, np.inf))], theta_dot=[0.0]
    )
    assert outside.code == OUTSIDE_PARAMETER_BOX
    assert outside.sample is None


def test_a_declared_guard_band_narrows_the_box_rather_than_widening_it():
    # The documented way to buy room: declare the narrower box. The package
    # never widens one on the host's behalf.
    wide = boxed(0.0, 1.0)
    guarded = boxed(0.05, 0.95)
    assert wide.theta_in_box([0.0]) and not guarded.theta_in_box([0.0])
    assert wide.theta_in_box([1.0]) and not guarded.theta_in_box([1.0])
    assert guarded.theta_in_box([0.5])
