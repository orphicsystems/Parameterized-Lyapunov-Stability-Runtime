# Kernel and drift ledger

PLSR owns certificate structure. JSPT owns A2-A5 as local maps.
Domain repos wrap types; they do not fork either law.

## Ownership

| Object | Owner | Notes |
| --- | --- | --- |
| `A = J_f(x*)` | JSPT | Passed in as an array through `plant_from_jacobian`. |
| Chart cap `k2(T) <= 1e12` | JSPT | Not copied here. |
| `V = x^T P(theta) x` | PLSR | Quadratic first release. |
| Decrease form | PLSR | Continuous `A^T P + P A + Pdot`, discrete `A^T P A - P`. |
| Lyapunov solve | PLSR | Symmetric-subspace dense solve. |
| Site / IFC / tank id | domain repos | Not shared. |

If a function needs a Jacobian of a nonlinear `f`, it does not go here.
If a function only needs a chart condition cap, it stays in JSPT.

## Frozen names

`LinearPlant`, `AffinePlant`, `QuadraticCertificate`, `AffineCertificate`,
`solve_lyapunov`, `decrease_matrix`, `evaluate`, `verdict`,
`push_certificate`, `plant_from_jacobian`

`Verdict` exposes `code`, `inequality_certified`, `meets_required_margin`,
`operationally_acceptable`, `margin`, `margin_ratio`. It does **not** expose
a coarse `status`.

The claim vocabulary is frozen the same way: the codes in
`lyapunov.claims` under `claim-codes-v1`. Adding a code is a new version.
Changing what a code means is not allowed at all. The runtime status
vocabulary in `lyapunov.statuses` is frozen under `runtime-status-v1` on
the same terms; see [RUNTIME-STATUS-v1.md](RUNTIME-STATUS-v1.md).

Add freely behind them. Do not rename to sound like JSPT or FSRT.

## Constitution

- `SYMMETRY_RELATIVE = 1e-12`, relative to `max|P|`
- `MIN_DECREASE_MARGIN = 0.0`
- `MAX_KRONECKER_DIM = 24` for the dense solve only
- `RESIDUAL_FLOOR_RELATIVE = 1e-8`
- `RESIDUAL_CAP_RELATIVE = 1e-6`
- `RESIDUAL_BACKWARD_FACTOR = 64.0`
- `DECREASE_RESOLUTION_FACTOR = 1.0`
- solve, do not invert
- no clip / nearest-PSD
- no local condition-number cap

The last three are the Lyapunov solve's residual gate: the backward-error
estimate `FACTOR * eps * ||operator|| * ||P||`, clamped between
`FLOOR * ||Q||` and `CAP * ||Q||`. They decide whether a certificate is
issued, so they are recorded here rather than left inline. The cap means a
badly scaled plant is refused with "not resolvable in float64 at this
scale" even when its exact certificate is correct: the residual cannot
distinguish a correct `P` from a wrong one once the operator is that
ill-conditioned, so the instrument refuses rather than accept what it
cannot check.

`DECREASE_RESOLUTION_FACTOR` is a global multiplier on the float64
resolution of the decrease form, and it ships at `1.0`: the bound is
derived operation by operation from Higham's product bound, Weyl's
inequality and the LAPACK backward error, so there is no generic headroom
left for a multiplier to cover. It was `8.0` over a weaker bound whose
formation term was `O(n)` where the derivation gives `O(n^2)` -- a flat
factor standing in for an order in the dimension, crossing the true worst
case at `n = 16`. `tools/resolution_sensitivity.py` measures every value
against exact rational arithmetic; the pin is
`results/resolution_sensitivity.md`.

Below the resolution the sign of `max eig(M)` is not information and the
verdict is `NUMERICAL_INCONCLUSIVE`. It is not a policy margin --
`MIN_DECREASE_MARGIN` stays `0.0` -- in the same way that the rank test in
`charts.py` is the float64 meaning of singular rather than a
condition-number cap.

There is no `MARGIN_LOW_MULTIPLE`. A number with no mathematical content
must not decide a public status; `Verdict.margin_ratio` reports the margin
in multiples of the resolution and the consumer interprets it.

## Ledger

| law | module | consumers |
| --- | --- | --- |
| `A` is an input | `plants.py` | examples, later FSRT observer |
| `A^T P + P A + Pdot < 0` | `equation.py`, `runtime.py` | checks, examples |
| a decrease under the float64 floor is refused | `equation.py`, `runtime.py`, `checks.py` | monitor hosts |
| statuses are `runtime-status-v1`, host statuses are not ours | `statuses.py` | monitor hosts |
| the declared parameter box is exact, closed, unwidened | `plants.py` | monitor hosts |
| no absolute tolerance on a quantity with units | `linalg.py`, `checks.py`, `equation.py` | monitor hosts |
| a large state is scaled, not refused | `runtime.py` | monitor hosts |
| arithmetic that leaves float64 is a refusal, not an exception | `linalg.py`, `equation.py`, `runtime.py` | monitor hosts |
| `V'(Tx)=V(x)` | `charts.py` | tests |
| spectrum is diagnostic | `checks.py` | quickstart |

## What this repo is not

JSPT does not live here. A fluid tank report does not live here.
An IFC verdict does not live here. PLSR takes matrices and a certificate.
