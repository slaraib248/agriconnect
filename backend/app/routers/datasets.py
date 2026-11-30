"""Admin-only endpoints for Dataset Import, Model Retraining & Registry, and YAML Test Lab."""

from __future__ import annotations

from typing import Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.models.dataset_voice import (
    DatasetQuarantineRow,
    DatasetSource,
    DatasetStagingRow,
    ModelRegistry,
    TestLabRun,
)
from app.models.user import User, UserRole
from app.services.dataset_service import (
    apply_mapping_and_validate,
    approve_dataset,
    import_from_datagovin,
    import_from_kaggle,
    import_from_url,
    import_sample_fixture,
    ingest_and_stage_rows,
    rollback_dataset,
)
from app.services.model_retrain_service import retrain_price_model
from app.services.testlab_service import export_runs_csv, load_yaml_cases, run_test_suite
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Datasets, Models & Test Lab"])
compat_router = APIRouter(prefix="/api", tags=["Datasets, Models & Test Lab (compat)"])


class KaggleImportRequest(BaseModel):
    slug: str = Field(..., min_length=3)
    name: Optional[str] = None
    licence: str = "Kaggle Dataset Licence"


class UrlImportRequest(BaseModel):
    url: str = Field(..., min_length=8)
    name: Optional[str] = None
    licence: str = "Public CSV URL"


class DataGovInRequest(BaseModel):
    resource_id: str = Field(..., min_length=3)
    name: Optional[str] = None
    licence: str = "Government Open Data License - India"


class SampleImportRequest(BaseModel):
    sample_name: str = "sample_agmarknet.csv"


class ColumnMappingRequest(BaseModel):
    column_mapping: Dict[str, Optional[str]]


class RetrainRequest(BaseModel):
    dataset_id: Optional[int] = None
    min_rows: int = 16


class TestLabRunRequest(BaseModel):
    category: str = "all"


def _serialize_dataset(ds: DatasetSource) -> dict:
    return {
        "id": ds.id,
        "name": ds.name,
        "source_type": ds.source_type,
        "url": ds.url,
        "licence": ds.licence,
        "sha256": ds.sha256,
        "rows_total": ds.rows_total,
        "rows_valid": ds.rows_valid,
        "rows_quarantined": ds.rows_quarantined,
        "quality_score": ds.quality_score,
        "status": ds.status,
        "column_mapping": ds.column_mapping_json,
        "profile": ds.profile_json,
        "created_at": ds.created_at.isoformat() if ds.created_at else None,
        "approved_at": ds.approved_at.isoformat() if ds.approved_at else None,
    }


