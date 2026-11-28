"""Power BI project consistency (no Windows needed). Full checks incl. data: python -m powerbi.check_powerbi"""
import json
from pathlib import Path

import pytest

from powerbi import check_powerbi as chk
from powerbi.model_spec import TABLES

ROOT = Path(__file__).resolve().parents[1] / "powerbi"


@pytest.fixture(autouse=True)
def _reset():
    chk.problems.clear()
    yield


def test_model_names_and_dax_references():
    chk.check_model()
    assert chk.problems == []


def test_report_fields_exist_and_schema_valid():
    if not (ROOT / "CBI.Report").exists():
        pytest.skip("run python -m powerbi.build_powerbi first")
    chk.check_report()
    assert chk.problems == []


def test_relationships_and_kpis_match_web_app():
    if not (ROOT / "data" / "orders.csv").exists():
        pytest.skip("CSV export missing")
    frames = chk.check_csvs()
    chk.check_relationships(frames)
    chk.check_numbers(frames)
    assert chk.problems == []


def test_every_table_has_a_tmdl_file_and_csv_partition():
    for t in TABLES:
        f = ROOT / "CBI.SemanticModel" / "definition" / "tables" / f"{t.name}.tmdl"
        if not f.exists():
            pytest.skip("model not generated")
        assert f'\\{t.csv}"' in f.read_text(encoding="utf-8")


def test_pbip_points_to_report():
    p = ROOT / "CBI.pbip"
    if not p.exists():
        pytest.skip("not generated")
    assert json.loads(p.read_text())["artifacts"][0]["report"]["path"] == "CBI.Report"
