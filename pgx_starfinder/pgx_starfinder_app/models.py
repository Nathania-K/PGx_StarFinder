"""
Database models: star_allele_result stores API results for reuse (7-day cache),
star_allele_search records every search made. Part of the application code based on UoM Software
Development course practice (Nathania and Becky).
"""

from django.db import models


class star_allele_result(models.Model):
    """Storage of search return json. Model developed using code written by Codex AI"""

    normalised_term = models.CharField(max_length=100, db_index=True)
    schema_version = models.CharField(max_length=20)
    search_return = models.JSONField(null=True)

    # Currently always True: results with temporary failures (Temporary_Failure) are not
    # stored, so all stored results are reusable. If temporary failures are stored in future,
    # this field will be used to indicate whether the result is reusable.
    reusable = models.BooleanField(default=True)

    # status and pharmvar_id added for the versioned database, using code written by Claude AI.
    # Outcome of the build for this allele. "complete": every source answered.
    # "partial": a source permanently had nothing to give. "failed": a temporary
    # failure was still unresolved when the build finished.
    STATUS_CHOICES = [
        ("complete", "Complete"),
        ("partial", "Partial"),
        ("failed", "Failed"),
    ]
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default="complete"
    )

    # PharmVar's stable identifier for this allele definition, e.g. PV00614.
    pharmvar_id = models.CharField(
        max_length=20, blank=True, default="", db_index=True
    )

    fetched_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        indexes = [
            models.Index(
                fields=[
                    "normalised_term",
                    "schema_version",
                    "reusable",
                    "expires_at",
                ]
            )
        ]
        ordering = ["-fetched_at"]

    def __str__(self):
        """return human-readable description of the cached result"""
        return f"{self.normalised_term} ({self.schema_version})"


class star_allele_search(models.Model):
    """Records searches made through app. Model developed using code written by Codex AI"""

    submitted_term = models.CharField(max_length=100)
    normalised_term = models.CharField(max_length=100, db_index=True)
    searched_at = models.DateTimeField(auto_now_add=True)

    result = models.ForeignKey(
        star_allele_result,
        on_delete=models.SET_NULL,
        null=True,
        related_name="searches",
    )

    # Shows whether an API call was avoided
    served_from_database = models.BooleanField(default=False)

    def __str__(self):
        """return human-readable description of the cached result"""
        return f"{self.submitted_term} ({self.searched_at})"


class data_version(models.Model):
    """One row per versioned database file: what it was built from and when.
    Model developed using code written by Claude AI"""

    version = models.PositiveIntegerField(unique=True)
    built_at = models.DateTimeField(auto_now_add=True)
    code_commit = models.CharField(max_length=40, blank=True)
    genes = models.CharField(max_length=200)
    schema_version = models.CharField(max_length=20)
    pharmvar_release = models.CharField(max_length=40, blank=True)
    result_count = models.PositiveIntegerField(default=0)
    finished = models.BooleanField(default=False)

    def __str__(self):
        """return human-readable description of the version"""
        return f"Version {self.version} ({self.genes})"
