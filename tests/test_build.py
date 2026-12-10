"""Tests for the versioned database build module.

Covers pgx_starfinder/pgx_starfinder_app/build.py. No test calls a real service:
data_unification is replaced by a fake.

Written as a spike for the preloaded database feature. Tests developed
using code written by Claude AI.
"""

import pytest

from pgx_starfinder.pgx_starfinder_app import build
from pgx_starfinder.pgx_starfinder_app.models import star_allele_result


def test_allele_names_reads_star_alleles_from_api(monkeypatch):
    """allele_names returns sorted, active star allele names and skips unknown genes."""

    class FakeResponse:
        def __init__(self, status_code, data=None):
            self.status_code = status_code
            self.data = data

        def json(self):
            return self.data

        def raise_for_status(self):
            pass

    def fake_get(url, headers, timeout):
        if url.endswith("/genes/TESTGENE"):
            return FakeResponse(
                200,
                {
                    "alleles": [
                        {"alleleName": "TESTGENE*2", "activeInd": True},
                        {"alleleName": "TESTGENE*1.001", "activeInd": True},
                        {"alleleName": "TESTGENE*1", "activeInd": True},
                        {"alleleName": "TESTGENE*3", "activeInd": False},
                        {"alleleName": "rs123456", "activeInd": True},
                    ]
                },
            )
        return FakeResponse(404)

    monkeypatch.setattr(build.requests, "get", fake_get)

    names = build.allele_names(["TESTGENE", "NOTAGENE"], pause=0)

    assert names == ["TESTGENE*1", "TESTGENE*1.001", "TESTGENE*2"]


def test_classify_gives_retry_partial_and_complete():
    """classify sorts results by Temporary_Failure flag and the missing reasons."""
    assert build.classify({"Temporary_Failure": True}) == "retry"
    assert build.classify(None) == "retry"
    assert (
        build.classify(
            {"Temporary_Failure": False, "CPIC_Missing_Reason": "No CPIC record"}
        )
        == "partial"
    )
    assert (
        build.classify({"Temporary_Failure": False, "CPIC_Missing_Reason": None})
        == "complete"
    )


def test_pharmvar_id_from_keeps_ids_and_rejects_messages():
    """pharmvar_id_from keeps a real PharmVar ID and drops an error message."""
    assert (
        build.pharmvar_id_from({"Allele_Data": {"PharmVar_ID": "PV00614"}}) == "PV00614"
    )
    assert (
        build.pharmvar_id_from(
            {"Allele_Data": {"PharmVar_ID": "HTTP Error 500, please try again."}}
        )
        == ""
    )
    assert build.pharmvar_id_from(None) == ""


@pytest.mark.django_db
def test_build_alleles_stores_skips_and_retries(monkeypatch):
    """build_alleles stores each allele with a status, skips stored ones and
    retries temporary failures."""
    calls = []

    def fake_data_unification(name):
        calls.append(name)
        if name == "TESTGENE*3":
            return {"Valid": False, "Temporary_Failure": True}
        missing = "No CPIC record" if name == "TESTGENE*2" else None
        return {
            "Valid": True,
            "Temporary_Failure": False,
            "CPIC_Missing_Reason": missing,
            "Allele_Data": {"PharmVar_ID": "PV0000" + name[-1]},
        }

    monkeypatch.setattr(build, "data_unification", fake_data_unification)
    names = ["TESTGENE*1", "TESTGENE*2", "TESTGENE*3"]

    # First run: *3 fails every time, so it is tried once plus two retries.
    counts = build.build_alleles(names, "v3", max_retries=2, pause=0)

    assert counts == {"complete": 1, "partial": 1, "failed": 1, "skipped": 0}
    assert calls.count("TESTGENE*3") == 3
    stored = dict(star_allele_result.objects.values_list("normalised_term", "status"))
    assert stored == {
        "TESTGENE*1": "complete",
        "TESTGENE*2": "partial",
        "TESTGENE*3": "failed",
    }
    assert (
        star_allele_result.objects.get(normalised_term="TESTGENE*3").reusable is False
    )
    assert star_allele_result.objects.get(normalised_term="TESTGENE*1").reusable is True
    assert (
        star_allele_result.objects.get(normalised_term="TESTGENE*1").pharmvar_id
        == "PV00001"
    )

    # Second run: *1 and *2 are skipped, and only the failed *3 is tried again.
    calls.clear()
    counts = build.build_alleles(names, "v3", max_retries=0, pause=0)

    assert counts == {"complete": 0, "partial": 0, "failed": 1, "skipped": 2}
    assert calls == ["TESTGENE*3"]
    assert star_allele_result.objects.count() == 3
