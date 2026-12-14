import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

from pgx_starfinder.pgx_starfinder_app.errors import handle_http_error
from pgx_starfinder.pgx_starfinder_app.pgx_api import clinpgx_api, cpic_api, data_unification, pharmvar_api
from pgx_starfinder.pgx_starfinder_app.vv_api import refresh_id_token, vv_api


MOCK_DIR = Path(__file__).parent / "mock_data"

API_pgx = "pgx_starfinder.pgx_starfinder_app.pgx_api"
API_vv = "pgx_starfinder.pgx_starfinder_app.vv_api"


def load_json(path):
    """Read a mock JSON file as UTF-8 so tests behave the same on every OS."""
    return json.loads(path.read_text(encoding="utf-8"))


MOCKS = {
    "cpic_allele": load_json(MOCK_DIR / "cyp2c19_2_cpic.json"),
    "pharmvar_allele": load_json(MOCK_DIR / "pharmvar" / "cyp2c19_2_pharmvar.json"),
    "clinpgx_gene": load_json(MOCK_DIR / "clinpgx_annotation" / "clinpgx_summary.json"),
    "clinpgx_guideline": load_json(MOCK_DIR / "clinpgx_annotation" / "clinpgx_guideline_example.json"),
    "vv_correct_38": load_json(MOCK_DIR / "vv_variable" / "vv_variant_grch38.json"),
    "vv_correct_37": load_json(MOCK_DIR / "vv_variable" / "vv_variant_grch37.json"),
    "vv_incorrect": load_json(MOCK_DIR / "vv_variable" / "vv_variant_grch37_wrong.json"),
    "vv_NG": load_json(MOCK_DIR / "vv_variable" / "vv_NG.json"),
    "vv_NG_outdated": load_json(MOCK_DIR / "vv_variable" / "vv_NG_outdated.json"),
    "vv_LRG": load_json(MOCK_DIR / "vv_variable" / "vv_LRG.json"),
    "vv_LRG_outdated": load_json(MOCK_DIR / "vv_variable" / "vv_LRG_outdated.json"),
    "vv_intergenic": load_json(MOCK_DIR / "vv_variable" / "VV_NC_intergenic.json"),
    "vv_intergenic_mixed": load_json(MOCK_DIR / "vv_variable" / "vv_intergenic_mixed.json"),
    # HGNC gene records, used when the HGNC ID can't come from VariantValidator.
    "hgnc_cyp2d6": load_json(MOCK_DIR / "hgnc" / "hgnc_cyp2d6.json"),
    "hgnc_cyp2c19": load_json(MOCK_DIR / "hgnc" / "hgnc_cyp2c19.json"),
}

# PharmVar allele records, swapped in with monkeypatch.setitem(MOCKS, "pharmvar_allele", ...).
PHARMVAR_MOCKS = {
    "CYP2C19*2": load_json(MOCK_DIR / "pharmvar" / "cyp2c19_2_pharmvar.json"),  # coding variant
    "CYP2C19*17": load_json(MOCK_DIR / "pharmvar" / "cyp2c19_17_pharmvar.json"),  # coding + promoter variant
    "CYP2D6*1": load_json(MOCK_DIR / "pharmvar" / "cyp2d6_1_pharmvar.json"),      # reference allele, no GRCh38 variants
    "CYP2D6*5": load_json(MOCK_DIR / "pharmvar" / "cyp2d6_5_pharmvar.json"),      # whole-gene deletion, no variants
}

# Fake responses

class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self.payload = payload
        self.status_code = status_code
        # VariantValidator login reads the token from headers and the session from cookies.
        self.headers = {"Authorization": "Bearer fake-id-token"}
        self.cookies = {"session": "fake-session"}

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(
                f"{self.status_code} error",
                response=self,
            )


# Each VariantValidator mock, found by the variant it was made for (its "submitted_variant").
VV_MOCKS = {}
for name in ("vv_correct_38", "vv_correct_37", "vv_incorrect", "vv_NG", "vv_NG_outdated", "vv_LRG", "vv_LRG_outdated",
             "vv_intergenic", "vv_intergenic_mixed"):
    for record in MOCKS[name].values():
        if isinstance(record, dict) and "submitted_variant" in record:
            VV_MOCKS[record["submitted_variant"]] = MOCKS[name]


