"""Transaction reports, Admin reconciliation, export downloads, and schedule settings APIs."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, get_db
from app.core.rate_limit import rate_limit
from app.models.documents import ReportRun, ReportSchedule
from app.models.user import User, UserRole
from app.services.report_service import compute_role_report, export_report_file

router = APIRouter(prefix="/api/v1", tags=["Transaction Reports"])
compat_router = APIRouter(prefix="/api", tags=["Transaction Reports (Compat)"])


class ReportGenerateIn(BaseModel):
    report_type: str = Field(default="role_statement", max_length=60)
    format: str = Field(default="pdf", pattern="^(pdf|csv|xlsx)$")
    filters: Dict[str, Any] = Field(default_factory=dict)


class ReportScheduleIn(BaseModel):
    report_type: str = Field(default="role_statement", max_length=60)
    frequency: str = Field(default="monthly", pattern="^(monthly|weekly|daily)$")
    delivery: str = Field(default="in_app", pattern="^(in_app|email|both)$")
    is_active: bool = True


def _generate_impl(payload: ReportGenerateIn, current_user: User, db: Session):
    if payload.report_type == "admin_reconciliation" and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Admin can run platform reconciliation.")
    data = compute_role_report(db, current_user, payload.report_type, payload.filters)
    run = export_report_file(db, current_user, data, fmt=payload.format)
    return {
        "report_run_id": run.id,
        "format": run.format,
        "download_url": f"/api/v1/reports/{run.id}/download",
        **data,
    }


@router.post("/reports/generate", dependencies=[Depends(rate_limit(20, 60))])
def generate_report_v1(
    payload: ReportGenerateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _generate_impl(payload, current_user, db)


@compat_router.post("/reports/generate", include_in_schema=False, dependencies=[Depends(rate_limit(20, 60))])
def generate_report_compat(
    payload: ReportGenerateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _generate_impl(payload, current_user, db)


@router.get("/reports/runs")
def list_my_report_runs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ReportRun)
    if current_user.role != UserRole.ADMIN:
        stmt = stmt.where(ReportRun.user_id == current_user.id)
    runs = db.scalars(stmt.order_by(desc(ReportRun.id)).limit(25)).all()
    return [
        {
            "id": r.id,
            "report_type": r.report_type,
            "format": r.format,
            "row_count": r.row_count,
            "is_simulated": r.is_simulated,
            "created_at": r.created_at.isoformat(),
            "download_url": f"/api/v1/reports/{r.id}/download",
        }
        for r in runs
    ]


def _download_report_impl(report_id: int, current_user: User, db: Session):
    run = db.get(ReportRun, report_id)
    if not run:
        raise HTTPException(status_code=404, detail="Report run not found")
    if current_user.role != UserRole.ADMIN and run.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to download this report")
    abs_path = get_settings().resolved_storage_dir / run.file_path
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Report file missing")
    media_types = {
        "pdf": "application/pdf",
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    return FileResponse(
        path=str(abs_path),
        media_type=media_types.get(run.format, "application/octet-stream"),
        filename=f"{run.report_type}_{run.id}.{run.format}",
    )


@router.get("/reports/{report_id}/download")
def download_report_v1(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _download_report_impl(report_id, current_user, db)


@compat_router.get("/reports/{report_id}/download", include_in_schema=False)
def download_report_compat(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _download_report_impl(report_id, current_user, db)


@router.get("/report-schedules")
def list_report_schedules_v1(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(ReportSchedule).where(ReportSchedule.user_id == current_user.id).order_by(ReportSchedule.id)
    ).all()
    return [
        {
            "id": r.id,
            "report_type": r.report_type,
            "frequency": r.frequency,
            "delivery": r.delivery,
            "is_active": r.is_active,
            "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
        }
        for r in rows
    ]


@compat_router.get("/report-schedules", include_in_schema=False)
def list_report_schedules_compat(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_report_schedules_v1(current_user, db)


@router.post("/report-schedules")
def upsert_report_schedule_v1(
    payload: ReportScheduleIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sched = db.scalar(
        select(ReportSchedule).where(
            ReportSchedule.user_id == current_user.id,
            ReportSchedule.report_type == payload.report_type,
            ReportSchedule.frequency == payload.frequency,
        )
    )
    if not sched:
        sched = ReportSchedule(
            user_id=current_user.id,
            report_type=payload.report_type,
            frequency=payload.frequency,
            delivery=payload.delivery,
            is_active=payload.is_active,
        )
        db.add(sched)
    else:
        sched.delivery = payload.delivery
        sched.is_active = payload.is_active
    db.commit()
    db.refresh(sched)
    return {
        "id": sched.id,
        "report_type": sched.report_type,
        "frequency": sched.frequency,
        "delivery": sched.delivery,
        "is_active": sched.is_active,
    }


@compat_router.post("/report-schedules", include_in_schema=False)
def upsert_report_schedule_compat(
    payload: ReportScheduleIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return upsert_report_schedule_v1(payload, current_user, db)
