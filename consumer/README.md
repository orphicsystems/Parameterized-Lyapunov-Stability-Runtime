# An independent consumer

This is the artifact that decides whether the public interface is really
frozen. It is a monitor host, written against the **installed wheel** and
nothing else: it never imports from `src/`, never reaches into a private
name, and never reads a file in `results/`.

The freeze rule is simple. Tag a release candidate, then leave this
directory alone. If the interface changes underneath it, this stops working
and the interface was not frozen. If it keeps working across a cycle without
being edited, the interface is a real contract rather than an intention.

```bash
uv build --python 3.13
uv venv --python 3.13 /tmp/plsr-consumer
uv pip install --python /tmp/plsr-consumer/bin/python dist/*.whl
/tmp/plsr-consumer/bin/python consumer/shadow_monitor.py
```

It exercises exactly what a shadow-mode host needs and nothing more:

- declare a closed-loop plant and a certificate from numbers it owns,
- evaluate a stream of states and branch on the `runtime-status-v1` code,
- compose the host-owned statuses this package refuses to emit,
- seal an evidence record and verify its digest without importing the
  package that wrote it.

Everything it touches is in `lyapunov.__all__`. Nothing it touches is
documented as internal.

## Receiving a declared model

`model_artifact_monitor.py` is a separate public API consumer for the
`model-artifact-v1` boundary. The original `shadow_monitor.py` freeze test
remains unchanged. Install the wheel as above, then run from the repository
root:

```bash
/tmp/plsr-consumer/bin/python consumer/model_artifact_monitor.py
/tmp/plsr-consumer/bin/python consumer/model_artifact_monitor.py examples/models/continuous-affine.json --state '[0.1, 0.2]' --theta '[0.5]' --theta-dot '[0.1]'
/tmp/plsr-consumer/bin/python consumer/model_artifact_monitor.py examples/models/discrete-linear.json --state '[0.25, -0.5]'
```

The consumer verifies the received artifact digest with
`load_model_artifact`, then calls the loaded artifact's `verdict` method,
which applies its declared margin and level. It never forms A, synthesizes
P, or replaces the received digest. State coordinates and parameter values
must use the ordering and units in the declaration.

Omitted inputs are synthetic demonstration samples: state `0.1` in every
declared coordinate, parameters at their box midpoint, and continuous
parameter rates at zero when permitted by the rate box or otherwise its
midpoint. These defaults are not measurements or validated estimator
outputs. A linear model accepts neither parameter nor rate inputs; discrete
models accept no rates.

Standard output contains one JSON companion record of kind
`model-artifact-evaluation`, binding the model's
`artifact_digest` and `artifact_schema` to the sample, runtime status schema,
raw status code, three verdict booleans, declared margin and level. The
host's `presentation_category` keeps `NUMERICAL_INCONCLUSIVE` as a
`numerical_refusal`, distinct from the `certificate_violation` presentation
of `NOT_CERTIFIED`. Consumers should retain the raw codes and booleans;
presentation categories do not replace the runtime contract. Diagnostics
use `null` for unrepresentable unscaled values and retain the scaled values
and exponent with `value_out_of_range: true`.

The record remains computational only, with `may_authorize: false`,
physical validation `not_started`, deployment authorization `prohibited`,
and `proof_status: NOT_CHECKED`. Digest verification establishes content
integrity, not a proof receipt or issuer authentication. Exit status zero
means a record was emitted, including refusals and violations; malformed
artifacts or samples report an error on standard error and emit no record.
