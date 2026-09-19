"""Small declared plants used by the first-release examples and tests."""

from __future__ import annotations

import numpy as np

from .plants import AffinePlant, LinearPlant, affine_box_plant, constant_plant


def hurwitz2() -> LinearPlant:
    return constant_plant(
        [[-1.0, 2.0], [0.0, -3.0]],
        name="hurwitz2",
        time="continuous",
        notes="Strictly Hurwitz; a quadratic certificate exists.",
    )


def unstable2() -> LinearPlant:
    return constant_plant(
        [[0.2, 1.0], [0.0, 0.3]],
        name="unstable2",
        time="continuous",
        notes="Positive eigenvalues; the Lyapunov solve must refuse a PD P.",
    )


def discrete_contract() -> LinearPlant:
    angle = np.pi / 7.0
    rotation = np.array(
        [[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]],
        dtype=float,
    )
    return constant_plant(
        0.6 * rotation,
        name="discrete-contract",
        time="discrete",
        notes="Spectral radius 0.6; a discrete quadratic certificate exists.",
    )


def two_vertex_lpv() -> AffinePlant:
    """Hurwitz pair with an affine off-diagonal coupling.

    ``A(theta) = [[-1, theta], [0, -2]]`` on ``theta in [0, 1]``. A common
    quadratic ``P = I`` is a certificate at both vertices.
    """
    A0 = np.array([[-1.0, 0.0], [0.0, -2.0]], dtype=float)
    A1 = np.array([[0.0, 1.0], [0.0, 0.0]], dtype=float)
    return affine_box_plant(
        A0,
        [A1],
        [0.0],
        [1.0],
        name="two-vertex-lpv",
        time="continuous",
        rate_min=[-0.5],
        rate_max=[0.5],
        parameter_names=("coupling",),
        notes="A(theta)=[[-1, theta],[0, -2]] on theta in [0,1] with |theta_dot|<=0.5.",
    )


def door_closer_lpv() -> AffinePlant:
    """A door closer, declared by hand. Not derived from any model or geometry.

    ``J theta'' + c theta' + k theta = 0`` on the hinge angle, with the state
    ``(angle, angular velocity)``:

        A(c) = [[0, 1], [-k/J, -c/J]]

    The adjustable damping valve is the parameter, declared on
    ``c in [1.5, 6.0] N m s / rad``, with a slow rate box because the valve
    is turned by hand.

    Every coefficient here is DECLARED, in the same sense that ``A`` handed
    across from JSPT is declared. None of it was formed from an IFC entity,
    a mesh, or a Jacobian of anything, and a certificate on it says something
    about this matrix, not about a door in a building. It exists so a
    building-adjacent consumer has a plant to bind that is honestly a plant
    and not a room.
    """
    inertia = 1.2  # kg m^2 about the hinge
    spring = 4.0  # N m / rad
    A0 = np.array([[0.0, 1.0], [-spring / inertia, 0.0]], dtype=float)
    A1 = np.array([[0.0, 0.0], [0.0, -1.0 / inertia]], dtype=float)
    return affine_box_plant(
        A0,
        [A1],
        [1.5],
        [6.0],
        name="door-closer",
        time="continuous",
        rate_min=[-0.1],
        rate_max=[0.1],
        parameter_names=("damping",),
        notes=(
            "Declared by hand: J=1.2, k=4.0, damping valve c in [1.5, 6.0]. "
            "Not a Jacobian and not formed from geometry."
        ),
    )


def reference_catalogue() -> dict[str, LinearPlant | AffinePlant]:
    return {
        "hurwitz2": hurwitz2(),
        "unstable2": unstable2(),
        "discrete-contract": discrete_contract(),
        "two-vertex-lpv": two_vertex_lpv(),
        "door-closer": door_closer_lpv(),
    }
