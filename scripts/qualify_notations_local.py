"""Run the pinned Notations PLSR gate beside its privately owned provider.

No cross-repository credential or public copy of provider source is required.
Checkout authorization belongs to Actions. This driver does not mint tokens.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

TERMINAL_REVISION = "9f60b8333d299afa1631e002bc48cdca7265b9d6"
PROVIDER_REVISION = "19ea6967060166ba09db6cd4563bd87bd6b3d196"
TEST_FILES = ("test_plsr.py", "test_plsr_engine.py")


def main() -> None:
    workspace = Path(os.environ["GITHUB_WORKSPACE"]).resolve()
    terminal, provider = workspace / "terminal", workspace / "provider"
    output = workspace / "results/notations-local"
    output.mkdir(parents=True, exist_ok=False)
    report = {"scope": "installed_plsr_integration", "status": "started",
              "terminal_revision": TERMINAL_REVISION, "provider_revision": PROVIDER_REVISION,
              "credential_mode": "same_repository_checkout", "cryptographic_verification": "not_performed",
              "physical_validation": "not_performed", "admission": "not_performed"}
    env = dict(os.environ)
    for key in ("PYTHONPATH", "PYTEST_ADDOPTS", "PYTEST_PLUGINS", "GITHUB_TOKEN", "GH_TOKEN", "CIW_PROVIDER_READ_TOKEN"):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    sys.path.insert(0, str(terminal / "src"))
    from ciw.provider_checkouts import validate_checkout

    def call(command: list[str], log: str, cwd: Path, timeout: int = 600) -> str:
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout, check=False)
        (output / log).write_text(result.stdout + result.stderr, encoding="utf-8")
        print(f"{log}: exit {result.returncode}", flush=True)
        if result.returncode:
            print((result.stdout + result.stderr)[-12000:], flush=True)
            raise RuntimeError(f"Gate command failed: {log}")
        return result.stdout

    try:
        validate_checkout(terminal, TERMINAL_REVISION)
        validate_checkout(provider, PROVIDER_REVISION)
        with tempfile.TemporaryDirectory(prefix="notations-plsr-local-") as directory:
            temporary = Path(directory)
            for name, source in (("terminal", terminal), ("provider", provider)):
                shutil.copytree(source, temporary / name, ignore=shutil.ignore_patterns(".git", "__pycache__"))
            wheels = output / "wheels"
            for name in ("terminal", "provider"):
                call([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
                      str(temporary / name), "-w", str(wheels)], f"build-{name}.txt", temporary)
            wheel_paths = sorted(wheels.glob("*.whl"))
            if len(wheel_paths) != 2:
                raise RuntimeError("Require exactly two freshly built wheels")
            environment = temporary / "environment"
            call([sys.executable, "-m", "venv", str(environment)], "venv.txt", temporary)
            python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            call([str(python), "-m", "pip", "install", *map(str, wheel_paths),
                  "pytest==9.0.2"], "install.txt", temporary)
            work = temporary / "installed-check"
            (work / "tests").mkdir(parents=True)
            for filename in TEST_FILES:
                shutil.copyfile(terminal / "tests" / filename, work / "tests" / filename)
            shutil.copytree(terminal / "examples", work / "examples")
            probe = "import ciw,lyapunov,sys; from pathlib import Path; assert all(Path(m.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()) for m in (ciw,lyapunov)); print(ciw.__file__); print(lyapunov.__file__)"
            call([str(python), "-I", "-c", probe], "installed-imports.txt", work)
            call([str(python), "-m", "pip", "freeze"], "environment.txt", work)
            command = [str(python), "-I", "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", "tests"]
            collected = call([*command, "--collect-only"], "collection.txt", work)
            expected = {line.strip() for line in collected.splitlines() if line.startswith("tests/") and "::" in line}
            if not expected or any(not any(name.startswith(f"tests/{f}::") for name in expected) for f in TEST_FILES):
                raise RuntimeError("Both complete pinned test modules must collect")
            call([*command, "--junitxml", str(output / "tests.xml")], "tests.txt", work, 1200)
            cases = list(ET.parse(output / "tests.xml").getroot().iter("testcase"))
            actual = {case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "") for case in cases}
            if actual != expected or len(cases) != len(expected) or any(case.find(tag) is not None for case in cases for tag in ("skipped", "failure", "error")):
                raise RuntimeError("Require every collected case exactly once, with zero skips/errors/failures")
            call([str(python), "-I", str(terminal / "scripts/check_plsr_installed.py")], "installed-cli-replay.txt", work)
            report["tests_passed"] = len(cases)
            report["wheel_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in wheel_paths}
        validate_checkout(terminal, TERMINAL_REVISION)
        validate_checkout(provider, PROVIDER_REVISION)
        report["status"] = "passed"
    except Exception as exc:
        report.update(status="failed", failure_type=type(exc).__name__, failure=str(exc))
        raise
    finally:
        (output / "qualification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
