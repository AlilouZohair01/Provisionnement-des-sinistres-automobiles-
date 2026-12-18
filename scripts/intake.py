from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import duckdb

ROOT = Path(__file__).resolve().parents[1]
URL = "https://www.casact.org/sites/default/files/2021-04/ppauto_pos.csv"
SHA256 = "d8d06ffbeaba7e6ce896a70417ef58fbc9840b71caffcbe488fb58fa59536ec9"
COLUMNS = ["GRCODE", "GRNAME", "AccidentYear", "DevelopmentYear", "DevelopmentLag",
           "IncurLoss_B", "CumPaidLoss_B", "BulkLoss_B", "EarnedPremDIR_B",
           "EarnedPremCeded_B", "EarnedPremNet_B", "Single", "PostedReserve97_B"]
PREMIUMS = ["EarnedPremDIR_B", "EarnedPremCeded_B", "EarnedPremNet_B"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def save_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/ppauto_pos.csv")
    parser.add_argument("--download", action="store_true", help="Download only if input is absent")
    args = parser.parse_args()
    started = time.perf_counter()
    if not args.input.exists() and args.download:
        with urlopen(URL, timeout=60) as response:
            payload = response.read()
        require(hashlib.sha256(payload).hexdigest() == SHA256, "Downloaded source fingerprint changed")
        args.input.parent.mkdir(parents=True, exist_ok=True)
        args.input.write_bytes(payload)
    require(args.input.exists(), "Input missing: use --download or supply --input")
    payload = args.input.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    require(digest == SHA256, "Source fingerprint differs from the reviewed intake; review before proceeding")

    with args.input.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == COLUMNS, "Unexpected source headers or ordering")
        rows = []
        for raw in reader:
            require(set(raw) == set(COLUMNS), "Malformed CSV row")
            require(all(raw[c] is not None and raw[c].strip() for c in COLUMNS), "Missing field")
            rows.append({c: raw[c] if c in ("GRCODE", "GRNAME") else int(raw[c]) for c in COLUMNS})
    require(len(rows) == 14600, "Unexpected source row count")
    keys = [(r["GRCODE"], r["AccidentYear"], r["DevelopmentLag"]) for r in rows]
    require(len(set(keys)) == len(keys), "Duplicate entity/accident-year/lag key")
    entities = defaultdict(list)
    for r in rows:
        require(r["DevelopmentYear"] == r["AccidentYear"] + r["DevelopmentLag"] - 1, "Calendar mismatch")
        require(r["Single"] in (0, 1), "Invalid Single indicator")
        entities[r["GRCODE"]].append(r)
    require(len(entities) == 146, "Unexpected entity count")
    grid = {(ay, lag) for ay in range(1988, 1998) for lag in range(1, 11)}
    for code, records in entities.items():
        require({(r["AccidentYear"], r["DevelopmentLag"]) for r in records} == grid, f"Incomplete grid: {code}")
        for field in ["GRNAME", "Single", "PostedReserve97_B"]:
            require(len({r[field] for r in records}) == 1, f"Inconsistent entity metadata: {code}/{field}")
        for ay in range(1988, 1998):
            for field in PREMIUMS:
                require(len({r[field] for r in records if r["AccidentYear"] == ay}) == 1,
                        f"Premium varies across lags: {code}/{ay}/{field}")

    # Payment diagnostics use the upper triangle only. No holdout payment summaries,
    # targets, eligibility decisions, parameter tuning, or model scores are produced.
    observed = sorted((r for r in rows if r["DevelopmentYear"] <= 1997),
                      key=lambda r: (int(r["GRCODE"]), r["AccidentYear"], r["DevelopmentLag"]))
    previous = {}
    issues = []
    increments = []
    annual = []
    for r in observed:
        key = (r["GRCODE"], r["AccidentYear"])
        increment = r["CumPaidLoss_B"] - previous.get(key, 0)
        previous[key] = r["CumPaidLoss_B"]
        increments.append(increment)
        flags = []
        if increment < 0:
            flags.append(("negative_increment", increment))
        if r["CumPaidLoss_B"] < 0:
            flags.append(("negative_cumulative_paid", r["CumPaidLoss_B"]))
        if r["DevelopmentLag"] == 1:
            annual.append(r)
            if r["EarnedPremNet_B"] <= 0:
                flags.append(("nonpositive_net_premium", r["EarnedPremNet_B"]))
            difference = r["EarnedPremDIR_B"] - r["EarnedPremCeded_B"] - r["EarnedPremNet_B"]
            if difference:
                flags.append(("premium_reconciliation_difference", difference))
        for issue, value in flags:
            issues.append({"GRCODE": r["GRCODE"], "AccidentYear": r["AccidentYear"],
                           "DevelopmentLag": r["DevelopmentLag"], "issue": issue, "value": value,
                           "action": "preserve_source_review_before_model_eligibility"})
    require(sum(increments) == sum(previous.values()), "Observed increment reconciliation failed")

    report_dir = ROOT / "reports/intake"
    report_dir.mkdir(parents=True, exist_ok=True)
    stage_dir = ROOT / "data/processed"
    stage_dir.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(stage_dir / "claims.duckdb")) as con:
        types = {c: "VARCHAR" if c in ("GRCODE", "GRNAME") else "BIGINT" for c in COLUMNS}
        relation = con.read_csv(str(args.input.resolve()), header=True, columns=types)
        relation.create_view("incoming_csv")
        con.execute("CREATE OR REPLACE TABLE raw_ppauto AS SELECT * FROM incoming_csv")
        con.execute("""CREATE OR REPLACE VIEW observed_1997 AS
            SELECT *, CumPaidLoss_B - COALESCE(LAG(CumPaidLoss_B) OVER
            (PARTITION BY GRCODE, AccidentYear ORDER BY DevelopmentLag), 0) AS IncrementalPaid_B
            FROM raw_ppauto WHERE DevelopmentYear <= 1997""")
        con.execute("""CREATE OR REPLACE VIEW posted_reserves_1997 AS
            SELECT DISTINCT GRCODE, GRNAME, Single, PostedReserve97_B FROM raw_ppauto""")
        require(con.execute("SELECT count(*) FROM raw_ppauto").fetchone()[0] == len(rows), "Staging row mismatch")
        # A full typed row comparison proves staging preserved the CSV, including holdout cells.
        # It does not expose holdout outcomes to model selection.
        staged = con.execute("SELECT * FROM raw_ppauto").fetchall()
        require(Counter(staged) == Counter(tuple(r[c] for c in COLUMNS) for r in rows), "Staging value mismatch")
        sql_increments = con.execute("""SELECT IncrementalPaid_B FROM observed_1997
            ORDER BY CAST(GRCODE AS INTEGER), AccidentYear, DevelopmentLag""").fetchall()
        require([r[0] for r in sql_increments] == increments, "SQL/Python increment mismatch")
        require(con.execute("SELECT count(*) FROM posted_reserves_1997").fetchone()[0] == len(entities), "Reserve duplication")

    entity_profile = []
    for code, records in entities.items():
        seen = [r for r in observed if r["GRCODE"] == code]
        entity_profile.append({"GRCODE": code, "GRNAME": records[0]["GRNAME"], "Single": records[0]["Single"],
            "source_rows": len(records), "observed_rows_1997": len(seen), "holdout_cells": len(records)-len(seen),
            "all_observed_paid_zero": all(r["CumPaidLoss_B"] == 0 for r in seen),
            "model_eligibility": "pending_fold_specific_rules", "excluded_at_intake": False})
    save_csv(report_dir / "entity_profile.csv", list(entity_profile[0]), entity_profile)
    save_csv(report_dir / "quality_flags_observed.csv", ["GRCODE", "AccidentYear", "DevelopmentLag", "issue", "value", "action"], issues)
    counts = Counter(i["issue"] for i in issues)
    profile = {
        "status": "structural_checks_passed_with_modeling_flags",
        "rows": len(rows), "columns": len(COLUMNS), "entities": len(entities),
        "single_entities": sum(v[0]["Single"] == 1 for v in entities.values()),
        "group_entities": sum(v[0]["Single"] == 0 for v in entities.values()),
        "accident_years": [1988, 1997], "calendar_years": [1988, 2006], "development_lags": [1, 10],
        "missing_cells": 0, "duplicate_keys": 0, "calendar_mismatches": 0,
        "complete_10_by_10_grids": len(entities), "observed_cells_1997": len(observed),
        "holdout_cells_before_model_eligibility": len(rows)-len(observed),
        "observed_negative_increments": counts["negative_increment"],
        "entities_with_observed_negative_increments": len({i["GRCODE"] for i in issues if i["issue"] == "negative_increment"}),
        "observed_negative_cumulative_paid": counts["negative_cumulative_paid"],
        "observed_zero_cumulative_paid": sum(r["CumPaidLoss_B"] == 0 for r in observed),
        "zero_net_premium_entity_accident_years": sum(r["EarnedPremNet_B"] == 0 for r in annual),
        "negative_net_premium_entity_accident_years": sum(r["EarnedPremNet_B"] < 0 for r in annual),
        "premium_identity_mismatches_entity_accident_years": counts["premium_reconciliation_difference"],
        "max_absolute_premium_identity_difference_source_units": max(abs(r["EarnedPremDIR_B"]-r["EarnedPremCeded_B"]-r["EarnedPremNet_B"]) for r in annual),
        "all_observed_paid_zero_entities": sum(r["all_observed_paid_zero"] for r in entity_profile),
        "excluded_entities_at_intake": 0,
        "checks": {"numeric_integer_parse": "pass", "entity_metadata_stable": "pass", "premiums_stable_across_lags": "pass",
                   "observed_increment_reconciliation": "pass", "csv_duckdb_all_values_equal": "pass",
                   "python_sql_observed_increments_equal": "pass", "posted_reserve_native_grain": "pass"},
        "holdout_policy": "Structural/type/staging checks only; no payment outcome summaries or model scoring. Eligibility pending.",
    }
    save_json(report_dir / "profile.json", profile)
    save_json(ROOT / "data/metadata/source_manifest.json", {
        "source_url": URL,
        "catalogue_url": "https://www.casact.org/publications-research/research/research-resources/loss-reserving-data-pulled-naic-schedule-p",
        "catalogue_release_label": "Earlier data sets - updated September 1, 2011",
        "retrieval_date": "2026-12-12", "review_date": "2026-12-12", "sha256": digest, "bytes": len(payload),
        "checksum_status": "Locally computed fingerprint; no independently published source checksum located",
        "attribution": "NAIC Schedule P data compiled by Glenn G. Meyers and Peng Shi; accessed from the Casualty Actuarial Society",
        "schema": types, "currency": "USD", "schedule_p_monetary_scale": 1000,
        "units_evidence": "NAIC Schedule P instructions specify thousands of dollars; original CSV is unlabelled. No rescaling applied. Posted reserve field unit/basis comparability requires separate confirmation before benchmarking.",
        "units_source": "https://content.naic.org/sites/default/files/national_meeting/13-minutes-castf.pdf",
        "documentation": "https://actuaries.org/app/uploads/2025/07/Meyers_Shi_Paper_Madrid2011.pdf",
        "reserve_dictionary": "https://casact.github.io/raw_package/reference/NAIC.html",
        "terms_url": "https://www.casact.org/terms-use",
        "redistribution": "Not established; raw CSV and staged database excluded from version control. Link to CAS for acquisition.",
    })
    save_json(report_dir / "run_manifest.json", {
        "completed_at_utc": datetime.now(timezone.utc).isoformat(), "python": sys.version,
        "platform": platform.platform(), "duckdb": duckdb.__version__,
        "source_sha256": digest, "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cutoff": "1997-12-31", "models_run": [], "elapsed_seconds": round(time.perf_counter()-started, 4),
    })
    print(json.dumps(profile, indent=2))


if __name__ == "__main__":
    main()
