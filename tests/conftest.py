"""Shared pytest fixtures for the PGxStarFinder tests.

Pytest loads this file automatically before running any test in this
folder, so fixtures defined here are available to every test file.

Module developed using code written by Claude AI.
"""

import pytest
from django.conf import settings


@pytest.fixture(scope="session")
def django_db_modify_db_settings(
    django_db_modify_db_settings_parallel_suffix, tmp_path_factory
):
    """Give the versioned database's test copy a temporary file.

    pytest-django calls this fixture once, just before it creates the test
    databases. Its documentation recommends overriding this fixture to
    change where a test database is stored. This override keeps
    pytest-django's own behaviour and adds one change - the versioned
    (reference) database's test copy is a file in pytest's temporary
    folder instead of an in-memory database.

    Parameters
    ----------
    django_db_modify_db_settings_parallel_suffix : None
        pytest-django's original fixture requests this, so this override
        requests it too, to keep the rest of pytest-django's setup exactly
        as it was for existing tests. It returns nothing (None); it only
        adjusts database settings, and only when tests run across several
        processes, which this project does not do.
    tmp_path_factory : pytest.TempPathFactory
        pytest's session-wide temporary folder maker. It is used instead
        of tmp_path because the test databases are created before any
        single test runs.

    Returns
    -------
    None
        The fixture changes settings.DATABASES in place.

    Notes
    -----
    The preload_database command builds into the file for the version it
    is given (data/pgx_vN.sqlite3, where N is the --data-version number).
    To point the versioned database at that file, it closes the current
    connection, changes the file name in the settings, and lets Django
    reconnect to the new file.

    During tests Django normally keeps each test database in memory and never
    closes it, because closing it would lose its data. Pointing the
    versioned database at another file needs the connection to close, so
    the versioned database's test copy is stored as a file instead, which
    can be closed and reopened without losing anything. This lets the
    command point at its version file in tests, and prevents the
    preload_database tests failing.

    Research: The pytest-django documentation says (for pytest-django
    4.14.0, the version in requirements.txt):

    - django_db_modify_db_settings lets a project change
      settings.DATABASES just before pytest-django sets up the test
      databases, and the documentation names it as the fixture to override
      to customise where a test database is stored.
    - Fixtures like this can be overridden in a project's own
      conftest.py (this file).
    - pytest-django's own code defines the original fixture to run once
      per test run (scope="session"), this override does the same.

    Documentation:
    https://pytest-django.readthedocs.io/en/stable/database.html
    (section: django_db_modify_db_settings)
    """
    # Step 1: make a fresh temporary folder for this test run.
    # Pytest keeps the last few runs' folders and removes older ones itself.
    test_folder = tmp_path_factory.mktemp("reference_db")

    # Step 2: find the versioned database's settings.
    reference_settings = settings.DATABASES[settings.PGX_REFERENCE_DATABASE]

    # Step 3: tell Django to create the test copy of the versioned database
    # as a file in the temporary folder. For SQLite, NAME is the path of the
    # database file. Only the test NAME is changed for the test, and the
    # other test settings Django has already filled in are kept.
    reference_settings["TEST"]["NAME"] = str(
        test_folder / "test_reference.sqlite3"
    )
