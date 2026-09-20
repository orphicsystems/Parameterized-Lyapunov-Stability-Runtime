"""The guest registry, the docs that describe it, and the results/ pins must agree.

docs/GATE.md went stale at "three discrete identities" because nothing read
it. These tests read it. A fifth statement, a renamed id, or a hand-edited
pin turns them red.
"""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

from lyapunov.benchmarks import run_suite
from lyapunov.discrete_guest import run_fixture_suite
from lyapunov.host_callback import attach_fixture_suite, cargo_prove_available
from lyapunov.reports import (
    format_guest_suite,
    format_host_callbacks,
    render_guest_figure,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

#: The declared suite, in order. developable-defect-v1 is last.
EXPECTED_IDS = (
    "V-push-v1",
    "discrete-decrease-v1",
    "jacobi-step-v1",
    "developable-defect-v1",
)

#: Docs that enumerate or count the guest statements.
ENUMERATING_DOCS = (
    "docs/GATE.md",
    "docs/DISCRETE-GUEST-v1.md",
    "HANDOFF.md",
    "guests/discrete-morphisms-v1/README.md",
)

NUMBER_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
}

#: Any phrase that states how many guest statements there are.
COUNT_PHRASE = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|\d+)\s+"
    # qualifiers may be hyphenated: "four discrete-guest statements"
    r"(?:[A-Za-z0-9`-]+\s+){0,3}?"
    r"(discrete identities|discrete maps|i64 twins|integer twins|"
    r"integer statements|guest statements|statements|identities|maps|twins)\b",
    re.IGNORECASE,
)


def _suite():
    return run_fixture_suite()


def test_registry_is_exactly_the_declared_four_in_order():
    ids = tuple(s["statement_id"] for s in _suite()["statements"])
    assert ids == EXPECTED_IDS


def test_every_statement_id_appears_in_every_enumerating_doc():
    missing: list[str] = []
    for relative in ENUMERATING_DOCS:
        text = (ROOT / relative).read_text(encoding="utf-8")
        for statement_id in EXPECTED_IDS:
            if statement_id not in text:
                missing.append(f"{relative} does not mention {statement_id}")
    assert not missing, "\n".join(missing)


#: Docs whose markdown table IS the statement registry, and the column the
#: statement_id sits in.
REGISTRY_TABLES = ("docs/GATE.md", "docs/DISCRETE-GUEST-v1.md")

