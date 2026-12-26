"""Local .dta companion for stata-mcp. Run as a separate stdio server.
Python 3.12, pandas>=2.2,<3 and mcp>=1.18,<2. Set WENYI_DTA_DIR to
a trusted directory containing the three tables below. No Stata license
or Stata session required. Only use trusted local input files.
"""
import os
from pathlib import Path
import pandas as pd
from mcp.server.fastmcp import FastMCP
from utils import normalize_path_for_platform

app = FastMCP("wenyi-dta")


def table(name, fields):
    root = Path(normalize_path_for_platform(os.environ["WENYI_DTA_DIR"])).resolve(strict=True)
    path = (root / (name + ".dta")).resolve(strict=True)
    if path.parent != root or path.stat().st_size > 32 * 1024**2:
        raise ValueError("Invalid dataset path or size")
    df = pd.read_stata(path, columns=fields.split(), convert_categoricals=False)
    if df.source.isna().any() or df.source.duplicated().any() or (df.source == "").any():
        raise ValueError("Expected unique source IDs")
    return df


@app.tool()
def dta_companies(sector: str, city: str | None = None) -> dict:
    """Filter companies by sector and optionally city."""
    df = table("companies", "source company city sector excerpt")
    df = df[df.sector == sector]
    if city is not None:
        df = df[df.city == city]
    return {"total": len(df), "rows": df.head(100).fillna("").to_dict("records")}


@app.tool()
def dta_compare(products: list[str], field: str | None = None) -> dict:
    """Compare selected products, returning long-format rows with evidence IDs."""
    if not 1 <= len(products) <= 30:
        raise ValueError("Choose 1 to 30 products")
    df = table("policies", "source product field value")
    df = df[df["product"].isin(products)]
    if field is not None:
        df = df[df.field == field]
    if df.duplicated(["product", "field"]).any():
        raise ValueError("Ambiguous product and field")
    return {"total": len(df), "rows": df.head(100).fillna("").to_dict("records")}


@app.tool()
def dta_revenue(report: str) -> dict:
    """Compute absolute and percentage revenue changes for comparable periods."""
    df = table("reports", "source previous current")
    rows = df[df.source == report]
    if len(rows) != 1 or rows.isna().any().any():
        raise ValueError("Unknown report or missing revenue")
    a, b = float(rows.previous.iloc[0]), float(rows.current.iloc[0])
    return dict(source=report, previous=a, current=b, delta=b-a,
                change_pct=round((b-a)*100/a, 6) if a else None)


if __name__ == "__main__":
    app.run(transport="stdio")
