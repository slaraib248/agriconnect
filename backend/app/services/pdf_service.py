"""Branded multilingual ReportLab PDF generator for invoices, receipts, credit notes, and vouchers."""

from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.core.config import get_settings

FOREST_GREEN = colors.HexColor("#16452d")
SIDEBAR_GREEN = colors.HexColor("#14392a")
EMERALD = colors.HexColor("#2e8b57")
MARIGOLD_GOLD = colors.HexColor("#d99a1e")
IVORY_CARD = colors.HexColor("#fffef9")
WARM_BG = colors.HexColor("#f3efe0")
INK = colors.HexColor("#1c2b1f")
MUTED = colors.HexColor("#667060")
BORDER = colors.HexColor("#e3dac0")
DANGER = colors.HexColor("#b23a2b")

_FONTS_REGISTERED = False

DOC_TITLES: Dict[str, Dict[str, str]] = {
    "INV": {"en": "TAX / SALES INVOICE", "kn": "ಮಾರಾಟ ಇನ್‌ವಾಯ್ಸ್", "hi": "बिक्री चालान"},
    "PINV": {"en": "APMC PURCHASE INVOICE", "kn": "APMC ಖರೀದಿ ಇನ್‌ವಾಯ್ಸ್", "hi": "APMC खरीद चालान"},
    "RCP": {"en": "PAYMENT RECEIPT", "kn": "ಪಾವತಿ ರಸೀದಿ", "hi": "भुगतान रसीद"},
    "ADV": {"en": "EARLY-ORDER ADVANCE RECEIPT", "kn": "ಮುಂಗಡ ಆರ್ಡರ್ ರಸೀದಿ", "hi": "अर्ली ऑर्डर अग्रिम रसीद"},
    "CN": {"en": "CREDIT NOTE & REFUND ADVICE", "kn": "ಕ್ರೆಡಿಟ್ ನೋಟ್ ಮತ್ತು ಮರುಪಾವತಿ", "hi": "क्रेडिट नोट एवं रिफंड"},
    "TOP": {"en": "WALLET TOP-UP RECEIPT", "kn": "ವ್ಯಾಲೆಟ್ ಟಾಪ್-ಅಪ್ ರಸೀದಿ", "hi": "वॉलेट टॉप-अप रसीद"},
    "FRT": {"en": "FREIGHT / LOGISTICS INVOICE", "kn": "ಸಾರಿಗೆ / ಲಾಜಿಸ್ಟಿಕ್ಸ್ ಇನ್‌ವಾಯ್ಸ್", "hi": "परिवहन / लॉजिस्टिक्स चालान"},
    "TAX": {"en": "EQUIPMENT STORE TAX INVOICE", "kn": "ಉಪಕರಣ ಮಳಿಗೆ ತೆರಿಗೆ ಇನ್‌ವಾಯ್ಸ್", "hi": "उपकरण स्टोर कर चालान"},
    "VCH": {"en": "LOYALTY REDEMPTION VOUCHER", "kn": "ಲಾಯಲ್ಟಿ ರಿಡೆಂಪ್ಶನ್ ವೋಚರ್", "hi": "लॉयल्टी रिडेम्पशन वाउचर"},
}

