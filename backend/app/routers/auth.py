"""Authentication, OTP verification, and user profile endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, get_db
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token, hash_secret, verify_secret
from app.models.user import BuyerProfile, FarmerProfile, TradingCentreProfile, User, UserRole
from app.schemas.auth import (
    ProfileUpdateIn,
    RequestOtpIn,
    RequestOtpOut,
    SCHEDULED_LANGUAGES,
    TokenOut,
    UserOut,
    VerifyOtpIn,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _serialize_user(user: User) -> UserOut:
    details = {}
    is_free_tier = user.role == UserRole.FARMER

    if user.role == UserRole.FARMER and user.farmer_profile:
        fp = user.farmer_profile
        is_free_tier = fp.is_free_tier
        details = {
            "village": fp.village,
            "taluk": fp.taluk,
            "district": fp.district,
            "state": fp.state,
            "farm_size_acres": fp.farm_size_acres,
            "primary_crops": fp.primary_crops,
        }
    elif user.role == UserRole.BUYER and user.buyer_profile:
        bp = user.buyer_profile
        details = {
            "business_name": bp.business_name,
            "buyer_type": bp.buyer_type,
            "city": bp.city,
            "district": bp.district,
            "kyc_status": bp.kyc_status,
        }
    elif user.role == UserRole.TRADING_CENTRE and user.trading_centre_profile:
        tc = user.trading_centre_profile
        details = {
            "centre_name": tc.centre_name,
            "apmc_code": tc.apmc_code,
            "district": tc.district,
            "cold_storage_capacity_kg": tc.cold_storage_capacity_kg,
        }

    return UserOut(
        id=user.id,
        mobile=user.mobile,
        role=user.role,
        full_name=user.full_name,
        preferred_language=user.preferred_language,
        is_verified=user.is_verified,
        is_active=user.is_active,
        is_free_tier=is_free_tier,
        role_details=details,
    )


def _ensure_role_profile(db: Session, user: User, district: str) -> None:
    if user.role == UserRole.FARMER and not user.farmer_profile:
        db.add(FarmerProfile(user_id=user.id, district=district, is_free_tier=True))
    elif user.role == UserRole.BUYER and not user.buyer_profile:
        db.add(BuyerProfile(user_id=user.id, business_name=f"{user.full_name} Trading", district=district))
    elif user.role == UserRole.TRADING_CENTRE and not user.trading_centre_profile:
        db.add(TradingCentreProfile(user_id=user.id, district=district))


@router.get("/languages")
def list_languages():
    """Return active languages (EN, KN, HI) and 22 scheduled language registry."""
    return {
        "active_codes": [lang["code"] for lang in SCHEDULED_LANGUAGES if lang["active"]],
        "languages": SCHEDULED_LANGUAGES,
    }


@router.post("/request-otp", response_model=RequestOtpOut, dependencies=[Depends(rate_limit(20, 60))])
def request_otp(payload: RequestOtpIn, db: Session = Depends(get_db)):
    """Trigger simulated demo OTP (123456) for mobile + role login."""
    settings = get_settings()
    user = db.scalar(
        select(User).where(User.mobile == payload.mobile, User.role == payload.role)
    )
    if user:
        user.otp_hash = hash_secret(settings.DEMO_OTP_CODE)
        db.commit()

    return RequestOtpOut(
        message="Simulated OTP generated for demo verification.",
        mobile=payload.mobile,
        role=payload.role,
        demo_otp_hint=settings.DEMO_OTP_CODE if settings.ALLOW_DEMO_OTP else "******",
        is_simulated=True,
    )


@router.post("/verify-otp", response_model=TokenOut, dependencies=[Depends(rate_limit(30, 60))])
def verify_otp(payload: VerifyOtpIn, db: Session = Depends(get_db)):
    """Verify OTP, auto-register if first time (farmer always free), and return JWT."""
    settings = get_settings()
    user = db.scalar(
        select(User).where(User.mobile == payload.mobile, User.role == payload.role)
    )

    if user and user.otp_hash:
        otp_valid = verify_secret(payload.otp, user.otp_hash)
    else:
        otp_valid = settings.ALLOW_DEMO_OTP and payload.otp == settings.DEMO_OTP_CODE

    if not otp_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP. Use demo OTP 123456 in this prototype.",
        )

    is_new_user = user is None
    if not user:
        default_names = {
            UserRole.FARMER: f"Farmer {payload.mobile[-4:]}",
            UserRole.BUYER: f"Buyer {payload.mobile[-4:]}",
            UserRole.LOGISTICS: f"Logistics Partner {payload.mobile[-4:]}",
            UserRole.TRADING_CENTRE: f"Trading Centre {payload.mobile[-4:]}",
            UserRole.ADMIN: f"Admin {payload.mobile[-4:]}",
        }
        user = User(
            mobile=payload.mobile,
            role=payload.role,
            full_name=(payload.full_name or "").strip() or default_names[payload.role],
            preferred_language=payload.preferred_language or "en",
            otp_hash=hash_secret(settings.DEMO_OTP_CODE),
            is_verified=payload.role in {UserRole.FARMER, UserRole.ADMIN},
            is_active=True,
        )
        db.add(user)
        db.flush()
        _ensure_role_profile(db, user, payload.district or "Shivamogga")
    else:
        if payload.preferred_language:
            user.preferred_language = payload.preferred_language
        if payload.full_name and payload.full_name.strip():
            user.full_name = payload.full_name.strip()

    db.commit()
    db.refresh(user)

    token = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        extra_claims={"lang": user.preferred_language},
    )
    return TokenOut(
        access_token=token,
        is_new_user=is_new_user,
        is_simulated_auth=True,
        user=_serialize_user(user),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Return authenticated user profile and role-specific metadata."""
    return _serialize_user(current_user)


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: ProfileUpdateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update authenticated user's display name, language, and role profile fields."""
    if payload.full_name:
        current_user.full_name = payload.full_name.strip()
    if payload.preferred_language:
        current_user.preferred_language = payload.preferred_language

    if current_user.role == UserRole.FARMER and current_user.farmer_profile:
        if payload.village:
            current_user.farmer_profile.village = payload.village
        if payload.taluk:
            current_user.farmer_profile.taluk = payload.taluk
        if payload.district:
            current_user.farmer_profile.district = payload.district
    elif current_user.role == UserRole.BUYER and current_user.buyer_profile:
        if payload.business_name:
            current_user.buyer_profile.business_name = payload.business_name
        if payload.city:
            current_user.buyer_profile.city = payload.city
        if payload.district:
            current_user.buyer_profile.district = payload.district

    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)
