"""Frozen numeric law for certificates.

These are not user parameters. The caller supplies A, P, the parameter
schedule, and a state. They do not set a condition-number cap. Chart
conditioning belongs to JSPT; this package refuses a singular T by
failing a solve.
"""

SYMMETRY_ATOL = 1e-12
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
# A = [[-1e-14, 1], [-1, -1e-14]] * s with P = I is certified at s = 1e0,
# 1e3 and 1e6 alike, with |max eig(M)| a constant 45 times the noise of
# forming M -- the same 45 at every scale, because nothing in the logic
# knows what scale it is working at.
#
# This factor is NOT a policy margin and does not say how much decrease is
# enough. It is the float64 meaning of "distinguishable from zero at this
# scale", in the same sense that the rank test in charts.py is the float64
# meaning of singular rather than a condition-number cap. MIN_DECREASE_MARGIN
# stays 0.0: a caller who wants a physical allowance declares one, and a
# declared allowance may only tighten.
#
# It multiplies a bound that is already worst case (Higham's product bound,
# then Weyl), and buys headroom for the symmetric eigensolver's own constant.
DECREASE_RESOLUTION_FACTOR = 8.0

# Where "negative, but only just" ends, in multiples of that resolution.
# Both sides of this line satisfy the certificate inequality; the line
# decides which of two runtime statuses is emitted, so it is declared here
# rather than chosen at a call site.
MARGIN_LOW_MULTIPLE = 16.0
