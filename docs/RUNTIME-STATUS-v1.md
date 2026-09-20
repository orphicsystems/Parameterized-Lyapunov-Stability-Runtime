# Runtime status v1

What one evaluation is allowed to say, as a code a monitor can key on.

`verdict()` returns a `Verdict` whose `code` is one of the nine below. There
is no coarse `status` alias beside it. The one that existed mapped
`MARGIN_LOW` to `"certified"`, so a single verdict could report
`inequality_certified=true`, `meets_required_margin=false`,
`operationally_acceptable=false` and `status="certified"` at the same time. A
one-word summary that disagrees with the three fields next to it is worse
than no summary.

## The vocabulary

| code | what it means |
| --- | --- |
| `CERTIFIED_WITH_MARGIN` | the decrease form is negative definite here, resolvably, and by more than any margin the caller declared |
| `MARGIN_LOW` | negative definite and resolvable, but short of the margin the caller declared |
| `NOT_CERTIFIED` | `x^T M x` is positive beyond its own resolution: `V` does not decrease at this sample |
| `DECREASE_NOT_DEFINITE` | the form is resolvably not negative definite, yet this sample decreases. The third outcome |
| `NUMERICAL_INCONCLUSIVE` | `|max eig(M)|` is at or below the resolution of forming `M`. The sign is rounding |
| `NUMERICAL_OVERFLOW` | the arithmetic left float64 although every input was finite. No sample is produced |
| `OUTSIDE_PARAMETER_BOX` | `theta` or `theta_dot` is outside the declared box. No sample is produced |
| `OUTSIDE_LEVEL_SET` | `V(x)` exceeds the declared level. Says nothing about the decrease |
| `CERTIFICATE_NOT_POSITIVE` | `P` is not positive definite here, so there is no certificate to evaluate |

## Three questions, three fields

There is no single `certified` boolean, because there were three different
questions hiding inside one. The draft that answered them all with one
field returned `True` for a sample that had failed the caller's own
declared margin: declaring a margin changed the code and left the boolean
alone, so `required_margin` did not tighten anything a caller was likely to
branch on.

| field | question | owner |
| --- | --- | --- |
| `inequality_certified` | did `x^T M x < 0` hold here, resolvably? | mathematics; this package |
| `meets_required_margin` | did the margin clear the declared allowance, resolvably? | the caller declares the number; this package compares |
| `operationally_acceptable` | is this the one status a monitor may treat as quiet? | offered for a host; an authorization by nobody |

The whole table, and the two rows that make the separation matter:

| code | `inequality_certified` | `meets_required_margin` | `operationally_acceptable` |
| --- | --- | --- | --- |
| `CERTIFIED_WITH_MARGIN` | true | true | true |
| `MARGIN_LOW` | true | **false** | false |
| `OUTSIDE_LEVEL_SET` | **true** | **true** | false |
| `NOT_CERTIFIED` | false | false | false |
| `DECREASE_NOT_DEFINITE` | false | false | false |
| `NUMERICAL_INCONCLUSIVE` | false | false | false |
| `NUMERICAL_OVERFLOW` | false | false | false |
| `OUTSIDE_PARAMETER_BOX` | false | false | false |
| `CERTIFICATE_NOT_POSITIVE` | false | false | false |

`OUTSIDE_LEVEL_SET` is why `inequality_certified` is read off the
arithmetic rather than off the code. The classifier stops at the level
before it asks about the decrease, so a code-derived answer would report
`false` there — which reads as "the inequality failed" when the truth is
that nobody asked. `operationally_acceptable` is deliberately not the
conjunction of the other two, because that row satisfies both and is still
not acceptable: the caller asked a further question and the answer was no.

`meets_required_margin` compares against `max(required_margin, resolution)`
rather than `required_margin` alone. With the default allowance of zero, a
bare comparison would report a decrease of `2e-17` on a floor of `4e-15` as
meeting the requirement, and a field that says a requirement was met on a
number whose sign is rounding is a trap however careful the conjunction
downstream is.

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

## The bound, derived rather than estimated

`lyapunov.equation.decrease_resolution` returns the size below which the
sign stops being information. Write `u = eps/2` for the unit roundoff and
`gamma_k = k*u / (1 - k*u)`.

