"""The workbench boundary receives data, preserves its identity, and fails closed."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

import lyapunov as L


ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "examples" / "models"


def declaration(name="continuous-affine"):
    return json.loads((MODELS / f"{name}.json").read_text(encoding="utf-8"))


def changed(path, value, *, name="continuous-affine"):
    data = declaration(name)
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return data


def loaded(data):
    return L.model_artifact_from_dict(L.seal_model_artifact(data))


def affine_declaration():
    """One parameter, two states; arithmetic is independently readable."""
    data = declaration()
    data["state"] = {
        "definition": "Dimensionless deviations from the zero equilibrium.",
        "coordinates": [{"name": "first", "unit": "1"}, {"name": "second", "unit": "1"}],
    }
    data["time"] = {"convention": "continuous", "sample_period_s": None}
    data["plant"] = {
        "kind": "affine", "A0": [[-2.0, 0.0], [0.0, -3.0]],
        "terms": [[[1.0, 0.0], [0.0, 0.0]]],
        "parameters": [{"name": "schedule", "unit": "1"}],
        "parameter_box": {"lower": [0.0], "upper": [1.0]},
        "rate_box": {"lower": [-0.5], "upper": [0.5]},
    }
    data["certificate"] = {"kind": "quadratic", "P": [[1.0, 0.0], [0.0, 1.0]]}
    data["policy"]["required_margin"] = 0.0
    data["policy"]["level"] = None
    return data


def replace_value(data, path, value):
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return data


@pytest.mark.parametrize("name", ["continuous-affine", "discrete-linear"])
def test_published_models_load_from_json_bytes_dict_and_path(name):
    path = MODELS / f"{name}.json"
    data = declaration(name)
    artifacts = [
        L.load_model_artifact(path),
        L.parse_model_artifact(path.read_text(encoding="utf-8")),
        L.parse_model_artifact(path.read_bytes()),
        L.model_artifact_from_dict(data),
    ]
    for artifact in artifacts:
        assert isinstance(artifact, L.ModelArtifact)
        assert artifact.to_dict() == data
        assert json.loads(artifact.to_json()) == data
        assert artifact.artifact_digest == data["artifact_digest"]
        assert L.parse_model_artifact(artifact.to_json()).to_dict() == data
        assert artifact.plant.dim == artifact.certificate.dim
        assert data["artifact_schema"] == L.MODEL_ARTIFACT_VERSION


def test_digest_is_stable_under_object_order_and_sealing_does_not_mutate_input():
    data = declaration()
    original = deepcopy(data)
    data.pop("artifact_digest")
    reversed_data = dict(reversed(list(data.items())))
    first = L.seal_model_artifact(data)
    second = L.seal_model_artifact(reversed_data)
    assert first["artifact_digest"] == second["artifact_digest"]
    assert "artifact_digest" not in data
    assert first == original


@pytest.mark.parametrize("field", ["model_id", "model_version"])
def test_model_identity_is_digest_bound(field):
    data = declaration()
    data[field] += "-changed"
    with pytest.raises(L.ModelArtifactError):
        L.model_artifact_from_dict(data)
    assert L.seal_model_artifact(data)["artifact_digest"] != declaration()["artifact_digest"]


def test_loaded_declaration_and_runtime_matrices_are_immutable():
    data = declaration()
    artifact = L.model_artifact_from_dict(data)
    saved = artifact.to_dict()
    data["model_id"] = "changed-by-caller"
    exported = artifact.to_dict()
    exported["model_id"] = "changed-by-reader"
    assert artifact.to_dict() == saved
    with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
        artifact.artifact_digest = "0" * 64
    matrix = artifact.plant.A0 if isinstance(artifact.plant, L.AffinePlant) else artifact.plant.A
    with pytest.raises(ValueError):
        matrix[0, 0] = 999.0


def test_schema_is_an_independent_copy_and_is_the_public_version():
    schema = L.model_artifact_schema()
    assert isinstance(schema, dict)
    assert schema["properties"]["artifact_schema"]["const"] == L.MODEL_ARTIFACT_VERSION
    schema.clear()
    assert L.model_artifact_schema()


def test_schema_pins_match_the_runtime_vocabulary_and_numerical_law():
    properties = L.model_artifact_schema()["$defs"]["policy"]["properties"]
    assert properties["numerical_policy"]["const"] == L.NUMERICAL_POLICY_VERSION
    assert properties["runtime_status_schema"]["const"] == L.RUNTIME_STATUS_VERSION
    assert properties["claim_codes_schema"]["const"] == L.CLAIM_CODES_VERSION


def test_generic_mapping_is_supported_but_nonstring_object_keys_are_refused():
    source = MappingProxyType(declaration())
    assert L.model_artifact_from_dict(source).to_dict() == dict(source)
    assert L.seal_model_artifact(source) == dict(source)
    data = declaration()
    data["estimator"][1] = "not-a-JSON-key"
    with pytest.raises(L.ModelArtifactError, match="keys must be strings"):
        L.seal_model_artifact(data)


@pytest.mark.parametrize("field", [
    "artifact_schema", "model_id", "model_version", "state", "time", "plant",
    "certificate", "policy", "estimator", "provenance", "claim_scope", "may_authorize",
])
def test_missing_required_declarations_are_refused(field):
    data = declaration()
    del data[field]
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(data)


@pytest.mark.parametrize("change", [
    {"artifact_schema": "model-artifact-v999"},
    {"claim_scope": "physical-stability"},
    {"may_authorize": True},
    {"unrecognized": "must not silently disappear"},
    {"model_id": ""},
    {"model_version": 1},
])
def test_unknown_versions_claims_and_fields_cannot_be_sealed(change):
    data = declaration()
    data.update(change)
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(data)


@pytest.mark.parametrize("digest", [None, "", "g" * 64, "0" * 63, "0" * 64])
def test_missing_malformed_or_mismatched_digest_is_refused(digest):
    data = declaration()
    if digest is None:
        data.pop("artifact_digest")
    else:
        data["artifact_digest"] = digest
    with pytest.raises(L.ModelArtifactError):
        L.model_artifact_from_dict(data)


@pytest.mark.parametrize("text", ["{", "null", "[]", '"model"', "1", "true", "", b"\xff"])
def test_invalid_json_and_nonobject_documents_are_refused(text):
    with pytest.raises(L.ModelArtifactError):
        L.parse_model_artifact(text)


def test_duplicate_keys_are_refused_at_every_object_depth():
    text = (MODELS / "continuous-affine.json").read_text(encoding="utf-8")
    root_duplicate = '{"model_id":"shadow",' + text.lstrip()[1:]
    nested_duplicate = text.replace('"policy": {', '"policy": {"level": null,', 1)
    for malformed in [root_duplicate, nested_duplicate]:
        with pytest.raises(L.ModelArtifactError):
            L.parse_model_artifact(malformed)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), object(), complex(1, 2), np.float64(1.0), np.int64(1), (1, 2), {1, 2}])
def test_non_json_values_cannot_enter_through_mapping(value):
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(changed(["model_id"], value))


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_nonfinite_json_numbers_are_refused(token):
    text = json.dumps(declaration()).replace('"may_authorize": false', f'"may_authorize": {token}')
    with pytest.raises(L.ModelArtifactError):
        L.parse_model_artifact(text)


@pytest.mark.parametrize("value", [None, [], 1, "text"])
def test_non_mapping_inputs_are_refused(value):
    for entrypoint in [L.seal_model_artifact, L.model_artifact_from_dict]:
        with pytest.raises(L.ModelArtifactError):
            entrypoint(value)


@pytest.mark.parametrize("value", [None, {}, 1])
def test_parser_requires_json_text_or_bytes(value):
    with pytest.raises(L.ModelArtifactError):
        L.parse_model_artifact(value)


def test_artifact_error_remains_a_value_error():
    assert issubclass(L.ModelArtifactError, ValueError)


@pytest.mark.parametrize("name", ["continuous-affine", "discrete-linear"])
def test_artifact_drives_the_existing_runtime_without_transcribing_matrices(name):
    artifact = L.load_model_artifact(MODELS / f"{name}.json")
    x = np.ones(artifact.plant.dim)
    kwargs = {}
    if isinstance(artifact.plant, L.AffinePlant):
        kwargs["theta"] = (artifact.plant.theta_min + artifact.plant.theta_max) / 2
        if artifact.plant.time == "continuous":
            kwargs["theta_dot"] = (artifact.plant.rate_min + artifact.plant.rate_max) / 2
    declared = artifact.verdict(x, **kwargs)
    direct = L.verdict(
        artifact.plant, artifact.certificate, x,
        required_margin=artifact.required_margin, level=artifact.level, **kwargs,
    )
    assert declared.code == direct.code
    assert declared.required_margin == direct.required_margin
    assert declared.margin == direct.margin
    assert declared.sample.value == direct.sample.value
    assert declared.sample.decrease == direct.sample.decrease
    np.testing.assert_array_equal(declared.sample.decrease_matrix, direct.sample.decrease_matrix)


def test_declared_margin_and_level_are_applied_and_cannot_be_overridden():
    data = affine_declaration()
    data["policy"]["required_margin"] = 4.0
    artifact = loaded(data)
    result = artifact.verdict([1.0, 0.0], theta=[0.5])
    assert result.code == L.MARGIN_LOW
    assert result.inequality_certified
    assert not result.meets_required_margin
    assert artifact.required_margin == 4.0
    assert artifact.level is None
    with pytest.raises(TypeError):
        artifact.verdict([1.0, 0.0], theta=[0.5], required_margin=0.0)
    data["policy"]["required_margin"] = 0.0
    data["policy"]["level"] = 0.5
    artifact = loaded(data)
    assert artifact.level == 0.5
    assert artifact.verdict([1.0, 0.0], theta=[0.5]).code == L.OUTSIDE_LEVEL_SET
    with pytest.raises(TypeError):
        artifact.verdict([1.0, 0.0], theta=[0.5], level=None)


def test_artifact_preserves_exact_closed_parameter_and_rate_boxes():
    artifact = loaded(affine_declaration())
    for theta in [0.0, 1.0]:
        assert artifact.verdict([1.0, 0.0], theta=[theta]).code == L.CERTIFIED_WITH_MARGIN
    for theta in [np.nextafter(0.0, -np.inf), np.nextafter(1.0, np.inf)]:
        assert artifact.verdict([1.0, 0.0], theta=[theta]).code == L.OUTSIDE_PARAMETER_BOX
    assert artifact.verdict([1.0, 0.0], theta=[0.0], theta_dot=[0.5]).code == L.CERTIFIED_WITH_MARGIN
    assert artifact.verdict([1.0, 0.0], theta=[0.0], theta_dot=[np.nextafter(0.5, np.inf)]).code == L.OUTSIDE_PARAMETER_BOX


def test_continuous_affine_certificate_includes_parameter_rate():
    data = affine_declaration()
    data["certificate"] = {
        "kind": "affine", "P0": [[1.0, 0.0], [0.0, 1.0]],
        "terms": [[[1.0, 0.0], [0.0, 0.0]]],
    }
    artifact = loaded(data)
    result = artifact.verdict([1.0, 0.0], theta=[0.5], theta_dot=[0.25])
    assert result.code == L.CERTIFIED_WITH_MARGIN
    assert result.sample.value == 1.5
    assert result.sample.decrease == -4.25
    np.testing.assert_array_equal(result.sample.P_rate, [[0.25, 0.0], [0.0, 0.0]])


def test_affine_P0_need_not_be_positive_outside_its_declared_parameter_values():
    data = affine_declaration()
    data["plant"]["parameter_box"] = {"lower": [1.0], "upper": [1.5]}
    data["certificate"] = {
        "kind": "affine", "P0": [[-1.0, 0.0], [0.0, -1.0]],
        "terms": [[[2.0, 0.0], [0.0, 2.0]]],
    }
    artifact = loaded(data)
    assert artifact.verdict([1.0, 0.0], theta=[1.0], theta_dot=[0.0]).code == L.CERTIFIED_WITH_MARGIN


def test_discrete_affine_plant_with_common_quadratic_is_supported():
    data = affine_declaration()
    data["time"] = {"convention": "discrete", "sample_period_s": 0.01}
    data["plant"]["A0"] = [[0.25, 0.0], [0.0, 0.25]]
    data["plant"]["terms"] = [[[0.25, 0.0], [0.0, 0.0]]]
    data["plant"]["rate_box"] = None
    artifact = loaded(data)
    result = artifact.verdict([1.0, 0.0], theta=[1.0])
    assert result.code == L.CERTIFIED_WITH_MARGIN
    assert result.sample.decrease == -0.75
    assert result.sample.P_rate is None


@pytest.mark.parametrize("convention", ["continuous", "discrete"])
def test_linear_models_cannot_accept_an_undeclared_parameter_rate(convention):
    data = affine_declaration()
    data["plant"] = {"kind": "linear", "A": [[-0.5, 0.0], [0.0, -0.5]]}
    data["time"] = {"convention": convention, "sample_period_s": 0.01}
    artifact = loaded(data)
    with pytest.raises(ValueError, match="theta_dot requires"):
        artifact.verdict([1.0, 0.0], theta_dot=[0.0])


def test_discrete_affine_model_rejects_rates_even_when_the_vector_is_empty():
    data = affine_declaration()
    data["time"] = {"convention": "discrete", "sample_period_s": 0.01}
    data["plant"]["rate_box"] = None
    artifact = loaded(data)
    with pytest.raises(ValueError, match="theta_dot requires"):
        artifact.verdict([1.0, 0.0], theta=[0.0], theta_dot=[])


def test_raw_near_symmetric_P_stays_digest_bound_while_runtime_uses_kernel_symmetry():
    data = affine_declaration()
    raw = [[1.0, 1e-13], [0.0, 1.0]]
    data["certificate"]["P"] = raw
    artifact = loaded(data)
    assert artifact.to_dict()["certificate"]["P"] == raw
    np.testing.assert_array_equal(artifact.certificate.P, [[1.0, 5e-14], [5e-14, 1.0]])
    assert L.parse_model_artifact(artifact.to_json()).artifact_digest == artifact.artifact_digest


@pytest.mark.parametrize("path,value", [
    (["plant", "A0"], [[-1.0, 0.0]]),
    (["plant", "A0"], [[-1.0], [0.0, -1.0]]),
    (["plant", "terms"], [[[-1.0]]]),
    (["plant", "parameters"], [{"name": "a", "unit": "1"}, {"name": "b", "unit": "1"}]),
    (["plant", "parameter_box", "lower"], [0.0, 0.0]),
    (["plant", "parameter_box", "upper"], [-0.1]),
    (["plant", "rate_box", "lower"], [0.0, 0.0]),
    (["plant", "rate_box", "upper"], [-0.6]),
    (["certificate", "P"], [[1.0]]),
    (["certificate", "P"], [[1.0, 0.1], [0.0, 1.0]]),
    (["certificate", "P"], [[-1.0, 0.0], [0.0, 1.0]]),
    (["state", "coordinates"], [{"name": "x", "unit": "1"}]),
    (["state", "coordinates"], [{"name": "x", "unit": "1"}, {"name": "x", "unit": "1"}]),
])
def test_dimension_symmetry_positivity_and_box_consistency_are_checked(path, value):
    data = replace_value(affine_declaration(), path, value)
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(data)


def test_parameter_names_must_be_unique_even_with_matching_shapes():
    data = affine_declaration()
    plant = data["plant"]
    plant["terms"] *= 2
    plant["parameters"] *= 2
    for box in [plant["parameter_box"], plant["rate_box"]]:
        box["lower"] *= 2
        box["upper"] *= 2
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(data)


@pytest.mark.parametrize("path,value", [
    (["plant", "A0", 0, 0], True),
    (["plant", "A0", 0, 0], "-2.0"),
    (["plant", "A0", 0, 0], 10**400),
    (["plant", "rate_box"], None),
    (["time", "convention"], "sampled"),
    (["time", "sample_period_s"], 0),
    (["time", "sample_period_s"], -0.1),
    (["time", "sample_period_s"], True),
    (["state", "coordinates", 0, "unit"], ""),
    (["state", "definition"], "  "),
    (["policy", "required_margin"], -0.1),
    (["policy", "required_margin"], True),
    (["policy", "required_margin"], "0.1"),
    (["policy", "level"], float("inf")),
    (["policy", "level"], True),
    (["policy", "numerical_policy"], "float64-decrease-v999"),
    (["policy", "runtime_status_schema"], "runtime-status-v999"),
    (["policy", "claim_codes_schema"], "claim-codes-v999"),
    (["policy", "margin_derivation", "quantity"], "scalar-delta-v"),
    (["policy", "margin_derivation", "description"], ""),
    (["policy", "margin_derivation", "evidence_digest"], "source"),
    (["estimator", "identity"], ""),
    (["estimator", "configuration_digest"], "0" * 63),
    (["provenance", "model_data_digest"], None),
    (["plant", "jacobian_function"], "do_not_execute"),
    (["policy", "tolerance_override"], 100.0),
])
def test_strict_nested_contract_refuses_ambiguous_or_unsupported_declarations(path, value):
    data = replace_value(affine_declaration(), path, value)
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(data)


@pytest.mark.parametrize("case", ["discrete-affine-certificate", "discrete-rates", "discrete-missing-period", "linear-affine-certificate", "certificate-parameter-count", "certificate-term-shape"])
def test_unsupported_temporal_and_certificate_combinations_are_refused(case):
    data = affine_declaration()
    if case.startswith("discrete"):
        data["time"] = {"convention": "discrete", "sample_period_s": 0.01}
        data["plant"]["rate_box"] = None
    if case in {"discrete-affine-certificate", "linear-affine-certificate", "certificate-parameter-count", "certificate-term-shape"}:
        data["certificate"] = {
            "kind": "affine", "P0": [[1.0, 0.0], [0.0, 1.0]],
            "terms": [[[1.0, 0.0], [0.0, 0.0]]],
        }
    if case == "discrete-rates":
        data["plant"]["rate_box"] = {"lower": [0.0], "upper": [0.0]}
    elif case == "discrete-missing-period":
        data["time"]["sample_period_s"] = None
    elif case == "linear-affine-certificate":
        data["plant"] = {"kind": "linear", "A": [[-1.0, 0.0], [0.0, -1.0]]}
    elif case == "certificate-parameter-count":
        data["certificate"]["terms"] *= 2
    elif case == "certificate-term-shape":
        data["certificate"]["terms"] = [[[1.0]]]
    with pytest.raises(L.ModelArtifactError):
        L.seal_model_artifact(data)


@pytest.mark.parametrize("path,value", [
    (["state", "coordinates", 0, "unit"], "mm"),
    (["time", "sample_period_s"], 0.002),
    (["policy", "margin_derivation", "description"], "A new derivation."),
    (["estimator", "version"], "new-estimator-version"),
    (["estimator", "configuration_digest"], "1" * 64),
    (["provenance", "model_data_digest"], "2" * 64),
    (["provenance", "construction_report_digest"], "3" * 64),
])
def test_semantic_metadata_is_part_of_the_bound_model_identity(path, value):
    data = affine_declaration()
    original = L.seal_model_artifact(data)
    data = replace_value(deepcopy(original), path, value)
    with pytest.raises(L.ModelArtifactError):
        L.model_artifact_from_dict(data)
    assert L.seal_model_artifact(data)["artifact_digest"] != original["artifact_digest"]


@pytest.mark.parametrize("location", ["matrix", "parameter_box", "rate_box"])
@pytest.mark.parametrize("value", [2**53 + 1, -(2**53 + 1)])
def test_inexact_integer_inputs_cannot_silently_change_the_declared_model(location, value):
    data = affine_declaration()
    if location == "matrix":
        data["plant"]["A0"][0][0] = value
    else:
        # Rounding a singleton interval could admit a float strictly outside
        # the declared exact interval, even though both ends are finite.
        data["plant"][location] = {"lower": [value], "upper": [value]}
    with pytest.raises(L.ModelArtifactError, match="exactly representable"):
        L.seal_model_artifact(data)
    with pytest.raises(L.ModelArtifactError, match="exactly representable"):
        L.parse_model_artifact(json.dumps(data))


@pytest.mark.parametrize("location", ["matrix", "parameter_box", "rate_box"])
@pytest.mark.parametrize("value", [2**53, 2**54])
def test_exactly_representable_large_integers_remain_valid(location, value):
    data = affine_declaration()
    if location == "matrix":
        data["plant"]["A0"][0][0] = value
    else:
        data["plant"][location] = {"lower": [value], "upper": [value]}
    artifact = loaded(data)
    assert L.parse_model_artifact(artifact.to_json()).to_dict() == artifact.to_dict()
    if location == "matrix":
        assert int(artifact.plant.A0[0, 0]) == value
    elif location == "parameter_box":
        assert int(artifact.plant.theta_min[0]) == value
        assert int(artifact.plant.theta_max[0]) == value
    else:
        assert int(artifact.plant.rate_min[0]) == value
        assert int(artifact.plant.rate_max[0]) == value


def json_with_matrix_number(data, literal):
    data = deepcopy(data)
    data["plant"]["A0"][0][0] = "__numeric_literal__"
    return json.dumps(data).replace('"__numeric_literal__"', literal)


@pytest.mark.parametrize("literal", ["1e-999", "-1e-999"])
def test_json_decimal_underflow_cannot_erase_a_nonzero_model_entry(literal):
    data = affine_declaration()
    data["plant"]["A0"][0][0] = float(literal)
    # Bind the wrongly rounded zero deliberately: digest checking alone
    # cannot detect the semantic loss that occurred while parsing JSON.
    rounded = L.seal_model_artifact(data)
    with pytest.raises(L.ModelArtifactError, match="underflow"):
        L.parse_model_artifact(json_with_matrix_number(rounded, literal))


@pytest.mark.parametrize("literal", ["0e-999", "-0e-999", "0.0e999", "-0.0e999", "5e-324", "-5e-324"])
def test_json_exponent_zero_and_smallest_subnormal_values_are_preserved(literal):
    data = affine_declaration()
    value = float(literal)
    data["plant"]["A0"][0][0] = value
    sealed = L.seal_model_artifact(data)
    artifact = L.parse_model_artifact(json_with_matrix_number(sealed, literal))
    assert artifact.plant.A0[0, 0] == value
    assert np.signbit(artifact.plant.A0[0, 0]) == np.signbit(value)
    assert artifact.to_dict() == sealed
