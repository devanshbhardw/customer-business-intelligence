"""Checks for the generated Power BI project - the 'test on Linux' step, because Power BI Desktop is Windows-only.

    python -m powerbi.check_powerbi

1. CSV files: present, headers == model columns, keys unique, sort-by columns consistent.
2. Model: unique names, every DAX reference ([Measure], 'Table'[Column]) exists, TMDL indentation sane.
3. Relationships: 'one' side unique, data types match, orphan keys reported.
4. Report: every visual field exists (measure vs column), JSON files valid against Microsoft's published
   PBIR JSON schemas (if a local copy exists in powerbi/.schemas, see download_schemas()).
5. Numbers: the KPI measures recomputed from the CSVs (same logic as the DAX) equal analytics.kpi_overview,
   i.e. Power BI will show the same headline numbers as the web app.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from powerbi.model_spec import RELATIONSHIPS, TABLE_BY_NAME, TABLES
from powerbi.report_spec import PAGES

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SCHEMAS = ROOT / ".schemas"          # optional local copy of github.com/microsoft/json-schemas (fabric/...)
SCHEMA_URL = "https://developer.microsoft.com/json-schemas/"

problems: list[str] = []
warnings: list[str] = []


def fail(msg: str):
    problems.append(msg)
    print("   FAIL", msg)


def ok(msg: str):
    print("   ok  ", msg)


def load(t) -> pd.DataFrame:
    return pd.read_csv(DATA / t.csv, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8")


# --------------------------------------------------------------------------- 1. CSVs
def check_csvs() -> dict[str, pd.DataFrame]:
    print(" CSV files")
    frames = {}
    for t in TABLES:
        p = DATA / t.csv
        if not p.exists():
            fail(f"{t.csv} missing - run python -m powerbi.build_powerbi")
            continue
        df = load(t)
        frames[t.name] = df
        cols = [c.name for c in t.columns]
        if list(df.columns) != cols:
            fail(f"{t.csv}: header {list(df.columns)} != model {cols}")
        for c in t.columns:
            if c.sort_by:
                pairs = df[[c.name, c.sort_by]].drop_duplicates()
                if pairs[c.name].duplicated().any():
                    fail(f"{t.name}[{c.name}] has several {c.sort_by} values per value (Power BI refuses sortByColumn)")
            if c.kind in ("int", "count", "num", "money", "pct"):
                bad = pd.to_numeric(df[c.name].dropna(), errors="coerce").isna().sum()
                if bad:
                    fail(f"{t.name}[{c.name}]: {bad} non-numeric values")
            if c.kind == "date":
                bad = pd.to_datetime(df[c.name].dropna(), format="%Y-%m-%d", errors="coerce").isna().sum()
                if bad:
                    fail(f"{t.name}[{c.name}]: {bad} bad dates")
            if c.kind == "bool" and not set(df[c.name].dropna().unique()) <= {"true", "false"}:
                fail(f"{t.name}[{c.name}]: booleans must be true/false")
    ok(f"{len(frames)} CSV files, {sum(len(f) for f in frames.values()):,} rows, headers match the model")
    return frames


# --------------------------------------------------------------------------- 2. model
DAX_COL = re.compile(r"(?:'([^']+)'|\b([A-Za-z_][A-Za-z0-9_]*))\[([^\]]+)\]")
DAX_MEASURE = re.compile(r"(?<![\w'\]])\[([^\]]+)\]")


def check_model():
    print(" Semantic model")
    measures = {ms.name: t.name for t in TABLES for ms in t.measures}
    all_measures = [ms.name for t in TABLES for ms in t.measures]
    dupes = {n for n in all_measures if all_measures.count(n) > 1}
    if dupes:
        fail(f"duplicate measure names: {dupes}")
    for t in TABLES:
        names = [c.name for c in t.columns]
        if len(set(names)) != len(names):
            fail(f"{t.name}: duplicate column names")
        for c in t.columns:
            if c.name in measures:
                fail(f"measure '{c.name}' has the same name as column {t.name}[{c.name}]")
            if c.sort_by and c.sort_by not in names:
                fail(f"{t.name}[{c.name}] sortByColumn {c.sort_by} missing")
    if len({t.name for t in TABLES}) != len(TABLES):
        fail("duplicate table names")
    n_refs = 0
    for t in TABLES:
        for ms in t.measures:
            stripped = re.sub(r'"[^"]*"', '""', ms.expr)
            for tq, tu, col in DAX_COL.findall(stripped):
                tbl = tq or tu
                n_refs += 1
                if tbl not in TABLE_BY_NAME:
                    fail(f"[{ms.name}] references unknown table {tbl}")
                elif col not in {c.name for c in TABLE_BY_NAME[tbl].columns}:
                    fail(f"[{ms.name}] references unknown column {tbl}[{col}]")
            for name in DAX_MEASURE.findall(stripped):
                n_refs += 1
                if name not in measures:
                    fail(f"[{ms.name}] references unknown measure [{name}]")
            if stripped.count("(") != stripped.count(")"):
                fail(f"[{ms.name}] unbalanced parentheses")
    ok(f"{len(TABLES)} tables, {len(all_measures)} measures, {n_refs} DAX references resolved")

    # TMDL text sanity: tab indentation only, every table file declares exactly its table, refs exist
    defs = ROOT / "CBI.SemanticModel" / "definition"
    for f in sorted(defs.rglob("*.tmdl")):
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            lead = line[: len(line) - len(line.lstrip())]
            if lead.replace("\t", "") and not lead.startswith("\t\t\t\t"):
                fail(f"{f.name}:{i} indentation uses spaces outside an expression")
    model = (defs / "model.tmdl").read_text(encoding="utf-8")
    for t in TABLES:
        tf = defs / "tables" / f"{t.name}.tmdl"
        if not tf.exists():
            fail(f"missing {tf.name}")
        elif f"ref table" not in model or t.name not in model:
            fail(f"model.tmdl does not reference {t.name}")
    ok("TMDL files: indentation and table references")


# --------------------------------------------------------------------------- 3. relationships
def check_relationships(frames):
    print(" Relationships")
    kinds = {(t.name, c.name): c.kind for t in TABLES for c in t.columns}
    for ft, fc, tt, tc in RELATIONSHIPS:
        if (ft, fc) not in kinds or (tt, tc) not in kinds:
            fail(f"relationship {ft}[{fc}] -> {tt}[{tc}]: column missing")
            continue
        norm = lambda k: "text" if k in ("key", "text") else k
        if norm(kinds[(ft, fc)]) != norm(kinds[(tt, tc)]):
            fail(f"relationship {ft}[{fc}] -> {tt}[{tc}]: type {kinds[(ft, fc)]} vs {kinds[(tt, tc)]}")
        if ft not in frames or tt not in frames:
            continue
        one = frames[tt][tc].dropna()
        if one.duplicated().any():
            fail(f"{tt}[{tc}] is not unique - cannot be the 'one' side")
        many = frames[ft][fc].dropna()
        orphans = (~many.isin(set(one))).sum()
        msg = f"{ft}[{fc}] -> {tt}[{tc}]"
        if orphans:
            warnings.append(f"{msg}: {orphans:,} of {len(many):,} keys have no match")
            print(f"   warn  {msg}: {orphans:,} keys without a match (shown as (Blank))")
        else:
            ok(msg)
    # two filter paths between the same tables make Power BI deactivate a relationship
    graph = {}
    for ft, fc, tt, tc in RELATIONSHIPS:
        graph.setdefault(tt, []).append(ft)        # filters flow from one -> many
    for start in graph:
        seen, paths = {}, [[start]]
        while paths:
            p = paths.pop()
            for nxt in graph.get(p[-1], []):
                seen[nxt] = seen.get(nxt, 0) + 1
                paths.append(p + [nxt])
        amb = [k for k, n in seen.items() if n > 1]
        if amb:
            fail(f"ambiguous filter paths from {start} to {amb}")
    ok("no ambiguous filter paths")


# --------------------------------------------------------------------------- 4. report
def check_report():
    print(" Report")
    cols = {(t.name, c.name) for t in TABLES for c in t.columns}
    meas = {(t.name, ms.name) for t in TABLES for ms in t.measures}
    n = 0
    for p in PAGES:
        for v in p.visuals:
            n += 1
            fields = [f for fs in v.roles.values() for f in fs] + ([v.sort[0]] if v.sort else [])
            for f in fields:
                if f.kind == "measure" and (f.table, f.name) not in meas:
                    fail(f"page '{p.name}': measure {f.table}[{f.name}] does not exist")
                if f.kind in ("column", "sum") and (f.table, f.name) not in cols:
                    fail(f"page '{p.name}': column {f.table}[{f.name}] does not exist")
            if not (0 <= v.x and v.x + v.w <= 1280 and 0 <= v.y and v.y + v.h <= 720):
                fail(f"page '{p.name}': visual '{v.title}' is outside the 1280x720 canvas")
    ok(f"{len(PAGES)} pages, {n} visuals, all fields exist and fit the canvas")
    validate_json_schemas()


def validate_json_schemas():
    files = [ROOT / "CBI.pbip", ROOT / "CBI.SemanticModel" / "definition.pbism",
             *sorted((ROOT / "CBI.Report").rglob("*.json")), ROOT / "CBI.Report" / "definition.pbir"]
    files = [f for f in files if "StaticResources" not in f.parts]
    if not SCHEMAS.exists():
        print("   skip  JSON-schema validation (no local schema copy in powerbi/.schemas)")
        return
    try:
        from jsonschema import Draft7Validator
        from referencing import Registry, Resource
    except ImportError:
        print("   skip  JSON-schema validation (pip install jsonschema)")
        return

    def retrieve(uri: str):
        path = SCHEMAS / uri.removeprefix(SCHEMA_URL).split("#")[0]
        return Resource.from_contents(json.loads(path.read_text(encoding="utf-8")))

    registry = Registry(retrieve=retrieve)
    before = len(problems)
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        uri = doc["$schema"]
        schema = retrieve(uri).contents
        errors = sorted(Draft7Validator(schema, registry=registry).iter_errors(doc), key=lambda e: e.path)
        for e in errors[:3]:
            fail(f"{f.relative_to(ROOT)}: {'/'.join(map(str, e.path))}: {e.message[:200]}")
    if len(problems) == before:
        ok(f"{len(files)} JSON files valid against Microsoft's PBIR/PBIP schemas")


# --------------------------------------------------------------------------- 5. numbers
def check_numbers(frames):
    print(" KPI totals vs web app (analytics.kpi_overview)")
    from pipeline.db import get_engine
    try:
        ref = pd.read_sql("SELECT * FROM analytics.kpi_overview", get_engine(readonly=True)).iloc[0]
    except Exception as e:  # noqa: BLE001
        print(f"   skip  database not reachable ({e.__class__.__name__})")
        return
    o = frames["Orders"]
    num = lambda s: pd.to_numeric(s)
    per_cust = o.groupby("Customer Key").size()
    items = len(frames["Order Items"])
    mine = {
        "revenue": num(o["Order Value"]).sum(),
        "product_revenue": num(o["Product Value"]).sum(),
        "gross_profit": num(o["Gross Profit"]).sum(),
        "gross_margin_pct": 100 * num(o["Gross Profit"]).sum() / num(o["Product Value"]).sum(),
        "orders": len(o),
        "customers": o["Customer Key"].nunique(),
        "avg_order_value": num(o["Order Value"]).mean(),
        "items_sold": num(o["Items"]).sum(),
        "repeat_customer_pct": 100 * (per_cust > 1).mean(),
        "avg_review_score": num(o["Review Score"]).mean(),
        "late_delivery_pct": 100 * num(o["Late Flag"]).mean(),
        "avg_delivery_days": num(o["Delivery Days"]).mean(),
        "return_rate_pct": 100 * len(frames["Returns"]) / items,
        "refunds": num(frames["Returns"]["Refund"]).sum(),
    }
    for k, v in mine.items():
        r = float(ref[k])
        tol = 0.051 if k.endswith(("pct", "score", "days", "value")) else 0.6
        if abs(v - r) > tol:
            fail(f"{k}: Power BI data gives {v:,.2f} but web app shows {r:,.2f}")
        else:
            ok(f"{k:<20} {v:>16,.2f}  (web app {r:,.2f})")


# --------------------------------------------------------------------------- measures.md
def write_measures_doc():
    L = ["# Power BI model: tables and DAX measures", "",
         "Generated by `python -m powerbi.build_powerbi` from `powerbi/model_spec.py` - do not edit by hand.", "",
         "Percentages are fractions formatted as %. *(synthetic)* = based on generated data (cost, returns, web).", "",
         "## Relationships (many → one, single direction)", ""]
    L += [f"- `{ft}[{fc}]` → `{tt}[{tc}]`" for ft, fc, tt, tc in RELATIONSHIPS]
    L += ["", "## Tables", "", "| Table | CSV | Rows | Description |", "|---|---|---|---|"]
    for t in TABLES:
        rows = sum(1 for _ in open(DATA / t.csv, encoding="utf-8")) - 1 if (DATA / t.csv).exists() else "?"
        L.append(f"| {t.name} | `{t.csv}` | {rows:,} | {t.description} |" if isinstance(rows, int)
                 else f"| {t.name} | `{t.csv}` | ? | {t.description} |")
    L += ["", "## Measures", ""]
    for t in TABLES:
        if not t.measures:
            continue
        L += [f"### {t.name}", "", "| Measure | DAX | Format | Meaning |", "|---|---|---|---|"]
        for ms in t.measures:
            dax = ms.expr.replace("\n", " ").replace("|", "\\|")
            L.append(f"| **{ms.name}** | `{dax}` | `{ms.fmt}` | {ms.description} |")
        L.append("")
    (ROOT / "measures.md").write_text("\n".join(L), encoding="utf-8")


def run_checks() -> bool:
    problems.clear()
    warnings.clear()
    frames = check_csvs()
    check_model()
    check_relationships(frames)
    check_report()
    check_numbers(frames)
    print(f" => {len(problems)} problem(s), {len(warnings)} warning(s)")
    return not problems


if __name__ == "__main__":
    raise SystemExit(0 if run_checks() else 1)
