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
| Variant information | Variant HGVS, rsID (linked to dbSNP), protein consequence, gnomAD frequency, MANE Select transcript |
| Academic findings (CPIC) | Academic findings, citation links |
| Drug information | For each drug: related diseases, level of evidence, allele effect, type of evidence, guideline title, source, summary and citation links |

When a source has nothing to give for an allele, the results page says which
information is missing and why.

### Where the data comes from

| Source | What it provides |
| --- | --- |
| [PharmVar](https://www.pharmvar.org) | Star alleles, PharmVar IDs, their defining variants and gnomAD frequencies |
| [VariantValidator](https://variantvalidator.org) | Checked HGVS descriptions, transcripts and protein consequences |
| [CPIC](https://cpicpgx.org) | Allele function and academic findings |
| [ClinPGx](https://www.clinpgx.org) | Drug annotations and guidelines, sorted by level of evidence (1A highest, 4 lowest) |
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
| GitHub Actions `ubuntu-latest` (Ubuntu 26.04.1 LTS on 31 Dec 2026) | bash, pip | 3.12.16 |

Main package versions: Django 6.0.5, pandas 2.2.1, requests 2.31.0 and pytest
9.0.3. The full list is in `requirements.txt`.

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

This makes an environment called `pgxsf_env` with Python 3.12 and pip, then
uses pip to install the pinned packages in `requirements.txt`.

Check: `conda env list` shows `pgxsf_env`.

### 3. Activate the environment

```bash
conda activate pgxsf_env
```

Check: your prompt starts with `(pgxsf_env)`, and `python --version` shows
`Python 3.12`.

### 4. Install PGxStarFinder

```bash
python -m pip install .
```

This builds and installs the app from `pyproject.toml`. Its packages are
already there from step 2. If you will change the code, use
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

- `environment.yml` fixes the Python version (3.12) and installs the packages
  in `requirements.txt` with pip.
- `requirements.txt` pins the exact version of each package listed in it;
  pip chooses compatible versions of their own dependencies.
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
## Technical guide

How the code is organised, in the order a search moves through the app. Each
part is written by the team member who wrote that code.

### Request flow

Every search starts in the reference database. The outside services are only
asked when the user chooses a live search.

```text
Browser: home page form (index.html)
   |
   |  POST /reference-search/                        (urls.py)
   v
views.reference_search
   |-- reads the reference database: data/pgx_vN.sqlite3 (read only)
   |-- adds a search-history row to the default database (db.sqlite3);
   |   it does not look for saved live results there
   |
   |-- allele found ---------------------> results.html
   |                                       "Answered from data version N"
   |
   '-- not found
         -> home page with a message and a "Search ... live instead" button
               |
               |  POST /search/                       (urls.py)
               v
         views.search
            |-- a live result for this allele from the last 7 days in
            |   db.sqlite3? -> use it
            |-- otherwise data_unification() in pgx_api.py asks
            |   PharmVar, VariantValidator, CPIC, ClinPGx (and HGNC)
            |-- saves the result in db.sqlite3, unless a source failed
            |   for a temporary reason
            v
         results.html  "Live search result, fetched <date and time>"
```

| Part | File | Job |
| --- | --- | --- |
| URLs | `pgx_starfinder/pgx_starfinder_app/urls.py` | Sends `/reference-search/` and `/search/` to their views |
| Views | `pgx_starfinder/pgx_starfinder_app/views.py` | `reference_search` answers from the data version, `search` answers live |
| Services | `pgx_api.py`, `vv_api.py` | Call the outside services and combine their answers |
| Results page | `templates/pgx_starfinder/results.html` | Shows the answer and where it came from |

The two databases are described in **Data and versions**.

### Pages and templates

For PGxStarFinder, the initial URL configuration is produced in `pgx_starfinder/urls.py`. Django then processes each incoming URL request and passes them to the app level `pgx_starfinder/pgx_starfinder_app/urls.py` to map to a specific view (either `home`, `reference_search`, `search` or `links`). 

The views (`pgx_starfinder/pgx_starfinder_app/views.py`) then prepare data for the page, rendering the HTML templates from `pgx_starfinder/pgx_starfinder_app/templates/pgx_starfinder/`. 

In terms of the HTMLs, the `base.html` provides a shared build (i.e. structure, navigation bar, layout and stylesheet) used in all templates, providing consistent styling and preventing repetitive markup in each template.

Styling is loaded from `pgx_starfinder/pgx_starfinder_app/static/pgx_starfinder/style.css`.

The `index.html` contains the main form which sends a POST request to the reference-search (`/reference-search/`) view first (please see **Reference search** for further details to how this view answers a search request). Where there is no record within the versioned database or for an allele search with a failed status, the view re-renders `index.html` again alongside the error message, search term and live search option. 

When the live search option is chosen, the template will display a second form which posts to `/search/` to use the API search for star alleles. Please see **Live search** for further details to how this view answers a search request.

Both the referenced and live searches use `results.html` of which the view will pass a nested `result` dictionary to the template which will then display the data appropriately in the following sections:
  - Allele Information
  - Variant Information
  - Academic Findings
  - Drug Information

If the results came from the versioned database, the template will receive `data_version` and display which version of the database was used for the result under the results page's heading. If the results came from the live search option, the template receives `live_search` and `fetched_at` to be displayed near the page heading. Any missing reason fields will also be displayed there upon a partial result return.

For visual example of how pages and templates are used during a search, please see **Request flow** 

The `links.html` contains the 'Useful Links' page. This page contains a list of external links which may be of help to the user in relation to star allele/variant information. Links will open in a new tab and uses the security/privacy feature of `rel="noopener noreferrer"` to:

  - Prevent opened tab from controlling/redirecting the app's page via JavaScript.
  - Prevent the browser from providing information to the external website about the page the user came from.

An overall summary table of what URLs are linked to which views, templates and their purpose is supplied below:

| URL | View | Template | Purpose |
| --- | --- | --- | --- |
| `/` | `home` | `index.html` | Displays the homepage where search form is located |
| `/reference-search/` | `reference_search` | `results.html` (on valid search) or `index.html` (no available result) | Searches the reference database (versioned) | 
| `/search/` | `search` | `results.html` (on valid search) or `index.html` (invalid result) | Runs the live search or uses a recent cached result. |
| `/links/` | `links` | `links.html` | Creates the Useful Links page where external links to PGx resources are found. |

### Reference search

How the `reference_search` view answers a search from the reference database
will be written here.

### Live search

A live search asks the outside services at the time of the search. The app
offers it rather than running it automatically, because it:

- is slower,
- needs credentials,
- gives an answer that is not from a checked data version.

**When it is offered.** `reference_search` shows the **Search ... live
instead** button (`offer_live_search` in `index.html`) when the allele, or
PharmVar ID, is not in the data version.

**The form.** The button sits in a small form that posts the search term to
`/search/` (the `search` view). Above the button, **Use your own credentials
(optional)** opens three boxes:

| Box | Used for |
| --- | --- |
| PharmVar API key | PharmVar |
| SHAIP email (VariantValidator) | VariantValidator login |
| SHAIP password (VariantValidator) | VariantValidator login |

- Empty boxes are ignored, and the credentials in `.env` are used instead.
- The SHAIP email and password are only used as a pair. If only one is typed,
  the `.env` login is used, so a typed email is never mixed with the `.env`
  password.
- How typed values are kept safe is in **Credentials**.
- If PharmVar refuses a typed key, the page says "PharmVar didn't accept the
  API key you entered. Check it and try again."

**Clicking only once.** After a click, the button is disabled and changes to
"Searching… please wait", so the same live search is not sent twice while the
services answer.

### API calls and HGVS checking

A live search calls five services. The code is in
`pgx_starfinder/pgx_starfinder_app/`:

| File | What it does |
| --- | --- |
| `pgx_api.py` | Calls PharmVar, CPIC, ClinPGx and HGNC, and combines everything in `data_unification()` |
| `vv_api.py` | Logs in to VariantValidator and checks the HGVS of each variant |
| `errors.py` | Turns a failed call into a standard result with a reason |

#### Each service and what it returns

| Function | Service | Needs credentials? | Returns |
| --- | --- | --- | --- |
| `pharmvar_api()` | PharmVar | PharmVar API key | Allele name and type, PharmVar ID, GRCh38 variants with rsID and gnomAD frequency |
| `vv_api()` | VariantValidator (through SHAIP) | SHAIP email and password | For each variant: GRCh38 HGVS, MANE Select transcript, protein consequence, HGNC ID |
| `cpic_api()` | CPIC | No | Academic findings and PubMed links |
| `clinpgx_api()` | ClinPGx | No | Drugs, with disease, level of evidence, allele effect and guidelines |
| `hgnc_id_for_gene()` | HGNC | No | The gene's HGNC ID, used when VariantValidator gives none |

#### HGVS checking

PharmVar gives each variant as an HGVS description. `pharmvar_api()` keeps
only the GRCh38 variants, sorts them by position, and sends all of them to
VariantValidator in one request. For each variant, `vv_api()`:

- keeps the GRCh38 description and the current MANE Select transcript,
- adds a note if the input was on GRCh37 and was converted to GRCh38,
- skips text that is not HGVS (for example, with no `:`), with a reason.

The MANE Select transcripts are joined into one allele description, such as
`NM_000769.4:c.[681G>A;...]`. Variants with no MANE Select transcript are
counted in a note, so a part description is not read as the whole allele.

#### data_unification

`data_unification()` is the one function the `search` view calls:

1. Ask PharmVar first (which also asks VariantValidator). PharmVar accepts a
   PharmVar ID and returns the allele name, such as `CYP2C19*2`.
2. Ask CPIC and ClinPGx with that allele name.
3. Put everything into one result: `Allele_Data` (PharmVar, VariantValidator
   and CPIC) and `Drug_Data` (ClinPGx).

If one service fails, the others' data is still shown.

#### Missing_Reason and Temporary_Failure

Each service has its own field that says why its data is missing:

| Field | Filled in when |
| --- | --- |
| `PharmVar_Missing_Reason` | PharmVar gave no answer |
| `VV_Missing_Reason` | VariantValidator gave no answer for one or more variants |
| `CPIC_Missing_Reason` | CPIC gave no answer |
| `ClinPGx_Missing_Reason` | ClinPGx gave no answer |

The results page shows these reasons in place of the missing data.

`Temporary_Failure` is `True` when a service failed for a reason that may
pass, such as no connection, a timeout, a server error, a failed login or an
unreadable reply.

- A result with a temporary failure is not saved, so the next search asks
  the services again.
- A permanent answer, such as "not found, check input", is saved.

#### VariantValidator login and tokens

VariantValidator is reached through TerraCipher's SHAIP service:

1. `get_initial_tokens()` sends the SHAIP email and password to
   `https://shaipup.com/market/token` and gets back an ID token, a refresh
   token and a session cookie.
2. `call_algorithm_api()` sends the variants with the ID token.

All variants of an allele go in one request, so one search uses one call.

#### Rate limits, timeouts and retries

| Service | Timeout | Waiting and retries |
| --- | --- | --- |
| PharmVar | 120 s | None in a live search |
| VariantValidator | 30 s to log in, 120 s for the variants | None in a live search |
| CPIC | 30 s | None |
| ClinPGx | 30 s | Waits 1 s before each guideline request (ClinPGx allows 5 requests a second). After a "too many requests" (429) reply, it waits for the time ClinPGx gives, or 5 s, and tries once more. |
| HGNC | 30 s | None |

A live search is not retried. If it fails for a temporary reason, the user
can simply search again. Retries when building a data version are described
in **Building the reference database**.

#### Error logging

`errors.py` turns every failed call into
`{"Valid": False, "Reason": ..., "Temporary": ...}` and writes one log line:

| What happened | Log level | Temporary? | Reason shown |
| --- | --- | --- | --- |
| PharmVar or ClinPGx 404 (the allele is in the address) | WARNING | No | Item not found in ..., check input. |
| 401 or 403 | ERROR | Yes | ... API unauthorised, contact IT. |
| Other 404 (CPIC, VariantValidator) | ERROR | Yes | ... endpoint not found or unavailable, please try again later. |
| Other HTTP error | ERROR | Yes | HTTP Error ... please try again. |
| No connection, timeout | ERROR | Yes | Network failure during ... please try again. |
| Unreadable reply | ERROR | Yes | ... returned an unreadable response, please try again. |

Where the log is kept is described in **Logging**.

### Models

The application uses the following models:

- `star_allele_search`: Stores details of searches performed
- `star_allele_result`: Stores results retrieved from live API searches

The `star_allele_result` is only used when a result cannot be found in the
validated database and the user performs a live search using their
credentials. This model stores the returned result json which will be reused
on subsequent live searches for the same star allele within the 7-day expiry
period. The `star_allele_result` model records the schema version for the
retrieved data, therefore when changes to the API function require a schema
version update, the results stored from the previous outdated API return will
not be reused.

For each search performed, the `star_allele_search` model will store the
submitted term, the normalised term, whether the result was reused from the
database record and for live searches, a foreign key linking to the
corresponding `star_allele_results` instance.

### Settings

The application configuration is defined in `settings.py`.

**Database configuration:**

The application uses two SQLite database:

- Default database (`db.sqlite3`): Stores search records and results retrieved
  from live API searches
- Reference database (`pgx_v{PGX_DATA_VERSION}.sqlite3`): A versioned,
  reference dataset containing pre-loaded, validated star allele results

The default database is located in the project's root directory, while the
reference database is located in the data directory.

**Timezone**

The application uses the Europe/London time zone, as specified by `TIME_ZONE`
variable. The application timestamps will be configured within this UK time
zone.

**Debug**

For deployment `DEBUG` has been updated to `False`.

### Building the reference database

How `build.py` and the `preload_database` command work will be written here.
For how to use them, see **Data and versions**.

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

The application can be run within a Docker container. This requires Docker
(Docker Engine) to be installed. If Docker is not already installed you can
download it from here:

https://docs.docker.com/engine/install/

Choose the appropriate install for your OS and follow the instructions to
install Docker Engine.

The Docker architecture is built using Docker and Docker Compose. This
utilises a `compose.yml` file alongside a `Dockerfile` to build the required
image and configure the running container. The `Dockerfile` defines the image
contents whereas the `compose.yml` file specifies the runtime configuration of
the container. The command instruction in `compose.yml` overrides the default
`CMD` instruction in the `Dockerfile`. This seperation provides greater
control over container execution and ensures database migrations are performed
when the container starts rather than during image building.

**Note:** The Docker container should be launched using Docker Compose as
running the image independently using Docker will not automatically execute
the required database migrations.

The `Dockerfile` uses the official `python:3.12-slim` base image, providing a
minimal Debian-based Linux environment with Python 3.12 pre-installed. All
files listed in the `.dockerignore` will be excluded from the image, this
includes `.env` which may contain user credentials.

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

**Running Tests**

*NOTE: BEFORE RUNNING TEST LOCALLY, PLEASE EITHER ACTIVATE THE CONDA ENVIRONMENT OR ENSURE TESTS ARE RUN WITH DOCKER - PLEASE SEE **INSTALLATION** and **DOCKER** FOR DETAILS*

Testing configuration for the app is set out within `pyproject.toml` which indicates to `pytest-django` the settings to be used (`pgx_starfinder.settings`) and where the testing suite is (`tests/`).

There are two groups of tests - the normal testing suite and the live API tests:

 - The normal testing suite replaces external services with fake calls (see `tests/mock_data`) and does not use live API searches, therefore does not require an internet connection or API credentials. 

 - The four live API tests (`tests/test_live_api.py`) are defaulted to skip unless explicitly enabled. Please see **Live API tests** for further details. 

To run the normal test suite, use the following command with the project environment activated:

```bash
python -m pytest
```
*Note: add the `--quiet` flag to the end of the command if you wish for a shorter output.* 

Expected output: `75 passed, 4 skipped`.

To run individual tests, perform the command in the following format:

 - `python -m pytest tests/<test_name.py>` (for all tests within a file).
 - `python -m pytest tests/<test_name.py>::<function>` (for a specific test in a file).

 For example:
 
 ```bash
 python -m pytest tests/test_views.py
 ```
will run all test functions in `tests/test_views.py`. 


 ```bash
 python -m pytest tests/test_views.py::test_home_page_returns_200
 ```
will run the test function `test_home_page_returns_200` in `tests/test_views.py`


**Measuring coverage**

Continuous Integration (CI) automates coverage report generation (using pytest-cov) and uploads the files to Codecov - a service that records test coverage as a percentage of the code that was executed when the tests suite has run. Codecov then displays:

- Overall test coverage 
- Coverage of individual files
- Lines not exercised by tests 
- Whether a pull request increases/decreases coverage

The Codecov badge is displayed at the top of this `README.md` which will show the percentage of code currently covered by tests. Clicking this badge will open the Codecov website so overall coverage and file-by-file results can be viewed.

If you wish to measure the coverage manually, use the following command:

```bash
python -m pytest \
    --cov=pgx_starfinder \
    --cov-report=term-missing \
    --cov-report=html \
    --cov-report=xml
```
This command can also be used in PowerShell as a one line command without backslashes:

```powershell
python -m pytest --cov=pgx_starfinder --cov-report=term-missing --cov-report=html --cov-report=xml
```

This prints a coverage summary in the terminal, creates a coverage report viewable within a browser and writes a `coverage.xml` file. Running this command locally does not upload the report to Codecov (upload performed by CI).

Coverage is measured for the app's source code only. The Django settings and the migrations are left out (see `[tool.coverage.run]` in `pyproject.toml`).

To view the coverage file either open `htmlcov/index.html` in a web browser or use the following command:

For macOS:

```bash
open htmlcov/index.html
```

For Linux desktop:

```bash
xdg-open htmlcov/index.html
```

For PowerShell:

```powershell
Start-Process .\htmlcov\index.html
```

**Continuous Integration (CI)**

For PGxStarfinder, CI is defined within `.github/workflows/ci.yml`. GitHub Actions runs the CI workflow for every pull requests targeting `main` or `develop` branch, and for every push to these branches. GitHub Actions run the workflow outlined in `.github/workflows/ci.yml`:

 - installs the project
 - runs the automated tests
 - measures test coverage
 - builds and tests the Docker image
 - starts the containerised application and checks its response

The file contains two jobs;

 - `test`: Checks that the project is installed using the required Python version (3.12), runs pytest with both terminal and XML coverage reports and uploads the `coverage.xml` to Codecov.
- `docker`: Checks that the Docker image builds correctly, runs tests inside the Docker image, starts the containerised Django application, checks the application responds successfully and uploads the container's coverage report to Codecov (with the `docker` flag). 

**Code Styling**

No automated code-style or linting command is currently configured in pyproject.toml or the CI workflow, therefore, code styling must be inspected manually during review.

### Live API tests

The other tests replace the services with fakes, so they run without an
internet connection or credentials. The live API tests in
`tests/test_live_api.py` call the real services instead, to check that each
one still answers in the way the code expects.

| Test | What it checks, for `CYP2C19*2` |
| --- | --- |
| `test_live_pharmvar_and_vv` | PharmVar finds the allele with a PharmVar ID starting `PV`, and VariantValidator adds an allele description starting `NM_` |
| `test_live_vv_single_variant` | VariantValidator logs in and returns a MANE Select transcript for `NM_000769.4:c.681G>A` |
| `test_live_cpic` | CPIC returns academic findings |
| `test_live_clinpgx` | ClinPGx returns at least one drug |

**They are skipped unless you ask for them.** A normal `python -m pytest`
reports these 4 tests as skipped. To run them, set `RUN_LIVE_TESTS=1`:

```bash
RUN_LIVE_TESTS=1 python -m pytest -q tests/test_live_api.py
```

On Windows PowerShell:

```powershell
$env:RUN_LIVE_TESTS = "1"
python -m pytest -q tests/test_live_api.py
Remove-Item Env:RUN_LIVE_TESTS
```

Expected output: `4 passed`.

They need the credentials in `.env` (see **Credentials**), and each run uses
SHAIP tokens, so they are not run in CI.

**When to run them:**

- after changing `pgx_api.py` or `vv_api.py`,
- before building a new data version,
- before a release,
- when live searches start failing, to see which service has changed or is
  down.

### Tests for the reference database

How `test_build.py`, `test_preload_database.py` and
`test_reference_search.py` test the reference database will be written here.

<!--testing-end-->

---

<!--logging-start-->
## Logging

The application implements logging to record events and errors during
execution. Logging data is passed to both the stream and a rotating log file.
The log files are saved within the home directory as hidden files. The maximum
file size for log files is 100KiB, after which files will be rotated to a
maximum of three files.

Logging configuration is detailed in `settings.py` and executed within
`logger.py`. The stream handler can output logs from INFO level and the file
handler can output logs from DEBUG level. The root logger is set to WARNING
and the `pgx_starfinder` logger is set to INFO but this can be selectable by
updating this level within `settings.py`. The `pgx_starfinder` logger gives
useful updates during build and searches whereas the root logger has been set
to WARNING and above to reduce storage of unnecessary logs.

<!--logging-end-->

---

<!--credentials-start-->
## Credentials

The reference search needs no credentials. A live search, the live API tests
and building a data version need two accounts:

| Service | What you need | Used by |
| --- | --- | --- |
| PharmVar | An API key | `pharmvar_api()` |
| VariantValidator, through TerraCipher's SHAIP (ShaipUp) | A SHAIP account email and password | `vv_api()` |

CPIC, ClinPGx and HGNC need no account.

### Get a PharmVar API key

1. Open https://www.pharmvar.org in a web browser.
2. Click **LOG IN** in the top-right corner, then create a free account and
   log in.
3. Hover over **Hello [your username]** in the top-right corner and choose
   **Account settings** from the menu.
4. At the bottom of the page, click **Generate New API Key**.
5. Copy the key, a long string of letters and numbers, and paste it after
   `PHARMVAR_API_KEY=` in your `.env` file (see **Add them to .env**).

Keep the key private: anyone who has it can use PharmVar as you.

### Get a SHAIP (VariantValidator) login

VariantValidator is reached through TerraCipher's SHAIP marketplace.

**Make an account**

1. Open https://products.terracipher.com/marketplace and click
   **Sign In or Register**.
2. Register with your email address and choose a password.
3. Confirm your email address from the email TerraCipher sends you.

**Ask for VariantValidator**

1. Open https://products.terracipher.com/api-endpoints?tab=other-shaips and
   find the **rest_variantValidator2** card. (**Details** on the card tells
   you more about it.)
2. Click **Sign in to Request** on the card.
3. When access is granted, **VariantValidator2** appears under
   **Connections → Marketplace Accessible Insights**.

If access is not granted, contact TerraCipher at https://shaipup.com/contact
and choose **I want to use Shaips**.

**Your login for the app**

- **Account name:** the email address you registered with.
- **Password:** the password you chose.

Put these in `.env` (see **Add them to .env**). There is no separate key to
copy: the app swaps them for a short-lived token each time it calls
VariantValidator.

**Managing your plan**

Each VariantValidator call uses tokens from your account. A live search uses
one call per allele, and the live API tests use two. Under
**Connections → Marketplace Accessible Insights → VariantValidator2**:

- **View Details** shows how to log in, the endpoints and example calls.
- **Manage Subscription** changes your plan.
- **Hard Cap At Limit** stops calls when you reach your limit.

### Add them to .env

Make a file called `.env` in the project folder, next to `manage.py`:

```text
PHARMVAR_API_KEY=paste-your-pharmvar-key-here
SHAIP_EMAIL=you@example.com
SHAIP_PASSWORD=your-shaip-password
```

- One setting per line, with no spaces around `=` and no quotes.
- `PGX_DATA_VERSION` can also go here (see **Data and versions**).
- Restart the server after changing `.env`.

Check that Git ignores `.env`:

```bash
git status --short
```

`.env` must not be in the list. It is listed in `.gitignore`, so Git ignores
it. Never commit it, paste it into an issue or show it in a screenshot.

### Typed credentials: one search only

On the live search form, you can type a PharmVar key and SHAIP login in
place of the ones in `.env` (see **Live search**). These are:

- passed straight to the services for that one search,
- not saved to `.env` or the database (the boxes also ask the browser not to
  fill them in later, and the key and password boxes hide what is typed),
- not written to the log.

### Nothing secret is logged

- Keys and passwords are sent in request headers, never in a web address,
  so they never appear in a logged error.
- Log lines name only the service, the allele or variants, and the error.
- The search history (`star_allele_search`) stores only the searched term.

If a key or password may have been shared by mistake, change it on the
PharmVar or ShaipUp website, then update `.env`.

<!--credentials-end-->

---

<!--limitations-start-->
## Known limitations

What PGxStarFinder does not do yet, and what we would do next, will be
written here near the end of the project.

<!--limitations-end-->
