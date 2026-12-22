"""Normalizations of the member writers (infrastructure/sqlite/member_schema.py)."""

from __future__ import annotations

import pytest

from infrastructure.sqlite.member_schema import sex_code


def test_sex_code_logs_the_order_never_the_value_holder(caplog: pytest.LogCaptureFixture) -> None:
    assert sex_code("Féminin", "HA-1") == "F"
    assert sex_code("", "HA-2") is None
    assert not caplog.records
    assert sex_code("X", "HA-3") is None
    assert [r.getMessage() for r in caplog.records] == ["Sexe non reconnu pour la commande HA-3 : enregistré comme non renseigné"]
