# HANDOFF

Consumer: Computational-Instrumentation-Workbench, which pins this
repository by commit and source digest and drives it from its terminal.
Public siblings: Fluid-State-Reconstruction-Testbed,
Construction-State-Estimator-for-BIM,
Jacobian-Sensitivity-Propagation-Testbed,
Geodesic-Flow-and-Jacobi-Field-Testbed.
This repository is the certificate slice. It does not import those
packages and does not absorb their domains, and that is unchanged by being
consumed: CIW depends on this repository, never the reverse.

## Read this first: PLSR is now a consumed instrument

As of `19ea696` this repository is no longer only a library. It is the first
external experimental terminal instrument in the Computational Instrumentation
Workbench, and CIW **pins this exact commit and checks the installed runtime's
source against a manifest digest**. The complete CIW path is: import a declared
model, evaluate an explicit sample, inspect the saved evidence, replay it.

That changes the governing constraint on everything below.

### Develop here in isolation; adoption is the consumer's decision

This repository is developed on its own, and that is deliberate. CIW's adapter
pins a commit and checks the installed runtime's source against a manifest, so
a push here does not oblige CIW to do anything -- it keeps running the commit
it pinned until it chooses to adopt a newer one. There is no need to batch
changes and no reason to hold a good one back.

What the pin does mean:

1. A consumer is running a snapshot. A bug fixed here is not fixed for them
   until they re-pin, so say so when a fix matters to them.
2. Adoption is a CIW-side action: re-pin the commit, re-run their own 10 CI
   jobs. Nothing in this repository can or should trigger it.
3. The one thing that is not free is a **boundary vocabulary**. Those five
   versions below are the contract a re-pin is checked against. Adding a code
   is a new version; changing what an existing code MEANS stays forbidden
   outright, because a consumer on an older pin would read new data with old
   semantics and never find out.

### The boundaries CIW depends on

| Boundary | Version | Owner |
| --- | --- | --- |
| Model declaration | `model-artifact-v1` | here |
| Numerical policy | `float64-decrease-v1` | here |
| Runtime status vocabulary | `runtime-status-v1` | here |
| Claim codes | `claim-codes-v1` | here |
| Companion record | `companion-record-v1` | here |
| CIW adapter | `ciw-plsr-adapter-v1` | CIW |
| CIW operation | `plsr.verdict.v1` | CIW |
| Explicit sample | `plsr-sample-v1` | CIW |
| Saved CIW run | `ciw-plsr-run-v1` | CIW |
| Record kind | `ciw-plsr-evaluation` | CIW |

The first five are this repository's contract. Changing what any code in them
MEANS is still forbidden outright; adding is a new version.

CIW does not infer matrices, synthesize `P`, change margins, or repair a
mismatched digest. It routes a declaration through `load_model_artifact` and
reports what comes back. Keep it that way: work that would make CIW compute
part of the answer is the wrong work.

### What is still unfinished, and is not a gap in this repository

Physical validation, verified proof receipts, real-time deployment and shared
viewport integration. The maturity block still reads
`physical_validation: not_started` and `deployment_authorization: prohibited`,
and both must stay that way until a shadow-mode experiment exists.
`docs/SHADOW-MODE-PILOT.md` records that experiment before the fact so it
cannot be redefined after seeing results.

### Verified baseline at `19ea696`

528 Python tests on 3.12 and 3.13, 91/91 mutations, 11 metamorphic properties,
99.30% branch coverage, 16 Rust tests, twins agreeing on 3000 differential
cases. Gates to re-run before any push:

```
uv run --python 3.12 --dev pytest -q
uv run --python 3.13 --dev pytest -q
uv run --python 3.13 --dev python tools/mutation_check.py
uv run --python 3.13 python tools/property_sweep.py --draws 4000
uv run --python 3.13 python tools/resolution_sensitivity.py --draws 600
uv run --python 3.13 python tools/differential_twins.py --cases 4000
uv run --python 3.13 --dev python -m coverage run -m pytest -q && \
  uv run --python 3.13 --dev python -m coverage report
cd guests/discrete-morphisms-v1 && cargo test --locked && cargo run --locked
```

Then rebuild and run the freeze test, which must need no edit:

```
uv build --python 3.13
uv venv --python 3.13 .consumer-venv
uv pip install --python .consumer-venv dist/*.whl
uv run --no-project --python .consumer-venv python consumer/shadow_monitor.py
uv run --no-project --python .consumer-venv python consumer/model_artifact_monitor.py
```

