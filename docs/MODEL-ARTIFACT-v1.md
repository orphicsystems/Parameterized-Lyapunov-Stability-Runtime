# Declared model artifact v1

`model-artifact-v1` makes a declared model an input to PLSR. A workbench can
transport a JSON artifact from JSPT or another producer, validate it, and evaluate
it without transcribing matrices into Python. PLSR receives `A`; it does not form
a Jacobian, identify a physical system, synthesize the supplied certificate, or
derive an uncertainty margin from these declarations.

The machine-readable contract is
[`model-artifact-v1.schema.json`](../src/lyapunov/schemas/model-artifact-v1.schema.json),
using JSON Schema Draft 2020-12. `model_artifact_schema()` returns this schema.
Objects are closed: every documented field is required and undeclared fields are
rejected, including inside nested objects. Nullable fields must be present as
`null` when not applicable. Unknown schema and policy versions are refused.

## Load and evaluate

```python
from lyapunov import load_model_artifact, parse_model_artifact

model = load_model_artifact("examples/models/continuous-affine.json")
result = model.verdict([1.0, 0.0], theta=[0.0], theta_dot=[0.0])
print(result.code)

# This preserves the declared model and policy, including the digest.
restored = parse_model_artifact(model.to_json())
assert restored.artifact_digest == model.artifact_digest
```

`load_model_artifact(path)` accepts a file path; `parse_model_artifact(text)`
accepts JSON text as `str` or UTF-8 `bytes`; `model_artifact_from_dict(mapping)`
accepts a decoded JSON object. Loading validates structure, declared dimensions,
numeric values, supported combinations, the digest, and the existing plant and
certificate constructor requirements before returning an immutable
`ModelArtifact`.

The artifact exposes `plant`, `certificate`, `artifact_digest`, `required_margin`,
and `level`. `to_dict()` returns a detached JSON-compatible representation and
`to_json()` serializes it. Its `verdict(x, theta=None, theta_dot=None)` method
applies the artifact's required margin and optional level to the existing runtime
evaluation. It does not permit a caller to silently substitute a different margin
while retaining this artifact's identity.

For authoring, `seal_model_artifact(mapping)` computes or replaces
`artifact_digest`, then validates and returns a detached JSON-compatible dictionary.
Pass it to `model_artifact_from_dict()` to obtain a `ModelArtifact`, or serialize
it with `json.dumps()` for transport. This helper is
an explicit authoring operation. Ordinary loaders verify the supplied digest;
they do not repair one. A producer can change a detached dictionary, reseal it,
and transmit the new artifact as a new declaration.

## Fields and ordering

| Field | Meaning |
| --- | --- |
| `artifact_schema` | Exactly `model-artifact-v1`. |
| `model_id`, `model_version` | Producer-declared nonblank identity and revision. |
| `state.definition` | Nonblank description of the state, its reference or equilibrium, and interpretation. |
| `state.coordinates` | Ordered nonempty list of `{name, unit}` objects; both strings are nonblank and names are unique. Position is the matrix and runtime-vector index. Use `1` for a dimensionless coordinate. |
| `time.convention` | `continuous` for `dx/dt = A x`, or `discrete` for `x[k+1] = A x[k]`. |
| `time.sample_period_s` | Positive finite sample period in seconds, mandatory for discrete time. Continuous time permits `null` or a positive sampling period for the declared observation cadence. |
| `plant` | Declared linear or affine matrices and, for affine plants, parameter metadata and boxes. |
| `certificate` | Declared constant quadratic `P` or continuous-time affine `P(theta)`. |
| `policy` | Required margin, optional level set, margin derivation, and pinned evaluator/status/claim versions. |
| `estimator` | Declared estimator identity, version, configuration digest, and state compatibility statement. |
| `provenance` | Declared producer identity/version and source model-data and construction-report digests. |
| `claim_scope` | Exactly `computational-integrity-only`. |
| `may_authorize` | Exactly `false`. |
| `artifact_digest` | Lowercase 64-character SHA-256 digest of the declaration, excluding this field. |

The state, parameter, estimator, and provenance metadata are declarations. PLSR
does not contact an estimator, inspect a sensor configuration, retrieve a report
by its digest, or verify that a producer's unit strings describe the physical
system. The host must establish those relationships before using physical data.

