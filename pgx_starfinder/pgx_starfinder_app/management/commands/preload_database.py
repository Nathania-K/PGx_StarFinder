"""Build one versioned, read-only reference database file.

PharmVar, VariantValidator, CPIC and ClinPGx are called for every star
allele of the chosen genes, and answers are saved in a database file.
The app then searches that file and makes no service calls.

Each build is saved as its own numbered file (data/pgx_v1.sqlite3,
data/pgx_v2.sqlite3, ...). Once a version is finished it is never changed, so
the same version always gives the same answer. A newer build gets a new
number instead of overwriting the old one.

Each version file holds two tables:

- star_allele_result: one row per star allele, with the saved answer, its
  status (complete, partial or failed) and its PharmVar ID.
- data_version: one row describing how the file was made: the version
  number, the genes, the date, the git commit of the code that built it,
  how many results it holds, and whether it is finished.

The data_version row means anyone can tell exactly where a file's answers
came from. The commit only means something if the code had no uncommitted
changes, which is why the build refuses to run on edited code, and why one
version is never built by two different commits.

Usage
-----
    python manage.py preload_database --data-version N --genes SYMBOL [SYMBOL ...]

N is the version number you choose for this database, for example 1. The
file is saved as data/pgx_vN.sqlite3, so --data-version 2 gives
data/pgx_v2.sqlite3. SYMBOL is a gene symbol, such as NUDT15; enter one or
more.

Example
-------
    python manage.py preload_database --data-version 1 --genes NUDT15 CYP2C19

Rerunning an unfinished version skips the alleles already stored and retries
only the failures. A version is marked finished only when no allele failed.

Module developed using code written by Claude AI.
"""

# Steps to build a versioned reference database:
# --------------------------------
# 1. Tidy the gene symbols the user typed.
# 2. Read the git commit of the code, so the file records which code built
#    it, and refuse if the code has uncommitted changes.
# 3. Ask PharmVar for the star alleles of the genes. Refuse if any gene has
#    none (a typo, or a gene without star alleles), before any file is
#    created, so a refused build leaves nothing behind.
# 4. Switch Django's "reference" database (the second database defined in
#    settings.DATABASES, used for versioned data) to this version's file,
#    data/pgx_v{N}.sqlite3, and create its tables if they don't exist yet.
# 5. Look up this version's record:
#       new version        -> create the record
#       finished version   -> refuse (never change a finished version)
#       different genes    -> refuse (one version, one gene set)
#       different commit   -> refuse (one version, one version of the code)
#       otherwise          -> carry on (resume an unfinished build)
# 6. Build the alleles (stored ones are skipped, failures retried).
# 7. Record how many results the file holds, and mark the version finished
#    only if no stored result has failed.

import logging
import subprocess
import time

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from ...build import allele_names, build_alleles
from ...models import data_version, star_allele_result
from ...views import CURRENT_SCHEMA_VERSION

# Name of the versioned database in settings.DATABASES.
REFERENCE_DATABASE = settings.PGX_REFERENCE_DATABASE

# Builds are logged as well as printed, so the log keeps a record of every
# run (version, genes, outcome) after the terminal is closed.
logger = logging.getLogger(__name__)


def current_commit():
    """Return the git commit of the code that is doing the build.

    The commit is stored with the version, so anyone can see which code
    built a file. That is only true if the code has no uncommitted changes,
    so the build is refused when tracked files have been edited.

    Returns
    -------
    str
        The full 40-character commit hash of HEAD.

    Raises
    ------
    CommandError
        If git cannot be run, or if tracked files have uncommitted changes.
    """
    try:
        # List changed tracked files. Untracked files (such as the new
        # data/ file) are ignored, because they are not part of the code.
        uncommitted_changes = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

        # The commit the working copy is on.
        commit_hash = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as error:
        # OSError: git is not installed. CalledProcessError: git failed,
        # for example because this folder is not a git repository.
        logger.error(
            "Refused to build: could not read the git commit: %s", error
        )
        raise CommandError(
            f"Could not read the git commit: {error}"
        ) from error

    if uncommitted_changes:
        logger.error("Refused to build: the code has uncommitted changes")
        raise CommandError(
            "Commit your changes before building, so the recorded commit "
            "matches the code that built the file."
        )

    return commit_hash


