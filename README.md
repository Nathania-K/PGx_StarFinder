<!--overview-start-->
# PGx_StarFinder

[![codecov](https://codecov.io/gh/Nathania-K/PGx_StarFinder/graph/badge.svg?token=45BBB3ZJYB)](https://codecov.io/gh/Nathania-K/PGx_StarFinder)

App which allows searches of star alleles and returns associated information (HGVS, constituent variants, publications, etc)
<!--overview-end-->

---

<!--install-start-->
## Installation

How to set up the environment and run PGxStarFinder will be written here.

<!--install-end-->

---

<!--userguide-start-->
## User guide

How to search for a star allele and read the results will be written here.

<!--userguide-end-->

---

<!--technical-start-->
# Technical guide

How the code is organised will be written here as each part is added.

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

How to run the tests and check the code style will be written here as tests are added.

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
