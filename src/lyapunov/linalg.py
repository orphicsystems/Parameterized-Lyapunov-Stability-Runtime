"""Shared array checks. No condition-number cap lives here."""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .constitution import SYMMETRY_FLOOR, SYMMETRY_RELATIVE

Array = NDArray[np.floating]


class NumericalOverflow(ValueError):
    """A computed quantity left float64 although every input was finite.

    Distinct from a caller handing in a non-finite matrix, which is an
    input error and stays a plain ``ValueError``. This one says the
    arithmetic ran out: the declared ``A`` and ``P`` are finite, and their
    product is not. The runtime turns it into a status rather than letting
    it escape a monitor loop as an exception, which is only safe because
    the two cases are told apart here instead of by matching a message.
    """


def require_finite_result(value: Array, name: str) -> Array:
    """Refuse a computed array that left float64."""
    if not np.all(np.isfinite(value)):
        raise NumericalOverflow(
            f"{name} is not finite although its inputs were; the arithmetic "
            "overflowed at this scale"
        )
    return value


def as_vector(value: ArrayLike, name: str = "x") -> Array:
    array = np.asarray(value, dtype=float)
    if array.ndim == 0:
        return array.reshape(1)
    if array.ndim != 1:
        raise ValueError(f"{name} must be a 1-D vector, got shape {array.shape}")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must be finite")
    return array


def as_square(value: ArrayLike, name: str) -> Array:
    array = np.asarray(value, dtype=float)
    if array.ndim != 2 or array.shape[0] != array.shape[1] or array.shape[0] < 1:
        raise ValueError(f"{name} must be a nonempty square matrix, got shape {array.shape}")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must be finite")
    return array


def require_symmetric(value: ArrayLike, name: str) -> Array:
    array = as_square(value, name)
    skew = float(np.max(np.abs(array - array.T)))
    tolerance = SYMMETRY_FLOOR + SYMMETRY_RELATIVE * float(np.max(np.abs(array)))
    if skew > tolerance:
        raise ValueError(
            f"{name} must be symmetric within {SYMMETRY_FLOOR:g} + "
            f"{SYMMETRY_RELATIVE:g} * ||{name}||; skew {skew:.3e} exceeds "
            f"{tolerance:.3e}"
        )
    # Accepted, so the residual skew is backward-error scale by assumption.
    # Return the symmetrised matrix rather than the caller's, so nothing
    # downstream has to re-decide what "symmetric enough" meant.
    #
    # Halve first. ``0.5 * (array + array.T)`` overflows for a matrix near the
    # largest finite double and hands infinities downstream to be caught
    # there; multiplying by 0.5 is exact, so this cannot overflow at all.
    return 0.5 * array + 0.5 * array.T


def require_spd(value: ArrayLike, name: str) -> Array:
    array = require_symmetric(value, name)
    eigvals = np.linalg.eigvalsh(array)
    if float(np.min(eigvals)) <= 0.0:
        raise ValueError(f"{name} must be positive definite; min eigenvalue={float(np.min(eigvals)):.3e}")
    return array


def hermitian_eigvals(value: ArrayLike) -> Array:
    return np.linalg.eigvalsh(require_symmetric(value, "matrix"))


def immutable(value: Array) -> Array:
    return np.frombuffer(value.tobytes(order="C"), dtype=value.dtype).reshape(value.shape)