def fake_vv_lookup(data):
    """Returns the VariantValidator mock for each variant in the request.

    The real request sends the variants as JSON in data=..., e.g.
    [{"variant_description": ["NM_000088.3:c.589G>T"], ...}].
    A variant with no mock gets the "could not validate" mock (vv_incorrect).
    A mock that covers several variants (e.g. vv_intergenic_mixed) is returned once,
    as the real API returns each record once.
    """
    variants = json.loads(data)[0]["variant_description"]
    mocks = []
    for variant in variants:
        mock = VV_MOCKS.get(variant, MOCKS["vv_incorrect"])
        if not any(mock is seen for seen in mocks):
            mocks.append(mock)
    return mocks


def fake_get(url, headers=None, timeout=None, **kwargs):
    # VariantValidator: login (GET), then the variant lookup (POST, patch requests.post with fake_get too).
    if "shaipup.com/market/shaip/variantvalidator" in url:
        return FakeResponse(fake_vv_lookup(kwargs["data"]))

    matches = {
        "cpicpgx.org/v1/allele?": MOCKS["cpic_allele"],
        "pharmvar.org/api-service/alleles/": MOCKS["pharmvar_allele"],
        "clinpgx.org/v1/data/summaryAnnotation": MOCKS["clinpgx_gene"],
        "clinpgx.org/v1/data/guidelineAnnotation/": MOCKS["clinpgx_guideline"],
        "shaipup.com/market/token": {"refreshToken": "fake-refresh-token"},
        "rest.genenames.org/fetch/symbol/CYP2D6": MOCKS["hgnc_cyp2d6"],
        "rest.genenames.org/fetch/symbol/CYP2C19": MOCKS["hgnc_cyp2c19"],
    }

    for key, value in matches.items():
        if key in url:
            return FakeResponse(value)

    return FakeResponse(None, status_code=404)


def fake_get_failing(url_part, status_code=None, error=None):
    """Like fake_get, but requests whose URL contains url_part fail.

    Either raises error (e.g. requests.ConnectionError) or returns status_code (e.g. 503).
    """
    def fake(url, *args, **kwargs):
        if url_part in url:
            if error:
                raise error
            return FakeResponse(None, status_code=status_code)
        return fake_get(url, *args, **kwargs)
    return fake


def fake_get_returning(url_part, payload):
    """Like fake_get, but requests whose URL contains url_part return payload instead.

    Used for "no records" cases, e.g. fake_get_returning("cpicpgx.org", []).
    """
    def fake(url, *args, **kwargs):
        if url_part in url:
            return FakeResponse(payload)
        return fake_get(url, *args, **kwargs)
    return fake


def vv_down(*args, **kwargs):
    """Stand-in for the VariantValidator lookup when the service can't be reached."""
    raise requests.ConnectionError("VariantValidator unreachable")

# Fixtures: switch the fake APIs on for a test

@pytest.fixture
def mock_pgx_apis():
    """Replaces PharmVar, CPIC and ClinPGx requests with the mock data."""
    with patch(f"{API_pgx}.requests.get", side_effect=fake_get), \
         patch("time.sleep"): # skip pauses between ClinPGx requests
        yield


@pytest.fixture
def mock_vv_api():
    """Replaces the VariantValidator login (GET) and lookup (POST) with the mock data."""
    with patch(f"{API_vv}.requests.get", side_effect=fake_get), \
         patch(f"{API_vv}.requests.post", side_effect=fake_get):
        yield


def submitted_variant(mock_name):
    """Returns the variant a VariantValidator mock was made for, so tests always match it."""
    for record in MOCKS[mock_name].values():
        if isinstance(record, dict) and "submitted_variant" in record:
            return record["submitted_variant"]


# Tests for pharmvar_api()

def test_pharmvar_returns_allele(mock_pgx_apis, mock_vv_api):
    """
    Tests if a known star allele returns a valid result from the mock data.
    """
    result = pharmvar_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["Allele"] == "CYP2C19*2"
    assert result["Variants"]


def test_pharmvar_not_found():
    """
    Tests if a 404 from PharmVar comes back as Valid=False with a reason.
    """
    def fake_404(url, **kwargs):
        return FakeResponse(None, status_code=404)

    with patch(f"{API_pgx}.requests.get", side_effect=fake_404):
        result = pharmvar_api("CYP2C19*999")

    assert result["Valid"] is False
    assert "not found" in result["Reason"].lower()
    # "Not found" is a permanent answer, so it may be stored.
    assert result["Temporary"] is False


