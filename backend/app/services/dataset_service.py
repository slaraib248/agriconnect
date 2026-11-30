"""Dataset ingestion, profiling, column mapping, normalization, validation, quarantine, approval & rollback."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import statistics
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.dataset_voice import DatasetQuarantineRow, DatasetSource, DatasetStagingRow
from app.models.market import MarketPrice
from app.services.ws_manager import ws_manager

settings = get_settings()

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures"

CANONICAL_FIELDS = [
    "crop_name",
    "market_name",
    "district",
    "state",
    "min_price",
    "modal_price",
    "max_price",
    "unit",
    "recorded_date",
]

COLUMN_SYNONYMS: Dict[str, List[str]] = {
    "crop_name": ["commodity", "crop", "crop_name", "item", "produce"],
    "market_name": ["market", "market_name", "mandi", "apmc"],
    "district": ["district", "dist"],
    "state": ["state", "region"],
    "min_price": ["min_price", "min", "minimum_price", "min_x0020_price", "min price (rs./quintal)"],
    "modal_price": ["modal_price", "modal", "price", "modal_x0020_price", "modal price (rs./quintal)"],
    "max_price": ["max_price", "max", "maximum_price", "max_x0020_price", "max price (rs./quintal)"],
    "unit": ["unit", "price_unit", "uom"],
    "recorded_date": ["arrival_date", "recorded_date", "date", "price_date", "reported_date"],
}

CROP_NORMALIZATION: Dict[str, str] = {
    "tomato": "Tomato",
    "tomatoes": "Tomato",
    "onion": "Onion",
    "onions": "Onion",
    "potato": "Potato",
    "potatoes": "Potato",
    "paddy": "Paddy",
    "paddy(dhan)(common)": "Paddy",
    "rice": "Paddy",
    "maize": "Maize",
    "corn": "Maize",
    "arecanut": "Arecanut",
    "areca nut": "Arecanut",
    "bhindi": "Okra",
    "ladies finger": "Okra",
    "okra": "Okra",
    "wheat": "Wheat",
    "ragi": "Ragi",
    "cotton": "Cotton",
    "soybean": "Soybean",
    "soya bean": "Soybean",
    "banana": "Banana",
    "chilli": "Chilli",
    "green chilli": "Chilli",
}

DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%d %b %Y",
    "%d-%b-%Y",
]


def _compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_date(val: Any) -> Optional[date]:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _normalize_crop(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    key = s.lower()
    if key in CROP_NORMALIZATION:
        return CROP_NORMALIZATION[key]
    return s.title()


def _parse_xlsx_bytes(data: bytes) -> List[Dict[str, Any]]:
    """Parse XLSX bytes using openpyxl if available, else minimal zipfile XML fallback."""
    try:
        import openpyxl  # type: ignore

        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        headers = [str(h or f"col_{i}").strip() for i, h in enumerate(next(rows_iter, []))]
        out: List[Dict[str, Any]] = []
        for row in rows_iter:
            if any(v is not None and str(v).strip() != "" for v in row):
                out.append({headers[i]: (row[i] if i < len(row) else None) for i in range(len(headers))})
        return out
    except ImportError:
        # Lightweight pure-stdlib XLSX fallback (sharedStrings + sheet1.xml)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            shared: List[str] = []
            if "xl/sharedStrings.xml" in zf.namelist():
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root:
                    shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("t")))
            sheet_name = next((n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")), None)
            if not sheet_name:
                return []
            sheet_root = ET.fromstring(zf.read(sheet_name))
            grid: List[List[str]] = []
            for row_el in sheet_root.iter():
                if row_el.tag.endswith("}row") or row_el.tag == "row":
                    row_vals: List[str] = []
                    for c_el in row_el:
                        if c_el.tag.endswith("}c") or c_el.tag == "c":
                            t_attr = c_el.attrib.get("t", "")
                            v_el = next((ch for ch in c_el if ch.tag.endswith("}v") or ch.tag == "v"), None)
                            raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                            if t_attr == "s" and raw_v.isdigit() and int(raw_v) < len(shared):
                                row_vals.append(shared[int(raw_v)])
                            else:
                                row_vals.append(raw_v)
                    if any(x != "" for x in row_vals):
                        grid.append(row_vals)
            if not grid:
                return []
            headers = [str(h).strip() for h in grid[0]]
            return [{headers[i]: (r[i] if i < len(r) else "") for i in range(len(headers))} for r in grid[1:]]


def parse_dataset_bytes(filename: str, data: bytes) -> List[Dict[str, Any]]:
    """Parse CSV, JSON, XLSX, or ZIP (containing CSVs) into row dicts."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]
    if lower.endswith(".json"):
        parsed = json.loads(data.decode("utf-8-sig", errors="replace"))
        if isinstance(parsed, dict):
            for key in ("records", "data", "rows", "items"):
                if isinstance(parsed.get(key), list):
                    parsed = parsed[key]
                    break
        if not isinstance(parsed, list):
            raise ValueError("JSON dataset must be a list of objects or contain a 'records'/'data' array.")
        return [dict(r) for r in parsed if isinstance(r, dict)]
    if lower.endswith(".xlsx"):
        return _parse_xlsx_bytes(data)
    if lower.endswith(".zip"):
        rows: List[Dict[str, Any]] = []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for member in zf.namelist():
                if member.lower().endswith(".csv") and not member.startswith("__MACOSX"):
                    rows.extend(parse_dataset_bytes(member, zf.read(member)))
        if not rows:
            raise ValueError("ZIP archive contained no CSV files.")
        return rows
    raise ValueError(f"Unsupported dataset format for '{filename}'. Use CSV, XLSX, JSON, or ZIP.")


