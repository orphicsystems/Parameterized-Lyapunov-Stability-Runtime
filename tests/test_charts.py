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
