"""LangGraph tool-calling agricultural market & logistics advisor."""

import re
from typing import Any, Dict, List, Optional, TypedDict

import httpx
from langgraph.graph import END, StateGraph
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.logistics import Shipment
from app.models.market import Bid, CropListing, ListingStatus, MarketPrice
from app.models.user import BuyerProfile, User, UserRole
from app.services.dispatch import estimate_transport
from app.services.forecasting import forecast_crop_prices
from app.services.reward_service import get_points_balance

CROP_ALIASES = {
    "tomato": ["tomato", "tomatoes", "ಟೊಮೇಟೊ", "ಟೊಮೆಟೊ", "टमाटर"],
    "banana": ["banana", "bananas", "ಬಾಳೆಹಣ್ಣು", "केला"],
    "arecanut": ["arecanut", "areca", "ಅಡಿಕೆ", "सुपारी"],
    "paddy": ["paddy", "rice", "ಭತ್ತ", "धान"],
    "onion": ["onion", "onions", "ಈರುಳ್ಳಿ", "प्याज"],
}

LOCATION_ALIASES = {
    "Shivamogga": ["shivamogga", "shimoga", "ಶಿವಮೊಗ್ಗ", "शिवमोग्गा"],
    "Davanagere": ["davanagere", "ದಾವಣಗೆರೆ", "दावणगेरे"],
    "Bengaluru": ["bengaluru", "bangalore", "ಬೆಂಗಳೂರು", "बेंगलुरु"],
    "Bhadravati": ["bhadravati", "ಭದ್ರಾವತಿ"],
    "Sagara": ["sagara", "ಸಾಗರ"],
}


def detect_language(text: str, preferred: str = "en") -> str:
    if any("\u0c80" <= ch <= "\u0cff" for ch in text):
        return "kn"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    return preferred if preferred in {"en", "kn", "hi"} else "en"


def extract_crop(text: str) -> Optional[str]:
    lowered = text.lower()
    for canonical, aliases in CROP_ALIASES.items():
        if any(alias in lowered for alias in aliases):
            return canonical.capitalize()
    return None


def extract_location(text: str) -> str:
    lowered = text.lower()
    for city, aliases in LOCATION_ALIASES.items():
        if any(alias in lowered for alias in aliases):
            return city
    return "Shivamogga"


def extract_quantity_kg(text: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:kg|ಕಿಲೋ|ಕೆಜಿ|किलो)", text.lower())
    if m:
        return float(m.group(1))
    m_num = re.search(r"\b(\d{2,4})\b", text)
    return float(m_num.group(1)) if m_num else 200.0


# ---------------------------------------------------------------------------
# Seven Grounded Database & ML Tools
# ---------------------------------------------------------------------------
def tool_get_active_bids(db: Session, crop_name: Optional[str], location: Optional[str]) -> List[Dict[str, Any]]:
    stmt = select(CropListing).where(CropListing.status == ListingStatus.ACTIVE)
    if crop_name:
        stmt = stmt.where(CropListing.crop_name.ilike(f"%{crop_name}%"))
    if location:
        stmt = stmt.where(CropListing.location_name.ilike(f"%{location}%"))
    listings = db.scalars(stmt.order_by(desc(CropListing.created_at)).limit(5)).all()
    out: List[Dict[str, Any]] = []
    for lst in listings:
        top_bid = db.scalar(
            select(Bid).where(Bid.listing_id == lst.id).order_by(desc(Bid.amount_per_unit)).limit(1)
        )
        out.append(
            {
                "listing_id": lst.id,
                "crop_name": lst.crop_name,
                "quantity": lst.quantity,
                "unit": lst.unit,
                "location": lst.location_name,
                "minimum_price": lst.minimum_price,
                "highest_bid": top_bid.amount_per_unit if top_bid else lst.current_highest_bid,
                "is_perishable": lst.is_perishable,
            }
        )
    return out


