"""
Django views for displaying the search form and rendering unified PharmVar and CPIC results.

There are two searches for now: the read-only search answers from the
versioned reference database (#47), and the older live search calls the
services directly. See the Notes section of the reference_search
docstring for why both are kept.
"""
import logging
from pathlib import Path

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from datetime import timedelta
from django.utils import timezone

from dotenv import set_key

from . import pgx_api, vv_api
from .pgx_api import data_unification
from .models import data_version, star_allele_search, star_allele_result
from pprint import pformat

# Sets up logging for view module.
logger = logging.getLogger(__name__)

logger.info("Initialising Django view layer")

HOME_TEMPLATE = "pgx_starfinder/index.html"
RESULTS_TEMPLATE = "pgx_starfinder/results.html"
LINKS_TEMPLATE = "pgx_starfinder/links.html"

# Enables old searches to be invalid when API structure is changed
# Change this when data_unification's output changes
# v3: adds Temporary_Failure, VV_Missing_Reason and per-variant VV_Note, and changes
# how intergenic variants and the allele description are handled (#38). A 404 from 
# CPIC or VariantValidator is temporary, so v3 results cached with it are dropped.
CURRENT_SCHEMA_VERSION = "v3"
# Stored searches can be reused for brief period, after which new search is made
RESULT_LIFETIME = timedelta(days=7)

# Defines and render application homepage.
def home(request: HttpRequest) -> HttpResponse:
    """
    Renders the application's homepage.

    Args:
        request (HttpRequest): Incoming HTTP request for homepage.

    Returns:
        HttpResponse: Rendered homepage.
    """
    logger.debug("Rendering homepage.")

    return render(request, HOME_TEMPLATE)


# Defines and renders the star allele search and results.
def search(request: HttpRequest) -> HttpResponse:
    """
    Processes star allele search requests. Model developed using code written by Codex AI.
    Live search marking, the optional credentials input and saving them to .env added using
    code written by Claude AI.

    Args:
        request (HttpRequest): Incoming HTTP request contiaining submitted form data

    Returns:
        HttpReponse:  Rendered HTML response containing either search results or an
        explainatory error message.
    """

    # Ensures only POST requests allows searches to be performed.
    if request.method != "POST":
        logger.debug("Ignoring non-POST request.")

        return render(request, HOME_TEMPLATE)

    # prepares parameter input by cleaning whitespaces to allow for star allele search.
    search_term = request.POST.get("star_allele", "").strip()

    # Redisplays the homepage with an error when no search term was submitted.
    if not search_term:
        return render(
            request,
            HOME_TEMPLATE,
            {
                "error_message": "Please enter a star allele.",
                "search_term": search_term,
            },
            status=400,
        )

    logger.info("searching for star allele: %s", search_term)

    result_instance = None
    normalised_term = search_term.upper()
    now = timezone.now()

    # Search database for valid result
    stored_result = (
        star_allele_result.objects.filter(
            normalised_term=normalised_term,
            schema_version=CURRENT_SCHEMA_VERSION,
            reusable=True,
            expires_at__gt=now,
        )
        .order_by("-fetched_at")
        .first()
    )

    # Either use valid returned database result or run API retrieval
    if stored_result:
        result = stored_result.search_return
        logger.info("database record found for %s", normalised_term)
        result_instance = stored_result
        served_from_database = True
    else:
        logger.info("No existing record, executing API retrieval")
        # Optional credentials typed into the live search form. Only the filled-in ones are
        # passed on, so the rest come from .env. They are never logged.
        credentials = {
            name: request.POST.get(name, "").strip()
            for name in ("api_key", "vv_email", "vv_password")
            if request.POST.get(name, "").strip()
        }
        result = data_unification(search_term, **credentials)
        served_from_database = False

        # If the user ticked "save", write the entered credentials to .env (replacing the old
        # values) and use them from now on. Only saved after a search with no temporary
        # failure, so wrong credentials (e.g. a 401) are not saved.
        if credentials and request.POST.get("save_credentials") and result and not result.get("Temporary_Failure"):
            env_names = {"api_key": "PHARMVAR_API_KEY", "vv_email": "SHAIP_EMAIL", "vv_password": "SHAIP_PASSWORD"}
            for name, value in credentials.items():
                set_key(settings.BASE_DIR / ".env", env_names[name], value)
            pgx_api.pm_key = credentials.get("api_key", pgx_api.pm_key)
            vv_api.vv_email = credentials.get("vv_email", vv_api.vv_email)
            vv_api.vv_password = credentials.get("vv_password", vv_api.vv_password)
            logger.info("Credentials entered for the live search saved to .env")

    # When result is returned from API, check if it is valid to store
    if not served_from_database:
        # data_unification sets Temporary_Failure when any source failed for a reason that
        # may pass (network, server error, login, parsing, VariantValidator, ClinPGx
        # guidelines). Those results are not stored, so the next search tries the APIs
        # again. Permanent answers (e.g. "not found, check input") are stored.
        has_temporary_failure = bool(result and result.get("Temporary_Failure"))

        if has_temporary_failure:
            logger.info("API return has temporary failures, result not stored in database")

        # Create result record if valid to store
        if result and not has_temporary_failure:
            result_instance = star_allele_result.objects.create(
                normalised_term=normalised_term,
                schema_version=CURRENT_SCHEMA_VERSION,
                search_return=result,
                reusable=True,
                expires_at=(now + RESULT_LIFETIME),
            )
            logger.info("search return for %s added to database", normalised_term)
               
    # Create search record and note where served from (db vs API)
    star_allele_search.objects.create(
        submitted_term=search_term,
        normalised_term=normalised_term,
        result=result_instance,
        served_from_database=served_from_database,
    )
    logger.info("new search record stored for %s", search_term)

    # Formats the nested dictionary over multiple lines for a more readable HTML display.
    result_display = pformat(
        result,
        sort_dicts=False,
        width=1
    )

    # Renders formatted result on the results page.
    return render(
        request,
        RESULTS_TEMPLATE,
        {
            "search_term": search_term,
            "result": result,
            "result_display":result_display,
            # Marks the page as a live search result, not from a data version.
            "live_search": True,
            "fetched_at": result_instance.fetched_at if result_instance else now,
        },
    )

