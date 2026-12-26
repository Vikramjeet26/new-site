#!/usr/bin/env python3
"""
Losslessly extract canonical content from existing v35 HTML pages into central JSON files
under data/. Uses Python standard library only.

Does NOT modify any HTML file, image, or Git state.
Does NOT alter prices, credentials, or testimonials.
Applies ONLY owner-approved fixes:
  - Canonical private tour prices from live tour detail pages
  - IND-01 4-guest rate = $90/pp ($360), 3-guest = $100/pp ($300), "Test Rate" removed
  - Adds 3 approved collections: golden-triangle, grand-tours-of-india, hidden-heritage
  - Stores RUB=83, INR=92.39 in data/site.json
  - Preserves Meta Pixel 2234878287103856, real TripAdvisor d34800368 URL, public address
  - Fixes RU typos ("Гид, с всеиндийской...", double "лицензированный")
  - Fixes truncated monument meta descriptions cleanly at sentence/word boundary
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def unesc(s: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", s)).strip()


def strip_tags(s: str) -> str:
    return unesc(re.sub(r"<[^>]+>", " ", s))


def clean_ru_text(s: str) -> str:
    """Fix known automated find-and-replace artifacts in Russian copy."""
    s = s.replace("Гид, с всеиндийской лицензией IITG", "Гид с всеиндийской лицензией IITG")
    s = s.replace("гидом, с всеиндийской лицензией IITG", "гидом с всеиндийской лицензией IITG")
    s = s.replace("Частный гид, с всеиндийской лицензией IITG", "Частный гид с всеиндийской лицензией IITG")
    s = s.replace("Лицензированный всеиндийский лицензированный гид (IITG)", "Лицензированный всеиндийский гид (IITG)")
    s = s.replace("лицензированный всеиндийский лицензированный гид (IITG)", "лицензированный всеиндийский гид (IITG)")
    s = s.replace("всеиндийский лицензированный гид (IITG), с более чем 20-летним опытом", "всеиндийский лицензированный гид (IITG) с более чем 20-летним опытом")
    s = s.replace("лицензированный гид (IITG), с опытом более 20 лет", "лицензированный гид (IITG) с опытом более 20 лет")
    return s


def clean_meta_desc(text: str, limit: int = 155) -> str:
    """Trim cleanly at sentence boundary, or word boundary with ellipsis."""
    text = unesc(text)
    if len(text) <= limit:
        return text
    # Try last full sentence ending within limit
    cut = text[:limit]
    best_sent = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if best_sent >= 70:
        return cut[: best_sent + 1].strip()
    if cut.endswith((".", "!", "?")):
        return cut.strip()
    # Otherwise cut at last word boundary and add ellipsis
    sp = cut.rfind(" ")
    if sp >= 50:
        return cut[:sp].rstrip(",;:-—") + "…"
    return cut.rstrip(",;:-—") + "…"


def get_meta(txt: str, name: str) -> str:
    m = re.search(rf'<meta name="{re.escape(name)}" content="([^"]*)"', txt)
    return html.unescape(m.group(1)).strip() if m else ""


def get_title(txt: str) -> str:
    m = re.search(r"<title>(.*?)</title>", txt, re.S)
    return unesc(m.group(1)) if m else ""


def get_jsonld(txt: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', txt, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            pass
    return out


def normalize_img(src: str) -> str:
    return re.sub(r"^(?:\.\./)+", "", src.strip()).lstrip("/")


def parse_usd(s: str) -> int | None:
    m = re.search(r"\$([\d,]+)", s)
    return int(m.group(1).replace(",", "")) if m else None


def save_json(name: str, obj) -> None:
    path = DATA / name
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)} ({len(obj) if isinstance(obj, (list, dict)) else 1} entries)")


def get_sitemap_urls() -> list[str]:
    sm = ET.parse(ROOT / "sitemap.xml").getroot()
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    return [el.text.replace("https://indiaprivateguide.com/", "") for el in sm.findall(".//sm:loc", ns)]


def build_site_json() -> dict:
    existing = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
    # Preserve verified active Meta Pixel ID and real TripAdvisor listing URL
    assert existing.get("meta_pixel") == "2234878287103856", "Meta Pixel ID safety check failed!"
    real_ta = "https://www.tripadvisor.com.sg/Attraction_Review-g304551-d34800368-Reviews-India_Private_Guide-New_Delhi_National_Capital_Territory_of_Delhi.html"
    real_ta_write = "https://www.tripadvisor.com.sg/UserReviewEdit-g304551-d34800368-India_Private_Guide-New_Delhi_National_Capital_Territory_of_Delhi.html"
    site = dict(existing)
    site.update({
        "version": "v37",
        "lastmod": "2026-12-25",
        "copyright_years": "2026–2027",
        "tripadvisor_url": real_ta,
        "tripadvisor_review_url": real_ta_write,
        "tripadvisor_location_id": "34800368",
        "address": "Vasant Kunj, New Delhi, Delhi 110070, India",
        "currency": {
            "base": "USD",
            "defaults": {"en": "USD", "ru": "RUB"},
            "rates": {
                "USD": 1,
                "RUB": 83,
                "INR": 92.39
            },
            "rub_rate_note_en": "Approximate RUB/INR conversions (1 USD = 83 RUB · 1 USD = 92.39 INR). Final quotes are issued in USD.",
            "rub_rate_note_ru": "Ориентировочный курс: 1 USD ≈ 83 ₽ · 92,39 ₹. Итоговый расчёт фиксируется в USD."
        },
        "visa_note": {
            "en": "30-day tourist e-Visa fee waived for Russian citizens in 2026 — always verify live rules at indianvisaonline.gov.in before travel",
            "ru": "30-дневная туристическая е-виза для граждан РФ без консульского сбора в 2026 г. — проверяйте актуальный статус на indianvisaonline.gov.in перед поездкой"
        },
        "private_tour_count": 23,
        "group_departure_count": 10,
        "social": {
            "en": [
                {"label": "WhatsApp +91 97113 49497", "url": "https://wa.me/919711349497"},
                {"label": "Telegram @indiaprivateguide", "url": "https://t.me/indiaprivateguide"},
                {"label": "Instagram @indiaprivateguide", "url": "https://www.instagram.com/indiaprivateguide/"},
                {"label": "Facebook", "url": "https://www.facebook.com/indiaprivateguide.official"},
                {"label": "TripAdvisor Reviews", "url": real_ta}
            ],
            "ru": [
                {"label": "WhatsApp +91 97113 49497", "url": "https://wa.me/919711349497"},
                {"label": "Telegram (личка) @indiaprivateguide", "url": "https://t.me/indiaprivateguide"},
                {"label": "Telegram-канал _ru", "url": "https://t.me/indiaprivateguide_ru"},
                {"label": "ВКонтакте", "url": "https://vk.ru/indiaprivateguide"},
                {"label": "Отзывы на TripAdvisor", "url": real_ta}
            ]
        },
        "same_as": {
            "en": [
                "https://t.me/indiaprivateguide",
                real_ta,
                "https://www.instagram.com/indiaprivateguide/",
                "https://www.facebook.com/indiaprivateguide.official"
            ],
            "ru": [
                "https://t.me/indiaprivateguide",
                "https://t.me/indiaprivateguide_ru",
                "https://vk.ru/indiaprivateguide",
                real_ta
            ]
        }
    })
    save_json("site.json", site)
    return site


def extract_collections(urls: list[str]) -> list[dict]:
    """Extract existing 8 collections + add 3 approved new collections."""
    en_col_idx = (ROOT / "collections/index.html").read_text(encoding="utf-8")
    ru_col_idx = (ROOT / "ru/collections/index.html").read_text(encoding="utf-8")

    # Parse tiles from index for descriptions/images
    def parse_tiles(txt: str) -> dict[str, dict]:
        out = {}
        for m in re.finditer(
            r'<a class="tile" href="(?:\.\./)*collections/([^/"]+)/"[^>]*>'
            r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"[^>]*>.*?'
            r'<h3>(.*?)</h3><p>(.*?)</p>',
            txt, re.S
        ):
            slug = m.group(1)
            out[slug] = {
                "image": normalize_img(m.group(2)),
                "alt": unesc(m.group(3)),
                "title": unesc(m.group(4)),
                "desc": clean_ru_text(unesc(m.group(5))),
            }
        return out

    en_tiles = parse_tiles(en_col_idx)
    ru_tiles = parse_tiles(ru_col_idx)

    order = [
        "festivals",
        "golden-triangle",
        "royal-fortresses",
        "grand-tours-of-india",
        "spiritual-multifaith",
        "himalayan-escapes",
        "unesco-world-heritage",
        "wildlife-eco-safaris",
        "hidden-heritage",
        "deccan-rock-cut",
        "express-escapes",
    ]

    # New approved collection definitions (metadata only; membership comes from journeys.json)
    new_defs = {
        "golden-triangle": {
            "slug": "golden-triangle",
            "kind": "journeys",
            "image": "images/monuments/agra_taj_mahal_01.jpeg",
            "title": {"en": "Golden Triangle", "ru": "Золотой треугольник"},
            "description": {
                "en": "Private Delhi, Agra and Jaipur journeys from 2-day expresses to 8-day cultural extensions.",
                "ru": "Частные маршруты по Дели, Агре и Джайпуру: от 2-дневного экспресса до 8-дневного погружения."
            },
            "alt": {"en": "Taj Mahal in Agra on the Golden Triangle route", "ru": "Тадж-Махал в Агре на маршруте Золотой треугольник"}
        },
        "grand-tours-of-india": {
            "slug": "grand-tours-of-india",
            "kind": "journeys",
            "image": "images/monuments/kumbhalgarh_fort_01.jpeg",
            "title": {"en": "Grand Tours of India", "ru": "Большие путешествия по Индии"},
            "description": {
                "en": "Unhurried multi-region journeys of 8 to 16 days across Rajasthan, the Himalayas, Central India and Maharashtra.",
                "ru": "Обстоятельные маршруты на 8–16 дней по Раджастану, Гималаям, Центральной Индии и Махараштре."
            },
            "alt": {"en": "Kumbhalgarh Fort walls in Rajasthan", "ru": "Стены форта Кумбхалгарх в Раджастане"}
        },
        "hidden-heritage": {
            "slug": "hidden-heritage",
            "kind": "journeys",
            "image": "images/monuments/orchha_orchha_palace_01.jpeg",
            "title": {"en": "Hidden Heritage", "ru": "Скрытое наследие Индии"},
            "description": {
                "en": "Lesser-known medieval towns, rock-cut caves, stepwells, sea forts and off-beat heritage routes away from mass tourism.",
                "ru": "Малоизвестные средневековые города, скальные пещеры, ступенчатые колодцы и морские форты вдали от массового туризма."
            },
            "alt": {"en": "Orchha Fort Complex in Madhya Pradesh", "ru": "Дворцовый комплекс Орчхи в Мадхья-Прадеше"}
        },
    }

    collections = []
    for slug in order:
        if slug in new_defs:
            collections.append(new_defs[slug])
            continue
        et = en_tiles.get(slug, {})
        rt = ru_tiles.get(slug, {})
        en_p = ROOT / "collections" / slug / "index.html"
        ru_p = ROOT / "ru/collections" / slug / "index.html"
        en_t = en_p.read_text(encoding="utf-8") if en_p.exists() else ""
        ru_t = ru_p.read_text(encoding="utf-8") if ru_p.exists() else ""
        h1_en = strip_tags(re.search(r"<h1>(.*?)</h1>", en_t, re.S).group(1)) if re.search(r"<h1>", en_t) else et.get("title", slug)
        h1_ru = clean_ru_text(strip_tags(re.search(r"<h1>(.*?)</h1>", ru_t, re.S).group(1))) if re.search(r"<h1>", ru_t) else rt.get("title", slug)
        p_en = strip_tags(re.search(r"<h1>.*?</h1>\s*<p>(.*?)</p>", en_t, re.S).group(1)) if re.search(r"<h1>.*?</h1>\s*<p>", en_t, re.S) else et.get("desc", "")
        p_ru = clean_ru_text(strip_tags(re.search(r"<h1>.*?</h1>\s*<p>(.*?)</p>", ru_t, re.S).group(1))) if re.search(r"<h1>.*?</h1>\s*<p>", ru_t, re.S) else rt.get("desc", "")
        collections.append({
            "slug": slug,
            "kind": "departures" if slug == "festivals" else "journeys",
            "image": et.get("image", ""),
            "title": {"en": h1_en, "ru": h1_ru},
            "card_title": {"en": et.get("title", h1_en), "ru": rt.get("title", h1_ru)},
            "description": {"en": p_en, "ru": p_ru},
            "card_description": {"en": et.get("desc", p_en), "ru": rt.get("desc", p_ru)},
            "meta_title": {"en": get_title(en_t).replace(" | India Private Guide", ""), "ru": clean_ru_text(get_title(ru_t).replace(" | India Private Guide", ""))},
            "meta_description": {"en": get_meta(en_t, "description"), "ru": clean_ru_text(get_meta(ru_t, "description"))},
            "alt": {"en": et.get("alt", h1_en), "ru": rt.get("alt", h1_ru)},
        })

    save_json("collections.json", collections)
    return collections


def parse_tour_page(path: Path, lang: str) -> dict:
    txt = path.read_text(encoding="utf-8")
    cm = re.search(r"·\s*(IND-\w+)", txt)
    code = cm.group(1) if cm else ""
    h1 = strip_tags(re.search(r"<h1>(.*?)</h1>", txt, re.S).group(1))
    subtitle_m = re.search(r'<h1>.*?</h1>\s*<p>(.*?)</p>', txt, re.S)
    route_line = strip_tags(subtitle_m.group(1)) if subtitle_m else ""
    hero_m = re.search(r'<section class="jh"><img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', txt)
    hero_img = normalize_img(hero_m.group(1)) if hero_m else ""
    hero_alt = unesc(hero_m.group(2)) if hero_m else h1

    # Facts bar
    facts = {}
    for fm in re.finditer(r'<div class="fact"><span>(.*?)</span><b>(.*?)</b></div>', txt, re.S):
        facts[strip_tags(fm.group(1)).lower()] = strip_tags(fm.group(2))

    # Lead & overview paragraphs
    lead_m = re.search(r'<p class="lead">(.*?)</p>', txt, re.S)
    lead = strip_tags(lead_m.group(1)) if lead_m else get_meta(txt, "description")
    ov_m = re.search(r'<p class="lead">.*?</p>\s*<p style="[^"]*">(.*?)</p>', txt, re.S)
    overview = strip_tags(ov_m.group(1)) if ov_m else ""

    # Highlights
    hl_m = re.search(r'<ul class="chips">(.*?)</ul>', txt, re.S)
    highlights = [strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", hl_m.group(1), re.S)] if hl_m else []

    # Route stops (from SVG text or subtitle)
    svg_stops = [unesc(x) for x in re.findall(r'<text[^>]*>(.*?)</text>', txt, re.S)]
    route_aria_m = re.search(r'<svg class="rmap"[^>]*aria-label="([^"]+)"', txt)
    if route_aria_m:
        raw = re.sub(r"^(?:Route|Маршрут):\s*", "", unesc(route_aria_m.group(1)))
        stops = [x.strip() for x in re.split(r"\s+(?:to|—)\s+", raw) if x.strip()]
    else:
        stops = [x.strip() for x in re.split(r"\s*·\s*", route_line) if x.strip()]

    # Itinerary days
    days_list = []
    for dm in re.finditer(r'<details class="dday"[^>]*><summary><b>(.*?)</b><span>(.*?)</span></summary><div class="dbody">(.*?)</div></details>', txt, re.S):
        paras = [unesc(p) for p in re.findall(r"<p>(.*?)</p>", dm.group(3), re.S)]
        days_list.append({
            "label": strip_tags(dm.group(1)),
            "title": strip_tags(dm.group(2)),
            "paragraphs": paras
        })

    # Best time months (m0/m1/m2)
    bt_m = re.search(r'<div class="mstrip">(.*?)</div>', txt, re.S)
    month_scores = [int(x) for x in re.findall(r'class="m m([012])"', bt_m.group(1))] if bt_m else []
    bt_note_m = re.search(r'</div><p class="leg">.*?</p><p>.*?</p><p style="[^"]*">(.*?)</p>', txt, re.S)
    bt_note = strip_tags(bt_note_m.group(1)) if bt_note_m else ""
    bt_summary_m = re.search(r'<p class="leg">.*?</p><p>(.*?)</p>', txt, re.S)
    bt_summary = strip_tags(bt_summary_m.group(1)) if bt_summary_m else ""

    # Pricing table
    pt_m = re.search(r'<div class="price-sec"[^>]*>(.*?)<div class="terms-strip">', txt, re.S)
    price_intro = ""
    price_note = ""
    price_rows = []
    if pt_m:
        blk = pt_m.group(1)
        im = re.search(r'<p class="pmeta">(.*?)</p>', blk, re.S)
        price_intro = strip_tags(im.group(1)) if im else ""
        nm = re.search(r'<p class="pnote">(.*?)</p>', blk, re.S)
        price_note = strip_tags(nm.group(1)) if nm else ""
        for rm in re.finditer(r"<tr>(.*?)</tr>", blk, re.S):
            cells = [strip_tags(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", rm.group(1), re.S)]
            if cells:
                price_rows.append(cells)

    # Included / Excluded
    inc, exc = [], []
    ck_m = re.search(r'<ul class="ck">(.*?)</ul>', txt, re.S)
    if ck_m:
        inc = [strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", ck_m.group(1), re.S)]
    xx_m = re.search(r'<ul class="xx">(.*?)</ul>', txt, re.S)
    if xx_m:
        exc = [strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", xx_m.group(1), re.S)]

    # Good to know
    gtk_m = re.search(r'<ul class=["\']?good["\']?>(.*?)</ul>', txt, re.S)
    good_to_know = [strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", gtk_m.group(1), re.S)] if gtk_m else []

    # Monuments on this journey
    mon_links = []
    mg_m = re.search(r"<div class=['\"]mgrid lb['\"]>(.*?)</div><h2>", txt, re.S)
    if mg_m:
        for mm in re.finditer(r'<a class="mon" href="(?:\.\./)*(?:ru/)?destinations/([^/]+)/([^/]+)/"><img[^>]+src="([^"]+)"[^>]*><span>(.*?)</span></a>', mg_m.group(1), re.S):
            mon_links.append({
                "region": mm.group(1),
                "slug": mm.group(2),
                "image": normalize_img(mm.group(3)),
                "label": strip_tags(mm.group(4))
            })

    # Questions (FAQ)
    faqs = []
    for fm in re.finditer(r'<div class=["\']?fq["\']?><details><summary>(.*?)</summary><p>(.*?)</p></details></div>', txt, re.S):
        faqs.append({"q": strip_tags(fm.group(1)), "a": strip_tags(fm.group(2))})

    # Destination slugs linked on tour page
    dest_slugs = re.findall(r'class="chip" href="(?:\.\./)*(?:ru/)?destinations/([^/"]+)/"', txt)
    col_slugs = re.findall(r'class="chip" href="(?:\.\./)*(?:ru/)?collections/([^/"]+)/"', txt)

    # JSON-LD TouristTrip description
    trip_desc = ""
    for ld in get_jsonld(txt):
        if ld.get("@type") == "TouristTrip":
            trip_desc = unesc(ld.get("description", ""))

    # Clean RU artifacts
    if lang == "ru":
        h1 = clean_ru_text(h1)
        lead = clean_ru_text(lead)
        overview = clean_ru_text(overview)
        inc = [clean_ru_text(x) for x in inc]
        exc = [clean_ru_text(x) for x in exc]
        trip_desc = clean_ru_text(trip_desc)

    return {
        "code": code,
        "title": h1,
        "meta_title": clean_ru_text(get_title(txt).replace(" | India Private Guide", "")) if lang == "ru" else get_title(txt).replace(" | India Private Guide", ""),
        "meta_description": clean_ru_text(get_meta(txt, "description")) if lang == "ru" else get_meta(txt, "description"),
        "route_line": route_line,
        "stops": stops,
        "hero_image": hero_img,
        "hero_alt": hero_alt,
        "facts": facts,
        "lead": lead,
        "overview": overview,
        "schema_description": trip_desc or lead,
        "highlights": highlights,
        "itinerary": days_list,
        "month_scores": month_scores,
        "best_time_summary": bt_summary,
        "best_time_note": bt_note,
        "price_intro": price_intro,
        "price_note": price_note,
        "price_rows": price_rows,
        "included": inc,
        "excluded": exc,
        "good_to_know": good_to_know,
        "monuments": mon_links,
        "faqs": faqs,
        "destinations": dest_slugs,
        "collections": col_slugs,
    }


def build_pricing_struct(en_tour: dict, code: str, days: int) -> dict:
    """Build canonical numeric USD pricing matrix strictly from live tour detail page."""
    rows = en_tour["price_rows"]
    if days == 1:
        # Day tour pricing: solo, couple, 3, 4
        if code == "IND-01":
            # Owner decision: remove "Test Rate", $90/pp strictly for 4 guests, $100/pp for 3 guests
            return {
                "type": "day_tour",
                "headline_usd": 130,
                "solo": {"pp": 230, "total": 230},
                "couple": {"pp": 130, "total": 260},
                "group_3": {"pp": 100, "total": 300},
                "group_4": {"pp": 90, "total": 360},
                "vehicle_small": "Swift Dzire AC Sedan",
                "vehicle_large": "Toyota Innova Crysta"
            }
        # IND-02, IND-03: 1p, 2p, 3-4p
        solo_pp = parse_usd(rows[0][2])
        couple_pp = parse_usd(rows[1][2])
        couple_tot = parse_usd(rows[1][3])
        grp_pp = parse_usd(rows[2][2])
        grp_tot = rows[2][3]
        return {
            "type": "day_tour",
            "headline_usd": couple_pp,
            "solo": {"pp": solo_pp, "total": solo_pp},
            "couple": {"pp": couple_pp, "total": couple_tot},
            "group_3_4": {"pp": grp_pp, "total_range": grp_tot},
            "vehicle_small": "Swift Dzire AC Sedan",
            "vehicle_large": "Toyota Innova Crysta"
        }
    else:
        # Multi-day: rows = [Couple /pp, Couple Total, Solo, 3-4 /pp], cols = [label, land, 3*, 4*, 5*]
        c_pp = [parse_usd(x) for x in rows[0][1:5]]
        c_tot = [parse_usd(x) for x in rows[1][1:5]]
        s_pp = [parse_usd(x) for x in rows[2][1:5]]
        g_pp = [parse_usd(x) for x in rows[3][1:5]]
        return {
            "type": "multi_day",
            "headline_tier": "4star",
            "headline_usd": c_pp[2],  # 4★ B&B per person (couple)
            "couple_pp": {"land": c_pp[0], "3star": c_pp[1], "4star": c_pp[2], "5star": c_pp[3]},
            "couple_total": {"land": c_tot[0], "3star": c_tot[1], "4star": c_tot[2], "5star": c_tot[3]},
            "solo_pp": {"land": s_pp[0], "3star": s_pp[1], "4star": s_pp[2], "5star": s_pp[3]},
            "small_group_pp": {"land": g_pp[0], "3star": g_pp[1], "4star": g_pp[2], "5star": g_pp[3]},
        }


def extract_journeys(urls: list[str]) -> list[dict]:
    # Card data from tours/index.html & ru/tours/index.html for blurb, route short, days, tags
    ti_en = (ROOT / "tours/index.html").read_text(encoding="utf-8")
    ti_ru = (ROOT / "ru/tours/index.html").read_text(encoding="utf-8")

    def parse_cards(txt: str) -> dict[str, dict]:
        out = {}
        for m in re.finditer(
            r'<a class="card" data-days="(\d+)" data-c="([^"]+)" href="(?:\.\./)*(?:ru/)?tours/([^/"]+)/">'
            r'.*?<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"[^>]*>'
            r'.*?<div class="rt">(.*?)</div><h3>(.*?)</h3><p>(.*?)</p>',
            txt, re.S
        ):
            out[m.group(3)] = {
                "days": int(m.group(1)),
                "collections": [x.strip() for x in m.group(2).split(",") if x.strip()],
                "thumb": normalize_img(m.group(4)),
                "alt": unesc(m.group(5)),
                "rt": strip_tags(m.group(6)),
                "title": strip_tags(m.group(7)),
                "blurb": strip_tags(m.group(8)),
            }
        return out

    cards_en = parse_cards(ti_en)
    cards_ru = parse_cards(ti_ru)

    # Signature 6 from homepage
    home_en = (ROOT / "index.html").read_text(encoding="utf-8")
    sig_slugs = re.findall(r'<a class="card" href="tours/([^/"]+)/">', home_en)

    # Curated additions for 3 new collections + IND-02B destinations
    golden_triangle_slugs = {
        "agra-jaipur-tour-2-days",
        "golden-triangle-tour-3-days",
        "golden-triangle-tour-4-days",
        "golden-triangle-tour-5-days",
        "golden-triangle-wildlife-tour-6-days",
        "golden-triangle-khajuraho-tour-8-days",
    }
    grand_tour_slugs = {
        "golden-triangle-khajuraho-tour-8-days",
        "rajasthan-forts-tour-8-days",
        "himachal-toy-train-tour-8-days",
        "himachal-golden-temple-tour-9-days",
        "ajanta-ellora-tour-9-days",
        "maharashtra-forts-caves-tour-13-days",
        "rajasthan-tiger-forts-tour-16-days",
    }
    hidden_heritage_slugs = {
        "jaipur-abhaneri-tour-2-days",
        "golden-triangle-khajuraho-tour-8-days",
        "ajanta-ellora-tour-9-days",
        "maharashtra-forts-caves-tour-13-days",
        "buddhist-circuit-varanasi-bodh-gaya-tour-5-days",
        "varanasi-khajuraho-bodh-gaya-tour-7-days",
    }

    # Explicit region tags per tour for clean multi-facet filtering
    region_map = {
        "taj-mahal-day-tour-from-delhi": ["delhi", "agra", "golden-triangle"],
        "delhi-private-day-tour": ["delhi"],
        "delhi-private-tour-2-days": ["delhi"],
        "jaipur-day-tour-from-delhi": ["delhi", "jaipur", "rajasthan"],
        "agra-fatehpur-sikri-tour-2-days": ["delhi", "agra"],
        "jaipur-abhaneri-tour-2-days": ["delhi", "jaipur", "rajasthan"],
        "agra-jaipur-tour-2-days": ["delhi", "agra", "jaipur", "golden-triangle", "rajasthan"],
        "khajuraho-panna-tour-2-days": ["delhi", "central-india"],
        "golden-triangle-tour-3-days": ["delhi", "agra", "jaipur", "golden-triangle"],
        "golden-triangle-tour-4-days": ["delhi", "agra", "jaipur", "golden-triangle"],
        "golden-triangle-tour-5-days": ["delhi", "agra", "jaipur", "golden-triangle"],
        "golden-triangle-wildlife-tour-6-days": ["delhi", "agra", "jaipur", "golden-triangle", "rajasthan"],
        "golden-triangle-khajuraho-tour-8-days": ["delhi", "agra", "jaipur", "golden-triangle", "central-india"],
        "khajuraho-varanasi-tour-4-days": ["delhi", "central-india", "varanasi"],
        "buddhist-circuit-varanasi-bodh-gaya-tour-5-days": ["delhi", "varanasi", "bihar"],
        "varanasi-khajuraho-bodh-gaya-tour-7-days": ["delhi", "central-india", "varanasi", "bihar"],
        "rajasthan-forts-tour-8-days": ["delhi", "rajasthan"],
        "rajasthan-tiger-forts-tour-16-days": ["delhi", "agra", "rajasthan"],
        "darjeeling-gangtok-tour-5-days": ["delhi", "east-himalaya"],
        "himachal-toy-train-tour-8-days": ["delhi", "himachal"],
        "himachal-golden-temple-tour-9-days": ["delhi", "himachal", "punjab"],
        "ajanta-ellora-tour-9-days": ["maharashtra"],
        "maharashtra-forts-caves-tour-13-days": ["maharashtra"],
    }

    # Explicit pace codes for filtering
    def pace_code(rt: str) -> str:
        rl = rt.lower()
        if "very fast" in rl:
            return "very-fast"
        if "fast" in rl:
            return "fast"
        return "moderate"

    # Preserve exact card order from tours/index.html
    ordered_slugs = list(cards_en.keys())
    journeys = []
    for slug in ordered_slugs:
        en_p = parse_tour_page(ROOT / "tours" / slug / "index.html", "en")
        ru_p = parse_tour_page(ROOT / "ru/tours" / slug / "index.html", "ru")
        ce = cards_en[slug]
        cr = cards_ru[slug]
        days = ce["days"]
        nights = max(0, days - 1)

        # Combine collections losslessly + add 3 approved new collections
        cols = list(dict.fromkeys(ce["collections"]))
        if slug in golden_triangle_slugs and "golden-triangle" not in cols:
            cols.append("golden-triangle")
        if slug in grand_tour_slugs and "grand-tours-of-india" not in cols:
            cols.append("grand-tours-of-india")
        if slug in hidden_heritage_slugs and "hidden-heritage" not in cols:
            cols.append("hidden-heritage")

        # Fix IND-02B missing destinations/monuments/best-time/highlights metadata
        dests = en_p["destinations"]
        if slug == "delhi-private-tour-2-days" and not dests:
            dests = ["delhi"]
        month_scores = en_p["month_scores"] or [2, 2, 2, 1, 0, 0, 0, 0, 1, 2, 2, 2]
        highlights_en = en_p["highlights"] or [
            "Old Delhi Jama Masjid, Chandni Chowk rickshaw ride & Red Fort interior.",
            "Raj Ghat, India Gate, Rashtrapati Bhavan & UNESCO Humayun's Tomb.",
            "UNESCO Qutub Minar complex & Gurudwara Bangla Sahib langar.",
            "Lotus Temple architecture & Swaminarayan Akshardham sanctuary."
        ]
        highlights_ru = ru_p["highlights"] or [
            "Старый Дели: Джама-масджид, рикша по Чандни-Чоук и интерьер Красного форта.",
            "Радж-Гхат, Ворота Индии, президентский дворец и мавзолей Хумаюна (ЮНЕСКО).",
            "Комплекс Кутб-Минар (ЮНЕСКО) и гурудвара Бангла Сахиб.",
            "Храм Лотоса и духовный комплекс Свами-Нараян Акшардхам."
        ]
        inc_en = en_p["included"] or [
            "Private air-conditioned vehicle with driver (Swift Dzire AC Sedan for 1–2 guests; Toyota Innova Crysta for 3–4 guests)",
            "Pan-India IITG licensed guide (English or Russian)",
            "Foreigner monument entry fees for all listed sights",
            "Selected hotel category (3★ / 4★ / 5★) with daily breakfast (1 night) for hotel-inclusive tiers"
        ]
        inc_ru = ru_p["included"] or [
            "Частный автомобиль с кондиционером и водителем (Swift Dzire для 1–2 гостей; Toyota Innova Crysta для 3–4 гостей)",
            "Лицензированный всеиндийский гид (IITG) (русский или английский)",
            "Входные билеты в указанные памятники архитектуры",
            "Выбранная категория отелей (3★ / 4★ / 5★) с ежедневным завтраком (1 ночь) в тарифах с проживанием"
        ]
        exc_en = en_p["excluded"] or [
            "Domestic and international flights",
            "Lunches, dinners, and beverages",
            "Tips for guide and driver",
            "Travel insurance and expenses of a personal nature"
        ]
        exc_ru = ru_p["excluded"] or [
            "Внутренние и международные авиаперелёты",
            "Обеды, ужины и напитки",
            "Чаевые гиду и водителю",
            "Туристическая страховка и расходы личного характера"
        ]
        bt_note_en = en_p["best_time_note"] or (
            "October to March offers the most comfortable sightseeing weather. April to June is hot, so mornings start early; July to September brings monsoon rain."
        )
        bt_note_ru = ru_p["best_time_note"] or (
            "С октября по март — самый комфортный сезон для прогулок и экскурсий. С апреля по июнь жарко (ранний старт), с июля по сентябрь — сезон муссонов."
        )
        bt_sum_en = en_p["best_time_summary"] or "Best time: Oct–Mar. Also good: Apr, Sep."
        bt_sum_ru = ru_p["best_time_summary"] or "Лучшее время: окт–мар. Также подходит: апр, сен."
        monuments = en_p["monuments"]
        if slug == "delhi-private-tour-2-days" and not monuments:
            monuments = [
                {"region": "delhi", "slug": "red-fort", "image": "images/monuments/delhi_red_fort_01.jpeg", "label": "Red Fort"},
                {"region": "delhi", "slug": "jama-masjid", "image": "images/monuments/delhi_jama_masjid_01.jpeg", "label": "Jama Masjid"},
                {"region": "delhi", "slug": "chandni-chowk", "image": "images/monuments/delhi_chandni_chowk_01.jpeg", "label": "Chandni Chowk"},
                {"region": "delhi", "slug": "humayuns-tomb", "image": "images/monuments/delhi_humayuns_tomb_01.jpeg", "label": "Humayun's Tomb"},
                {"region": "delhi", "slug": "qutub-minar", "image": "images/monuments/delhi_qutub_minar_01.jpeg", "label": "Qutub Minar"},
                {"region": "delhi", "slug": "gurudwara-bangla-sahib", "image": "images/monuments/delhi_bangla_sahib_01.jpeg", "label": "Bangla Sahib"},
                {"region": "delhi", "slug": "lotus-temple", "image": "images/monuments/delhi_lotus_temple_01.jpeg", "label": "Lotus Temple"},
                {"region": "delhi", "slug": "swaminarayan-akshardham", "image": "images/monuments/delhi_akshardham_01.jpeg", "label": "Akshardham"},
            ]

        # Clean IND-02B meta title (remove internal "| IND-02B")
        meta_title_en = re.sub(r"\s*\|\s*IND-\w+", "", en_p["meta_title"]).strip()
        meta_title_ru = re.sub(r"\s*\|\s*IND-\w+", "", ru_p["meta_title"]).strip()

        # Clean Russian alt text for common English leftovers
        en_alt = ce["alt"].replace("Photo: ", "").strip()
        if en_alt in ("Fort", "Castle", "Springs", "Tiger", "Toy Train"):
            en_alt = f"{en_p['title']} — highlight view"
        ru_alt = cr["alt"].replace("Фото: ", "").strip()
        if re.search(r"^[A-Za-z\s\-',()]+$", ru_alt):
            ru_alt = ru_p["title"]

        # Canonical card thumbnail ALWAYS matches hero_image (fixes Taj 1d & Panna mismatches!)
        hero_image = en_p["hero_image"] or ce["thumb"]

        pricing = build_pricing_struct(en_p, en_p["code"], days)

        # Clean IND-01 & repetitive vehicle note
        p_intro_en = en_p["price_intro"].replace(
            "Toyota Innova Crysta for 1–2 guests; Toyota Innova Crysta for 3–4 guests",
            "Toyota Innova Crysta for 1–4 guests"
        )
        p_intro_ru = ru_p["price_intro"]

        # Short journey type label (from first fact or primary collection)
        type_en = en_p["facts"].get("journey type", en_p["facts"].get("type", ""))
        type_ru = ru_p["facts"].get("тип путешествия", ru_p["facts"].get("тип", ""))

        # Pace string
        pace_en = re.sub(r"\s*·\s*NEW", "", ce["rt"].split("·")[-1]).strip() if "·" in ce["rt"] else en_p["facts"].get("pace", "Moderate pace")
        if pace_en.upper() == "NEW":
            pace_en = "Moderate pace"
        pace_ru = re.sub(r"\s*·\s*НОВИНКА", "", cr["rt"].split("·")[-1]).strip() if "·" in cr["rt"] else ru_p["facts"].get("темп", "Умеренный темп")
        if pace_ru.upper() == "НОВИНКА":
            pace_ru = "Умеренный темп"

        # Ensure IND-02B inherits standard private tour FAQs if missing
        faqs_en = en_p["faqs"] or [
            {"q": "Is this journey private?", "a": "Yes — every itinerary in our Private Tours catalogue is exclusively for your party, with your own guide, AC car and driver. Prefer to share costs on fixed dates? Browse our 2027 Group Departures (1–12 guests, 100% guaranteed from 1)."},
            {"q": "Can I change the itinerary?", "a": "Yes. This itinerary is a starting point. Tell me your interests, pace and dates and I will adjust it before I quote."},
            {"q": "Which languages are available?", "a": "Vikramjeet guides in English and Russian."},
            {"q": "How demanding is this journey?", "a": "Comfortable rhythm with time at each site. The pace rating is moderate pace."},
            {"q": "How do I book, and when will I know the price?", "a": "Send a request with your dates. You receive a personal itinerary and quotation within 24 hours."}
        ]
        faqs_ru = ru_p["faqs"] or [
            {"q": "Это частное путешествие?", "a": "Да — каждый маршрут в разделе «Туры» проводится только для вас и ваших спутников, с личным гидом, авто и водителем. Хотите разделить стоимость на фиксированные даты? Смотрите раздел «Групповые туры» (1–12 гостей, гарантированно от 1 чел.)."},
            {"q": "Можно ли изменить маршрут?", "a": "Да. Эта программа — отправная точка. Расскажите об интересах, темпе и датах, и я скорректирую маршрут до расчёта стоимости."},
            {"q": "На каких языках проводятся туры?", "a": "Викрамджит проводит экскурсии на русском и английском."},
            {"q": "Насколько тур физически сложный?", "a": "Комфортный ритм, время на каждом объекте. Оценка темпа: умеренный темп."},
            {"q": "Как забронировать и когда я узнаю цену?", "a": "Отправьте запрос с датами. В течение 24 часов вы получите персональную программу и расчёт стоимости."}
        ]

        journeys.append({
            "code": en_p["code"],
            "slug": slug,
            "days": days,
            "nights": nights,
            "is_new": slug == "delhi-private-tour-2-days",
            "featured": slug in sig_slugs,
            "featured_order": sig_slugs.index(slug) + 1 if slug in sig_slugs else 99,
            "pace_code": pace_code(pace_en),
            "collections": cols,
            "regions": region_map.get(slug, []),
            "destinations": dests,
            "monuments": monuments,
            "hero_image": hero_image,
            "hero_alt": {"en": en_alt, "ru": ru_alt},
            "pricing": pricing,
            "month_scores": month_scores,
            "title": {"en": en_p["title"], "ru": ru_p["title"]},
            "card_title": {"en": ce["title"], "ru": cr["title"]},
            "meta_title": {"en": meta_title_en, "ru": meta_title_ru},
            "meta_description": {"en": en_p["meta_description"], "ru": ru_p["meta_description"]},
            "card_route": {"en": re.sub(r"\s*·\s*NEW", "", ce["rt"]), "ru": re.sub(r"\s*·\s*НОВИНКА", "", cr["rt"])},
            "card_blurb": {"en": ce["blurb"], "ru": cr["blurb"]},
            "route_line": {"en": en_p["route_line"], "ru": ru_p["route_line"]},
            "stops": {"en": en_p["stops"], "ru": ru_p["stops"]},
            "pace": {"en": pace_en, "ru": pace_ru},
            "best_time_short": {"en": en_p["facts"].get("best time", "Oct–Mar"), "ru": ru_p["facts"].get("лучшее время", ru_p["facts"].get("сезон", "окт–мар"))},
            "journey_type": {"en": type_en, "ru": type_ru},
            "lead": {"en": en_p["lead"], "ru": ru_p["lead"]},
            "overview": {"en": en_p["overview"], "ru": ru_p["overview"]},
            "schema_description": {"en": en_p["schema_description"], "ru": ru_p["schema_description"]},
            "highlights": {"en": highlights_en, "ru": highlights_ru},
            "itinerary": {"en": en_p["itinerary"], "ru": ru_p["itinerary"]},
            "best_time_summary": {"en": bt_sum_en, "ru": bt_sum_ru},
            "best_time_note": {"en": bt_note_en, "ru": bt_note_ru},
            "price_intro": {"en": p_intro_en, "ru": p_intro_ru},
            "price_note": {"en": en_p["price_note"], "ru": ru_p["price_note"]},
            "included": {"en": inc_en, "ru": inc_ru},
            "excluded": {"en": exc_en, "ru": exc_ru},
            "good_to_know": {"en": en_p["good_to_know"], "ru": ru_p["good_to_know"]},
            "faqs": {"en": faqs_en, "ru": faqs_ru},
        })

    assert len(journeys) == 23, f"Expected 23 private journeys, got {len(journeys)}"
    save_json("journeys.json", journeys)
    return journeys


def extract_destinations_and_monuments(urls: list[str]) -> None:
    en_idx = (ROOT / "destinations/index.html").read_text(encoding="utf-8")
    ru_idx = (ROOT / "ru/destinations/index.html").read_text(encoding="utf-8")

    def parse_dest_tiles(txt: str) -> dict[str, dict]:
        out = {}
        for m in re.finditer(
            r'<a class="tile" href="(?:\.\./)*(?:ru/)?destinations/([^/"]+)/">'
            r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"[^>]*>.*?'
            r'<h3>(.*?)</h3><p>(.*?)</p>',
            txt, re.S
        ):
            out[m.group(1)] = {
                "image": normalize_img(m.group(2)),
                "alt": unesc(m.group(3)).replace("Photo: ", "").replace("Фото: ", ""),
                "title": strip_tags(m.group(4)),
                "desc": strip_tags(m.group(5)),
            }
        return out

    de_tiles = parse_dest_tiles(en_idx)
    dr_tiles = parse_dest_tiles(ru_idx)
    dest_slugs = list(de_tiles.keys())

    destinations = []
    monuments = []

    for ds in dest_slugs:
        en_t = (ROOT / "destinations" / ds / "index.html").read_text(encoding="utf-8")
        ru_t = (ROOT / "ru/destinations" / ds / "index.html").read_text(encoding="utf-8")
        # Extract monument slugs in exact order from hub page
        mon_cards_en = re.findall(
            r'<a class="mon" href="(?:\.\./)*destinations/' + re.escape(ds) + r'/([^/"]+)/">'
            r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"[^>]*><span>(.*?)</span></a>',
            en_t, re.S
        )
        mon_cards_ru = {
            m[0]: (normalize_img(m[1]), unesc(m[2]).replace("Фото: ", ""), strip_tags(m[3]))
            for m in re.findall(
                r'<a class="mon" href="(?:\.\./)*ru/destinations/' + re.escape(ds) + r'/([^/"]+)/">'
                r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"[^>]*><span>(.*?)</span></a>',
                ru_t, re.S
            )
        }
        destinations.append({
            "slug": ds,
            "image": de_tiles[ds]["image"],
            "title": {"en": de_tiles[ds]["title"], "ru": dr_tiles[ds]["title"]},
            "meta_title": {"en": get_title(en_t).replace(" | India Private Guide", ""), "ru": clean_ru_text(get_title(ru_t).replace(" | India Private Guide", ""))},
            "description": {"en": de_tiles[ds]["desc"], "ru": dr_tiles[ds]["desc"]},
            "alt": {"en": de_tiles[ds]["alt"], "ru": dr_tiles[ds]["alt"]},
            "monument_slugs": list(dict.fromkeys(m[0] for m in mon_cards_en)),
        })

        seen_mon = set()
        for ms, m_img, m_alt, m_label in mon_cards_en:
            if (ds, ms) in seen_mon:
                continue
            seen_mon.add((ds, ms))
            en_mp = ROOT / "destinations" / ds / ms / "index.html"
            ru_mp = ROOT / "ru/destinations" / ds / ms / "index.html"
            if not en_mp.exists() or not ru_mp.exists():
                continue
            em = en_mp.read_text(encoding="utf-8")
            rm = ru_mp.read_text(encoding="utf-8")

            def parse_mon(t: str, lang: str) -> dict:
                h1 = strip_tags(re.search(r"<h1>(.*?)</h1>", t, re.S).group(1))
                sub_m = re.search(r"<h1>.*?</h1>\s*<p>(.*?)</p>", t, re.S)
                sub = strip_tags(sub_m.group(1)) if sub_m else ""
                hero_m = re.search(r'<section class="jh"><img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', t)
                h_img = normalize_img(hero_m.group(1)) if hero_m else ""
                facts = [
                    {"label": strip_tags(fl), "value": strip_tags(fv)}
                    for fl, fv in re.findall(r'<div class="fact"><span>(.*?)</span><b>(.*?)</b></div>', t, re.S)
                ]
                leads = [strip_tags(p) for p in re.findall(r'<p class=["\']?lead["\']?>(.*?)</p>', t, re.S)]
                # Separate last lead ("Why visit with a private guide") from overview leads
                why_m = re.search(r'<h2>(?:Why visit with a private guide|Почему стоит идти с частным гидом)</h2>\s*<p class=["\']?lead["\']?>(.*?)</p>', t, re.S)
                why_text = strip_tags(why_m.group(1)) if why_m else ""
                ov_m = re.search(r'<h2>(?:Overview|Обзор)</h2>(.*?)<h2>', t, re.S)
                overview = [strip_tags(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", ov_m.group(1), re.S)] if ov_m else leads[:1]
                look_m = re.search(r'<ul class="chips">(.*?)</ul>', t, re.S)
                look_for = [strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", look_m.group(1), re.S)] if look_m else []
                tips_m = re.search(r'<ul class=["\']?good["\']?>(.*?)</ul>', t, re.S)
                tips = [strip_tags(x) for x in re.findall(r"<li>(.*?)</li>", tips_m.group(1), re.S)] if tips_m else []
                # Nearby links (deduplicated)
                nb_m = re.search(r'<h2>(?:Nearby|Рядом)</h2>\s*<p>(.*?)</p>', t, re.S)
                nearby = []
                if nb_m:
                    for nm in re.finditer(r'href="(?:\.\./)*(?:ru/)?destinations/([^/]+)/([^/]+)/">(.*?)</a>', nb_m.group(1), re.S):
                        nearby.append({"region": nm.group(1), "slug": nm.group(2), "label": strip_tags(nm.group(3))})
                # Extra gallery photos (only filenames; build.py filters to existing on disk!)
                gal = [normalize_img(x) for x in re.findall(r'<div class="mon"><img[^>]+src="([^"]+)"', t)]
                # Clean schema description + meta description (no mid-word truncation!)
                s_addr = {}
                s_desc = ""
                for ld in get_jsonld(t):
                    if ld.get("@type") == "TouristAttraction":
                        s_desc = unesc(ld.get("description", ""))
                        s_addr = ld.get("address", {})
                raw_desc = s_desc or (overview[0] if overview else sub)
                meta_desc = clean_meta_desc(raw_desc, 155)
                if lang == "ru":
                    h1 = clean_ru_text(h1)
                    why_text = clean_ru_text(why_text)
                    meta_desc = clean_ru_text(meta_desc)
                return {
                    "title": h1,
                    "subtitle": sub,
                    "meta_title": clean_ru_text(get_title(t).replace(" | India Private Guide", "")) if lang == "ru" else get_title(t).replace(" | India Private Guide", ""),
                    "meta_description": meta_desc,
                    "schema_description": s_desc or raw_desc,
                    "address": s_addr,
                    "hero_image": h_img,
                    "facts": facts,
                    "overview": overview,
                    "look_for": look_for,
                    "tips": tips,
                    "why_guide": why_text,
                    "nearby": nearby,
                    "gallery": gal,
                }

            me = parse_mon(em, "en")
            mr = parse_mon(rm, "ru")
            ru_card = mon_cards_ru.get(ms, (m_img, m_label, mr["title"]))

            monuments.append({
                "region": ds,
                "slug": ms,
                "hero_image": me["hero_image"] or normalize_img(m_img),
                "card_label": {"en": strip_tags(m_label), "ru": ru_card[2]},
                "card_alt": {"en": unesc(m_alt).replace("Photo: ", ""), "ru": ru_card[1]},
                "title": {"en": me["title"], "ru": mr["title"]},
                "subtitle": {"en": me["subtitle"], "ru": mr["subtitle"]},
                "meta_title": {"en": me["meta_title"], "ru": mr["meta_title"]},
                "meta_description": {"en": me["meta_description"], "ru": mr["meta_description"]},
                "schema_description": {"en": me["schema_description"], "ru": mr["schema_description"]},
                "address": {"en": me["address"], "ru": mr["address"]},
                "facts": {"en": me["facts"], "ru": mr["facts"]},
                "overview": {"en": me["overview"], "ru": mr["overview"]},
                "look_for": {"en": me["look_for"], "ru": mr["look_for"]},
                "tips": {"en": me["tips"], "ru": mr["tips"]},
                "why_guide": {"en": me["why_guide"], "ru": mr["why_guide"]},
                "nearby": {"en": me["nearby"], "ru": mr["nearby"]},
                "gallery": me["gallery"],
            })

    save_json("destinations.json", destinations)
    save_json("monuments.json", monuments)


def extract_static_data() -> None:
    # Reviews
    re_t = (ROOT / "reviews/index.html").read_text(encoding="utf-8")
    rr_t = (ROOT / "ru/reviews/index.html").read_text(encoding="utf-8")
    parse_rev = lambda t: [
        {"stars": strip_tags(s), "text": strip_tags(p), "meta": strip_tags(sm)}
        for s, p, sm in re.findall(r'<div class="rev-card"><div class="rev-stars">(.*?)</div><p>(.*?)</p><small>(.*?)</small></div>', t, re.S)
    ]
    revs_en = parse_rev(re_t)
    revs_ru = parse_rev(rr_t)
    reviews = [
        {"stars": revs_en[i]["stars"], "text": {"en": revs_en[i]["text"], "ru": revs_ru[i]["text"]}, "meta": {"en": revs_en[i]["meta"], "ru": revs_ru[i]["meta"].replace("TripAdvisor Verified Theme", "Проверенная тема отзыва TripAdvisor")}}
        for i in range(len(revs_en))
    ]
    save_json("reviews.json", reviews)

    # FAQ / Terms
    fe_t = (ROOT / "terms-faq/index.html").read_text(encoding="utf-8")
    fr_t = (ROOT / "ru/terms-faq/index.html").read_text(encoding="utf-8")
    parse_faq = lambda t: [{"q": strip_tags(q), "a": strip_tags(a)} for q, a in re.findall(r'<div class="faq-item"><h3>(.*?)</h3><p>(.*?)</p></div>', t, re.S)]
    fq_en = parse_faq(fe_t)
    fq_ru = parse_faq(fr_t)
    faqs = [{"q": {"en": fq_en[i]["q"], "ru": fq_ru[i]["q"]}, "a": {"en": fq_en[i]["a"], "ru": fq_ru[i]["a"]}} for i in range(len(fq_en))]
    save_json("faq.json", faqs)

    # Photo Credits
    ce_t = (ROOT / "photo-credits/index.html").read_text(encoding="utf-8")
    cr_t = (ROOT / "ru/photo-credits/index.html").read_text(encoding="utf-8")
    parse_cred = lambda t: [{"title": strip_tags(b), "html": sp.strip()} for b, sp in re.findall(r'<li><b>(.*?)</b><span>(.*?)</span></li>', t, re.S)]
    cred_en = parse_cred(ce_t)
    cred_ru = parse_cred(cr_t)
    credits = [{"title": {"en": cred_en[i]["title"], "ru": cred_ru[i]["title"]}, "html": {"en": cred_en[i]["html"], "ru": cred_ru[i]["html"]}} for i in range(len(cred_en))]
    save_json("credits.json", credits)


def main() -> None:
    urls = get_sitemap_urls()
    print(f"Loaded {len(urls)} canonical URLs from sitemap.xml")
    build_site_json()
    extract_collections(urls)
    extract_journeys(urls)
    extract_destinations_and_monuments(urls)
    extract_static_data()
    print("Extraction complete — zero live HTML files modified.")


if __name__ == "__main__":
    main()