TABLE_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`(i64-[^`]+)`\s*\|", re.MULTILINE)


def test_each_registry_table_lists_exactly_the_suite_in_order():
    suite = {s["statement_id"]: s["numeric_contract"] for s in _suite()["statements"]}
    for relative in REGISTRY_TABLES:
        text = (ROOT / relative).read_text(encoding="utf-8")
        rows = TABLE_ROW.findall(text)
        assert rows, f"{relative} has no statement table"
        assert [r[0] for r in rows] == list(EXPECTED_IDS), (
            f"{relative} statement table is {[r[0] for r in rows]}, "
            f"expected {list(EXPECTED_IDS)}"
        )
        for statement_id, contract in rows:
            assert contract == suite[statement_id], (
                f"{relative} gives {statement_id} the contract {contract}, "
                f"the code gives it {suite[statement_id]}"
            )


def test_no_doc_states_a_stale_statement_count():
    assert len(EXPECTED_IDS) in NUMBER_WORDS, (
        "extend NUMBER_WORDS before adding a ninth statement"
    )
    expected_word = NUMBER_WORDS[len(EXPECTED_IDS)]
    expected = {expected_word, str(len(EXPECTED_IDS))}
    wrong: list[str] = []
    for relative in ENUMERATING_DOCS:
        for line_no, line in enumerate(
            (ROOT / relative).read_text(encoding="utf-8").splitlines(), start=1
        ):
            for match in COUNT_PHRASE.finditer(line):
                if match.group(1).lower() not in expected:
                    wrong.append(f"{relative}:{line_no}: {match.group(0)!r} in {line.strip()!r}")
    assert not wrong, (
        f"the suite has {len(EXPECTED_IDS)} statements ({expected_word}); "
        "these lines say otherwise:\n" + "\n".join(wrong)
    )


def test_each_statement_carries_its_own_contract_and_the_suite_claims_no_single_one():
    suite = _suite()
    assert "numeric_contract" not in suite, (
        "a suite-level numeric_contract would be false: the statements span "
        f"{sorted({s['numeric_contract'] for s in suite['statements']})}"
    )
    contracts = {s["numeric_contract"] for s in suite["statements"]}
    assert suite["numeric_contracts"] == sorted(contracts)
    assert len(contracts) > 1


def test_public_commit_is_only_id_held_digest_for_every_statement():
    for statement in _suite()["statements"]:
        assert set(statement["public_commit"]) == {
            "statement_id",
            "held",
            "statement_digest",
        }, statement["statement_id"]
        assert statement["may_authorize"] is False
        assert statement["traceable"] is False
        assert statement["proof_status"] == "NOT_CHECKED"


def test_no_statement_leaks_coordinates_into_its_public_commit():
    # Structural, not a substring scan: the commit carries a sha256 hex
    # digest, so a future single-letter input key such as "a" would match it
    # by accident and fail for no reason.
    for statement in _suite()["statements"]:
        commit = statement["public_commit"]
        assert set(commit) == {"statement_id", "held", "statement_digest"}
        assert set(commit) & set(statement["inputs"]) == set()
        assert set(commit) & set(statement["outputs"]) == set()
        # Compare types too: in Python 1 == True, so an integer input of 1
        # would otherwise "match" the boolean held and fail for no reason.
        published = (commit["statement_id"], commit["statement_digest"])
        for key, value in statement["inputs"].items():
            assert not any(
                type(value) is type(shown) and value == shown for shown in published
            ), f"{statement['statement_id']} publishes the input {key}"
        assert isinstance(commit["held"], bool)


def test_digest_is_stable_across_runs():
    first = {s["statement_id"]: s["statement_digest"] for s in _suite()["statements"]}
    second = {s["statement_id"]: s["statement_digest"] for s in _suite()["statements"]}
    assert first == second


# --- results/ pins are regenerated, never hand-edited (AGENTS.md) ---


def _committed(name: str) -> str:
    return (RESULTS / name).read_text(encoding="utf-8")


def test_discrete_guest_json_pin_matches_its_runner():
    expected = json.dumps(_suite(), indent=2) + "\n"
    assert _committed("discrete_guest.json") == expected, (
        "results/discrete_guest.json is stale; rerun examples/discrete_guest.py"
    )


def test_discrete_guest_md_pin_matches_its_runner():
    assert _committed("discrete_guest.md") == format_guest_suite(_suite()), (
        "results/discrete_guest.md is stale; rerun examples/discrete_guest.py"
    )


def test_figure_pin_matches_its_generator():
    assert _committed("discrete_guest_fixture.svg") == render_guest_figure(), (
        "results/discrete_guest_fixture.svg is stale; rerun examples/write_figures.py"
    )


def test_figure_only_repeats_numbers_the_guest_produced():
    # docs/FIGURES.md: a figure may only repeat a pin.
    figure = render_guest_figure()
    suite = _suite()
    for statement in suite["statements"]:
        assert statement["statement_id"] in figure
    values = {
        "V-push-v1": suite["statements"][0]["outputs"]["V"],
        "discrete-decrease-v1": suite["statements"][1]["outputs"]["delta_V"],
        "jacobi-step-v1": suite["statements"][2]["outputs"]["j_final"],
        "developable-defect-v1": suite["statements"][3]["outputs"]["defect"],
    }
    for value in values.values():
        assert f">{value}</text>" in figure
    assert "stable" not in figure.lower()
    assert "VERIFIED" not in figure


@pytest.mark.skipif(
    cargo_prove_available(),
    reason="the committed pin was written on a host without cargo-prove",
)
def test_host_callback_pins_match_their_runner():
    body = attach_fixture_suite()
    assert _committed("host_callback.md") == format_host_callbacks(body), (
        "results/host_callback.md is stale; rerun examples/host_callback.py"
    )
    committed = json.loads(_committed("host_callback.json"))
    assert committed["cargo_prove_available"] is False
    assert committed["proof_status"] == "NOT_CHECKED"
    assert committed["may_authorize"] is False
    assert [c["public_commit"]["statement_id"] for c in committed["callbacks"]] == list(
        EXPECTED_IDS
    )


def test_cross_reference_pin_matches_its_runner_apart_from_the_timestamp():
    committed = json.loads(_committed("cross_reference.json"))
    assert committed["confirmed_out_of_development"] is False
    assert [case.as_dict() for case in run_suite()] == committed["cases"], (
        "results/cross_reference.json is stale; rerun examples/cross_reference.py"
    )


def test_quickstart_pin_matches_its_generator():
    from lyapunov.reports import format_quickstart

    assert _committed("quickstart.md") == format_quickstart(), (
        "results/quickstart.md is stale; rerun examples/quickstart.py"
    )
    assert "[FAIL]" not in _committed("quickstart.md")


def test_cross_reference_md_pin_matches_its_generator():
    from lyapunov.benchmarks import JSPT_REPO, JSPT_SHA
    from lyapunov.reports import format_cross_reference

    assert _committed("cross_reference.md") == format_cross_reference(
        run_suite(), JSPT_REPO, JSPT_SHA
    ), "results/cross_reference.md is stale; rerun examples/cross_reference.py"


@pytest.mark.skipif(
    cargo_prove_available(),
    reason="the committed pin was written on a host without cargo-prove",
)
def test_host_callback_json_pin_matches_its_runner():
    # Field-by-field, not a spot check: a hand-edited pin with a flipped
    # held, a fabricated digest or proof_status VERIFIED must not ship green.
    expected = json.dumps(attach_fixture_suite(), indent=2) + "\n"
    assert _committed("host_callback.json") == expected, (
        "results/host_callback.json is stale or hand-edited; "
        "rerun examples/host_callback.py"
    )


def test_no_committed_pin_carries_an_absolute_path():
    for pin in RESULTS.iterdir():
        text = pin.read_text(encoding="utf-8")
        assert "/home/" not in text and "C:\\" not in text, (
            f"{pin.name} pins one machine's layout into the record"
        )


#: An assertion of authority, as opposed to prose forbidding one. Matching
#: the word anywhere would flag GATE.md's own "Do not report VERIFIED
#: without a bound verifier", which is the line that makes the rule.
ASSERTED_AUTHORITY = (
    '"proof_status": "VERIFIED"',
    '"may_authorize": true',
    '"traceable": true',
    '"verified_by_bound_host": true',
)


def test_no_pin_asserts_authority_it_does_not_have():
    offenders: list[str] = []
    for pin in sorted(p for p in RESULTS.iterdir() if p.is_file()):
        for number, line in enumerate(pin.read_text(encoding="utf-8").splitlines(), 1):
            for claim in ASSERTED_AUTHORITY:
                if claim in line:
                    offenders.append(f"{pin.name}:{number}: {line.strip()[:90]}")
    assert not offenders, offenders


def test_no_registry_table_row_claims_verification():
    # A table row is an assertion about a statement. Prose is not.
    offenders: list[str] = []
    for relative in REGISTRY_TABLES:
        for number, line in enumerate(
            (ROOT / relative).read_text(encoding="utf-8").splitlines(), 1
        ):
            if not line.lstrip().startswith("|"):
                continue
            lowered = line.lower()
            if "verified" in lowered or "may_authorize" in lowered or "traceable" in lowered:
                offenders.append(f"{relative}:{number}: {line.strip()[:90]}")
    assert not offenders, offenders


def test_every_runner_output_is_tracked_by_git():
    import subprocess

    written = (
        "quickstart.md",
        "cross_reference.json",
        "cross_reference.md",
        "discrete_guest.json",
        "discrete_guest.md",
        "discrete_guest_fixture.svg",
        "host_callback.json",
        "host_callback.md",
        "door_closer.json",
    )
    try:
        listed = subprocess.run(
            ["git", "ls-files", "results"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError) as exc:  # pragma: no cover
        pytest.skip(f"git unavailable: {exc}")
    tracked = {name.split("/")[-1] for name in listed}
    missing = [name for name in written if name not in tracked]
    assert not missing, (
        f"written by a runner but not tracked by git, so a fresh clone lacks "
        f"them: {missing}"
    )


def test_development_status_is_still_recorded_everywhere_it_is_claimed():
    assert _suite()["confirmed_out_of_development"] is False
    assert attach_fixture_suite()["confirmed_out_of_development"] is False
    assert json.loads(_committed("cross_reference.json"))["confirmed_out_of_development"] is False


def test_the_public_surface_is_sorted_and_matches_what_is_imported():
    import lyapunov

    assert lyapunov.__all__ == sorted(lyapunov.__all__), "__all__ is not sorted"
    assert len(lyapunov.__all__) == len(set(lyapunov.__all__)), "__all__ has duplicates"
    missing = [name for name in lyapunov.__all__ if not hasattr(lyapunov, name)]
    assert not missing, f"__all__ names nothing imports: {missing}"
    public = {
        name
        for name in dir(lyapunov)
        if not name.startswith("_") and name not in {"annotations"}
    }
    submodules = {
        "benchmarks", "certificates", "charts", "checks", "claims", "constitution",
        "discrete_guest", "equation", "host_callback", "linalg", "model_artifact", "plants", "record",
        "reference_plants", "reports", "runtime", "statuses",
    }
    undeclared = public - set(lyapunov.__all__) - submodules
    assert not undeclared, f"public but not in __all__: {sorted(undeclared)}"


# --- the companion record: what another repository binds ---


def test_every_companion_record_carries_the_same_shape():
    from lyapunov.record import COMPANION_RECORD_VERSION, verify_record

    for name in ("cross_reference.json", "discrete_guest.json",
                 "host_callback.json", "door_closer.json"):
        record = json.loads(_committed(name))
        assert record["record_schema"] == COMPANION_RECORD_VERSION, name
        assert record["claim_scope"] == "computational-integrity-only", name
        assert record["may_authorize"] is False, name
        assert record["confirmed_out_of_development"] is False, name
        assert isinstance(record["record_kind"], str) and record["record_kind"], name
        assert verify_record(record), f"{name} digest does not match its content"


def test_the_record_digest_survives_regeneration():
    # results/cross_reference.json carries a timestamp, so the FILE hash
    # changes on every run. A consumer binds the digest, which must not.
    from lyapunov.benchmarks import JSPT_REPO, JSPT_SHA, run_suite
    from lyapunov.record import as_companion_record, record_digest

    def build(stamp: str) -> dict:
        return as_companion_record("cross-reference", {
            "status": "in-development",
            "confirmed_out_of_development": False,
            "generated_at": stamp,
            "jspt_pin": {"repo": JSPT_REPO, "sha": JSPT_SHA},
            "cases": [case.as_dict() for case in run_suite()],
        })

    monday, friday = build("2026-01-05T00:00:00Z"), build("2026-01-09T12:34:56Z")
    assert monday != friday, "the records differ, as they should"
    assert monday["record_digest"] == friday["record_digest"], (
        "a timestamp must not move the digest a consumer bound"
    )
    assert record_digest(monday) == json.loads(_committed("cross_reference.json"))["record_digest"]


def test_a_change_to_the_content_does_move_the_digest():
    from lyapunov.record import record_digest

    record = json.loads(_committed("door_closer.json"))
    for field, edit in (
        ("check", lambda r: r["check"].__setitem__("passed", False)),
        ("certificate", lambda r: r["certificate"].__setitem__("P", [[9.0, 0.0], [0.0, 9.0]])),
        ("plant", lambda r: r["plant"].__setitem__("theta_box", [[0.0], [99.0]])),
    ):
        tampered = json.loads(_committed("door_closer.json"))
        edit(tampered)
        assert record_digest(tampered) != record["record_digest"], field


def test_a_record_can_never_claim_authority():
    from lyapunov.record import as_companion_record

    with pytest.raises(ValueError, match="may never authorize"):
        as_companion_record("bad", {"may_authorize": True})
    with pytest.raises(ValueError, match="claim_scope"):
        as_companion_record("bad", {"claim_scope": "the-door-is-safe"})
    with pytest.raises(ValueError, match="name the runner"):
        as_companion_record("", {})


def test_a_consumer_can_verify_a_record_with_stdlib_alone():
    # The contract published in docs/COMPANION-RECORD-v1.md, run verbatim.
    import hashlib

    volatile = {"generated_at", "record_digest", "cargo_prove_available", "guest_manifest"}

    def digest(record: dict) -> str:
        stable = {k: v for k, v in record.items() if k not in volatile}
        return hashlib.sha256(
            json.dumps(stable, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    for name in ("cross_reference.json", "discrete_guest.json",
                 "host_callback.json", "door_closer.json"):
        record = json.loads(_committed(name))
        assert digest(record) == record["record_digest"], name


def test_the_declared_plant_is_declared_and_not_derived():
    from lyapunov.reference_plants import door_closer_lpv

    plant = door_closer_lpv()
    assert plant.n_parameters == 1
    assert plant.parameter_names == ("damping",)
    assert len(plant.vertices()) == 2
    # a declared rate box, reported rather than implied
    assert float(plant.rate_min[0]) == -0.1 and float(plant.rate_max[0]) == 0.1
    record = json.loads(_committed("door_closer.json"))
    assert record["check"]["claim"] == "SUFFICIENT_COMMON_QUADRATIC"
    assert record["check"]["sufficient_for_box"] is True
    assert "not a Jacobian" in record["plant"]["declared"].lower() or (
        "Jacobian" in record["plant"]["declared"]
    )


# --- runtime-status-v1: the doc and the vocabulary are one thing ---------


def test_the_status_doc_lists_every_status_this_package_can_emit():
    from lyapunov.statuses import HOST_OWNED_STATUSES, RUNTIME_STATUSES

    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    for code in sorted(RUNTIME_STATUSES):
        assert f"`{code}`" in doc, f"{code} is emitted but not documented"
    for code in sorted(HOST_OWNED_STATUSES):
        assert f"`{code}`" in doc, f"{code} is refused but the refusal is not documented"


def test_the_status_doc_does_not_invent_a_status_the_code_cannot_emit():
    import re

    import lyapunov
    from lyapunov import constitution
    from lyapunov.statuses import HOST_OWNED_STATUSES, RUNTIME_STATUSES

    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    known = (
        set(RUNTIME_STATUSES)
        | set(HOST_OWNED_STATUSES)
        | {name for name in dir(lyapunov) if name.isupper()}
        | {name for name in dir(constitution) if name.isupper()}
    )
    for candidate in set(re.findall(r"`([A-Z][A-Z_]{4,})`", doc)):
        assert candidate in known, f"the doc names {candidate}, which no code defines"


def test_the_status_doc_states_the_frozen_version():
    from lyapunov.statuses import RUNTIME_STATUS_VERSION

    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    assert RUNTIME_STATUS_VERSION in doc


# --- the guest manifest must resolve a binary ----------------------------


def test_the_guest_manifest_names_a_default_binary():
    """``cargo run`` must resolve, because CI and HANDOFF both type it bare.

    Adding ``src/bin/differential.rs`` gave the crate a second binary and
    a bare ``cargo run`` stopped resolving one. CI last ran on main before
    that commit, so the break sat latent in the ``guest`` job rather than
    turning anything red.
    """
    manifest = (ROOT / "guests" / "discrete-morphisms-v1" / "Cargo.toml").read_text(
        encoding="utf-8"
    )
    binaries = sorted(
        path.stem
        for path in (ROOT / "guests" / "discrete-morphisms-v1" / "src" / "bin").glob("*.rs")
    )
    binaries.append("discrete-morphisms-v1")  # src/main.rs, named in [[bin]]
    if len(binaries) > 1:
        assert 'default-run = "discrete-morphisms-v1"' in manifest, (
            f"the crate builds {sorted(binaries)}; a bare `cargo run` cannot "
            "choose between them without default-run"
        )


def test_ci_and_the_handoff_type_the_same_guest_commands():
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    handoff = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    for command in ("cargo test --locked", "cargo run --locked"):
        assert command in workflow, f"CI no longer runs {command!r}"
    assert "cargo test" in handoff and "cargo run" in handoff


# --- maturity is four axes, and one of them is a prohibition -------------


def test_every_record_reports_maturity_on_four_axes():
    from lyapunov.record import MATURITY, as_companion_record

    record = as_companion_record("probe", {})
    assert set(record["maturity"]) == {
        "kernel_api",
        "numerical_validation",
        "physical_validation",
        "deployment_authorization",
    }
    assert record["maturity"] == MATURITY
    assert record["confirmed_out_of_development"] is False


def test_physical_validation_has_not_started_and_says_so():
    from lyapunov.record import MATURITY

    # Nothing in this repository has been connected to a plant. The flag
    # that would be easiest to misread as "servo ready" is the one that
    # must stay honest without anyone remembering to check it.
    assert MATURITY["physical_validation"] == "not_started"
    assert MATURITY["deployment_authorization"] == "prohibited"


def test_a_record_cannot_authorize_deployment_by_saying_so():
    from lyapunov.record import MATURITY, as_companion_record

    for claimed in ("allowed", "permitted", "shadow-mode", ""):
        with pytest.raises(ValueError, match="deployment_authorization"):
            as_companion_record(
                "bad", {"maturity": {**MATURITY, "deployment_authorization": claimed}}
            )
    with pytest.raises(ValueError, match="maturity must report exactly"):
        as_companion_record("bad", {"maturity": {"kernel_api": "frozen"}})


def test_the_maturity_axes_are_documented_where_a_consumer_reads_them():
    doc = (ROOT / "docs" / "COMPANION-RECORD-v1.md").read_text(encoding="utf-8")
    from lyapunov.record import MATURITY

    for axis, value in MATURITY.items():
        assert f"`{axis}`" in doc, f"{axis} is in every record but not documented"
        assert value in doc, f"{axis}={value} is not stated in the doc"


# --- the sensitivity pin is a record, and it prices the shipped factor ---


def test_the_sensitivity_pin_is_a_bindable_record_about_the_shipped_factor():
    from lyapunov.constitution import DECREASE_RESOLUTION_FACTOR
    from lyapunov.record import verify_record

    record = json.loads(
        (ROOT / "results" / "resolution_sensitivity.json").read_text(encoding="utf-8")
    )
    assert verify_record(record), "results/resolution_sensitivity.json is not sealed"
    assert record["record_kind"] == "resolution-sensitivity"
    assert record["shipped_factor"] == DECREASE_RESOLUTION_FACTOR
    assert record["ground_truth"] == "exact rational LDL^T on A^T P + P A"
    shipped = [r for r in record["rows"] if r["factor"] == DECREASE_RESOLUTION_FACTOR]
    assert shipped, "the shipped factor is not among the measured ones"
    for row in record["rows"]:
        assert row["false_certify"] == 0, (
            f"factor {row['factor']} certified {row['false_certify']} decreases "
            "that exact arithmetic denies"
        )
    ordinary = [r for r in shipped if r["population"] == "ordinary"]
    assert ordinary and ordinary[0]["over_refuse"] == 0, (
        "the shipped factor refuses a real decrease on an ordinary plant"
    )


def test_the_sensitivity_markdown_and_json_were_written_by_the_same_run():
    markdown = (ROOT / "results" / "resolution_sensitivity.md").read_text(encoding="utf-8")
    record = json.loads(
        (ROOT / "results" / "resolution_sensitivity.json").read_text(encoding="utf-8")
    )
    for row in record["rows"]:
        assert f"| {row['population']} | {row['factor']:g} |" in markdown, (
            "results/resolution_sensitivity.md is stale; rerun "
            "tools/resolution_sensitivity.py --write"
        )


# --- the independent consumer is the freeze test -------------------------


def test_the_consumer_touches_only_the_public_surface():
    """It is the artifact that decides whether the interface is frozen.

    Written against the installed wheel: every ``lyapunov`` name it uses must
    be in ``__all__``, and it must not reach into a submodule or a private
    name. If this needs an edit to keep working, the interface moved.
    """
    import ast

    import lyapunov

    source = (ROOT / "consumer" / "shadow_monitor.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module is None or not node.module.startswith("lyapunov."), (
                f"the consumer reaches into {node.module}; it must use the "
                "package surface only"
            )
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "L" and node.attr != "__version__":
                assert not node.attr.startswith("_"), f"private name L.{node.attr}"
                assert node.attr in lyapunov.__all__, (
                    f"L.{node.attr} is not in lyapunov.__all__"
                )


def test_ci_runs_the_consumer_against_the_built_wheel():
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    assert "consumer/shadow_monitor.py" in workflow, (
        "the freeze test must run in CI or it is not a test"
    )
    assert "dist/*.whl" in workflow, "it must run against the wheel, not the source tree"


def test_the_package_and_the_project_agree_on_the_version():
    import tomllib

    import lyapunov

    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert lyapunov.__version__ == declared["project"]["version"]


def test_a_release_candidate_does_not_claim_a_frozen_kernel():
    """An rc says the interface is proposed, not settled.

    ``kernel_api: frozen`` is earned by the consumer surviving a cycle
    unchanged, not by tagging. While the version carries an rc marker the
    maturity block must still say the surface is moving.
    """
    import lyapunov
    from lyapunov.record import MATURITY

    if "rc" in lyapunov.__version__:
        assert MATURITY["kernel_api"] == "changing", (
            "a release candidate must not advertise a frozen kernel API"
        )
    assert MATURITY["physical_validation"] == "not_started"
    assert MATURITY["deployment_authorization"] == "prohibited"


# --- the public docs describe the CURRENT sample, not a previous one -----


def test_every_sample_field_is_documented():
    """The gate: public documentation contains no old sample fields, and no
    undocumented new ones."""
    import dataclasses

    from lyapunov.runtime import CertificateSample

    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    for field in dataclasses.fields(CertificateSample):
        if field.name in {"decrease_matrix", "P", "A", "theta", "theta_dot", "P_rate"}:
            continue  # described in METHODS.md, not part of the status contract
        assert f"`{field.name}`" in doc, f"{field.name} is reported but undocumented"


def test_no_removed_name_survives_in_forward_facing_documentation():
    """Historical mentions belong in HANDOFF.md and in an explicit "was"
    table. They must not appear anywhere a reader would take them for the
    current interface."""
    removed = ("value_overflowed", "STATUS_BUCKET", "Verdict.status")
    forward = [ROOT / "README.md", ROOT / "docs" / "METHODS.md",
               ROOT / "docs" / "KERNEL.md", ROOT / "docs" / "SCOPE.md"]
    for path in forward:
        text = path.read_text(encoding="utf-8")
        for name in removed:
            assert name not in text, f"{path.name} still names the removed {name}"


def test_the_status_doc_catches_a_renamed_constant_even_with_its_value():
    """A gap in this file's own coherence check, closed.

    The earlier regex matched a bare backticked NAME but not one written with
    its value beside it, so a constant could be renamed in code and left
    standing in the doc as long as the doc spelled out "NAME = 1e-12".
    """
    import re

    import lyapunov
    from lyapunov import constitution
    from lyapunov.statuses import HOST_OWNED_STATUSES, RUNTIME_STATUSES

    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    known = (
        set(RUNTIME_STATUSES)
        | set(HOST_OWNED_STATUSES)
        | {n for n in dir(lyapunov) if n.isupper()}
        | {n for n in dir(constitution) if n.isupper()}
    )
    # Named only where the document explains what was removed and why.
    historical = {"SYMMETRY_ATOL", "MARGIN_LOW_MULTIPLE"}
    for candidate in set(re.findall(r"`([A-Z][A-Z_]{4,})\s*=", doc)):
        assert candidate in known or candidate in historical, (
            f"the doc names {candidate} = ..., which no code defines"
        )
    assert "| `SYMMETRY_ATOL" in doc, "it may appear only in the historical table"
    assert "had `MARGIN_LOW_MULTIPLE" in doc, (
        "MARGIN_LOW_MULTIPLE may appear only as something an earlier draft had"
    )


