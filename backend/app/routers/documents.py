"""Document retrieval, signed PDF downloads, public QR verification, and Admin tax/credit-note APIs."""

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, get_db, require_roles
from app.core.security import decode_access_token
from app.models.documents import Document, DocumentAccessLog, TaxSetting
from app.models.user import User, UserRole
from app.services.document_service import (
    DOC_TYPE_NAMES,
    issue_admin_credit_note,
    log_document_access,
    mask_name,
    q2,
    serialize_document,
    verify_signed_doc_token,
)
from app.services.email_service import send_document_email
from app.services.notification_service import create_notification, serialize_notification
from app.services.pdf_service import render_document_pdf
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1", tags=["Invoices & Documents"])
compat_router = APIRouter(prefix="/api", tags=["Invoices & Documents (Compat)"])


class TaxSettingIn(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    hsn_code: str = Field(..., min_length=2, max_length=30)
    rate: Decimal = Field(..., ge=Decimal("0.00"), le=Decimal("100.00"))
    exempt: bool = False
    notes: Optional[str] = Field(default=None, max_length=255)


class CreditNoteIn(BaseModel):
    reason: str = Field(..., min_length=4, max_length=255)
    amount: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))


def _check_doc_access(doc: Document, user: User) -> None:
    if user.role == UserRole.ADMIN:
        return
    if user.id not in {doc.issuer_id, doc.recipient_id}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this document.",
        )


def _list_documents_impl(
    doc_type: Optional[str] = None,
    status_filter: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    transaction_id: Optional[int] = None,
    early_order_id: Optional[int] = None,
    shipment_id: Optional[int] = None,
    order_id: Optional[int] = None,
    wallet_transaction_id: Optional[int] = None,
    reward_id: Optional[int] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Document)
    if current_user.role != UserRole.ADMIN:
        stmt = stmt.where(or_(Document.issuer_id == current_user.id, Document.recipient_id == current_user.id))
    if doc_type and doc_type != "all":
        stmt = stmt.where(Document.doc_type == doc_type)
    if status_filter and status_filter != "all":
        stmt = stmt.where(Document.status == status_filter)
    if q:
        stmt = stmt.where(Document.number.ilike(f"%{q.strip()}%"))
    if date_from:
        dt_from = datetime.fromisoformat(date_from)
        stmt = stmt.where(Document.issued_at >= dt_from)
    if date_to:
        dt_to = datetime.fromisoformat(date_to)
        stmt = stmt.where(Document.issued_at <= dt_to)
    if transaction_id is not None:
        stmt = stmt.where(Document.transaction_id == transaction_id)
    if early_order_id is not None:
        stmt = stmt.where(Document.early_order_id == early_order_id)
    if shipment_id is not None:
        stmt = stmt.where(Document.shipment_id == shipment_id)
    if order_id is not None:
        stmt = stmt.where(Document.order_id == order_id)
    if wallet_transaction_id is not None:
        stmt = stmt.where(Document.wallet_transaction_id == wallet_transaction_id)
    if reward_id is not None:
        stmt = stmt.where(Document.reward_id == reward_id)

    docs = db.scalars(stmt.order_by(desc(Document.id)).offset(offset).limit(limit)).all()
    return [serialize_document(d, db, include_signed_for_user_id=current_user.id) for d in docs]


