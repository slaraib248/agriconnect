"""Pydantic schemas for authentication, user profiles, and language registry."""

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.models.user import UserRole

MOBILE_REGEX = re.compile(r"^[6-9]\d{9}$")

SCHEDULED_LANGUAGES: List[Dict[str, Any]] = [
    {"code": "en", "name": "English", "native_name": "English", "active": True, "speech_locale": "en-IN"},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ", "active": True, "speech_locale": "kn-IN"},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी", "active": True, "speech_locale": "hi-IN"},
    {"code": "as", "name": "Assamese", "native_name": "অসমীয়া", "active": False, "speech_locale": "as-IN"},
    {"code": "bn", "name": "Bengali", "native_name": "বাংলা", "active": False, "speech_locale": "bn-IN"},
    {"code": "brx", "name": "Bodo", "native_name": "बड़ो", "active": False, "speech_locale": "brx-IN"},
    {"code": "doi", "name": "Dogri", "native_name": "डोगरी", "active": False, "speech_locale": "doi-IN"},
    {"code": "gu", "name": "Gujarati", "native_name": "ગુજરાતી", "active": False, "speech_locale": "gu-IN"},
    {"code": "ks", "name": "Kashmiri", "native_name": "कॉशुर", "active": False, "speech_locale": "ks-IN"},
    {"code": "kok", "name": "Konkani", "native_name": "कोंकणी", "active": False, "speech_locale": "kok-IN"},
    {"code": "mai", "name": "Maithili", "native_name": "मैथिली", "active": False, "speech_locale": "mai-IN"},
    {"code": "ml", "name": "Malayalam", "native_name": "മലയാളം", "active": False, "speech_locale": "ml-IN"},
    {"code": "mni", "name": "Manipuri", "native_name": "মৈতৈলোন্", "active": False, "speech_locale": "mni-IN"},
    {"code": "mr", "name": "Marathi", "native_name": "मराठी", "active": False, "speech_locale": "mr-IN"},
    {"code": "ne", "name": "Nepali", "native_name": "नेपाली", "active": False, "speech_locale": "ne-IN"},
    {"code": "or", "name": "Odia", "native_name": "ଓଡ଼ିଆ", "active": False, "speech_locale": "or-IN"},
    {"code": "pa", "name": "Punjabi", "native_name": "ਪੰਜਾਬੀ", "active": False, "speech_locale": "pa-IN"},
    {"code": "sa", "name": "Sanskrit", "native_name": "संस्कृतम्", "active": False, "speech_locale": "sa-IN"},
    {"code": "sat", "name": "Santali", "native_name": "ᱥᱟᱱᱛᱟᱲᱤ", "active": False, "speech_locale": "sat-IN"},
    {"code": "sd", "name": "Sindhi", "native_name": "سنڌي", "active": False, "speech_locale": "sd-IN"},
    {"code": "ta", "name": "Tamil", "native_name": "தமிழ்", "active": False, "speech_locale": "ta-IN"},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు", "active": False, "speech_locale": "te-IN"},
    {"code": "ur", "name": "Urdu", "native_name": "اردو", "active": False, "speech_locale": "ur-IN"},
]


def _normalize_mobile(value: str) -> str:
    cleaned = re.sub(r"[\s\-+]", "", value.strip())
    if cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    if not MOBILE_REGEX.match(cleaned):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6-9")
    return cleaned


class RequestOtpIn(BaseModel):
    mobile: str
    role: UserRole

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return _normalize_mobile(v)


class RequestOtpOut(BaseModel):
    message: str
    mobile: str
    role: UserRole
    demo_otp_hint: str
    is_simulated: bool = True


class VerifyOtpIn(BaseModel):
    mobile: str
    role: UserRole
    otp: str = Field(..., min_length=4, max_length=8)
    full_name: Optional[str] = Field(default=None, max_length=120)
    preferred_language: str = Field(default="en", max_length=12)
    district: Optional[str] = Field(default="Shivamogga", max_length=120)

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return _normalize_mobile(v)


class ProfileUpdateIn(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    preferred_language: Optional[str] = Field(default=None, max_length=12)
    village: Optional[str] = None
    taluk: Optional[str] = None
    district: Optional[str] = None
    business_name: Optional[str] = None
    city: Optional[str] = None


class UserOut(BaseModel):
    id: int
    mobile: str
    role: UserRole
    full_name: str
    preferred_language: str
    is_verified: bool
    is_active: bool
    is_free_tier: bool
    role_details: Dict[str, Any] = Field(default_factory=dict)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    is_new_user: bool
    is_simulated_auth: bool = True
    user: UserOut
