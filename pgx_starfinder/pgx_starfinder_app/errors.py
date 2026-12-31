"""
Shared error handling for the external API modules.

The module:
Converts failed requests (HTTP errors, network failures, unreadable responses) into a
standard result dictionary.

Used by pgx_api.py and vv_api.py so every
failed call returns the same Valid/Reason/Temporary structure.
"""

import logging

import requests

logger = logging.getLogger(__name__)


def handle_request_error(
    error, api_name="API", context="consult", item_in_url=True
):
    """
    Takes any requests exception and returns a standardised result dictionary.
    HTTP errors go to handle_http_error; everything else (no connection, timeout,
    unreadable response) may work later, so it is temporary.
    """
    if isinstance(error, requests.exceptions.HTTPError):
        return handle_http_error(error, api_name, context, item_in_url)

    # In requests, an invalid JSON body is also a RequestException, but it is not a network failure.
    if isinstance(error, requests.exceptions.JSONDecodeError):
        reason = (
            f"{api_name} returned an unreadable response, please try again."
        )
    else:
        reason = f"Network failure during {api_name} consult: {error}, please try again."
    logger.error("%s request failed during %s: %s", api_name, context, error)
    return {"Valid": False, "Reason": reason, "Temporary": True}


def handle_http_error(
    error, api_name="API", context="consult", item_in_url=True
):
    """
    Takes an HTTPError object and returns a standardised result dictionary.

    item_in_url: whether the thing searched for is part of the URL (e.g. PharmVar
    /alleles/CYP2D6*1). Only then does a 404 mean "item not found". Otherwise
    (CPIC, VariantValidator) a 404 means the API itself is broken.
    """
    response = getattr(error, "response", None)
    status_code = response.status_code if response is not None else None

    # The only permanent answer: the item doesn't exist, so the result may be stored.
    if status_code == 404 and item_in_url:
        logger.warning(
            "%s returned 404 during %s: %s", api_name, context, error
        )
        return {
            "Valid": False,
            "Reason": f"Item not found in {api_name}, check input.",
            "Temporary": False,
        }

    # Everything else may work later, so the result must not be stored.
    if status_code in (401, 403):
        reason = f"{api_name} API unauthorised, contact IT."
    elif status_code == 404:
        reason = f"{api_name} endpoint not found or unavailable, please try again later."
    else:
        reason = f"HTTP Error {status_code} during {context}: {error}, please try again."
    logger.error(
        "%s returned HTTP %s during %s: %s",
        api_name,
        status_code,
        context,
        error,
    )
    return {"Valid": False, "Reason": reason, "Temporary": True}