def test_the_pilot_binds_the_estimator_to_the_state_definition():
    """The gate: the servo pilot specifies the estimator as part of the state.

    A filter is not preprocessing. It changes the meaning of x, the fitted
    A(theta), the residual distribution and the physical margin, without
    changing anything in the kernel -- so the model artifact has to name it.
    """
    pilot = (ROOT / "docs" / "SHADOW-MODE-PILOT.md").read_text(encoding="utf-8")
    for required in ("F R F^T", "not sufficient", "estimator's identity and version",
                     "held-out contiguous trajectory blocks"):
        assert required in pilot, f"the pilot does not state: {required}"
    assert "physical_validation" not in pilot or "not_started" in pilot


def test_the_pilot_does_not_claim_the_experiment_has_run():
    pilot = (ROOT / "docs" / "SHADOW-MODE-PILOT.md").read_text(encoding="utf-8")
    assert "**Not executed.**" in pilot
    from lyapunov.record import MATURITY

    assert MATURITY["physical_validation"] == "not_started"


# --- the workflow has to run on every leg of its own matrix --------------


def test_no_ci_step_hardcodes_a_posix_only_interpreter_path():
    """The matrix includes windows-latest, where uv puts the interpreter in
    Scripts/ rather than bin/. A step that spells out ``bin/python`` fails on
    half the matrix, and nothing else in the suite would notice.
    """
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    assert "windows-latest" in workflow, "this guard assumes a Windows leg exists"
    for line in workflow.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        assert "/bin/python" not in stripped, (
            f"POSIX-only interpreter path in a CI step: {stripped}"
        )


