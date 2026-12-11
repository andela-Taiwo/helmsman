from __future__ import annotations

import pytest

from miniorch.models import Resources


def test_resources_are_measured_in_millicores_and_bytes() -> None:
    resources = Resources(cpu_millis=500, memory_bytes=1024)

    assert resources.cpu_millis == 500
    assert resources.memory_bytes == 1024


def test_negative_resources_are_refused() -> None:
    with pytest.raises(ValueError, match="cpu_millis"):
        Resources(cpu_millis=-1)
    with pytest.raises(ValueError, match="memory_bytes"):
        Resources(memory_bytes=-1)


def test_resources_add() -> None:
    assert Resources(1, 2) + Resources(3, 4) == Resources(4, 6)


def test_a_request_fits_when_both_dimensions_fit() -> None:
    assert Resources(500, 1024).fits_in(Resources(500, 1024))
    assert not Resources(501, 1024).fits_in(Resources(500, 1024))
    assert not Resources(500, 1025).fits_in(Resources(500, 1024))


def test_remaining_never_goes_negative() -> None:
    assert Resources(500, 1024).minus(Resources(200, 24)) == Resources(300, 1000)
    with pytest.raises(ValueError, match="does not fit"):
        Resources(1, 1).minus(Resources(2, 1))