**Forming the matrix.** For a product with inner dimension `n`,
`|fl(AB) - AB| <= gamma_n |A||B|` elementwise (Higham, *Accuracy and
Stability of Numerical Algorithms*, 2nd ed., Thm 3.5), and
`(|A||B|)_ij <= n * max|A| * max|B|`. Continuous time forms two such
products and adds them; discrete time chains two, which squares both the `n`
and the `max|A|`. The additions, the subtraction of `P` and the symmetrising
`0.5*(F + F^T)` are three further roundings on quantities already bounded,
so `gamma_{n+3}` absorbs them; the halving is exact. The parameter rate is
added rather than multiplied, so it contributes only its own rounding.

```text
continuous:  |E|_max <= 2 * gamma_{n+3} * n   * a   * p + u * max|Pdot|
discrete:    |E|_max <= 2 * gamma_{n+3} * n^2 * a^2 * p + u * p
```

**Reaching the eigenvalue.** By Weyl a symmetric perturbation moves an
eigenvalue by at most `||E||_2`, and `||E||_2 <= n * max|E|`. The symmetric
eigensolver then contributes `||E_alg||_2 <= p(n) * u * ||M||_2`, where
LAPACK guarantees only that `p(n)` is "a modestly growing function of n".

```text
resolution = DECREASE_RESOLUTION_FACTOR * ( n * |E|_max + n^3 * u * max|M| )
```

`p(n)` is the one quantity here with no closed form, so it is the one place
the bound is deliberately generous: `p(n) = n^2`, with
`||M||_2 <= n * max|M|`.

The scalar `x^T M x` uses the same number scaled by `x^T x`: for symmetric
`E`, `|x^T E x| <= ||E||_2 ||x||^2`, and the resolution already bounds
`||E||_2`. No second constant.

## The factor, and what it costs

`DECREASE_RESOLUTION_FACTOR` ships at **1.0**. There is no generic headroom,
because after the derivation above there is nothing left for a generic
multiplier to cover.

It was `8.0` over a weaker bound whose formation term was `O(n)` where the
derivation gives `O(n^2)`. A flat multiplier standing in for an order in the
dimension crosses the true worst case at `n = 16` and sits below it
thereafter, and `verdict` has no dimension cap — so the headroom was not
conservatism, it was an error in the exponent wearing conservatism's coat.
It also multiplied the *formation* term, which is fully derived and
dominant, in order to cover uncertainty in the *eigensolver* term, which at
`n = 2` is about one part in `1e15` of the total.

`tools/resolution_sensitivity.py` measures what each value costs. Ground
truth is exact: for float `A` and `P`, every entry of `A^T P + P A` is a
finite sum of products of binary fractions, so `M` has an exact rational
value, and rational `LDL^T` decides its definiteness with no tolerance
anywhere. 2000 draws per population, `n` in {2, 3, 4, 6, 8, 12, 16, 24} --
up to `MAX_KRONECKER_DIM`, the largest plant the solve accepts, because
the bound is `O(n^3)` and the high end is where it is stressed:

| population | factor | false certification | over-refusal of real decreases |
| --- | --- | --- | --- |
| boundary | 1 | 0 | 57.0% |
| boundary | 2 | 0 | 65.8% |
| boundary | 4 | 0 | 74.3% |
| boundary | 8 | 0 | 83.2% |
| boundary | 16 | 0 | 93.4% |
| ordinary | any | 0 | 0.0% |

"boundary" is drawn so `|max eig(M)|` lands within a few multiples of the
floor, which is where the factor decides anything; its refusal rate is
conditional on being at the boundary and is not the rate a monitor sees.
"ordinary" is random stable plants with a solved certificate, and there the
tightest decrease that certified was about `4e10` times the floor — real
plants are nowhere near it.

No factor, `1.0` included, ever certified a decrease that exact `LDL^T`
denies. Raising it from 1 to 8 refuses 28 percentage points more decreases
that are real and prevents nothing measurable. The pin is
[../results/resolution_sensitivity.md](../results/resolution_sensitivity.md).