LABELS: Dict[str, Dict[str, str]] = {
    "en": {
        "seller": "Issued By (Seller / Issuer)",
        "buyer": "Billed To (Recipient)",
        "doc_no": "Document No",
        "issued_at": "Issued Date",
        "fy": "Financial Year",
        "payment": "Payment",
        "desc": "Description & HSN",
        "qty": "Qty",
        "rate": "Rate",
        "tax": "Tax",
        "amount": "Amount (INR)",
        "subtotal": "Subtotal",
        "discount": "Discount",
        "fee": "Platform Fee",
        "advance": "Less: Advance Adjusted",
        "round_off": "Round Off",
        "grand_total": "Grand Total",
        "words": "Amount in Words",
        "verify": "Scan QR or open verification URL to confirm SHA-256 authenticity:",
        "terms": "Terms: Farmer marketplace platform fee is INR 0.00. Loyalty points are non-cash store credits.",
    },
    "kn": {
        "seller": "ವಿತರಕರು (ಮಾರಾಟಗಾರರು)",
        "buyer": "ಗ್ರಾಹಕರು (ಸ್ವೀಕರಿಸುವವರು)",
        "doc_no": "ದಾಖಲೆ ಸಂಖ್ಯೆ",
        "issued_at": "ದಿನಾಂಕ",
        "fy": "ಆರ್ಥಿಕ ವರ್ಷ",
        "payment": "ಪಾವತಿ ವಿಧಾನ",
        "desc": "ವಿವರ ಮತ್ತು HSN",
        "qty": "ಪ್ರಮಾಣ",
        "rate": "ದರ",
        "tax": "ತೆರಿಗೆ",
        "amount": "ಮೊತ್ತ (INR)",
        "subtotal": "ಉಪಮೊತ್ತ",
        "discount": "ರಿಯಾಯಿತಿ",
        "fee": "ವೇದಿಕೆ ಶುಲ್ಕ",
        "advance": "ಕಳೆದ ಮುಂಗಡ ಪಾವತಿ",
        "round_off": "ರೌಂಡ್ ಆಫ್",
        "grand_total": "ಒಟ್ಟು ಮೊತ್ತ",
        "words": "ಅಕ್ಷರಗಳಲ್ಲಿ ಮೊತ್ತ",
        "verify": "SHA-256 ದೃಢೀಕರಣಕ್ಕಾಗಿ QR ಸ್ಕ್ಯಾನ್ ಮಾಡಿ ಅಥವಾ ಲಿಂಕ್ ತೆರೆಯಿರಿ:",
        "terms": "ನಿಯಮಗಳು: ರೈತರಿಗೆ ಮಾರುಕಟ್ಟೆ ಶುಲ್ಕ ₹0.00. ಲಾಯಲ್ಟಿ ಪಾಯಿಂಟ್ಸ್ ನಗದು ಅಲ್ಲ.",
    },
    "hi": {
        "seller": "विक्रेता / जारीकर्ता",
        "buyer": "खरीदार / प्राप्तकर्ता",
        "doc_no": "दस्तावेज़ संख्या",
        "issued_at": "जारी तिथि",
        "fy": "वित्तीय वर्ष",
        "payment": "भुगतान विधि",
        "desc": "विवरण एवं HSN",
        "qty": "मात्रा",
        "rate": "दर",
        "tax": "कर",
        "amount": "राशि (INR)",
        "subtotal": "उप-योग",
        "discount": "छूट",
        "fee": "प्लेटफ़ॉर्म शुल्क",
        "advance": "घटाएं: समायोजित अग्रिम",
        "round_off": "राउंड ऑफ",
        "grand_total": "कुल राशि",
        "words": "शब्दों में राशि",
        "verify": "SHA-256 प्रामाणिकता जांच के लिए QR स्कैन करें या लिंक खोलें:",
        "terms": "शर्तें: किसानों के लिए प्लेटफ़ॉर्म शुल्क ₹0.00 है। लॉयल्टी पॉइंट्स नकद नहीं हैं।",
    },
}


def ensure_fonts_registered() -> Dict[str, str]:
    """Register bundled Noto Sans, Kannada, and Devanagari TTF fonts cleanly."""
    global _FONTS_REGISTERED
    font_dir = get_settings().resolved_font_dir
    mapping = {
        "en": "Helvetica",
        "kn": "Helvetica",
        "hi": "Helvetica",
    }
    candidates = {
        "NotoSans": font_dir / "NotoSans-Regular.ttf",
        "NotoKn": font_dir / "NotoSansKannada-Regular.ttf",
        "NotoHi": font_dir / "NotoSansDevanagari-Regular.ttf",
    }
    if not _FONTS_REGISTERED:
        for reg_name, path in candidates.items():
            if path.exists():
                try:
                    pdfmetrics.registerFont(TTFont(reg_name, str(path)))
                except Exception:
                    pass
        _FONTS_REGISTERED = True

    if (font_dir / "NotoSans-Regular.ttf").exists():
        mapping["en"] = "NotoSans"
    if (font_dir / "NotoSansKannada-Regular.ttf").exists():
        mapping["kn"] = "NotoKn"
    if (font_dir / "NotoSansDevanagari-Regular.ttf").exists():
        mapping["hi"] = "NotoHi"
    return mapping


