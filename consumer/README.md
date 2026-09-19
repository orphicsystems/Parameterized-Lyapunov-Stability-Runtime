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
