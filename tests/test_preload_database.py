"""Tests for the preload_database management command.

Covers pgx_starfinder/pgx_starfinder_app/management/commands/
preload_database.py, the command that builds a versioned, read-only
reference database (data/pgx_vN.sqlite3) for chosen genes.

Tests 1 to 5 are integration tests: each one runs the real command, so
Django's command handling, the build module (build_alleles, classify,
retries), real SQLite version files (pgx_vN.sqlite3, made in pytest's
temporary folder) and the data_version records all work together. Only what
lies outside the project is faked so that tests are fast, use no credentials
or tokens and can run in CI.

Note: tests 6 and 7 are unit tests. They check the function current_commit
directly with git faked: test 6 for clean and edited code, test 7 for git
itself failing.

No test calls a real service or reads the real git repository, and each
test builds its version files in pytest's temporary folder, never in the
real data/ folder. The test copy of the versioned database is a file set up
in tests/conftest.py.

How the fakes and the tests fit together
----------------------------------------
fake_build (fixture: runs before every build test, resets after)
|
+-- fake_current_commit()    replaces current_commit  -> which code built it
+-- fake_allele_names()      replaces PharmVar list   -> alleles per gene
+-- skip_sleep()             replaces time.sleep      -> no waiting
`-- fake_data_unification()  replaces the 4 services  -> result per allele
      +-- called_alleles     tests read it: which alleles were looked up
      `-- failing_alleles    tests fill it: which alleles should fail

run_command()  ->  the real preload_database command, using the fakes

Tests
+-- 1 first build
|     fake_allele_names gives *1, *2 -> fake_data_unification answers both
|     -> checks the real file and data_version row
|
+-- 2 rerun after failure
|     failing_alleles = {*2} -> fails 3 times (first try + 2 retries)
|     -> checks called_alleles count, version unfinished
|     clear failing_alleles -> run again -> called_alleles is only *2
|     -> version finished
|
+-- 3 finished version refused
|     build v1 -> build v1 again -> refused before any fake is called
|     -> called_alleles unchanged, v2 builds its own file
|
+-- 4 unfinished version guarded
|     failing_alleles = {*2} leaves v1 unfinished
|     -> other gene: refused
|     -> fake_changed_commit() gives another commit: refused
|
+-- 5 misspelt gene
|     fake_allele_names has nothing for NUTD15 -> refused
|     -> called_alleles empty: fake_data_unification never called
|
+-- 6 current_commit (unit test; doesn't use fake_build)
|     fake_run() replaces subprocess.run (git status, git rev-parse HEAD)
|     -> clean: returns the commit;  " M build.py": refused
|
`-- 7 current_commit when git fails (unit test; doesn't use fake_build)
      fake_run() raises CalledProcessError
      -> refused: "Could not read the git commit"

Tests developed using code written by Claude AI.
"""

import subprocess
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections

from pgx_starfinder.pgx_starfinder_app import build
from pgx_starfinder.pgx_starfinder_app.management.commands import (
    preload_database,
)
from pgx_starfinder.pgx_starfinder_app.models import (
    data_version,
    star_allele_result,
)

# The label of the versioned database, taken from preload_database.py, so
# the tests always use the same database the command writes to.
REFERENCE_DATABASE = preload_database.REFERENCE_DATABASE

# The command writes to the versioned database, and Django's own tables live
# in "default", so the tests need access to both.
BOTH_DATABASES = ["default", REFERENCE_DATABASE]

# Made-up commit hashes (40 characters, like real ones) for the code doing
# the build. FAKE_COMMIT is the normal one, OTHER_FAKE_COMMIT is for the
# code having changed since a build started.
FAKE_COMMIT = "a" * 40
OTHER_FAKE_COMMIT = "b" * 40

# The made up genes the fake PharmVar knows. Each has two star alleles.
KNOWN_FAKE_GENES = ["TESTGENE", "OTHERGENE"]
FAKE_ALLELE_NUMBERS = [1, 2]

