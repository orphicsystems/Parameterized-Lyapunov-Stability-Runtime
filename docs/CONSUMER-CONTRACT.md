# Consumer contract

The [Computational-Instrumentation-Workbench](https://github.com/giasonpooni/Computational-Instrumentation-Workbench)
consumes this numerical runtime through a commit pin and an installed-source
manifest check. A source update does not update a pinned consumer; adoption
requires the consumer to select the revision and validate its own adapter.
The consumer's configuration is authoritative for its current pin.

## Versioned boundaries

| Boundary owned by this repository | Version |
| --- | --- |
| Model declaration | `model-artifact-v1` |
| Numerical policy | `float64-decrease-v1` |
| Runtime status vocabulary | `runtime-status-v1` |
| Claim codes | `claim-codes-v1` |
| Companion record | `companion-record-v1` |

Existing code meanings remain fixed. Additions to a boundary vocabulary require
an explicit version change rather than silently changing an older contract.

CIW owns its adapter, operation, explicit-sample and saved-run envelopes. It
passes declared models through `load_model_artifact`; it does not infer matrices,
synthesize `P`, change margins or repair a mismatched digest. This library owns
the certificate calculation and does not depend on CIW.

The supported declared-model interface is documented in
[MODEL-ARTIFACT-v1.md](MODEL-ARTIFACT-v1.md). Runtime status semantics are in
[RUNTIME-STATUS-v1.md](RUNTIME-STATUS-v1.md), and retained result semantics are in
[COMPANION-RECORD-v1.md](COMPANION-RECORD-v1.md).

## Current limitations

Companion records retain `physical_validation: not_started`,
`deployment_authorization: prohibited`, `may_authorize: false` and
`proof_status: NOT_CHECKED`. Numerical success and matching digests do not
establish physical validity, operational authorization or a bound proof receipt.
The public API is marked `kernel_api: changing`.

The SP1 source does not commit the required `statement_digest`, so its receipts
are not bound to the declared statement. The current gap is documented in
[DISCRETE-GUEST-v1.md](DISCRETE-GUEST-v1.md#proof-binding-status).
