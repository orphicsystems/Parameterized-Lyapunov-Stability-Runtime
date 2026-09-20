# Contributing

Preserve the implemented mathematical and consumer contracts:

- Scope is quadratic certificates on declared linear and affine-parameter plants.
  `A` is an input matrix; this package does not compute `J_f(x*)`.
- Preserve the numerical invariants in [docs/GATE.md](docs/GATE.md) and the
  versioned boundaries in [docs/CONSUMER-CONTRACT.md](docs/CONSUMER-CONTRACT.md).
  Do not change the meaning of an existing status or claim code.
- Preserve explicit refusals, declared parameter boxes and uncertainty about
  numerical resolvability. Do not clip certificates, repair them to nearest PSD,
  add an unrelated condition-number cap or turn a computational result into a
  physical claim.
- Maintain separation between numerical validation, physical validation,
  deployment authorization and proof status.
- Keep documentation focused on implemented behavior and explicit limitations.
- Preserve concurrent contributions and do not rewrite shared history.
- Regenerate files in `results/` with their example runners. Do not hand-edit
  numerical results.

Run the default tests and quickstart for library changes:

```sh
uv run --python 3.13 --dev pytest -q
uv run --python 3.13 python examples/quickstart.py
```

Additional numerical, mutation, differential and installed-package validation
commands are documented in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). Preserve
load-bearing tests: an escaped mutation requires investigating the missing
assertion rather than deleting the mutation or lowering the coverage floor.
