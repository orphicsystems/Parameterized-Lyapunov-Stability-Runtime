# Stability Check

**Evaluate declared Lyapunov certificates and inspect margins, numerical limits and explicit refusals.**

| NET micro-tool | Identity and scope |
| --- | --- |
| User-facing name | **Stability Check** |
| Proposed NET operation | `dynamics.stability` |
| Implementation repository | `Parameterized-Lyapunov-Stability-Runtime` |
| Existing provider and import | Parameterized Lyapunov Stability Runtime / PLSR; `lyapunov` |
| Current boundary | Quadratic certificates on explicit linear and affine-parameter plants |

`dynamics.stability` is the agreed NET-facing operation name, **not a newly
implemented command or a universal stable/unstable test**. Use the existing
`lyapunov` interfaces and examples below. A result applies only to its declared
model, certificate, domain, numerical policy and margin; absence of a certificate
is not proof of instability.

NET retains session composition and dispatch. This provider retains its
certificate mathematics and frozen status vocabulary. Evidence, operation
specifications, execution attempts and verification records remain distinct.
Repository URLs, package imports, contracts, licences and proof/authorization
boundaries are unchanged by this documentation update.

## Organization

**Notation Systems Inc** is a scientific computing and systems engineering company developing computational instruments, software, and interactive environments for understanding and building physical and virtual systems.

Its development direction connects measurement, state estimation and sensor fusion, scientific modelling, simulation, and execution, from materials and machines to interactive worlds.

As the parent organization, it operates through three divisions:

| Division | Focus |
| --- | --- |
| **Notations Gaming** | Games, graphics, world building, interactive environments, and gameplay simulation |
| **Notations Manufacturing** | Design, machinery integration, process development, fabrication, and production systems |
| **Notations Laboratories** | Research and experimental validation in scientific computing, measurement, physics and chemistry modelling, materials, and simulation |

**Repository role:** **Notations Laboratories**. Stability Check evaluates declared quadratic Lyapunov certificates for explicit linear and affine-parameter plants. It supplies bounded certificate and margin analysis for scientific modelling and simulation. A result applies to the declared model, certificate, domain, numerical policy, and margin; physical qualification still requires appropriate uncertainty treatment, validation, and operating envelopes.