# build_alleles retries a temporary failure up to 2 times by default, so an
# allele that keeps failing is asked about 1 + 2 = 3 times in one run.
RETRIES_PER_FAILED_ALLELE = 2
ATTEMPTS_PER_FAILED_ALLELE = 1 + RETRIES_PER_FAILED_ALLELE


@pytest.fixture
def fake_build(tmp_path, settings, monkeypatch):
    """Run the command against fakes, in a temporary folder.

    Replaces every outside dependency of the command with a fake, so a test
    can run a real build, then puts the versioned database connection back
    afterwards.

    Parameters
    ----------
    tmp_path : pathlib.Path
        pytest's temporary folder for this test. Version files are written
        here instead of the real data/ folder.
    settings : pytest_django.fixtures.SettingsWrapper
        pytest-django's fixture for changing a setting during one test.
        Changes are undone automatically when the test ends.
    monkeypatch : pytest.MonkeyPatch
        pytest's fixture for replacing functions during one test. Changes
        are undone automatically when the test ends.

    Yields
    ------
    dict
        "called_alleles": every allele name the fake services were asked
        about, in order, so a test can check what was (and was not) looked
        up.
        "failing_alleles": allele names that should fail temporarily. A
        test adds names to it before running the command.
        "version_folder": the temporary folder the version files are
        written to.
    """
    # Steps:
    # 1. Send version files to the temporary folder.
    # 2. Replace the git commit, PharmVar's allele list and the pauses.
    # 3. Replace data_unification with a fake that can be told to fail.
    # 4. Remember where the versioned database points, run the test, then
    #    point it back.

    # Step 1: version files go into the temporary folder, not data/.
    settings.DATA_DIR = tmp_path

    # Step 2: The git commit, PharmVar's allele list and the waits between
    # calls are all replaced, so nothing outside the test is touched.
    def fake_current_commit():
        """Stand in for current_commit: always the same made-up hash."""
        return FAKE_COMMIT

    monkeypatch.setattr(
        preload_database, "current_commit", fake_current_commit
    )

    def fake_allele_names(genes):
        """Stand in for build.allele_names (PharmVar's gene endpoint).

        Parameters
        ----------
        genes : iterable of str
            Gene symbols, already tidied by the command.

        Returns
        -------
        list of str
            Two star alleles (*1 and *2) for each known gene, sorted. Any
            other symbol has none, like a typo or a gene PharmVar does not
            cover.
        """
        allele_name_list = []
        for gene in genes:
            if gene not in KNOWN_FAKE_GENES:
                # A gene the fake PharmVar doesn't know
                # (e.g. a typo) gets no star alleles.
                continue
            for allele_number in FAKE_ALLELE_NUMBERS:
                allele_name_list.append(f"{gene}*{allele_number}")
        return sorted(allele_name_list)

    monkeypatch.setattr(preload_database, "allele_names", fake_allele_names)

    def skip_sleep(seconds):
        """Stand in for time.sleep, so the tests do not wait.

        The build calls time.sleep after each lookup, to stay within
        PharmVar's limit of 2 calls per second. Faked services have no
        such limit so this returns immediately without waiting.

        Parameters
        ----------
        seconds : float
            The pause the build asks for. Accepted so the call matches
            time.sleep, then ignored.

        Returns
        -------
        None
            Always None, the same as time.sleep.
        """

    monkeypatch.setattr(build.time, "sleep", skip_sleep)

    # Step 3: A fake data_unification. It records every call and fails
    # temporarily for any name a test has put in failing_alleles.
    called_alleles = []
    failing_alleles = set()

    def fake_data_unification(allele_name):
        """Stand in for data_unification (all four services).

        Parameters
        ----------
        allele_name : str
            The star allele being built, for example "TESTGENE*1".

        Returns
        -------
        dict
            A temporary failure if the name is in failing_alleles, otherwise
            a valid result with a made up PharmVar ID ending in the allele
            number (for example PV00001 for *1).
        """
        called_alleles.append(allele_name)

        if allele_name in failing_alleles:
            temporary_failure_result = {
                "Valid": False,
                "Temporary_Failure": True,
            }
            return temporary_failure_result

        allele_number = allele_name.split("*")[1]
        fake_pharmvar_id = f"PV0000{allele_number}"
        valid_result = {
            "Valid": True,
            "Temporary_Failure": False,
            "Allele_Data": {"PharmVar_ID": fake_pharmvar_id},
        }
        return valid_result

    monkeypatch.setattr(build, "data_unification", fake_data_unification)

    # Step 4: the command points the reference database connection (Django's
    # "reference" entry) at its own version file (pgx_vN.sqlite3 in tmp_path).
    # Remember the path of the test database file (the one conftest.py sets
    # up for the whole test run), and put it back afterwards, so later tests
    # use the test database file again.
    reference_connection = connections[REFERENCE_DATABASE]
    original_test_file_path = reference_connection.settings_dict["NAME"]

    yield {
        "called_alleles": called_alleles,
        "failing_alleles": failing_alleles,
        "version_folder": tmp_path,
    }

    # After the test: close the version file and point back to the test copy.
    reference_connection.close()
    reference_connection.settings_dict["NAME"] = original_test_file_path


