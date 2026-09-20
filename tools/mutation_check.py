#!/usr/bin/env python3
"""Mutation gate for the certificate laws.

A green test suite proves the tests run. It does not prove they are load
bearing. This applies, one at a time, the exact change each law forbids and
requires the suite to go red. A mutation nothing catches is a law nothing
pins -- report it, do not paper over it.

docs/GATE.md went stale at "three discrete identities" precisely because no
test read it. The doc and pin mutations below exist so that cannot recur.

Every mutation runs in a throwaway copy of the tree. This script never
writes inside the repository.

    python tools/mutation_check.py                 # against HEAD
    python tools/mutation_check.py --working-tree  # including uncommitted work
    python tools/mutation_check.py --list
    python tools/mutation_check.py --only 01,09,18

Exit status is 0 only when every mutation is caught.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Mutation:
    """One forbidden change, and the law it is forbidden by."""

    ident: str
    law: str
    path: str
    old: str
    new: str

    def label(self) -> str:
        return f"{self.ident} {self.law}"


MUTATIONS: tuple[Mutation, ...] = (
    Mutation(
        "01",
        "verdict must not certify a merely semidefinite decrease",
        "src/lyapunov/runtime.py",
        "    if margin > max(resolution, MIN_DECREASE_MARGIN):",
        "    if margin >= max(resolution, MIN_DECREASE_MARGIN):",
    ),
    Mutation(
        "02",
        "atol may only tighten check_decrease",
        "src/lyapunov/checks.py",
        "    atol = _require_tightening(atol)\n    dummy = np.ones(plant.dim)",
        "    dummy = np.ones(plant.dim)",
    ),
    Mutation(
        "03",
        "atol may only tighten check_vertices",
        "src/lyapunov/checks.py",
        "    atol = _require_tightening(atol)\n    worst = -np.inf",
        "    worst = -np.inf",
    ),
    Mutation(
        "04",
        "corners are sufficient for a common quadratic only",
        "src/lyapunov/checks.py",
        "    sufficient = isinstance(certificate, QuadraticCertificate)",
        "    sufficient = True",
    ),
    Mutation(
        "05",
        "a non-PD P is refused, never repaired",
        "src/lyapunov/linalg.py",
        '    if float(np.min(eigvals)) <= 0.0:\n'
        '        raise ValueError(f"{name} must be positive definite; '
        'min eigenvalue={float(np.min(eigvals)):.3e}")\n'
        "    return array",
        "    if float(np.min(eigvals)) <= 0.0:\n"
        "        w, Q = np.linalg.eigh(array)\n"
        "        return Q @ np.diag(np.clip(w, 1e-12, None)) @ Q.T\n"
        "    return array",
    ),
    Mutation(
        "06",
        "Pdot is never copied onto discrete time",
        "src/lyapunov/equation.py",
        '        if P_rate is not None:\n'
        '            raise ValueError("discrete certificates do not take a parameter rate")\n',
        "",
    ),
    Mutation(
        "07",
        "charts push P by solves, not inverses",
        "src/lyapunov/charts.py",
        "        Y = np.linalg.solve(chart.T.T, certificate.P)\n"
        "        primed = np.linalg.solve(chart.T.T, Y.T).T",
        "        Ti = np.linalg.inv(chart.T)\n"
        "        primed = Ti.T @ certificate.P @ Ti",
    ),
    Mutation(
        "08",
        "an accepted chart cannot be mutated afterwards",
        "src/lyapunov/charts.py",
        '        object.__setattr__(self, "T", immutable(T))',
        '        object.__setattr__(self, "T", T)',
    ),
    Mutation(
        "09",
        "invertibility is decided by rank, which is scale invariant",
        "src/lyapunov/charts.py",
        "        if np.linalg.matrix_rank(T) < T.shape[0]:",
        "        if abs(float(np.linalg.det(T))) == 0.0:",
    ),
    Mutation(
        "10",
        "only the sp1 backend is admitted",
        "src/lyapunov/host_callback.py",
        '    if receipt.backend != "sp1":\n'
        '        raise GuestRefuse(f"unsupported backend {receipt.backend!r}")\n',
        "",
    ),
    Mutation(
        "11",
        "VERIFIED only from a bound host",
        "src/lyapunov/host_callback.py",
        "    if receipt.verified_by_bound_host:",
        "    if True:",
    ),
    Mutation(
        "12",
        "every guest kernel range checks its own result",
        "src/lyapunov/discrete_guest.py",
        '    return _dot2(x[0], Px[0], x[1], Px[1], "quadratic")',
        "    return x[0] * Px[0] + x[1] * Px[1]",
    ),
    Mutation(
        "13",
        "guest kernels gate P as the Rust twin does",
        "src/lyapunov/discrete_guest.py",
        "    _require_pd(P)\n    Tinv = inv_unimodular(T)",
        "    Tinv = inv_unimodular(T)",
    ),
    Mutation(
        "14",
        "public commit is id, held and digest only",
        "src/lyapunov/discrete_guest.py",
        '            "statement_digest": self.digest(),\n        }',
        '            "statement_digest": self.digest(),\n'
        '            "inputs": self.inputs,\n        }',
    ),
    Mutation(
        "15",
        "the registry ids are fixed",
        "src/lyapunov/discrete_guest.py",
        'STATEMENT_DEFECT = "developable-defect-v1"',
        'STATEMENT_DEFECT = "defect-v2"',
    ),
    Mutation(
        "16",
        "a new statement cannot land without updating docs and pins",
        "src/lyapunov/discrete_guest.py",
        "        run_developable_defect(**FIXTURE_DEFECT),\n    ]",
        "        run_developable_defect(**FIXTURE_DEFECT),\n"
        "        run_developable_star(**FIXTURE_DEVELOPABLE),\n    ]",
    ),
    Mutation(
        "17",
        "results pins are regenerated, never hand-edited",
        "results/discrete_guest.md",
        "V = 14",
        "V = 99",
    ),
    Mutation(
        "18",
        "no doc states a stale statement count",
        "docs/GATE.md",
        "It seals four discrete identities in",
        "It seals three discrete identities in",
    ),
    Mutation(
        "19",
        "a registry table row cannot be renamed",
        "docs/DISCRETE-GUEST-v1.md",
        "| `developable-defect-v1` | `i64-sampled-defect-v1` | sampled defect",
        "| `REMOVED` | `i64-sampled-defect-v1` | sampled defect",
    ),
    Mutation(
        "20",
        "a registry table cannot be reordered",
        "docs/GATE.md",
        "| `V-push-v1` | `i64-unimodular-v1` |\n"
        "| `discrete-decrease-v1` | `i64-unimodular-v1` |",
        "| `discrete-decrease-v1` | `i64-unimodular-v1` |\n"
        "| `V-push-v1` | `i64-unimodular-v1` |",
    ),
    Mutation(
        "22",
        "a pushed certificate is still required positive definite",
        "src/lyapunov/charts.py",
        '    primed = require_spd(primed, "P\'")',
        "    pass"
    ),
    Mutation(
        "23",
        "the residual gate measures the solve, not the scale of Q",
        "src/lyapunov/equation.py",
        "    tolerance = min(\n        max(RESIDUAL_FLOOR_RELATIVE * q_scale, backward),\n        RESIDUAL_CAP_RELATIVE * q_scale,\n    )",
        "    tolerance = RESIDUAL_FLOOR_RELATIVE * q_scale",
    ),
    Mutation(
        "24",
        "the residual gate keeps a meaningful forward error",
        "src/lyapunov/equation.py",
        "    tolerance = min(\n        max(RESIDUAL_FLOOR_RELATIVE * q_scale, backward),\n        RESIDUAL_CAP_RELATIVE * q_scale,\n    )",
        "    tolerance = max(RESIDUAL_FLOOR_RELATIVE * q_scale, backward)",
    ),
    Mutation(
        "26",
        "the guest checks every operation, as the Rust twin does",
        "src/lyapunov/discrete_guest.py",
        '    return _add(_mul(a, b, name), _mul(c, d, name), name)',
        '    return _i64(a * b + c * d, name)',
    ),
    Mutation(
        "27",
        "atol must be a real number, not anything float() parses",
        "src/lyapunov/checks.py",
        "    if isinstance(atol, bool) or not isinstance(atol, (int, float, np.floating, np.integer)):\n"
        '        raise ValueError(f"atol must be a real number; got {type(atol).__name__}")\n',
        "",
    ),
    Mutation(
        "28",
        "the spoke order is canonical, not the edge listing order",
        "src/lyapunov/discrete_guest.py",
        "    nbr_idx.sort()\n",
        "",
    ),
    Mutation(
        "29",
        "the normal comes from the first NON-COLLINEAR pair",
        "src/lyapunov/discrete_guest.py",
        "            candidate = _cross(edges[i], edges[j])",
        "            candidate = _cross(edges[0], edges[1])",
    ),
    Mutation(
        "30",
        "a spoke on the centre is degenerate wherever it is listed",
        "src/lyapunov/discrete_guest.py",
        "        if edge == (0, 0, 0):",
        "        if False:",
    ),
    Mutation(
        "31",
        "no tolerance kwarg may loosen a check",
        "src/lyapunov/checks.py",
        '    rtol = _require_no_looser(rtol, DEFAULT_EQUATION_RTOL, "rtol")\n',
        "",
    ),
    Mutation(
        "32",
        "the sp1 host does not mint verified_by_bound_host",
        "guests/discrete-morphisms-v1/sp1-host/src/main.rs",
        '        "proof_status": "NOT_CHECKED",\n        "verified_by_bound_host": false,',
        '        "proof_status": "VERIFIED",\n        "verified_by_bound_host": true,',
    ),
    Mutation(
        "33",
        "a committed pin carries no absolute path",
        "src/lyapunov/host_callback.py",
        '        "guest_manifest": "guests/discrete-morphisms-v1/sp1-program/README.md",',
        '        "guest_manifest": "/home/user/guests/sp1-program/README.md",',
    ),
    Mutation(
        "34",
        "a check cannot carry a claim this instrument cannot make",
        "src/lyapunov/checks.py",
        "    def __post_init__(self) -> None:\n        require_claim(self.claim)",
        "    def __post_init__(self) -> None:\n        pass",
    ),
    Mutation(
        "35",
        "an affine P earns declared samples only, never box sufficiency",
        "src/lyapunov/checks.py",
        "    code = SUFFICIENT_COMMON_QUADRATIC if sufficient else DECLARED_SAMPLES_ONLY",
        "    code = SUFFICIENT_COMMON_QUADRATIC",
    ),
    Mutation(
        "36",
        "a constant P records a zero Pdot, not a silent None",
        "src/lyapunov/runtime.py",
        "        return np.zeros_like(certificate.P)",
        "        return None",
    ),
    Mutation(
        "37",
        "the published report carries the claim code",
        "src/lyapunov/reports.py",
        'lines.append(f"- [{mark}] {check.claim} {check.name}: {check.details}")',
        'lines.append(f"- [{mark}] {check.name}: {check.details}")',
    ),
    # plants.py and certificates.py carried 200 and 82 lines with no mutation
    # at all: the gate proved 37 laws were pinned and said nothing about the
    # modules that own "A is an input" and "P is a declaration".
    Mutation(
        "38",
        "A is an input and must be square",
        "src/lyapunov/plants.py",
        '        A = as_square(self.A, "A")',
        "        A = np.asarray(self.A, dtype=float)",
    ),
    Mutation(
        "39",
        "a theta outside the declared box is refused",
        "src/lyapunov/plants.py",
        "            np.any(value < self.theta_min) or np.any(value > self.theta_max)",
        "            False",
    ),
    Mutation(
        "40",
        "a rate outside the declared rate box is refused",
        "src/lyapunov/plants.py",
        "            np.any(value < self.rate_min) or np.any(value > self.rate_max)",
        "            False",
    ),
    Mutation(
        "41",
        "a box must have theta_max at least theta_min",
        "src/lyapunov/plants.py",
        "        if np.any(theta_max < theta_min):",
        "        if False:",
    ),
    Mutation(
        "42",
        "a declared P is validated positive definite",
        "src/lyapunov/certificates.py",
        '        P = require_spd(self.P, "P")',
        '        P = require_symmetric(self.P, "P")',
    ),
    Mutation(
        "43",
        "every affine P_i is symmetric",
        "src/lyapunov/certificates.py",
        '        terms = tuple(require_symmetric(term, f"P[{i}]") for i, term in enumerate(self.terms))',
        "        terms = tuple(np.asarray(term, dtype=float) for term in self.terms)",
    ),
    Mutation(
        "44",
        "an affine P(theta) is positive definite at every evaluation",
        "src/lyapunov/certificates.py",
        '        return require_spd(value, f"P({self.name})")',
        "        return value",
    ),
    Mutation(
        "45",
        "the jacobi twin bounds its step count",
        "src/lyapunov/discrete_guest.py",
        "    if steps < 1 or steps > 64:",
        "    if False:",
    ),
    Mutation(
        "46",
        "an edge is a spoke whichever way round it is listed",
        "src/lyapunov/discrete_guest.py",
        "        elif j == center and i != center:\n            nbr_idx.append(i)",
        "        elif False:\n            nbr_idx.append(i)",
    ),
    Mutation(
        "47",
        "a receipt naming sp1 without proof bytes is not checked",
        "src/lyapunov/host_callback.py",
        "    if not receipt.proof_bytes_hex or not receipt.verifying_key_digest:",
        "    if False:",
    ),
    Mutation(
        "48",
        "the record digest ignores when the runner happened to run",
        "src/lyapunov/record.py",
        'VOLATILE_FIELDS = frozenset(\n    {"generated_at", "record_digest", "cargo_prove_available", "guest_manifest"}\n)',
        'VOLATILE_FIELDS = frozenset(\n    {"record_digest", "cargo_prove_available", "guest_manifest"}\n)',
    ),
    Mutation(
        "49",
        "a companion record may never authorize anything",
        "src/lyapunov/record.py",
        '    if record["may_authorize"] is not False:',
        "    if False:",
    ),
    Mutation(
        "50",
        "the record digest covers the content it commits to",
        "src/lyapunov/record.py",
        '    stable = {key: value for key, value in payload.items() if key not in VOLATILE_FIELDS}',
        '    stable = {"record_schema": payload.get("record_schema")}',
    ),
    Mutation(
        "25",
        "a chart push refusal is reported, not raised, by a check",
        "src/lyapunov/checks.py",
        "    except ValueError as exc:\n        return CheckResult(",
        "    except ZeroDivisionError as exc:\n        return CheckResult(",
    ),
    Mutation(
        "51",
        "the decrease floor is the arithmetic's, not a constant",
        "src/lyapunov/equation.py",
        "    return factor * (n * formation + eigensolver)",
        "    return 1e-14",
    ),
    Mutation(
        "52",
        "a decrease below the float64 resolution is never certified",
        "src/lyapunov/equation.py",
        "    return factor * (n * formation + eigensolver)",
        "    return 0.0",
    ),
    Mutation(
        "53",
        "check_decrease reads the same floor the runtime does",
        "src/lyapunov/checks.py",
        "    floor = max(MIN_DECREASE_MARGIN, sample.resolution) + atol",
        "    floor = MIN_DECREASE_MARGIN + atol",
    ),
    Mutation(
        "54",
        "a declared margin may only tighten",
        "src/lyapunov/runtime.py",
        "    required_margin = _require_declared_margin(required_margin)\n",
        "",
    ),
    Mutation(
        "55",
        "a declared margin that is not met is never CERTIFIED_WITH_MARGIN",
        "src/lyapunov/runtime.py",
        "        if margin <= required_margin:",
        "        if False:",
    ),
    Mutation(
        "56",
        "a scalar of exactly zero is unresolvable, not a demonstrated violation",
        "src/lyapunov/runtime.py",
        "    if sample.scaled_decrease > scalar_floor:",
        "    if sample.scaled_decrease >= 0.0:",
    ),
    Mutation(
        "57",
        "a host-owned status is refused, never emitted",
        "src/lyapunov/statuses.py",
        "    if code in HOST_OWNED_STATUSES:",
        "    if False:",
    ),
    Mutation(
        "58",
        "only a refusal with nothing to read may arrive without a sample",
        "src/lyapunov/runtime.py",
        "        if self.code not in SAMPLELESS_STATUSES and self.sample is None:",
        "        if False:",
    ),
    Mutation(
        "59",
        "no coarse status alias may reappear beside the code",
        "src/lyapunov/runtime.py",
        "    @property\n    def inequality_certified(self) -> bool:",
        '    @property\n    def status(self) -> str:\n'
        '        return "certified"\n\n'
        "    @property\n    def inequality_certified(self) -> bool:",
    ),
    Mutation(
        "60",
        "no doc renames a runtime status row",
        "docs/RUNTIME-STATUS-v1.md",
        "| `NUMERICAL_INCONCLUSIVE` | `|max eig(M)|`",
        "| `NUMERICALLY_FINE` | `|max eig(M)|`",
    ),
    Mutation(
        "61",
        "the declared box is exact; no slack widens it",
        "src/lyapunov/plants.py",
        "            np.any(value < self.theta_min) or np.any(value > self.theta_max)",
        "            np.any(value < self.theta_min - 1e-15) "
        "or np.any(value > self.theta_max + 1e-15)",
    ),
    Mutation(
        "62",
        "the declared rate box is exact; no slack widens it",
        "src/lyapunov/plants.py",
        "            np.any(value < self.rate_min) or np.any(value > self.rate_max)",
        "            np.any(value < self.rate_min - 1e-15) "
        "or np.any(value > self.rate_max + 1e-15)",
    ),
    Mutation(
        "63",
        "inequality_certified is read off the arithmetic, not off the code",
        "src/lyapunov/runtime.py",
        "        return self.margin > max(self.resolution, MIN_DECREASE_MARGIN)",
        "        return self.code in INEQUALITY_HELD_STATUSES",
    ),
    Mutation(
        "64",
        "a requirement is never met by a margin under the floor",
        "src/lyapunov/runtime.py",
        "        return self.margin > max(self.required_margin, self.resolution)",
        "        return self.margin > self.required_margin",
    ),
    Mutation(
        "65",
        "only one status is quiet, and a level exit is not it",
        "src/lyapunov/runtime.py",
        "        return self.code == CERTIFIED_WITH_MARGIN",
        "        return self.inequality_certified and self.meets_required_margin",
    ),
    Mutation(
        "66",
        "the scaled evaluation is required finite, never read as-is",
        "src/lyapunov/runtime.py",
        "    scaled = require_finite_result(\n",
        "    scaled = (\n",
    ),
    Mutation(
        "67",
        "an overflowing decrease form is refused, never read",
        "src/lyapunov/equation.py",
        '        return require_finite_result(0.5 * form + 0.5 * form.T, "the decrease form")\n'
        "    if time == \"discrete\":",
        "        return 0.5 * form + 0.5 * form.T\n"
        "    if time == \"discrete\":",
    ),
    Mutation(
        "68",
        "a level that disables the level gate is refused",
        "src/lyapunov/runtime.py",
        "    if level is not None:\n        level = _require_declared_level(level)\n",
        "",
    ),
    Mutation(
        "69",
        "the eigensolver term grows with the dimension",
        "src/lyapunov/equation.py",
        "    eigensolver = n * n * n * u * float(np.max(np.abs(form_mat)))",
        "    eigensolver = u * float(np.max(np.abs(form_mat)))",
    ),
    Mutation(
        "70",
        "the formation bound uses gamma_k, not a bare eps",
        "src/lyapunov/equation.py",
        "    growth = _gamma(n + 3.0, u)",
        "    growth = u",
    ),
    Mutation(
        "71",
        "the resolution factor may only tighten",
        "src/lyapunov/equation.py",
        "        if not np.isfinite(factor) or factor < 1.0:\n",
        "        if False:\n",
    ),
    Mutation(
        "72",
        "no record may authorize deployment by saying so",
        "src/lyapunov/record.py",
        '    if maturity["deployment_authorization"] != REQUIRED_DEPLOYMENT_AUTHORIZATION:',
        "    if False:",
    ),
    Mutation(
        "73",
        "physical validation has not started and no record may imply it has",
        "src/lyapunov/record.py",
        '    "physical_validation": "not_started",',
        '    "physical_validation": "passed",',
    ),
    Mutation(
        "74",
        "a bare cargo run must resolve a binary",
        "guests/discrete-morphisms-v1/Cargo.toml",
        'default-run = "discrete-morphisms-v1"\n',
        "",
    ),
    Mutation(
        "75",
        "the symmetry test is relative to the magnitude of the matrix",
        "src/lyapunov/linalg.py",
        "    tolerance = SYMMETRY_FLOOR + SYMMETRY_RELATIVE * float(np.max(np.abs(array)))",
        "    tolerance = SYMMETRY_FLOOR + SYMMETRY_RELATIVE",
    ),
    Mutation(
        "76",
        "the residual gate is relative to Q, never an absolute floor",
        "src/lyapunov/checks.py",
        "    passed = residual <= max(rtol * scale, backward)",
        "    passed = residual <= max(rtol * scale, backward, 1e-8)",
    ),
    Mutation(
        "77",
        "chart invariance is relative to V, never an absolute floor",
        "src/lyapunov/checks.py",
        "    passed = residual <= rtol * scale",
        "    passed = residual <= rtol * scale + 1e-10",
    ),
    Mutation(
        "78",
        "the solve gate scales with Q, with no floor of one",
        "src/lyapunov/equation.py",
        "    q_scale = float(np.max(np.abs(Q_mat)))",
        "    q_scale = max(1.0, float(np.max(np.abs(Q_mat))))",
    ),
    Mutation(
        "79",
        "the state scale is a power of two, so the rescale is exact",
        "src/lyapunov/runtime.py",
        "    return int(np.frexp(peak)[1]) - 1",
        "    return int(np.log2(peak))",
    ),
    Mutation(
        "80",
        "a state at the largest double must not scale to an infinite divisor",
        "src/lyapunov/runtime.py",
        "    return int(np.frexp(peak)[1]) - 1",
        "    return int(np.frexp(peak)[1])",
    ),
    Mutation(
        "81",
        "the level comparison goes through the scaling, not around it",
        "src/lyapunov/runtime.py",
        "    if level is not None and _exceeds_level(sample, level):",
        "    if level is not None and sample.value > level:",
    ),
    Mutation(
        "82",
        "a reported value that does not fit is recorded, not hidden",
        "src/lyapunov/runtime.py",
        "        or (value == 0.0 and scaled_value != 0.0)\n"
        "        or (decrease == 0.0 and scaled_decrease != 0.0)\n",
        "",
    ),
    Mutation(
        "83",
        "the symmetry contract keeps an absolute floor near zero",
        "src/lyapunov/linalg.py",
        "    tolerance = SYMMETRY_FLOOR + SYMMETRY_RELATIVE * float(np.max(np.abs(array)))",
        "    tolerance = SYMMETRY_RELATIVE * float(np.max(np.abs(array)))",
    ),
    Mutation(
        "84",
        "an accepted matrix comes back symmetrised, and halving cannot overflow",
        "src/lyapunov/linalg.py",
        "    return 0.5 * array + 0.5 * array.T",
        "    return array",
    ),
    Mutation(
        "85",
        "the zero state does not consult frexp",
        "src/lyapunov/runtime.py",
        "    if peak == 0.0 or not np.isfinite(peak):\n"
        "        # The zero state is handled here rather than by frexp, so no part of\n"
        "        # the scaling depends on what frexp does with a zero.\n"
        "        return 0\n",
        "",
    ),
    Mutation(
        "86",
        "the mantissa/exponent form shifts by twice the state exponent",
        "src/lyapunov/runtime.py",
        "        return float(mantissa), int(exponent) + 2 * self.state_scale_exponent\n\n"
        "    def decrease_mantissa_exponent",
        "        return float(mantissa), int(exponent) + self.state_scale_exponent\n\n"
        "    def decrease_mantissa_exponent",
    ),
    Mutation(
        "87",
        "a received model digest must match its complete declaration",
        "src/lyapunov/model_artifact.py",
        '        if data["artifact_digest"] != _digest(data):',
        '        if False:',
    ),
    Mutation(
        "88",
        "an artifact evaluation applies its bound margin",
        "src/lyapunov/model_artifact.py",
        "theta_dot=theta_dot, required_margin=self.required_margin,",
        "theta_dot=theta_dot, required_margin=0.0,",
    ),
    Mutation(
        "89",
        "an artifact evaluation applies its bound level",
        "src/lyapunov/model_artifact.py",
        "                       level=self.level)",
        "                       level=None)",
    ),
    Mutation(
        "90",
        "the declared state order fixes the matrix dimension",
        "src/lyapunov/model_artifact.py",
        "    if len(value) != dim or any(len(row) != dim for row in value):",
        "    if False:",
    ),
    Mutation(
        "91",
        "JSON duplicate keys cannot silently replace declarations",
        "src/lyapunov/model_artifact.py",
        "        if key in result:",
        "        if False:",
    ),
    Mutation(
        "21",
        "a doc cannot give a statement the wrong contract",
        "docs/GATE.md",
        "| `developable-defect-v1` | `i64-sampled-defect-v1` |",
        "| `developable-defect-v1` | `i64-unimodular-v1` |",
    ),
)


def _warn_about_untracked(working_tree: bool) -> None:
    """Refuse to measure a tree that is missing files the author just wrote.

    --working-tree copies TRACKED files, so a new module or a new test file
    that has not been `git add`ed is simply absent from the sandbox. That
    does not fail loudly: the suite runs without those tests and every
    mutation they would have caught is reported as an unpinned law. It has
    happened twice. Untracked source or test files are now a hard stop.
    """
    if not working_tree:
        return
    try:
        listed = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "src", "tests", "tools"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.split()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        # Say it rather than skip it. This guard exists because an untracked
        # file silently turns every law it pins into an "unpinned law", and a
        # guard that quietly stops running is worse than one that was never
        # written.
        raise SystemExit(
            f"cannot list untracked files ({exc}), so --working-tree cannot "
            "confirm the sandbox will contain everything the suite needs. "
            "Run without --working-tree to measure HEAD instead."
        ) from exc
    relevant = [name for name in listed if name.endswith(".py")]
    if relevant:
        raise SystemExit(
            "untracked files under src/, tests/ or tools/ would be MISSING from "
            "the sandbox, so any law they pin would be reported as unpinned:\n  "
            + "\n  ".join(relevant)
            + "\n`git add` them, or run without --working-tree to measure HEAD."
        )


def _need(tool: str, exc: BaseException) -> SystemExit:
    """A missing external tool is a refusal with a reason, not a traceback."""
    return SystemExit(
        f"{tool} is required to build the sandbox this gate measures in, and "
        f"it is not available ({exc}). Nothing was measured."
    )


def _populate(target: Path, working_tree: bool) -> None:
    """Copy the tree into ``target`` without touching the repository."""
    if working_tree:
        try:
            listing = subprocess.run(
                ["git", "ls-files", "-z"],
                cwd=ROOT, capture_output=True, check=True, text=True,
            ).stdout
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise _need("git", exc) from exc
        for name in filter(None, listing.split("\0")):
            source = ROOT / name
            if not source.is_file():
                continue
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return
    try:
        archive = subprocess.run(
            ["git", "archive", "HEAD"],
            cwd=ROOT, capture_output=True, check=True,
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise _need("git", exc) from exc
    try:
        subprocess.run(["tar", "-x", "-C", str(target)], input=archive, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise _need("tar", exc) from exc


def _purge_bytecode(sandbox: Path) -> None:
    """Remove every __pycache__ under the sandbox.

    Two mutations that delete the same string leave the file at an identical
    SIZE. Written within one mtime granularity, CPython's (mtime, size) cache
    key then matches, and the previous mutation's .pyc is reused for the next
    mutation's source -- so the run silently tests the wrong code and can
    report an escaped law as caught. Belt and braces with
    PYTHONDONTWRITEBYTECODE below.
    """
    for cache in sandbox.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


class MutationUnusable(RuntimeError):
    """The mutated tree could not run its tests at all.

    A mutation that breaks collection -- an IndentationError from deleting
    the body of a block, say -- produces no FAILED lines. Read naively that
    is indistinguishable from "no test noticed", so it would be reported as
    an unpinned law. It is the opposite: nothing was measured. Say so.
    """


def _failures(sandbox: Path) -> list[str]:
    """Test ids that failed, running the sandbox against the sandbox."""
    _purge_bytecode(sandbox)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=no", "--no-header",
         "-p", "no:cacheprovider", str(sandbox / "tests")],
        cwd=str(sandbox), capture_output=True, text=True,
        env={**os.environ,
             "PYTHONPATH": str(sandbox / "src"),
             "PYTHONDONTWRITEBYTECODE": "1"},
    )
    failed = sorted(
        {
            line.split("::")[1].split()[0]
            for line in result.stdout.splitlines()
            if line.startswith("FAILED") and "::" in line
        }
    )
    # pytest: 0 all passed, 1 tests failed. Anything else is collection
    # interrupted, internal error, usage error or nothing collected.
    if result.returncode not in (0, 1) and not failed:
        detail = next(
            (
                line
                for line in reversed(result.stdout.splitlines())
                if "error" in line.lower()
            ),
            f"pytest exit {result.returncode}",
        )
        raise MutationUnusable(detail.strip())
    return failed


def _confirm_sandbox_is_active(sandbox: Path) -> None:
    """A sandbox that imports the installed package would prove nothing."""
    probe = subprocess.run(
        [sys.executable, "-c",
         "import lyapunov.runtime as r; print(r.__file__)"],
        cwd=str(sandbox), capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(sandbox / "src")},
    )
    resolved = probe.stdout.strip()
    if not resolved.startswith(str(sandbox)):
        detail = probe.stderr.strip().splitlines()[-1:] or ["no stderr"]
        hint = ""
        if "--working-tree" in " ".join(sys.argv) and "ModuleNotFoundError" in probe.stderr:
            hint = (
                "\n  --working-tree copies TRACKED files only, so a new module "
                "that has not been `git add`ed is missing from the sandbox."
            )
        raise SystemExit(
            f"sandbox is not active: lyapunov resolved to {resolved!r}, "
            f"expected a path under {sandbox}\n  {detail[0]}{hint}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--working-tree", action="store_true",
                        help="mutate the working tree copy, not HEAD")
    parser.add_argument("--only", default="",
                        help="comma separated mutation ids, e.g. 01,09")
    parser.add_argument("--list", action="store_true",
                        help="print the mutations and exit")
    args = parser.parse_args()

    selected = MUTATIONS
    if args.only:
        wanted = {token.strip() for token in args.only.split(",") if token.strip()}
        unknown = wanted - {m.ident for m in MUTATIONS}
        if unknown:
            raise SystemExit(f"unknown mutation ids: {sorted(unknown)}")
        selected = tuple(m for m in MUTATIONS if m.ident in wanted)

    if args.list:
        for mutation in selected:
            print(f"{mutation.ident}  {mutation.path:<36} {mutation.law}")
        return 0

    _warn_about_untracked(args.working_tree)
    sandbox = Path(tempfile.mkdtemp(prefix="plsr-mutation-"))
    try:
        _populate(sandbox, args.working_tree)
        _confirm_sandbox_is_active(sandbox)

        baseline = _failures(sandbox)
        source = "the working tree" if args.working_tree else "HEAD"
        if baseline:
            print(f"baseline from {source} is not green: {baseline}")
            print("every result would be noise; fix the suite first.")
            return 2
        print(f"baseline from {source} is green; {len(selected)} mutations\n")

        escaped: list[Mutation] = []
        for mutation in selected:
            path = sandbox / mutation.path
            if not path.is_file():
                # A mutation that names a file the tree does not carry
                # measures nothing, and crashing here would end the run
                # before the rest were tried.
                print(f"  SKIPPED  {mutation.label()}")
                print(f"           {mutation.path} is not in the tree under test; "
                      "the mutation is stale")
                escaped.append(mutation)
                continue
            original = path.read_text(encoding="utf-8")
            if original.count(mutation.old) != 1:
                print(f"  SKIPPED  {mutation.label()}")
                print(f"           pattern occurs {original.count(mutation.old)} times "
                      f"in {mutation.path}; the mutation is stale")
                escaped.append(mutation)
                continue
            path.write_text(original.replace(mutation.old, mutation.new, 1), encoding="utf-8")
            try:
                caught = [name for name in _failures(sandbox) if name not in baseline]
            except MutationUnusable as exc:
                print(f"  UNUSABLE {mutation.label()}")
                print(f"           the mutated tree cannot run its tests: {exc}")
                print("           nothing was measured; rewrite the mutation so it stays valid")
                escaped.append(mutation)
                continue
            finally:
                path.write_text(original, encoding="utf-8")
            if caught:
                shown = ", ".join(caught[:4])
                if len(caught) > 4:
                    shown += f" (+{len(caught) - 4} more)"
                print(f"  caught   {mutation.label()}")
                print(f"           {shown}")
            else:
                print(f"  ESCAPED  {mutation.label()}")
                print(f"           nothing failed; this law is not pinned")
                escaped.append(mutation)

        print(f"\n{len(selected) - len(escaped)}/{len(selected)} mutations caught")
        if escaped:
            print("\nunpinned laws:")
            for mutation in escaped:
                print(f"  {mutation.ident}  {mutation.law}")
            return 1
        return 0
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
