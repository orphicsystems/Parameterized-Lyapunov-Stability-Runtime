"""A host receives a model as data and binds the same policy and identity."""

from __future__ import annotations

import json
from pathlib import Path
import runpy
import sys

import pytest

import lyapunov as L


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "consumer" / "model_artifact_monitor.py"
MODELS = ROOT / "examples" / "models"


@pytest.fixture
def consume(monkeypatch, capsys):
    def run(*args, exit_code=0):
        monkeypatch.chdir(ROOT)
        monkeypatch.setattr(sys, "argv", [str(SCRIPT), *map(str, args)])
        with pytest.raises(SystemExit) as stopped:
            runpy.run_path(str(SCRIPT), run_name="__main__")
        output = capsys.readouterr()
        assert stopped.value.code == exit_code, output.err
        if exit_code:
            assert not output.out
            assert output.err
            return None
        assert not output.err
        return json.loads(output.out)
    return run


def write_model(tmp_path, edit, name="continuous-affine"):
    declared = json.loads((MODELS / f"{name}.json").read_text(encoding="utf-8"))
    edit(declared)
    path = tmp_path / "model.json"
    path.write_text(json.dumps(L.seal_model_artifact(declared)), encoding="utf-8")
    return path


def test_default_consumer_binds_model_and_preserves_restrictions(consume):
    record = consume()
    artifact = L.load_model_artifact(MODELS / "continuous-affine.json")
    assert L.verify_record(record)
    assert record["record_kind"] == "model-artifact-evaluation"
    assert record["artifact_digest"] == artifact.artifact_digest
    assert record["artifact_schema"] == L.MODEL_ARTIFACT_VERSION
    assert record["runtime_status_schema"] == L.RUNTIME_STATUS_VERSION
    assert record["sample"] == {"x": [0.1, 0.1], "theta": [0.0], "theta_dot": [0.0]}
    assert record["required_margin"] == artifact.required_margin
    assert record["level"] == artifact.level
    assert record["code"] == L.CERTIFIED_WITH_MARGIN
    assert record["inequality_certified"] is True
    assert record["meets_required_margin"] is True
    assert record["operationally_acceptable"] is True
    assert record["claim_scope"] == "computational-integrity-only"
    assert record["may_authorize"] is False
    assert record["confirmed_out_of_development"] is False
    assert record["maturity"]["physical_validation"] == "not_started"
    assert record["maturity"]["deployment_authorization"] == "prohibited"
    assert record["proof_status"] == "NOT_CHECKED"
    record["artifact_digest"] = "0" * 64
    assert not L.verify_record(record)


def test_discrete_consumer_receives_explicit_state(consume):
    record = consume(MODELS / "discrete-linear.json", "--state", "[0.25, -0.5]")
    assert record["sample"] == {"x": [0.25, -0.5], "theta": None, "theta_dot": None}
    assert record["code"] == L.CERTIFIED_WITH_MARGIN


def test_declared_margin_is_applied_not_dropped(consume, tmp_path):
    path = write_model(tmp_path, lambda d: d["policy"].update(required_margin=10.0))
    record = consume(path, "--state", "[0.1, 0.2]", "--theta", "[0.5]",
                     "--theta-dot", "[0.1]")
    assert record["code"] == L.MARGIN_LOW
    assert record["required_margin"] == 10.0
    assert record["inequality_certified"] is True
    assert record["meets_required_margin"] is False
    assert record["operationally_acceptable"] is False
    assert record["sample"] == {"x": [0.1, 0.2], "theta": [0.5], "theta_dot": [0.1]}


def test_default_rates_stay_in_declared_box(consume, tmp_path):
    path = write_model(tmp_path, lambda d: d["plant"].update(
        rate_box={"lower": [0.1], "upper": [0.2]}))
    record = consume(path)
    assert record["sample"]["theta_dot"] == pytest.approx([0.15])


@pytest.mark.parametrize("lower,upper,expected", [
    (5e-324, 5e-324, 5e-324),
    (-5e-324, -5e-324, -5e-324),
    (-sys.float_info.max, sys.float_info.max, 0.0),
])
def test_default_parameter_stays_in_extreme_box(consume, tmp_path, lower, upper, expected):
    path = write_model(tmp_path, lambda d: d["plant"].update(
        parameter_box={"lower": [lower], "upper": [upper]}))
    record = consume(path)
    assert record["sample"]["theta"] == [expected]
    assert record["code"] == L.CERTIFIED_WITH_MARGIN


def test_numerical_refusal_and_certificate_violation_are_distinct(consume, tmp_path):
    def linear_continuous(d, matrix):
        d["time"] = {"convention": "continuous", "sample_period_s": None}
        d["plant"]["A"] = matrix
    inconclusive = write_model(tmp_path, lambda d: linear_continuous(
        d, [[-1e-17, 1.0], [-1.0, -1e-17]]), name="discrete-linear")
    refused = consume(inconclusive, "--state", "[1, 0]")
    violation = write_model(tmp_path, lambda d: linear_continuous(
        d, [[1.0, 0.0], [0.0, 1.0]]), name="discrete-linear")
    failed = consume(violation, "--state", "[1, 0]")
    assert refused["code"] == L.NUMERICAL_INCONCLUSIVE
    assert refused["presentation_category"] == "numerical_refusal"
    assert failed["code"] == L.NOT_CERTIFIED
    assert failed["presentation_category"] == "certificate_violation"
    for record in (refused, failed):
        assert record["inequality_certified"] is False
        assert record["meets_required_margin"] is False
        assert record["operationally_acceptable"] is False
        assert L.verify_record(record)


def test_parameter_box_refusal_retains_input_and_has_no_diagnostics(consume):
    record = consume("--theta", "[2]")
    assert record["code"] == L.OUTSIDE_PARAMETER_BOX
    assert record["sample"]["theta"] == [2.0]
    assert record["diagnostics"] is None
    assert record["presentation_category"] == "outside_declared_domain"


def test_large_state_has_strict_json_and_scaled_diagnostics(consume):
    record = consume("--state", "[1e200, -1e200]")
    assert record["code"] == L.OUTSIDE_LEVEL_SET
    assert record["inequality_certified"] is True
    assert record["meets_required_margin"] is True
    assert record["operationally_acceptable"] is False
    assert record["diagnostics"]["value_out_of_range"] is True
    assert record["diagnostics"]["value"] is None
    assert record["diagnostics"]["decrease"] is None
    assert record["diagnostics"]["state_scale_exponent"] > 0
    assert L.verify_record(record)
    json.dumps(record, allow_nan=False)


def test_consumer_verifies_received_digest_instead_of_resealing(consume, tmp_path):
    data = json.loads((MODELS / "continuous-affine.json").read_text(encoding="utf-8"))
    data["policy"]["required_margin"] = 0.0
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    consume(path, exit_code=2)


@pytest.mark.parametrize("state", ["[]", "[0.1]", "[true, 1]", "[NaN, 1]",
                                  "[1e400, 1]", '["1", 1]', "[[1], [2]]", "null"])
def test_bad_samples_are_cli_errors_not_runtime_verdicts(consume, state):
    consume("--state", state, exit_code=2)


@pytest.mark.parametrize("flag", ["--theta", "--theta-dot"])
def test_linear_model_rejects_parameter_inputs(consume, flag):
    consume(MODELS / "discrete-linear.json", flag, "[0]", exit_code=2)


def test_presentation_mapping_covers_public_vocabulary():
    namespace = runpy.run_path(str(SCRIPT))
    assert set(namespace["PRESENTATION_CATEGORIES"]) == set(L.RUNTIME_STATUSES)