def tool_get_market_prices(db: Session, crop_name: str, origin: str, qty_kg: float) -> List[Dict[str, Any]]:
    rows = db.scalars(
        select(MarketPrice)
        .where(MarketPrice.crop_name.ilike(f"%{crop_name}%"))
        .order_by(desc(MarketPrice.recorded_date))
    ).all()
    latest_by_market: Dict[str, MarketPrice] = {}
    for row in rows:
        if row.market_name not in latest_by_market:
            latest_by_market[row.market_name] = row

    comparisons: List[Dict[str, Any]] = []
    for market_name, row in latest_by_market.items():
        if market_name.lower() == origin.lower():
            transport_per_kg = 0.75
            dist_km = 8.0
        else:
            est = estimate_transport(origin, market_name, qty_kg, "mini_truck", False)
            transport_per_kg = float(est["per_kg_cost"])
            dist_km = float(est["distance_km"])
        net_price = round(row.modal_price - transport_per_kg, 2)
        comparisons.append(
            {
                "market_name": market_name,
                "modal_price": row.modal_price,
                "transport_per_kg": transport_per_kg,
                "distance_km": dist_km,
                "net_price_per_kg": net_price,
                "net_revenue_total": round(net_price * qty_kg, 2),
                "source_label": row.source_label,
                "is_simulated": row.is_simulated,
            }
        )
    comparisons.sort(key=lambda item: item["net_price_per_kg"], reverse=True)
    return comparisons


def tool_forecast_price(db: Session, crop_name: str, market_name: str) -> Dict[str, Any]:
    return forecast_crop_prices(db, crop_name, market_name)


def tool_estimate_transport_cost(pickup: str, delivery: str, weight_kg: float, vehicle_type: str = "refrigerated") -> Dict[str, Any]:
    return estimate_transport(pickup, delivery, weight_kg, vehicle_type, vehicle_type == "refrigerated")


def tool_get_rewards(db: Session, user_id: int) -> Dict[str, Any]:
    return {"user_id": user_id, "points_balance": get_points_balance(db, user_id), "is_loyalty_credit_only": True}


def tool_track_shipment(db: Session, user_id: int) -> List[Dict[str, Any]]:
    shipments = db.scalars(
        select(Shipment).where(Shipment.requester_id == user_id).order_by(desc(Shipment.id)).limit(3)
    ).all()
    return [
        {
            "shipment_id": s.id,
            "product": s.product_summary,
            "route": f"{s.pickup_address} → {s.delivery_address}",
            "status": s.status.value,
            "estimated_charge": s.estimated_charge,
        }
        for s in shipments
    ]


def tool_recommend_buyers(db: Session, district: str) -> List[Dict[str, Any]]:
    buyers = db.scalars(
        select(User).where(User.role == UserRole.BUYER, User.is_active.is_(True)).limit(5)
    ).all()
    out = []
    for buyer in buyers:
        bp = db.scalar(select(BuyerProfile).where(BuyerProfile.user_id == buyer.id))
        out.append(
            {
                "buyer_id": buyer.id,
                "name": bp.business_name if bp else buyer.full_name,
                "city": bp.city if bp else district,
                "kyc_status": bp.kyc_status if bp else "pending",
            }
        )
    return out


# ---------------------------------------------------------------------------
# LangGraph State & Execution
# ---------------------------------------------------------------------------
class AgentState(TypedDict):
    query: str
    language: str
    user_id: int
    crop_name: Optional[str]
    location: str
    quantity_kg: float
    tool_outputs: Dict[str, Any]
    answer: str
    used_llm: bool