[Notations Engineering Terminal (CIW)](https://github.com/giasonpooni/Notations-Engineering-Terminal) · [Diagram atlas](https://github.com/giasonpooni/Notations-Engineering-Terminal/blob/main/docs/DIAGRAMS.md) · [Stack map](https://github.com/giasonpooni/Notations-Engineering-Terminal/blob/main/docs/STACK.md) · [Component role and interfaces](docs/STACK_ROLE.md)

A computational runtime for evaluating quadratic Lyapunov certificates
on declared linear plants, including affine-parameter (LPV) plants, with
explicit limits on what a certificate is and is not.

Short name **PLSR**. The reusable library import is `lyapunov`.

This is not a second Jacobian package and not a GPU stack. Linearization
`A = J_f(x*)` is formed in
[Sensitivity / Jacobian and Sensitivity Propagation Testbed](https://github.com/giasonpooni/Jacobian-Sensitivity-Propagation-Testbed)
or supplied by the caller. This repository owns the certificate
structure `V`.

**In development.** Result files are development samples. They do not
confirm the runtime is out of development. See
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

The central question is:

> Given A and a quadratic V, does V decrease in the Lyapunov sense at
> the declared samples, and does that scalar claim survive a linear
> change of coordinates?

## Map

```mermaid
flowchart TD
  D["Declared A, P and sample"] --> E{"Domain and numerical evaluation"}
  E -->|"outside box or arithmetic overflow"| R["Sampleless refusal"]
  E -->|"sample available"| C{"Classify decrease and limits"}
  C -->|"resolvable decrease"| H["Inequality and margin fields"]
  C -->|"resolvable positive sample"| N["NOT_CERTIFIED"]
  C -->|"unresolved sign"| I["NUMERICAL_INCONCLUSIVE"]
  C -->|"other explicit limit"| L["Certificate, level or form status"]
```

The diagram groups the frozen codes detailed below; it is not a new status
vocabulary. Inconclusive arithmetic and sampleless refusal are distinct from a
resolvable failure to decrease. `A` is an input and spectrum is diagnostic.
Chart push uses solves. The optional i64 guest and host callback remain separate
satellites; proof is `NOT_CHECKED` until bound verification and does not authorize.
Figure: [results/discrete_guest_fixture.svg](results/discrete_guest_fixture.svg).
See [docs/FIGURES.md](docs/FIGURES.md).

## What is in the first slice

| Responsibility | What the runtime demonstrates |
| --- | --- |
| Certificate structure | `V(x, theta) = x^T P(theta) x` with constant or affine `P`. |
| Lyapunov equation | Solve `A^T P + P A + Q = 0` or `A^T P A - P + Q = 0` on small dense plants. |
| Runtime evaluation | Return `V`, the decrease form, and a `runtime-status-v1` code at a live `(x, theta, theta_dot)`. |
| Vertex checks | Test a common quadratic at every corner of a declared parameter box. |
| Chart invariance | `V'(Tx) = V(x)` after pushing `P` by solves, not inverses. |
| Sibling cross-reference | Copy published JSPT matrices; record refuse or sample. |

Spectrum is a diagnostic. A Hurwitz matrix without a P is not a
certificate. Trajectory finite differences of V are not a certificate.

## What one evaluation says

`verdict()` returns a code from a frozen vocabulary, not a bare boolean:

| code | meaning |
| --- | --- |
| `CERTIFIED_WITH_MARGIN` | negative definite here, resolvably, with room |
| `MARGIN_LOW` | negative definite, but short of the margin the caller declared |
| `NUMERICAL_OVERFLOW` | the arithmetic left float64 although every input was finite |
| `NOT_CERTIFIED` | `V` resolvably does not decrease at this sample |
| `DECREASE_NOT_DEFINITE` | the form is not negative definite, yet this sample decreases |
| `NUMERICAL_INCONCLUSIVE` | the decrease is smaller than the float64 error in computing it |
| `OUTSIDE_PARAMETER_BOX` | `theta` or `theta_dot` is outside the declared box; no sample is produced |
| `OUTSIDE_LEVEL_SET` | `V(x)` exceeds a declared level |
| `CERTIFICATE_NOT_POSITIVE` | `P` is not positive definite here |

`NUMERICAL_INCONCLUSIVE` exists because certifying on the sign of
`max eig(M)` alone certifies rounding: a decrease of `-2e-14` and one of
`-2` read the same to a sign test. The floor is derived operation by
operation -- Higham's product bound, Weyl, the LAPACK backward error -- and
scales with `A`, `P` and `n`, so the same plant in millimetres and in metres
gets the same answer. It is not a safety margin; a caller declares one with
`required_margin`, and a declared margin may only tighten.

There is no single `certified` boolean and no coarse `status` alias, because
three questions were hiding inside one. `inequality_certified` is the
mathematics, `meets_required_margin` is the caller's policy, and
`operationally_acceptable` is the one status a monitor may treat as quiet. A
sample outside its declared level set satisfies the first two and not the
third, which is the row that makes the separation worth having.

A large state is scaled rather than refused: classification is homogeneous,
so evaluation happens at `x / s` for a power of two `s`, and a state whose
`V` overflows still gets a conclusion with `value_out_of_range` set.

A deployed monitor also needs `MODEL_MISMATCH`, `STALE_STATE`,
`INVALID_SENSOR_DATA`, `CERTIFICATE_EXPIRED` and `RUNTIME_FAULT`. Each
needs a sensor or a clock, this package has neither, and each is refused
by name. See [docs/RUNTIME-STATUS-v1.md](docs/RUNTIME-STATUS-v1.md).

## Install and run

Python 3.12 or 3.13 and NumPy are required. [uv](https://docs.astral.sh/uv/)
is the supported runner; a plain virtual environment also works.

```bash
git clone https://github.com/giasonpooni/Parameterized-Lyapunov-Stability-Runtime.git
cd Parameterized-Lyapunov-Stability-Runtime
uv run --python 3.13 python examples/quickstart.py
uv run --python 3.13 python examples/cross_reference.py
uv run --python 3.13 python examples/discrete_guest.py
uv run --python 3.13 python examples/host_callback.py
uv run --python 3.13 python examples/companion_record.py
uv run --python 3.13 python examples/write_figures.py
uv run --python 3.13 --dev pytest -q
```

The quickstart writes `results/quickstart.md`. The cross-reference
runner writes `results/cross_reference.json` and
`results/cross_reference.md`. The guest runners write the
`results/discrete_guest.*` and `results/host_callback.*` pins and
`results/discrete_guest_fixture.svg`. Regenerate those files from their
runner; never hand-edit the numbers.

## Receiving a declared model from a workbench

`model-artifact-v1` is the input contract. It binds the supplied matrices,
certificate, parameter and rate boxes, ordered state and units, time convention
and sample period, margin derivation, estimator identity, and provenance.
The packaged JSON Schema and loader refuse unsupported or inconsistent
declarations before they reach the evaluator.

```python
from lyapunov import load_model_artifact

model = load_model_artifact("examples/models/continuous-affine.json")
result = model.verdict([1.0, 0.0], theta=[0.0], theta_dot=[0.0])
print(result.code, model.artifact_digest)
```

The loaded model applies its bound margin and level. It uses the existing
numerical policy; loading does not identify a model or validate a physical
system. See [the artifact contract](docs/MODEL-ARTIFACT-v1.md) and
[the artifact consumer](consumer/model_artifact_monitor.py), which writes a
companion record tied to the input digest and keeps numerical refusals distinct
from failed inequalities. This adds an input surface during the v0.1 release
candidate; `kernel_api` remains `changing`.

## Binding a result from another repository

A consumer binds `record_digest` from a file in `results/`. It does not
import `lyapunov`, and it learns nothing about a building from doing so.
Every record carries `claim_scope: computational-integrity-only` and
`may_authorize: false`, and the digest skips the fields that describe the
run rather than the result, so the same numbers bind to the same digest on
another machine and on another day. See
[docs/COMPANION-RECORD-v1.md](docs/COMPANION-RECORD-v1.md).

`results/door_closer.json` is the worked example: a door closer declared by
hand, with a declared damping box and rate box, checked at its vertices.
Every coefficient is written down here, never formed from geometry.

## Scope and limits

Quadratic certificates on explicit linear and affine-parameter plants.
No SOS, no SDP synthesis of P, no CLF-to-input formula, no CUDA, and
no local copy of JSPT's condition-number cap.

A vertex check of a common quadratic is a sufficient LPV test. It is
conservative. See [docs/SCOPE.md](docs/SCOPE.md),
[docs/METHODS.md](docs/METHODS.md), and
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

Consumer compatibility: [docs/CONSUMER-CONTRACT.md](docs/CONSUMER-CONTRACT.md).
Contributor requirements: [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
