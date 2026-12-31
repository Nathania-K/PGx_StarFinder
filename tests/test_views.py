"""Tests for the Django views and HTML pages.

Covers the home and search views in
pgx_starfinder/pgx_starfinder_app/views.py and the templates in
pgx_starfinder/pgx_starfinder_app/templates/pgx_starfinder/.
"""

import pytest
from django.urls import reverse
from django.test import Client
from django.template.loader import render_to_string
from unittest.mock import patch

from pgx_starfinder.pgx_starfinder_app.models import (
    star_allele_search,
    star_allele_result,
)
from pgx_starfinder.pgx_starfinder_app.views import CURRENT_SCHEMA_VERSION

# ------------------------------------------------------------------
# App route tests
# ------------------------------------------------------------------


def test_home_page_returns_200(client):
    """views.home returns the home page with status 200."""
    response = client.get(reverse("home"))

    assert response.status_code == 200


def test_home_page_uses_index_template(client):
    """views.home renders the pgx_starfinder/index.html template."""
    response = client.get(reverse("home"))

    template_names = [template.name for template in response.templates]

    assert "pgx_starfinder/index.html" in template_names


def test_home_page_has_search_form(client):
    """The home page (views.home) has the search box used by views.search.
    The search box is an HTML <input> element with name="star_allele".
    """
    response = client.get(reverse("home"))

    assert 'name="star_allele"' in response.content.decode()


def test_empty_search_returns_400(client, monkeypatch):
    """views.search returns 400 for an empty search and skips the API.

    Tests the empty-input branch of search() in
    pgx_starfinder/pgx_starfinder_app/views.py. data_unification is
    replaced so no real API call can happen.
    """
    # This list records every call to the pretend API function below.
    calls = []
    # monkeypatch swaps the real API function for a stand-in during this test.
    monkeypatch.setattr(
        # The place to swap: the name data_unification as views.py sees it.
        "pgx_starfinder.pgx_starfinder_app.views.data_unification",
        # The stand-in: "lambda" makes oneline function. "term" is
        # its input (the search text). The stand-in writes its input
        # into the calls list. At the end the test checks the list is empty,
        # which proves it was never called.
        lambda term: calls.append(term),
    )
    # submit the search form with only spaces in the box.
    # "star_allele" is the input's name= in index.html, read in views.py
    # with request.POST.get(...).
    # The view strips the spaces,# so the search text ends up empty.
    response = client.post(reverse("search"), {"star_allele": "   "})

    assert response.status_code == 400
    # The message text is set in views.py, in search(), as "error_message".
    assert response.context["error_message"] == "Please enter a star allele."
    # The pretend API function was never called, so the list is empty.
    assert calls == []


# ------------------------------------------------------------------
# Models logic tests
# ------------------------------------------------------------------
@pytest.mark.django_db
@patch("pgx_starfinder.pgx_starfinder_app.views.data_unification")
def test_valid_return_stored(mock_data_unification):
    """
    Tests the valid result is stored in result model and that search is linked
    to same record
    """
    mock_data_unification.return_value = {
        "valid": True,
        "star_allele": "CYP2C19*17",
        "Temporary_Failure": False,
    }

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200

    mock_data_unification.assert_called_once_with("CYP2C19*17")

    saved_result = star_allele_result.objects.get(normalised_term="CYP2C19*17")

    assert saved_result.search_return == mock_data_unification.return_value
    assert saved_result.reusable is True
    assert saved_result.schema_version == CURRENT_SCHEMA_VERSION
    # The results page is marked as a live search.
    assert response.context["live_search"] is True
    assert "Live search result" in response.content.decode()

    saved_search = star_allele_search.objects.get(submitted_term="CYP2C19*17")

    assert saved_search.result == saved_result
    assert saved_search.served_from_database is False

    # Test result is reused appropriately
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200

    mock_data_unification.assert_called_once_with("CYP2C19*17")

    # Will raise error if more than one result was saved
    assert (
        star_allele_search.objects.filter(submitted_term="CYP2C19*17").count()
        == 2
    )

    saved_search = (
        star_allele_search.objects.filter(submitted_term="CYP2C19*17")
        .order_by("-id")
        .first()
    )

    assert saved_search.served_from_database is True
    assert saved_search.result == saved_result