### Plants and certificates

A linear plant contains exactly `kind: "linear"` and `A`.

An affine plant contains exactly `kind: "affine"`, `A0`, `terms`, `parameters`,
`parameter_box`, and `rate_box`, with

```text
A(theta) = A0 + sum_i theta[i] * terms[i]
```

`terms` and `parameters` are nonempty arrays of equal length. Each parameter is
`{name, unit}` with nonblank strings and a unique name. This list defines the order
of `theta`, matrix terms, and both boxes. Each box is `{lower, upper}`, whose
vectors match the number of parameters and satisfy `lower[i] <= upper[i]`.
Equal endpoints are allowed; bounds are closed and do not acquire an implicit
numerical tolerance.

Continuous-time affine plants require an explicit non-null `rate_box`, even with
a constant quadratic certificate. A zero rate box explicitly declares frozen
parameters. Rates are derivatives with respect to seconds, so each rate unit is
its corresponding parameter unit per second. Discrete-time affine plants require
`rate_box: null`; this schema does not introduce a discrete parameter-transition
model.

A constant certificate contains exactly `kind: "quadratic"` and `P`, representing
`V(x) = x^T P x`. `P` must pass the existing symmetric positive-definite
constructor checks.

An affine certificate contains exactly `kind: "affine"`, `P0`, and a nonempty
`terms` array, representing `P(theta) = P0 + sum_i theta[i] * terms[i]`. It is
supported only with a continuous-time affine plant and the same number and order
of parameters. Its matrices must pass the existing symmetry checks. Positivity
of the evaluated `P(theta)` is checked at evaluation; loading this declaration
does not establish positivity over the entire parameter box. Discrete affine
certificates are refused because no next-parameter convention is declared here.

All matrices are nonempty square arrays with the dimension of the ordered state;
all term matrices match their base. The JSON Schema checks matrix structure;
the loader additionally checks rectangularity, square shape, state dimensions,
term counts, unique names, and ordered bounds. Numeric strings and booleans are
not numbers for this contract. All numbers must be finite and representable as
finite float64 values; NaN, infinity, and float64 overflow are refused.
Integer values must be exactly representable in float64 so conversion cannot
shift an exact declared box boundary. Nonzero JSON decimal tokens that underflow
to zero are refused. Other decimal tokens use Python's binary64 parsing and
rounding; the digest binds those decoded values, not arbitrary-precision reals.

The artifact retains the declared numeric JSON values for its digest and
round-trip representation. The existing certificate constructors may normalize
an accepted near-symmetric matrix by symmetrizing it. Consequently
`model.certificate` is the actual runtime numeric object, while `to_dict()` is
the preserved declaration. Sealing does not hash a silently normalized `P` in
place of the supplied one.

### Time and margin semantics

Continuous time uses derivatives per second. Discrete matrices are already
one-step transition matrices for the declared `sample_period_s`. Loading never
discretizes `A`, exponentiates it, rescales `P`, or divides discrete `delta V` by
the sample period. A host that needs another sample period must produce the
appropriate matrices and a new declaration.

`policy` contains exactly:

| Key | Contract |
| --- | --- |
| `required_margin` | Finite number greater than or equal to zero. |
| `level` | Finite number for the runtime's `V(x) <= level` check, or `null` for no level constraint. |
| `margin_derivation` | `{method, description, evidence_digest, quantity}`; method and description are nonblank, evidence digest is lowercase SHA-256 or `null`. |
| `numerical_policy` | Exactly `float64-decrease-v1`. |
| `runtime_status_schema` | Exactly `runtime-status-v1`. |
| `claim_codes_schema` | Exactly `claim-codes-v1`. |

`margin_derivation.quantity` is exactly
`negative-largest-eigenvalue-of-decrease-matrix`. The evaluated decrease matrix
is `A^T P + P A + P_dot` in continuous time, where `P_dot` is zero for a constant
certificate; it is `A^T P A - P` in discrete time. The required margin compares
against minus its largest eigenvalue, in the declared coordinates and time
convention. It is not a threshold on the scalar `dV/dt` or `delta V` of just the
sample state. The producer must explain how its requested margin was selected;
the loader does not verify that explanation or derive a physical uncertainty
budget from it.

