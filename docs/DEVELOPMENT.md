# Implementation and validation

The repository is in development. A passing test suite or a generated result
file does not establish physical validation, release readiness or deployment
permission. The current maturity and versioned consumer boundaries are described
in [CONSUMER-CONTRACT.md](CONSUMER-CONTRACT.md).

## Numerical contracts

The implemented invariants are in [GATE.md](GATE.md), numerical constants and
module ownership in [KERNEL.md](KERNEL.md), and status meanings in
[RUNTIME-STATUS-v1.md](RUNTIME-STATUS-v1.md). In particular:

- `A` is supplied as a square matrix; a non-square observation Jacobian is not
  accepted as a plant.
- Quadratic decrease is `A^T P + P A + Pdot` or `A^T P A - P`.
- Lyapunov solves use the symmetric subspace and support dimension at most 24.
- Charts push `P` using solves. Accepting a nonsingular chart does not guarantee
  that its transformed calculation remains resolvable in float64.
- Declared parameter/rate boxes remain exact closed intervals. A caller's margin
  can only tighten the numerical criterion.
- Numerical resolution, inequality certification and operational acceptability
  remain separate. A vertex sweep of a common quadratic establishes only the
  declared sufficient box criterion.
- Integer guest results outside `i64` are refused in both Python and Rust.
- `Pdot` is retained explicitly, including the zero matrix for a constant `P`.

## Reproducible checks

```sh
uv run --python 3.12 --dev pytest -q
uv run --python 3.13 --dev pytest -q
uv run --python 3.13 python examples/quickstart.py
uv run --python 3.13 python examples/cross_reference.py
uv run --python 3.13 --dev python tools/mutation_check.py
uv run --python 3.13 python tools/property_sweep.py --draws 4000
uv run --python 3.13 python tools/resolution_sensitivity.py --draws 600
uv run --python 3.13 python tools/differential_twins.py --cases 4000
uv run --python 3.13 --dev python -m coverage run -m pytest -q
uv run --python 3.13 --dev python -m coverage report
```

The Rust twin has independent tests:

```sh
cd guests/discrete-morphisms-v1
cargo test --locked
cargo run --locked
```

Installed-package consumers and their commands are documented in
[consumer/README.md](../consumer/README.md).

## Mutation and coverage checks

`tools/mutation_check.py` applies one prohibited change at a time in a throwaway
copy, requires a passing baseline, and succeeds only when every mutation is
caught. `--list` displays the mutations; `--working-tree` tests tracked local
changes. Stale mutations count as escapes. Collection-breaking mutations are
reported as `UNUSABLE` rather than as measured escapes. The tool clears bytecode
caches to avoid reusing a previous mutation's compiled code.

Coverage uses the floor in `pyproject.toml`. Preserve refusal-path tests and the
existing floor rather than deleting defensive guards to improve a percentage.
The remaining defensive paths include positive-certificate consistency checks,
post-rank-check solve exceptions, guest internal consistency and the benchmark's
unexpected acceptance of a non-square plant.

## Resolution study

`tools/resolution_sensitivity.py` compares float64 classification against exact
rational construction and `LDL^T` definiteness for the declared populations. It
sweeps factors 1, 2, 4, 8 and 16; the retained report is
[results/resolution_sensitivity.md](../results/resolution_sensitivity.md). CI runs
a smaller sweep. The runtime uses factor 1.0, with conservative refusal near
numerical boundaries. These measurements are scoped to their declared
population, dimensions and environment; they are not a universal sufficiency
proof.

## Result regeneration

Add declared benchmark matrices to `lyapunov.benchmarks`, run
`examples/cross_reference.py`, and retain the JSON and Markdown produced by the
runner. Never hand-edit those numerical values. Non-square JSPT observation
Jacobians remain explicit refusals rather than being widened into square plants.