This is over-conservatism at the boundary either way, and the general
remedy is a two-tier evaluator: float64 first, a stronger arithmetic backend
for borderline cases. That does not exist here, so the frequency is
measured and published instead of argued about.

## The floor is not a margin

`MIN_DECREASE_MARGIN` stays frozen at `0.0`. The resolution floor is not a
safety allowance and does not say how much decrease is enough; it is the
float64 meaning of "distinguishable from zero at this scale", the same kind
of statement as the rank test in `charts.py` being the float64 meaning of
singular rather than a condition-number cap.

A caller that wants a physical allowance passes `required_margin` to
`verdict()`. It may only tighten: negative, non-finite, boolean and
non-numeric values are refused rather than clipped.

There is deliberately **no global "low margin" multiple**. An earlier draft
had `MARGIN_LOW_MULTIPLE = 16.0` decide when a resolvable decrease was
reported as `MARGIN_LOW`, which made a public status turn on a number with
no mathematical content: changing 16 to 10 would have moved the status
without moving any conclusion. `margin_ratio` reports the margin in
multiples of the resolution and the consumer decides what it means.
`MARGIN_LOW` now fires only against a margin the caller actually declared.

## The parameter box is exact

`theta_min <= theta <= theta_max`, closed at both ends, with no slack. A
parameter box is a model contract, not a numerically derived equality, so
there is nothing to derive a tolerance from.

Both box predicates used to widen the declared domain by an absolute
`1e-15`. That is the same scale-dependence defect as certifying on the sign
of `max eig(M)` — a constant with units, applied to a quantity whose units
the package does not know:

| declared box | `1e-15` as a fraction of the bound | effect |
| --- | --- | --- |
| `[0, 1e5]` (Pascals) | 1e-20 | never fires; a value one ULP over is refused |
| `[0, 1]` | 1e-15 | roughly one ULP |
| `[0, 1e-9]` (nano-units) | 1e-6 | admits `theta` a part in a million outside the declared domain |

A host that needs room for measurement uncertainty declares a guard band
that **narrows** the usable box. This package never widens one on the host's
behalf. `theta_dot` follows the identical policy.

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

## Refusing rather than raising

`verdict()` is meant to be called in a loop. Two conditions that used to
escape it as exceptions are statuses instead.

`NUMERICAL_OVERFLOW` covers the arithmetic leaving float64 although every
declared input was finite — forming `M`, or evaluating `V` and `x^T M x`.
At `||x|| ~ 1e160` both scalars reach infinity, and the draft that did not
check returned `CERTIFIED_WITH_MARGIN` for one and `DECREASE_NOT_DEFINITE`
for a genuinely violating direction, because the scalar failure test
compares against `resolution * (x^T x)` and that is infinite too. The
distinction between "the caller handed in a non-finite matrix" and "the
arithmetic ran out" is carried by `lyapunov.linalg.NumericalOverflow`, a
named exception, so the runtime never has to catch a `ValueError` broadly
or match on a message. `evaluate()` still raises: it is the lower-level
call and its caller has asked for the numbers themselves.

A `level` that is not a real finite number is refused. `level=nan` made
`sample.value > level` false for every sample, so the level gate silently
vanished — the easiest kwarg-that-changes-the-law to reach by accident from
an unparsed configuration field. `level=None` is how a caller says there is
no level.

## A large state is not a refusal

Quadratic classification is homogeneous: `V(cx) = c^2 V(x)` and
`(cx)^T M (cx) = c^2 x^T M x`, so for `c > 0` every SIGN is invariant. The
evaluation therefore happens at `x / s`, with `s` the largest power of two
not exceeding `max|x|` -- a power of two so the division is exact, so the
scaled state is the same sample rather than a nearby one.

That separates two things an earlier draft confused:

- **the conclusion is resolvable, the reported number is not.** At
  `||x|| ~ 1e160` the unscaled `V` and `x^T M x` both reach infinity. The
  conclusion is still exact, so the verdict is a real one and
  `CertificateSample.value_out_of_range` records that the printed number did
  not fit. It is set for underflow too: at `||x|| ~ 1e-200` the reported `V`
  is `0.0` while the scaled value says it is not zero.
- **the conclusion itself is unresolved.** `NUMERICAL_OVERFLOW`, and only
  when forming `M` or the scaled scalars leaves float64.