An escaped mutation is an unpinned law: write the test, do not delete the
mutation. Never hand-edit a file in `results/`; regenerate it from its runner.

### Two loose ends this session could not close

- **`v0.1.0-rc1` is not published.** The tag exists locally only. This
  environment's git relay returns HTTP 403 on `refs/tags/*` while branch
  pushes on the identical path succeed, and no API tool here can create a tag.
  CIW currently pins a commit SHA, so nothing is blocked, but there is no
  immutable version name to cite.
- **`refs/heads/probe-branch` is stale on the remote.** I pushed it to
  establish that branch refs succeed where tag refs 403, and ref deletion is
  refused by the same relay. It points at `595f0c0` and should be deleted:
  `git push origin --delete probe-branch`.

### One posture change worth knowing

`jsonschema>=4.23,<5` is now a hard runtime dependency, imported at
`lyapunov/__init__` time through `model_artifact`. The package was NumPy-only
before. It is declared and bounded, and the tools under `tools/` remain
dependency-free, but "NumPy only" is no longer true of the library and should
not be repeated in review.

## Delivered

- `model-artifact-v1`: packaged JSON Schema, strict JSON/dictionary/file
  loaders, immutable runtime inputs, explicit authoring/sealing, synthetic
  continuous-affine and discrete-linear examples, and an independent
  artifact consumer. The declaration binds state order/units, matrices,
  boxes, timing, margin provenance, estimator identity/configuration, and
  model-data/construction-report digests. Loading delegates numerical work
  to the existing plant/certificate/verdict API. The artifact's bound
  margin and level apply automatically. Discrete affine P is refused because
  the runtime does not evaluate P at the next parameter.
  See `docs/MODEL-ARTIFACT-v1.md`. This is a v0.1 candidate addition;
  it does not settle the release/API-freeze decisions below, change maturity,
  validate a physical system or bind an SP1 verifier. The existing
  `consumer/shadow_monitor.py` remains unchanged.
- `lyapunov` package: declared linear / affine plants, quadratic /
  affine certificates, continuous and discrete Lyapunov solves,
  runtime evaluation of V and the decrease form, vertex checks,
  chart push of P by solves.
- A is accepted as a matrix through `plant_from_jacobian`. Callables
  and models are refused.
- No local condition-number cap. Singular T is refused by a failed
  solve. No nearest-PSD repair of P.
- Discrete guest satellite: four exact i64 statements -- `V-push-v1`,
  `discrete-decrease-v1` and `jacobi-step-v1` under `i64-unimodular-v1`,
  and `developable-defect-v1` under `i64-sampled-defect-v1`. There is no
  suite-level contract; each statement carries its own.
  `developable-star-v1` under `i64-coplanar-star-v1` is a helper, not a
  suite member. A result outside `i64` is refused on both the Python and
  the Rust side rather than returned as a bignum or wrapped. Public
  commit is `statement_id`, `held`, `statement_digest` only. Host
  callback attached; SP1 prover not bound. Status `NOT_CHECKED`.
- Runtime status vocabulary `runtime-status-v1` (`lyapunov.statuses`).
  `verdict()` returns a code, not a bare boolean, so a monitor keys on an
  enumerated outcome rather than on an exception message. A numerical
  resolution floor sits under the decrease: `max eig(M)` is read off a
  matrix float64 arithmetic built, and below the error of that
  construction its sign is rounding, so the answer is
  `NUMERICAL_INCONCLUSIVE`. `MIN_DECREASE_MARGIN` stays frozen at `0.0`;
  the floor is the arithmetic's, and a caller's `required_margin` may only
  tighten. `MODEL_MISMATCH`, `STALE_STATE`, `INVALID_SENSOR_DATA`,
  `CERTIFICATE_EXPIRED` and `RUNTIME_FAULT` are refused by name: each
  needs a sensor or a clock, and this package has neither.
  See `docs/RUNTIME-STATUS-v1.md`.
- Reference plants: Hurwitz pair, unstable pair (solve must refuse),
  discrete contraction, two-vertex affine coupling LPV.
- Cross-reference runner against JSPT published matrices
  (`examples/cross_reference.py`). Refusals are recorded outcomes.

## Companion record

`docs/COMPANION-RECORD-v1.md` is the attachment surface for a sibling
repository: bind `record_digest`, import nothing. The digest covers the
content and skips `generated_at`, `cargo_prove_available` and
`guest_manifest`, because those describe the run or the host and a
consumer's bind must not break when they change.