@router.get("/documents")
def list_documents_v1(
    doc_type: Optional[str] = None,
    status_filter: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    transaction_id: Optional[int] = None,
    early_order_id: Optional[int] = None,
    shipment_id: Optional[int] = None,
    order_id: Optional[int] = None,
    wallet_transaction_id: Optional[int] = None,
    reward_id: Optional[int] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _list_documents_impl(
        doc_type=doc_type,
        status_filter=status_filter,
        q=q,
        date_from=date_from,
        date_to=date_to,
        transaction_id=transaction_id,
        early_order_id=early_order_id,
        shipment_id=shipment_id,
        order_id=order_id,
        wallet_transaction_id=wallet_transaction_id,
        reward_id=reward_id,
        limit=limit,
        offset=offset,
        current_user=current_user,
        db=db,
    )


@compat_router.get("/documents", include_in_schema=False)
def list_documents_compat(
    doc_type: Optional[str] = None,
    status_filter: Optional[str] = None,
    q: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    transaction_id: Optional[int] = None,
    early_order_id: Optional[int] = None,
    shipment_id: Optional[int] = None,
    order_id: Optional[int] = None,
    wallet_transaction_id: Optional[int] = None,
    reward_id: Optional[int] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _list_documents_impl(
        doc_type=doc_type,
        status_filter=status_filter,
        q=q,
        date_from=date_from,
        date_to=date_to,
        transaction_id=transaction_id,
        early_order_id=early_order_id,
        shipment_id=shipment_id,
        order_id=order_id,
        wallet_transaction_id=wallet_transaction_id,
        reward_id=reward_id,
        limit=limit,
        offset=offset,
        current_user=current_user,
        db=db,
    )


def _get_doc_impl(doc_id: int, request: Request, current_user: User, db: Session):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)
    log_document_access(db, doc.id, current_user.id, "view", request.client.host if request.client else None)
    db.commit()
    return serialize_document(doc, db, include_signed_for_user_id=current_user.id)


@router.get("/documents/{doc_id}")
def get_document_v1(
    doc_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_doc_impl(doc_id, request, current_user, db)


@compat_router.get("/documents/{doc_id}", include_in_schema=False)
def get_document_compat(
    doc_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_doc_impl(doc_id, request, current_user, db)


def _download_pdf_impl(
    doc_id: int,
    request: Request,
    sig: Optional[str],
    lang: Optional[str],
    db: Session,
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    actor_id: Optional[int] = None
    if sig:
        actor_id = verify_signed_doc_token(sig, doc_id)
        if actor_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired signed URL")
        actor = db.get(User, actor_id)
        if not actor or not actor.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user")
        _check_doc_access(doc, actor)
    else:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication or signed token required")
        payload = decode_access_token(auth.split(" ", 1)[1])
        if not payload or "sub" not in payload:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
        actor = db.get(User, int(payload["sub"]))
        if not actor or not actor.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive")
        _check_doc_access(doc, actor)
        actor_id = actor.id

    target_lang = lang if lang in {"en", "kn", "hi", "bilingual"} else doc.language
    settings = get_settings()
    if target_lang != doc.language or not doc.pdf_path or not (settings.resolved_storage_dir / doc.pdf_path).exists():
        doc_dict = serialize_document(doc, db)
        rel_path = render_document_pdf(doc_dict, lang=target_lang)
        abs_path = settings.resolved_storage_dir / rel_path
    else:
        abs_path = settings.resolved_storage_dir / doc.pdf_path

    log_document_access(db, doc.id, actor_id, "download_pdf", request.client.host if request.client else None)
    db.commit()

    filename = f"{doc.number.replace('/', '_')}_{target_lang}.pdf"
    return FileResponse(path=str(abs_path), media_type="application/pdf", filename=filename)


@router.get("/documents/{doc_id}/pdf")
def download_document_pdf_v1(
    doc_id: int,
    request: Request,
    sig: Optional[str] = None,
    lang: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return _download_pdf_impl(doc_id, request, sig, lang, db)


@compat_router.get("/documents/{doc_id}/pdf", include_in_schema=False)
def download_document_pdf_compat(
    doc_id: int,
    request: Request,
    sig: Optional[str] = None,
    lang: Optional[str] = None,
    db: Session = Depends(get_db),
):
    return _download_pdf_impl(doc_id, request, sig, lang, db)


async def _resend_doc_impl(doc_id: int, request: Request, current_user: User, db: Session):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    _check_doc_access(doc, current_user)
    label = DOC_TYPE_NAMES.get(doc.doc_type, doc.doc_type)
    notif = create_notification(
        db,
        doc.recipient_id,
        "document",
        f"Resent {label}: {doc.number}",
        f"{label} {doc.number} (INR {doc.grand_total}) is ready in Invoices.",
        link_path=f"/app/invoices/{doc.id}",
    )
    log_document_access(db, doc.id, current_user.id, "resend", request.client.host if request.client else None)
    db.commit()
    await ws_manager.notify_user(doc.recipient_id, {"event": "notification", "data": serialize_notification(notif)})
    email_res = send_document_email("", f"AgriConnect {label}: {doc.number}", f"Document {doc.number}")
    return {"status": "resent", "document_id": doc.id, "email": email_res}


@router.post("/documents/{doc_id}/resend")
async def resend_document_v1(
    doc_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await _resend_doc_impl(doc_id, request, current_user, db)


@compat_router.post("/documents/{doc_id}/resend", include_in_schema=False)
async def resend_document_compat(
    doc_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await _resend_doc_impl(doc_id, request, current_user, db)


def _verify_public_impl(number: str, request: Request, db: Session):
    clean_no = number.strip()
    doc = db.scalar(select(Document).where(Document.number == clean_no))
    if not doc:
        raise HTTPException(status_code=404, detail="Document number not found in verification registry.")
    issuer = db.get(User, doc.issuer_id)
    recipient = db.get(User, doc.recipient_id)
    log_document_access(db, doc.id, None, "verify", request.client.host if request.client else None)
    db.commit()
    return {
        "authentic": True,
        "number": doc.number,
        "doc_type": doc.doc_type,
        "doc_type_label": DOC_TYPE_NAMES.get(doc.doc_type, doc.doc_type),
        "financial_year": doc.financial_year,
        "status": doc.status,
        "issued_at": doc.issued_at.isoformat(),
        "issuer_masked": mask_name(issuer.full_name) if issuer else "Issuer",
        "recipient_masked": mask_name(recipient.full_name) if recipient else "Recipient",
        "grand_total": str(q2(doc.grand_total)),
        "currency": doc.currency,
        "sha256_prefix": doc.sha256[:16],
        "sha256": doc.sha256,
        "is_simulated": doc.is_simulated,
        "sandbox_stamp": "SANDBOX / DEMO – NOT A TAX DOCUMENT" if get_settings().DOCUMENT_SANDBOX_STAMP else None,
    }


@router.get("/verify/{number:path}")
def verify_document_v1(number: str, request: Request, db: Session = Depends(get_db)):
    return _verify_public_impl(number, request, db)


@compat_router.get("/verify/{number:path}", include_in_schema=False)
def verify_document_compat(number: str, request: Request, db: Session = Depends(get_db)):
    return _verify_public_impl(number, request, db)


# ---------------------------------------------------------------------------
# Admin Tax Settings, Credit Notes & Audit Log
# ---------------------------------------------------------------------------
def _get_tax_settings_impl(db: Session):
    rows = db.scalars(select(TaxSetting).order_by(TaxSetting.category)).all()
    return {
        "advisory_note": "Tax treatment configurable; verify with a tax professional",
        "settings": [
            {
                "id": r.id,
                "category": r.category,
                "hsn_code": r.hsn_code,
                "rate": str(q2(r.rate)),
                "exempt": r.exempt,
                "notes": r.notes,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/admin/tax-settings")
def get_tax_settings_v1(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return _get_tax_settings_impl(db)


@compat_router.get("/admin/tax-settings", include_in_schema=False)
def get_tax_settings_compat(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return _get_tax_settings_impl(db)


def _upsert_tax_settings_impl(items: List[TaxSettingIn], admin: User, db: Session):
    for item in items:
        row = db.scalar(select(TaxSetting).where(TaxSetting.category == item.category.strip()))
        if not row:
            row = TaxSetting(
                category=item.category.strip(),
                hsn_code=item.hsn_code.strip(),
                rate=q2(item.rate),
                exempt=item.exempt,
                notes=item.notes,
                updated_by_admin_id=admin.id,
            )
            db.add(row)
        else:
            row.hsn_code = item.hsn_code.strip()
            row.rate = q2(item.rate)
            row.exempt = item.exempt
            row.notes = item.notes
            row.updated_by_admin_id = admin.id
    db.commit()
    return _get_tax_settings_impl(db)


@router.put("/admin/tax-settings")
def update_tax_settings_v1(
    items: List[TaxSettingIn],
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return _upsert_tax_settings_impl(items, admin, db)


@compat_router.put("/admin/tax-settings", include_in_schema=False)
def update_tax_settings_compat(
    items: List[TaxSettingIn],
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return _upsert_tax_settings_impl(items, admin, db)


@router.post("/admin/documents/{doc_id}/credit-note")
def create_admin_credit_note_v1(
    doc_id: int,
    payload: CreditNoteIn,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    parent = db.get(Document, doc_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Document not found")
    amt = q2(payload.amount) if payload.amount is not None else q2(parent.grand_total)
    cn = issue_admin_credit_note(db, doc_id, payload.reason, amt, admin.id)
    db.commit()
    return serialize_document(cn, db, include_signed_for_user_id=admin.id)


@compat_router.post("/admin/documents/{doc_id}/credit-note", include_in_schema=False)
def create_admin_credit_note_compat(
    doc_id: int,
    payload: CreditNoteIn,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return create_admin_credit_note_v1(doc_id, payload, admin, db)


@router.get("/admin/documents/audit")
def get_document_audit_logs_v1(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    logs = db.scalars(select(DocumentAccessLog).order_by(desc(DocumentAccessLog.id)).limit(50)).all()
    out = []
    for l in logs:
        doc = db.get(Document, l.document_id)
        u = db.get(User, l.user_id) if l.user_id else None
        out.append(
            {
                "id": l.id,
                "document_id": l.document_id,
                "document_number": doc.number if doc else f"#{l.document_id}",
                "user_name": u.full_name if u else "Public QR Verify",
                "action": l.action,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat(),
            }
        )
    return out


@compat_router.get("/admin/documents/audit", include_in_schema=False)
def get_document_audit_logs_compat(
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return get_document_audit_logs_v1(admin, db)
