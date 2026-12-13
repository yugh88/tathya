# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Price the infra/ deployment from the AWS Price List API (ap-south-1, on-demand) and write eval/aws_cost.json.

    python scripts/aws_cost.py            # needs AWS credentials (pricing:GetProducts only; read-only, no charge)
    python scripts/aws_cost.py --spend    # also reads month-to-date spend tagged Project=tathya from Cost Explorer

Quantities mirror infra/variables.tf. Log and S3 volumes are stated estimates; everything else is a list price
times hours in a month. Real spend is reported separately and never replaced by the estimate.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval" / "aws_cost.json"
HOURS = Decimal(730)
ROOT_GB = Decimal(20)          # infra/variables.tf root_volume_gb
LOG_GB = Decimal("0.1")        # estimate: four quiet services a month
S3_GB = Decimal("0.12")        # estimate: two bundles + short-lived outputs
IPOS_PER_YEAR = (10, 50, 366)  # 366 = FY26 volume used elsewhere in the repo
PIPELINE_MINUTES = Decimal(2)  # deliberately generous bound for one RHP on a t4g.small (11 s on a laptop)

QUERIES = {
    "ec2_t4g_small_hour": ("AmazonEC2", dict(instanceType="t4g.small", regionCode="ap-south-1", operatingSystem="Linux",
                                              tenancy="Shared", preInstalledSw="NA", capacitystatus="Used")),
    "ebs_gp3_gb_month": ("AmazonEC2", dict(regionCode="ap-south-1", volumeApiName="gp3", productFamily="Storage")),
    "public_ipv4_hour": ("AmazonVPC", dict(regionCode="ap-south-1", usagetype="APS3-PublicIPv4:InUseAddress")),
    "logs_ingest_gb": ("AmazonCloudWatch", dict(regionCode="ap-south-1", usagetype="APS3-DataProcessing-Bytes")),
    "logs_storage_gb_month": ("AmazonCloudWatch", dict(regionCode="ap-south-1", usagetype="APS3-TimedStorage-ByteHrs")),
    "s3_standard_gb_month": ("AmazonS3", dict(regionCode="ap-south-1", volumeType="Standard", productFamily="Storage")),
}


def _aws(*args: str) -> dict:
    out = subprocess.run(["aws", *args, "--output", "json"], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def price(service: str, filters: dict) -> tuple[Decimal, str, str]:
    """The single on-demand unit price for the filter (for tiered prices, the first tier), its description and date."""
    flt = [f"Type=TERM_MATCH,Field={k},Value={v}" for k, v in filters.items()]
    rows = []
    for s in _aws("pricing", "get-products", "--region", "us-east-1", "--service-code", service,
                  "--max-results", "100", "--filters", *flt)["PriceList"]:
        d = json.loads(s)
        for t in d["terms"].get("OnDemand", {}).values():
            for pd in t["priceDimensions"].values():
                usd = Decimal(pd["pricePerUnit"].get("USD", "0"))
                if usd > 0 and "multi-az" not in pd["description"].lower():
                    rows.append((pd.get("beginRange", "0"), usd, pd["description"], d["publicationDate"][:10]))
    if not rows:
        raise SystemExit(f"no price for {service} {filters}")
    first = [r for r in rows if r[0] == "0"] or rows  # first tier (tiered S3 / logs)
    _, usd, desc, date = max(first, key=lambda r: r[1])
    return usd, desc, date


def money(x: Decimal, q: str = "0.01") -> str:
    return str(x.quantize(Decimal(q), rounding=ROUND_HALF_UP))


def spend() -> dict:
    today = dt.date.today()
    start = today.replace(day=1).isoformat()
    end = (today + dt.timedelta(days=1)).isoformat()
    r = _aws("ce", "get-cost-and-usage", "--time-period", f"Start={start},End={end}", "--granularity", "MONTHLY",
             "--metrics", "UnblendedCost", "--filter", json.dumps({"Tags": {"Key": "Project", "Values": ["tathya"]}}))
    amt = sum(Decimal(p["Total"]["UnblendedCost"]["Amount"]) for p in r["ResultsByTime"])
    return {"from": start, "to": today.isoformat(), "usd": money(amt), "source": "Cost Explorer, tag Project=tathya"}


def main() -> None:
    p = {k: price(*v) for k, v in QUERIES.items()}
    u = {k: v[0] for k, v in p.items()}
    lines = {
        "ec2": u["ec2_t4g_small_hour"] * HOURS,
        "ebs": u["ebs_gp3_gb_month"] * ROOT_GB,
        "ipv4": u["public_ipv4_hour"] * HOURS,
        "logs": u["logs_ingest_gb"] * LOG_GB + u["logs_storage_gb_month"] * LOG_GB,
        "s3": u["s3_standard_gb_month"] * S3_GB,
    }
    month = sum(lines.values())
    hour = month / HOURS
    year = month * 12
    out = {
        "region": "ap-south-1",
        "price_list_date": max(v[2] for v in p.values()),
        "fetched": dt.date.today().isoformat(),
        "unit_prices_usd": {k: {"usd": str(v[0]), "description": v[1]} for k, v in p.items()},
        "quantities": {"hours_per_month": str(HOURS), "root_gb": str(ROOT_GB), "log_gb_month_ESTIMATE": str(LOG_GB),
                       "s3_gb_ESTIMATE": str(S3_GB)},
        "monthly_usd": {k: money(v, "0.001") for k, v in lines.items()} | {"total": money(month)},
        "daily_usd": money(month / Decimal(30.4167)),
        "hourly_usd": money(hour, "0.001"),
        "annual_usd": money(year),
        "marginal_per_ipo_usd": money(hour * PIPELINE_MINUTES / 60, "0.0001"),
        "marginal_assumption": f"{PIPELINE_MINUTES} min of instance time per RHP (upper bound; 11 s measured on a laptop)",
        "fixed_per_ipo_usd": {str(n): money(year / n) for n in IPOS_PER_YEAR},
        "model_tokens_per_ipo": "0 on the hosted demo (TATHYA_LLM_PROVIDER=none)",
        "real_spend": spend() if "--spend" in sys.argv else
        {"usd": None, "note": "not deployed yet; run with --spend after make aws-up (tag Project=tathya activated)"},
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("price_list_date", "monthly_usd", "hourly_usd", "annual_usd",
                                          "marginal_per_ipo_usd", "fixed_per_ipo_usd", "real_spend")}, indent=1))


if __name__ == "__main__":
    main()
