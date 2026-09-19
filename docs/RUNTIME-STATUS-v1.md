# Runtime status v1

What one evaluation is allowed to say, as a code a monitor can key on.

`verdict()` returns a `Verdict` whose `code` is one of the seven below.
`status` is the coarse bucket the earlier call sites read, derived from the
code so the two cannot drift apart. A monitor reads `code`.

## The vocabulary

| code | bucket | what it means |
| --- | --- | --- |
| `CERTIFIED_WITH_MARGIN` | certified | the decrease form is negative definite here, resolvably, and by more than any margin the caller declared |
| `MARGIN_LOW` | certified | negative definite and resolvable, but within `MARGIN_LOW_MULTIPLE` of the float64 resolution, or short of the declared margin |
| `NOT_CERTIFIED` | violated | `x^T M x` is positive beyond its own resolution: `V` does not decrease at this sample |
| `DECREASE_NOT_DEFINITE` | inconclusive | the form is resolvably not negative definite, yet this sample decreases. The third outcome |
| `NUMERICAL_INCONCLUSIVE` | inconclusive | `|max eig(M)|` is at or below the resolution of forming `M`. The sign is rounding |
| `OUTSIDE_PARAMETER_BOX` | outside-box | `theta` or `theta_dot` is outside the declared box. No sample is produced |
| `OUTSIDE_LEVEL_SET` | outside-level | `V(x)` exceeds the declared level. Says nothing about the decrease |
| `CERTIFICATE_NOT_POSITIVE` | violated | `P` is not positive definite here, so there is no certificate to evaluate |

`certified` is true for `CERTIFIED_WITH_MARGIN` and `MARGIN_LOW`, and for
nothing else. Both mean the inequality held; what `MARGIN_LOW` withholds is
room, not the inequality.

## Why there is a floor at all

`max eig(M)` is a number read off a matrix that floating-point arithmetic
built. Reading only its sign asks the arithmetic a question it cannot answer
once the eigenvalue is smaller than the error in forming `M`. Before this
version the runtime did exactly that. With
`A = [[-1e-14, 1], [-1, -1e-14]] * s` and `P = I`:

| `s` | `max eig(M)` | `eps ||A|| ||P|| n` | ratio | verdict |
| --- | --- | --- | --- | --- |
| 1e0 | -2.000e-14 | 4.441e-16 | 45.036 | certified |
| 1e3 | -2.000e-11 | 4.441e-13 | 45.036 | certified |
| 1e6 | -2.000e-08 | 4.441e-10 | 45.036 | certified |

The same ratio at every scale is the symptom. The logic had no notion of
resolution, only of sign, so it gave the same answer whatever the arithmetic
could actually see.

`lyapunov.equation.decrease_resolution` returns the size below which the
sign stops being information. Three standard terms, no tuning:

- forming the products. Each entry of `A^T P` is a sum of `n` products, so
  it carries at most `n * eps * max|A| * max|P|` (Higham, *Accuracy and
  Stability of Numerical Algorithms*, 3.5). Continuous time adds two such
  products and the rate term; discrete time chains two, which squares the
  `n` and the `max|A|`.
- Weyl's inequality: a perturbation `E` moves an eigenvalue by at most
  `||E||_2`, bounded by `n * max|E|`.
- the symmetric eigensolver's own backward error, of order `eps * ||M||_2`.

`DECREASE_RESOLUTION_FACTOR = 8.0` multiplies the sum. It is headroom on a
bound that is already worst case, not a policy dial.

The scalar `x^T M x` uses the same number scaled by `x^T x`: for symmetric
`E`, `|x^T E x| <= ||E||_2 ||x||^2`, and the resolution already bounds
`||E||_2`. No second constant.

## The floor is not a margin

`MIN_DECREASE_MARGIN` stays frozen at `0.0`. The resolution floor is not a
safety allowance and does not say how much decrease is enough; it is the
float64 meaning of "distinguishable from zero at this scale", the same kind
of statement as the rank test in `charts.py` being the float64 meaning of
singular rather than a condition-number cap.

A caller that wants a physical allowance passes `required_margin` to
`verdict()`. It may only tighten: negative, non-finite, boolean and
non-numeric values are refused rather than clipped, so a kwarg cannot turn
a refusal into a pass. A sample that clears the resolution but not the
declared margin is `MARGIN_LOW`, never `CERTIFIED_WITH_MARGIN`.

## What this package must never emit

An operational monitor needs statuses this package is in no position to
produce, because it receives numbers and never sees a sensor, a clock, or a
plant. `lyapunov.statuses.require_status` refuses each of them by name, so
the boundary is testable and not merely written down.

| host-owned status | why it is out of reach here |
| --- | --- |
| `MODEL_MISMATCH` | needs a measured trajectory to compare against `A`; `A` arrives as numbers and the plant is never observed |
| `STALE_STATE` | needs a clock and an arrival time; neither is an input |
| `INVALID_SENSOR_DATA` | needs a sensor; `x` arrives already reduced to a vector of floats |
| `CERTIFICATE_EXPIRED` | needs a clock and an issuance policy, both of which live with the host that issued the certificate |
| `RUNTIME_FAULT` | is a property of the process running the monitor, not of the evaluation it asked for |

A monitor composes these around a verdict. It does not ask this package to
invent them, and a verdict that carried one would be a claim about a world
this package cannot see.

## Versioning

`RUNTIME_STATUS_VERSION = "runtime-status-v1"`. Adding a code is a new
version. Changing what a code means is not allowed at all. Consumers pin the
version and read the code; `status` is convenience, not contract.
