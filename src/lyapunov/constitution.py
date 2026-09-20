"""Frozen numeric law for certificates.

These are not user parameters. The caller supplies A, P, the parameter
schedule, and a state. They do not set a condition-number cap. Chart
conditioning belongs to JSPT; this package refuses a singular T by
failing a solve.
"""

# Relative, not absolute. P carries the units of whatever V is measured in, so
# a fixed skew threshold means different things at different scales. At
# max|P| ~ 1e5 it is 1e-17 relative and refuses a P that is symmetric to a
# quarter of an ULP -- a lightly damped w = 1e3 servo solves to max|P| = 2.5e5,
# and handing that P across a basis change produced a skew of 0.26 ULP that
# every front door refused. At max|P| ~ 1e-12 the same constant is 1 relative,
# so a matrix 30% asymmetric was accepted and silently symmetrised.
# charts.py had already diagnosed this ("grows with the UNIT SCALE of T and not
# with its conditioning") and patched its own call site; this fixes the units.
# The value is unchanged at max|P| = 1, so unit-scale behaviour is bit-for-bit
# what it was, and it now transports to every other scale.
# Version of the existing float64 decrease/resolution and symmetry policy.
# A change to its mathematical meaning requires a new artifact policy version.
NUMERICAL_POLICY_VERSION = "float64-decrease-v1"

SYMMETRY_RELATIVE = 1e-12

# The absolute term of the same contract:
#
#     ||P - P^T||_max <= SYMMETRY_FLOOR + SYMMETRY_RELATIVE * ||P||_max
#
# A purely relative test has no guard where ||P|| approaches zero: the
# tolerance underflows with it and the condition becomes exact symmetry, which
# is unreasonably strict for a matrix that has only a handful of bits left.
# The floor is the smallest positive normal double, so it is the bottom of the
# representable range rather than a quantity with units -- small enough that
# it cannot rehabilitate the defect the relative term fixed (at
# ||P|| ~ 1e-12 a matrix 30% asymmetric is still refused), and large enough
# that the degenerate end is defined.
SYMMETRY_FLOOR = 2.2250738585072014e-308
MIN_DECREASE_MARGIN = 0.0
MAX_KRONECKER_DIM = 24

# The Lyapunov solve's residual gate. These decide whether a certificate is
# issued, so they belong here and in docs/KERNEL.md, not inline in the solve.
# The tolerance is the backward-error estimate
# ``RESIDUAL_BACKWARD_FACTOR * eps * ||operator|| * ||P||`` clamped between
# ``RESIDUAL_FLOOR_RELATIVE * ||Q||`` and ``RESIDUAL_CAP_RELATIVE * ||Q||``.
# The floor keeps well-scaled problems exactly as strict as they were. The
# cap keeps the forward error meaningful: the equation is A^T P + P A = -Q,
# so once the residual approaches ||Q|| the identity is not recovered at all.
RESIDUAL_FLOOR_RELATIVE = 1e-8
RESIDUAL_CAP_RELATIVE = 1e-6
RESIDUAL_BACKWARD_FACTOR = 64.0

# The float64 resolution of the decrease form. ``max eig(M)`` is read off a
# matrix that floating-point arithmetic built, so it carries the rounding
# error of that construction. Below that error the SIGN of the eigenvalue
# is not information, and logic that reads only the sign certifies noise:
# A = [[-1e-14, 1], [-1, -1e-14]] * s with P = I was certified at s = 1e0,
# 1e3 and 1e6 alike, with |max eig(M)| a constant 45 times the noise of
# forming M -- the same 45 at every scale, because nothing in the logic
# knew what scale it was working at.
#
# The floor is NOT a policy margin and does not say how much decrease is
# enough. It is the float64 meaning of "distinguishable from zero at this
# scale", in the same sense that the rank test in charts.py is the float64
# meaning of singular rather than a condition-number cap.
# MIN_DECREASE_MARGIN stays 0.0: a caller who wants a physical allowance
# declares one, and a declared allowance may only tighten.
#
# This multiplier ships at 1.0, which is the honest value: the bound in
# equation.decrease_resolution is derived operation by operation from
# Higham's product bound, Weyl's inequality and the LAPACK backward error,
# so there is nothing left for a generic multiplier to cover. It was 8.0
# over a weaker, O(n) formation term -- a flat factor standing in for an
# order in the dimension, which crossed the true worst case at n = 16 and
# sat below it thereafter. What genuinely is not derivable, the
# eigensolver's polynomial p(n), is now generous inside the bound itself.
# tools/resolution_sensitivity.py measures every choice against exact
# rational arithmetic; the pin is results/resolution_sensitivity.md.
DECREASE_RESOLUTION_FACTOR = 1.0

# There is deliberately no global "low margin" multiple here. An earlier
# draft had MARGIN_LOW_MULTIPLE = 16.0 deciding when a resolvable decrease
# was reported as MARGIN_LOW, which made a public status depend on a number
# with no mathematical content: changing 16 to 10 would have moved the
# status without moving any conclusion. ``Verdict.margin_ratio`` reports the
# margin in multiples of the resolution and consumers interpret it.
# MARGIN_LOW now fires only against a margin the caller actually declared.