@pytest.mark.django_db
@patch("pgx_starfinder.pgx_starfinder_app.views.data_unification")
def test_live_search_passes_only_entered_credentials(mock_data_unification):
    """
    Tests that credentials typed into the live search form are passed to data_unification,
    and that empty fields are left out so the .env credentials are used for them.
    Test written with help from Claude AI.
    """
    mock_data_unification.return_value = {"Temporary_Failure": True}

    Client().post(
        "/search/",
        {
            "star_allele": "CYP2D6*4",
            "api_key": "user-key",
            "vv_email": "",
            "vv_password": "  ",
        },
    )

    mock_data_unification.assert_called_once_with(
        "CYP2D6*4", api_key="user-key"
    )


@pytest.mark.django_db
@patch("pgx_starfinder.pgx_starfinder_app.views.data_unification")
def test_false_return_not_stored(mock_data_unification):
    """
    Tests the temp fail result is not stored in result model, search record is saved
    with result as None
    """
    mock_data_unification.return_value = {
        "valid": True,
        "star_allele": "CYP2C19*17",
        "Temporary_Failure": True,
    }

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200

    mock_data_unification.assert_called_once_with("CYP2C19*17")

    assert (
        star_allele_result.objects.filter(normalised_term="CYP2C19*17").count()
        == 0
    )

    saved_search = star_allele_search.objects.get(submitted_term="CYP2C19*17")

    assert saved_search.result is None
    assert saved_search.served_from_database is False


@pytest.mark.django_db
@patch("pgx_starfinder.pgx_starfinder_app.views.data_unification")
def test_blank_return_not_stored(mock_data_unification):
    """
    Tests a blank return result is not stored in result model, search record is saved
    with result as None
    """
    mock_data_unification.return_value = ""

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200

    mock_data_unification.assert_called_once_with("CYP2C19*17")

    assert (
        star_allele_result.objects.filter(normalised_term="CYP2C19*17").count()
        == 0
    )

    saved_search = star_allele_search.objects.get(submitted_term="CYP2C19*17")

    assert saved_search.result is None
    assert saved_search.served_from_database is False


@pytest.mark.django_db
@patch("pgx_starfinder.pgx_starfinder_app.views.data_unification")
def test_fail_return_stored(mock_data_unification):
    """
    Tests that a real fail result is stored in result model (i.e. there is no return),
    search record is saved with same result
    """
    mock_data_unification.return_value = {
        "valid": False,
        "star_allele": "CYP2C19*55",
        "Temporary_Failure": False,
    }

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*55"})

    assert response.status_code == 200

    mock_data_unification.assert_called_once_with("CYP2C19*55")

    saved_result = star_allele_result.objects.get(normalised_term="CYP2C19*55")

    assert saved_result.search_return == mock_data_unification.return_value
    assert saved_result.reusable is True
    assert saved_result.schema_version == CURRENT_SCHEMA_VERSION

    saved_search = star_allele_search.objects.get(submitted_term="CYP2C19*55")

    assert saved_search.result == saved_result
    assert saved_search.served_from_database is False


# ------------------------------------------------------------------
# Results.html rendering tests
# ------------------------------------------------------------------


