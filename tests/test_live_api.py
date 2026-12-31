"""Live tests: call the real PharmVar, VariantValidator, CPIC and ClinPGx APIs.

Skipped unless RUN_LIVE_TESTS=1 is set. They spend VariantValidator tokens and need
the credentials in .env, so run them by hand, not in CI:
    RUN_LIVE_TESTS=1 python -m pytest -q tests/test_live_api.py

Code based on https://docs.pytest.org/en/stable/how-to/skipping.html
"""

import os

import pytest

from pgx_starfinder.pgx_starfinder_app.pgx_api import (
    clinpgx_api,
    cpic_api,
    pharmvar_api,
)
from pgx_starfinder.pgx_starfinder_app.vv_api import vv_api

pytestmark = pytest.mark.skipif(
    not os.environ.get("RUN_LIVE_TESTS"),
    reason="live API test, set RUN_LIVE_TESTS=1 to run",
)


def test_live_pharmvar_and_vv():
    """PharmVar returns CYP2C19*2 with its ID, and VariantValidator adds a description."""
    result = pharmvar_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["PharmVar_ID"].startswith("PV")
    assert result["Allele_Description"].startswith("NM_")


def test_live_vv_single_variant():
    """VariantValidator logs in and returns a MANE Select transcript."""
    result = vv_api("NM_000769.4:c.681G>A")

    assert result["Valid"] is True
    assert result["MANE_Select_Transcript"]


def test_live_cpic():
    """CPIC returns findings for CYP2C19*2."""
    result = cpic_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["Academic_Findings"]


def test_live_clinpgx():
    """ClinPGx returns at least one drug for CYP2C19*2."""
    result = clinpgx_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["Drugs"]