def test_pharmvar_promoter_variant_noted_in_description(mock_pgx_apis, mock_vv_api, monkeypatch):
    """
    Tests that for CYP2C19*17 the promoter variant (no MANE Select transcript) is kept,
    gets the intergenic note, and the allele description says a variant is not shown.
    """
    monkeypatch.setitem(MOCKS, "pharmvar_allele", PHARMVAR_MOCKS["CYP2C19*17"])

    result = pharmvar_api("CYP2C19*17")

    assert result["Valid"] is True
    assert result["HGNC_ID"] == "HGNC:2621"
    assert result["Allele_Description"] == (
        "NM_000769.4:c.[991A>G] (+1 variant(s) with no MANE Select transcript, see variants table)"
    )
    # Intergenic is a valid answer, not a VariantValidator failure.
    assert result["VV_Reason"] is None
    assert result["VV_Temporary"] is False

    variants = {v["Variant_HGVS"]: v for v in result["Variants"]}
    promoter = variants["NC_000010.11:g.94761900C>T"]
    coding = variants["NC_000010.11:g.94842866A>G"]
    assert promoter["MANE_Select_Transcript"] is None
    assert "intergenic" in promoter["VV_Note"]
    assert coding["MANE_Select_Transcript"] == "NM_000769.4:c.991A>G"
    assert coding["VV_Note"] is None


def test_pharmvar_reference_allele_has_no_variants(mock_pgx_apis, monkeypatch):
    """
    Tests that CYP2D6*1 (reference allele) gives an explanation instead of None.
    PharmVar only lists GRCh37 entries for it, which are differences in the GRCh37
    reference, not real variants, so they must not be shown.
    """
    monkeypatch.setitem(MOCKS, "pharmvar_allele", PHARMVAR_MOCKS["CYP2D6*1"])

    result = pharmvar_api("CYP2D6*1")

    assert result["Valid"] is True
    assert result["Variants"] == []
    assert result["Allele_Description"].startswith("No GRCh38 sequence variants listed in PharmVar")
    # No variants go to VariantValidator, so the HGNC ID comes from HGNC via the gene symbol.
    assert result["HGNC_ID"] == "HGNC:2625"
    assert not result.get("Temporary")


def test_pharmvar_gene_deletion_has_no_variants(mock_pgx_apis, monkeypatch):
    """
    Tests that CYP2D6*5 (whole-gene deletion, no variants in PharmVar) gives an
    explanation instead of None, and still gets the gene's HGNC ID.
    """
    monkeypatch.setitem(MOCKS, "pharmvar_allele", PHARMVAR_MOCKS["CYP2D6*5"])

    result = pharmvar_api("CYP2D6*5")

    assert result["Valid"] is True
    assert result["Variants"] == []
    assert result["Allele_Description"].startswith("No GRCh38 sequence variants listed in PharmVar")
    assert result["HGNC_ID"] == "HGNC:2625"
    assert not result.get("Temporary")


def test_pharmvar_vv_down_sets_reason_and_temporary(mock_pgx_apis, mock_vv_api, monkeypatch):
    """
    Tests that when VariantValidator can't be reached, PharmVar data is still returned,
    the failure is reported in VV_Reason and marked temporary, and the allele description
    does not show a broken "None.[]" value.
    """
    monkeypatch.setitem(MOCKS, "pharmvar_allele", PHARMVAR_MOCKS["CYP2C19*17"])

    with patch(f"{API_vv}.requests.post", side_effect=vv_down):
        result = pharmvar_api("CYP2C19*17")

    assert result["Valid"] is True
    assert "Network failure during VariantValidator consult" in result["VV_Reason"]
    assert result["VV_Temporary"] is True
    assert result["Allele_Description"] == "+2 variant(s) with no MANE Select transcript, see variants table"


def test_pharmvar_variant_order_does_not_change_description(mock_pgx_apis, mock_vv_api, monkeypatch):
    """
    Tests that the order of variants in the PharmVar record does not change the Allele_Description.
    CYP2C19*17 has two variants, one promoter and one coding. The promoter variant is listed first
    in the mock data, but if the coding variant were listed first, the description should still
    be the same.
    """
    # Reverse the order of variants in a copy, so PHARMVAR_MOCKS stays unchanged for other tests.
    reversed_mock = copy.deepcopy(PHARMVAR_MOCKS["CYP2C19*17"])
    reversed_mock[0]["variants"].reverse()
    monkeypatch.setitem(MOCKS, "pharmvar_allele", reversed_mock)

    result = pharmvar_api("CYP2C19*17")

    assert result["Valid"] is True
    assert result["Allele_Description"] == (
        "NM_000769.4:c.[991A>G] (+1 variant(s) with no MANE Select transcript, see variants table)"
    )