@pytest.fixture
def complete_result():
    """
    Realistic test data in the nested structure expected by result.html.
    Allows individual test functions to safely edit in tests.
    (Codex assisted).
    """
    return {
        "Valid": True,
        "Temporary_Failure": False,
        "PharmVar_Missing_Reason": None,
        "VV_Missing_Reason": None,
        "CPIC_Missing_Reason": None,
        "ClinPGx_Missing_Reason": None,
        "Allele_Data": {
            "Allele": "CYP2C19*17",
            "Type": "Increased function",
            "PharmVar_ID": "PVTEST",
            "Allele_Description": "Test allele description",
            "HGNC_ID": "HGNC:2621",
            "Variants": [
                {
                    "Variant_HGVS": "NC_000010.11:g.94761900C>T",
                    "rsID": "rs12248560",
                    "rsID_Link": "https://example.com/rs12248560",
                    "Protein_Consequences": "Test consequence",
                    "GnomAD_Frequency": "0.10",
                    "MANE_Select_Transcript": "NM_TEST",
                    "VV_Note": None,
                }
            ],
            "Academic_Findings": "Test academic finding",
            "Citation_Link": ["https://example.com/citation"],
        },
        "Drug_Data": [
            {
                "Drug": "Test Drug",
                "Annotations": [
                    {
                        "Related_Disease": "Test disease",
                        "Level": "1A",
                        "Allele_Effect": "Test effect",
                        "Type_of_Evidence": "Efficacy",
                    }
                ],
                "Guideline_Details": [
                    {
                        "Title": "Test Guideline",
                        "Source": "CPIC",
                        "Summary": "Test guideline summary",
                        "Citation_Link": ["https://example.com/guideline"],
                    }
                ],
            }
        ],
    }


def render_results(result):
    """
    Helper to render appropriate test result.html above.
    Prevents need to call search view, real API calls or database creation.
    (Codex assisted).
    """
    return render_to_string(
        "pgx_starfinder/results.html",
        {
            "search_term": "CYP2C19*17",
            "result": result,
        },
    )


def test_complete_result_renders(complete_result):
    """
    Test values from important four sections renders in a complete result.
    """

    html = render_results(complete_result)

    # Confirms search/allele information renders.
    assert "HGNC:2621" in html
    # Confirms variant information renders.
    assert "rs12248560" in html
    # Confirms drug information renders.
    assert "Test Drug" in html
    # Confirms guideline information renders.
    assert "Test Guideline" in html


def test_empty_drug_data_displays_none(complete_result):
    """
    Tests if the "None recorded" fallback returned in when no drug data available.
    """

    complete_result["Drug_Data"] = []

    html = render_results(complete_result)

    # Tests correct message displayed when no drug data available.
    assert "<p>None recorded</p>" in html
    # Tests drug annotations table does not display.
    assert "drug-annotations-table" not in html
    # Tests guideline table does not display.
    assert "guideline-table" not in html


def test_drug_without_guidelines_hides_guideline_table(complete_result):
    """
    Tests to see correct rendering of result with no guideline data.
    """

    # Removes guideline details from the first test drug.
    complete_result["Drug_Data"][0]["Guideline_Details"] = []

    html = render_results(complete_result)

    # Tests drug still displays.
    assert "Test Drug" in html
    # Tests drug annotation table still renders.
    assert 'class="drug-annotations-table shared-column-layout"' in html
    # Tests that appropriate message displays when no guidelines available.
    assert "No guidelines recorded for this drug." in html
    # Tests Guideline table does not display.
    assert "guideline-table" not in html
    # Tests Guideline column headings do not display.
    assert "Guideline Title" not in html


def test_results_include_collapsible_sections(complete_result):
    """
    Tests that a complete result renders all collapsible sections.
    """

    html = render_results(complete_result)

    # Tests Variant Information collapsible is present.
    assert "<summary>Variant Information</summary>" in html
    # Tests Academic Findings collapsible is present.
    assert "<summary>Academic Findings (CPIC)</summary>" in html
    # Tests Test Drug ("Drug Information") collapsible is present.
    assert "<summary>Test Drug</summary>" in html
    # Counts the number of collapsible tables are 3.
    assert html.count('class="collapsible-table"') == 3
    assert html.count('class="collapsible-table" open') == 2
