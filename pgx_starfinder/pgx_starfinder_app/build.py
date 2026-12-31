"""Building blocks for the versioned, read-only reference database.

What this module does
---------------------
The preload_database command uses these functions to fill one versioned
database file. For the chosen genes it:

1. asks PharmVar for every current star allele (allele_names),
2. skips the alleles already saved in the file (already_stored),
3. looks up each remaining allele with data_unification, the same lookup the
   search page uses, retrying temporary failures,
4. decides whether each answer is complete, partial or failed (classify), and
5. saves each answer with that status and its PharmVar ID (build_alleles).

Because saved alleles are skipped, a build that stops partway can simply be
run again: it carries on where it stopped and only retries the failures.

Module developed using code written by Claude AI.
"""

import logging
import re
import time
from datetime import timedelta

import requests
from django.utils import timezone

from .models import star_allele_result
from .pgx_api import data_unification, pm_key, pm_url

logger = logging.getLogger(__name__)

# A PharmVar ID is "PV" followed by digits, for example PV00614 for CYP2C19*17.
PHARMVAR_ID_PATTERN = re.compile(r"^PV\d+$")

# Statuses that mean an allele is saved for good, so a rerun can skip it.
# Failed alleles are retried, so they are not final and not included here.
FINAL_STATUSES = ["complete", "partial"]


def allele_names(genes, pause=0.5):
    """List the current star allele names for the given genes from PharmVar.

    Makes one call per gene to PharmVar's gene endpoint (/genes/{symbol}),
    which returns every allele for that gene: core alleles and sub-alleles.
    Retired alleles, and names that are not star alleles (such as rsIDs),
    are left out, because the app searches by star allele name.

    Parameters
    ----------
    genes : list of str
        Gene symbols, for example ["NUDT15", "CYP2C19"].
    pause : float, optional
        Seconds to wait between genes, to stay within PharmVar's rate limit.

    Returns
    -------
    list of str
        Sorted star allele names, for example ["NUDT15*1", "NUDT15*1.001", ...].

    Raises
    ------
    requests.RequestException
        If PharmVar cannot be reached, or returns an error other than 404, so
        a build never runs on an incomplete list.

    Notes
    -----
    A gene PharmVar does not know (HTTP 404) is logged as a warning and
    skipped here, and the other genes' alleles are still returned. This
    function does not decide whether a missing gene is acceptable: the
    preload_database command checks the list afterwards and refuses to build
    if any requested gene has no star alleles.
    """
    request_headers = {"accept": "application/json", "api-key": pm_key}
    all_allele_names = set()

    for gene_symbol in genes:
        response = requests.get(
            f"{pm_url}/genes/{gene_symbol}",
            headers=request_headers,
            timeout=60,
        )

        # Unknown gene: warn and move on to the next one.
        if response.status_code == 404:
            logger.warning(
                "PharmVar has no gene %s, so it is skipped", gene_symbol
            )
            continue

        # Any other error stops the build (see Raises).
        response.raise_for_status()

        # Keep only active star alleles.
        gene_allele_names = set()
        for allele in response.json().get("alleles", []):
            allele_name = allele.get("alleleName") or ""
            is_star_allele = "*" in allele_name
            is_active = allele.get("activeInd", True)
            if is_star_allele and is_active:
                gene_allele_names.add(allele_name)

        # Log the count per gene, so the log shows progress and can be
        # checked against PharmVar's website.
        logger.info(
            "PharmVar has %d star alleles for %s",
            len(gene_allele_names),
            gene_symbol,
        )
        all_allele_names.update(gene_allele_names)
        time.sleep(pause)

    return sorted(all_allele_names)


def classify(result):
    """Decide what to do with one data_unification result.

    Parameters
    ----------
    result : dict or None
        The dictionary returned by data_unification for one allele.

    Returns
    -------
    str
        "retry" if a source failed for a reason that may pass (a temporary
        failure), so the allele should be tried again.
        "partial" if every source answered but at least one permanently had
        nothing to give (for example no drug information).
        "complete" if every source answered with data.
    """
    # No result, or a temporary failure flagged by data_unification.
    if not result or result.get("Temporary_Failure"):
        return "retry"

    # data_unification explains permanently missing data in fields ending
    # "Missing_Reason". Any non-empty reason makes the result partial.
    missing_reasons = [
        reason
        for field_name, reason in result.items()
        if field_name.endswith("Missing_Reason")
    ]
    if any(missing_reasons):
        return "partial"

    return "complete"