# Tests for vv_api()

def test_vv_outdated_lrg_gives_note(mock_vv_api):
    """
    Tests if an LRG input mapping to an outdated transcript is standardised with a note.
    """
    variant = submitted_variant("vv_LRG_outdated")

    result = vv_api([variant])[variant]

    assert result["Valid"] is True
    assert result["GRCh38_HGVS"].startswith("NC_")
    assert "older than MANE Select" in result["Reason"]


def test_vv_invalid_variant(mock_vv_api):
    """
    Tests if a variant VariantValidator cannot validate returns Valid=False.
    """
    variant = submitted_variant("vv_incorrect")

    result = vv_api([variant])[variant]

    assert result["Valid"] is False
    assert result["Reason"]
    # An invalid variant is a permanent answer, not a temporary failure.
    assert not result.get("Temporary")


def test_vv_intergenic_variant_is_valid(mock_vv_api):
    """
    Tests that a variant outside any transcript (promoter variant) is a valid result
    with an HGNC ID and a note, not a "check input" error.
    """
    variant = submitted_variant("vv_intergenic")

    result = vv_api(variant)

    assert result["Valid"] is True
    assert result["GRCh38_HGVS"] == "NC_000010.11:g.94761288C>T"
    assert result["HGNC_ID"] == "HGNC:2621"
    assert result["MANE_Select_Transcript"] is None
    assert result["Protein_Consequences"] is None
    assert "intergenic" in result["Reason"]


def test_vv_mixed_batch_marks_only_intergenic_variant(mock_vv_api):
    """
    Tests that in a batch with one intergenic and one coding variant (CYP2C19*17), only the
    promoter variant is treated as intergenic, even though the top-level flag is "gene_variant".
    """
    promoter = "NC_000010.11:g.94761900C>T"
    coding = "NC_000010.11:g.94842866A>G"

    results = vv_api([promoter, coding])

    # The reason for using the record key: the top-level flag doesn't show the intergenic variant.
    assert MOCKS["vv_intergenic_mixed"]["flag"] == "gene_variant"

    assert results[promoter]["Valid"] is True
    assert results[promoter]["MANE_Select_Transcript"] is None
    assert results[promoter]["HGNC_ID"] == "HGNC:2621"
    assert "intergenic" in results[promoter]["Reason"]

    assert results[coding]["Valid"] is True
    assert results[coding]["MANE_Select_Transcript"] == "NM_000769.4:c.991A>G"
    assert results[coding]["Protein_Consequences"] == "NP_000760.1:p.(Ile331Val)"


def test_vv_network_failure_is_temporary(mock_vv_api):
    """
    Tests that when VariantValidator can't be reached, every variant gets Valid=False
    and is marked temporary, so the result is not stored.
    """
    variant = submitted_variant("vv_intergenic")

    with patch(f"{API_vv}.requests.post", side_effect=vv_down):
        result = vv_api([variant])[variant]

    assert result["Valid"] is False
    assert result["Temporary"] is True


def test_vv_login_failure_is_temporary(mock_vv_api):
    """
    Tests that when VariantValidator login fails, every variant gets Valid=False
    and is marked temporary, so the result is not stored.
    """
    variant = submitted_variant("vv_intergenic")

    with patch(f"{API_vv}.requests.get", side_effect=requests.ConnectionError("login down")):
        result = vv_api([variant])[variant]

    assert result["Valid"] is False
    assert result["Temporary"] is True

def test_refresh_id_token():
    """
    Tests that the refresh_id_token() function returns the new ID token from the refresh response.
    """
    with patch(f"{API_vv}.requests.get", return_value=FakeResponse({"userIDToken": "new-id-token"})):
        token = refresh_id_token("fake-refresh-token", "fake-session")

    assert token == "new-id-token"

# Tests for errors.handle_http_error()

def make_http_error(status_code):
    """Builds the error requests raises for an HTTP status code (e.g. 404)."""
    return requests.exceptions.HTTPError("error", response=FakeResponse(None, status_code=status_code))


def test_http_error_404_is_permanent():
    """
    Tests that a 404 (item doesn't exist) is not temporary, so the answer may be stored.
    """
    result = handle_http_error(make_http_error(404), api_name="PharmVar")

    assert result["Valid"] is False
    assert result["Temporary"] is False