`float64-decrease-v1` names the existing float64 decrease evaluator, including its
resolution floor. It does not add a second precision tier. Status meanings remain
those of [runtime-status-v1](RUNTIME-STATUS-v1.md).

### Estimator and provenance

`estimator` contains exactly `identity`, `version`, `configuration_digest`, and
`state_compatibility`. The first two and the compatibility statement are nonblank
strings. The configuration digest is lowercase SHA-256. The compatibility
statement describes how the estimator output maps to the declared state order
and units; no estimator code is loaded or executed.

`provenance` contains exactly `producer`, `producer_version`, `model_data_digest`,
and `construction_report_digest`. The two identity fields are nonblank strings;
the digests are lowercase SHA-256 references supplied by the producer. They are
not substituted for the digest of the complete artifact.

## Digest contract

The digest binds every declared field other than `artifact_digest`, including
state ordering, units, matrices, boxes, sample period, margin policy, estimator,
and provenance. Its normative operation is:

```python
import hashlib
import json

payload = {key: value for key, value in declaration.items()
           if key != "artifact_digest"}
encoded = json.dumps(
    payload,
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=True,
    allow_nan=False,
).encode("ascii")
digest = hashlib.sha256(encoded).hexdigest()
```

This is the Python JSON serialization contract, **not a claim of RFC 8785/JCS
canonicalization**. It applies to decoded JSON data, not the source file's layout
or original number-token spelling. Whitespace and object key order do not matter;
array order does. Python integer `1` and float `1.0` have distinct serializations
and therefore distinct digests. Producers in other languages must implement this
serialization convention or use the authoring helper. The loader preserves the
declared decoded numeric values instead of converting all numbers to floats
before hashing. JSON with duplicate object keys is refused.

A matching digest detects a changed declaration relative to that digest. It does
not authenticate a producer, attest to data quality, authorize a physical action,
or create a proof receipt. Anyone able to alter the declaration can also reseal
it; host trust and provenance verification remain separate responsibilities.

## Workbench boundary

This input artifact complements the output
[companion record](COMPANION-RECORD-v1.md). The workbench should retain the input
artifact digest beside the evaluation output so it can identify the exact model
and policy it routed. A companion record alone does not carry these model inputs.

Display `NUMERICAL_INCONCLUSIVE` as a numerical refusal to establish the requested
claim and keep it distinct from `NOT_CERTIFIED`. Neither an artifact load nor a
successful computational evaluation promotes the result to physical validation.
The existing proof status remains `NOT_CHECKED`; serialization and digest
verification do not implement verifiable proof receipts.

The schema version supplies an explicit input boundary. It does not itself
publish a release tag, establish API stability over time, or change the project's
development maturity.

## Synthetic examples

The checked-in examples are intentionally synthetic:

- [`continuous-affine.json`](../examples/models/continuous-affine.json) declares
  two dimensionless states, one dimensionless parameter, an explicit parameter
  rate box, and an affine `P(theta)`.
- [`discrete-linear.json`](../examples/models/discrete-linear.json) declares
  `A = diag(0.8, 0.7)`, `P = I`, and a sample period of `0.01` seconds. This matrix
  is already the one-step map.

Both use a demonstration threshold of `0.1` and level `4.0`. Their provenance and
configuration digests are fixture identifiers, not measurements or actual
estimator/report attestations. Specifically, each is SHA-256 of the following
literal UTF-8 string, with no trailing newline:

| Digest | Literal preimage |
| --- | --- |
| Both estimator configuration digests | `plsr:model-artifact-v1:fixture:caller-supplied-state:v1` |
| Continuous model-data digest | `plsr:model-artifact-v1:continuous-affine:synthetic-model-data:v1` |
| Continuous construction-report digest | `plsr:model-artifact-v1:continuous-affine:synthetic-construction-report:v1` |
| Discrete model-data digest | `plsr:model-artifact-v1:discrete-linear:synthetic-model-data:v1` |
| Discrete construction-report digest | `plsr:model-artifact-v1:discrete-linear:synthetic-construction-report:v1` |

Their `artifact_digest` values are computed from the complete declarations using
the contract above. The examples show transport and evaluation, and make no claim
about a physical plant or an installed estimator.
