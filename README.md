<!--overview-start-->
# PGx_StarFinder

[![CI](https://github.com/Nathania-K/PGx_StarFinder/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Nathania-K/PGx_StarFinder/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/Nathania-K/PGx_StarFinder/graph/badge.svg?token=45BBB3ZJYB)](https://codecov.io/gh/Nathania-K/PGx_StarFinder)
[![Docs](https://github.com/Nathania-K/PGx_StarFinder/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/Nathania-K/PGx_StarFinder/actions/workflows/docs.yml)

Documentation: https://nathania-k.github.io/PGx_StarFinder/

PGxStarFinder is a Django web app for pharmacogenomics (PGx). Enter a star
allele, such as `CYP2C19*2`, and it shows the allele's defining variants with
checked HGVS descriptions, population frequencies, drug information,
guidelines and publications, gathered from PharmVar, VariantValidator, CPIC,
ClinPGx and HGNC in one page.

It is written for clinical scientists who would otherwise look
each allele up in several databases by hand.

PGxStarFinder is a training exercise, built to meet the assessment for the
software development module. It is not meant for real use and must not be
used for clinical decisions about patients.

### What a search returns

| Section | Fields |
| --- | --- |
| Basic allele information | Allele, allele type, PharmVar ID, allele description, HGNC ID |
| Variant information | Variant HGVS, rsID, protein consequence, gnomAD frequency, MANE Select transcript |
| Academic findings (CPIC) | Academic findings, citation links |
| Drug information | For each drug: related diseases, level of evidence, allele effect, type of evidence, guideline title, source, summary and citation links |

When a source has nothing to give for an allele, the results page says which
information is missing and why.

### Where the data comes from

| Source | What it provides |
| --- | --- |
| [PharmVar](https://www.pharmvar.org) | Star alleles, PharmVar IDs and their defining variants |
| [VariantValidator](https://variantvalidator.org) | Checked HGVS descriptions, transcripts, protein consequences and gnomAD frequencies |
| [CPIC](https://cpicpgx.org) | Allele function and academic findings |
| [ClinPGx](https://www.clinpgx.org) | Drug annotations and guidelines |
| [HGNC](https://www.genenames.org) | HGNC gene IDs |

Licences and how to credit each source are in
[DATA_LICENSE.md](https://github.com/Nathania-K/PGx_StarFinder/blob/main/DATA_LICENSE.md).

### Team and acknowledgments

PGxStarFinder was built by Siqi Yin, Becky Alsop, David Fishwick and Nathania
Kulkarni (TeamFour) during the University of Manchester STP software
engineering week, working in Scrum sprints. Planning, reviews and
retrospectives are in the repository's
[issues](https://github.com/Nathania-K/PGx_StarFinder/issues) and
[pull requests](https://github.com/Nathania-K/PGx_StarFinder/pulls).

Thanks to PharmVar, VariantValidator, CPIC, ClinPGx, gnomAD and HGNC for their
data and APIs, and to Peter Freeman for access to VariantValidator.

Parts of the code were written with help from AI tools (Codex and Claude).
The code comments say where.
<!--overview-end-->

---

<!--install-start-->
## Installation

These steps set up PGxStarFinder with conda and pip and run it on your own
computer. To run it in a container instead, see **Docker**.

### What you need

- [Git](https://git-scm.com/downloads)
- [Miniconda](https://docs.conda.io/en/latest/miniconda.html) or Anaconda
- An internet connection for the install and for live searches

The reference search works with no accounts. A live search also needs a
PharmVar API key and a VariantValidator (SHAIP) login: see step 5.

### Tested on

| System | Shell | Python |
| --- | --- | --- |
| Windows | PowerShell, conda | 3.12 |
| Ubuntu | bash, conda | 3.12 |
| GitHub Actions `ubuntu-latest` | bash, pip | 3.12 |

Each step below ends with a check, so you know it worked before moving on.

### 1. Clone the repository

```bash
git clone https://github.com/Nathania-K/PGx_StarFinder.git
cd PGx_StarFinder
```

Check: `git status --short --branch` shows `## main...origin/main`.

### 2. Create the conda environment

```bash
conda env create --file environment.yml
```

This makes an environment called `pgxsf_env` with Python 3.12 and pip only.
Every Python package is installed by pip in step 4.

Check: `conda env list` shows `pgxsf_env`.

### 3. Activate the environment

```bash
conda activate pgxsf_env
```

Check: your prompt starts with `(pgxsf_env)`, and `python --version` shows
`Python 3.12`.

### 4. Install PGxStarFinder and its packages

```bash
python -m pip install .
```

This builds the app from `pyproject.toml` and installs the pinned versions in
`requirements.txt`. If you will change the code, use
`python -m pip install --editable .` instead, so your changes take effect
without reinstalling.

Check:

```bash
python -m pip check
python -m django --version
```

Expected output: `No broken requirements found.` and `6.0.5`.

### 5. Add your credentials (live search only)

Skip this step if you only need the reference search.

Make a file called `.env` in the project folder (next to `manage.py`) with
these three lines, adding your own values after each `=`:

```text
PHARMVAR_API_KEY=
SHAIP_EMAIL=
SHAIP_PASSWORD=
```

See:
**Credentials** for how the keys are kept safe.

Check: `git status --short` does not list `.env`.

### 6. Create the local database

```bash
python manage.py migrate
```

This creates `db.sqlite3`, which holds the search history and the live-search
cache. The reference data is already in the repository
(`data/pgx_v1.sqlite3`); see **Data and versions**.

Check:

```bash
python manage.py check
```

Expected output: `System check identified no issues (0 silenced).`

### 7. Run the tests

```bash
python -m pytest --quiet
```

Expected output: every test passes. The live API tests are reported as
skipped, they run only when asked (see **Testing**).

### 8. Start the app

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000/ in a web browser. The search page says
"Welcome to PGx_StarFinder".

### Shutting down

Press `Ctrl+C` in the terminal to stop the server, then leave the
environment:

```bash
conda deactivate
```

### After pulling new code

If `requirements.txt` or the models changed, run these again inside
`pgxsf_env`:

```bash
python -m pip install .
python manage.py migrate
```

### Notes on reproducibility

- `environment.yml` fixes the Python version (3.12) and installs nothing else
  with conda.
- `requirements.txt` pins the exact version of every Python package;
  `pyproject.toml` reads it, so there is one list to keep up to date.
- The reference data is a fixed, versioned file, so the same version always
  gives the same answer.
- The CI workflow installs and tests the app on a clean Ubuntu machine for
  every pull request.

<!--install-end-->

---

<!--userguide-start-->
## User guide

PGxStarFinder has two ways to answer a search:

| Search | Where the answer comes from | When it is used |
| --- | --- | --- |
| Reference search | A fixed, versioned reference database in the repository. No calls to outside services. | Every search starts here. |
| Live search | PharmVar, VariantValidator, CPIC, ClinPGx and HGNC, asked at the time of the search | Offered when the allele is not in the reference database |

### Search for a star allele

1. Start the app (see **Installation**) and open
   http://127.0.0.1:8000/.
2. Type a star allele in the box, for example `CYP2C19*2`. Upper or lower case
   both work. A PharmVar ID, such as `PV03110`, also works.
3. Click **Get Star Allele Information**.

The results page opens. Its first line says where the answer came from, for
example:

> Answered from data version 1 (CYP2C19 NUDT15), built 11 Dec 2026.

### Read the results

The results are in sections: basic allele information, variant information,
academic findings (CPIC) and drug information, with links to the sources and
publications. **What a search returns**, on the Home page, lists
every field.

If a source had nothing to give, such as no drug information for that
allele, a note at the top of the results says what is missing and why. The
rest of the results still show.

### When the allele is not in the reference database

The search page shows a message and a button,
**Search ... live instead**. Clicking it runs a live search:

- It asks PharmVar, VariantValidator, CPIC, ClinPGx and HGNC directly, so it
  takes longer. The button changes to "Searching… please wait" so it is
  not clicked twice.
- The results page says "Live search result", with the date and time it was
  fetched, and that it is not from a validated data version.
- The result is kept for 7 days, so searching the same allele again in that
  time is instant.

A live search uses the credentials in `.env` (see
**Installation**, step 5). To use your own, open
**Use your own credentials (optional)** above the button and enter your
PharmVar API key and SHAIP (VariantValidator) email and password. They are
used for that search only and are not stored. Enter the email and password
together: if only one of them is typed, the login in `.env` is used.

### Worked examples

| Type this | What happens |
| --- | --- |
| `CYP2C19*2` | Answered from data version 1, with variants, drug and guideline information |
| `pv03110` | The same allele, found by its PharmVar ID, typed in lower case |
| `NUDT15*2` | Not in data version 1, though NUDT15 is; the page offers a live search |
| `CYP2D6*4` | CYP2D6 is not in data version 1; the page offers a live search (needs credentials) |

### Messages and what to do

| Message | What it means | What to do |
| --- | --- | --- |
| Please enter a star allele. | The box was empty | Type an allele and search again |
| ... is not in data version N (built ...). Check the allele name... | The gene is in this version but that allele is not | Check the spelling, or search live |
| ... is not in data version N, which covers .... Ask for ... to be added. | The gene is not in this version | Search live, or ask for a new data version with that gene |
| PharmVar ID ... is not in data version N, which covers .... | No allele in this version has that ID | Check the ID, or search live |
| ... could not be built in data version N, so no result is available. | A source failed while this version was built | Search live |
| No reference database found (pgx_vN.sqlite3). | The data file chosen by `PGX_DATA_VERSION` does not exist | See **Data and versions** |
| The reference database (pgx_vN.sqlite3) is not finished. | The build of that version did not finish | See **Data and versions** |

### Useful links

The **Useful Links** page in the menu links to PharmVar, CPIC and the
ClinPGx levels of evidence, which explain the terms used in the results.

<!--userguide-end-->

---

<!--technical-start-->
# Technical guide

How the code is organised, in the order a search moves through the app. Each
part is written by the team member who wrote that code.

### Request flow

How a search moves through the views, databases and services will be written
here.

### Pages and templates

How `urls.py` and the templates make the home, results and Useful Links pages
will be written here.

### Reference search

How the `reference_search` view answers a search from the reference database
will be written here.

### Live search

How the app offers a live search, takes optional credentials and stops a
search being sent twice will be written here.

### Search history and the 7-day cache

How the `search` view records searches and reuses live results for 7 days
will be written here.

### API calls and HGVS checking

How `pgx_api.py`, `vv_api.py` and `errors.py` call the services and handle
their errors will be written here.

### Models

How the `star_allele_result` and `star_allele_search` models store results and
searches will be written here.

### Settings

How `settings.py` sets up the default database, time zone, debug mode and
other settings will be written here.

### Building the reference database

How `build.py` and the `preload_database` command work will be written here.
For how to use them, see **Data and versions**.

## Settings

The application configuration is defined in settings.py.

**Database configuration:**
The application uses two SQLite database:
+ Default database (db.sqlite3): Stores search records and results retrieved from live API searches
+ Reference database (pgx_v{PGX_DATA_VERSION}.sqlite3): A versioned, reference dataset containing pre-loaded, validated star allele results

The default database is located in the project's root directory, while the reference database is located in the data directory.

**Timezone**
The application uses the Europe/London time zone, as specified by TIME_ZONE variable. The application timestamps will be configured within this UK time zone.

**Debug**
For deployment DEBUG has been updated to False.

## Models

The application uses three models:
+ data_version: Stores pre-loaded, validated star allele results
+ star_allele_search: Stores details of searches performed
+ star_allele_result: Stores results retrieved from live API searches

The star_allele_result is only used when a result cannot be found in the validated database and the user performs a live search using their credentials. This model stores the returned result json which will be reused on subsequent live searches for the same star allele within the 7-day expiry period. The star_allele_result model records the schema version for the retrieved data, therefore when changes to the API function require a schema version update, the results stored from the previous outdated API return will not be reused.

For each search performed, the star_allele_search model will store the submitted term, the normalised term, whether the result was reused from the database record and for live searches, a foreign key linking to the corresponding star_allele_results instance.

<!--technical-end-->

---

<!--dataversions-start-->
## Data and versions

PGxStarFinder keeps its data in two SQLite databases, set in
`pgx_starfinder/settings.py`:

| Database | File | What it holds | In Git? |
| --- | --- | --- | --- |
| Reference (`reference`) | `data/pgx_vN.sqlite3` | A fixed, read-only answer for every star allele of the chosen genes, plus a `data_version` record of how the file was built | Yes |
| Default (`default`) | `db.sqlite3` | The search history of both searches (`star_allele_search`) and the live-search cache (`star_allele_result`, kept 7 days) | No (made by `migrate`) |

### The data version in the repository

| Version | Genes | Built | Alleles | Status |
| --- | --- | --- | --- | --- |
| 1 | CYP2C19, NUDT15 | 11 Dec 2026, from commit `f181ef4` | 215 | 30 complete, 185 partial, 0 failed |

Each allele is saved with a status:

- **complete**: every source answered with data.
- **partial**: every source answered, but at least one had nothing to give,
  such as no drug information. The results page says what is missing.
- **failed**: a source still had a temporary failure when the build ended.
  The search page offers a live search instead.

### Choose which version the app uses

The app reads `data/pgx_v1.sqlite3` unless told otherwise. To use another
version, add this line to `.env`, with the version number you want:

```text
PGX_DATA_VERSION=2
```

Restart the server after changing it. If the file does not exist, the search
page says "No reference database found".

### Build a new version

The `preload_database` command asks PharmVar for every star allele of the
genes you name, looks each one up in all the sources, and saves the answers in
a new numbered file. It needs the credentials in `.env`
(see **Installation**, step 5).

```bash
python manage.py preload_database --data-version 2 --genes CYP2C19 NUDT15
```

- `--data-version` is the new version number; this example makes
  `data/pgx_v2.sqlite3`.
- `--genes` takes one or more gene symbols.

A build takes a long time, because the services allow only a few requests
each second. It logs its progress (see **Logging**).

The build keeps each version traceable:

- **Commit first.** The `data_version` record stores the Git commit of the
  code that built the file. The command refuses to run if tracked files have
  uncommitted changes.
- **A finished version never changes.** Building a number that is already
  finished is refused; choose a new number.
- **One version, one gene set and one commit.** Rerunning an unfinished
  version with the same genes and commit resumes it: alleles already stored
  are skipped and only failures are retried. Other genes or another commit
  are refused.
- **Finished means no failures.** A version is marked finished only when no
  allele failed. If the search page says the version "is not finished", run
  the same command again to retry the failures.

To share a new version, commit its `data/pgx_vN.sqlite3` file in a pull
request.

### Licence of the data

The data files hold data from PharmVar and ClinPGx under CC BY-SA 4.0, so they
are shared under the same licence. See
[DATA_LICENSE.md](https://github.com/Nathania-K/PGx_StarFinder/blob/main/DATA_LICENSE.md)
for each source's licence and how to credit it.

<!--dataversions-end-->

---

<!--docker-start-->
## Docker

The application can be run within a Docker container. This requires Docker (Docker Engine) to be installed.
If Docker is not already installed you can download it from here: 
https://docs.docker.com/engine/install/
Choose the appropriate install for your OS and follow the instructions to install Docker Engine.

The Docker architecture is built using Docker and Docker Compose. This utilises a compose.yml file alongside a Dockerfile to build the required image and configure the running container. The Dockerfile defines the image contents whereas the compose.yml file specifies the runtime configuration of the container. The command instruction in compose.yml overrides the default CMD instruction in the Dockerfile. This seperation provides greater control over container execution and ensures database migrations are performed when the container starts rather than during image building. 
**Note:** The Docker container should be launched using Docker Compose as running the image independently using Docker will not automatically execute the required database migrations.

The Dockerfile uses the official python:3.12-slim base image, providing a minimal Debian-based Linux environment with Python 3.12 pre-installed. All files listed in the .dockerignore will be excluded from the image, this includes .env which may contain user credentials.

The Docker image is built using:
```bash
docker compose build
```

Ensure the test suite runs successfully:
```bash
docker compose run --rm web python -m pytest
```

Launch the application using:
```bash
docker compose up
```

To stop the application, press Ctrl + c, then run:
```bash
docker compose down
```

<!--docker-end-->

---

<!--testing-start-->
## Testing

How the tests are organised and how to run them, one part for each group of
tests.

### Running the tests, CI and Codecov

How to run the tests, measure coverage, check the code style and read the CI
and Codecov results will be written here.

### Live API tests

How the live API tests run against the real services, and when to run them,
will be written here.

### Tests for the reference database

How `test_build.py`, `test_preload_database.py` and
`test_reference_search.py` test the reference database will be written here.

<!--testing-end-->

---

<!--logging-start-->
## Logging

The application implements logging to record events and errors during execution. Logging data is passed to both the stream and a rotating log file. The log files are saved within the home directory as hidden files. The maximum file size for log files is 100KiB, after which files will be rotated to a maximum of three files. 

Logging configuration is detailed in settings.py and executed within logger.py. The stream handler can output logs from INFO level and the file handler can output logs from DEBUG level. The loggers are set to WARNING for deployment but this can be selectable by updating this level within settings.py.

<!--logging-end-->

---

<!--credentials-start-->
## Credentials

How API keys are managed and are kept out of Git and logs will be written here.

<!--credentials-end-->

---

<!--limitations-start-->
## Known limitations

What PGxStarFinder does not do yet, and what we would do next, will be
written here near the end of the project.

<!--limitations-end-->
