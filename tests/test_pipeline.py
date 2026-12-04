"""
Tests for the pipeline rules and its output files.

Run:  python -m pytest -q
No network, database or Databricks needed: the tests use pure functions
and the committed CSVs in data/processed/.
"""

import csv
import importlib.util
import re
import sys
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data/processed"
sys.path.insert(0, str(ROOT / "scripts"))   # steps do "import common"

import common  # noqa: E402


def load_step(number):
    """Import scripts/NN_*.py (names start with a digit, so no plain import)."""
    path = next((ROOT / "scripts").glob(f"{number:02d}_*.py"))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qualify = load_step(19)
resolve = load_step(20)


def read_csv(name, delimiter=","):
    with (PROCESSED / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=delimiter))


# --------------------------------------------------
# Shared helpers (common.py)
# --------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("https://x.de", "https://x.de"),
    ("//x.de", "https://x.de"),
    ("www.x.de", "https://www.x.de"),
    ("x.de", "https://x.de"),
    ("not a website", ""),
])
def test_normalize_website(raw, expected):
    assert common.normalize_website(raw) == expected


def test_make_record_fills_every_column_and_rejects_typos():
    record = common.make_record(company="A GmbH", source_name="S", source_url="u")
    assert list(record) == common.FIELDS
    with pytest.raises(KeyError):
        common.make_record(company="A", compnay_typo="x")


def test_find_keywords_matches_whole_words_only():
    text = "wir betreiben geflügelhaltung und schweinemast."
    found = common.find_keywords(text, ["geflügelhaltung", "schwein", "schweinemast"])
    assert found == ["geflügelhaltung", "schweinemast"]


# --------------------------------------------------
# Livestock classification (step 19)
# --------------------------------------------------

@pytest.mark.parametrize("text, sector", [
    ("Unser Betrieb: Schweinemast seit 1990.", "Pig Production"),
    ("Milchviehhaltung und Bullenmast auf 500 ha.", "Mixed Livestock Production"),
    # regression: casefold turns "ß" into "ss"; the crop rule must still match
    ("Wir betreiben ausschließlich Ackerbau.", "Out of Scope - Crop Only"),
    ("Willkommen auf unserer Website.", "Livestock Farming - Relevance Unverified"),
])
def test_classify(text, sector):
    assert qualify.classify(text)[0] == sector


# --------------------------------------------------
# Entity resolution (step 20) and the dbt matching key
# --------------------------------------------------

@pytest.mark.parametrize("a, b", [
    ("Müller GmbH & Co. KG", "MÜLLER GmbH & Co KG"),
    ("Großmolkerei eG", "GROSSMOLKEREI eG"),
    ("Nord/Ost e.V.", "Nord Ost e V"),        # symbols become spaces
])
def test_same_company_gets_same_key(a, b):
    assert resolve.normalize_name(a) == resolve.normalize_name(b)


def test_company_id_is_stable_and_well_formed():
    cid = resolve.company_id("müller gmbh co kg")
    assert cid == resolve.company_id("müller gmbh co kg")
    assert re.fullmatch(r"COMP_[0-9a-f]{20}", cid)


def dbt_name_key(name):
    """
    Python copy of dbt_version/macros/name_key.sql, following Spark's
    rules (\\s matches ASCII whitespace only). Change both together.
    """
    spaces = " \t\n\x0b\f\r"
    key = name.lower().replace("ß", "ss")
    key = "".join(
        c if unicodedata.category(c)[0] in "LN" or c == "_" or c in spaces else " "
        for c in key
    )
    return re.sub(rf"[{spaces}]+", " ", key).strip(" ")


def test_dbt_key_equals_python_key_for_every_listing():
    # The dbt version must find the same companies with the same IDs.
    different = [
        row["company"] for row in read_csv("discovery_candidates.csv", ";")
        if dbt_name_key(row["company"]) != resolve.normalize_name(row["company"])
    ]
    assert different == []


# --------------------------------------------------
# Committed output files
# --------------------------------------------------

def test_staging_export_is_well_formed():
    rows = read_csv("discovery_candidates.csv", ";")
    lines = (PROCESSED / "discovery_candidates.csv").read_text(encoding="utf-8").splitlines()

    assert len(lines) == len(rows) + 1                     # one record per line
    assert all(row["id"].isdigit() for row in rows)
    assert all(row["source_url"].startswith("http") for row in rows)
    assert len({row["source_name"] for row in rows}) == 14


def test_resolved_companies_match_the_listings():
    resolved = read_csv("resolved_companies.csv")
    ids = [row["company_id"] for row in resolved]
    listed = {
        resolve.company_id(resolve.normalize_name(row["company"]))
        for row in read_csv("discovery_candidates.csv", ";")
    }

    assert len(ids) == len(set(ids))                       # one row per company
    assert set(ids) == listed                              # every listing resolved