def run_command(data_version_number=1, gene_symbols=("TESTGENE",)):
    """Run preload_database as if from the terminal, and capture its output.

    Parameters
    ----------
    data_version_number : int, optional
        The --data-version number. Default 1.
    gene_symbols : tuple of str, optional
        The --genes symbols. Default ("TESTGENE",).

    Returns
    -------
    str
        Everything the command printed with self.stdout.write.
    """
    # The command writes to captured_output instead of the terminal,
    # so tests can read what it said.
    captured_output = StringIO()
    call_command(
        "preload_database",
        "--data-version",
        str(data_version_number),
        "--genes",
        *gene_symbols,
        stdout=captured_output,
    )
    return captured_output.getvalue()


def version_file(version_folder, data_version_number):
    """Return the path of a database file, as named by the command.

    Parameters
    ----------
    version_folder : pathlib.Path
        The folder the version files are written to.
    data_version_number : int
        The data version number N.

    Returns
    -------
    pathlib.Path
        version_folder / "pgx_vN.sqlite3".
    """
    return version_folder / f"pgx_v{data_version_number}.sqlite3"


@pytest.mark.django_db(databases=BOTH_DATABASES, transaction=True)
def test_first_build_creates_and_records_version_file(fake_build):
    """A first build creates the database file, stores the results there and
    records the build metadata in a finished data_version row.

    Also checks the genes are tidied (repeated and lower-case symbols become
    one upper case symbol), and that nothing is written to the default
    (search history) database.
    """
    # Run: Build version 1 with "testgene" and "TESTGENE". This checks the
    # command upper-cases gene symbols and removes duplicates. Otherwise the
    # genes stored in data_version would not match the upper case genes that
    # reference_search compares them with, or the genes given on a resume.
    command_output = run_command(gene_symbols=("testgene", "TESTGENE"))

    # Check: the database file exists in the temporary folder.
    version_1_file = version_file(fake_build["version_folder"], 1)
    assert version_1_file.exists()

    # Check: the data_version row records the build. Two alleles were built
    # (TESTGENE*1 and *2), the genes were tidied to one symbol, and with no
    # failures, the version is marked finished.
    version_record = data_version.objects.using(REFERENCE_DATABASE).get()
    assert version_record.version == 1
    assert version_record.genes == "TESTGENE"
    assert version_record.code_commit == FAKE_COMMIT
    assert version_record.result_count == 2
    assert version_record.finished is True

    # Check: both alleles are stored in the database file.
    stored_allele_names = star_allele_result.objects.using(
        REFERENCE_DATABASE
    ).values_list("normalised_term", flat=True)
    assert sorted(stored_allele_names) == ["TESTGENE*1", "TESTGENE*2"]

    # Check: nothing was written to the default (search history) database.
    results_in_default_database = star_allele_result.objects.using("default")
    assert not results_in_default_database.exists()

    # Check: the command reported success.
    assert "Version 1 finished" in command_output


