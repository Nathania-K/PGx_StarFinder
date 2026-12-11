"""
Building blocks for the versioned, read-only database.

The preload_database command (added later) uses these functions to fill one
database file per version: it lists the alleles for the chosen genes, skips the
ones already stored, runs data_unification on the rest, and stores each result
with a status.

Written as a spike for the preloaded database feature. Module developed
using code written by Claude AI.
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

# A PharmVar ID is "PV" followed by digits, e.g. PV00614 for CYP2C19*17.
PHARMVAR_ID_PATTERN = re.compile(r"^PV\d+$")


def allele_names(genes, pause=0.5):
    """
    Lists the star allele names for the given genes from the PharmVar API.

    Makes one call per gene to PharmVar's gene endpoint, which returns every
    current allele for that gene, core alleles and sub-alleles, with retired
    alleles left out. Returns a sorted list such as ["CYP2C19*1", ...].
    A gene PharmVar does not know (HTTP 404) is logged as a warning and skipped.
    pause is the wait in seconds between genes, to stay within PharmVar's limit.

    Raises:
        requests.RequestException: if PharmVar cannot be reached or returns an
            error other than 404, so a build never runs on an incomplete list.
    """
    headers = {"accept": "application/json", "api-key": pm_key}
    names = set()
    for gene in genes:
        response = requests.get(f"{pm_url}/genes/{gene}", headers=headers, timeout=60)
        if response.status_code == 404:
            logger.warning("PharmVar has no gene %s, so it is skipped", gene)
            continue
        response.raise_for_status()
        gene_names = set()
        for allele in response.json().get("alleles", []):
            name = allele.get("alleleName") or ""
            # Only active star alleles: the app searches star allele names.
            if "*" in name and allele.get("activeInd", True):
                gene_names.add(name)
        # Log the number of star alleles found for each gene, 
        # so the log shows progress and can be checked against PharmVar's website.
        logger.info("PharmVar has %d star alleles for %s", len(gene_names), gene)
        names.update(gene_names)
        time.sleep(pause)
    return sorted(names)


def classify(result):
    """
    Decides what to do with one data_unification result.

    "retry": a source failed for a reason that may pass, so try again.
    "partial": every source answered, but at least one permanently had nothing.
    "complete": every source answered with data.
    """
    if not result or result.get("Temporary_Failure"):
        return "retry"
    reasons = [value for key, value in result.items() if key.endswith("Missing_Reason")]
    if any(reasons):
        return "partial"
    return "complete"


def pharmvar_id_from(result):
    """Returns the PharmVar ID from a result, or "" if there is no real ID."""
    allele_data = (result or {}).get("Allele_Data") or {}
    pharmvar_id = allele_data.get("PharmVar_ID") or ""
    # When PharmVar fails, this field holds the error message instead of an ID.
    return pharmvar_id if PHARMVAR_ID_PATTERN.match(pharmvar_id) else ""


def already_stored(schema_version, database="default"):
    """Returns the names stored as complete or partial, so a rerun can skip them."""
    return set(
        star_allele_result.objects.using(database)
        .filter(schema_version=schema_version, status__in=["complete", "partial"])
        .values_list("normalised_term", flat=True)
    )


def build_alleles(names, schema_version, database="default", max_retries=2, pause=1.0):
    """
    Runs data_unification for each allele not yet stored, and stores the result
    with a status.

    A temporary failure is retried up to max_retries times. If it still fails, the
    result is stored as "failed", so the next run tries it again.
    pause is the wait in seconds between calls, to stay within PharmVar's limit
    of 2 calls per second.
    Returns a count of results by status.

    Raises:
        django.db.DatabaseError: if the database cannot be written, for example
            when migrations have not been run.
        Any unexpected error from data_unification is not caught, so the build
        stops. Results stored before the error are kept, and a rerun carries on.
    """
    counts = {"complete": 0, "partial": 0, "failed": 0, "skipped": 0}
    done = already_stored(schema_version, database)

    for name in names:
        # Same normalisation as the search view, so a search finds the stored row.
        normalised_term = name.strip().upper()
        if normalised_term in done:
            counts["skipped"] += 1
            continue

        attempts = 0
        while True:
            result = data_unification(name)
            outcome = classify(result)
            time.sleep(pause)
            if outcome != "retry" or attempts >= max_retries:
                break
            attempts += 1
            logger.info(
                "Temporary failure for %s, retry %d of %d", name, attempts, max_retries
            )

        status = "failed" if outcome == "retry" else outcome
        star_allele_result.objects.using(database).update_or_create(
            normalised_term=normalised_term,
            schema_version=schema_version,
            defaults={
                "search_return": result,
                "status": status,
                "pharmvar_id": pharmvar_id_from(result),
                # A failed result must not be reused by search, so the app
                # contacts the services again.
                "reusable": status != "failed",
                # expires_at is still required by the model. A versioned file does not
                # expire, so use a date far in the future until the field is removed.
                "expires_at": timezone.now() + timedelta(days=365 * 100),
            },
        )
        counts[status] += 1
        if status == "failed":
            # A warning, so failures stand out in the log and can be filtered.
            logger.warning("Stored %s as failed after %d retries", name, attempts)
        else:
            logger.info("Stored %s as %s", name, status)

    return counts
