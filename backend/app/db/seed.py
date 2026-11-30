"""Idempotent comprehensive demo seed script for AgriConnect AI."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from decimal import Decimal

from app.core.config import get_settings
from app.core.security import hash_secret
from app.models.commerce import EquipmentProduct, Reward, Wallet, WalletTransaction
from app.models.dataset_voice import AgriGlossary, LanguageCapability, ModelRegistry
from app.models.documents import ReportSchedule, TaxSetting
from app.models.drone import Drone
from app.models.logistics import LogisticsPartner, Vehicle
from app.models.market import CropListing, ListingStatus, MarketPrice, ProductImage
from app.models.user import BuyerProfile, FarmerProfile, TradingCentreProfile, User, UserRole

DEMO_ACCOUNTS = [
    {
        "mobile": "9845000001",
        "role": UserRole.FARMER,
        "full_name": "Ramesh Gowda",
        "preferred_language": "kn",
        "is_verified": True,
        "profile": {
            "village": "Holehonnur",
            "taluk": "Shivamogga",
            "district": "Shivamogga",
            "state": "Karnataka",
            "farm_size_acres": 4.5,
            "primary_crops": ["Tomato", "Arecanut", "Banana"],
            "is_free_tier": True,
        },
    },
    {
        "mobile": "9845000002",
        "role": UserRole.BUYER,
        "full_name": "Priya FreshMart Traders",
        "preferred_language": "en",
        "is_verified": True,
        "profile": {
            "business_name": "Priya FreshMart Wholesalers",
            "buyer_type": "wholesaler",
            "gst_number": "29AABCP1234M1Z5",
            "city": "Bengaluru",
            "district": "Bengaluru Urban",
            "kyc_status": "verified",
        },
    },
    {
        "mobile": "9845000012",
        "role": UserRole.BUYER,
        "full_name": "Nandi Agro Procurement",
        "preferred_language": "en",
        "is_verified": True,
        "profile": {
            "business_name": "Nandi Agro Retailers",
            "buyer_type": "retailer",
            "gst_number": "29AABCN5678L1Z2",
            "city": "Davanagere",
            "district": "Davanagere",
            "kyc_status": "verified",
        },
    },
    {
        "mobile": "9845000022",
        "role": UserRole.BUYER,
        "full_name": "Malnad Basket Co.",
        "preferred_language": "kn",
        "is_verified": False,
        "profile": {
            "business_name": "Malnad Fresh Basket",
            "buyer_type": "processor",
            "city": "Shivamogga",
            "district": "Shivamogga",
            "kyc_status": "pending",
        },
    },
    {
        "mobile": "9845000003",
        "role": UserRole.LOGISTICS,
        "full_name": "Malnad Cold-Chain Logistics",
        "preferred_language": "kn",
        "is_verified": True,
        "profile": {},
    },
    {
        "mobile": "9845000004",
        "role": UserRole.TRADING_CENTRE,
        "full_name": "Shivamogga APMC Hub",
        "preferred_language": "kn",
        "is_verified": True,
        "profile": {
            "centre_name": "Shivamogga APMC Trading Centre",
            "apmc_code": "KA-SHV-01",
            "district": "Shivamogga",
            "cold_storage_capacity_kg": 45000.0,
        },
    },
    {
        "mobile": "9845000005",
        "role": UserRole.ADMIN,
        "full_name": "JNNCE Platform Admin",
        "preferred_language": "en",
        "is_verified": True,
        "profile": {},
    },
]


def seed_demo_users(db: Session) -> None:
    """Seed users, wallets, fleet, 8-week market prices, store catalog, and prototype drones."""
    settings = get_settings()
    otp_hash = hash_secret(settings.DEMO_OTP_CODE)
    users_by_mobile: dict[str, User] = {}

    for entry in DEMO_ACCOUNTS:
        existing = db.scalar(
            select(User).where(User.mobile == entry["mobile"], User.role == entry["role"])
        )
        if existing:
            users_by_mobile[entry["mobile"]] = existing
            continue

        user = User(
            mobile=entry["mobile"],
            role=entry["role"],
            full_name=entry["full_name"],
            preferred_language=entry["preferred_language"],
            otp_hash=otp_hash,
            is_verified=entry["is_verified"],
            is_active=True,
        )
        db.add(user)
        db.flush()

        prof = entry["profile"]
        if entry["role"] == UserRole.FARMER:
            db.add(FarmerProfile(user_id=user.id, **prof))
            db.add(
                Reward(
                    user_id=user.id,
                    points_delta=50,
                    balance_after=50,
                    reason_code="registration",
                    description="Welcome loyalty credits for free farmer registration",
                    is_loyalty_credit_only=True,
                )
            )
        elif entry["role"] == UserRole.BUYER:
            db.add(BuyerProfile(user_id=user.id, **prof))
            wallet = Wallet(user_id=user.id, available_balance=25000.0, held_balance=0.0)
            db.add(wallet)
            db.flush()
            db.add(
                WalletTransaction(
                    wallet_id=wallet.id,
                    tx_type="topup",
                    amount=25000.0,
                    balance_after=25000.0,
                    gateway_label="Sandbox Gateway (Simulated)",
                    receipt_no=f"SEED-{user.id:04d}",
                    notes="Initial demo buyer prepaid wallet balance",
                )
            )
        elif entry["role"] == UserRole.TRADING_CENTRE:
            db.add(TradingCentreProfile(user_id=user.id, **prof))
        elif entry["role"] == UserRole.LOGISTICS:
            partner = LogisticsPartner(
                user_id=user.id,
                company_or_driver_name="Malnad Cold-Chain Logistics",
                base_location="Shivamogga",
                latitude=13.9299,
                longitude=75.5681,
                service_radius_km=320.0,
                is_available=True,
                rating_avg=4.9,
                total_deliveries=18,
            )
            db.add(partner)
            db.flush()
            db.add_all(
                [
                    Vehicle(
                        partner_id=partner.id,
                        vehicle_type="refrigerated",
                        registration_no="KA-14-AC-4021",
                        capacity_kg=2500.0,
                        is_refrigerated=True,
                        rate_per_km=26.0,
                        base_fare=550.0,
                    ),
                    Vehicle(
                        partner_id=partner.id,
                        vehicle_type="mini_truck",
                        registration_no="KA-14-AB-1988",
                        capacity_kg=1000.0,
                        is_refrigerated=False,
                        rate_per_km=16.0,
                        base_fare=250.0,
                    ),
                    Vehicle(
                        partner_id=partner.id,
                        vehicle_type="heavy_truck",
                        registration_no="KA-14-HT-7710",
                        capacity_kg=8000.0,
                        is_refrigerated=False,
                        rate_per_km=34.0,
                        base_fare=900.0,
                    ),
                ]
            )
        users_by_mobile[entry["mobile"]] = user

    db.flush()

    # Seed 8-week Market Prices (Agmarknet-style Simulated Demo Data)
    if not db.scalar(select(MarketPrice).limit(1)):
        today = date.today()
        crop_market_curves = {
            "Tomato": {
                "Shivamogga": [15, 16, 15.5, 17, 16.5, 17.5, 18, 18],
                "Davanagere": [18, 18.5, 19, 19.5, 20, 20.5, 21, 21],
                "Bengaluru": [21, 21.5, 22, 22.5, 23, 23.5, 24, 24],
            },
            "Banana": {
                "Shivamogga": [26, 27, 27, 28, 28.5, 29, 29, 30],
                "Davanagere": [28, 29, 29.5, 30, 30, 31, 31.5, 32],
                "Bengaluru": [32, 33, 33.5, 34, 34.5, 35, 35.5, 36],
            },
            "Arecanut": {
                "Shivamogga": [410, 415, 418, 422, 425, 428, 430, 435],
                "Davanagere": [405, 408, 412, 415, 418, 420, 422, 425],
                "Bengaluru": [420, 425, 428, 432, 436, 440, 442, 446],
            },
            "Onion": {
                "Shivamogga": [20, 21, 22, 21.5, 22.5, 23, 23.5, 24],
                "Davanagere": [21, 22, 22.5, 23, 24, 24.5, 25, 25.5],
                "Bengaluru": [24, 25, 25.5, 26, 26.5, 27, 27.5, 28],
            },
        }
        for crop_name, markets in crop_market_curves.items():
            for market_name, series in markets.items():
                for idx, modal in enumerate(series):
                    rec_date = today - timedelta(days=(len(series) - 1 - idx) * 7)
                    db.add(
                        MarketPrice(
                            crop_name=crop_name,
                            market_name=market_name,
                            district=market_name,
                            state="Karnataka",
                            min_price=round(modal * 0.9, 2),
                            modal_price=float(modal),
                            max_price=round(modal * 1.12, 2),
                            unit="kg",
                            recorded_date=rec_date,
                            source_label="Simulated (Agmarknet-style)",
                            is_simulated=True,
                        )
                    )

    # Seed initial active sample listing if none exist
    farmer = users_by_mobile.get("9845000001")
    if farmer and not db.scalar(select(CropListing).limit(1)):
        sample = CropListing(
            farmer_id=farmer.id,
            crop_name="Tomato",
            category="Vegetables",
            quantity=200.0,
            unit="kg",
            grade="A",
            harvest_date=date.today() + timedelta(days=3),
            expected_price=22.0,
            minimum_price=18.0,
            current_highest_bid=None,
            location_name="Holehonnur, Shivamogga",
            latitude=13.9810,
            longitude=75.6420,
            description="Fresh vine-ripened Nati tomatoes from Shivamogga. Ready for early order or live auction.",
            is_perishable=True,
            early_order_enabled=True,
            auction_ends_at=datetime.now(timezone.utc) + timedelta(hours=24),
            status=ListingStatus.ACTIVE,
        )
        db.add(sample)
        db.flush()
        db.add(
            ProductImage(
                listing_id=sample.id,
                image_url="https://images.unsplash.com/photo-1592924357228-91a4daadcfea?auto=format&fit=crop&w=800&q=80",
                caption="Fresh Harvest Tomatoes (Sample)",
                sort_order=0,
            )
        )

    # Seed Equipment Store Products
    if not db.scalar(select(EquipmentProduct).limit(1)):
        db.add_all(
            [
                EquipmentProduct(
                    name="Certified Hybrid Tomato Seed Package (1.5 kg)",
                    category="seeds",
                    description="High-yield disease-tolerant tomato seeds suited for Malnad climate. Eligible for prototype drone delivery (<= 5 kg).",
                    price=650.0,
                    weight_kg=1.5,
                    sponsor_name="Karnataka Seed Corp (Sponsor)",
                    discount_percent=15.0,
                    max_points_redeemable=120,
                    stock_qty=80,
                    image_url="https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=600&q=80",
                ),
                EquipmentProduct(
                    name="Organic Neem & Bio-Potash Pack (4 kg)",
                    category="fertilizers",
                    description="Slow-release organic nutrient booster improving fruit firmness and shelf life.",
                    price=480.0,
                    weight_kg=4.0,
                    sponsor_name="Sahyadri BioAgri",
                    discount_percent=10.0,
                    max_points_redeemable=80,
                    stock_qty=65,
                    image_url="https://images.unsplash.com/photo-1585320806297-9794b3e4eeae?auto=format&fit=crop&w=600&q=80",
                ),
                EquipmentProduct(
                    name="Ventilated Cold-Chain Harvest Crates (Set of 4)",
                    category="cold_packs",
                    description="Stackable food-grade crates designed to reduce bruising in tomato & banana transit.",
                    price=1450.0,
                    weight_kg=6.2,
                    sponsor_name="Malnad FPO Co-op",
                    discount_percent=12.0,
                    max_points_redeemable=150,
                    stock_qty=40,
                    image_url="https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=600&q=80",
                ),
                EquipmentProduct(
                    name="Digital Soil Moisture & pH Meter",
                    category="tools",
                    description="3-in-1 portable soil probe for quick irrigation & nutrient checks.",
                    price=890.0,
                    weight_kg=0.6,
                    sponsor_name="AgriSense Labs",
                    discount_percent=5.0,
                    max_points_redeemable=100,
                    stock_qty=35,
                    image_url="https://images.unsplash.com/photo-1523348837708-15d4a09cfac2?auto=format&fit=crop&w=600&q=80",
                ),
            ]
        )

    # Seed Prototype Drones
    if not db.scalar(select(Drone).limit(1)):
        db.add_all(
            [
                Drone(
                    drone_code="DRN-SHV-01",
                    model_name="AgriLift Hexa-5 (Prototype Sim)",
                    base_hub="Shivamogga APMC Hub",
                    battery_percent=96,
                    max_payload_kg=5.0,
                    status="idle",
                    geofence_zone="SHV-GREEN-CORRIDOR",
                    weather_ok=True,
                ),
                Drone(
                    drone_code="DRN-SHV-02",
                    model_name="Malnad Swift-3 (Prototype Sim)",
                    base_hub="Holehonnur AgriPoint",
                    battery_percent=84,
                    max_payload_kg=3.5,
                    status="idle",
                    geofence_zone="SHV-GREEN-CORRIDOR",
                    weather_ok=True,
                ),
                Drone(
                    drone_code="DRN-DVG-03",
                    model_name="Bhadra Cargo-5 (Prototype Sim)",
                    base_hub="Bhadravati Hub",
                    battery_percent=41,
                    max_payload_kg=5.0,
                    status="charging",
                    geofence_zone="BDR-GEOFENCE-HOLD",
                    weather_ok=False,
                ),
            ]
        )

    # Seed Default Tax Settings (Admin configurable)
    if not db.scalar(select(TaxSetting).limit(1)):
        db.add_all(
            [
                TaxSetting(category="Vegetables", hsn_code="0702", rate=Decimal("0.00"), exempt=True, notes="Fresh unprocessed vegetables (configurable)"),
                TaxSetting(category="Fruits", hsn_code="0803", rate=Decimal("0.00"), exempt=True, notes="Fresh unprocessed fruits (configurable)"),
                TaxSetting(category="Grains", hsn_code="1006", rate=Decimal("0.00"), exempt=True, notes="Unbranded raw grains (configurable)"),
                TaxSetting(category="Plantation", hsn_code="0802", rate=Decimal("5.00"), exempt=False, notes="Spices / plantation produce (configurable)"),
                TaxSetting(category="Logistics", hsn_code="9965", rate=Decimal("5.00"), exempt=False, notes="Goods transport agency / cold-chain freight"),
                TaxSetting(category="Equipment", hsn_code="8432", rate=Decimal("12.00"), exempt=False, notes="Agri inputs, tools, and crates"),
            ]
        )
        db.flush()

    # Seed Demo Invoices & Schedules (labelled Simulated)
    from app.services.document_service import issue_wallet_topup_receipt

    for wtx in db.scalars(select(WalletTransaction).where(WalletTransaction.tx_type == "topup").limit(3)).all():
        wallet = db.get(Wallet, wtx.wallet_id)
        if wallet:
            issue_wallet_topup_receipt(db, wtx.id, wallet.user_id)

    if not db.scalar(select(ReportSchedule).limit(1)):
        if farmer:
            db.add(ReportSchedule(user_id=farmer.id, report_type="farmer_sales", frequency="monthly", delivery="in_app", is_active=True))
        buyer1 = users_by_mobile.get("9845000002")
        if buyer1:
            db.add(ReportSchedule(user_id=buyer1.id, report_type="buyer_purchases", frequency="monthly", delivery="in_app", is_active=True))
        admin_u = users_by_mobile.get("9845000005")
        if admin_u:
            db.add(ReportSchedule(user_id=admin_u.id, report_type="admin_reconciliation", frequency="daily", delivery="in_app", is_active=True))
            db.add(ReportSchedule(user_id=admin_u.id, report_type="admin_summary", frequency="weekly", delivery="in_app", is_active=True))

    # Seed 22 Scheduled Indian Languages + English capabilities registry
    if not db.scalar(select(LanguageCapability).limit(1)):
        now_ts = datetime.now(timezone.utc)
        langs_seed = [
            ("en", "English", "English", "en-IN", "browser+demo", "browser+demo", "native", "production", now_ts),
            ("kn", "Kannada", "ಕನ್ನಡ", "kn-IN", "browser+demo", "browser+demo", "glossary_llm", "production", now_ts),
            ("hi", "Hindi", "हिन्दी", "hi-IN", "browser+demo", "browser+demo", "glossary_llm", "production", now_ts),
            ("ta", "Tamil", "தமிழ்", "ta-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("te", "Telugu", "తెలుగు", "te-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("ml", "Malayalam", "മലയാളം", "ml-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("mr", "Marathi", "मराठी", "mr-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("bn", "Bengali", "বাংলা", "bn-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("gu", "Gujarati", "ગુજરાતી", "gu-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("pa", "Punjabi", "ਪੰਜਾਬੀ", "pa-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("or", "Odia", "ଓଡ଼ିଆ", "or-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("as", "Assamese", "অসমীয়া", "as-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("ur", "Urdu", "اردو", "ur-IN", "bhashini+browser", "bhashini+browser", "glossary_llm", "beta", None),
            ("ne", "Nepali", "नेपाली", "ne-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("kok", "Konkani", "कोंकणी", "kok-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("mai", "Maithili", "मैथिली", "mai-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("ks", "Kashmiri", "कॉशुर", "ks-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("sd", "Sindhi", "سنڌي", "sd-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("mni", "Manipuri", "মৈতৈলোন্", "mni-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("brx", "Bodo", "बड़ो", "brx-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("doi", "Dogri", "डोगरी", "doi-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("sa", "Sanskrit", "संस्कृतम्", "sa-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
            ("sat", "Santali", "ᱥᱟᱱᱛᱟᱲᱤ", "sat-IN", "bhashini", "bhashini", "glossary_llm", "text_only", None),
        ]
        for code, name, native_name, loc, stt, tts, tr, tier, tested in langs_seed:
            db.add(
                LanguageCapability(
                    code=code,
                    name=name,
                    native_name=native_name,
                    speech_locale=loc,
                    stt_provider=stt,
                    tts_provider=tts,
                    translation_provider=tr,
                    tier=tier,
                    last_tested_at=tested,
                )
            )

    # Seed Multilingual Agri Glossary
    if not db.scalar(select(AgriGlossary).limit(1)):
        glossary_rows = [
            ("kn", "tomato", "Tomato", "ಟೊಮೇಟೊ", "crop"),
            ("hi", "tomato", "Tomato", "टमाटर", "crop"),
            ("ta", "tomato", "Tomato", "தக்காளி", "crop"),
            ("te", "tomato", "Tomato", "టమోటా", "crop"),
            ("mr", "tomato", "Tomato", "टोमॅटो", "crop"),
            ("bn", "tomato", "Tomato", "টমেটো", "crop"),
            ("gu", "tomato", "Tomato", "ટામેટાં", "crop"),
            ("ml", "tomato", "Tomato", "തക്കാളി", "crop"),
            ("pa", "tomato", "Tomato", "ਟਮਾਟਰ", "crop"),
            ("or", "tomato", "Tomato", "ବିଲାତି ବାଇଗଣ", "crop"),
            ("ur", "tomato", "Tomato", "ٹماٹر", "crop"),
            ("kn", "banana", "Banana", "ಬಾಳೆಹಣ್ಣು", "crop"),
            ("hi", "banana", "Banana", "केला", "crop"),
            ("ta", "banana", "Banana", "வாழைப்பழம்", "crop"),
            ("te", "banana", "Banana", "అరటి", "crop"),
            ("kn", "arecanut", "Arecanut", "ಅಡಿಕೆ", "crop"),
            ("hi", "arecanut", "Arecanut", "सुपारी", "crop"),
            ("kn", "onion", "Onion", "ಈರುಳ್ಳಿ", "crop"),
            ("hi", "onion", "Onion", "प्याज", "crop"),
            ("ta", "onion", "Onion", "வெங்காயம்", "crop"),
            ("te", "onion", "Onion", "ఉల్లిపాయ", "crop"),
            ("kn", "shivamogga", "Shivamogga", "ಶಿವಮೊಗ್ಗ", "market"),
            ("hi", "shivamogga", "Shivamogga", "शिवमोग्गा", "market"),
            ("ta", "shivamogga", "Shivamogga", "சிவமொக்கா", "market"),
            ("te", "shivamogga", "Shivamogga", "శివమొగ్గ", "market"),
            ("kn", "kg", "kg", "ಕೆಜಿ", "unit"),
            ("hi", "kg", "kg", "किलो", "unit"),
            ("ta", "kg", "kg", "கிலோ", "unit"),
            ("te", "kg", "kg", "కిలో", "unit"),
        ]
        for lang_code, key, en_term, loc_term, cat in glossary_rows:
            db.add(
                AgriGlossary(
                    language_code=lang_code,
                    term_key=key,
                    canonical_en=en_term,
                    localized_term=loc_term,
                    category=cat,
                )
            )

    if not db.scalar(select(ModelRegistry).limit(1)):
        db.add(
            ModelRegistry(
                model_name="AgriConnect Ridge Price Forecaster",
                version="v1.0.0",
                baseline_mae=1.85,
                model_mae=1.12,
                model_rmse=1.41,
                model_mape=5.4,
                is_promoted=True,
                status="promoted",
                notes="Initial seeded baseline model",
            )
        )

    db.commit()
