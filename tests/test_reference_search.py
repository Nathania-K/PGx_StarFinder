"""Tests for the read-only search from the versioned reference database.

Covers reference_search in pgx_starfinder/pgx_starfinder_app/views.py, the
view the home page's search form posts to.

Tests 2 to 12 are integration tests: each one sends a real request through
Django (URL, view, template) and reads real rows from the test copy of the
versioned database. Nothing is faked, because the read-only search never
calls an outside service. The test copy of the versioned database is a file
set up in tests/conftest.py which the view's "file exists" check needs.

Note: test 1 checks the home page form, not the search itself. It makes sure
the form sends searches to reference_search, so a test fails if the form is
ever pointed somewhere else.

How the data and the tests fit together
---------------------------------------
reference_data (fixture: adds sample data before each test)
|
+-- data_version row    version 99, genes CYP2C19 NUDT15, finished
`-- SAMPLE_ALLELES      the stored results
      +-- CYP2C19*2     PV03110, complete
      +-- NUDT15*3      PV01599, partial
      `-- CYP2C19*3     no ID, failed (made up, to test failed alleles)

search(client, term)  ->  posts the term the way the home page form does

Tests
+-- 1  the home page form posts to reference_search
+-- 2  found by name          -> results page, data version line
+-- 3  found in lower case    -> same result
+-- 4  found by PharmVar ID   -> same allele, upper or lower case (2 runs)
+-- 5  allele not in a covered gene   -> "Check the allele name"
+-- 6  gene not in the version        -> "Ask for CYP2D6 to be added"
+-- 7  unknown PharmVar ID            -> lists the genes covered
+-- 8  failed allele                  -> "could not be built"
+-- 9  empty search                   -> 400
+-- 10 no version file                -> 503
+-- 11 version not finished           -> 503
`-- 12 search history                 -> one row, result left empty

Tests developed using code written by Claude AI.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from pgx_starfinder.pgx_starfinder_app import views
from pgx_starfinder.pgx_starfinder_app.models import (
    data_version,
    star_allele_result,
    star_allele_search,
)

# The label of the versioned database from views.py
REFERENCE_DATABASE = views.REFERENCE_DATABASE

# The view reads the versioned database and writes the search history to
# "default" so the tests need access to both.
BOTH_DATABASES = ["default", REFERENCE_DATABASE]

# Sample data version number
# (using number 99 so it is never confused with a real version).
SAMPLE_VERSION = 99

# The genes the sample data version covers. The fixture saves this in the
# data_version row's genes column in the same format the build uses.
# (gene symbols separated by spaces).
SAMPLE_GENES = "CYP2C19 NUDT15"

# Sample stored results: (star allele, PharmVar ID, build status).
# CYP2C19*2 and NUDT15*3 use their real PharmVar IDs. CYP2C19*3 is stored
# as failed only so the "could not be built" message can be tested.
SAMPLE_ALLELES = [
    ("CYP2C19*2", "PV03110", "complete"),
    ("NUDT15*3", "PV01599", "partial"),
    ("CYP2C19*3", "", "failed"),
]


def sample_result(allele_name, pharmvar_id):
    """Build a stand-in for the result the build stores for each allele.

    Only the keys that the results page and the tests need are included.

    Parameters
    ----------
    allele_name : str
        The star allele, for example "CYP2C19*2".
    pharmvar_id : str
        Its PharmVar ID, or "" if none.

    Returns
    -------
    dict
        A minimal result containing the keys required to render the
        results page.

    Notes
    -----
    At runtime the build calls data_unification for each allele and saves
    its answer in the row's search_return column, and the search shows that
    answer on the results page. The tests cannot call data_unification (it
    uses the real services and spends tokens), so this makes an answer in
    the same fashion instead. Each sample row then looks like one the build
    would have made and the view treats it the same way.
    """
    allele_data = {"Allele": allele_name, "PharmVar_ID": pharmvar_id}
    return {
        "Valid": True,
        "Temporary_Failure": False,
        "Allele_Data": allele_data,
        # The results page falls back to these reasons when a value
        # is missing. Real results always have them (None when the
        # source answered). Django errors if a fallback key is absent.
        "PharmVar_Missing_Reason": None,
        "VV_Missing_Reason": None,
        "CPIC_Missing_Reason": None,
        "ClinPGx_Missing_Reason": None,
    }


@pytest.fixture
def reference_data():
    """Add one finished data version and three stored alleles (one
    deliberately failed) to the test copy of the versioned database.

    Returns
    -------
    data_version
        The version row. Returned so the test can mark it unfinished.
        The alleles are also saved but not returned (tests find them by
        searching).
    """
    # Built results never expire, so give them a date far in the future.
    far_future = timezone.now() + timedelta(days=36500)

    version_record = data_version.objects.using(REFERENCE_DATABASE).create(
        version=SAMPLE_VERSION,
        genes=SAMPLE_GENES,
        schema_version=views.CURRENT_SCHEMA_VERSION,
        result_count=len(SAMPLE_ALLELES),
        finished=True,
    )

    # Save one row per sample allele, with a stand in for what the build
    # would store (see sample_result).
    for allele_name, pharmvar_id, status in SAMPLE_ALLELES:
        star_allele_result.objects.using(REFERENCE_DATABASE).create(
            normalised_term=allele_name,
            schema_version=views.CURRENT_SCHEMA_VERSION,
            search_return=sample_result(allele_name, pharmvar_id),
            reusable=status != "failed",
            status=status,
            pharmvar_id=pharmvar_id,
            expires_at=far_future,
        )

    return version_record


def search(client, search_term):
    """Post a search the way the home page form does.

    Parameters
    ----------
    client : django.test.Client
        pytest-django's test browser.
    search_term : str
        What the user typed in the search box.

    Returns
    -------
    django.http.HttpResponse
        The page the view returned.
    """
    form_data = {"star_allele": search_term}
    return client.post(reverse("reference_search"), form_data)


# Test 1
def test_home_page_form_posts_to_reference_search(client):
    """The home page form sends searches to the read-only search."""
    # Run: load the home page.
    response = client.get(reverse("home"))

    # Check: the form's action is the read only search's address.
    reference_search_address = reverse("reference_search")
    page_html = response.content.decode()
    assert f'action="{reference_search_address}"' in page_html


# Test 2
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_found_by_name_shows_results_and_data_version(client, reference_data):
    """A stored allele shows the results page and which version answered."""
    # Run: search for a stored allele.
    response = search(client, "CYP2C19*2")

    # Check: results page from the sample data version.
    assert response.status_code == 200
    template_names = [template.name for template in response.templates]
    assert views.RESULTS_TEMPLATE in template_names
    assert response.context["data_version"].version == SAMPLE_VERSION
    page = response.content.decode()
    assert f"Answered from data version {SAMPLE_VERSION}" in page


# Test 3
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_found_in_lower_case(client, reference_data):
    """Searches are upper-cased, as the build stored them."""
    # Run: search in lower case.
    response = search(client, "cyp2c19*2")

    # Check: the same stored allele is found.
    found_allele = response.context["result"]["Allele_Data"]["Allele"]
    assert found_allele == "CYP2C19*2"


# Test 4
@pytest.mark.django_db(databases=BOTH_DATABASES)
@pytest.mark.parametrize("pharmvar_id", ["PV03110", "pv03110"])
def test_found_by_pharmvar_id(client, reference_data, pharmvar_id):
    """A PharmVar ID finds the same allele as its star allele name."""
    # Run: search by ID (once per value in parametrize: upper and lower case)
    response = search(client, pharmvar_id)

    # Check: the allele with that ID is shown.
    assert response.status_code == 200
    found_allele = response.context["result"]["Allele_Data"]["Allele"]
    assert found_allele == "CYP2C19*2"


# Test 5
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_allele_not_in_covered_gene_says_check_name(client, reference_data):
    """An unknown allele of a built gene may be a typo, retired or newer
    than the data version."""
    # Run: CYP2C19 is covered, but *999 is not a PharmVar allele.
    response = search(client, "CYP2C19*999")

    # Check: a normal page (200) asking the user to check the name.
    assert response.status_code == 200
    message = response.context["error_message"]
    assert "is not in data version" in message
    built_on = f"{reference_data.built_at:%d %b %Y}"
    assert f"(built {built_on})" in message
    assert "Check the allele name." in message
    assert "added to PharmVar after that date" in message


# Test 6
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_gene_not_in_version_says_ask_for_it(client, reference_data):
    """A gene the version does not cover gets the "ask for it" message."""
    # Run: CYP2D6 is not in this version.
    response = search(client, "CYP2D6*4")

    # Check: the message names the genes covered and the gene to add.
    assert response.status_code == 200
    message = response.context["error_message"]
    assert f"which covers {SAMPLE_GENES}" in message
    assert "Ask for CYP2D6 to be added." in message
    # Check: the page offers a live search, sent to the live search view.
    assert response.context["offer_live_search"] is True
    assert f'action="{reverse("search")}"' in response.content.decode()


# Test 7
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_unknown_pharmvar_id_lists_genes_covered(client, reference_data):
    """An unknown ID gets its own message, not the "ask for gene" one."""
    # Run: an ID that is not in the version.
    response = search(client, "PV99999")

    # Check: the ID message, without treating the ID as a gene.
    message = response.context["error_message"]
    expected = f"PharmVar ID PV99999 is not in data version {SAMPLE_VERSION}"
    assert expected in message
    assert "Ask for" not in message


# Test 8
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_failed_allele_says_could_not_be_built(client, reference_data):
    """An allele stored as failed has no result to show."""
    # Run: CYP2C19*3 is stored with status "failed".
    response = search(client, "CYP2C19*3")

    # Check: the "could not be built" message.
    assert "could not be built" in response.context["error_message"]
    assert response.context["offer_live_search"] is True


# Test 9
def test_empty_search_returns_400(client):
    """A search of only spaces is refused before any database is read."""
    # Run: spaces only (the browser blocks an empty box).
    response = search(client, "   ")

    # Check: 400 and the usual message.
    assert response.status_code == 400
    expected_message = "Please enter a star allele."
    assert response.context["error_message"] == expected_message


# Test 10
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_missing_version_file_returns_503(client, monkeypatch, tmp_path):
    """If the version file does not exist, the search says how to build it."""
    # Run: point the versioned database's path at a file that does not
    # exist. monkeypatch puts the real path back after the test.
    reference_settings = views.settings.DATABASES[REFERENCE_DATABASE]
    missing_file = tmp_path / "missing.sqlite3"
    monkeypatch.setitem(reference_settings, "NAME", str(missing_file))
    response = search(client, "CYP2C19*2")

    # Check: 503, telling the user to build a version.
    assert response.status_code == 503
    message = response.context["error_message"]
    assert "No reference database found" in message
    assert "python manage.py preload_database" in message


# Test 11
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_unfinished_version_returns_503(client, reference_data):
    """An unfinished version is never served."""
    # Run: mark the version unfinished, then search.
    reference_data.finished = False
    reference_data.save(using=REFERENCE_DATABASE)
    response = search(client, "CYP2C19*2")

    # Check: 503, telling the user to finish the build.
    assert response.status_code == 503
    message = response.context["error_message"]
    assert "is not finished" in message
    assert "Rerun preload_database" in message


# Test 12
@pytest.mark.django_db(databases=BOTH_DATABASES)
def test_search_is_recorded_in_history(client, reference_data):
    """Each search adds one history row, with no link to the result."""
    # Run: one search.
    search(client, "cyp2c19*2")

    # Check: one row in the default (history) database.
    history_rows = star_allele_search.objects.using("default")
    assert history_rows.count() == 1

    history_row = history_rows.get()
    assert history_row.submitted_term == "cyp2c19*2"
    assert history_row.normalised_term == "CYP2C19*2"
    assert history_row.served_from_database is True
    # The result is in the versioned file, which Django cannot link to.
    assert history_row.result is None
