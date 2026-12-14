"""
Tests for the models in pgx_starfinder/pgx_starfinder_app/models.py: their string form
and what happens to searches when a result is deleted.
"""
import pytest
from pgx_starfinder.pgx_starfinder_app.models import(
    star_allele_search, star_allele_result,
) 
from django.utils import timezone
from datetime import timedelta

@pytest.mark.django_db
def test_result_model_object_string():
    """
    Tests the object return using the __str__ method
    for the result model
    """
    result = star_allele_result.objects.create(
            normalised_term="CYP2C19*17",
            schema_version="v1",
            expires_at=timezone.now() + timedelta(days=1),
    )

    assert str(result) == "CYP2C19*17 (v1)"

@pytest.mark.django_db
def test_search_model_object_string():
    """
    Tests the object return using the __str__ method
    for the search model
    """
    result = star_allele_search.objects.create(
        submitted_term="cyp2c19*17"
    )

    assert result.submitted_term in str(result)

@pytest.mark.django_db
def test_search_on_result_delete():
    """
    Tests that the on_delete=models.SET_NULL behaviours 
    performs as expected
    """

    result = star_allele_result.objects.create(
            normalised_term="CYP2C19*17",
            schema_version="v1",
            expires_at=timezone.now() + timedelta(days=1),
    )

    search = star_allele_search.objects.create(
        submitted_term="cyp2c19*17",
        normalised_term="CYP2C19*17",
        result=result
    )

    result.delete()
    search.refresh_from_db()

    assert search.result is None