`reference_plants.door_closer_lpv` is a building-adjacent plant declared by
hand -- an inertia, a spring, an adjustable damping valve on a declared box
-- so a consumer has something honestly plant-shaped to bind. It is not
formed from an IFC entity, a mesh, or a Jacobian of anything, and a
certificate on it says something about that matrix.

## Development status

In development. `results/cross_reference.json` records
`confirmed_out_of_development: false`. Do not treat a green pytest
  or a written results file as a release.

Current instrument state: 360 Python tests, 16 Rust tests, 86/86
mutations caught, 9 metamorphic properties clean, 99.20% branch coverage,
the resolution bound priced against exact rational arithmetic, and an
independent consumer (`consumer/shadow_monitor.py`) running against the
built wheel.

Maturity is reported on four axes in every companion record rather than as
one boolean, because `confirmed_out_of_development: false` reads as though
greener tests are the only thing missing:

    kernel_api               changing
    numerical_validation     passed
    physical_validation      not_started
    deployment_authorization prohibited

`deployment_authorization` is a prohibition, not a report:
`as_companion_record` refuses any record that sets it otherwise.

## Defects found and fixed after review

Recorded because four of them are the same class -- a constant with units
applied to a quantity whose units the package does not know -- and that
class is the one worth recognising on sight.

- **The parameter box widened itself by an absolute `1e-15`**, on both
  `theta` and `theta_dot`. At bounds near 1e5 that slack is 1e-20 relative
  and never fires, so a value one ULP over a declared maximum is refused;
  at bounds near 1e-9 it is 1e-6 relative, so a `theta` a part in a million
  outside the declared domain is admitted. The box is now the exact closed
  interval `theta_min <= theta <= theta_max`. A host that needs room for
  measurement uncertainty declares a guard band that narrows the usable
  box. This is the same defect as certifying on the sign of `max eig(M)`.
- **`MARGIN_LOW` leaked the separation it was meant to keep.** It sat
  inside the certifying set while also being what a failed `required_margin`
  produced, so declaring a margin changed the code and left `certified`
  true: the declared margin tightened nothing a caller would branch on.
  There is no `certified` boolean now. `inequality_certified` is the
  mathematics, `meets_required_margin` the caller's policy, and
  `operationally_acceptable` the one quiet status. `OUTSIDE_LEVEL_SET` is
  the row that proves the split earns its keep: the inequality held, the
  margin cleared, and the sample is still not acceptable.
- **`MARGIN_LOW_MULTIPLE = 16.0` decided a public status with no
  mathematical content.** Removed. `margin_ratio` is reported and the
  consumer interprets it; `MARGIN_LOW` fires only against a declared margin.
- **The resolution bound's formation term was `O(n)` where the derivation
  gives `O(n^2)`**, hidden under a flat `DECREASE_RESOLUTION_FACTOR = 8.0`.
  The two cross at `n = 16`, and `verdict` has no dimension cap, so beyond
  that the floor sat below the worst case it claimed to bound. The bound is
  now derived operation by operation with `gamma_k = k*u/(1-k*u)`, the
  generosity that remains sits in the eigensolver polynomial `p(n) = n^2`
  where the uncertainty actually is, and the factor ships at 1.0.
- **An overflowing `x` escaped the violation check.** At `||x|| ~ 1e160`
  both `V` and `x^T M x` reach infinity, and the scalar failure test
  compares against `resolution * (x^T x)`, which is infinite too. A
  decreasing direction read as `CERTIFIED_WITH_MARGIN` with `V = inf`; a
  genuinely violating one read as `DECREASE_NOT_DEFINITE`. Overflow in
  forming `M` separately raised `ValueError: matrix must be finite` out of
  `verdict` -- an uncaught exception in a monitor loop. Both are now
  `NUMERICAL_OVERFLOW`, told apart from a caller's non-finite input by a
  named `lyapunov.linalg.NumericalOverflow`.
- **`level=nan` silently disabled the level gate**, because
  `sample.value > nan` is false for every sample. The easiest
  kwarg-that-changes-the-law to reach by accident from an unparsed
  configuration field. A level must now be real and finite; `None` is how a
  caller says there is none.
- **`cargo run --locked` stopped resolving a binary** when
  `src/bin/differential.rs` was added, breaking the `guest` CI step and the
  command this file tells a human to type. CI last ran on `main` before
  that commit, so nothing went red. Fixed with `default-run`, and
  `test_the_guest_manifest_names_a_default_binary` now reads the manifest.

## Second review pass: the same defect class, three more times

The signature defect -- a constant with units applied to a quantity whose
scale the package cannot see -- turned up in four more places. Every one is
reproduced in `tests/test_relative_tolerances.py`.

