"""FastAPI backend for Jyoti (JyotishGPT)."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import available_timezones

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
REPO_ROOT = BACKEND_DIR.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import astro_agent  # noqa: E402
import chart as chart_mod  # noqa: E402
import cities as cities_mod  # noqa: E402
import db as db_mod  # noqa: E402
import emailer  # noqa: E402
import llm as llm_mod  # noqa: E402
import places as places_mod  # noqa: E402
import report  # noqa: E402
import rules as rules_mod  # noqa: E402
import schemas  # noqa: E402
import security  # noqa: E402
import shop as shop_mod  # noqa: E402
import state_store  # noqa: E402
from config import get_settings  # noqa: E402

TOPIC_EXAMPLES = {
    "en": {
        "career": ["Will my career be stable?", "Is a change of job likely?", "Is this the right time for a career move?"],
        "relationships": ["When will my marriage happen?", "What is my partner like?"],
        "home": ["How does my home life look?", "Will my family be supportive?"],
        "travel": ["Will I travel abroad?", "Is relocation favoured?"],
        "money": ["What does my money outlook look like?", "Will my savings grow?"],
        "personality": ["What are my strengths?", "What is my nature?"],
        "education": ["Will I do well in my studies?", "Is a course favourable for me?"],
        "children": ["Will I have children?", "How will my kids do?"],
        "friends": ["Who are my real friends?", "How is my social life?"],
        "spirituality": ["What is my spiritual path?", "What is my purpose?"],
        "change": ["Should I switch jobs?", "Are big changes coming?"],
        "communication": ["How is my speaking style?", "How do I communicate best?"],
    },
    "hi": {
        "career": ["मेरा करियर कैसा रहेगा?", "क्या नौकरी में बदलाव के योग हैं?", "क्या करियर में बदलाव का यह सही समय है?"],
        "relationships": ["मेरे रिश्तों और विवाह के बारे में क्या संकेत हैं?", "मेरा जीवनसाथी कैसा होगा?"],
        "home": ["मेरा घर और पारिवारिक जीवन कैसा रहेगा?", "क्या परिवार का सहयोग मिलेगा?"],
        "travel": ["क्या मेरी विदेश यात्रा के योग हैं?", "क्या स्थान परिवर्तन अनुकूल है?"],
        "money": ["मेरी आर्थिक स्थिति कैसी दिखती है?", "क्या मेरी बचत बढ़ेगी?"],
        "personality": ["मेरी ताकत और खूबियाँ क्या हैं?", "मेरा स्वभाव कैसा है?"],
        "education": ["मेरी पढ़ाई कैसी रहेगी?", "क्या नया कोर्स करना अनुकूल है?"],
        "children": ["संतान के बारे में क्या संकेत हैं?", "रचनात्मक कार्यों में सफलता कैसी रहेगी?"],
        "friends": ["मेरे सच्चे मित्र कौन हैं?", "मेरा सामाजिक जीवन कैसा रहेगा?"],
        "spirituality": ["मेरा आध्यात्मिक मार्ग क्या है?", "मेरे जीवन का उद्देश्य क्या है?"],
        "change": ["क्या मुझे नौकरी बदलनी चाहिए?", "क्या बड़े बदलाव आ रहे हैं?"],
        "communication": ["मेरी संवाद शैली कैसी है?", "मैं सबसे अच्छा संवाद कैसे कर सकता हूँ?"],
    },
}

TOPIC_META = {
    "career": ("Career", "करियर", "briefcase"),
    "relationships": ("Relationships", "रिश्ते", "heart"),
    "home": ("Home & Family", "घर और परिवार", "home"),
    "travel": ("Travel", "यात्रा", "compass"),
    "money": ("Money", "धन", "coins"),
    "personality": ("Personality", "व्यक्तित्व", "sparkles"),
    "education": ("Education", "शिक्षा", "book"),
    "children": ("Children", "संतान", "star"),
    "friends": ("Friends", "मित्र", "users"),
    "spirituality": ("Spirituality", "आध्यात्म", "flame"),
    "change": ("Change", "बदलाव", "refresh"),
    "communication": ("Communication", "संवाद", "message"),
}

RAASHI_META = [
    ("Aries", "Mesha", "मेष"),
    ("Taurus", "Vrishabha", "वृषभ"),
    ("Gemini", "Mithuna", "मिथुन"),
    ("Cancer", "Karka", "कर्क"),
    ("Leo", "Simha", "सिंह"),
    ("Virgo", "Kanya", "कन्या"),
    ("Libra", "Tula", "तुला"),
    ("Scorpio", "Vrishchika", "वृश्चिक"),
    ("Sagittarius", "Dhanu", "धनु"),
    ("Capricorn", "Makara", "मकर"),
    ("Aquarius", "Kumbha", "कुंभ"),
    ("Pisces", "Meena", "मीन"),
]

PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


def _resolve_place(
    *,
    place_id: int | None = None,
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    tz: str | None = None,
    label: str | None = None,
) -> dict[str, Any]:
    if place_id is not None:
        place = places_mod.get_place_by_id(place_id)
        if place:
            return {
                "display": (label or (city if city and "," in city else None) or place["label"]).strip(),
                "lat": place["lat"],
                "lon": place["lon"],
                "tz": place["tz"],
                "place_id": place["id"],
            }
        if lat is not None and lon is not None and tz:
            tz_clean = tz.strip()
            if tz_clean not in available_timezones():
                raise HTTPException(status_code=400, detail=f"Unknown timezone: {tz}")
            return {
                "display": (label or city or f"{lat:.4f}, {lon:.4f}").strip(),
                "lat": lat,
                "lon": lon,
                "tz": tz_clean,
                "place_id": place_id,
            }
        raise HTTPException(status_code=404, detail=f"Unknown place_id: {place_id}")

    if lat is not None and lon is not None and tz:
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            raise HTTPException(status_code=400, detail="Latitude must be -90..90 and longitude -180..180.")
        tz_clean = tz.strip()
        if tz_clean not in available_timezones():
            raise HTTPException(status_code=400, detail=f"Unknown timezone: {tz}")
        return {
            "display": (label or city or f"{lat:.4f}, {lon:.4f}").strip(),
            "lat": lat,
            "lon": lon,
            "tz": tz_clean,
        }

    if city and city.strip():
        c_clean = city.strip()
        if c_clean in cities_mod.CITIES:
            return cities_mod.city_info(c_clean)
        resolved = places_mod.resolve_place_by_name(c_clean)
        if resolved:
            return {
                "display": resolved["label"],
                "lat": resolved["lat"],
                "lon": resolved["lon"],
                "tz": resolved["tz"],
                "place_id": resolved["id"],
            }
        raise HTTPException(status_code=400, detail=f"Unknown city: {c_clean}")

    raise HTTPException(status_code=400, detail="Please select a place of birth.")


def _compute_chart_from_input(birth: schemas.BirthInput) -> tuple[dict[str, Any], dict[str, Any]]:
    place_info = _resolve_place(
        place_id=birth.place_id,
        city=birth.city,
        lat=birth.lat,
        lon=birth.lon,
        tz=birth.tz,
    )
    local_dt = datetime.combine(birth.birth_date, birth.birth_time)
    raw = chart_mod.calculate_chart(
        birth.name,
        local_dt,
        place_info,
        time_known=birth.time_known,
    )
    return raw, place_info


def _serialize_chart(c: dict[str, Any]) -> dict[str, Any]:
    timeline = [
        {
            "lord": d["lord"],
            "years": d["years"],
            "start": d["start"].strftime("%Y-%m-%d"),
            "end": d["end"].strftime("%Y-%m-%d"),
            "antardashas": [
                {
                    "lord": s["lord"],
                    "years": s["years"],
                    "start": s["start"].strftime("%Y-%m-%d"),
                    "end": s["end"].strftime("%Y-%m-%d"),
                }
                for s in d["antardashas"]
            ],
        }
        for d in c["dasha_timeline"]
    ]
    out = dict(c)
    out["dasha_timeline"] = timeline
    return out


def _validate_and_price_cart(items: list[schemas.CartItemIn], lang: str = "en") -> tuple[list[dict], int]:
    products = {p["product_id"]: p for p in shop_mod.load_products(lang=lang)}
    merged: dict[str, int] = {}
    for it in items:
        if it.product_id not in products:
            raise HTTPException(status_code=400, detail=f"Unknown product ID: {it.product_id}")
        merged[it.product_id] = merged.get(it.product_id, 0) + it.qty

    lines = shop_mod.cart_lines(merged, list(products.values()))
    if not lines:
        raise HTTPException(status_code=400, detail="Cart is empty.")
    total = shop_mod.cart_total(merged, list(products.values()))
    return lines, total


def _validate_checkout_contact(req: schemas.OrderCreateRequest) -> None:
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="Please enter your name.")
    if not PHONE_RE.match(req.phone.strip()):
        raise HTTPException(status_code=400, detail="Please enter a valid phone number.")
    if not shop_mod.EMAIL_RE.match(req.email.strip()):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(req.address.strip()) < 8:
        raise HTTPException(status_code=400, detail="Please enter a complete delivery address.")


def _serialize_order_public(o: db_mod.Order) -> dict[str, Any]:
    return {
        "id": o.id,
        "status": o.status,
        "total": o.total,
        "items": [{"name": it["name"], "qty": it["qty"]} for it in o.items],
        "created_at": o.created_at.isoformat(),
    }


def _serialize_order_admin(o: db_mod.Order) -> dict[str, Any]:
    return {
        "id": o.id,
        "reference": o.reference,
        "items": o.items,
        "total": o.total,
        "name": o.name,
        "phone": o.phone,
        "email": o.email,
        "address": o.address,
        "language": o.language,
        "status": o.status,
        "razorpay_order_id": o.razorpay_order_id,
        "razorpay_payment_id": o.razorpay_payment_id,
        "created_at": o.created_at.isoformat(),
    }


def create_app() -> FastAPI:
    settings = get_settings()
    db_mod.validate_database_for_environment(
        settings.environment, settings.database_url, settings.database_url_configured
    )
    db_mod.init_db(settings.database_url)
    db_mod.cleanup_expired_orders(settings.retention_days, settings.database_url)

    app = FastAPI(title="JyotishGPT API", version="1.0.0")
    app.add_middleware(security.MaxBodySizeMiddleware, max_bytes=65536)
    app.add_middleware(security.SecurityHeadersMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if (DATA_DIR / "assets").exists():
        app.mount("/api/assets", StaticFiles(directory=str(DATA_DIR / "assets")), name="assets")

    limiter = security.SlidingWindowLimiter()
    admin_throttle = security.AdminBruteForceThrottle()

    def _client_ip(request: Request) -> str:
        return security.extract_client_ip(request, get_settings().trusted_proxies)

    def _require_admin(request: Request, x_admin_token: str | None = Header(default=None)) -> None:
        cfg = get_settings()
        ip = _client_ip(request)
        limiter.check("admin", ip, cfg.rate_limit_admin, window_seconds=60)
        admin_throttle.check_not_locked(ip)
        if not cfg.admin_token:
            raise HTTPException(status_code=503, detail="Admin access is not configured.")
        if not x_admin_token or not hmac.compare_digest(x_admin_token, cfg.admin_token):
            admin_throttle.record_failure(ip, cfg.admin_max_bad_tokens, cfg.admin_lockout_seconds)
            raise HTTPException(status_code=401, detail="Invalid admin credentials.")
        admin_throttle.record_success(ip)

    def _check_search_rate_limit(request: Request) -> None:
        cfg = get_settings()
        limiter.check("places_search", _client_ip(request), cfg.places_rate_limit, window_seconds=cfg.places_rate_window)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/config")
    def public_config() -> dict[str, Any]:
        cfg = get_settings()
        return {
            "razorpay_enabled": cfg.razorpay_enabled,
            "razorpay_key_id": cfg.razorpay_key_id if cfg.razorpay_enabled else None,
            "retention_days": cfg.retention_days,
        }

    @app.get("/api/health/llm", dependencies=[Depends(_require_admin)])
    def llm_health() -> dict[str, Any]:
        cfg = get_settings()
        return {
            "llm_mode": cfg.llm_mode,
            "guard_mode": cfg.guard_mode,
            "providers": llm_mod.status_summary(),
        }

    @app.get("/api/stats")
    def stats() -> dict[str, int]:
        products = shop_mod.load_products()
        place_total = places_mod.count_places()
        return {
            "cities": place_total,
            "places": place_total,
            "topics": len(TOPIC_EXAMPLES["en"]),
            "products": len(products),
        }

    @app.get("/api/places/countries")
    def list_place_countries() -> list[dict[str, str]]:
        return places_mod.list_countries()

    @app.get("/api/places/states")
    def list_place_states(country: str = Query("IN")) -> list[dict[str, str]]:
        return places_mod.list_states(country=country)

    @app.get("/api/places/popular")
    def list_popular_places(
        country: str | None = Query(default=None),
        limit: int | None = Query(default=None, ge=1, le=200),
    ) -> list[dict[str, Any]]:
        return places_mod.list_popular(country=country, limit=limit)

    @app.get("/api/places/search")
    def search_places_endpoint(
        request: Request,
        q: str = Query(""),
        state: str = Query(""),
        country: str = Query("IN"),
        limit: int = Query(15, ge=1, le=50),
    ) -> list[dict[str, Any]]:
        _check_search_rate_limit(request)
        if len(q.strip()) < 2:
            raise HTTPException(status_code=400, detail="Query must be at least 2 characters.")
        return places_mod.search_places(q=q, state=state, country=country, limit=limit)

    @app.get("/api/places/{place_id}")
    def get_place_detail(place_id: int) -> dict[str, Any]:
        place = places_mod.get_place_by_id(place_id)
        if not place:
            raise HTTPException(status_code=404, detail=f"Unknown place_id: {place_id}")
        return place

    @app.get("/api/topics")
    def list_topics(lang: str = Query("en", pattern="^(en|hi)$")) -> dict[str, list[dict[str, Any]]]:
        bank = TOPIC_EXAMPLES.get(lang, TOPIC_EXAMPLES["en"])
        items = []
        for key, questions in bank.items():
            en_lbl, hi_lbl, icon = TOPIC_META[key]
            items.append({
                "id": key,
                "label": hi_lbl if lang == "hi" else en_lbl,
                "icon": icon,
                "questions": questions,
            })
        return {"topics": items}

    @app.post("/api/chart")
    def build_chart(request: Request, birth: schemas.BirthInput) -> dict[str, Any]:
        limiter.check("chart", _client_ip(request), get_settings().rate_limit_chart, window_seconds=60)
        raw, place_info = _compute_chart_from_input(birth)
        doshas = chart_mod.check_doshas(raw)
        transitions = chart_mod.upcoming_dasha_transitions(
            raw["dasha_timeline"], chart_mod.now_in_zone(place_info["tz"]), months=12
        )
        return {
            "chart": _serialize_chart(raw),
            "doshas": doshas,
            "transitions": transitions,
        }

    @app.post("/api/chart/pdf")
    @app.post("/api/report")
    def chart_pdf(request: Request, birth: schemas.BirthInput) -> Response:
        limiter.check("chart", _client_ip(request), get_settings().rate_limit_chart, window_seconds=60)
        raw, place_info = _compute_chart_from_input(birth)
        doshas = chart_mod.check_doshas(raw)
        transitions = chart_mod.upcoming_dasha_transitions(
            raw["dasha_timeline"], chart_mod.now_in_zone(place_info["tz"]), months=12
        )
        pdf_bytes = report.build_kundli_pdf(raw, doshas=doshas, transitions=transitions)
        safe = "".join(c if c.isalnum() else "_" for c in raw["name"]).strip("_") or "kundli"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="jyotishgpt_kundli_{safe}.pdf"'},
        )

    def _prepare_chat_inputs(request: Request, req: schemas.ChatRequest):
        cfg = get_settings()
        ip = _client_ip(request)
        limiter.check("chat", ip, cfg.rate_limit_chat, window_seconds=60)
        if not state_store.try_consume_daily_ip_quota(ip, cfg.max_messages_per_session):
            raise HTTPException(
                status_code=429,
                detail="Daily session limit reached. Please try again tomorrow.",
                headers={"Retry-After": "3600"},
            )
        raw_chart, place_info = _compute_chart_from_input(req.birth)
        history = [{"role": m.role, "content": m.content} for m in req.history]
        return raw_chart, place_info, history

    def _attach_product_urls(payload: dict[str, Any]) -> dict[str, Any]:
        for p in payload.get("related", []):
            p["image_url"] = f"/api/assets/products/{p['product_id']}.svg"
        return payload

    @app.post("/api/chat")
    def chat(request: Request, req: schemas.ChatRequest) -> Any:
        raw_chart, place_info, history = _prepare_chat_inputs(request, req)
        accept = (request.headers.get("accept") or "").lower()
        if req.stream or "text/event-stream" in accept:
            def _sse_gen():
                for ev in astro_agent.stream_agent_chat(
                    message=req.message,
                    chart_data=raw_chart,
                    city=place_info,
                    profile_lang=req.lang,
                    history=history,
                    summary=req.summary,
                ):
                    if ev.get("type") == "done":
                        _attach_product_urls(ev)
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

            return StreamingResponse(_sse_gen(), media_type="text/event-stream")

        reply = astro_agent.run_agent_chat(
            message=req.message,
            chart_data=raw_chart,
            city=place_info,
            profile_lang=req.lang,
            history=history,
            summary=req.summary,
        )
        return _attach_product_urls(reply)

    @app.post("/api/chat/stream")
    def chat_stream_endpoint(request: Request, req: schemas.ChatRequest) -> StreamingResponse:
        raw_chart, place_info, history = _prepare_chat_inputs(request, req)

        def _sse_gen():
            for ev in astro_agent.stream_agent_chat(
                message=req.message,
                chart_data=raw_chart,
                city=place_info,
                profile_lang=req.lang,
                history=history,
                summary=req.summary,
            ):
                if ev.get("type") == "done":
                    _attach_product_urls(ev)
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

        return StreamingResponse(_sse_gen(), media_type="text/event-stream")

    @app.get("/api/horoscope")
    def horoscope(
        moon_sign: str = Query("Aries"),
        day: str = Query("today", pattern="^(today|tomorrow)$"),
        city: str | None = Query(default=None),
        place_id: int | None = Query(default=None),
        lat: float | None = Query(default=None),
        lon: float | None = Query(default=None),
        tz: str | None = Query(default=None),
        label: str | None = Query(default=None),
        lang: str = Query("en", pattern="^(en|hi)$"),
    ) -> dict[str, Any]:
        if moon_sign not in chart_mod.SIGNS:
            raise HTTPException(status_code=400, detail=f"Unknown moon_sign: {moon_sign}")

        if place_id is None and city is None and lat is None and lon is None and tz is None:
            city = "Delhi"
        c_info = _resolve_place(place_id=place_id, city=city, lat=lat, lon=lon, tz=tz, label=label)
        now_loc = chart_mod.now_in_zone(c_info["tz"])
        target_dt = now_loc + timedelta(days=1 if day == "tomorrow" else 0)
        transit_sign = chart_mod.transit_moon_sign(target_dt, c_info)
        transit_idx = chart_mod.SIGNS.index(transit_sign)
        t_rules = rules_mod.load_transit_rules(lang=lang)

        signs_out = []
        for idx, (en_name, sanskrit_en, sanskrit_hi) in enumerate(RAASHI_META):
            house_from_moon = ((transit_idx - idx) % 12) + 1
            tr = t_rules[house_from_moon]
            signs_out.append({
                "sign": en_name,
                "sign_label": astro_agent.SIGN_HI[en_name] if lang == "hi" else en_name,
                "sanskrit": sanskrit_hi if lang == "hi" else sanskrit_en,
                "sanskrit_en": sanskrit_en,
                "sanskrit_hi": sanskrit_hi,
                "transit_moon_sign": transit_sign,
                "transit_moon_sign_label": astro_agent.SIGN_HI[transit_sign] if lang == "hi" else transit_sign,
                "house_from_moon": house_from_moon,
                "rule_id": tr["rule_id"],
                "mood": tr["mood"],
                "outlook": tr["outlook"],
                "bars": {
                    "love": tr["love"],
                    "career": tr["career"],
                    "money": tr["money"],
                    "energy": tr["energy"],
                },
                "lucky_number": tr["lucky_number"],
                "lucky_colour": tr["lucky_colour"],
                "lucky_colour_hex": tr["lucky_colour_hex"],
            })
        selected = next(s for s in signs_out if s["sign"] == moon_sign)
        return {
            "day": day,
            "date": target_dt.strftime("%Y-%m-%d"),
            "city": c_info["display"],
            "transit_moon_sign": transit_sign,
            "transit_moon_sign_label": astro_agent.SIGN_HI[transit_sign] if lang == "hi" else transit_sign,
            "selected": selected,
            "signs": signs_out,
        }

    @app.get("/api/panchang")
    def panchang(
        date_str: str | None = Query(default=None, alias="date"),
        city: str | None = Query(default=None),
        place_id: int | None = Query(default=None),
        lat: float | None = Query(default=None),
        lon: float | None = Query(default=None),
        tz: str | None = Query(default=None),
        label: str | None = Query(default=None),
    ) -> dict[str, Any]:
        if place_id is None and city is None and lat is None and lon is None and tz is None:
            city = "Delhi"
        c_info = _resolve_place(place_id=place_id, city=city, lat=lat, lon=lon, tz=tz, label=label)
        if date_str:
            try:
                parsed = date.fromisoformat(date_str)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid date format (expected YYYY-MM-DD).") from exc
        else:
            parsed = chart_mod.now_in_zone(c_info["tz"]).date()
        local_dt = datetime.combine(parsed, time(6, 0))
        return chart_mod.calculate_panchang(local_dt, c_info)

    @app.post("/api/matching")
    @app.post("/api/match")
    def matching(request: Request, req: schemas.MatchingRequest) -> dict[str, Any]:
        limiter.check("chart", _client_ip(request), get_settings().rate_limit_chart, window_seconds=60)
        ca, _ = _compute_chart_from_input(req.partner_a)
        cb, _ = _compute_chart_from_input(req.partner_b)
        result = chart_mod.calculate_ashtakoota(ca, cb)
        moon_a = next(p for p in ca["planets"] if p["planet"] == "Moon")
        moon_b = next(p for p in cb["planets"] if p["planet"] == "Moon")
        return {
            "partner_a": {
                "name": ca["name"],
                "lagna": ca["lagna"],
                "moon_sign": ca["moon_sign"],
                "nakshatra": moon_a["nakshatra"],
                "pada": moon_a["pada"],
            },
            "partner_b": {
                "name": cb["name"],
                "lagna": cb["lagna"],
                "moon_sign": cb["moon_sign"],
                "nakshatra": moon_b["nakshatra"],
                "pada": moon_b["pada"],
            },
            **result,
        }

    @app.get("/api/products")
    def list_products(
        lang: str = Query("en", pattern="^(en|hi)$"),
        category: str = Query("All"),
    ) -> dict[str, Any]:
        all_products = shop_mod.load_products(lang=lang)
        category_labels: dict[str, str] = {}
        for p in all_products:
            if p["category"] not in category_labels:
                category_labels[p["category"]] = p.get("category_label") or p["category"]
        categories = sorted(category_labels)
        visible = [p for p in all_products if category == "All" or p["category"] == category]
        for p in visible:
            p["image_url"] = f"/api/assets/products/{p['product_id']}.svg"
        return {
            "categories": categories,
            "category_labels": category_labels,
            "products": visible,
        }

    @app.post("/api/orders")
    def create_order(
        request: Request,
        req: schemas.OrderCreateRequest,
        background_tasks: BackgroundTasks,
        db: Session = Depends(db_mod.get_db),
    ) -> dict[str, Any]:
        cfg = get_settings()
        limiter.check("orders", _client_ip(request), cfg.rate_limit_orders, window_seconds=60)
        _validate_checkout_contact(req)
        lines, total = _validate_and_price_cart(req.items, lang=req.language)
        order_id = "JY-" + secrets.token_urlsafe(16)
        ref_code = "JY-" + secrets.token_hex(4).upper()
        order = db_mod.Order(
            id=order_id,
            reference=ref_code,
            items=lines,
            total=total,
            name=req.name.strip(),
            phone=req.phone.strip(),
            email=req.email.strip(),
            address=req.address.strip(),
            language=req.language,
            status="new",
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        background_tasks.add_task(emailer.send_order_emails, _serialize_order_admin(order), cfg)
        return _serialize_order_public(order)

    @app.get("/api/orders/{order_id}")
    def get_order(order_id: str, db: Session = Depends(db_mod.get_db)) -> dict[str, Any]:
        order = db.get(db_mod.Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found.")
        return _serialize_order_public(order)

    @app.post("/api/payments/razorpay/order")
    def razorpay_create_order(
        request: Request,
        req: schemas.OrderCreateRequest,
        db: Session = Depends(db_mod.get_db),
    ) -> dict[str, Any]:
        cfg = get_settings()
        limiter.check("orders", _client_ip(request), cfg.rate_limit_orders, window_seconds=60)
        if not cfg.razorpay_enabled:
            raise HTTPException(status_code=404, detail="Online payment is not enabled.")
        _validate_checkout_contact(req)
        lines, total = _validate_and_price_cart(req.items, lang=req.language)
        ref_code = "JY-" + secrets.token_hex(4).upper()
        resp = httpx.post(
            "https://api.razorpay.com/v1/orders",
            auth=(cfg.razorpay_key_id, cfg.razorpay_key_secret),
            json={"amount": total * 100, "currency": "INR", "receipt": ref_code},
            timeout=10.0,
        )
        resp.raise_for_status()
        rp_order = resp.json()

        pending = db_mod.PendingPayment(
            razorpay_order_id=rp_order["id"],
            reference=ref_code,
            items=lines,
            total=total,
            name=req.name.strip(),
            phone=req.phone.strip(),
            email=req.email.strip(),
            address=req.address.strip(),
            language=req.language,
        )
        db.merge(pending)
        db.commit()

        return {
            "razorpay_order_id": rp_order["id"],
            "amount": rp_order["amount"],
            "currency": rp_order["currency"],
            "key_id": cfg.razorpay_key_id,
            "items": lines,
            "total": total,
        }

    @app.post("/api/payments/razorpay/verify")
    def razorpay_verify(
        request: Request,
        req: schemas.RazorpayVerifyRequest,
        background_tasks: BackgroundTasks,
        db: Session = Depends(db_mod.get_db),
    ) -> dict[str, Any]:
        cfg = get_settings()
        limiter.check("orders", _client_ip(request), cfg.rate_limit_orders, window_seconds=60)
        if not cfg.razorpay_enabled:
            raise HTTPException(status_code=404, detail="Online payment is not enabled.")

        expected = hmac.new(
            cfg.razorpay_key_secret.encode("utf-8"),
            f"{req.razorpay_order_id}|{req.razorpay_payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, req.razorpay_signature):
            raise HTTPException(status_code=400, detail="Payment signature verification failed.")

        # Idempotent replay check before contacting Razorpay API
        existing = (
            db.query(db_mod.Order)
            .filter(db_mod.Order.razorpay_payment_id == req.razorpay_payment_id)
            .first()
        )
        if existing:
            return _serialize_order_public(existing)

        pending = db.get(db_mod.PendingPayment, req.razorpay_order_id)
        if not pending:
            raise HTTPException(status_code=404, detail="Payment order not found.")

        # Confirm capture status and exact amount with Razorpay API using stored total
        pay_resp = httpx.get(
            f"https://api.razorpay.com/v1/payments/{req.razorpay_payment_id}",
            auth=(cfg.razorpay_key_id, cfg.razorpay_key_secret),
            timeout=10.0,
        )
        if pay_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Could not confirm payment with payment gateway.")
        pay_data = pay_resp.json()
        if pay_data.get("status") != "captured":
            raise HTTPException(status_code=400, detail="Payment has not been captured.")
        if pay_data.get("order_id") and pay_data.get("order_id") != req.razorpay_order_id:
            raise HTTPException(status_code=400, detail="Payment order mismatch.")
        if int(pay_data.get("amount", -1)) != pending.total * 100 or pay_data.get("currency", "INR") != "INR":
            raise HTTPException(status_code=400, detail="Payment amount mismatch.")

        order_id = "JY-" + secrets.token_urlsafe(16)
        order = db_mod.Order(
            id=order_id,
            reference=pending.reference,
            items=pending.items,
            total=pending.total,
            name=pending.name,
            phone=pending.phone,
            email=pending.email,
            address=pending.address,
            language=pending.language,
            status="confirmed",
            razorpay_order_id=req.razorpay_order_id,
            razorpay_payment_id=req.razorpay_payment_id,
        )
        db.add(order)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raced = (
                db.query(db_mod.Order)
                .filter(db_mod.Order.razorpay_payment_id == req.razorpay_payment_id)
                .first()
            )
            if raced:
                return _serialize_order_public(raced)
            raise
        db.refresh(order)
        background_tasks.add_task(emailer.send_order_emails, _serialize_order_admin(order), cfg)
        return _serialize_order_public(order)

    @app.get("/api/admin/orders", dependencies=[Depends(_require_admin)])
    def admin_list_orders(db: Session = Depends(db_mod.get_db)) -> dict[str, list[dict[str, Any]]]:
        rows = db.query(db_mod.Order).order_by(db_mod.Order.created_at.desc()).all()
        return {"orders": [_serialize_order_admin(r) for r in rows]}

    @app.patch("/api/admin/orders/{order_id}", dependencies=[Depends(_require_admin)])
    def admin_update_order(
        order_id: str,
        patch: schemas.AdminOrderStatusPatch,
        db: Session = Depends(db_mod.get_db),
    ) -> dict[str, Any]:
        order = db.get(db_mod.Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found.")
        order.status = patch.status
        db.commit()
        db.refresh(order)
        return _serialize_order_admin(order)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown_api_route(rest: str) -> None:
        raise HTTPException(status_code=404, detail="API endpoint not found.")

    # Serve built React SPA if frontend/dist exists (single-container production deployment)
    dist_dir = REPO_ROOT / "frontend" / "dist"
    if dist_dir.exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir.resolve()):
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