def _register_routes(r: APIRouter) -> None:
    @r.get("/datasets")
    def list_datasets(
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        rows = db.execute(select(DatasetSource).order_by(DatasetSource.created_at.desc())).scalars().all()
        return [_serialize_dataset(d) for d in rows]

    @r.post("/datasets/upload")
    async def upload_dataset(
        file: UploadFile = File(...),
        name: str = Form(""),
        licence: str = Form("Uploaded Dataset"),
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        raw = await file.read()
        try:
            ds = ingest_and_stage_rows(
                db,
                name=name or (file.filename or "uploaded_dataset"),
                source_type="upload",
                raw_bytes=raw,
                filename=file.filename or "dataset.csv",
                licence=licence,
                uploaded_by_id=admin.id,
            )
            await ws_manager.broadcast_dataset(
                ds.id, {"event": "dataset_validated", "dataset_id": ds.id, "quality_score": ds.quality_score}
            )
            return _serialize_dataset(ds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/datasets/import-kaggle")
    async def import_kaggle(
        payload: KaggleImportRequest,
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            ds = import_from_kaggle(
                db, slug=payload.slug, name=payload.name, licence=payload.licence, user_id=admin.id
            )
            await ws_manager.broadcast_dataset(
                ds.id, {"event": "dataset_validated", "dataset_id": ds.id, "quality_score": ds.quality_score}
            )
            return _serialize_dataset(ds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/datasets/import-url")
    async def import_url(
        payload: UrlImportRequest,
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            ds = import_from_url(
                db, url=payload.url, name=payload.name, licence=payload.licence, user_id=admin.id
            )
            await ws_manager.broadcast_dataset(
                ds.id, {"event": "dataset_validated", "dataset_id": ds.id, "quality_score": ds.quality_score}
            )
            return _serialize_dataset(ds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/datasets/import-datagovin")
    async def import_datagovin(
        payload: DataGovInRequest,
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            ds = import_from_datagovin(
                db, resource_id=payload.resource_id, name=payload.name, licence=payload.licence, user_id=admin.id
            )
            await ws_manager.broadcast_dataset(
                ds.id, {"event": "dataset_validated", "dataset_id": ds.id, "quality_score": ds.quality_score}
            )
            return _serialize_dataset(ds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/datasets/import-sample")
    async def import_sample(
        payload: SampleImportRequest,
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            ds = import_sample_fixture(db, sample_name=payload.sample_name, user_id=admin.id)
            await ws_manager.broadcast_dataset(
                ds.id, {"event": "dataset_validated", "dataset_id": ds.id, "quality_score": ds.quality_score}
            )
            return _serialize_dataset(ds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.get("/datasets/{dataset_id}")
    def get_dataset_detail(
        dataset_id: int,
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        ds = db.get(DatasetSource, dataset_id)
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found")
        staging = (
            db.execute(
                select(DatasetStagingRow)
                .where(DatasetStagingRow.dataset_id == dataset_id)
                .order_by(DatasetStagingRow.row_index.asc())
                .limit(25)
            )
            .scalars()
            .all()
        )
        quarantine = (
            db.execute(
                select(DatasetQuarantineRow)
                .where(DatasetQuarantineRow.dataset_id == dataset_id)
                .order_by(DatasetQuarantineRow.row_index.asc())
                .limit(100)
            )
            .scalars()
            .all()
        )
        return {
            **_serialize_dataset(ds),
            "staging_preview": [
                {"row_index": s.row_index, "is_valid": s.is_valid, "raw": s.raw_json, "normalized": s.normalized_json}
                for s in staging
            ],
            "quarantine_rows": [
                {"row_index": q.row_index, "reason": q.reason, "raw": q.raw_json}
                for q in quarantine
            ],
        }

    @r.post("/datasets/{dataset_id}/map-validate")
    def map_and_validate(
        dataset_id: int,
        payload: ColumnMappingRequest,
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            ds = apply_mapping_and_validate(db, dataset_id, payload.column_mapping)
            return _serialize_dataset(ds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/datasets/{dataset_id}/approve")
    def approve(
        dataset_id: int,
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            return approve_dataset(db, dataset_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/datasets/{dataset_id}/rollback")
    def rollback(
        dataset_id: int,
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        try:
            return rollback_dataset(db, dataset_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @r.post("/models/retrain")
    def retrain_models(
        payload: RetrainRequest,
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        return retrain_price_model(db, dataset_id=payload.dataset_id, min_rows=payload.min_rows)

    @r.get("/models/registry")
    def list_model_registry(
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        rows = db.execute(select(ModelRegistry).order_by(ModelRegistry.created_at.desc())).scalars().all()
        return [
            {
                "id": m.id,
                "model_name": m.model_name,
                "version": m.version,
                "dataset_id": m.dataset_id,
                "baseline_mae": m.baseline_mae,
                "model_mae": m.model_mae,
                "model_rmse": m.model_rmse,
                "model_mape": m.model_mape,
                "is_promoted": m.is_promoted,
                "status": m.status,
                "notes": m.notes,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in rows
        ]

    @r.get("/testlab/cases")
    def list_testlab_cases(
        category: Optional[str] = None,
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        return load_yaml_cases(category=category)

    @r.post("/testlab/run")
    async def run_testlab(
        payload: TestLabRunRequest,
        db: Session = Depends(get_db),
        admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        run = await run_test_suite(db, category=payload.category, triggered_by_id=admin.id)
        return {
            "run_id": run.id,
            "category": run.category,
            "total_cases": run.total_cases,
            "passed_cases": run.passed_cases,
            "failed_cases": run.failed_cases,
            "results": run.results_json,
            "created_at": run.created_at.isoformat() if run.created_at else None,
        }

    @r.get("/testlab/history")
    def testlab_history(
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        runs = db.execute(select(TestLabRun).order_by(TestLabRun.created_at.desc()).limit(25)).scalars().all()
        return [
            {
                "run_id": r.id,
                "category": r.category,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "failed_cases": r.failed_cases,
                "results": r.results_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in runs
        ]

    @r.get("/testlab/export.csv")
    def export_testlab_csv(
        db: Session = Depends(get_db),
        _admin: User = Depends(require_roles(UserRole.ADMIN)),
    ):
        csv_text = export_runs_csv(db)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="testlab_history.csv"'},
        )


_register_routes(router)
_register_routes(compat_router)
