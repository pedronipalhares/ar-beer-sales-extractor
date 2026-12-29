# Argentina · Beer sales

Consumer demand · Python data pipeline for equity research

**Research use** — Compare reported sales with seasonal demand and inflation. Check whether the source measures physical volumes, nominal sales or an index.

**Sources** — `apis.datos.gob.ar`, `infra.datos.gob.ar`

## Run locally

Use Python 3.11 from the repository root.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
```

No API key is configured for this source.

```sh
python run.py --check
python run.py
```

The first command prints the download plan without making requests. The second runs `ar_beer_sales.py`. It checks for populated files and reports how many were written. A first run may need to backfill historical data.

## Output

Tables go to `datasets/` and maps to `assets/`. The list below includes selected columns where available. Some files depend on source coverage.

- `AR_BEER_DOMESTIC_SALES.csv` — date, volume_thousand_hl
- `AR_BEER_DOMESTIC_SALES_ANNUAL.csv` — date, volume_thousand_hl
- `AR_IPI_BEVERAGES.csv` — date, ipi_beverages_index, ipi_food_beverages_index

## Reproducibility

Review the [source code](extractors/ar_beer_sales.py) for transformations and the [download plan](source.json) for required files. Preserve a dated local copy when comparing vintages. Source revisions can change prior periods. Generated files, caches and credentials are excluded from Git. Check the provider’s terms before redistributing data.

[Explore the research data portfolio](https://github.com/pedronipalhares/equity-research-data)
