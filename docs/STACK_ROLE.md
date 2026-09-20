# Parameterized Lyapunov Stability Runtime in the instrumentation stack

Notation Systems develops computational instrumentation and evidence infrastructure for industrial and cyber-physical systems.
This component owns **quadratic lyapunov evaluation**. The [stack map](https://github.com/giasonpooni/Computational-Instrumentation-Workbench/blob/main/docs/STACK.md) locates all public components and distinguishes implemented paths from specifications and scaffolds.

## Current boundary

| Property | Scope |
| --- | --- |
| Implementation | Executable runtime in development |
| Workbench connection | Terminal workflow; separate bundles, outside shared session/viewport |
| Inputs | Declared linear or affine-parameter plants, quadratic certificates and evaluation samples. |
| Outputs | Lyapunov values, decrease forms, explicit numerical verdicts and scoped records. |

A certificate calculation applies to the declared plant and assumptions. It neither estimates the plant from sensors nor authorizes an actuator.

## Interoperability

Integrations use the component's documented contract and an explicit adapter. They preserve source observations, ordered quantities, units, coordinate/frame meaning, time semantics, missingness and declared uncertainty where applicable. An unimplemented field or conversion must be reported as unsupported rather than silently inferred.

Evidence identity names the source record; operation identity names the versioned computation; execution identity names an invocation; result identity names its output; verification identity names a scoped check. These are integration requirements, not a claim that every standalone repository already implements all five record types.

Display names and repository locations do not rename packages, schemas, operation IDs, retained corpus keys or historical runtime pins. CIW integrations use the exact source revisions named in its runtime manifests and operating guides; a provider's current default branch is not a substitute for that binding. Published numerical records retain their original run scope.

## Technical references

- [Overview and runnable instructions](../README.md)
- [docs/RUNTIME-STATUS-v1.md](RUNTIME-STATUS-v1.md)
- [docs/MODEL-ARTIFACT-v1.md](MODEL-ARTIFACT-v1.md)
- [docs/SCOPE.md](SCOPE.md)

Private customer state, deployment configuration and calibration knowledge are outside this public component description. Applicable repository licenses and source-data rights remain controlling; a shared stack identity is not a license grant or a change of repository visibility.