def use_version_file(version_number):
    """Make the build save its results into this version's own file.

    Django has a database called "reference" for versioned data. Normally it
    opens the file chosen by PGX_DATA_VERSION in the settings. This function
    switches it to data/pgx_v{N}.sqlite3 for the version being built, so the
    results go into the right file and no other version's file is touched.

    Parameters
    ----------
    version_number : int
        The data version to build, for example 1.

    Returns
    -------
    pathlib.Path
        The path of the version's file, data/pgx_v{version_number}.sqlite3.
    """
    # Create the data/ folder the first time a version is built.
    settings.DATA_DIR.mkdir(exist_ok=True)

    version_file_path = settings.DATA_DIR / f"pgx_v{version_number}.sqlite3"

    # Django keeps a database file open once it has used it. Close it first,
    # so the next query opens this version's file, not the one it had open.
    reference_connection = connections[REFERENCE_DATABASE]
    reference_connection.close()
    reference_connection.settings_dict["NAME"] = str(version_file_path)

    return version_file_path


class Command(BaseCommand):
    """Django management command: python manage.py preload_database."""

    help = (
        "Build a versioned, read-only reference database for the given genes."
    )

    def add_arguments(self, parser):
        """Define the command-line options.

        Parameters
        ----------
        parser : argparse.ArgumentParser
            The parser Django creates for this command.

        Notes
        -----
        The option is called --data-version, not --version, because Django already
        uses --version on every command to print its own version.
        """
        parser.add_argument(
            "--data-version",
            type=int,
            required=True,
            help="Version number; the file is data/pgx_v{N}.sqlite3.",
        )
        parser.add_argument(
            "--genes",
            nargs="+",
            required=True,
            help="Gene symbols to build, for example NUDT15 CYP2C19.",
        )

    def handle(self, *args, **options):
        """Build, or resume building, one version of the reference database.

        Parameters
        ----------
        *args
            Not used; Django passes positional arguments here.
        **options
            The parsed options, including "data_version" and "genes".

        Raises
        ------
        CommandError
            If the code has uncommitted changes, or the version is already
            finished, or the version was started with other genes or another
            commit, or PharmVar returns no star alleles for any of the genes.
        """
        version_number = options["data_version"]

        # Step 1: Tidy the genes. Strip spaces, use upper case, remove
        # repeats and sort.
        gene_symbols = sorted(
            {gene.strip().upper() for gene in options["genes"]}
        )
        genes_as_text = " ".join(gene_symbols)

        # Step 2: the commit of the code doing the build.
        commit_hash = current_commit()

        # Step 3: get the star alleles from PharmVar. Every gene must have at
        # least one, otherwise the version would record a gene it does not
        # contain. A user gets the genes they asked for, or no database.
        # This runs before step 4 creates the file, so a refused build leaves
        # no file behind.
        #
        # A gene can come back with none for two reasons:
        # - PharmVar does not know the symbol (HTTP 404, usually a typo).
        #   allele_names() in build.py logs a warning and skips that gene
        #   rather than stopping, so the check below is what stops the build.
        # - PharmVar knows the gene but names its variants by rsID, not star
        #   allele (for example DPYD), so allele_names() keeps none of them.
        allele_name_list = allele_names(gene_symbols)
        genes_without_alleles = [
            gene_symbol
            for gene_symbol in gene_symbols
            if not any(
                allele_name.upper().startswith(gene_symbol + "*")
                for allele_name in allele_name_list
            )
        ]
        if genes_without_alleles:
            logger.error(
                "Refused to build version %s: no star alleles for %s",
                version_number,
                " ".join(genes_without_alleles),
            )
            raise CommandError(
                "PharmVar returned no star alleles for "
                f"{' '.join(genes_without_alleles)}. Check the gene symbols; "
                "nothing was built."
            )

        # Step 4: switch to this version's file, data/pgx_vN.sqlite3 (N from
        # --data-version), and create its tables if they don't exist yet.
        version_file_path = use_version_file(version_number)
        call_command("migrate", database=REFERENCE_DATABASE, verbosity=0)

        # Step 5: find this version's record, and decide whether to start a
        # new build, resume an unfinished one, or refuse.
        version_record = (
            data_version.objects.using(REFERENCE_DATABASE)
            .filter(version=version_number)
            .first()
        )

        if version_record is None:
            # First build of version N: create its data_version row, recording
            # the genes, schema version and code commit it is built from.
            version_record = data_version.objects.using(
                REFERENCE_DATABASE
            ).create(
                version=version_number,
                genes=genes_as_text,
                schema_version=CURRENT_SCHEMA_VERSION,
                code_commit=commit_hash,
            )
        elif version_record.finished:
            logger.error(
                "Refused to build version %s: it is finished", version_number
            )
            raise CommandError(
                f"Version {version_number} is finished and cannot be changed. "
                "Build a new version instead."
            )
        elif version_record.genes != genes_as_text:
            logger.error(
                "Refused to build version %s: started for %s, not %s",
                version_number,
                version_record.genes,
                genes_as_text,
            )
            raise CommandError(
                f"Version {version_number} was started for "
                f"{version_record.genes}, not {genes_as_text}."
            )
        elif version_record.code_commit != commit_hash:
            logger.error(
                "Refused to build version %s: started with commit %s, not %s",
                version_number,
                version_record.code_commit,
                commit_hash,
            )
            raise CommandError(
                f"Version {version_number} was started with commit "
                f"{version_record.code_commit}. Finish it with that code, "
                "or build a new version."
            )

        # If none of the checks above stopped the build, this is either a new
        # version, or an unfinished one started with the same genes and code,
        # so carry on: alleles already stored will be skipped.
        logger.info(
            "Building version %s for %s into %s with code commit %s",
            version_number,
            genes_as_text,
            version_file_path,
            commit_hash,
        )
        # Time the build, so the log shows how long a gene set takes.
        build_start_time = time.monotonic()
        self.stdout.write(
            f"Building version {version_number} for {genes_as_text} "
            f"into {version_file_path}"
        )

        # Step 6: Build. build_alleles skips alleles already stored and
        # retries failures.
        counts_this_run = build_alleles(
            allele_name_list,
            CURRENT_SCHEMA_VERSION,
            database=REFERENCE_DATABASE,
        )

        # Step 7: update this version's data_version row with how many
        # results the file holds and whether it is finished. Every stored
        # result is counted, including those from earlier runs, so a failure
        # left over from a previous run is still caught.
        #
        # Once the version is finished, step 5 refuses any further run, so
        # the row is frozen. A run that stops early (refused in step 3 or 5,
        # or crashed while building) never reaches here, so an interrupted
        # build is never marked finished. built_at and code_commit keep the values
        # from the first run.
        stored_results = star_allele_result.objects.using(REFERENCE_DATABASE)
        any_failed = stored_results.filter(status="failed").exists()

        version_record.result_count = stored_results.count()
        version_record.finished = not any_failed
        version_record.save(using=REFERENCE_DATABASE)

        elapsed_minutes = (time.monotonic() - build_start_time) / 60
        logger.info(
            "Version %s: %s alleles stored, finished=%s, counts this run %s, "
            "took %.1f minutes",
            version_number,
            version_record.result_count,
            version_record.finished,
            counts_this_run,
            elapsed_minutes,
        )

        # Show the result in the terminal
        # (the logger above keeps the lasting record).
        # self.stdout.write is used instead of print()
        # so the tests can capture this message and check it.
        self.stdout.write(f"Counts this run: {counts_this_run}")
        if version_record.finished:
            self.stdout.write(
                f"Version {version_number} finished: "
                f"{version_record.result_count} alleles."
            )
        else:
            self.stdout.write(
                f"Version {version_number} not finished: "
                f"{version_record.result_count} alleles stored, some failed. "
                "Run the same command again to retry them."
            )