### The scaled representation a consumer should carry

`CertificateSample` reports the evaluation in the form it was computed in,
not only as a reconstructed physical number:

| field | meaning |
| --- | --- |
| `state_scale_exponent` | the authoritative field: the state was divided by `2 ** state_scale_exponent` |
| `state_scale` | that power of two, for convenience |
| `scaled_value` | `V` at the scaled state. Always finite |
| `scaled_decrease` | `x^T M x` at the scaled state. Always finite, and signed |
| `max_decrease` | `max eig(M)`, a property of the form and not of `x` |
| `min_P` | `min eig(P)`, which decides `CERTIFICATE_NOT_POSITIVE` |
| `resolution` | the float64 floor on `max_decrease` at this `A` and `P` |
| `value`, `decrease` | the reconstructed physical numbers, which may be infinity or zero |
| `value_out_of_range` | true when those two did not fit, in either direction |

`value_mantissa_exponent()` and `decrease_mantissa_exponent()` return
`(mantissa, exponent)` with the quantity equal to `mantissa * 2**exponent`.
They are exact for every state, including the ones where the reconstructed
field gave up, because `s**2` is never formed -- the exponent is shifted by
`2 * state_scale_exponent` instead. A consumer that needs the physical
magnitude should use those rather than the float fields.

A peak near the largest finite double is the trap: `2**frexp(peak)[1]` is the smallest
power of two at or above the peak, and it OVERFLOWS there. An infinite scale
divides the state to exactly zero, so the evaluator would classify the
origin while reporting on the sample. The scale is `2**(e-1)`, which is
always representable and leaves the scaled state in `[1, 2)`.

The level comparison goes through the scaling rather than around it:
`V > level` iff `scaled_value > level / s**2`, with the two degenerate cases
decided explicitly rather than left to a NaN comparison that silently
answers "no" -- `s**2` infinite makes the threshold zero, and `s**2`
underflowed to zero means `V` is below any positive level.

## No absolute tolerance on a quantity with units

The signature defect of this package, found and fixed in five places now:
a constant with units applied to a quantity whose scale the package cannot
see. The decrease (certifying on the sign of `max eig(M)`), the declared
parameter box (`1e-15` of slack), and then:

| was | symptom at large scale | symptom at small scale |
| --- | --- | --- |
| `SYMMETRY_ATOL = 1e-12` | a lightly damped `w = 1e3` axis solves to `max|P| = 2.5e5`; across a basis change its skew is 0.26 ULP and every front door refused it | at `max|P| ~ 1e-12` a matrix 30% asymmetric was accepted and silently symmetrised |
| `check_equation_residual` `atol = 1e-8` | -- | at `|Q| = 1e-10` it published `[PASS] EQUATION_RESIDUAL` for a `P` three times wrong, residual 2.0x `|Q|` |
| `check_chart_invariance` `atol = 1e-10` | -- | at `|P| ~ 1e-12` the floor was fifty times `V`, so the check passed a real break |
| `solve_lyapunov` `q_scale = max(1.0, max|Q|)` | -- | at `|Q| = 1e-12` the gate's tolerance was `1e4` times `|Q|` |

`SYMMETRY_RELATIVE = 1e-12` is now relative to `max|P|`, which is bit-for-bit
the old behaviour at unit scale and correct elsewhere. The two checks lost
their additive `atol` entirely: an additive absolute term can only ever
LOOSEN a relative law, so it cannot be a tightening knob. `rtol` is the only
dial and it tightens.

`charts.py` had already diagnosed this exact mechanism -- "grows with the
UNIT SCALE of T and not with its conditioning" -- and treated it by
projecting the skew out of its own pushforward. Correct for a congruence the
package computed itself, and it left the root cause standing for every
declared `P`. With the tolerance relative, that projection sits four
thousand times inside the bound and has been removed; it could only have
hidden a skew that was not roundoff.

## Versioning

`RUNTIME_STATUS_VERSION = "runtime-status-v1"`. Adding a code is a new
version. Changing what a code means is not allowed at all. Consumers pin the
version and read the code together with the three boolean fields; there is
nothing else in the contract.