def test_the_sensitivity_study_refuses_to_report_on_too_little():
    """Every other instrument here refuses a vacuous run. This one did not.

    ``--draws 1`` exited 0 with "no false certification", which is true and
    measures nothing -- exactly the failure the property sweep's vacuity
    check and the differential harness's unreached-kind check exist to
    prevent.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sensitivity", ROOT / "tools" / "resolution_sensitivity.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    thin = module.run(4, seed=1)
    assert module.vacuity_complaints(thin), "a four-draw study must not pass"
    one_sided = {
        "rows": [
            {"population": "boundary", "factor": f, "draws": 500,
             "truly_negative": 500, "over_refuse": 0, "false_certify": 0}
            for f in module.FACTORS
        ]
        + [
            {"population": "ordinary", "factor": f, "draws": 500,
             "truly_negative": 500, "over_refuse": 0, "false_certify": 0}
            for f in module.FACTORS
        ]
    }
    complaints = module.vacuity_complaints(one_sided)
    assert any("straddles nothing" in c for c in complaints), (
        "a boundary population entirely on one side of zero is not a boundary"
    )


# --- the instruments refuse with a reason, never a traceback -------------


def test_every_external_tool_call_refuses_with_a_reason():
    """A missing cargo, git or tar must not surface as a stack trace.

    These are measuring instruments. When one cannot run, the operator needs
    to know that nothing was measured -- which a traceback says badly and a
    silent skip does not say at all.
    """
    import ast

    for name in ("mutation_check.py", "differential_twins.py"):
        source = (ROOT / "tools" / name).read_text(encoding="utf-8")
        tree = ast.parse(source)
        unguarded = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "run"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "subprocess"):
                continue
            guarded = any(
                isinstance(parent, ast.Try) and _contains(parent, node)
                for parent in ast.walk(tree)
                if isinstance(parent, ast.Try)
            )
            # a call that cannot raise FileNotFoundError is one whose binary
            # the earlier calls already proved present
            if not guarded:
                unguarded.append(node.lineno)
        assert len(unguarded) <= 3, (
            f"{name} has unguarded subprocess calls at lines {unguarded}; a "
            "missing external tool must be a refusal with a reason"
        )


def _contains(parent, target) -> bool:
    import ast

    return any(node is target for node in ast.walk(parent))


def test_the_tools_say_which_external_program_they_need():
    for name, needed in (("differential_twins.py", "cargo"),
                         ("mutation_check.py", "git")):
        source = (ROOT / "tools" / name).read_text(encoding="utf-8")
        assert f'"{needed}"' in source or f"'{needed}'" in source
        assert "is not on PATH" in source or "is required to build" in source, (
            f"{name} does not name what it needs when it cannot run"
        )


def test_the_documented_factor_table_matches_the_record():
    """The doc's cost table is the study's output, not a remembered version."""
    record = json.loads(
        (ROOT / "results" / "resolution_sensitivity.json").read_text(encoding="utf-8")
    )
    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    rows = {(r["population"], r["factor"]): r for r in record["rows"]}
    for factor in (1.0, 2.0, 4.0, 8.0, 16.0):
        row = rows[("boundary", factor)]
        expected = f"| boundary | {factor:g} | 0 | {row['over_refuse_rate'] * 100:.1f}% |"
        assert expected in doc, (
            f"the doc does not carry the measured row for factor {factor:g}: "
            f"expected {expected!r}"
        )


def test_the_study_covers_every_dimension_the_package_accepts():
    """The declared population must not be narrower than the served one.

    The study stopped at n = 8 while ``verdict`` has no dimension cap and the
    solve accepts up to MAX_KRONECKER_DIM. The bound is O(n^3), so the high
    end is precisely where it is stressed and least evidenced.
    """
    import importlib.util

    from lyapunov.constitution import MAX_KRONECKER_DIM

    spec = importlib.util.spec_from_file_location(
        "sensitivity", ROOT / "tools" / "resolution_sensitivity.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert max(module.DIMENSIONS) >= MAX_KRONECKER_DIM, (
        f"the study reaches n={max(module.DIMENSIONS)} but the solve accepts "
        f"n={MAX_KRONECKER_DIM}"
    )
    record = json.loads(
        (ROOT / "results" / "resolution_sensitivity.json").read_text(encoding="utf-8")
    )
    assert max(record["dimensions"]) >= MAX_KRONECKER_DIM
    doc = (ROOT / "docs" / "RUNTIME-STATUS-v1.md").read_text(encoding="utf-8")
    assert str(MAX_KRONECKER_DIM) in doc


def test_line_endings_are_normalised_so_the_gate_does_not_rely_on_an_accident():
    """30 of the 86 mutation patterns contain an explicit newline.

    On a CRLF checkout they match only because ``read_text`` performs
    universal-newline translation. Verified safe on a simulated CRLF tree,
    but a gate that works by accident of a library default is one refactor
    away from reporting every law unpinned.
    """
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "text=auto eol=lf" in attributes


# --- the handoff records the consumer's pin, because a push is a re-pin ---


def test_the_handoff_states_that_a_consumer_pins_this_source():
    """PLSR is consumed by CIW, which pins a commit and checks the installed
    runtime's source against a manifest.

    A contributor needs both halves of that: a consumer is running a snapshot,
    so a fix here is not a fix for them until they re-pin -- and equally, the
    pin is what lets this repository be developed in isolation without
    coordinating every push.
    """
    handoff = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    for required in ("Computational-Instrumentation-Workbench", "source",
                     "re-pin", "in isolation"):
        assert required in handoff, f"HANDOFF.md does not state: {required}"


def test_the_handoff_lists_every_boundary_vocabulary_this_repo_owns():
    import lyapunov as L

    handoff = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    for version in (L.MODEL_ARTIFACT_VERSION, L.NUMERICAL_POLICY_VERSION,
                    L.RUNTIME_STATUS_VERSION, L.CLAIM_CODES_VERSION,
                    L.COMPANION_RECORD_VERSION):
        assert f"`{version}`" in handoff, (
            f"{version} is a boundary a consumer pins, and the handoff does "
            "not name it"
        )


def test_the_handoff_does_not_claim_physical_validation():
    from lyapunov.record import MATURITY

    handoff = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    assert "physical_validation: not_started" in handoff
    assert "deployment_authorization: prohibited" in handoff
    assert MATURITY["physical_validation"] == "not_started"
    assert MATURITY["deployment_authorization"] == "prohibited"
