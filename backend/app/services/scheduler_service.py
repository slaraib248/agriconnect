"""APScheduler background jobs for automated monthly, weekly, and daily reports."""

from datetime import datetime, timezone
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.documents import ReportSchedule
from app.models.user import User
from app.services.email_service import send_document_email
from app.services.notification_service import create_notification
from app.services.report_service import compute_role_report, export_report_file

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler(timezone="UTC")


def _period_key(frequency: str, now: datetime) -> str:
    if frequency == "daily":
        return now.strftime("%Y-%m-%d")
    if frequency == "weekly":
        iso = now.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    return now.strftime("%Y-%m")


def run_scheduled_reports_for_frequency(frequency: str) -> int:
    """Idempotently execute all active report schedules for a frequency."""
    now = datetime.now(timezone.utc)
    period = _period_key(frequency, now)
    executed = 0

    db = SessionLocal()
    try:
        schedules = db.scalars(
            select(ReportSchedule).where(
                ReportSchedule.frequency == frequency,
                ReportSchedule.is_active.is_(True),
            )
        ).all()
        for sched in schedules:
            if sched.last_run_at and _period_key(frequency, sched.last_run_at) == period:
                continue
            user = db.get(User, sched.user_id)
            if not user or not user.is_active:
                continue

            data = compute_role_report(db, user, sched.report_type, filters={})
            run = export_report_file(db, user, data, fmt="pdf")
            sched.last_run_at = now
            if sched.delivery in {"in_app", "both"}:
                create_notification(
                    db,
                    user.id,
                    "report",
                    f"Scheduled {frequency.title()} Report Ready",
                    f"Automated {sched.report_type} report ({period}) generated ({run.row_count} rows).",
                    link_path="/app/reports",
                )
            if sched.delivery in {"email", "both"}:
                abs_path = get_settings().resolved_storage_dir / run.file_path
                send_document_email(
                    "",
                    f"AgriConnect Scheduled Report: {sched.report_type}",
                    f"Automated {frequency} report generated for {period}.",
                    attachment_path=abs_path,
                )
            db.commit()
            executed += 1
    except Exception as exc:
        logger.warning("Scheduled report job (%s) error: %s", frequency, exc)
        db.rollback()
    finally:
        db.close()
    return executed


def start_report_scheduler() -> None:
    if not get_settings().ENABLE_REPORT_SCHEDULER:
        return
    if scheduler.running:
        return
    scheduler.add_job(
        lambda: run_scheduled_reports_for_frequency("monthly"),
        CronTrigger(day=1, hour=2, minute=0),
        id="monthly_user_statements",
        replace_existing=True,
    )
    scheduler.add_job(
        lambda: run_scheduled_reports_for_frequency("weekly"),
        CronTrigger(day_of_week="mon", hour=3, minute=0),
        id="weekly_admin_summary",
        replace_existing=True,
    )
    scheduler.add_job(
        lambda: run_scheduled_reports_for_frequency("daily"),
        CronTrigger(hour=4, minute=0),
        id="daily_reconciliation",
        replace_existing=True,
    )
    scheduler.start()


def stop_report_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