def test_http_error_401_is_temporary():
    """
    Tests that a 401 (login or API key problem) is temporary: it works again once fixed.
    """
    result = handle_http_error(make_http_error(401), api_name="PharmVar")

    assert result["Valid"] is False
    assert result["Temporary"] is True


def test_http_error_500_is_temporary():
    """
    Tests that a 500 (server error) is temporary: the same request may work later.
    """
    result = handle_http_error(make_http_error(500), api_name="PharmVar")

    assert result["Valid"] is False
    assert result["Temporary"] is True


def test_http_error_404_not_in_url_is_temporary():
    """
    Tests that a 404 from an API where the searched item is not in the URL (CPIC,
    VariantValidator) is temporary, because it means the API itself failed.
    """
    result = handle_http_error(make_http_error(404), api_name="CPIC", item_in_url=False)

    assert result["Valid"] is False
    assert result["Temporary"] is True

# Tests for data_unification()

def test_data_unification_complete_result_not_temporary(mock_pgx_apis, mock_vv_api, monkeypatch):
    """
    Tests that a result with only permanent answers (here, CYP2C19*17 has no ClinPGx
    annotation in the mock data) has Temporary_Failure=False, so it may be stored.
    """
    monkeypatch.setitem(MOCKS, "pharmvar_allele", PHARMVAR_MOCKS["CYP2C19*17"])

    result = data_unification("CYP2C19*17")

    assert result["Valid"] is True
    assert result["Temporary_Failure"] is False
    assert result["VV_Missing_Reason"] is None


def test_data_unification_vv_down_is_temporary(mock_pgx_apis, mock_vv_api, monkeypatch):
    """
    Tests that a VariantValidator outage marks the whole result as a temporary failure
    and gives a VV_Missing_Reason, even though PharmVar itself worked (#38).
    """
    monkeypatch.setitem(MOCKS, "pharmvar_allele", PHARMVAR_MOCKS["CYP2C19*17"])

    with patch(f"{API_vv}.requests.post", side_effect=vv_down):
        result = data_unification("CYP2C19*17")

    assert result["Valid"] is True
    assert result["PharmVar_Missing_Reason"] is None
    assert "Network failure during VariantValidator consult" in result["VV_Missing_Reason"]
    assert result["Temporary_Failure"] is True


def test_data_unification_guideline_failure_is_temporary(mock_vv_api):
    """
    Tests that a failed ClinPGx guideline download (drug shown without its guideline
    details) marks the result as a temporary failure.
    """
    failing = fake_get_failing("guidelineAnnotation", error=requests.ConnectionError("down"))

    with patch(f"{API_pgx}.requests.get", side_effect=failing), patch("time.sleep"):
        result = data_unification("CYP2C19*2")

    assert result["Valid"] is True
    assert result["ClinPGx_Missing_Reason"] is None
    assert result["Temporary_Failure"] is True


def test_data_unification_pharmvar_not_found_is_permanent(mock_vv_api):
    """
    Tests that a PharmVar 404 ("not found") is a permanent answer, while CPIC and
    ClinPGx still return their data.
    """
    failing = fake_get_failing("pharmvar.org", status_code=404)

    with patch(f"{API_pgx}.requests.get", side_effect=failing), patch("time.sleep"):
        result = data_unification("CYP2C19*2")

    assert result["Valid"] is True
    assert result["PharmVar_Missing_Reason"]
    assert result["Temporary_Failure"] is False


def test_data_unification_pharmvar_server_error_is_temporary(mock_vv_api):
    """
    Tests that a PharmVar server error (503) is temporary, so the result is not stored,
    while CPIC and ClinPGx still return their data.
    """
    failing = fake_get_failing("pharmvar.org", status_code=503)

    with patch(f"{API_pgx}.requests.get", side_effect=failing), patch("time.sleep"):
        result = data_unification("CYP2C19*2")

    assert result["Valid"] is True
    assert result["PharmVar_Missing_Reason"]
    assert result["Temporary_Failure"] is True


# Tests for cpic_api()

def test_cpic_returns_allele(mock_pgx_apis):
    """
    Tests if a known star allele returns its findings and PubMed citation links.
    """
    result = cpic_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["Allele"] == "CYP2C19*2"
    assert result["Academic_Findings"]
    assert result["Citation_Link"]
    assert all(link.startswith("https://pubmed.ncbi.nlm.nih.gov/") for link in result["Citation_Link"])