- **`SYMMETRY_ATOL = 1e-12` refused correct certificates and accepted wrong
  ones.** A lightly damped `w = 1e3` axis, the most ordinary servo there is,
  solves to `max|P| = 2.5e5`; expressing that P in another basis leaves a
  skew of 0.26 ULP, and every front door refused it -- `quadratic`,
  `affine_quadratic`, `decrease_matrix`, `solve_lyapunov`'s `Q`, and
  `P_rate`. The workaround it forces on a caller is `0.5*(P + P.T)`, which
  trains exactly the repair habit "refuse, never repair" exists to prevent.
  At `max|P| ~ 1e-12` the same constant accepted a matrix 30% asymmetric and
  silently symmetrised it. Now `SYMMETRY_RELATIVE * max|P|`, bit-for-bit
  unchanged at unit scale.
  `charts.py` had already diagnosed this mechanism exactly and treated it by
  projecting the skew out of its own pushforward. With the tolerance
  relative that projection is dead code, and it has been removed: it could
  only have hidden a skew that was not roundoff.
- **`check_equation_residual` published a false PASS.** With `atol = 1e-8`,
  at `|Q| = 1e-10` it emitted `[PASS] EQUATION_RESIDUAL` for a `P` three
  times wrong, residual 2.0x `|Q|`. A PASS with a claim code is the worst
  failure mode this package has. No shipped pin carried one -- the runners
  use `Q = I` -- so it was latent, not manifest.
- **`check_chart_invariance` went vacuous at small scale**: at
  `|P| ~ 1e-12` the `atol = 1e-10` floor was fifty times `V`.
- **`solve_lyapunov`'s `q_scale = max(1.0, max|Q|)`** floored the gate's
  tolerance at `1e4` times `|Q|` for a small `Q`.

Both checks lost their additive `atol` entirely. An additive absolute term
can only ever LOOSEN a relative law, so it cannot be a tightening knob;
`rtol` is the only dial and it tightens.

## The API defects the review named

- **`MARGIN_LOW` mapped through `Verdict.status` to `"certified"`**, so a
  consumer could read `operationally_acceptable=False` and
  `status="certified"` on one verdict. The coarse alias is gone, along with
  `STATUS_BUCKET`. The enumerated code and the three fields are the whole
  contract.
- **A large state is scaled, not refused.** Classification is homogeneous,
  so evaluation happens at `x / s` with `s` a power of two -- exact
  division, same sample. This separates "the conclusion is resolvable but
  the reported number exceeds float64" (a real verdict, with
  `value_out_of_range` set) from "the conclusion is unresolved"
  (`NUMERICAL_OVERFLOW`). A peak near the largest finite double was a trap:
  `2**frexp(peak)[1]` overflows, and an infinite scale divided the state to
  exactly zero, classifying the origin while reporting on the sample. The
  scale is `2**(e-1)`.
- **The resolution study now declares its population and environment** and
  states only what it supports. `p(n) = n**2` is a conservative model of the
  LAPACK eigensolver backward error, not a theorem: "no false certification
  in this population, at these dimensions, in this environment" is
  defensible; "factor 1.0 is universally sufficient" is not claimed.

## Third review pass

- **The symmetry contract is `SYMMETRY_FLOOR + SYMMETRY_RELATIVE * ||P||`.**
  A purely relative test has no guard as `||P||` approaches zero. The floor
  is the smallest positive normal double -- the bottom of the representable
  range, not a quantity with units. The window it opens is narrow and
  recorded: a 30% asymmetry is only admitted once `0.3 * ||P||` falls under
  the floor, around `7e-308`, where no usable certificate lives. The public
  justification is the backward-error argument, not an observed ratio.
- **The scaled representation is exponent-first.** `state_scale_exponent` is
  the authoritative field, and `value_mantissa_exponent()` /
  `decrease_mantissa_exponent()` give the physical magnitude exactly for
  every state, because `s**2` is never formed. The reconstructed `value` and
  `decrease` remain a convenience that may be infinity or zero, flagged by
  `value_out_of_range`.
- **`0.5 * (A + A.T)` became `0.5 * A + 0.5 * A.T`.** The old form overflowed
  for a matrix near the largest double and handed infinities downstream to be
  caught there; halving is exact, so the new form cannot overflow. Every
  generated pin is bit-identical.