# Label of the versioned reference database in settings.DATABASES
# (the data/pgx_vN.sqlite3 file built by preload_database).
# Defined once in settings.py
REFERENCE_DATABASE = settings.PGX_REFERENCE_DATABASE


def reference_search(request: HttpRequest) -> HttpResponse:
    """Search the versioned, read-only reference database.

    Looks the star allele up in the version file chosen by PGX_DATA_VERSION
    (data/pgx_vN.sqlite3), built ahead of time by the preload_database
    command. It never calls PharmVar, VariantValidator, CPIC or ClinPGx, so
    the same version always gives the same answer. When there is no result,
    the home page offers a live search (the search view) instead.

    Every search is recorded in the search history (star_allele_search) in
    the default database. The history row has no link to the result
    (result=None), because Django cannot link rows in two database files;
    the searched term and time are recorded instead.

    Parameters
    ----------
    request : HttpRequest
        The request from the search form on the home page.

    Returns
    -------
    HttpResponse
        The results page if the allele is in the version file; otherwise the
        home page with a message saying why there is no result.

    Notes
    -----
    Added for the preloaded database MVP (#47). The older live search view,
    which calls the services and caches results for 7 days, stays unchanged
    for the time being so its tests keep passing. TeamFour to decide whether
    the app should ever search live: if not, that view is removed, if so,
    its code is reused as a fallback for genes not in the version.
    View developed using code written by Claude AI.
    """
    # Steps to answer a search from the versioned database:
    # 1. Only accept a submitted form (POST), and refuse an empty search.
    # 2. Check the version file exists, and that its build finished.
    # 3. Record the search in the history.
    # 4. Look the allele up, and show the result or say why there is none.

    # Step 1: same input handling as the older search view.
    if request.method != "POST":
        logger.debug("Ignoring non-POST request.")
        return render(request, HOME_TEMPLATE)

    search_term = request.POST.get("star_allele", "").strip()
    if not search_term:
        return render(
            request,
            HOME_TEMPLATE,
            {"error_message": "Please enter a star allele.", "search_term": search_term},
            status=400,
        )
    # Same normalisation the build used when it saved each allele.
    normalised_term = search_term.upper()
    logger.info("Reference search for star allele: %s", search_term)

    # Step 2: check the file exists before Django opens it. SQLite would
    # otherwise quietly create an empty file and every search would miss.
    reference_file_path = Path(settings.DATABASES[REFERENCE_DATABASE]["NAME"])
    if not reference_file_path.exists():
        logger.error("Reference database file not found: %s", reference_file_path)
        return render(
            request,
            HOME_TEMPLATE,
            {
                "error_message": (
                    f"No reference database found ({reference_file_path.name}). "
                    "Build one with: python manage.py preload_database."
                ),
                "search_term": search_term,
            },
            status=503,
        )

    version_record = data_version.objects.using(REFERENCE_DATABASE).first()
    if version_record is None or not version_record.finished:
        logger.error("Reference database %s is not finished", reference_file_path)
        return render(
            request,
            HOME_TEMPLATE,
            {
                "error_message": (
                    f"The reference database ({reference_file_path.name}) is not "
                    "finished. Rerun preload_database to complete it."
                ),
                "search_term": search_term,
            },
            status=503,
        )

    # Step 3: record the search in the search history (db.sqlite3). The link
    # to the result stays empty because the result is in the versioned file
    # (see the second paragraph of the docstring).
    star_allele_search.objects.create(
        submitted_term=search_term,
        normalised_term=normalised_term,
        result=None,
        served_from_database=True,
    )

    # Step 4: look the allele up in the version file, by PharmVar ID
    # (e.g. PV03110) or by star allele name (e.g. CYP2C19*2).
    # The ID check matches is_PV in pgx_api.py.
    is_PV = (
        normalised_term.startswith("PV")
        and len(normalised_term) > 2
        and normalised_term[2:].isdigit()
    )
    reference_results = star_allele_result.objects.using(REFERENCE_DATABASE)
    if is_PV:
        stored_result = reference_results.filter(pharmvar_id=normalised_term).first()
    else:
        stored_result = reference_results.filter(
            normalised_term=normalised_term
        ).first()

    # A search that finds nothing is a normal answer, not an error, so these
    # pages return status 200. (A 404 makes Django log "Not Found" for the
    # page itself, which would mislead anyone reading the log.)
    if stored_result is None:
        logger.info(
            "%s not in data version %s", normalised_term, version_record.version
        )
        # The gene is the part before the "*", e.g. NUDT15 from NUDT15*2.
        searched_gene = normalised_term.split("*")[0]
        genes_in_version = version_record.genes.split()

        if is_PV:
            # Cannot know what gene a PharmVar ID belongs
            # to, so we can't give a gene-specific message.
            # Say which genes this version covers instead.
            not_found_message = (
                f"PharmVar ID {search_term} is not in data version "
                f"{version_record.version}, which covers {version_record.genes}."
            )
        elif searched_gene in genes_in_version:
            # The gene is built but the allele is not in this version.
            # It may be a typo, a retired allele or one added to
            # PharmVar after this version was built.
            built_on = f"{version_record.built_at:%d %b %Y}"
            not_found_message = (
                f"{search_term} is not in data version "
                f"{version_record.version} (built {built_on}). "
                "Check the allele name. If it was added to PharmVar "
                "after that date, a newer data version will include it."
            )
        else:
            # The gene itself is not in this version.
            not_found_message = (
                f"{search_term} is not in data version {version_record.version}, "
                f"which covers {version_record.genes}. Ask for {searched_gene} "
                "to be added."
            )

        return render(
            request,
            HOME_TEMPLATE,
            {
                "error_message": not_found_message,
                "search_term": search_term,
                # Shows a button to search the services live instead.
                "offer_live_search": True,
            },
        )

    if stored_result.status == "failed":
        logger.info(
            "%s failed in data version %s", normalised_term, version_record.version
        )
        return render(
            request,
            HOME_TEMPLATE,
            {
                "error_message": (
                    f"{search_term} could not be built in data version "
                    f"{version_record.version}, so no result is available."
                ),
                "search_term": search_term,
                "offer_live_search": True,
            },
        )

    logger.info(
        "%s answered from data version %s", normalised_term, version_record.version
    )
    result = stored_result.search_return
    return render(
        request,
        RESULTS_TEMPLATE,
        {
            "search_term": search_term,
            "result": result,
            "result_display": pformat(result, sort_dicts=False, width=1),
            # Shown on the results page, so the user knows which data answered.
            "data_version": version_record,
        },
    )


def links(request: HttpRequest) -> HttpResponse:
    """
    Renders the links page containing useful links.

    Args:
        request (HttpRequest): Incoming HTTP request for Useful Links page.

    Returns:
        HttpResponse: Rendered Useful Links page.
    """
    
    logger.debug("Rendering useful links page.")    
    
    return render(request, LINKS_TEMPLATE)