def _build_qr_image(payload: str) -> ImageReader:
    qr = qrcode.QRCode(version=1, box_size=4, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#16452d", back_color="#fffef9")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _pick_font(text: str, fonts: Dict[str, str], default_lang: str = "en") -> str:
    if any("\u0c80" <= ch <= "\u0cff" for ch in text):
        return fonts["kn"]
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return fonts["hi"]
    return fonts.get(default_lang, fonts["en"])


def render_document_pdf(doc_data: Dict[str, Any], lang: str = "en") -> Path:
    """Render an immutable branded PDF into STORAGE_DIR and return its relative path."""
    settings = get_settings()
    fonts = ensure_fonts_registered()

    is_bilingual = lang == "bilingual"
    primary_lang = doc_data.get("language", "en")
    if primary_lang not in {"en", "kn", "hi"}:
        primary_lang = "en"
    if lang in {"en", "kn", "hi"}:
        primary_lang = lang

    lbl = LABELS[primary_lang if not is_bilingual else "en"]
    reg_lang = doc_data.get("language", "kn")
    if reg_lang not in {"kn", "hi"}:
        reg_lang = "kn"
    reg_lbl = LABELS[reg_lang]

    fy = str(doc_data["financial_year"])
    safe_no = str(doc_data["number"]).replace("/", "_")
    suffix = f"_{lang}" if lang != doc_data.get("language", "en") else ""
    rel_path = Path("documents") / fy / f"{safe_no}{suffix}.pdf"
    abs_path = settings.resolved_storage_dir / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)

    c = canvas.Canvas(str(abs_path), pagesize=A4)
    width, height = A4

    # Header Banner
    c.setFillColor(FOREST_GREEN)
    c.rect(0, height - 92, width, 92, fill=1, stroke=0)
    c.setFillColor(MARIGOLD_GOLD)
    c.rect(0, height - 96, width, 4, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont(fonts["en"], 20)
    c.drawString(36, height - 42, "AgriConnect AI")
    c.setFont(fonts["en"], 9)
    c.setFillColor(MARIGOLD_GOLD)
    c.drawString(36, height - 58, "From Farm to Market, Smarter and Faster • JNNCE Shivamogga")

    title_map = DOC_TITLES.get(doc_data["doc_type"], DOC_TITLES["INV"])
    c.setFillColor(colors.white)
    c.setFont(fonts[primary_lang], 13)
    c.drawRightString(width - 36, height - 40, title_map.get(primary_lang, title_map["en"]))
    if is_bilingual or primary_lang != "en":
        c.setFont(fonts[reg_lang] if is_bilingual else fonts["en"], 9)
        sub_title = title_map[reg_lang] if is_bilingual else title_map["en"]
        c.drawRightString(width - 36, height - 56, sub_title)

    # Sandbox Stamp
    if settings.DOCUMENT_SANDBOX_STAMP or doc_data.get("is_simulated", True):
        c.saveState()
        c.setFillColor(DANGER)
        c.setStrokeColor(DANGER)
        c.roundRect(width - 258, height - 86, 222, 18, 4, fill=0, stroke=1)
        c.setFont(fonts["en"], 7.5)
        c.drawCentredString(width - 147, height - 80, "SANDBOX / DEMO – NOT A TAX DOCUMENT")
        c.restoreState()

    y = height - 122

    # Metadata & Party Cards
    c.setFillColor(IVORY_CARD)
    c.setStrokeColor(BORDER)
    c.roundRect(36, y - 56, width - 72, 62, 6, fill=1, stroke=1)
    c.setFillColor(INK)
    c.setFont(fonts[primary_lang], 9)
    c.drawString(48, y - 14, f"{lbl['doc_no']}: {doc_data['number']}")
    c.drawString(48, y - 30, f"{lbl['issued_at']}: {doc_data['issued_at'][:19].replace('T', ' ')} UTC")
    c.drawString(48, y - 46, f"{lbl['fy']}: {doc_data['financial_year']}   |   Status: {doc_data['status'].upper()}")

    meta = doc_data.get("metadata_json") or {}
    c.drawRightString(width - 48, y - 14, f"{lbl['payment']}: {meta.get('payment_method', 'wallet')} ({meta.get('payment_status', 'completed')})")
    refs = []
    if doc_data.get("transaction_id"):
        refs.append(f"TX #{doc_data['transaction_id']}")
    if doc_data.get("bid_id") or meta.get("bid_id"):
        refs.append(f"Bid #{doc_data.get('bid_id') or meta.get('bid_id')}")
    if doc_data.get("listing_id") or meta.get("listing_id"):
        refs.append(f"Lot #{doc_data.get('listing_id') or meta.get('listing_id')}")
    if doc_data.get("shipment_id"):
        refs.append(f"Ship #{doc_data['shipment_id']}")
    if doc_data.get("early_order_id"):
        refs.append(f"EO #{doc_data['early_order_id']}")
    if doc_data.get("order_id"):
        refs.append(f"Order #{doc_data['order_id']}")
    c.drawRightString(width - 48, y - 30, " • ".join(refs) or f"Event #{doc_data.get('event_id', '')}")
    if doc_data.get("parent_number"):
        c.drawRightString(width - 48, y - 46, f"Ref Parent: {doc_data['parent_number']}")

    y -= 76

    # Two Party Boxes
    box_w = (width - 84) / 2
    for idx, (heading, party) in enumerate([
        (f"{lbl['seller']}" + (f" / {reg_lbl['seller']}" if is_bilingual else ""), doc_data["issuer"]),
        (f"{lbl['buyer']}" + (f" / {reg_lbl['buyer']}" if is_bilingual else ""), doc_data["recipient"]),
    ]):
        x = 36 + idx * (box_w + 12)
        c.setFillColor(WARM_BG)
        c.setStrokeColor(BORDER)
        c.roundRect(x, y - 78, box_w, 80, 6, fill=1, stroke=1)
        c.setFillColor(FOREST_GREEN)
        c.setFont(_pick_font(heading, fonts, primary_lang), 8.5)
        c.drawString(x + 10, y - 14, heading)
        c.setFillColor(INK)
        c.setFont(_pick_font(party["name"], fonts, primary_lang), 10)
        c.drawString(x + 10, y - 30, party["name"][:38])
        c.setFont(fonts["en"], 8.5)
        c.setFillColor(MUTED)
        c.drawString(x + 10, y - 44, f"Role: {party['role']} • Mobile: {party['mobile']}")
        c.drawString(x + 10, y - 57, f"Address: {party.get('address', 'Shivamogga, Karnataka')[:40]}")
        c.drawString(x + 10, y - 70, f"GSTIN/PAN: {party.get('gstin') or 'Not Provided'}")

    y -= 100

    # Items Table Header
    c.setFillColor(SIDEBAR_GREEN)
    c.rect(36, y - 22, width - 72, 22, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(fonts[primary_lang], 8.5)
    c.drawString(44, y - 15, lbl["desc"])
    c.drawRightString(320, y - 15, lbl["qty"])
    c.drawRightString(385, y - 15, lbl["rate"])
    c.drawRightString(445, y - 15, lbl["tax"])
    c.drawRightString(width - 44, y - 15, lbl["amount"])
    y -= 24

    items: List[Dict[str, Any]] = doc_data.get("items", [])
    for item in items:
        c.setFillColor(IVORY_CARD)
        c.setStrokeColor(BORDER)
        c.rect(36, y - 24, width - 72, 24, fill=1, stroke=1)
        desc_txt = f"{item['description']} (HSN: {item['hsn_code']})"
        c.setFillColor(INK)
        c.setFont(_pick_font(desc_txt, fonts, primary_lang), 8.5)
        c.drawString(44, y - 16, desc_txt[:46])
        c.setFont(fonts["en"], 8.5)
        c.drawRightString(320, y - 16, f"{item['qty']} {item['unit']}")
        c.drawRightString(385, y - 16, f"{item['rate']}")
        c.drawRightString(445, y - 16, f"{item['tax_rate']}%")
        c.drawRightString(width - 44, y - 16, f"{item['amount']}")
        y -= 24

    if is_bilingual:
        c.setFillColor(MUTED)
        c.setFont(fonts[reg_lang], 8)
        c.drawString(44, y - 14, f"{reg_lbl['desc']} | {reg_lbl['qty']} | {reg_lbl['rate']} | {reg_lbl['tax']} | {reg_lbl['amount']}")
        y -= 18

    y -= 14

    # Totals Panel
    totals_rows = [
        (lbl["subtotal"], f"INR {doc_data['subtotal']}"),
        (lbl["discount"], f"- INR {doc_data['discount']}"),
        (lbl["fee"], f"INR {doc_data['fee']}"),
        ("Tax Total", f"INR {doc_data['tax_total']}"),
    ]
    if float(doc_data.get("advance_adjusted", "0")) > 0:
        totals_rows.append((lbl["advance"], f"- INR {doc_data['advance_adjusted']}"))
    totals_rows.append((lbl["round_off"], f"INR {doc_data['round_off']}"))

    tx_x = width - 250
    for label_txt, val_txt in totals_rows:
        c.setFillColor(MUTED)
        c.setFont(fonts[primary_lang], 8.5)
        c.drawString(tx_x, y, label_txt)
        c.setFillColor(INK)
        c.setFont(fonts["en"], 8.5)
        c.drawRightString(width - 44, y, val_txt)
        y -= 15

    c.setFillColor(FOREST_GREEN)
    c.rect(tx_x - 8, y - 18, 214, 22, fill=1, stroke=0)
    c.setFillColor(MARIGOLD_GOLD)
    c.setFont(fonts[primary_lang], 10)
    c.drawString(tx_x, y - 11, lbl["grand_total"])
    c.setFillColor(colors.white)
    c.setFont(fonts["en"], 10)
    c.drawRightString(width - 44, y - 11, f"INR {doc_data['grand_total']}")

    # Amount in words on left side
    c.setFillColor(INK)
    c.setFont(fonts[primary_lang], 8.5)
    c.drawString(36, y + 40, f"{lbl['words']}:")
    c.setFont(fonts["en"], 8.5)
    c.drawString(36, y + 26, str(meta.get("amount_in_words", ""))[:65])

    # QR Verification & SHA-256 Block
    y_qr = 105
    c.setFillColor(WARM_BG)
    c.setStrokeColor(BORDER)
    c.roundRect(36, y_qr, width - 72, 92, 6, fill=1, stroke=1)
    qr_img = _build_qr_image(doc_data["qr_payload"])
    c.drawImage(qr_img, 46, y_qr + 8, width=76, height=76)

    c.setFillColor(FOREST_GREEN)
    c.setFont(fonts[primary_lang], 9)
    c.drawString(134, y_qr + 68, lbl["verify"])
    c.setFillColor(INK)
    c.setFont(fonts["en"], 8.5)
    c.drawString(134, y_qr + 52, f"Verify URL: {doc_data['qr_payload']}")
    c.setFillColor(MUTED)
    c.setFont(fonts["en"], 7.5)
    c.drawString(134, y_qr + 36, f"SHA-256: {doc_data['sha256']}")
    c.setFont(fonts[primary_lang], 7.5)
    c.drawString(134, y_qr + 18, lbl["terms"])

    # Footer
    c.setFillColor(FOREST_GREEN)
    c.rect(0, 0, width, 34, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(fonts["en"], 8)
    c.drawString(36, 13, "AgriConnect AI • Immutable Automated Document • Direct Farm-to-Market Platform")
    c.setFillColor(MARIGOLD_GOLD)
    c.drawRightString(width - 36, 13, doc_data["number"])

    c.showPage()
    c.save()
    return rel_path