- **The chart-conclusion law is stated at the strength it holds.** Two
  stronger versions were refuted by the property sweep, the second by a
  certificate with 1.3e13 headroom under a cond 3.1e3 chart. A congruence
  spreads the spectrum of `M`: that draw took `max|A|` up 1.9e3 and `max|P|`
  up 2.1e6, lifting the discrete floor by 5e12 while `max eig(M)` moved only
  from -2.2e5 to -8.0e4. Refusing there is correct, and no threshold on
  `cond(T)` separates it from a case that survives. The law is therefore: an
  accepted chart may cost resolvability, and may never invert the
  conclusion. A fixture witnesses it; the sweep covers scale and
  conditioning.
- **The pilot binds the estimator.** `F R F^T` is necessary and not
  sufficient: a causal filter adds memory, delay and a new effective state,
  so a filtered estimate does not satisfy the plant recursion even when the
  physical state does. The pilot names the three admissible fixes, requires
  held-out contiguous trajectory blocks rather than shuffled samples, and
  requires the model artifact to bind the estimator's identity and version.

## Not done, and why

- **No physical validation.** Nothing here has been connected to a plant.
  The next milestone is a shadow-mode benchtop servo -- identify `A(theta)`
  from one dataset, freeze the model and certificate, validate on held-out
  trajectories, run the runtime without control authority, and compare the
  predicted `x^T M x` against measured changes in `V`. Not numerical
  differentiation of noisy `V` without a declared filtering and uncertainty
  procedure. The host composes `STALE_STATE` and `MODEL_MISMATCH` from what
  that produces.
- **No ISS / disturbance term.** `xdot = A(theta) x + E w` belongs after
  that experiment, because the measured model residual is what says which
  disturbance model is needed. Implementing it first would be respectable
  mathematics and empirically ungrounded.
- **No two-tier evaluator.** The floor still refuses about half the real
  decreases that land at the boundary. The general remedy is a stronger
  arithmetic backend for borderline cases, not a special case for any
  particular matrix.

## Open decisions, blocking a v0.1 tag

Two, both the owner's to make. Neither is a code change.

Settled: the refuse and status vocabularies ship **in** v0.1.
`claim-codes-v1`, `companion-record-v1` and `runtime-status-v1` are all
surface a consumer pins, and adding them after the first tag would be an
avoidable breaking change.

Still open, and the reason `kernel_api` reads `changing`:

1. Is the `Verdict` surface settled? It moved twice this cycle -- once to
   add the status codes, once to split `certified` into three fields. It
   should sit unchanged through at least one consumer before it is called
   frozen.
2. Does `confirmed_out_of_development` flip? Not yet. The four maturity
   axes are the better question, and `physical_validation: not_started` is
   the one that has not moved. Before the flip: the boxes are scale-correct
   (done), `certified` versus `required_margin` is settled (done), the
   factor policy is documented and measured (done), the branch is
   fast-forwarded to `main`, and every generated artifact is regenerated
   from `main`.

## Not delivered

- SOS / polynomial V, SDP synthesis of P, CLF-to-u, hybrid certificates,
  bound SP1 verifier / receipt, CUDA, JSPT import, PLC/SCADA, BIM kernels.

## Known gap, deliberately not closed here

The SP1 guest at `guests/discrete-morphisms-v1/sp1-program` commits
`(kind, held, a, b)` and never commits `statement_digest`, so a receipt
carries no binding to the statement it came from: `attach` compares a
digest the host wrote into the receipt JSON, not one the proof covers.
Closing this means changing the guest's committed public values to
`statement_id`, `held`, `statement_digest` and re-deriving the verifying
key, which needs `cargo prove`. Until that toolchain exists the honest
position is the one the code already takes: `proof_status` stays
`NOT_CHECKED`, and nothing in this repository may set
`verified_by_bound_host` from that program. Do not wire a new statement
kind before then.

## Run

```
uv run --python 3.13 python examples/quickstart.py
uv run --python 3.13 python examples/cross_reference.py
uv run --python 3.13 python examples/discrete_guest.py
uv run --python 3.13 python examples/host_callback.py
uv run --python 3.13 python examples/write_figures.py
uv run --python 3.13 --dev pytest -q
```

The Rust twin needs no `cargo-prove`, and CI runs it in a dedicated
`i64 guest twin` job. The SP1 packages under `sp1-program/` and
`sp1-host/` remain out of CI:

```
cd guests/discrete-morphisms-v1 && cargo test && cargo run
```

The mutation gate proves the law tests are load bearing. It never writes
inside the repository:

```
uv run --python 3.13 --dev python tools/mutation_check.py
```

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). An escaped mutation is an
unpinned law: write the test, do not delete the mutation.