def _format_grounded_fallback(state: AgentState) -> str:
    lang = state["language"]
    crop = state["crop_name"]
    loc = state["location"]
    qty = state["quantity_kg"]
    tools = state["tool_outputs"]

    markets = tools.get("market_prices", [])
    bids = tools.get("active_bids", [])
    forecast = tools.get("forecast", {})
    rewards = tools.get("rewards", {})
    shipments = tools.get("shipments", [])
    buyers = tools.get("buyers", [])

    if "reward" in state["query"].lower() or "point" in state["query"].lower() or "ಬಹುಮಾನ" in state["query"]:
        pts = rewards.get("points_balance", 0)
        if lang == "kn":
            return f"ನಿಮ್ಮ ಪ್ರಸ್ತುತ ಲಾಯಲ್ಟಿ ಪಾಯಿಂಟ್ಸ್ ಬ್ಯಾಲೆನ್ಸ್: {pts} pts. ಇವುಗಳನ್ನು ಉಪಕರಣ ಮಳಿಗೆಯಲ್ಲಿ ಬೀಜ/ರಸಗೊಬ್ಬರ ರಿಯಾಯಿತಿಗೆ ಬಳಸಬಹುದು (ನಗದು ಅಲ್ಲ)."
        if lang == "hi":
            return f"आपका वर्तमान लॉयल्टी पॉइंट्स बैलेंस {pts} pts है। इन्हें उपकरण स्टोर में छूट के लिए रिडीम किया जा सकता है।"
        return f"Your current loyalty balance is {pts} pts (redeemable in the Equipment Store; non-cash credits)."

    if ("track" in state["query"].lower() or "shipment" in state["query"].lower() or "ಸಾಗಣೆ" in state["query"]) and shipments:
        latest = shipments[0]
        if lang == "kn":
            return f"ಇತ್ತೀಚಿನ ಸಾಗಣೆ #{latest['shipment_id']} ({latest['route']}) ಸ್ಥಿತಿ: {latest['status']}."
        return f"Latest shipment #{latest['shipment_id']} ({latest['route']}) status is '{latest['status']}' (est. ₹{latest['estimated_charge']})."

    if not crop:
        if lang == "kn":
            return "ದಯವಿಟ್ಟು ಬೆಳೆಯ ಹೆಸರನ್ನು ತಿಳಿಸಿ (ಉದಾ: ಟೊಮೇಟೊ, ಬಾಳೆಹಣ್ಣು, ಅಡಿಕೆ). ನಾನು ಲೈವ್ ಬಿಡ್‌ಗಳು ಮತ್ತು ಮಾರುಕಟ್ಟೆ ನಿವ್ವಳ ಬೆಲೆಗಳನ್ನು ಹೋಲಿಸಿ ಉತ್ತಮ ಆಯ್ಕೆ ತಿಳಿಸುತ್ತೇನೆ."
        if lang == "hi":
            return "कृपया फसल का नाम बताएं (जैसे टमाटर, केला, सुपारी) ताकि मैं लाइव बोलियों और मंडी शुद्ध मूल्य की तुलना कर सकूं।"
        return "Please specify a crop (e.g., Tomato, Banana, Arecanut) so I can compare live bids and net mandi prices after transport."

    if not markets and not bids:
        if lang == "kn":
            return f"{crop} ಗಾಗಿ ಪ್ರಸ್ತುತ ಲೈವ್ ಬಿಡ್‌ಗಳು ಅಥವಾ ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ಡೇಟಾ ಲಭ್ಯವಿಲ್ಲ."
        if lang == "hi":
            return f"{crop} के लिए अभी कोई लाइव बोली या मंडी मूल्य डेटा उपलब्ध नहीं है।"
        return f"No live bids or market price records are currently available for {crop} in the database."

    best_mkt = markets[0] if markets else None
    best_bid = max((b["highest_bid"] or b["minimum_price"] for b in bids), default=None)
    trend = forecast.get("trend", "stable")
    next_wk = forecast.get("forecast", [{}])[0].get("predicted_price") if forecast.get("forecast") else None

    if lang == "kn":
        parts = [f"{loc} ನಲ್ಲಿ {qty:g} kg {crop} ಮಾರಾಟ ವಿಶ್ಲೇಷಣೆ (ಡೇಟಾ ಆಧಾರಿತ):"]
        if markets:
            summary = ", ".join(
                f"{m['market_name']}: ₹{m['modal_price']}/kg (ಸಾಗಣೆ ನಂತರ ನಿವ್ವಳ ₹{m['net_price_per_kg']}/kg)"
                for m in markets[:3]
            )
            parts.append(f"• ಮಾರುಕಟ್ಟೆ ಹೋಲಿಕೆ ({markets[0]['source_label']}): {summary}.")
        if best_bid is not None:
            parts.append(f"• ಸಕ್ರಿಯ ಲೈವ್ ಬಿಡ್: ಗರಿಷ್ಠ ₹{best_bid}/kg.")
        if best_mkt:
            if best_bid is not None and best_bid >= best_mkt["net_price_per_kg"]:
                parts.append(
                    f"• ಶಿಫಾರಸು: ಲೈವ್ ಬಿಡ್ (₹{best_bid}/kg) ಉತ್ತಮವಾಗಿದೆ — ಇದು {best_mkt['market_name']} ನಿವ್ವಳ ಬೆಲೆ (₹{best_mkt['net_price_per_kg']}/kg) ಗಿಂತ ಹೆಚ್ಚಿದೆ."
                )
            else:
                parts.append(
                    f"• ಶಿಫಾರಸು: {best_mkt['market_name']} ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ನಿವ್ವಳ ಆದಾಯ ಸುಮಾರು ₹{best_mkt['net_revenue_total']} (₹{best_mkt['net_price_per_kg']}/kg) ಉತ್ತಮವಾಗಿದೆ."
                )
        if next_wk:
            parts.append(f"• ಮುಂದಿನ ವಾರದ ಅಂದಾಜು (scikit-learn): ₹{next_wk}/kg ({trend}).")
        return "\n".join(parts)

    if lang == "hi":
        parts = [f"{loc} से {qty:g} kg {crop} के लिए डेटा-आधारित तुलना:"]
        if markets:
            summary = ", ".join(
                f"{m['market_name']}: ₹{m['modal_price']}/kg (परिवहन बाद शुद्ध ₹{m['net_price_per_kg']}/kg)"
                for m in markets[:3]
            )
            parts.append(f"• मंडी तुलना ({markets[0]['source_label']}): {summary}.")
        if best_bid is not None:
            parts.append(f"• सक्रिय लाइव बोली: उच्चतम ₹{best_bid}/kg.")
        if best_mkt:
            if best_bid is not None and best_bid >= best_mkt["net_price_per_kg"]:
                parts.append(
                    f"• सुझाव: लाइव बोली (₹{best_bid}/kg) सर्वोत्तम है — यह {best_mkt['market_name']} के शुद्ध मूल्य (₹{best_mkt['net_price_per_kg']}/kg) से अधिक है।"
                )
            else:
                parts.append(
                    f"• सुझाव: {best_mkt['market_name']} में परिवहन के बाद शुद्ध लाभ ₹{best_mkt['net_revenue_total']} (₹{best_mkt['net_price_per_kg']}/kg) सर्वोत्तम है।"
                )
        return "\n".join(parts)

    parts = [f"Net selling analysis for {qty:g} kg {crop} from {loc} (grounded in live DB & ML tools):"]
    if markets:
        summary = " | ".join(
            f"{m['market_name']}: ₹{m['modal_price']}/kg gross → ₹{m['net_price_per_kg']}/kg net after ₹{m['transport_per_kg']}/kg freight"
            for m in markets[:3]
        )
        parts.append(f"• Mandi Comparison ({markets[0]['source_label']}): {summary}")
    if best_bid is not None:
        parts.append(f"• Live Platform Bids: Highest active bid is ₹{best_bid}/kg across {len(bids)} listing(s).")
    if best_mkt:
        winner = (
            f"Live Bid (₹{best_bid}/kg)"
            if best_bid is not None and best_bid >= best_mkt["net_price_per_kg"]
            else f"{best_mkt['market_name']} net ₹{best_mkt['net_price_per_kg']}/kg (est. ₹{best_mkt['net_revenue_total']} total)"
        )
        parts.append(f"• Best Net Option: {winner}.")
    if next_wk:
        parts.append(f"• 4-Week scikit-learn Forecast: {trend} trend, next week projected ₹{next_wk}/kg.")
    if buyers:
        parts.append(f"• Verified Buyers Ready: {', '.join(b['name'] for b in buyers[:2])}.")
    return "\n".join(parts)


