# Companion record v1

What another repository binds, and nothing more.

A consumer binds `record_digest`. It does not `import lyapunov`, does not
call JSPT, does not run SP1, and does not learn anything about a building
from a file written here. That narrowness is the point: two instruments can
share a toolkit without sharing an ontology, and the glue is a digest in a
harness, never a merged model.

## Shape

Every record written by a runner in `examples/` carries the same header.

| field | meaning |
| --- | --- |
| `record_schema` | `companion-record-v1` |
| `record_kind` | which runner wrote it |
| `claim_scope` | `computational-integrity-only`, always |
| `may_authorize` | `false`, always |
| `confirmed_out_of_development` | `false` while this repository is in development |
| `maturity` | four axes, below |
| `record_digest` | sha256 over the content, excluding the volatile fields |

## Maturity, on four axes

`confirmed_out_of_development: false` is true and nearly useless. It says
one thing about a package whose numerical laws are pinned and measured,
whose public surface is still moving, and which has never been connected to
a physical system. A reader who saw the tests pass could take the single
flag as the only thing standing between this and a servo.

| axis | value today | what it means |
| --- | --- | --- |
| `kernel_api` | `changing` | the runtime status vocabulary and the `Verdict` fields moved after review; a consumer cannot pin them yet |
| `numerical_validation` | `passed` | the laws are pinned by tests, proved load-bearing by mutation, checked as relations over random draws, and the resolution bound is measured against exact rational arithmetic |
| `physical_validation` | `not_started` | nothing here has been connected to a plant: no servo, no encoder, no held-out trajectory, no measured model residual |
| `deployment_authorization` | `prohibited` | not a status that can change by making tests greener |

The last one is a prohibition rather than a report:
`as_companion_record` refuses any record that sets it to anything else, the
same way it refuses `may_authorize: true`. The other three are reports, and
they are meant to be read together — `numerical_validation: passed` beside
`physical_validation: not_started` is the whole point.

Current kinds: `cross-reference`, `discrete-guest-suite`, `host-callback`,
`declared-plant-vertex-check`, `shadow-monitor-contract`,
`model-artifact-evaluation`.

The `model-artifact-evaluation` consumer binds an input `artifact_digest`
from [model-artifact-v1](MODEL-ARTIFACT-v1.md) alongside the evaluated state,
parameters and verdict. The model artifact declares inputs; the companion
record binds the evaluation output. Neither digest is an authentication or
a proof receipt.

## The digest is over content, not over the file

`results/cross_reference.json` used to carry a `generated_at` stamp and
nothing else that changed, so the sha256 of the file differed on every
regeneration while every number stayed identical. A consumer that pinned
the file hash would have seen the bind break for no reason at all.

`record_digest` therefore skips the fields that describe the run or the
host rather than the result:

- `generated_at` — when the runner happened to execute
- `record_digest` — itself
- `cargo_prove_available` — a property of the host's toolchain, so binding
  it would make an identical record hash differently wherever
  `cargo-prove` is installed
- `guest_manifest` — a path into this repository

Everything else is covered. Changing a matrix, a verdict, a claim code, a
statement id or a held flag changes the digest.

## Verifying one, without this package

The contract is small on purpose. A consumer needs no dependency:

```python
import hashlib, json

VOLATILE = {"generated_at", "record_digest", "cargo_prove_available", "guest_manifest"}

def digest(record):
    stable = {k: v for k, v in record.items() if k not in VOLATILE}
    return hashlib.sha256(
        json.dumps(stable, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

record = json.load(open("results/door_closer.json"))
assert digest(record) == record["record_digest"]
```

`lyapunov.record.verify_record` does the same thing, and exists so this
repository tests the contract it publishes rather than only describing it.

## What a bound record does not mean

A record is evidence that an evaluation ran and what it produced. It is not
a disposition in anybody's world.

- `may_authorize` is `false` in every record. Nothing here authorizes a
  plant, a building, an opening, a panel or a fabrication.
- The `claim` field on a check is a code from `claim-codes-v1`
  (see [METHODS.md](METHODS.md)). `SUFFICIENT_COMMON_QUADRATIC` means a
  common quadratic held at the declared corners of a declared box. It does
  not mean the plant is stable, and there is no code here that says so.
- `held` on a guest statement is a statement about exact integer
  arithmetic under a named contract. It is not a stamp, and
  `developable-defect-v1` holding is not an opening-fit acceptance.
- `proof_status` is `NOT_CHECKED` until a bound host verifies a receipt
  against a guest that commits `statement_digest`. No program in this
  repository does that; see [proof binding status](DISCRETE-GUEST-v1.md#proof-binding-status).

A consumer may move a criterion it has already declared. It may not create
a criterion from one of these files.

## Declared plants, and what "declared" means

`results/door_closer.json` evaluates a door closer: an inertia, a spring,
and an adjustable damping valve on a declared box. Every coefficient is
written by hand in `lyapunov.reference_plants.door_closer_lpv`, in exactly
the sense that an `A` handed across from JSPT is declared.

None of it is formed from an IFC entity, a mesh, or a Jacobian of anything.
That boundary is the reason the record is safe to bind: a certificate on
that matrix says something about the matrix. Forming `A` from geometry
here would make this package a second Jacobian package, which
[SCOPE.md](SCOPE.md) refuses.

If a consumer wants a building-adjacent plant, it declares the numbers and
hands them across. It does not ask this package to read its model.
