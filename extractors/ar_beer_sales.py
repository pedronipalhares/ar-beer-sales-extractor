"""
Argentina Beer Volume Extractor

There is no current official monthly beer-volume series for Argentina. INDEC
stopped publishing beer in physical units: its IPI manufacturero (2016+) folds
beer into one subclass, "Gaseosas, aguas, sodas, cervezas, jugos para diluir,
sidras y bebidas espirituosas". The brewers' chambers (CICA, Cerveceros
Argentinos) do not publish an open series. This extractor therefore delivers
the official beer volume history plus the official beverage proxy that
continues it.

Sources (Ministerio de Economia / Subsecretaria de Programacion Macroeconomica,
Series de Tiempo API, https://apis.datos.gob.ar/series):
1. Dataset 38 "Ventas al mercado interno de produccion nacional" (built on
   INDEC and the brewers' chamber), field "cerveza", thousand hectolitres.
   Domestic-market sales of domestically produced beer: imports and exports
   excluded. Discontinued.
     38.3_C_1994_M_7  monthly, 1994-01 .. 2016-03
     38.1_C_1994_A_7  annual,  1980 .. 2015
2. INDEC IPI manufacturero, dataset 453, subclass "Gaseosas, aguas, sodas,
   cervezas, jugos para diluir, sidras y bebidas espirituosas" and division
   "Alimentos y bebidas", index 2004=100, monthly 2016-01 onward (current).
   Read from the dataset's CSV distribution, which is complete; the series API
   copy of this field had gaps when this extractor was written.

Outputs (datasets):
- AR_BEER_DOMESTIC_SALES.csv         date (month start), volume_thousand_hl
- AR_BEER_DOMESTIC_SALES_ANNUAL.csv  date (calendar year end, YYYY-12-31), volume_thousand_hl
- AR_IPI_BEVERAGES.csv               date (month start), ipi_beverages_index,
                                     ipi_food_beverages_index (2004=100)
"""
import io
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from import_utils import save_dataset

# Repo root on sys.path for offline_io (used only by run()).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

SERIES_API = "https://apis.datos.gob.ar/series/api/series/"
BEER_MONTHLY_ID = "38.3_C_1994_M_7"
BEER_ANNUAL_ID = "38.1_C_1994_A_7"
IPI_CSV = ("https://infra.datos.gob.ar/catalog/sspm/dataset/453/distribution/453.2/"
           "download/ipi-manufacturero-sectores.csv")
IPI_COLUMNS = {
    "gaseosas_aguas_sodas_cervezas_jugos_sidras_espirituosas": "ipi_beverages_index",
    "alimentos_bebidas": "ipi_food_beverages_index",
}


class ArgentinaBeerExtractor:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "Mozilla/5.0 (data-extractors)"

    def _series(self, series_id: str) -> pd.DataFrame:
        r = self.session.get(SERIES_API, params={"ids": series_id, "limit": 5000, "format": "json"},
                             timeout=(30, 120))
        r.raise_for_status()
        rows = r.json()["data"]
        df = pd.DataFrame(rows, columns=["date", "volume_thousand_hl"])
        df["date"] = pd.to_datetime(df["date"])
        df["volume_thousand_hl"] = pd.to_numeric(df["volume_thousand_hl"], errors="coerce")
        # the API pads discontinued series with blanks (and the odd 0.0); neither is an observation
        df = df[df["volume_thousand_hl"] > 0].sort_values("date").reset_index(drop=True)
        return df

    def fetch_beer_monthly(self) -> pd.DataFrame:
        logger.info("Fetching %s (monthly beer domestic sales)", BEER_MONTHLY_ID)
        return self._series(BEER_MONTHLY_ID)

    def fetch_beer_annual(self) -> pd.DataFrame:
        logger.info("Fetching %s (annual beer domestic sales)", BEER_ANNUAL_ID)
        df = self._series(BEER_ANNUAL_ID)
        df["date"] = df["date"].dt.year.astype(str) + "-12-31"
        df["date"] = pd.to_datetime(df["date"])
        return df

    def fetch_ipi_beverages(self) -> pd.DataFrame:
        logger.info("Fetching INDEC IPI manufacturero subclasses CSV")
        r = self.session.get(IPI_CSV, timeout=(30, 120))
        r.raise_for_status()
        raw = pd.read_csv(io.StringIO(r.content.decode("utf-8")))
        missing = set(IPI_COLUMNS) - set(raw.columns)
        if missing:
            raise ValueError(f"IPI CSV is missing columns {missing}")
        df = raw[["indice_tiempo", *IPI_COLUMNS]].rename(columns={"indice_tiempo": "date", **IPI_COLUMNS})
        df["date"] = pd.to_datetime(df["date"])
        for c in IPI_COLUMNS.values():
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return df.dropna(subset=list(IPI_COLUMNS.values()), how="all").sort_values("date").reset_index(drop=True)

    def extract(self) -> dict[str, pd.DataFrame]:
        out = {
            "AR_BEER_DOMESTIC_SALES": self.fetch_beer_monthly(),
            "AR_BEER_DOMESTIC_SALES_ANNUAL": self.fetch_beer_annual(),
            "AR_IPI_BEVERAGES": self.fetch_ipi_beverages(),
        }
        for name, df in out.items():
            df = df.copy()
            df["date"] = df["date"].dt.strftime("%Y-%m-%d")
            path = save_dataset(df, f"{name}.csv", index=False)
            logger.info("Saved %s rows to %s (%s .. %s)", len(df), path, df["date"].min(), df["date"].max())
        return out


def run():
    """Pipeline entry: save CSVs and pass the series to the offline_io hook."""
    from offline_io import track_run, record_series  # noqa: E402

    with track_run("ar_beer_sales") as stats:
        frames = ArgentinaBeerExtractor().extract()
        for series_id, df in frames.items():
            value_cols = [c for c in df.columns if c != "date"]
            long = df.melt(id_vars="date", value_vars=value_cols, var_name="measure", value_name="value")
            long = long.dropna(subset=["value"])
            long["date"] = pd.to_datetime(long["date"]).dt.date
            long["dims"] = long["measure"].map(lambda m: {"measure": m}) if len(value_cols) > 1 else [{}] * len(long)
            result = record_series(long[["date", "value", "dims"]], series_id=series_id, run_id=stats["run_id"])
            stats["rows_written"] += result.rows_written
            stats["rows_added"] += result.rows_added
            stats["rows_revised"] += result.rows_revised
        return frames


if __name__ == "__main__":
    # --csv-only: fetch and save the CSVs only, skip the offline_io hook
    if "--csv-only" in sys.argv:
        ArgentinaBeerExtractor().extract()
    else:
        run()
