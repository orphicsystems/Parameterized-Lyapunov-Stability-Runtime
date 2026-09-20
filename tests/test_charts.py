from __future__ import annotations

import numpy as np
import pytest

from lyapunov.charts import LinearChart
from lyapunov.checks import check_chart_invariance
from lyapunov.equation import certificate_for_plant
from lyapunov.reference_plants import hurwitz2


def test_value_and_decrease_are_chart_invariant():
    plant = hurwitz2()
    cert = certificate_for_plant(plant)
    chart = LinearChart.scale([1000.0, 0.01], name="milli")
    check_chart_invariance(plant, cert, chart, [0.3, -1.1]).raise_for_failure()


def test_frobenius_of_P_is_not_invariant():
    plant = hurwitz2()
    cert = certificate_for_plant(plant)
    chart = LinearChart.scale([1000.0, 0.01], name="milli")
    from lyapunov.charts import push_certificate

    pushed = push_certificate(cert, chart)
    assert not np.isclose(
        np.linalg.norm(cert.P, "fro"),
        np.linalg.norm(pushed.P, "fro"),
    )


def test_offset_free_first_release():
    with pytest.raises(ValueError):
        LinearChart(name="bad", T=np.ones((2, 3)))


def test_a_refused_pushforward_names_the_pushed_matrix_not_the_declared_one():
    """Which P failed matters to whoever has to act on the refusal.

    ``push_certificate`` checks the congruence itself rather than leaving it
    to the certificate constructor downstream, so the message says ``P'``.
    A monitor told only "P must be positive definite" would go and inspect
    the certificate it declared, which is not the matrix that failed.
    """
    import numpy as np
    import pytest

    from lyapunov.charts import LinearChart, push_certificate
    from lyapunov.equation import solve_lyapunov
    from lyapunov.reference_plants import hurwitz2

    angle = 0.3
    rotation = np.array(
        [[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]
    )
    chart = LinearChart(name="rotated-1e12", T=rotation @ np.diag([1e-6, 1e6]))
    plant = hurwitz2()
    cert = solve_lyapunov(plant.A, time=plant.time)
    with pytest.raises(ValueError) as caught:
        push_certificate(cert, chart)
    assert "P'" in str(caught.value), (
        f"the refusal must name the pushed matrix; got {caught.value}"
    )


def test_a_mild_chart_preserves_the_conclusion_and_a_spreading_one_may_not():
    """The deterministic witness for the chart-conclusion law.

    A congruence preserves inertia exactly in real arithmetic, so the SIGN of
    the decrease cannot change. How well float64 can RESOLVE that sign can:
    ``P' = T^-T P T^-1`` spreads the spectrum of ``M``, and the resolution
    floor scales with ``max|M'|`` while the smallest eigenvalue need not move
    at all. So a chart may cost a certificate its resolvability. It may never
    invert the conclusion.

    ``tools/property_sweep.py`` covers the scales and condition numbers this
    single case cannot; this fixture is the witness.
    """
    import numpy as np

    from lyapunov.certificates import quadratic
    from lyapunov.charts import LinearChart, push_certificate, push_plant
    from lyapunov.plants import constant_plant
    from lyapunov.runtime import verdict

    CERTIFYING = {"CERTIFIED_WITH_MARGIN", "MARGIN_LOW"}
    cert = quadratic(np.diag([2.0, 1.0]), name="P")
    x = np.array([0.7, -0.3])

    # a mild, well aligned chart: the conclusion is preserved exactly
    stable = constant_plant(np.diag([-1.0, -2.0]), name="stable")
    mild = LinearChart(name="mild", T=np.array([[1.0, 0.25], [-0.1, 1.0]]))
    before = verdict(stable, cert, x)
    after = verdict(push_plant(stable, mild), push_certificate(cert, mild), mild.T @ x)
    assert before.code == after.code == "CERTIFIED_WITH_MARGIN"

    # a violation stays a violation, and never becomes a certificate
    violating = constant_plant(np.diag([-1.0, 0.5]), name="violating")
    growing = np.array([0.0, 1.0])
    here = verdict(violating, cert, growing)
    there = verdict(push_plant(violating, mild), push_certificate(cert, mild),
                    mild.T @ growing)
    assert here.code == "NOT_CERTIFIED"
    assert there.code not in CERTIFYING, "a chart must not manufacture a certificate"

    # a spectrum-spreading chart may cost resolvability -- that is allowed,
    # and it must still not invert
    spreading = LinearChart(name="spreading", T=np.diag([1.0, 1e-4]))
    pushed = verdict(push_plant(stable, spreading), push_certificate(cert, spreading),
                     spreading.T @ x)
    assert pushed.code != "NOT_CERTIFIED", "inertia is preserved; the sign cannot flip"
