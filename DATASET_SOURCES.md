# AgriConnect AI — Dataset Sources & Provenance Guide

## Supported Ingestion Sources (Admin-Only `/app/admin/datasets-testlab`)
1. **Manual File Upload**: `.csv`, `.xlsx`, `.json`, and `.zip` (extracting CSVs).
2. **Kaggle Datasets**: Import by slug (`owner/dataset-name`) via the Kaggle REST API. Requires `KAGGLE_USERNAME` and `KAGGLE_KEY` in `.env` (never committed or exposed to the frontend). If keys are missing, the UI displays a clear message and offers manual upload.
3. **Public CSV / JSON URLs**: Domain-allowlisted via `DATASET_URL_ALLOWLIST` in `.env`.
4. **data.gov.in API**: Resource ID import using `DATA_GOV_IN_API_KEY` in `.env`.
5. **Agmarknet Demo Fixtures**: `backend/tests/fixtures/sample_agmarknet.csv` and `bad_agmarknet.csv`.

## Validation, Quarantine & Rollback Rules
- **Normalization**: Dates (`YYYY-MM-DD`, `DD/MM/YYYY`, etc.), crop aliases (`Tomatoes -> Tomato`, `Paddy(Dhan)(Common) -> Paddy`), and units (`quintal -> kg` by `/ 100`, `ton -> kg` by `/ 1000`).
- **Validation**: `min_price > 0`, `modal_price > 0`, `max_price > 0`, `min_price <= modal_price <= max_price`, no future dates, outlier detection (`> 5x` crop median or `> ₹5000/kg`), and `(crop, market, date)` deduplication.
- **Quarantine**: Rejected rows are stored in `dataset_quarantine_rows` with human-readable reasons and downloadable as CSV.
- **Approval & Rollback**: Only Admin approval upserts valid rows into `market_prices` (`dataset_source_id` FK). Charts display `Source: <dataset name> (<licence>)`. Any dataset can be rolled back cleanly per `dataset_id`.
- **Licence Reminder**: Always verify each dataset's licence before approving into production data.