def pharmvar_id_from(result):
    """Get the PharmVar ID from a data_unification result.

    Parameters
    ----------
    result : dict or None
        The dictionary returned by data_unification for one allele.

    Returns
    -------
    str
        The PharmVar ID, for example "PV00614", or "" if the result has no
        real ID.

    Notes
    -----
    When PharmVar fails, the PharmVar_ID field holds an error message instead
    of an ID, so the value is only kept if it looks like an ID.
    """
    allele_data = (result or {}).get("Allele_Data") or {}
    pharmvar_id = allele_data.get("PharmVar_ID") or ""
    if PHARMVAR_ID_PATTERN.match(pharmvar_id):
        return pharmvar_id
    return ""


def already_stored(schema_version, database="default"):
    """List the alleles already saved for good, so a rerun can skip them.

    Parameters
    ----------
    schema_version : str
        Only results saved with this schema version count.
    database : str, optional
        Name of the database in settings.DATABASES, for example "reference".

    Returns
    -------
    set of str
        Normalised names of alleles saved as complete or partial. Failed
        alleles are not included, so they are tried again.
    """
    saved_results = star_allele_result.objects.using(database).filter(
        schema_version=schema_version, status__in=FINAL_STATUSES
    )
    return set(saved_results.values_list("normalised_term", flat=True))


def build_alleles(
    names, schema_version, database="default", max_retries=2, pause=1.0
):
    """Look up and save every allele that is not saved yet.

    Parameters
    ----------
    names : list of str
        Star allele names to build, for example from allele_names().
    schema_version : str
        Schema version saved with each result.
    database : str, optional
        Name of the database to save into, for example "reference".
    max_retries : int, optional
        How many times to retry an allele after a temporary failure.
    pause : float, optional
        Seconds to wait after each lookup, to stay within PharmVar's limit of
        2 calls per second.

    Returns
    -------
    dict
        Counts for this run: {"complete": n, "partial": n, "failed": n,
        "skipped": n}.

    Raises
    ------
    django.db.DatabaseError
        If the database cannot be written, for example when its tables have
        not been created.

    Notes
    -----
    An allele that still fails after its retries is saved as "failed", so the
    next run tries it again. Any unexpected error from data_unification is not
    caught, so the build stops; results saved before the error are kept, and
    a rerun carries on from there.
    """
    # Steps for each allele:
    # 1. Skip it if it is already saved as complete or partial.
    # 2. Look it up, retrying temporary failures up to max_retries times.
    # 3. Save the answer with its status and PharmVar ID.
    # 4. Count and log the outcome.
    counts = {"complete": 0, "partial": 0, "failed": 0, "skipped": 0}
    saved_names = already_stored(schema_version, database)

    for allele_name in names:
        # Step 1: same normalisation as the search page, so a search finds
        # the saved row.
        normalised_name = allele_name.strip().upper()
        if normalised_name in saved_names:
            counts["skipped"] += 1
            continue

        # Step 2: look the allele up, retry while the failure is temporary.
        retries_used = 0
        while True:
            result = data_unification(allele_name)
            outcome = classify(result)
            time.sleep(pause)
            if outcome != "retry" or retries_used >= max_retries:
                break
            retries_used += 1
            logger.info(
                "Temporary failure for %s, retry %d of %d",
                allele_name,
                retries_used,
                max_retries,
            )

        # Step 3: save the answer. Still "retry" after all retries means failed.
        status = "failed" if outcome == "retry" else outcome
        star_allele_result.objects.using(database).update_or_create(
            normalised_term=normalised_name,
            schema_version=schema_version,
            defaults={
                "search_return": result,
                "status": status,
                "pharmvar_id": pharmvar_id_from(result),
                # Set at build time, read at search time: a failed result is
                # marked not reusable, so a search never presents it as a
                # valid answer.
                "reusable": status != "failed",
                # expires_at is still required by the model. A versioned file
                # does not expire, so use a date far in the future until the
                # field is removed.
                "expires_at": timezone.now() + timedelta(days=365 * 100),
            },
        )

        # Step 4: count and log. Failures are warnings, so they stand out.
        counts[status] += 1
        if status == "failed":
            logger.warning(
                "Stored %s as failed after %d retries",
                allele_name,
                retries_used,
            )
        else:
            logger.info("Stored %s as %s", allele_name, status)

    return counts
