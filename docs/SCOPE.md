# Scope

The first release answers one question:

> Given a declared linear plant A (possibly affine in a parameter) and
> a quadratic certificate V, does V decrease in the Lyapunov sense at
> the declared samples, and is that claim invariant under a linear
> chart?

It does **not** claim to be a general LMI toolbox or a nonlinear
CLF synthesizer.

## In scope

- Constant and affine-parameter linear plants supplied as matrices.
- Accepting `A = J_f(x*)` from JSPT as a matrix, not computing it.
- Constant and affine quadratic certificates `V(x) = x^T P(theta) x`.
- Continuous and discrete Lyapunov equations on small dense plants.
- Runtime evaluation of V and the decrease form at `(x, theta, theta_dot)`,
  reported as a `runtime-status-v1` code with the float64 resolution of the
  decrease attached. See [RUNTIME-STATUS-v1.md](RUNTIME-STATUS-v1.md).
- Vertex checks on a declared parameter box, which is an exact closed
  interval with no tolerance added on either side.
- Chart invariance of the scalar V and the scalar decrease.

## Out of scope until implemented and tested

- Forming A by finite differences or AD.
- SOS / polynomial certificates and nonlinear V construction.
- SDP synthesis of P (cvxpy, MOSEK, and friends).
- Control-Lyapunov formulas that emit an input u.
- Hybrid switching, resets, and dwell-time certificates.
- A compiled Rust or CUDA *gate* over the float64 oracle. The `i64` twin in
  `guests/discrete-morphisms-v1` is not that: it is a satellite restating
  four discrete maps exactly in integers, it seals nothing, and
  `proof_status` stays `NOT_CHECKED`. See
  [DISCRETE-GUEST-v1.md](DISCRETE-GUEST-v1.md).
- Importing `sensitivity` and becoming a second Jacobian package.
- Operational statuses that need a sensor or a clock: `MODEL_MISMATCH`,
  `STALE_STATE`, `INVALID_SENSOR_DATA`, `CERTIFICATE_EXPIRED`,
  `RUNTIME_FAULT`. A monitor composes those around a verdict; this package
  refuses them by name.
- Disturbance-aware / ISS decrease, `xdot = A(theta) x + E w`. That is new
  certificate mathematics rather than a tolerance or a status, and it is
  not in the first release.

A common quadratic that holds at every vertex of an affine plant is a
sufficient LPV test. It is conservative. The first release reports
that test; it does not pretend to have solved the infinite-dimensional
PDLF LMI.