@pytest.mark.django_db(databases=BOTH_DATABASES, transaction=True)
def test_rerun_retries_only_failures_then_finishes(fake_build):
    """A version with a failed allele is not finished, rerunning retries only
    that allele, and the version is finished once it succeeds."""
    failing_allele = "TESTGENE*2"

    # Run 1: Add TESTGENE*2 to failing_alleles. fake_data_unification then
    # returns Temporary_Failure: True for it on every attempt.
    fake_build["failing_alleles"].add(failing_allele)
    command_output = run_command()

    # Check: The version is not finished, because one allele failed.
    version_record = data_version.objects.using(REFERENCE_DATABASE).get()
    assert version_record.finished is False
    assert "not finished" in command_output

    # Check: data_unification was called 3 times for TESTGENE*2
    # (1 try + 2 retries, ATTEMPTS_PER_FAILED_ALLELE).
    attempts_at_failing_allele = fake_build["called_alleles"].count(
        failing_allele
    )
    assert attempts_at_failing_allele == ATTEMPTS_PER_FAILED_ALLELE

    # Run 2: clear failing_alleles, so fake_data_unification now succeeds
    # for TESTGENE*2 (as if the services had recovered). Clear
    # called_alleles too, so only this run's calls are counted.
    fake_build["failing_alleles"].clear()
    fake_build["called_alleles"].clear()
    command_output = run_command()

    # Check: data_unification was called once, for TESTGENE*2 only.
    # build_alleles skipped TESTGENE*1 because it is stored as complete.
    # TESTGENE*2 was stored as failed, so it was tried again.
    assert fake_build["called_alleles"] == [failing_allele]

    # Check: with no failures left, the version is now finished.
    version_record = data_version.objects.using(REFERENCE_DATABASE).get()
    assert version_record.finished is True
    assert version_record.result_count == 2
    assert "Version 1 finished" in command_output


@pytest.mark.django_db(databases=BOTH_DATABASES, transaction=True)
def test_finished_version_is_refused_but_a_new_version_is_built(fake_build):
    """A finished version is never changed; a new version number gets its own
    file."""
    version_folder = fake_build["version_folder"]

    # Run 1: Build version 1 to the end. Save the length of called_alleles,
    # so the next check can show the refused run made no data_unification
    # calls.
    run_command(data_version_number=1)
    calls_after_first_build = len(fake_build["called_alleles"])

    # Run 2: building version 1 again is refused.
    with pytest.raises(CommandError, match="is finished"):
        run_command(data_version_number=1)

    # Check: The refused run asked the services nothing.
    calls_after_refused_build = len(fake_build["called_alleles"])
    assert calls_after_refused_build == calls_after_first_build

    # Run 3: A new version number is built into its own file.
    run_command(data_version_number=2)

    # Check: both version files exist side by side; version 1 was kept.
    assert version_file(version_folder, 1).exists()
    assert version_file(version_folder, 2).exists()


@pytest.mark.django_db(databases=BOTH_DATABASES, transaction=True)
def test_unfinished_version_refuses_other_genes_or_other_commit(
    fake_build, monkeypatch
):
    """An unfinished version can only be resumed with the same genes and
    code, so one version never mixes genes or code."""
    # Run 1: leave version 1 unfinished, with TESTGENE*2 failing.
    fake_build["failing_alleles"].add("TESTGENE*2")
    run_command()

    # Check: resuming with different genes is refused.
    with pytest.raises(CommandError, match="was started for TESTGENE"):
        run_command(gene_symbols=("OTHERGENE",))

    # Check: resuming from a different commit is refused.
    def fake_changed_commit():
        """Stand in for current_commit after the code has changed."""
        return OTHER_FAKE_COMMIT

    monkeypatch.setattr(
        preload_database, "current_commit", fake_changed_commit
    )
    # preload_database raises CommandError. pytest.raises passes only if the
    # message contains "was started with commit".
    with pytest.raises(CommandError, match="was started with commit"):
        run_command()


