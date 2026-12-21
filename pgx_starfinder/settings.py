####################################
### DICTCONFIG SETUP FOR LOGGING ###
####################################
"""
Defines requirements for Django and logging.
"""

import os 
from pathlib import Path
from dotenv import load_dotenv

#------------------------------------------------------------#
# Define Base Directory.                                     #
#------------------------------------------------------------#

BASE_DIR = Path(__file__).resolve().parent.parent
# Load .env early so settings such as PGX_DATA_VERSION can read it.
load_dotenv(BASE_DIR / ".env")


#-------------------------------------------------------------#
# Set Secret Key (dev).                                       #
#-------------------------------------------------------------#

SECRET_KEY = "dev"

#-------------------------------------------------------------#
# Define Default Log File                                     #
#-------------------------------------------------------------#

DEBUG = False

ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

# Show times (e.g. when a live search result was fetched) in UK time, not
# Django's default (America/Chicago).
TIME_ZONE = "Europe/London"

#-------------------------------------------------------------#
# Register Installed Apps                                     #
#-------------------------------------------------------------#

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "pgx_starfinder.pgx_starfinder_app",
]

#-------------------------------------------------------------#
# Set-up Request Processing                                   #
#-------------------------------------------------------------#

MIDDLEWARE = [
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]

#-------------------------------------------------------------#
# Set-up URL Entry point                                      #
#-------------------------------------------------------------#

ROOT_URLCONF = "pgx_starfinder.urls"

#-------------------------------------------------------------#
# Set-up Template Loading/Rendering                           #
#-------------------------------------------------------------#

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
    }
]

#-------------------------------------------------------------#
# Internal Configuration                                      #
#-------------------------------------------------------------#

# Versioned, read-only reference database built by the preload_database
# command. PGX_DATA_VERSION chooses which built file is used.
DATA_DIR = BASE_DIR / "data"
PGX_DATA_VERSION = int(os.environ.get("PGX_DATA_VERSION", "1"))
# Label of the versioned database. Other files read it from here, so it is
# written once (see views.py and preload_database.py).
PGX_REFERENCE_DATABASE = "reference"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    },
    PGX_REFERENCE_DATABASE: {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / f"pgx_v{PGX_DATA_VERSION}.sqlite3",
    },
}

#-------------------------------------------------------------#
# Static Files                                                #
#-------------------------------------------------------------#

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

#-------------------------------------------------------------#
# Application Logging                                         #
#-------------------------------------------------------------#

# Define the default log file (hidden file within home directory)
home_dir = os.path.expanduser("~")
DEFAULT_LOG = os.path.join(home_dir, ".PGx_StarFinder.log")

LOG_FILE = DEFAULT_LOG

# Normalise the path to an absolute path to ensure consistency across platforms
LOG_FILE = os.path.abspath(os.path.expanduser(LOG_FILE))

# Check the directory exists before creating logfile
log_dir = os.path.dirname(LOG_FILE)
if log_dir:
    os.makedirs(log_dir, exist_ok=True)

# Logging configuration
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,

    # --------------------------------------------------
    # FORMATTERS
    # --------------------------------------------------
    "formatters": {
        "standard": {
            "format": (
                "%(asctime)s | %(levelname)s | %(name)s | "
                "%(filename)s:%(lineno)d | %(message)s"
            )
        }
    },

    # --------------------------------------------------
    # HANDLERS
    # --------------------------------------------------
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": "INFO",
            "formatter": "standard",
        },

        # --------------------------------------------------
        # ROTATING FILE HANDLER
        # --------------------------------------------------
        #
        # This replaces the basic FileHandler with a
        # RotatingFileHandler to prevent unlimited growth.
        #

        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "level": "DEBUG",
            "formatter": "standard",
            "filename": LOG_FILE,
            # --------------------------------------------------
            # ROTATION SETTINGS (IMPORTANT TEACHING POINT)
            # --------------------------------------------------
            #
            # maxBytes:
            # Maximum size of the log file BEFORE rotation happens.
            #
            #
            "maxBytes": 1024 * 100,
            "backupCount": 3,

            # ensures file opens safely even if reused
            "encoding": "utf-8",
        },
    },

    "loggers": {
        "pgx_starfinder": {
            "level": "WARNING",
            "handlers": ["console", "file"],
            "propagate": False
        },
    },

    "root": {
        "level": "WARNING",
        "handlers": ["console", "file"],
    }
}