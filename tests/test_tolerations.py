from __future__ import annotations

from typing import Literal

from miniorch.models import Taint, Toleration, tolerates

Effect = Literal["NoSchedule", "NoExecute", "PreferNoSchedule"]


def taint(effect: Effect = "NoSchedule") -> Taint:
    return Taint(key="dedicated", value="gpu", effect=effect)


def test_a_pod_without_tolerations_does_not_tolerate_a_taint() -> None:
    assert not tolerates((), taint())


def test_an_equal_toleration_matches_key_and_value() -> None:
    assert tolerates((Toleration(key="dedicated", operator="Equal", value="gpu"),), taint())
    assert not tolerates((Toleration(key="dedicated", operator="Equal", value="cpu"),), taint())


def test_an_exists_toleration_matches_any_value_for_the_key() -> None:
    assert tolerates((Toleration(key="dedicated", operator="Exists"),), taint())
    assert not tolerates((Toleration(key="other", operator="Exists"),), taint())


def test_a_toleration_with_an_effect_only_matches_that_effect() -> None:
    toleration = Toleration(key="dedicated", operator="Equal", value="gpu", effect="NoExecute")

    assert tolerates((toleration,), taint(effect="NoExecute"))
    assert not tolerates((toleration,), taint(effect="NoSchedule"))