@pytest.mark.django_db(databases=BOTH_DATABASES, transaction=True)
def test_gene_without_star_alleles_is_refused_and_no_file_created(fake_build):
    """If PharmVar has no star alleles for one of the genes (for example a
    typo), nothing is built and no version file is created."""
    # NUTD15 is a typo for NUDT15, so the fake PharmVar has no alleles for it.
    misspelt_gene = "NUTD15"

    # Run: ask for one known gene and the misspelt one.
    expected_refusal = f"no star alleles for {misspelt_gene}"
    with pytest.raises(CommandError, match=expected_refusal):
        run_command(gene_symbols=("TESTGENE", misspelt_gene))

    # Check: The refusal came before any file or service call, so the
    # valid gene (TESTGENE) was not built either.
    version_1_file = version_file(fake_build["version_folder"], 1)
    assert not version_1_file.exists()
    assert fake_build["called_alleles"] == []


def test_current_commit_refuses_uncommitted_changes(monkeypatch):
    """current_commit returns the commit for clean code and refuses edited
    code, so every version can be traced to committed code."""

    # current_commit runs git with subprocess.run and reads the .stdout of
    # what it returns (a subprocess.CompletedProcess object). fake_run below
    # must return something with a .stdout too, so this small class makes one.
    class FakeCompletedProcess:
        """Stand in for the CompletedProcess object subprocess.run returns.

        Only stdout is needed, because current_commit reads nothing else.

        Parameters
        ----------
        stdout : str
            What the git command would have printed.
        """

        def __init__(self, stdout):
            # Store the text, so current_commit can read it as .stdout.
            self.stdout = stdout

    # What the fake `git status --porcelain` prints. Empty means no tracked
    # file has changed, so current_commit returns the commit hash.
    # fake_run reads this variable each time it is called, not when it is
    # defined. So when the test sets it to " M ...build.py" further down,
    # the next call to current_commit sees an edited file and refuses.
    git_status_output = ""

    def fake_run(command, **kwargs):
        """Answer `git status` and `git rev-parse HEAD` without running git.

        Parameters
        ----------
        command : list of str
            The git command the code tried to run.
        **kwargs
            Other subprocess.run options, ignored.

        Returns
        -------
        FakeCompletedProcess
            The status output for `git status`, otherwise the fake commit.
        """
        is_status_command = "status" in command
        if is_status_command:
            return FakeCompletedProcess(git_status_output)
        # git rev-parse HEAD prints the commit hash and a new line.
        return FakeCompletedProcess(FAKE_COMMIT + "\n")

    monkeypatch.setattr(preload_database.subprocess, "run", fake_run)

    # Check: clean code, so the commit hash is returned.
    assert preload_database.current_commit() == FAKE_COMMIT

    # Check: a tracked file has been edited, so the build is refused.
    git_status_output = " M pgx_starfinder/pgx_starfinder_app/build.py\n"
    with pytest.raises(CommandError, match="Commit your changes"):
        preload_database.current_commit()


def test_current_commit_refuses_when_git_fails(monkeypatch):
    """current_commit refuses to build if git cannot be run, for example
    when git is not installed or the folder is not a git repository."""

    # fake_run stands in for subprocess.run when git fails. It raises the
    # same error subprocess.run raises when a git command exits with an error.
    def fake_run(command, **kwargs):
        """Raise CalledProcessError, as subprocess.run does when git fails."""
        raise subprocess.CalledProcessError(returncode=128, cmd=command)

    monkeypatch.setattr(preload_database.subprocess, "run", fake_run)

    # Check: current_commit catches the git error and raises CommandError.
    # pytest.raises passes only if the message contains
    # "Could not read the git commit".
    with pytest.raises(CommandError, match="Could not read the git commit"):
        preload_database.current_commit()