async def _try_external_llm(state: AgentState) -> Optional[str]:
    settings = get_settings()
    system_prompt = (
        "You are AgriConnect AI for farmers and buyers in Karnataka. "
        "CRITICAL: Use ONLY numbers and entities from TOOL_DATA JSON. NEVER invent prices, bids, or distances. "
        "If data is missing, say so. Reply strictly in language code: "
        f"{state['language']} (kn=Kannada, hi=Hindi, en=English)."
    )
    user_prompt = f"User query: {state['query']}\nTOOL_DATA: {state['tool_outputs']}"

    if settings.LLM_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.GEMINI_API_KEY}"
        payload = {"contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}]}
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(url, json=payload)
                if r.status_code == 200:
                    data = r.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            return None

    if settings.LLM_PROVIDER == "anthropic" and settings.ANTHROPIC_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": settings.ANTHROPIC_API_KEY,
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": "claude-3-5-haiku-latest",
                        "max_tokens": 450,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_prompt}],
                    },
                )
                if r.status_code == 200:
                    return r.json()["content"][0]["text"]
        except Exception:
            return None

    return None


async def run_agriconnect_agent(
    db: Session,
    user_id: int,
    query: str,
    preferred_language: str = "en",
) -> Dict[str, Any]:
    """Execute the 2-node LangGraph pipeline: gather live tools -> synthesize grounded reply."""

    def gather_tools_node(state: AgentState) -> AgentState:
        crop = extract_crop(state["query"])
        loc = extract_location(state["query"])
        qty = extract_quantity_kg(state["query"])
        tools: Dict[str, Any] = {
            "rewards": tool_get_rewards(db, state["user_id"]),
            "shipments": tool_track_shipment(db, state["user_id"]),
            "buyers": tool_recommend_buyers(db, loc),
        }
        if crop:
            tools["active_bids"] = tool_get_active_bids(db, crop, None)
            tools["market_prices"] = tool_get_market_prices(db, crop, loc, qty)
            tools["forecast"] = tool_forecast_price(db, crop, loc)
            tools["transport_sample"] = tool_estimate_transport_cost(loc, "Bengaluru", qty, "refrigerated")
        else:
            tools["active_bids"] = tool_get_active_bids(db, None, loc)
            tools["market_prices"] = []
        return {
            **state,
            "crop_name": crop,
            "location": loc,
            "quantity_kg": qty,
            "tool_outputs": tools,
        }

    async def synthesize_node(state: AgentState) -> AgentState:
        llm_reply = await _try_external_llm(state)
        if llm_reply:
            return {**state, "answer": llm_reply, "used_llm": True}
        return {**state, "answer": _format_grounded_fallback(state), "used_llm": False}

    graph = StateGraph(AgentState)
    graph.add_node("gather_tools", gather_tools_node)
    graph.add_node("synthesize", synthesize_node)
    graph.set_entry_point("gather_tools")
    graph.add_edge("gather_tools", "synthesize")
    graph.add_edge("synthesize", END)
    compiled = graph.compile()

    lang = detect_language(query, preferred_language)
    initial_state: AgentState = {
        "query": query,
        "language": lang,
        "user_id": user_id,
        "crop_name": None,
        "location": "Shivamogga",
        "quantity_kg": 200.0,
        "tool_outputs": {},
        "answer": "",
        "used_llm": False,
    }
    final_state = await compiled.ainvoke(initial_state)
    return {
        "answer": final_state["answer"],
        "language": final_state["language"],
        "detected_crop": final_state["crop_name"],
        "detected_location": final_state["location"],
        "quantity_kg": final_state["quantity_kg"],
        "used_external_llm": final_state["used_llm"],
        "tool_evidence": final_state["tool_outputs"],
    }
