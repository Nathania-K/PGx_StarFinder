"""Tests for the versioned database build module.

Covers pgx_starfinder/pgx_starfinder_app/build.py, the building blocks the
preload_database command uses to fill a versioned database file.

No test calls a real service. PharmVar's gene endpoint (requests.get) and
data_unification are replaced by fakes.

Tests developed using code written by Claude AI.
"""

import pytest

from pgx_starfinder.pgx_starfinder_app import build
from pgx_starfinder.pgx_starfinder_app.models import star_allele_result


def test_allele_names_reads_star_alleles_from_api(monkeypatch):
    """allele_names returns sorted, active star allele names and skips unknown genes.

    The fake PharmVar knows one gene, TESTGENE, whose list includes a retired
    allele (*3) and a variant named by rsID. Both must be left out. Any other
    gene gets HTTP 404, which allele_names should skip rather than stop on.
    """

    class FakeResponse:
        """Stands in for the requests.Response that requests.get returns."""

        def __init__(self, status_code, data=None):
            self.status_code = status_code
            self.data = data

        def json(self):
            """Return the response body, as requests does."""
            return self.data

        def raise_for_status(self):
            """Do nothing: the fake never returns an error other than 404."""

    def fake_pharmvar_get(url, headers, timeout):
        """Answer PharmVar's /genes/{symbol} endpoint without the network."""
        if url.endswith("/genes/TESTGENE"):
            return FakeResponse(
                200,
                {
                    "alleles": [
                        # Deliberately out of order, to check the result is sorted.
                        {"alleleName": "TESTGENE*2", "activeInd": True},
                        {"alleleName": "TESTGENE*1.001", "activeInd": True},
                        {"alleleName": "TESTGENE*1", "activeInd": True},
                        # Retired allele: must be left out.
                        {"alleleName": "TESTGENE*3", "activeInd": False},
                        # Not a star allele (rsID name): must be left out.
                        {"alleleName": "rs123456", "activeInd": True},
                    ]
                },
            )
        # Any other gene is unknown to PharmVar.
        return FakeResponse(404)

    monkeypatch.setattr(build.requests, "get", fake_pharmvar_get)

    # NOTAGENE gets 404, so only TESTGENE's star alleles come back.
    allele_name_list = build.allele_names(["TESTGENE", "NOTAGENE"], pause=0)

    assert allele_name_list == ["TESTGENE*1", "TESTGENE*1.001", "TESTGENE*2"]


def test_classify_gives_retry_partial_and_complete():
    """classify sorts a result by its Temporary_Failure flag and missing reasons."""
    # A temporary failure, or no result at all, means try again.
    assert build.classify({"Temporary_Failure": True}) == "retry"
    assert build.classify(None) == "retry"

    # Every source answered, but one permanently had nothing: partial.
    assert (
        build.classify(
            {
                "Temporary_Failure": False,
                "CPIC_Missing_Reason": "No CPIC record",
            }
        )
        == "partial"
    )

    # Every source answered with data (an empty missing reason): complete.
    assert (
        build.classify(
            {"Temporary_Failure": False, "CPIC_Missing_Reason": None}
        )
        == "complete"
    )


def test_pharmvar_id_from_keeps_ids_and_rejects_messages():
    """pharmvar_id_from keeps a real PharmVar ID and drops anything else."""
    # A real ID is kept.
    assert (
        build.pharmvar_id_from({"Allele_Data": {"PharmVar_ID": "PV00614"}})
        == "PV00614"
    )

    # When PharmVar fails, the field holds an error message: dropped.
    assert (
        build.pharmvar_id_from(
            {
                "Allele_Data": {
                    "PharmVar_ID": "HTTP Error 500, please try again."
                }
            }
        )
        == ""
    )

    # No result at all: no ID.
    assert build.pharmvar_id_from(None) == ""


@pytest.mark.django_db
def test_build_alleles_stores_skips_and_retries(monkeypatch):
    """build_alleles stores each allele with a status, skips stored ones on a
    rerun, and retries temporary failures.

    The fake data_unification answers TESTGENE*1 completely, TESTGENE*2
    partially (no CPIC record), and always fails TESTGENE*3 temporarily.
    """
    lookups_made = []

    def fake_data_unification(allele_name):
        """Answer like data_unification, recording every allele asked about."""
        lookups_made.append(allele_name)
        if allele_name == "TESTGENE*3":
            return {"Valid": False, "Temporary_Failure": True}
        missing_reason = (
            "No CPIC record" if allele_name == "TESTGENE*2" else None
        )
        return {
            "Valid": True,
            "Temporary_Failure": False,
            "CPIC_Missing_Reason": missing_reason,
            "Allele_Data": {"PharmVar_ID": "PV0000" + allele_name[-1]},
        }

    monkeypatch.setattr(build, "data_unification", fake_data_unification)
    allele_name_list = ["TESTGENE*1", "TESTGENE*2", "TESTGENE*3"]

    # First run: *3 fails every time, so it is tried once plus two retries.
    counts = build.build_alleles(
        allele_name_list, "v3", max_retries=2, pause=0
    )

    assert counts == {"complete": 1, "partial": 1, "failed": 1, "skipped": 0}
    assert lookups_made.count("TESTGENE*3") == 3

    # Each allele is saved with the right status.
    stored_statuses = dict(
        star_allele_result.objects.values_list("normalised_term", "status")
    )
    assert stored_statuses == {
        "TESTGENE*1": "complete",
        "TESTGENE*2": "partial",
        "TESTGENE*3": "failed",
    }

    # A failed result is never marked reusable; a good one is.
    assert (
        star_allele_result.objects.get(normalised_term="TESTGENE*3").reusable
        is False
    )
    assert (
        star_allele_result.objects.get(normalised_term="TESTGENE*1").reusable
        is True
    )

    # The PharmVar ID is saved with the result.
    assert (
        star_allele_result.objects.get(
            normalised_term="TESTGENE*1"
        ).pharmvar_id
        == "PV00001"
    )

    # Second run: *1 and *2 are already saved, so they are skipped, and only
    # the failed *3 is looked up again. No new rows are added.
    lookups_made.clear()
    counts = build.build_alleles(
        allele_name_list, "v3", max_retries=0, pause=0
    )

    assert counts == {"complete": 0, "partial": 0, "failed": 1, "skipped": 2}
    assert lookups_made == ["TESTGENE*3"]
    assert star_allele_result.objects.count() == 3
