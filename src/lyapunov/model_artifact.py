"""Versioned declarations at the workbench boundary; no model formation.

Schema validation happens once when loading. Evaluation uses the same
plant, certificate and verdict engine as the object-based public API.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from importlib.resources import files
import json
import math
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, ValidationError
import numpy as np
from numpy.typing import ArrayLike

from .certificates import Certificate, affine_quadratic, quadratic
from .constitution import NUMERICAL_POLICY_VERSION
from .plants import AffinePlant, Plant, affine_box_plant, constant_plant
from .runtime import Verdict, verdict

MODEL_ARTIFACT_VERSION = "model-artifact-v1"


class ModelArtifactError(ValueError):
    """An invalid, unsupported or digest-mismatched model declaration."""


def model_artifact_schema() -> dict[str, Any]:
    """Return an independent copy of the packaged JSON Schema."""
    return json.loads(
        files("lyapunov").joinpath("schemas/model-artifact-v1.schema.json")
        .read_text(encoding="utf-8")
    )


def _json_value(value: Any) -> Any:
    """Copy JSON data without coercing Python objects or nonfinite numbers."""
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise ModelArtifactError("JSON object keys must be strings")
        return {key: _json_value(item) for key, item in value.items()}
    if type(value) is list:
        return [_json_value(item) for item in value]
    if type(value) in (int, float):
        try:
            finite = math.isfinite(float(value))
        except OverflowError:
            finite = False
        if not finite:
            raise ModelArtifactError("numbers must be finite in float64")
        if type(value) is int and int(float(value)) != value:
            raise ModelArtifactError("integer must be exactly representable in float64")
        return value
    if value is None or type(value) in (str, bool):
        return value
    raise ModelArtifactError(f"expected JSON data, got {type(value).__name__}")


def _encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False)


def _digest(document: Mapping[str, Any]) -> str:
    body = {key: value for key, value in document.items()
            if key != "artifact_digest"}
    return sha256(_encode(body).encode("ascii")).hexdigest()


def _matrix(value: list[list[float]], dim: int, name: str) -> None:
    if len(value) != dim or any(len(row) != dim for row in value):
        raise ModelArtifactError(f"{name} must be {dim} by {dim} in state order")


def _unique(coordinates: list[dict[str, Any]], name: str) -> None:
    names = [item["name"] for item in coordinates]
    if len(set(names)) != len(names):
        raise ModelArtifactError(f"{name} names must be unique")


def _box(box: dict[str, Any], count: int, name: str) -> None:
    if len(box["lower"]) != count or len(box["upper"]) != count:
        raise ModelArtifactError(f"{name} bounds must match parameter count")
    if any(lo > hi for lo, hi in zip(box["lower"], box["upper"], strict=True)):
        raise ModelArtifactError(f"{name} lower bound exceeds upper bound")


def _construct(document: dict[str, Any]) -> tuple[Plant, Certificate]:
    """Check relationships JSON Schema cannot express, then use the kernel."""
    state = document["state"]["coordinates"]
    dim = len(state)
    _unique(state, "state")
    time = document["time"]["convention"]
    p = document["plant"]
    c = document["certificate"]
    if p["kind"] == "linear":
        _matrix(p["A"], dim, "A")
        plant = constant_plant(p["A"], name=document["model_id"], time=time)
    else:
        _matrix(p["A0"], dim, "A0")
        count = len(p["parameters"])
        _unique(p["parameters"], "parameter")
        if len(p["terms"]) != count:
            raise ModelArtifactError("A_i count must match parameter count")
        for term in p["terms"]:
            _matrix(term, dim, "A_i")
        _box(p["parameter_box"], count, "parameter_box")
        rate = p["rate_box"]
        if time == "continuous":
            _box(rate, count, "rate_box")
        plant = affine_box_plant(
            p["A0"], p["terms"], p["parameter_box"]["lower"],
            p["parameter_box"]["upper"], name=document["model_id"], time=time,
            rate_min=None if rate is None else rate["lower"],
            rate_max=None if rate is None else rate["upper"],
            parameter_names=tuple(item["name"] for item in p["parameters"]),
        )
    if c["kind"] == "quadratic":
        _matrix(c["P"], dim, "P")
        certificate = quadratic(c["P"])
    else:
        _matrix(c["P0"], dim, "P0")
        if len(c["terms"]) != len(p["parameters"]):
            raise ModelArtifactError("P_i count must match parameter count")
        for term in c["terms"]:
            _matrix(term, dim, "P_i")
        certificate = affine_quadratic(c["P0"], c["terms"])
    return plant, certificate


@dataclass(frozen=True, init=False)
class ModelArtifact:
    """An immutable declaration and its validated runtime objects.

    Metadata describes what the issuer declared, not what a host verified.
    Affine P still checks positivity at each evaluation, not across a box.
    """

    _json: str
    plant: Plant
    certificate: Certificate
    artifact_digest: str
    required_margin: float
    level: float | None

    def __init__(self, document: Mapping[str, Any]) -> None:
        data = _json_value(document)
        try:
            Draft202012Validator(model_artifact_schema()).validate(data)
        except ValidationError as exc:
            path = ".".join(str(part) for part in exc.absolute_path) or "$"
            raise ModelArtifactError(f"{path}: {exc.message}") from exc
        if data["artifact_digest"] != _digest(data):
            raise ModelArtifactError("artifact_digest does not match the declaration")
        try:
            plant, certificate = _construct(data)
        except (ValueError, np.linalg.LinAlgError) as exc:
            raise ModelArtifactError(str(exc)) from exc
        object.__setattr__(self, "_json", _encode(data))
        object.__setattr__(self, "plant", plant)
        object.__setattr__(self, "certificate", certificate)
        object.__setattr__(self, "artifact_digest", data["artifact_digest"])
        object.__setattr__(self, "required_margin", float(data["policy"]["required_margin"]))
        object.__setattr__(self, "level", data["policy"]["level"])

    def to_dict(self) -> dict[str, Any]:
        """Return a detached copy; edits cannot alter the loaded declaration."""
        return json.loads(self._json)

    def to_json(self) -> str:
        """Serialize the declaration with its digest, without any host paths."""
        return self._json

    def verdict(self, x: ArrayLike, *, theta: ArrayLike | None = None,
                theta_dot: ArrayLike | None = None) -> Verdict:
        """Evaluate with the bound level and margin; no policy overrides."""
        if theta_dot is not None and (
            self.plant.time != "continuous" or not isinstance(self.plant, AffinePlant)
        ):
            raise ValueError("theta_dot requires a continuous affine plant")
        return verdict(self.plant, self.certificate, x, theta=theta,
                       theta_dot=theta_dot, required_margin=self.required_margin,
                       level=self.level)


def seal_model_artifact(document: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and hash an issuer's JSON declaration, without synthesizing it.

    This recomputes the digest intentionally. Use a loader to verify a
    received artifact; sealing is authoring, not integrity verification.
    """
    data = _json_value(document)
    if not isinstance(data, dict):
        raise ModelArtifactError("a model artifact must be a JSON object")
    data["artifact_digest"] = _digest(data)
    return ModelArtifact(data).to_dict()


def model_artifact_from_dict(document: Mapping[str, Any]) -> ModelArtifact:
    """Validate a complete declaration and verify its bound digest."""
    return ModelArtifact(document)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ModelArtifactError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ModelArtifactError(f"nonfinite JSON number: {value}")


def _parse_float(value: str) -> float:
    number = float(value)
    if number == 0.0 and Decimal(value) != 0:
        raise ModelArtifactError("nonzero JSON number underflows float64")
    return number


def parse_model_artifact(source: str | bytes) -> ModelArtifact:
    """Parse JSON data only, refusing duplicate keys and nonfinite numbers."""
    try:
        data = json.loads(source, object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant, parse_float=_parse_float)
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ModelArtifactError(str(exc)) from exc
    return ModelArtifact(data)


def load_model_artifact(path: str | Path) -> ModelArtifact:
    """Load a local JSON file. No URL fetching, code loading or model formation."""
    return parse_model_artifact(Path(path).read_bytes())