def test_cpic_lowercase_input():
    """
    Tests that the input is cleaned (upper case) and split into gene and allele for the CPIC URL.
    """
    with patch(f"{API_pgx}.requests.get", side_effect=fake_get) as fake:
        result = cpic_api(" cyp2c19*2 ")

    assert result["Allele"] == "CYP2C19*2"
    requested_url = fake.call_args.args[0]
    assert "name=eq.*2" in requested_url
    assert "genesymbol=eq.CYP2C19" in requested_url


def test_cpic_not_found_is_permanent():
    """
    Tests that an allele CPIC has no record for (empty list) gives Valid=False with a
    reason, and is not temporary, so the answer may be stored.
    """
    with patch(f"{API_pgx}.requests.get", side_effect=fake_get_returning("cpicpgx.org", [])):
        result = cpic_api("CYP2C19*999")

    assert result["Valid"] is False
    assert "No CPIC records found" in result["Reason"]
    assert not result.get("Temporary")


def test_cpic_network_failure_is_temporary():
    """
    Tests that when CPIC can't be reached, the result is Valid=False and temporary.
    """
    failing = fake_get_failing("cpicpgx.org", error=requests.ConnectionError("down"))

    with patch(f"{API_pgx}.requests.get", side_effect=failing):
        result = cpic_api("CYP2C19*2")

    assert result["Valid"] is False
    assert "Network failure during CPIC" in result["Reason"]
    assert result["Temporary"] is True


def test_cpic_server_error_is_temporary():
    """
    Tests that a CPIC server error (503) is temporary.
    """
    failing = fake_get_failing("cpicpgx.org", status_code=503)

    with patch(f"{API_pgx}.requests.get", side_effect=failing):
        result = cpic_api("CYP2C19*2")

    assert result["Valid"] is False
    assert result["Temporary"] is True


# Tests for clinpgx_api()

def test_clinpgx_returns_drugs(mock_pgx_apis):
    """
    Tests if a known star allele returns one entry per drug, each with its annotations,
    and guideline details fetched from ClinPGx. Nothing failed, so it is not temporary.
    """
    result = clinpgx_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["Allele"] == "CYP2C19*2"
    assert result["Drugs"]
    assert result["Temporary"] is False

    drug_names = [drug["Drug"] for drug in result["Drugs"]]
    assert len(drug_names) == len(set(drug_names))  # one entry per drug
    for drug in result["Drugs"]:
        assert drug["Annotations"]
    assert any(drug["Guideline_Details"] for drug in result["Drugs"])


def test_clinpgx_strongest_evidence_first(mock_pgx_apis):
    """
    Tests that drugs are ordered by their strongest level of evidence (1A first).
    """
    order = {"1A": 0, "1B": 1, "2A": 2, "2B": 3, "3": 4, "4": 5}

    result = clinpgx_api("CYP2C19*2")

    best_levels = [
        min(order.get(str(a["Level"]).upper(), len(order)) for a in drug["Annotations"])
        for drug in result["Drugs"]
    ]
    assert best_levels == sorted(best_levels)


def test_clinpgx_allele_not_annotated_is_permanent(mock_pgx_apis):
    """
    Tests that an allele with no ClinPGx annotation for its gene gives Valid=False with
    a reason, and is not temporary.
    """
    result = clinpgx_api("CYP2C19*999")

    assert result["Valid"] is False
    assert "No ClinPGx annotations found" in result["Reason"]
    assert not result.get("Temporary")


def test_clinpgx_network_failure_is_temporary():
    """
    Tests that when ClinPGx can't be reached, the result is Valid=False and temporary.
    """
    failing = fake_get_failing("summaryAnnotation", error=requests.ConnectionError("down"))

    with patch(f"{API_pgx}.requests.get", side_effect=failing):
        result = clinpgx_api("CYP2C19*2")

    assert result["Valid"] is False
    assert "Network failure during ClinPGx" in result["Reason"]
    assert result["Temporary"] is True


def test_clinpgx_guideline_failure_is_temporary():
    """
    Tests that if the guideline downloads fail, the drugs are still returned (without
    guideline details), but the result is marked temporary so it is not stored.
    """
    failing = fake_get_failing("guidelineAnnotation", error=requests.ConnectionError("down"))

    with patch(f"{API_pgx}.requests.get", side_effect=failing), patch("time.sleep"):
        result = clinpgx_api("CYP2C19*2")

    assert result["Valid"] is True
    assert result["Drugs"]
    assert all(drug["Guideline_Details"] == [] for drug in result["Drugs"])
    assert result["Temporary"] is True