def infer_column_mapping(headers: List[str]) -> Dict[str, Optional[str]]:
    """Auto-infer canonical AgriConnect column mapping from dataset headers."""
    lower_map = {h.strip().lower(): h for h in headers}
    mapping: Dict[str, Optional[str]] = {}
    for canonical in CANONICAL_FIELDS:
        matched: Optional[str] = None
        for syn in COLUMN_SYNONYMS.get(canonical, [canonical]):
            if syn in lower_map:
                matched = lower_map[syn]
                break
        if not matched:
            for lh, orig in lower_map.items():
                if any(syn in lh for syn in COLUMN_SYNONYMS.get(canonical, [])):
                    matched = orig
                    break
        mapping[canonical] = matched
    return mapping


def build_profile(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute column-level null counts, unique counts, and sample values."""
    if not rows:
        return {"row_count": 0, "headers": [], "columns": {}}
    headers = list(rows[0].keys())
    columns: Dict[str, Any] = {}
    for h in headers:
        vals = [r.get(h) for r in rows]
        non_null = [str(v).strip() for v in vals if v is not None and str(v).strip() != ""]
        columns[h] = {
            "non_null": len(non_null),
            "nulls": len(vals) - len(non_null),
            "unique": len(set(non_null)),
            "samples": non_null[:3],
        }
    return {"row_count": len(rows), "headers": headers, "columns": columns}


async def _emit_progress(dataset_id: int, stage: str, progress: int, message: str) -> None:
    await ws_manager.broadcast_dataset(
        dataset_id,
        {"event": "dataset_progress", "dataset_id": dataset_id, "stage": stage, "progress": progress, "message": message},
    )


def ingest_and_stage_rows(
    db: Session,
    *,
    name: str,
    source_type: str,
    raw_bytes: bytes,
    filename: str,
    url: Optional[str] = None,
    licence: str = "Open Government / Demo",
    uploaded_by_id: Optional[int] = None,
) -> DatasetSource:
    """Parse raw bytes, create DatasetSource, stage rows, auto-map & validate."""
    rows = parse_dataset_bytes(filename, raw_bytes)
    if not rows:
        raise ValueError("Dataset contains 0 data rows.")

    sha = _compute_sha256(raw_bytes)
    profile = build_profile(rows)
    mapping = infer_column_mapping(profile["headers"])

    ds = DatasetSource(
        name=name.strip() or filename,
        source_type=source_type,
        url=url,
        licence=licence,
        sha256=sha,
        rows_total=len(rows),
        rows_valid=0,
        rows_quarantined=0,
        quality_score=0.0,
        status="staged",
        column_mapping_json=mapping,
        profile_json=profile,
        uploaded_by_id=uploaded_by_id,
    )
    db.add(ds)
    db.flush()

    for idx, row in enumerate(rows, start=1):
        db.add(
            DatasetStagingRow(
                dataset_id=ds.id,
                row_index=idx,
                raw_json=row,
                normalized_json={},
                is_valid=False,
            )
        )
    db.commit()
    db.refresh(ds)

    # Immediately run initial normalization & validation using inferred mapping
    return apply_mapping_and_validate(db, ds.id, mapping)


def apply_mapping_and_validate(
    db: Session,
    dataset_id: int,
    column_mapping: Dict[str, Optional[str]],
) -> DatasetSource:
    """Normalize units/dates/crops and validate all staged rows; send bad rows to quarantine."""
    ds = db.get(DatasetSource, dataset_id)
    if not ds:
        raise ValueError("Dataset not found.")

    ds.column_mapping_json = column_mapping
    # Clear previous quarantine rows for re-validation
    db.execute(delete(DatasetQuarantineRow).where(DatasetQuarantineRow.dataset_id == dataset_id))

    staging_rows = (
        db.execute(
            select(DatasetStagingRow)
            .where(DatasetStagingRow.dataset_id == dataset_id)
            .order_by(DatasetStagingRow.row_index.asc())
        )
        .scalars()
        .all()
    )

    today = datetime.now(timezone.utc).date()
    seen_keys: set[Tuple[str, str, str]] = set()
    preliminary_valid: List[Tuple[DatasetStagingRow, Dict[str, Any]]] = []
    quarantine_count = 0

    def _get(raw: Dict[str, Any], key: str) -> Any:
        col = column_mapping.get(key)
        return raw.get(col) if col else raw.get(key)

    for st in staging_rows:
        raw = st.raw_json or {}
        crop = _normalize_crop(_get(raw, "crop_name"))
        market = str(_get(raw, "market_name") or "").strip().title()
        district = str(_get(raw, "district") or market or "Unknown").strip().title()
        state = str(_get(raw, "state") or "Karnataka").strip().title()
        raw_unit = str(_get(raw, "unit") or "kg").strip().lower()
        rec_date = _parse_date(_get(raw, "recorded_date"))

        modal_p = _parse_float(_get(raw, "modal_price"))
        min_p = _parse_float(_get(raw, "min_price"))
        max_p = _parse_float(_get(raw, "max_price"))
        if min_p is None and modal_p is not None:
            min_p = modal_p
        if max_p is None and modal_p is not None:
            max_p = modal_p

        reason: Optional[str] = None
        if not crop or not market:
            reason = "Missing required crop_name or market_name"
        elif rec_date is None:
            reason = "Invalid or missing recorded_date"
        elif rec_date > today:
            reason = f"Future date not allowed ({rec_date.isoformat()})"
        elif modal_p is None or min_p is None or max_p is None:
            reason = "Missing numeric price values"
        elif min_p <= 0 or modal_p <= 0 or max_p <= 0:
            reason = f"Prices must be > 0 (got min={min_p}, modal={modal_p}, max={max_p})"
        elif not (min_p <= modal_p <= max_p):
            reason = f"Price ordering violated: min ({min_p}) <= modal ({modal_p}) <= max ({max_p})"

        if reason:
            st.is_valid = False
            st.normalized_json = {}
            quarantine_count += 1
            db.add(DatasetQuarantineRow(dataset_id=dataset_id, row_index=st.row_index, raw_json=raw, reason=reason))
            continue

        # Unit normalization (quintal -> kg, ton -> kg)
        divisor = 1.0
        if "quintal" in raw_unit or "qtl" in raw_unit:
            divisor = 100.0
        elif "ton" in raw_unit or raw_unit == "mt":
            divisor = 1000.0
        # Also detect implicit quintal if column header mentions Quintal
        modal_col_name = str(column_mapping.get("modal_price") or "").lower()
        if divisor == 1.0 and "quintal" in modal_col_name:
            divisor = 100.0

        norm_min = round(min_p / divisor, 2)
        norm_modal = round(modal_p / divisor, 2)
        norm_max = round(max_p / divisor, 2)

        dedup_key = (crop.lower(), market.lower(), rec_date.isoformat())
        if dedup_key in seen_keys:
            st.is_valid = False
            st.normalized_json = {}
            quarantine_count += 1
            db.add(
                DatasetQuarantineRow(
                    dataset_id=dataset_id,
                    row_index=st.row_index,
                    raw_json=raw,
                    reason=f"Duplicate entry for {crop} @ {market} on {rec_date.isoformat()}",
                )
            )
            continue
        seen_keys.add(dedup_key)

        norm = {
            "crop_name": crop,
            "market_name": market,
            "district": district,
            "state": state,
            "min_price": norm_min,
            "modal_price": norm_modal,
            "max_price": norm_max,
            "unit": "kg",
            "recorded_date": rec_date.isoformat(),
        }
        preliminary_valid.append((st, norm))

    # Outlier detection (> 5x crop median or > 5000 INR/kg)
    by_crop: Dict[str, List[float]] = {}
    for _, norm in preliminary_valid:
        by_crop.setdefault(norm["crop_name"], []).append(norm["modal_price"])
    crop_medians = {c: statistics.median(vals) for c, vals in by_crop.items() if vals}

    valid_count = 0
    for st, norm in preliminary_valid:
        med = crop_medians.get(norm["crop_name"], norm["modal_price"])
        if norm["modal_price"] > 5000 or (med > 0 and len(by_crop[norm["crop_name"]]) >= 3 and norm["modal_price"] > med * 5.0):
            st.is_valid = False
            st.normalized_json = {}
            quarantine_count += 1
            db.add(
                DatasetQuarantineRow(
                    dataset_id=dataset_id,
                    row_index=st.row_index,
                    raw_json=st.raw_json,
                    reason=f"Outlier modal price ₹{norm['modal_price']}/kg vs crop median ₹{med:.2f}/kg",
                )
            )
        else:
            st.is_valid = True
            st.normalized_json = norm
            valid_count += 1

    total = len(staging_rows)
    ds.rows_total = total
    ds.rows_valid = valid_count
    ds.rows_quarantined = quarantine_count
    ds.quality_score = round((valid_count / total) * 100.0, 1) if total > 0 else 0.0
    ds.status = "validated" if valid_count > 0 else "quarantined_only"
    db.commit()
    db.refresh(ds)
    return ds


def approve_dataset(db: Session, dataset_id: int) -> Dict[str, Any]:
    """Upsert valid staged rows into market_prices and mark dataset approved."""
    ds = db.get(DatasetSource, dataset_id)
    if not ds:
        raise ValueError("Dataset not found.")
    valid_rows = (
        db.execute(
            select(DatasetStagingRow)
            .where(DatasetStagingRow.dataset_id == dataset_id, DatasetStagingRow.is_valid == True)  # noqa: E712
        )
        .scalars()
        .all()
    )
    if not valid_rows:
        raise ValueError("No valid rows available to approve.")

    # Remove any prior rows for this dataset id (idempotent re-approve)
    db.execute(delete(MarketPrice).where(MarketPrice.dataset_source_id == dataset_id))

    is_sim = ds.source_type == "seed"
    inserted = 0
    for st in valid_rows:
        n = st.normalized_json
        rec_date = date.fromisoformat(n["recorded_date"])
        db.add(
            MarketPrice(
                crop_name=n["crop_name"],
                market_name=n["market_name"],
                district=n["district"],
                state=n["state"],
                min_price=float(n["min_price"]),
                modal_price=float(n["modal_price"]),
                max_price=float(n["max_price"]),
                unit=n.get("unit", "kg"),
                recorded_date=rec_date,
                source_label=f"Source: {ds.name}",
                is_simulated=is_sim,
                dataset_source_id=ds.id,
            )
        )
        inserted += 1

    ds.status = "approved"
    ds.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ds)
    return {"dataset_id": ds.id, "status": ds.status, "inserted_rows": inserted, "source_label": f"Source: {ds.name}"}


def rollback_dataset(db: Session, dataset_id: int) -> Dict[str, Any]:
    """Rollback all market_prices rows inserted from a specific dataset."""
    ds = db.get(DatasetSource, dataset_id)
    if not ds:
        raise ValueError("Dataset not found.")
    res = db.execute(delete(MarketPrice).where(MarketPrice.dataset_source_id == dataset_id))
    removed = res.rowcount or 0
    ds.status = "rolled_back"
    db.commit()
    db.refresh(ds)
    return {"dataset_id": ds.id, "status": ds.status, "removed_rows": removed}


def import_from_kaggle(db: Session, *, slug: str, name: Optional[str], licence: str, user_id: Optional[int]) -> DatasetSource:
    """Download dataset ZIP via Kaggle REST API using env credentials only."""
    if not settings.KAGGLE_USERNAME or not settings.KAGGLE_KEY:
        raise ValueError(
            "KAGGLE_USERNAME / KAGGLE_KEY are not configured in .env. Please add them or use Manual File Upload."
        )
    clean_slug = slug.strip().strip("/")
    if "/" not in clean_slug:
        raise ValueError("Kaggle slug must be in 'owner/dataset-name' format.")
    url = f"https://www.kaggle.com/api/v1/datasets/download/{clean_slug}"
    resp = httpx.get(url, auth=(settings.KAGGLE_USERNAME, settings.KAGGLE_KEY), follow_redirects=True, timeout=30.0)
    if resp.status_code != 200:
        raise ValueError(f"Kaggle API returned HTTP {resp.status_code}. Verify slug '{clean_slug}' or use Manual Upload.")
    return ingest_and_stage_rows(
        db,
        name=name or f"Kaggle: {clean_slug}",
        source_type="kaggle",
        raw_bytes=resp.content,
        filename=f"{clean_slug.replace('/', '_')}.zip",
        url=f"https://www.kaggle.com/datasets/{clean_slug}",
        licence=licence or "Kaggle Dataset Licence",
        uploaded_by_id=user_id,
    )


def import_from_url(db: Session, *, url: str, name: Optional[str], licence: str, user_id: Optional[int]) -> DatasetSource:
    """Import CSV/JSON from an allowlisted public URL."""
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        raise ValueError("Invalid URL.")
    allowlist = [d.lower() for d in settings.dataset_allowlist]
    if not any(host == allowed or host.endswith(f".{allowed}") for allowed in allowlist):
        raise ValueError(
            f"Domain '{host}' is not in DATASET_URL_ALLOWLIST ({', '.join(allowlist)}). Add it in .env or use Manual Upload."
        )
    resp = httpx.get(url.strip(), follow_redirects=True, timeout=20.0)
    if resp.status_code != 200:
        raise ValueError(f"URL returned HTTP {resp.status_code}.")
    fname = Path(parsed.path).name or "remote_dataset.csv"
    if not any(fname.lower().endswith(ext) for ext in (".csv", ".json", ".xlsx", ".zip")):
        fname = f"{fname}.csv"
    return ingest_and_stage_rows(
        db,
        name=name or fname,
        source_type="url",
        raw_bytes=resp.content,
        filename=fname,
        url=url.strip(),
        licence=licence or "Public URL",
        uploaded_by_id=user_id,
    )


def import_from_datagovin(
    db: Session, *, resource_id: str, name: Optional[str], licence: str, user_id: Optional[int]
) -> DatasetSource:
    """Import commodity price records from data.gov.in resource API."""
    if not settings.DATA_GOV_IN_API_KEY:
        raise ValueError("DATA_GOV_IN_API_KEY is not configured in .env. Add it or use Manual File Upload.")
    rid = resource_id.strip()
    api_url = f"https://api.data.gov.in/resource/{rid}"
    resp = httpx.get(
        api_url,
        params={"api-key": settings.DATA_GOV_IN_API_KEY, "format": "json", "limit": 500},
        timeout=25.0,
    )
    if resp.status_code != 200:
        raise ValueError(f"data.gov.in API returned HTTP {resp.status_code}.")
    return ingest_and_stage_rows(
        db,
        name=name or f"data.gov.in ({rid})",
        source_type="data_gov_in",
        raw_bytes=resp.content,
        filename=f"{rid}.json",
        url=f"https://data.gov.in/resource/{rid}",
        licence=licence or "Government Open Data License - India",
        uploaded_by_id=user_id,
    )


def import_sample_fixture(db: Session, *, sample_name: str, user_id: Optional[int]) -> DatasetSource:
    """Import a built-in Agmarknet-style sample fixture for quick demos."""
    allowed = {"sample_agmarknet.csv", "bad_agmarknet.csv"}
    if sample_name not in allowed:
        raise ValueError(f"Unknown sample '{sample_name}'. Choose from: {', '.join(sorted(allowed))}")
    fpath = FIXTURES_DIR / sample_name
    if not fpath.exists():
        raise ValueError(f"Fixture {sample_name} not found.")
    return ingest_and_stage_rows(
        db,
        name=f"Agmarknet Sample ({sample_name})",
        source_type="seed",
        raw_bytes=fpath.read_bytes(),
        filename=sample_name,
        url=None,
        licence="Agmarknet Demo Fixture",
        uploaded_by_id=user_id,
    )
