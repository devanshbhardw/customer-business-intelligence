"""Build the Power BI project on Linux.

    python -m powerbi.build_powerbi            # export CSVs + write model + report + checks + zip
    python -m powerbi.build_powerbi --no-export   # regenerate files only (CSVs already exported)

Output (all inside powerbi/):
    data/*.csv                 data exported from PostgreSQL (read-only user)
    CBI.pbip                   <- double-click this on Windows
    CBI.SemanticModel/         tables, relationships, DAX measures (TMDL text files)
    CBI.Report/                10 report pages (PBIR JSON files)
    dist/CBI-PowerBI.zip       everything above in one file, to copy to the Windows PC

The model and report are generated from model_spec.py and report_spec.py - edit those, not the generated files
(changes made in Power BI Desktop are fine too, but are overwritten if you run this script again).
"""
from __future__ import annotations

import argparse
import datetime as dt
import decimal
import hashlib
import json
import shutil
import uuid
import zipfile
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from pipeline.db import get_engine
from powerbi.model_spec import KINDS, RELATIONSHIPS, TABLE_BY_NAME, TABLES
from powerbi.report_spec import PAGES, F, V

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SM = ROOT / "CBI.SemanticModel"
RP = ROOT / "CBI.Report"
DEFAULT_DATA_FOLDER = r"C:\CBI\powerbi\data"
NS = uuid.UUID("6b1f3c2e-9a4d-4e57-8a51-0c9f2d7e4b11")

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
V_REPORT, V_PAGE, V_VISUAL = "3.0.0", "2.0.0", "2.2.0"
BASE_THEME = "CY25SU12"          # Microsoft base theme file, copied from microsoft/fabric-samples (MIT)


# =========================================================================== 1. export
def export_csvs() -> dict[str, int]:
    DATA.mkdir(exist_ok=True)
    counts = {}
    eng = get_engine(readonly=True)
    with eng.connect() as conn:
        for t in TABLES:
            df = pd.read_sql(text(t.sql), conn)
            expected = [c.name for c in t.columns]
            if list(df.columns) != expected:
                raise SystemExit(f"{t.name}: SQL columns {list(df.columns)} != spec {expected}")
            for col in t.columns:
                s = df[col.name]
                if col.kind == "bool":
                    df[col.name] = s.map({True: "true", False: "false"})
                elif col.kind == "date":
                    df[col.name] = pd.to_datetime(s).dt.strftime("%Y-%m-%d")
                elif col.kind in ("int", "count"):
                    df[col.name] = pd.to_numeric(s).astype("Int64")
                elif col.kind in ("num", "money", "pct"):
                    df[col.name] = pd.to_numeric(s.map(lambda v: float(v) if isinstance(v, decimal.Decimal) else v)).round(6)
            df.to_csv(DATA / t.csv, index=False, encoding="utf-8", lineterminator="\r\n")
            counts[t.name] = len(df)
            print(f"  {t.csv:<26} {len(df):>8,} rows")
    return counts


# =========================================================================== 2. semantic model (TMDL)
def q(name: str) -> str:
    """Quote a TMDL object name when needed."""
    import re
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NS, "|".join(parts)))


