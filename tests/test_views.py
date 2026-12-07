import pytest
from django.urls import reverse
from django.test import Client
from unittest.mock import patch, Mock

from pgx_starfinder.pgx_starfinder_app.models import(
    star_allele_search, star_allele_result,
)
from pgx_starfinder.pgx_starfinder_app.views import CURRENT_SCHEMA_VERSION

# ------------------------------------------------------------------
# App route tests
# ------------------------------------------------------------------
"""Tests for the Django views and HTML pages.

Covers the home and search views in
pgx_starfinder/pgx_starfinder_app/views.py and the templates in
pgx_starfinder/pgx_starfinder_app/templates/pgx_starfinder/.
"""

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
        "valid":True,
        "star_allele":"CYP2C19*17",
        "Temporary_Failure":False,
    }

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200
    
    mock_data_unification.assert_called_once_with("CYP2C19*17")

    saved_result = star_allele_result.objects.get(
        normalised_term="CYP2C19*17"
    )

    assert saved_result.search_return == mock_data_unification.return_value
    assert saved_result.reusable is True
    assert saved_result.schema_version == CURRENT_SCHEMA_VERSION

    saved_search = star_allele_search.objects.get(
        submitted_term="CYP2C19*17"
    )

    assert saved_search.result == saved_result
    assert saved_search.served_from_database is False

    # Test result is reused appropriately
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200

    mock_data_unification.assert_called_once_with("CYP2C19*17")

    # Will raise error if more than one result was saved
    assert star_allele_search.objects.filter(
        submitted_term="CYP2C19*17"
    ).count() == 2

    saved_search = star_allele_search.objects.filter(
        submitted_term="CYP2C19*17"
    ).order_by("-id").first()

    assert saved_search.served_from_database is True
    assert saved_search.result == saved_result

@pytest.mark.django_db
@patch("pgx_starfinder.pgx_starfinder_app.views.data_unification")
def test_false_return_not_stored(mock_data_unification):
    """
    Tests the temp fail result is not stored in result model, search record is saved 
    with result as None
    """
    mock_data_unification.return_value = {
        "valid":True,
        "star_allele":"CYP2C19*17",
        "Temporary_Failure":True,
    }

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*17"})

    assert response.status_code == 200
    
    mock_data_unification.assert_called_once_with("CYP2C19*17")

    assert star_allele_result.objects.filter(
        normalised_term="CYP2C19*17"
    ).count() == 0

    saved_search = star_allele_search.objects.get(
        submitted_term="CYP2C19*17"
    )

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

    assert star_allele_result.objects.filter(
        normalised_term="CYP2C19*17"
    ).count() == 0 

    saved_search = star_allele_search.objects.get(
        submitted_term="CYP2C19*17"
    )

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
        "valid":False,
        "star_allele":"CYP2C19*55",
        "Temporary_Failure":False,
    }

    client = Client()
    response = client.post("/search/", {"star_allele": "CYP2C19*55"})

    assert response.status_code == 200
    
    mock_data_unification.assert_called_once_with("CYP2C19*55")

    saved_result = star_allele_result.objects.get(
        normalised_term="CYP2C19*55"
    )

    assert saved_result.search_return == mock_data_unification.return_value
    assert saved_result.reusable is True
    assert saved_result.schema_version == CURRENT_SCHEMA_VERSION

    saved_search = star_allele_search.objects.get(
        submitted_term="CYP2C19*55"
    )

    assert saved_search.result == saved_result
    assert saved_search.served_from_database is False

    # Test result is reused appropriately