def m_query(t) -> str:
    """Power Query (M) that loads one CSV with explicit types and the en-US culture (decimal point)."""
    names = ", ".join(json.dumps(c.name) for c in t.columns)
    types = ", ".join("{%s, %s}" % (json.dumps(c.name), KINDS[c.kind][0]) for c in t.columns)
    return "\n".join([
        "let",
        f'    Source = Csv.Document(File.Contents(Text.TrimEnd(DataFolder, "\\") & "\\{t.csv}"), '
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Blanks = Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, {{{names}}}),',
        f'    Typed = Table.TransformColumnTypes(Blanks, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ])


def description(text_: str | None, indent: str) -> list[str]:
    return [f"{indent}/// {line}" for line in text_.splitlines()] if text_ else []


def table_tmdl(t) -> str:
    L = [*description(t.description, ""), f"table {q(t.name)}", f"\tlineageTag: {tag(t.name)}"]
    if t.is_date_table:
        L.append("\tdataCategory: Time")
    L.append("")
    for ms in t.measures:
        L += description(ms.description, "\t")
        if "\n" in ms.expr:
            L.append(f"\tmeasure {q(ms.name)} =")
            L += [f"\t\t\t{line}" for line in ms.expr.splitlines()]
        else:
            L.append(f"\tmeasure {q(ms.name)} = {ms.expr}")
        L += [f"\t\tformatString: {ms.fmt}", f"\t\tdisplayFolder: {ms.folder}",
              f"\t\tlineageTag: {tag(t.name, 'measure', ms.name)}", ""]
    for c in t.columns:
        _, dtype, fmt, summarize = KINDS[c.kind]
        fmt = c.fmt or fmt
        L += description(c.description, "\t")
        L += [f"\tcolumn {q(c.name)}", f"\t\tdataType: {dtype}"]
        if c.is_key:
            L.append("\t\tisKey")
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        if c.hidden:
            L.append("\t\tisHidden")
        L += [f"\t\tlineageTag: {tag(t.name, 'column', c.name)}",
              f"\t\tsummarizeBy: {c.summarize or summarize}",
              f"\t\tsourceColumn: {c.name}"]
        if c.sort_by:
            L.append(f"\t\tsortByColumn: {q(c.sort_by)}")
        L += ["", "\t\tannotation SummarizationSetBy = Automatic"]
        if c.kind == "date":
            L.append("\t\tannotation UnderlyingDateTimeDataType = Date")
        L.append("")
    L += [f"\tpartition {q(t.name)} = m", "\t\tmode: import", "\t\tsource ="]
    L += [f"\t\t\t\t{line}" for line in m_query(t).splitlines()]
    L += ["", "\tannotation PBI_ResultType = Table", "\tannotation PBI_NavigationStepName = Navigation", ""]
    return "\n".join(L)


def write_model() -> None:
    if SM.exists():
        shutil.rmtree(SM)
    (SM / "definition" / "tables").mkdir(parents=True)
    write_json(SM / "definition.pbism", {
        "$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}})
    (SM / "definition" / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1600\n\n", encoding="utf-8")
    query_order = json.dumps(["DataFolder", *[t.name for t in TABLES]], ensure_ascii=False)
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             f"annotation PBI_QueryOrder = {query_order}", "",
             "annotation __PBI_TimeIntelligenceEnabled = 0", "",
             *[f"ref table {q(t.name)}" for t in TABLES], ""]
    (SM / "definition" / "model.tmdl").write_text("\n".join(model), encoding="utf-8")
    expr = [
        "/// Folder that contains the CSV files (the 'data' folder next to CBI.pbip).",
        "/// Change it in Power BI Desktop: Home > Transform data > Edit parameters.",
        f'expression DataFolder = "{DEFAULT_DATA_FOLDER}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]',
        f"\tlineageTag: {tag('DataFolder')}", "", "\tannotation PBI_ResultType = Text", ""]
    (SM / "definition" / "expressions.tmdl").write_text("\n".join(expr), encoding="utf-8")
    rel = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rel += [f"relationship {tag('rel', ft, fc, tt, tc)}", f"\tfromColumn: {q(ft)}.{q(fc)}",
                f"\ttoColumn: {q(tt)}.{q(tc)}", ""]
    (SM / "definition" / "relationships.tmdl").write_text("\n".join(rel), encoding="utf-8")
    for t in TABLES:
        (SM / "definition" / "tables" / f"{t.name}.tmdl").write_text(table_tmdl(t), encoding="utf-8")


# =========================================================================== 3. report (PBIR)
def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def text_lit(s: str) -> dict:
    return lit("'" + s.replace("'", "''") + "'")


def field_expr(f: F) -> dict:
    src = {"Expression": {"SourceRef": {"Entity": f.table}}, "Property": f.name}
    if f.kind == "measure":
        return {"Measure": src}
    if f.kind == "column":
        return {"Column": src}
    return {"Aggregation": {"Expression": {"Column": src}, "Function": 0}}   # 0 = Sum


def query_ref(f: F) -> str:
    return f"Sum({f.table}.{f.name})" if f.kind == "sum" else f"{f.table}.{f.name}"


def visual_json(v: V, vid: str, z: int) -> dict:
    out = {"$schema": SCHEMA + f"item/report/definition/visualContainer/{V_VISUAL}/schema.json",
           "name": vid,
           "position": {"x": v.x, "y": v.y, "z": z, "height": v.h, "width": v.w, "tabOrder": z}}
    visual: dict = {"visualType": v.vtype}
    if v.vtype == "textbox":
        paragraphs = [{"textRuns": [{"value": txt, "textStyle": {"fontSize": f"{size}pt", **({"fontWeight": "bold"} if bold else {})}}]}
                      for txt, size, bold in v.text]
        visual["objects"] = {"general": [{"properties": {"paragraphs": paragraphs}}]}
        visual["drillFilterOtherVisuals"] = True
        out["visual"] = visual
        return out
    visual["query"] = {"queryState": {
        role: {"projections": [{"field": field_expr(f), "queryRef": query_ref(f),
                                "nativeQueryRef": f"Sum of {f.name}" if f.kind == "sum" else f.name}
                               for f in fields]}
        for role, fields in v.roles.items()}}
    if v.sort:
        f, direction = v.sort
        visual["query"]["sortDefinition"] = {"sort": [{"field": field_expr(f), "direction": direction}],
                                             "isDefaultSort": False}
    if v.vtype == "slicer":
        visual["objects"] = {"data": [{"properties": {"mode": text_lit("Dropdown")}}]}
    if v.title:
        visual["visualContainerObjects"] = {"title": [{"properties": {"show": lit("true"), "text": text_lit(v.title)}}]}
    visual["drillFilterOtherVisuals"] = True
    out["visual"] = visual
    return out


def write_report() -> None:
    if RP.exists():
        shutil.rmtree(RP)
    write_json(RP / "definition.pbir", {
        "$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../CBI.SemanticModel"}}})
    d = RP / "definition"
    write_json(d / "version.json", {"$schema": SCHEMA + "item/report/definition/versionMetadata/1.0.0/schema.json",
                                    "version": "2.0.0"})
    write_json(d / "report.json", {
        "$schema": SCHEMA + f"item/report/definition/report/{V_REPORT}/schema.json",
        "themeCollection": {"baseTheme": {"name": BASE_THEME, "type": "SharedResources",
                                          "reportVersionAtImport": {"visual": V_VISUAL, "report": V_REPORT, "page": V_PAGE}}},
        "objects": {"outspacePane": [{"properties": {"expanded": lit("false")}}]},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True}})
    theme_dst = RP / "StaticResources" / "SharedResources" / "BaseThemes" / f"{BASE_THEME}.json"
    theme_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "assets" / f"{BASE_THEME}.json", theme_dst)
    write_json(d / "pages" / "pages.json", {
        "$schema": SCHEMA + "item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.id for p in PAGES], "activePageName": PAGES[0].id})
    for p in PAGES:
        write_json(d / "pages" / p.id / "page.json", {
            "$schema": SCHEMA + f"item/report/definition/page/{V_PAGE}/schema.json",
            "name": p.id, "displayName": p.name, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for i, v in enumerate(p.visuals):
            vid = hashlib.sha1(f"{p.id}|{i}".encode()).hexdigest()[:20]
            write_json(d / "pages" / p.id / "visuals" / vid / "visual.json", visual_json(v, vid, i * 1000))


def write_pbip() -> None:
    write_json(ROOT / "CBI.pbip", {"$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json",
                                   "version": "1.0", "artifacts": [{"report": {"path": "CBI.Report"}}],
                                   "settings": {"enableAutoRecovery": True}})
    (ROOT / ".gitignore").write_text("# Power BI Desktop local files\n**/.pbi/localSettings.json\n**/.pbi/cache.abf\n",
                                     encoding="utf-8")


# =========================================================================== 4. zip for the Windows PC
def make_zip() -> Path:
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / "CBI-PowerBI.zip"
    include = [ROOT / "CBI.pbip", ROOT / "README.md", ROOT / "measures.md", SM, RP, DATA]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in include:
            files = [item] if item.is_file() else sorted(p for p in item.rglob("*") if p.is_file())
            for f in files:
                if f.exists():
                    z.write(f, Path("powerbi") / f.relative_to(ROOT))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-export", action="store_true", help="skip the CSV export (reuse powerbi/data)")
    args = ap.parse_args()
    if not args.no_export:
        print("1/5 Exporting CSVs from PostgreSQL ...")
        export_csvs()
    print("2/5 Writing semantic model (TMDL) ...")
    write_model()
    print("3/5 Writing report pages (PBIR) ...")
    write_report()
    write_pbip()
    print("4/5 Checking ...")
    from powerbi.check_powerbi import run_checks, write_measures_doc
    write_measures_doc()
    ok = run_checks()
    print("5/5 Zipping ...")
    z = make_zip()
    print(f"\n{'OK' if ok else 'CHECKS FAILED'} - {z.relative_to(ROOT.parent)} ({z.stat().st_size / 1e6:.1f} MB), "
          f"built {dt.datetime.now():%Y-%m-%d %H:%M}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
