#!/usr/bin/env python3
"""
India Private Guide — v36 Static Site Generator (GitHub Pages)
Regenerates every EN + RU HTML page, sitemap.xml, robots.txt, CNAME, .nojekyll
from /data/site.json, /data/departures.json, and /data/tours.json.
Usage: python3 build_site.py
"""
import os
import json
import html
import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(ROOT, "data/site.json"), "r", encoding="utf-8") as f:
    SITE = json.load(f)
with open(os.path.join(ROOT, "data/departures.json"), "r", encoding="utf-8") as f:
    DEPARTURES = json.load(f)
with open(os.path.join(ROOT, "data/tours.json"), "r", encoding="utf-8") as f:
    TOURS = json.load(f)

DOMAIN = SITE["domain"].rstrip("/")
GTM_ID = SITE["gtm_id"]
LASTMOD = SITE["lastmod"]

# Verify 15-day Go/No-Go rule on every departure
for d in DEPARTURES:
    start = datetime.date.fromisoformat(d["start_date"])
    expected_gng = (start - datetime.timedelta(days=15)).isoformat()
    assert d["gonogo_15d"] == expected_gng, f"Go/No-Go mismatch for {d['id']}: {d['gonogo_15d']} != {expected_gng}"

SITEMAP_URLS = []

def esc(s):
    return html.escape(str(s), quote=True)

def fmt_usd(n):
    return f"${int(n):,}"

def write_page(rel_path, content, add_sitemap=True, priority="0.8"):
    full = os.path.join(ROOT, rel_path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    if add_sitemap:
        url_path = rel_path.lstrip("/")
        if url_path == "index.html":
            loc = DOMAIN + "/"
        elif url_path.endswith("/index.html"):
            loc = DOMAIN + "/" + url_path[:-10]
        else:
            loc = DOMAIN + "/" + url_path
        SITEMAP_URLS.append((loc, priority))

def gtm_head():
    return f"""<!-- Google Tag Manager -->
<script>(function(w,d,s,l,i){{w[l]=w[l]||[];w[l].push({{'gtm.start':
new Date().getTime(),event:'gtm.js'}});var f=d.getElementsByTagName(s)[0],
j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
}})(window,document,'script','dataLayer','{GTM_ID}');</script>
<!-- End Google Tag Manager -->"""

def gtm_body():
    return f"""<!-- Google Tag Manager (noscript) -->
<noscript><iframe src="https://www.googletagmanager.com/ns.html?id={GTM_ID}"
height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>
<!-- End Google Tag Manager (noscript) -->"""

def layout(lang, path_en, path_ru, title, description, body_html, nav_active="", json_ld=None, add_sitemap=True, priority="0.8"):
    is_ru = lang == "ru"
    canonical_path = path_ru if is_ru else path_en
    canonical = DOMAIN + canonical_path
    alt_en = DOMAIN + path_en
    alt_ru = DOMAIN + path_ru
    prefix = "/ru" if is_ru else ""

    nav_items = (
        [
            (f"{prefix}/departures/", "Группы 2027", "departures"),
            (f"{prefix}/tours/", "23 частных тура", "tours"),
            (f"{prefix}/about/", "О гиде", "about"),
            (f"{prefix}/terms-faq/", "Условия и FAQ", "faq"),
            (f"{prefix}/plan/", "Запрос тура", "plan"),
        ]
        if is_ru
        else [
            (f"{prefix}/departures/", "2027 Groups", "departures"),
            (f"{prefix}/tours/", "23 Private Tours", "tours"),
            (f"{prefix}/about/", "About", "about"),
            (f"{prefix}/terms-faq/", "Terms & FAQ", "faq"),
            (f"{prefix}/plan/", "Plan Journey", "plan"),
        ]
    )

    nav_links_html = []
    for href, label, key in nav_items:
        cls = "nav-cta" if key == "plan" else ""
        curr = ' aria-current="page"' if nav_active == key else ""
        cls_attr = f' class="{cls}"' if cls else ""
        nav_links_html.append(f'        <a href="{href}"{cls_attr}{curr}>{esc(label)}</a>')

    ld_script = ""
    if json_ld:
        ld_script = f'\n<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>'

    brand_sub = "Лицензия Минтуризма IITG" if is_ru else "Ministry-Licensed IITG Guide"
    menu_label = "Открыть меню" if is_ru else "Toggle navigation menu"
    lang_href = path_en if is_ru else path_ru
    lang_lbl = "EN" if is_ru else "RU"
    lang_title = "English version" if is_ru else "Русская версия"
    skip_lbl = "Перейти к содержимому" if is_ru else "Skip to main content"

    # RU prioritizes VK + Telegram + Web Form (reliable in Russia); EN puts WhatsApp + Plan + Email
    if is_ru:
        dock_html = f"""<div class="mobile-dock" role="region" aria-label="Быстрые действия">
  <a href="{prefix}/departures/" class="dock-primary">Группы 2027</a>
  <a href="{SITE['tg_dm']}" target="_blank" rel="noopener">Telegram</a>
  <a href="{SITE['vk_url']}" target="_blank" rel="noopener">VK</a>
</div>"""
        footer_col2_title = "Навигация"
        footer_col3_title = "Прямая связь (без посредников)"
        footer_contact = f"""      <li><a href="{SITE['tg_dm']}" target="_blank" rel="noopener">Telegram: {esc(SITE['tg_handle'])}</a></li>
      <li><a href="{SITE['tg_channel']}" target="_blank" rel="noopener">Канал Telegram</a></li>
      <li><a href="{SITE['vk_url']}" target="_blank" rel="noopener">Сообщество VK</a></li>
      <li><a href="https://wa.me/{SITE['phone_wa']}" target="_blank" rel="noopener">WhatsApp: {esc(SITE['phone_display'])}</a></li>
      <li><a href="mailto:{SITE['email']}">{esc(SITE['email'])}</a></li>"""
        footer_blurb = "Викрамджит Сингх — всеиндийский лицензированный гид Министерства туризма Индии (IITG), опыт более 20 лет. Магистр русской литературы (JNU) и юрист (LL.B., DU)."
        footer_note = "Без комиссионных магазинов и скрытых наценок · Лично веду каждый маршрут."
        footer_privacy = "Политика конфиденциальности"
        footer_faq = "Условия и FAQ"
        footer_about = "О гиде"
        footer_tours = "23 частных тура"
        footer_deps = "Малые группы 2027"
    else:
        dock_html = f"""<div class="mobile-dock" role="region" aria-label="Quick actions">
  <a href="{prefix}/departures/" class="dock-primary">2027 Groups</a>
  <a href="{prefix}/tours/">23 Tours</a>
  <a href="https://wa.me/{SITE['phone_wa']}" target="_blank" rel="noopener">WhatsApp</a>
</div>"""
        footer_col2_title = "Explore"
        footer_col3_title = "Direct Desk"
        footer_contact = f"""      <li><a href="https://wa.me/{SITE['phone_wa']}" target="_blank" rel="noopener">WhatsApp: {esc(SITE['phone_display'])}</a></li>
      <li><a href="{SITE['tg_dm']}" target="_blank" rel="noopener">Telegram: {esc(SITE['tg_handle'])}</a></li>
      <li><a href="{SITE['fb_url']}" target="_blank" rel="noopener">Facebook Page</a></li>
      <li><a href="{SITE['ig_url']}" target="_blank" rel="noopener">Instagram @indiaprivateguide</a></li>
      <li><a href="mailto:{SITE['email']}">{esc(SITE['email'])}</a></li>"""
        footer_blurb = "Vikramjeet Singh — Pan-India IITG Licensed Guide, Ministry of Tourism, Government of India. 20+ years experience, M.A. Russian Literature (JNU), LL.B. (University of Delhi)."
        footer_note = "Zero forced shopping · Direct planning with your actual guide."
        footer_privacy = "Privacy Policy"
        footer_faq = "Terms & FAQ"
        footer_about = "About Vikramjeet"
        footer_tours = "23 Private Tours"
        footer_deps = "2027 Small Groups"

    doc = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
{gtm_head()}
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#0B132B">
<link rel="canonical" href="{esc(canonical)}">
<link rel="alternate" hreflang="en" href="{esc(alt_en)}">
<link rel="alternate" hreflang="ru" href="{esc(alt_ru)}">
<link rel="alternate" hreflang="x-default" href="{esc(alt_en)}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:site_name" content="{esc(SITE['brand'])}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/css/styles.css?v=36">{ld_script}
</head>
<body>
{gtm_body()}
<a href="#main" class="skip-link">{esc(skip_lbl)}</a>

<header class="site-header">
  <div class="container header-inner">
    <a href="{prefix}/" class="brand" aria-label="India Private Guide">
      <span class="brand-mark" aria-hidden="true">IPG</span>
      <span class="brand-text">
        <span class="brand-name">India Private Guide</span>
        <span class="brand-sub">{esc(brand_sub)}</span>
      </span>
    </a>

    <nav id="nav" class="nav-links" aria-label="{'Основная навигация' if is_ru else 'Primary navigation'}">
{chr(10).join(nav_links_html)}
    </nav>

    <div class="header-controls">
      <a href="{esc(lang_href)}" class="lang-switch" hreflang="{ 'en' if is_ru else 'ru' }" aria-label="{esc(lang_title)}">{esc(lang_lbl)}</a>
      <button type="button" id="bg" class="burger" aria-expanded="false" aria-controls="nav" aria-label="{esc(menu_label)}">
        <span></span><span></span><span></span>
      </button>
    </div>
  </div>
</header>
<div id="nav-backdrop" class="nav-backdrop" hidden></div>

<main id="main">
{body_html}
</main>

<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div>
        <h3>India Private Guide</h3>
        <p>{esc(footer_blurb)}</p>
        <p style="font-size:0.84rem;color:#BAC4D6;">{esc(SITE['address'])}</p>
      </div>
      <div>
        <h3>{esc(footer_col2_title)}</h3>
        <ul class="footer-links">
          <li><a href="{prefix}/departures/">{esc(footer_deps)}</a></li>
          <li><a href="{prefix}/tours/">{esc(footer_tours)}</a></li>
          <li><a href="{prefix}/about/">{esc(footer_about)}</a></li>
          <li><a href="{prefix}/terms-faq/">{esc(footer_faq)}</a></li>
          <li><a href="{prefix}/privacy/">{esc(footer_privacy)}</a></li>
        </ul>
      </div>
      <div>
        <h3>{esc(footer_col3_title)}</h3>
        <ul class="footer-links">
{footer_contact}
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <span>© 2026–2027 {esc(SITE['brand'])} · {esc(footer_note)}</span>
      <span><a href="{SITE['tripadvisor_url']}" target="_blank" rel="noopener">TripAdvisor Reviews →</a></span>
    </div>
  </div>
</footer>
{dock_html}
<script src="/assets/js/app.js?v=36" defer></script>
</body>
</html>"""

    rel = "index.html" if canonical_path == "/" else canonical_path.lstrip("/") + "index.html"
    write_page(rel, doc, add_sitemap=add_sitemap, priority=priority)

def departure_card(d, lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    url = f"{prefix}/departures/{d['slug']}/"
    plan_url = f"{prefix}/plan/?dep={d['id']}"
    dep_amt = round(d["price_3"] * d["deposit_pct"] / 100)
    tags = f"{d['season']} {d['tag_type']}"
    badge_cls = "badge badge-addon" if d["tag_type"] == "addon" else "badge badge-gold"
    title = d["title_ru"] if is_ru else d["title_en"]
    dates = d["dates_ru"] if is_ru else d["dates_en"]
    region = d["region_ru"] if is_ru else d["region_en"]
    summary = d["summary_ru"] if is_ru else d["summary_en"]
    hbadge = d["badge_ru"] if is_ru else d["badge_en"]
    days_lbl = f"{d['days']} дн." if is_ru else f"{d['days']} days"
    seats_lbl = f"{d['seats_left']}/{d['seats_total']} мест" if is_ru else f"{d['seats_left']}/{d['seats_total']} left"
    price_lbl = f"{fmt_usd(d['price_3'])} / чел." if is_ru else f"{fmt_usd(d['price_3'])} / pp"
    tier_lbl = "3★ B&B Land-Only · депозит 15%" if is_ru else "3★ B&B Land-Only · 15% deposit"
    btn_view = "Подробнее →" if is_ru else "View →"
    btn_res = "Бронь места" if is_ru else "Reserve a seat"
    gng_lbl = f"Go/No-Go: {d['gonogo_15d']}"

    return f"""    <article class="card" data-filter-tags="{tags}" style="--card-accent:{d['accent']}">
      <div class="card-visual">
        <div class="card-badges">
          <span class="{badge_cls}">{'ДОП. МОДУЛЬ' if is_ru else 'ADD-ON'}</span>
          <span class="badge">{esc(hbadge)}</span>
        </div>
        <div class="card-dates-overlay">{esc(dates)} · {esc(days_lbl)}</div>
      </div>
      <div class="card-body">
        <div class="card-route">{esc(region)}</div>
        <h3 class="card-title"><a href="{url}" data-track="view_departure" data-dep-id="{d['id']}" data-price="{d['price_3']}">{esc(title)}</a></h3>
        <p class="card-text">{esc(summary)}</p>
        <div class="card-meta-line">
          <div>
            <div class="price-strong">{esc(price_lbl)}</div>
            <div style="font-size:0.75rem;color:var(--muted);">{esc(tier_lbl)} (${dep_amt}) · {esc(gng_lbl)}</div>
          </div>
          <span class="seats-tag">{esc(seats_lbl)}</span>
        </div>
        <div class="card-actions">
          <a href="{url}" class="btn btn-outline btn-sm" data-track="view_departure" data-dep-id="{d['id']}" data-price="{d['price_3']}">{esc(btn_view)}</a>
          <a href="{plan_url}" class="btn btn-gold btn-sm" data-track="select_reserve_seat" data-dep-id="{d['id']}" data-price="{d['price_3']}">{esc(btn_res)}</a>
        </div>
      </div>
    </article>""" if d["tag_type"] == "addon" else f"""    <article class="card" data-filter-tags="{tags}" style="--card-accent:{d['accent']}">
      <div class="card-visual">
        <div class="card-badges">
          <span class="badge badge-gold">#{esc(d['num'])} · 2027</span>
          <span class="badge">{esc(hbadge)}</span>
        </div>
        <div class="card-dates-overlay">{esc(dates)} · {esc(days_lbl)}</div>
      </div>
      <div class="card-body">
        <div class="card-route">{esc(region)}</div>
        <h3 class="card-title"><a href="{url}" data-track="view_departure" data-dep-id="{d['id']}" data-price="{d['price_3']}">{esc(title)}</a></h3>
        <p class="card-text">{esc(summary)}</p>
        <div class="card-meta-line">
          <div>
            <div class="price-strong">{esc(price_lbl)}</div>
            <div style="font-size:0.75rem;color:var(--muted);">{esc(tier_lbl)} (${dep_amt}) · {esc(gng_lbl)}</div>
          </div>
          <span class="seats-tag">{esc(seats_lbl)}</span>
        </div>
        <div class="card-actions">
          <a href="{url}" class="btn btn-outline btn-sm" data-track="view_departure" data-dep-id="{d['id']}" data-price="{d['price_3']}">{esc(btn_view)}</a>
          <a href="{plan_url}" class="btn btn-gold btn-sm" data-track="select_reserve_seat" data-dep-id="{d['id']}" data-price="{d['price_3']}">{esc(btn_res)}</a>
        </div>
      </div>
    </article>"""

def tour_card(t, lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    url = f"{prefix}/tours/{t['slug']}/"
    plan_url = f"{prefix}/plan/?tour={t['code']}"
    pp = round(t["land_2p"] / 2)
    title = t["title_ru"] if is_ru else t["title_en"]
    route = t["route_ru"] if is_ru else t["route_en"]
    blurb = t["blurb_ru"] if is_ru else t["blurb_en"]
    cat = t["cat_ru"] if is_ru else t["cat_en"]
    pace = t["pace_ru"] if is_ru else t["pace_en"]
    days_lbl = f"{t['days']} дн." if is_ru else (f"{t['days']} day" if t["days"] == 1 else f"{t['days']} days")
    new_badge = f'<span class="badge badge-gold">{"НОВИНКА" if is_ru else "NEW"}</span>' if t.get("is_new") else ""
    price_lbl = f"от {fmt_usd(pp)} / чел." if is_ru else f"From {fmt_usd(pp)} / pp"
    sub_lbl = f"Land-Only (2 чел. = {fmt_usd(t['land_2p'])})" if is_ru else f"Land-Only (2 guests = {fmt_usd(t['land_2p'])})"
    btn_view = "Маршрут →" if is_ru else "View journey →"
    btn_plan = "Запросить расчёт" if is_ru else "Request quote"

    return f"""    <article class="card" data-filter-tags="{t['bucket']}" style="--card-accent:{t['accent']}">
      <div class="card-visual">
        <div class="card-badges">
          <span class="badge">{esc(t['code'])}</span>
          {new_badge}
          <span class="badge">{esc(pace)}</span>
        </div>
        <div class="card-dates-overlay">{esc(days_lbl)} · {esc(cat)}</div>
      </div>
      <div class="card-body">
        <div class="card-route">{esc(route)}</div>
        <h3 class="card-title"><a href="{url}">{esc(title)}</a></h3>
        <p class="card-text">{esc(blurb)}</p>
        <div class="card-meta-line">
          <div>
            <div class="price-strong">{esc(price_lbl)}</div>
            <div style="font-size:0.75rem;color:var(--muted);">{esc(sub_lbl)}</div>
          </div>
        </div>
        <div class="card-actions">
          <a href="{url}" class="btn btn-outline btn-sm">{esc(btn_view)}</a>
          <a href="{plan_url}" class="btn btn-navy btn-sm">{esc(btn_plan)}</a>
        </div>
      </div>
    </article>"""

def filter_bars_html(kind, lang):
    is_ru = lang == "ru"
    if kind == "departures":
        items = [
            ("all", "Все (11)" if is_ru else "All (11)"),
            ("winter", "Зима" if is_ru else "Winter"),
            ("spring", "Весна" if is_ru else "Spring"),
            ("summer", "Лето (Гималаи)" if is_ru else "Summer (Himalaya)"),
            ("autumn", "Осень и фестивали" if is_ru else "Autumn & Festivals"),
            ("addon", "Доп. модуль" if is_ru else "Add-On"),
        ]
        target = "#departures-grid"
    else:
        items = [
            ("all", "Все (23)" if is_ru else "All (23)"),
            ("1d", "1 день" if is_ru else "1 Day"),
            ("2-3d", "2–3 дня" if is_ru else "2–3 Days"),
            ("4-7d", "4–7 дней" if is_ru else "4–7 Days"),
            ("8-14d", "8–14 дней" if is_ru else "8–14 Days"),
            ("15d+", "15+ дней" if is_ru else "15+ Days"),
        ]
        target = "#tours-grid"
    btns = []
    for idx, (val, label) in enumerate(items):
        active_cls = " active" if idx == 0 else ""
        pressed = "true" if idx == 0 else "false"
        btns.append(f'      <button type="button" class="filter-btn{active_cls}" data-filter="{val}" aria-pressed="{pressed}">{esc(label)}</button>')
    return f"""    <div class="filter-bar" role="group" data-filter-group="{kind}" data-filter-target="{target}" aria-label="{'Фильтр' if is_ru else 'Filter'}">
{chr(10).join(btns)}
    </div>"""

# ---------------------------------------------------------------------------
# 1. HOMEPAGES (/ and /ru/) — EQUAL VISIBILITY FOR GROUPS & PRIVATE TOURS
# ---------------------------------------------------------------------------
def build_home(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    featured_deps = [d for d in DEPARTURES if d["num"] in ("1", "2", "3", "4", "6", "9")]
    featured_tours = [t for t in TOURS if t.get("featured")][:6]
    deps_cards = "\n".join(departure_card(d, lang) for d in featured_deps)
    tours_cards = "\n".join(tour_card(t, lang) for t in featured_tours)

    destinations = (
        [
            ("Дели", "Столица империй Моголов, султаната и колониальной эпохи (IND-02 и IND-02B).", f"{prefix}/tours/delhi-private-tour-2-days/"),
            ("Агра и Фатехпур-Сикри", "Тадж-Махал, форт Агры, Итимад-уд-Даула и заброшенная столица Акбара.", f"{prefix}/tours/agra-fatehpur-sikri-2-day-tour/"),
            ("Джайпур и Абханери", "Розовый город, горные форты и древний колодец Чанд-Баори.", f"{prefix}/tours/jaipur-abhaneri-2-day-tour/"),
            ("Кхаджурахо, Орчха и Гвалиор", "Храмы ЮНЕСКО, заповедник Панна и дворцы Центральной Индии.", f"{prefix}/tours/golden-triangle-khajuraho-8-days/"),
            ("Варанаси и Сарнатх", "Гхаты Ганга, вечернее аарти и модуль Дев Дипавали 2027.", f"{prefix}/departures/varanasi-dev-deepawali-addon-2027-11/"),
            ("Гималаи и долина Рерихов", "Шимла, Наггар, Манали, Спити и Ладакх в малых группах и частно.", f"{prefix}/departures/himachal-roerich-2027-05/"),
        ]
        if is_ru
        else [
            ("Delhi", "Mughal, Sultanate and colonial heritage side by side (IND-02 & IND-02B).", f"{prefix}/tours/delhi-private-tour-2-days/"),
            ("Agra & Fatehpur Sikri", "Taj Mahal, Agra Fort, Baby Taj and Akbar's abandoned capital.", f"{prefix}/tours/agra-fatehpur-sikri-2-day-tour/"),
            ("Jaipur & Abhaneri", "The Pink City, hill forts and geometric Chand Baori stepwell.", f"{prefix}/tours/jaipur-abhaneri-2-day-tour/"),
            ("Khajuraho, Orchha & Gwalior", "UNESCO temples, Panna tiger reserve and central Indian palaces.", f"{prefix}/tours/golden-triangle-khajuraho-8-days/"),
            ("Varanasi & Sarnath", "Ganges ghats, evening aarti and the 2027 Dev Deepawali add-on.", f"{prefix}/departures/varanasi-dev-deepawali-addon-2027-11/"),
            ("Himalayas & Roerich Valley", "Shimla, Naggar, Manali, Spiti and monsoon-proof Ladakh.", f"{prefix}/departures/himachal-roerich-2027-05/"),
        ]
    )
    dest_html = "\n".join(
        f'      <a class="dest-card" href="{href}"><h3>{esc(name)}</h3><p>{esc(desc)}</p></a>'
        for name, desc, href in destinations
    )

    if is_ru:
        eyebrow = "Государственная лицензия Минтуризма Индии (IITG) · 20+ лет опыта"
        h1 = "Индия лично с гидом — малые группы 2027 и частные туры"
        lead = "Два честных формата без автобусных толп, посредников и комиссионных магазинов: 10 фиксированных выездов малых групп (6–12 чел.) и 23 индивидуальных маршрута."
        cta_g, cta_p = "Малые группы 2027 (10+1)", "23 частных тура"
        trust = ["Всеиндийская лицензия IITG", "20+ лет опыта", "Русский и английский", "0 навязанного шопинга"]
        dc1_meta, dc1_h, dc1_p = "Фиксированные даты · 6–12 человек", "Малые группы 2027 года", "Раджастхан и тигры, Холи, Ардх-Кумбха Снан, долина Рерихов, Спити, Ладакх, Дивали, Пушкар, Дев Дипавали и Новый год."
        dc1_s, dc1_b1, dc1_b2 = "От $390 до $1 575 · депозит 15% · Go/No-Go за 15 дн.", "Смотреть даты 2027", "Все группы →"
        dc2_meta, dc2_h, dc2_p = "Ваш темп · 1–16 дней", "23 частных маршрута", "Личный автомобиль с кондиционером и один гид на всём пути. Включая новинку — 2-дневный тур по Дели (IND-02B)."
        dc2_s, dc2_b1, dc2_b2 = "От $95 / чел. · 4 тарифа отелей", "Выбрать частный тур", "Запрос плана →"
        sec_g_ey, sec_g_h, sec_g_p = "Календарь 2027", "Ближайшие малые группы 2027 года", "Подняты наверх главной страницы для быстрого доступа. Цены Land-Only (3★ B&B, twin), единое правило Go/No-Go — за 15 дней до выезда."
        sec_g_all = "Открыть все 10+1 дат →"
        sec_p_ey, sec_p_h, sec_p_p = "Индивидуальные маршруты", "Избранные частные туры (из 23)", "Гибкие даты, личный автомобиль и проверенный водитель. Любой маршрут адаптируется под ваши пожелания за 24 часа."
        sec_p_all = "Все 23 частных тура →"
        sec_d_ey, sec_d_h, sec_d_p = "Ключевые регионы", "Куда вы хотите отправиться?", "Путеводители и маршруты по главным культурным центрам Индии."
        sec_w_ey, sec_w_h = "Почему India Private Guide", "Один аккредитованный эксперт от начала до конца"
        pillars = [
            ("01", "Ваш ритм и комфорт", "Никаких шаблонных расписаний: начинаем в удобное время и задерживаемся там, где вам действительно интересно."),
            ("02", "Государственная лицензия IITG", "Официальная аккредитация Министерства туризма Индии на работу по всей стране, более 20 лет практики."),
            ("03", "Глубина на русском языке", "Магистр русского языка и литературы (JNU) и юридическое образование (LL.B., DU) — точность фактов и прозрачные условия."),
            ("04", "Без комиссионных магазинов", "Никаких навязанных заездов в лавки. Всё время принадлежит маршруту и памятникам."),
        ]
        guide_h, guide_p, guide_cta = "Намасте, я Викрамджит Сингх", "Более 20 лет я лично сопровождаю путешественников по великим крепостям, храмам и горным долинам Индии. Каждый запрос обрабатываю сам — без колл-центров и посредников.", "Подробнее об опыте →"
        title = "Индия с частным гидом | Малые группы 2027 и 23 частных тура"
        desc = "Викрамджит Сингх — лицензированный гид Министерства туризма Индии (IITG, 20+ лет). 10+1 малых групп на 2027 год и 23 частных тура на русском и английском."
    else:
        eyebrow = "Ministry of Tourism Licensed IITG Guide · 20+ Years Experience"
        h1 = "India, Guided Personally — 2027 Small Groups & Private Tours"
        lead = "Two transparent ways to travel without bus crowds, middlemen or forced shopping: 10+1 fixed-date 2027 small-group departures (6–12 guests) and 23 bespoke private journeys."
        cta_g, cta_p = "2027 Small Groups (10+1)", "Explore 23 Private Tours"
        trust = ["Pan-India IITG License", "20+ Years Guiding", "English & Russian", "Zero Forced Shopping"]
        dc1_meta, dc1_h, dc1_p = "Fixed Dates · 6–12 Guests", "2027 Small-Group Departures", "Rajasthan & Tigers, Holi, Ardh Kumbh Snan, Roerich Valley, Spiti, Ladakh, Diwali, Pushkar Fair, Dev Deepawali & New Year."
        dc1_s, dc1_b1, dc1_b2 = "$390–$1,575 · 15% deposit · 15-day Go/No-Go", "See 2027 Calendar", "All 10+1 Runs →"
        dc2_meta, dc2_h, dc2_p = "Your Pace · 1 to 16 Days", "23 Private Custom Tours", "Private AC vehicle, vetted driver and one licensed guide throughout—including our new 2-Day Delhi Immersion (IND-02B)."
        dc2_s, dc2_b1, dc2_b2 = "From $95 / pp · 4 hotel tiers", "Browse 23 Tours", "Plan Custom →"
        sec_g_ey, sec_g_h, sec_g_p = "2027 Calendar", "Featured 2027 Small-Group Departures", "Placed front and center so travelers never have to scroll to the bottom. Land-Only 3★ B&B twin-share pricing with a unified 15-day Go/No-Go window."
        sec_g_all = "View all 10+1 departures →"
        sec_p_ey, sec_p_h, sec_p_p = "Bespoke Private Journeys", "Signature Private Tours (from 23)", "Start when it suits you, linger where you are curious, and adjust any route to your travel dates within 24 hours."
        sec_p_all = "Browse all 23 private tours →"
        sec_d_ey, sec_d_h, sec_d_p = "Key Regions", "Where would you like to go?", "Core historical, spiritual and mountain regions covered across both formats."
        sec_w_ey, sec_w_h = "Why India Private Guide", "One accredited expert, start to finish"
        pillars = [
            ("01", "Your Pace", "Unhurried starts, zero bus-tour herding and complete freedom to linger at monuments that captivate you."),
            ("02", "Pan-India IITG License", "Government-licensed by the Ministry of Tourism, Government of India, with over two decades of fieldwork."),
            ("03", "Scholarly Depth", "M.A. in Russian Literature (JNU) and LL.B. (University of Delhi)—clear storytelling backed by transparent terms."),
            ("04", "Zero Forced Shopping", "No commission emporiums or detour traps. Every hour belongs solely to your itinerary."),
        ]
        guide_h, guide_p, guide_cta = "Namaste, I am Vikramjeet Singh", "For over twenty years I have led private journeys and small groups across Delhi, Agra, Rajasthan, Varanasi and the Himalayas—personally answering every inquiry within 24 hours.", "Read credentials & bio →"
        title = "India Private Guide | 2027 Small Groups & 23 Private Tours"
        desc = "Private and small-group tours of India led personally by Vikramjeet Singh (Pan-India IITG Licensed Guide, 20+ years). English & Russian."

    pillars_html = "\n".join(
        f'      <div class="pillar"><div class="pillar-num">{n}</div><h3>{esc(pt)}</h3><p style="font-size:0.9rem;color:var(--muted);margin:0;">{esc(pd)}</p></div>'
        for n, pt, pd in pillars
    )

    body = f"""<section class="hero">
  <div class="container">
    <span class="eyebrow eyebrow-light">{esc(eyebrow)}</span>
    <h1>{esc(h1)}</h1>
    <p class="hero-lead">{esc(lead)}</p>
    <div class="hero-ctas">
      <a href="#group-departures" class="btn btn-gold">{esc(cta_g)}</a>
      <a href="#private-tours" class="btn btn-outline-light">{esc(cta_p)}</a>
    </div>
    <ul class="trust-row">
      {"".join(f"<li>{esc(x)}</li>" for x in trust)}
    </ul>
  </div>
</section>

<section class="dual-strip" aria-label="{'Форматы путешествий' if is_ru else 'Tour formats'}">
  <div class="container">
    <div class="dual-grid">
      <article class="dual-card">
        <div>
          <div class="dual-meta">{esc(dc1_meta)}</div>
          <h2>{esc(dc1_h)}</h2>
          <p>{esc(dc1_p)}</p>
        </div>
        <div class="dual-stats">{esc(dc1_s)}</div>
        <div class="dual-actions">
          <a href="#group-departures" class="btn btn-gold btn-sm">{esc(dc1_b1)}</a>
          <a href="{prefix}/departures/" class="btn btn-outline btn-sm">{esc(dc1_b2)}</a>
        </div>
      </article>
      <article class="dual-card private-card">
        <div>
          <div class="dual-meta">{esc(dc2_meta)}</div>
          <h2>{esc(dc2_h)}</h2>
          <p>{esc(dc2_p)}</p>
        </div>
        <div class="dual-stats">{esc(dc2_s)}</div>
        <div class="dual-actions">
          <a href="#private-tours" class="btn btn-navy btn-sm">{esc(dc2_b1)}</a>
          <a href="{prefix}/plan/" class="btn btn-outline btn-sm">{esc(dc2_b2)}</a>
        </div>
      </article>
    </div>
  </div>
</section>

<section id="group-departures" class="section">
  <div class="container">
    <div class="section-head section-head-row">
      <div>
        <span class="eyebrow">{esc(sec_g_ey)}</span>
        <h2>{esc(sec_g_h)}</h2>
        <p>{esc(sec_g_p)}</p>
      </div>
      <a href="{prefix}/departures/" class="btn btn-gold">{esc(sec_g_all)}</a>
    </div>
    <div class="card-grid card-grid-2 card-grid-3">
{deps_cards}
    </div>
  </div>
</section>

<section id="private-tours" class="section section-alt">
  <div class="container">
    <div class="section-head section-head-row">
      <div>
        <span class="eyebrow">{esc(sec_p_ey)}</span>
        <h2>{esc(sec_p_h)}</h2>
        <p>{esc(sec_p_p)}</p>
      </div>
      <a href="{prefix}/tours/" class="btn btn-navy">{esc(sec_p_all)}</a>
    </div>
    <div class="card-grid card-grid-2 card-grid-3">
{tours_cards}
    </div>
  </div>
</section>

<section class="section">
  <div class="container">
    <div class="section-head">
      <span class="eyebrow">{esc(sec_d_ey)}</span>
      <h2>{esc(sec_d_h)}</h2>
      <p>{esc(sec_d_p)}</p>
    </div>
    <div class="dest-grid">
{dest_html}
    </div>
  </div>
</section>

<section class="section section-alt">
  <div class="container">
    <div class="section-head">
      <span class="eyebrow">{esc(sec_w_ey)}</span>
      <h2>{esc(sec_w_h)}</h2>
    </div>
    <div class="pillar-grid">
{pillars_html}
    </div>
  </div>
</section>

<section class="section section-navy">
  <div class="container" style="display:flex;flex-wrap:wrap;gap:24px;align-items:center;justify-content:space-between;">
    <div style="max-width:650px;">
      <span class="eyebrow eyebrow-light">IITG · M.A. (JNU) · LL.B. (DU)</span>
      <h2>{esc(guide_h)}</h2>
      <p style="margin:0;">{esc(guide_p)}</p>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:12px;">
      <a href="{prefix}/about/" class="btn btn-outline-light">{esc(guide_cta)}</a>
      <a href="{prefix}/plan/" class="btn btn-gold">{'Спланировать маршрут' if is_ru else 'Plan Your Journey'}</a>
    </div>
  </div>
</section>"""

    json_ld = {
        "@context": "https://schema.org",
        "@type": "TravelAgency",
        "name": SITE["brand"],
        "url": DOMAIN + ("/ru/" if is_ru else "/"),
        "email": SITE["email"],
        "telephone": SITE["phone_display"],
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "Vasant Kunj",
            "addressLocality": "New Delhi",
            "postalCode": "110070",
            "addressCountry": "IN"
        },
        "founder": {"@type": "Person", "name": SITE["guide_en"], "jobTitle": "Pan-India IITG Licensed Guide"},
        "sameAs": [SITE["vk_url"], SITE["tg_channel"], SITE["ig_url"], SITE["fb_url"]]
    }
    layout(lang, "/", "/ru/", title, desc, body, nav_active="", json_ld=json_ld, priority="1.0")

# ---------------------------------------------------------------------------
# 2. DEPARTURES HUB (/departures/ & /ru/departures/)
# ---------------------------------------------------------------------------
def build_departures_index(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    cards = "\n".join(departure_card(d, lang) for d in DEPARTURES)
    if is_ru:
        title = "Малые группы по Индии 2027 (6–12 чел.) | India Private Guide"
        desc = "10 фиксированных выездов + доп. модуль Варанаси Дев Дипавали на 2027 год с лицензированным гидом IITG. Цены Land-Only, депозит 15%, Go/No-Go за 15 дней."
        h1 = "Малые группы по Индии — сезон 2027 (10 + 1)"
        sub = "Лично с Викрамджитом Сингхом · 6–12 человек · цены Land-Only (3★ B&B, twin). Депозит 15%, решение Go/No-Go — за 15 дней до старта."
    else:
        title = "2027 Small-Group Departures in India (6–12 Guests) | India Private Guide"
        desc = "10 main 2027 fixed-date departures plus Varanasi Dev Deepawali add-on, personally led by IITG licensed guide Vikramjeet Singh. 15% deposit, 15-day Go/No-Go."
        h1 = "2027 Small-Group Departures (10 Main + 1 Add-On)"
        sub = "Personally led by Vikramjeet Singh · 6–12 guests · Land-Only 3★ B&B twin-share pricing. 15% refundable deposit, unified 15-day Go/No-Go window."

    body = f"""<section class="page-hero">
  <div class="container">
    <ul class="breadcrumb"><li><a href="{prefix}/">{'Главная' if is_ru else 'Home'}</a> /</li><li>{'Группы 2027' if is_ru else '2027 Groups'}</li></ul>
    <h1>{esc(h1)}</h1>
    <p>{esc(sub)}</p>
  </div>
</section>
<section class="section">
  <div class="container">
{filter_bars_html("departures", lang)}
    <p style="font-size:0.88rem;color:var(--muted);margin-bottom:16px;">{'Показано выездов:' if is_ru else 'Showing departures:'} <strong data-filter-count="departures">{len(DEPARTURES)}</strong></p>
    <div id="departures-grid" class="card-grid card-grid-2 card-grid-3">
{cards}
    </div>
    <div class="callout" style="margin-top:28px;">
      <strong>{'Единые условия бронирования 2027:' if is_ru else 'Unified 2027 Booking Terms:'}</strong>
      {'Пакет Land-Only (авиабилеты, виза и страховка отдельно). Если к контрольной дате Go/No-Go (за 15 дней до выезда) не набирается минимум (6 чел., для модуля Варанаси — 4 чел.), депозит 15% возвращается на 100% или переносится на частный маршрут.' if is_ru else 'Land-Only package (flights, visa and insurance excluded). If minimum group size (6 guests; 4 for Varanasi add-on) is not reached by the 15-day Go/No-Go date, your 15% deposit is refunded 100% or credited toward a custom private tour.'}
      <a href="{prefix}/terms-faq/">{'Все условия и FAQ →' if is_ru else 'Full Terms & FAQ →'}</a>
    </div>
  </div>
</section>"""
    layout(lang, "/departures/", "/ru/departures/", title, desc, body, nav_active="departures", priority="0.95")

# ---------------------------------------------------------------------------
# 3. INDIVIDUAL DEPARTURE DETAIL PAGES
# ---------------------------------------------------------------------------
def build_departure_detail(d, lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    title_txt = d["title_ru"] if is_ru else d["title_en"]
    dates = d["dates_ru"] if is_ru else d["dates_en"]
    region = d["region_ru"] if is_ru else d["region_en"]
    summary = d["summary_ru"] if is_ru else d["summary_en"]
    hlist = d["highlights_ru"] if is_ru else d["highlights_en"]
    dep_amt = round(d["price_3"] * d["deposit_pct"] / 100)
    plan_url = f"{prefix}/plan/?dep={d['id']}"

    tier_rows = [f'<tr><td>3★ Comfort B&B (twin)</td><td><strong>{fmt_usd(d["price_3"])}</strong> / {"чел." if is_ru else "pp"}</td><td>{fmt_usd(round(d["price_3"]*0.15))}</td></tr>']
    if d.get("price_4"):
        tier_rows.append(f'<tr><td>4★ Superior B&B (twin)</td><td><strong>{fmt_usd(d["price_4"])}</strong> / {"чел." if is_ru else "pp"}</td><td>{fmt_usd(round(d["price_4"]*0.15))}</td></tr>')
    if d.get("price_5"):
        tier_rows.append(f'<tr><td>5★ Luxury B&B (twin)</td><td><strong>{fmt_usd(d["price_5"])}</strong> / {"чел." if is_ru else "pp"}</td><td>{fmt_usd(round(d["price_5"]*0.15))}</td></tr>')

    itin_html = ""
    if d.get("itinerary_days"):
        lis = []
        for de, dr, te, tr in d["itinerary_days"]:
            lis.append(f'<li><div class="itin-day">{esc(dr if is_ru else de)}</div><div>{esc(tr if is_ru else te)}</div></li>')
        itin_html = f'<h2>{"План по дням" if is_ru else "Day-by-Day Itinerary"}</h2><ul class="itin-list">{"".join(lis)}</ul>'
    else:
        note = d["itinerary_note_ru"] if is_ru else d["itinerary_note_en"]
        itin_html = f'<h2>{"Краткая структура маршрута" if is_ru else "Route Outline"}</h2><p>{esc(note)}</p>'

    if is_ru:
        incl = ["Кондиционированный Tempo Traveller / Innova Crysta с водителем, топливом и дорожными сборами", "Личное сопровождение гида IITG (Викрамджит Сингх)", f"{d['nights']} ночей в отелях выбранной категории с завтраками (twin)", "Входные билеты на памятники, сафари и пропуска по программе"]
        excl = ["Международные и внутренние авиабилеты", "Виза (для граждан РФ доступна e-Visa — проверяйте актуальные сборы на indianvisaonline.gov.in)", "Медицинская страховка", "Обеды, ужины, напитки и чаевые"]
        page_title = f"{title_txt} ({dates}) | India Private Guide"
        contact_cta = f'<a href="{SITE["tg_dm"]}" target="_blank" rel="noopener" class="btn btn-outline" style="width:100%;margin-top:8px;">Спросить в Telegram</a>'
    else:
        incl = ["AC Tempo Traveller / Innova Crysta with vetted driver, fuel, tolls & taxes", "Personally led by Pan-India IITG Licensed Guide Vikramjeet Singh", f"{d['nights']} nights B&B accommodation (twin share) in selected tier", "Listed monument entries, safari tickets and required permits"]
        excl = ["International & domestic flights", "Indian visa (verify live e-Visa fees on indianvisaonline.gov.in)", "Travel & medical insurance", "Lunches, dinners, drinks and tips"]
        page_title = f"{title_txt} ({dates}) | India Private Guide"
        contact_cta = f'<a href="https://wa.me/{SITE["phone_wa"]}" target="_blank" rel="noopener" class="btn btn-outline" style="width:100%;margin-top:8px;">Ask on WhatsApp</a>'

    body = f"""<section class="page-hero" data-page-departure-id="{d['id']}" data-page-price="{d['price_3']}">
  <div class="container">
    <ul class="breadcrumb">
      <li><a href="{prefix}/">{'Главная' if is_ru else 'Home'}</a> /</li>
      <li><a href="{prefix}/departures/">{'Группы 2027' if is_ru else '2027 Groups'}</a> /</li>
      <li>{esc(d['short_ru'] if is_ru else d['short_en'])}</li>
    </ul>
    <span class="eyebrow eyebrow-light">SKU: {esc(d['sku'])} · {esc(dates)}</span>
    <h1>{esc(title_txt)}</h1>
    <p>{esc(summary)}</p>
  </div>
</section>

<section class="section">
  <div class="container detail-layout">
    <div>
      <h2>{'Главные акценты' if is_ru else 'Overview & Highlights'}</h2>
      <ul class="clean-list">
        {"".join(f"<li>{esc(x)}</li>" for x in hlist)}
      </ul>

      <h2>{'Варианты отелей (Land-Only, twin)' if is_ru else 'Hotel Tier Options (Land-Only, twin)'}</h2>
      <div class="table-scroll">
        <table class="tier-table">
          <thead><tr><th>{'Категория' if is_ru else 'Tier'}</th><th>{'Цена за чел.' if is_ru else 'Per Person'}</th><th>{'Депозит 15%' if is_ru else '15% Deposit'}</th></tr></thead>
          <tbody>{"".join(tier_rows)}</tbody>
        </table>
      </div>
      <p style="font-size:0.84rem;color:var(--muted);margin-top:8px;">{'Доплата за одноместное размещение:' if is_ru else 'Single supplement:'} <strong>+{fmt_usd(d['single_supp'])}</strong> · {'Тарифы билетов действительны на дату бронирования (коррекция строго по факту госсборов).' if is_ru else 'Monument fees are pass-through costs adjusted strictly at cost if official rates change.'}</p>

      {itin_html}

      <h2>{'Включено и не включено' if is_ru else 'Included & Excluded'}</h2>
      <div class="card-grid card-grid-2">
        <div class="pillar">
          <h3>{'Включено' if is_ru else 'Included'}</h3>
          <ul class="clean-list" style="margin:0;">{"".join(f"<li>{esc(x)}</li>" for x in incl)}</ul>
        </div>
        <div class="pillar">
          <h3>{'Не включено' if is_ru else 'Not Included'}</h3>
          <ul class="clean-list" style="margin:0;">{"".join(f"<li>{esc(x)}</li>" for x in excl)}</ul>
        </div>
      </div>

      <div class="callout">
        <strong>Go / No-Go — {esc(d['gonogo_15d'])}</strong>
        ({'за 15 дней до старта' if is_ru else '15 days before departure'}): {'при недоборе минимума' if is_ru else 'if the minimum of'} ({d['min_guests']} {'участников' if is_ru else 'guests'}) {'депозит возвращается 100% или переносится на частный тур.' if is_ru else 'is not reached, deposits are refunded 100% or credited to a private tour.'}
      </div>
    </div>

    <aside class="info-box sticky-box">
      <h3 style="margin-bottom:4px;">{esc(fmt_usd(d['price_3']))} <span style="font-size:0.9rem;color:var(--muted);font-weight:400;">/ {'чел. (3★ B&B)' if is_ru else 'pp (3★ B&B)'}</span></h3>
      <table class="kv-table">
        <tr><th>{'Даты' if is_ru else 'Dates'}</th><td>{esc(dates)}</td></tr>
        <tr><th>{'Длительность' if is_ru else 'Duration'}</th><td>{d['days']} {'дн.' if is_ru else 'days'} / {d['nights']} {'ноч.' if is_ru else 'nts'}</td></tr>
        <tr><th>{'Группа' if is_ru else 'Group size'}</th><td>{d['min_guests']}–{d['seats_total']} {'чел.' if is_ru else 'guests'}</td></tr>
        <tr><th>{'Депозит (15%)' if is_ru else 'Deposit (15%)'}</th><td>{fmt_usd(dep_amt)} / {'чел.' if is_ru else 'pp'}</td></tr>
        <tr><th>Go / No-Go</th><td>{esc(d['gonogo_15d'])}</td></tr>
        <tr><th>{'Маршрут' if is_ru else 'Route'}</th><td>{esc(region)}</td></tr>
      </table>
      <a href="{plan_url}" class="btn btn-gold" style="width:100%;" data-track="select_reserve_seat" data-dep-id="{d['id']}" data-price="{d['price_3']}">{'Забронировать место' if is_ru else 'Reserve a Seat'}</a>
      {contact_cta}
    </aside>
  </div>
</section>"""

    ld = {
        "@context": "https://schema.org",
        "@type": "TouristTrip",
        "name": title_txt,
        "description": summary,
        "touristType": "Small-group cultural travelers",
        "offers": {"@type": "Offer", "price": d["price_3"], "priceCurrency": "USD", "availability": "https://schema.org/InStock", "url": DOMAIN + f"{prefix}/departures/{d['slug']}/"}
    }
    layout(lang, f"/departures/{d['slug']}/", f"/ru/departures/{d['slug']}/", page_title, summary, body, nav_active="departures", json_ld=ld, priority="0.85")

# ---------------------------------------------------------------------------
# 4. TOURS HUB (/tours/ & /ru/tours/)
# ---------------------------------------------------------------------------
def build_tours_index(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    cards = "\n".join(tour_card(t, lang) for t in TOURS)
    if is_ru:
        title = "23 частных тура по Индии | India Private Guide"
        desc = "Все 23 индивидуальных маршрута по Индии от 1 до 16 дней с русскоязычным гидом IITG — включая новинку IND-02B (Дели за 2 дня). Без посредников."
        h1 = "23 частных маршрута по Индии"
        sub = "Индивидуально с личным авто с кондиционером и лицензированным гидом IITG (от 1 до 16 дней). Любой маршрут адаптируется под ваши даты и отели."
    else:
        title = "23 Private Guided Tours of India | India Private Guide"
        desc = "All 23 bespoke private tours across India (1 to 16 days) including the new IND-02B 2-Day Delhi Immersion. Direct pricing with your IITG licensed guide."
        h1 = "23 Private Custom Journeys"
        sub = "Private AC vehicle, vetted driver and one Ministry-licensed guide throughout (1 to 16 days). Every itinerary is tailored around your pace and hotel tier."

    body = f"""<section class="page-hero">
  <div class="container">
    <ul class="breadcrumb"><li><a href="{prefix}/">{'Главная' if is_ru else 'Home'}</a> /</li><li>{'Частные туры' if is_ru else 'Private Tours'}</li></ul>
    <h1>{esc(h1)}</h1>
    <p>{esc(sub)}</p>
  </div>
</section>
<section class="section">
  <div class="container">
{filter_bars_html("tours", lang)}
    <p style="font-size:0.88rem;color:var(--muted);margin-bottom:16px;">{'Показано маршрутов:' if is_ru else 'Showing tours:'} <strong data-filter-count="tours">{len(TOURS)}</strong></p>
    <div id="tours-grid" class="card-grid card-grid-2 card-grid-3">
{cards}
    </div>
  </div>
</section>"""
    layout(lang, "/tours/", "/ru/tours/", title, desc, body, nav_active="tours", priority="0.95")

# ---------------------------------------------------------------------------
# 5. INDIVIDUAL PRIVATE TOUR DETAIL PAGES
# ---------------------------------------------------------------------------
def build_tour_detail(t, lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    title_txt = t["title_ru"] if is_ru else t["title_en"]
    route = t["route_ru"] if is_ru else t["route_en"]
    blurb = t["blurb_ru"] if is_ru else t["blurb_en"]
    cat = t["cat_ru"] if is_ru else t["cat_en"]
    pace = t["pace_ru"] if is_ru else t["pace_en"]
    pp_land = round(t["land_2p"] / 2)
    pp_4 = round(t["tier4_2p"] / 2)
    plan_url = f"{prefix}/plan/?tour={t['code']}"

    rows = [
        f'<tr><td>{"Land-Only (свои отели)" if is_ru else "Land-Only (you book hotels)"}</td><td><strong>{fmt_usd(t["land_2p"])}</strong></td><td>{fmt_usd(pp_land)} / {"чел." if is_ru else "pp"}</td></tr>'
    ]
    if t["nights"] > 0:
        rows.append(f'<tr><td>{"4★ Boutique & Heritage B&B" if is_ru else "4★ Boutique & Heritage B&B"}</td><td><strong>{fmt_usd(t["tier4_2p"])}</strong></td><td>{fmt_usd(pp_4)} / {"чел." if is_ru else "pp"}</td></tr>')
        rows.append(f'<tr><td>{"5★ Luxury / Palaces" if is_ru else "5★ Luxury / Palaces"}</td><td>{"По запросу" if is_ru else "Quoted on dates"}</td><td>—</td></tr>')

    contact_btn = (
        f'<a href="{SITE["tg_dm"]}" target="_blank" rel="noopener" class="btn btn-outline" style="width:100%;margin-top:8px;">Обсудить в Telegram</a>'
        if is_ru
        else f'<a href="https://wa.me/{SITE["phone_wa"]}" target="_blank" rel="noopener" class="btn btn-outline" style="width:100%;margin-top:8px;">Chat on WhatsApp</a>'
    )

    body = f"""<section class="page-hero">
  <div class="container">
    <ul class="breadcrumb">
      <li><a href="{prefix}/">{'Главная' if is_ru else 'Home'}</a> /</li>
      <li><a href="{prefix}/tours/">{'Частные туры' if is_ru else 'Private Tours'}</a> /</li>
      <li>{esc(t['code'])}</li>
    </ul>
    <span class="eyebrow eyebrow-light">{esc(t['code'])} · {esc(cat)} · {esc(pace)}</span>
    <h1>{esc(title_txt)}</h1>
    <p>{esc(blurb)}</p>
  </div>
</section>

<section class="section">
  <div class="container detail-layout">
    <div>
      <h2>{'Маршрут и формат' if is_ru else 'Route & Format'}</h2>
      <p><strong>{esc(route)}</strong> — {t['days']} {'дн.' if is_ru else 'days'} / {t['nights']} {'ноч.' if is_ru else 'nights'}. {'Каждый этап настраивается под время прилёта, ваш ритм и интересы. Подробную программу по дням я отправляю лично в течение 24 часов.' if is_ru else 'Every stage adapts to your arrival timing, pace and interests. I send a tailored day-by-day draft personally within 24 hours.'}</p>

      <h2>{'Ориентировочные тарифы (для 2 гостей)' if is_ru else 'Indicative Pricing (2 Guests)'}</h2>
      <div class="table-scroll">
        <table class="tier-table">
          <thead><tr><th>{'Уровень' if is_ru else 'Option'}</th><th>{'За двоих' if is_ru else 'Total (2 guests)'}</th><th>{'На человека' if is_ru else 'Per Person'}</th></tr></thead>
          <tbody>{"".join(rows)}</tbody>
        </table>
      </div>
      <p style="font-size:0.84rem;color:var(--muted);margin-top:8px;">{'Точная стоимость зависит от сезона, количества участников и выбранных отелей. Без скрытых комиссий и обязательного шопинга.' if is_ru else 'Final quotes adjust transparently for season, group size (1–8+ guests) and live hotel availability. Zero forced shopping.'}</p>

      <h2>{'Базовые условия' if is_ru else 'Standard Terms'}</h2>
      <ul class="clean-list">
        <li>{'Включено: личный автомобиль с кондиционером и водителем, услуги гида IITG, топливо, платные дороги и парковки.' if is_ru else 'Included: Private AC vehicle with vetted driver, Pan-India IITG licensed guide, fuel, tolls and parking.'}</li>
        <li>{'Не включено: международные и внутренние перелёты, виза, страховка, обеды/ужины, напитки и чаевые.' if is_ru else 'Excluded: International & domestic flights, visa, travel insurance, lunches/dinners, drinks and tips.'}</li>
        <li>{'Предоплата: 15–30% для пакетов с отелями; для Land-Only возможна оплата на месте в Дели по договорённости.' if is_ru else 'Payment: 15–30% deposit for hotel-inclusive packages; Land-Only Tier 1 can be confirmed with flight screenshots and settled on Day 1 in Delhi.'}</li>
      </ul>
    </div>

    <aside class="info-box sticky-box">
      <h3 style="margin-bottom:4px;">{'от' if is_ru else 'From'} {fmt_usd(pp_land)} <span style="font-size:0.9rem;color:var(--muted);font-weight:400;">/ {'чел. (Land-Only)' if is_ru else 'pp (Land-Only)'}</span></h3>
      <table class="kv-table">
        <tr><th>{'Код тура' if is_ru else 'Tour Code'}</th><td>{esc(t['code'])}</td></tr>
        <tr><th>{'Длительность' if is_ru else 'Duration'}</th><td>{t['days']} {'дн.' if is_ru else 'days'} / {t['nights']} {'ноч.' if is_ru else 'nights'}</td></tr>
        <tr><th>{'Темп' if is_ru else 'Pace'}</th><td>{esc(pace)}</td></tr>
        <tr><th>{'Языки' if is_ru else 'Languages'}</th><td>{'Русский, English' if is_ru else 'English, Russian'}</td></tr>
      </table>
      <a href="{plan_url}" class="btn btn-gold" style="width:100%;">{'Запросить расчёт' if is_ru else 'Request Tailored Quote'}</a>
      {contact_btn}
    </aside>
  </div>
</section>"""

    ld = {
        "@context": "https://schema.org",
        "@type": "TouristTrip",
        "name": title_txt,
        "description": blurb,
        "offers": {"@type": "Offer", "price": pp_land, "priceCurrency": "USD", "url": DOMAIN + f"{prefix}/tours/{t['slug']}/"}
    }
    layout(lang, f"/tours/{t['slug']}/", f"/ru/tours/{t['slug']}/", f"{title_txt} | India Private Guide", blurb, body, nav_active="tours", json_ld=ld, priority="0.8")

# ---------------------------------------------------------------------------
# 6. PLAN / RESERVE FORM (/plan/ & /ru/plan/) — WEB3FORMS INTEGRATION
# ---------------------------------------------------------------------------
def build_plan(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""

    dep_opts = [
        f'<option value="{d["id"]}">[2027] {esc(d["dates_ru"] if is_ru else d["dates_en"])} · {esc(d["short_ru"] if is_ru else d["short_en"])} ({fmt_usd(d["price_3"])})</option>'
        for d in DEPARTURES
    ]
    tour_opts = [
        f'<option value="{t["code"]}">{esc(t["code"])} · {esc(t["title_ru"] if is_ru else t["title_en"])}</option>'
        for t in TOURS
    ]

    if is_ru:
        title = "Спланировать поездку или забронировать место | India Private Guide"
        desc = "Оставьте заявку на частный тур или место в малой группе 2027 года — Викрамджит ответит лично в течение 24 часов."
        h1 = "Спланировать частный тур или забронировать место"
        sub = "Отвечу лично с программой по дням и прозрачным расчётом в течение 24 часов."
        lbl_j, lbl_name, lbl_contact, lbl_dates, lbl_guests, lbl_tier, lbl_lang, lbl_notes, lbl_btn = (
            "Маршрут или малая группа 2027", "Ваше имя", "Telegram, email или WhatsApp",
            "Примерные даты или месяц", "Количество гостей", "Категория отелей",
            "Язык экскурсий", "Пожелания и вопросы", "Отправить запрос"
        )
        not_decided = "Ещё не определился — помогите выбрать"
        tier_opts = '<option value="3-star">3★ Comfort B&amp;B (базовый для групп)</option><option value="4-star">4★ Boutique &amp; Heritage</option><option value="5-star">5★ Luxury / Palaces</option><option value="land-only">Land-Only (гид и авто, отели мои)</option>'
        direct_box = f"""<aside class="info-box">
      <h3>Написать напрямую</h3>
      <p style="font-size:0.9rem;color:var(--muted);">Для пользователей из РФ наиболее стабильно работают Telegram, VK и форма на сайте.</p>
      <a href="{SITE['tg_dm']}" target="_blank" rel="noopener" class="btn btn-gold" style="width:100%;margin-bottom:8px;">Telegram: {esc(SITE['tg_handle'])}</a>
      <a href="{SITE['vk_url']}" target="_blank" rel="noopener" class="btn btn-navy" style="width:100%;margin-bottom:8px;">Сообщения VK</a>
      <a href="https://wa.me/{SITE['phone_wa']}" target="_blank" rel="noopener" class="btn btn-outline" style="width:100%;margin-bottom:8px;">WhatsApp</a>
      <a href="mailto:{SITE['email']}" class="btn btn-outline" style="width:100%;">{esc(SITE['email'])}</a>
    </aside>"""
    else:
        title = "Plan Your Private Journey or Reserve a Seat | India Private Guide"
        desc = "Request a custom private itinerary or reserve a seat on a 2027 small-group departure. Personal reply within 24 hours."
        h1 = "Plan Your Journey or Reserve a Seat"
        sub = "Share your dates and interests—I will personally reply with a tailored plan and transparent quote within 24 hours."
        lbl_j, lbl_name, lbl_contact, lbl_dates, lbl_guests, lbl_tier, lbl_lang, lbl_notes, lbl_btn = (
            "Journey or 2027 Group Departure", "Your name", "WhatsApp, Telegram or email",
            "Travel dates or month", "Number of guests", "Hotel & comfort style",
            "Preferred guiding language", "Special interests & notes", "Request tailored itinerary"
        )
        not_decided = "Not decided yet — help me design a route"
        tier_opts = '<option value="3-star">3★ Comfort B&amp;B (Group Base)</option><option value="4-star">4★ Boutique &amp; Heritage</option><option value="5-star">5★ Luxury / Palaces</option><option value="land-only">Private Guide &amp; Car Only (Land-Only)</option>'
        direct_box = f"""<aside class="info-box">
      <h3>Message Directly</h3>
      <p style="font-size:0.9rem;color:var(--muted);">No call centers—every message goes directly to Vikramjeet Singh in New Delhi.</p>
      <a href="https://wa.me/{SITE['phone_wa']}" target="_blank" rel="noopener" class="btn btn-gold" style="width:100%;margin-bottom:8px;">WhatsApp {esc(SITE['phone_display'])}</a>
      <a href="{SITE['tg_dm']}" target="_blank" rel="noopener" class="btn btn-navy" style="width:100%;margin-bottom:8px;">Telegram {esc(SITE['tg_handle'])}</a>
      <a href="mailto:{SITE['email']}" class="btn btn-outline" style="width:100%;">{esc(SITE['email'])}</a>
    </aside>"""

    body = f"""<section class="page-hero">
  <div class="container">
    <ul class="breadcrumb"><li><a href="{prefix}/">{'Главная' if is_ru else 'Home'}</a> /</li><li>{'Запрос' if is_ru else 'Plan'}</li></ul>
    <h1>{esc(h1)}</h1>
    <p>{esc(sub)}</p>
  </div>
</section>
<section class="section">
  <div class="container detail-layout">
    <form id="ipg-plan-form" class="info-box" action="https://api.web3forms.com/submit" method="POST">
      <input type="hidden" name="access_key" value="{SITE['web3forms_key']}">
      <input type="hidden" name="subject" value="India Private Guide — v36 Inquiry ({lang.upper()})">
      <input type="hidden" name="from_name" value="indiaprivateguide.com">
      <input type="checkbox" name="botcheck" class="honeypot" tabindex="-1" autocomplete="off" aria-hidden="true">

      <div class="form-grid">
        <div class="field">
          <label for="journey">{esc(lbl_j)}</label>
          <select id="journey" name="journey">
            <option value="">{esc(not_decided)}</option>
            <optgroup label="{'Малые группы 2027' if is_ru else '2027 Small-Group Departures'}">
              {"".join(dep_opts)}
            </optgroup>
            <optgroup label="{'23 частных тура' if is_ru else '23 Private Tours'}">
              {"".join(tour_opts)}
            </optgroup>
          </select>
        </div>
        <div class="form-grid form-grid-2">
          <div class="field">
            <label for="name">{esc(lbl_name)} *</label>
            <input id="name" name="name" type="text" required autocomplete="name">
          </div>
          <div class="field">
            <label for="contact">{esc(lbl_contact)} *</label>
            <input id="contact" name="contact" type="text" required>
          </div>
        </div>
        <div class="form-grid form-grid-2">
          <div class="field">
            <label for="dates">{esc(lbl_dates)}</label>
            <input id="dates" name="dates" type="text" placeholder="e.g. April 2027">
          </div>
          <div class="field">
            <label for="guests">{esc(lbl_guests)}</label>
            <select id="guests" name="guests">
              <option value="1">1</option><option value="2" selected>2</option><option value="3-4">3–4</option><option value="5-8">5–8</option><option value="9+">9+</option>
            </select>
          </div>
        </div>
        <div class="form-grid form-grid-2">
          <div class="field">
            <label for="tier">{esc(lbl_tier)}</label>
            <select id="tier" name="hotel_tier">{tier_opts}</select>
          </div>
          <div class="field">
            <label for="language">{esc(lbl_lang)}</label>
            <select id="language" name="guiding_language">
              <option value="ru" {'selected' if is_ru else ''}>Русский</option>
              <option value="en" {'' if is_ru else 'selected'}>English</option>
            </select>
          </div>
        </div>
        <div class="field">
          <label for="notes">{esc(lbl_notes)}</label>
          <textarea id="notes" name="message"></textarea>
        </div>
        <button type="submit" class="btn btn-gold">{esc(lbl_btn)}</button>
        <div id="plan-status" class="form-status" role="status" aria-live="polite" hidden></div>
      </div>
    </form>
    {direct_box}
  </div>
</section>"""
    layout(lang, "/plan/", "/ru/plan/", title, desc, body, nav_active="plan", priority="0.9")

# ---------------------------------------------------------------------------
# 7. ABOUT, TERMS-FAQ (15-DAY GO/NO-GO UNIFIED!), PRIVACY, 404
# ---------------------------------------------------------------------------
def build_about(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    if is_ru:
        title = "О гиде: Викрамджит Сингх (IITG) | India Private Guide"
        desc = "Государственная лицензия Министерства туризма Индии (IITG), более 20 лет опыта, магистр русского языка и литературы (JNU) и юрист (LL.B., DU)."
        body = f"""<section class="page-hero"><div class="container">
  <ul class="breadcrumb"><li><a href="{prefix}/">Главная</a> /</li><li>О гиде</li></ul>
  <h1>Викрамджит Сингх — ваш лицензированный гид по Индии</h1>
  <p>Более 20 лет личной работы с путешественниками по всей стране: без посредников, автобусных толп и комиссионных магазинов.</p>
</div></section>
<section class="section"><div class="container detail-layout">
  <div>
    <h2>Квалификация и образование</h2>
    <ul class="clean-list">
      <li><strong>Государственная лицензия IITG</strong> — всеиндийская аккредитация Министерства туризма Индии (право работы на памятниках по всей стране).</li>
      <li><strong>Опыт более 20 лет</strong> — частные маршруты и малые группы по Дели, Агре, Раджастхану, Варанаси, Центральной Индии, Махараштре и Гималаям.</li>
      <li><strong>M.A. (JNU, Нью-Дели)</strong> — магистр русского языка и литературы (Университет Джавахарлала Неру).</li>
      <li><strong>LL.B. (University of Delhi)</strong> — высшее юридическое образование, задающее точность фактов и прозрачные договорённости.</li>
    </ul>
    <h2>Принцип работы</h2>
    <p>Каждый маршрут — частный или в малой группе 6–12 человек — я разрабатываю и провожу лично. Никаких скрытых заездов в комиссионные лавки: ремесленные мастерские посещаются исключительно по вашему желанию.</p>
  </div>
  <aside class="info-box">
    <h3>Контакты</h3>
    <p style="font-size:0.9rem;">Vasant Kunj, New Delhi 110070, India</p>
    <a href="{SITE['tg_dm']}" target="_blank" rel="noopener" class="btn btn-gold" style="width:100%;margin-bottom:8px;">Telegram {esc(SITE['tg_handle'])}</a>
    <a href="{SITE['vk_url']}" target="_blank" rel="noopener" class="btn btn-navy" style="width:100%;margin-bottom:8px;">Сообщество VK</a>
    <a href="{prefix}/departures/" class="btn btn-outline" style="width:100%;">Малые группы 2027</a>
  </aside>
</div></section>"""
    else:
        title = "About Vikramjeet Singh, Pan-India IITG Guide | India Private Guide"
        desc = "Pan-India IITG licensed guide (Ministry of Tourism, Government of India) with 20+ years experience, M.A. Russian Literature (JNU) & LL.B. (University of Delhi)."
        body = f"""<section class="page-hero"><div class="container">
  <ul class="breadcrumb"><li><a href="{prefix}/">Home</a> /</li><li>About</li></ul>
  <h1>Vikramjeet Singh — Pan-India IITG Licensed Guide</h1>
  <p>Over twenty years guiding international visitors personally across Delhi, Agra, Rajasthan, Varanasi, Deccan caves and the Himalayas.</p>
</div></section>
<section class="section"><div class="container detail-layout">
  <div>
    <h2>Accreditation & Academic Background</h2>
    <ul class="clean-list">
      <li><strong>Incredible India Tourist Guide (IITG)</strong> — Ministry of Tourism, Government of India license authorizing guiding at monuments across India.</li>
      <li><strong>20+ Years Field Experience</strong> — private tours and small-group expeditions across North, Central, West and Himalayan India.</li>
      <li><strong>M.A. in Russian Language &amp; Literature</strong> — Jawaharlal Nehru University (JNU), New Delhi.</li>
      <li><strong>LL.B. (Law Degree)</strong> — Campus Law Centre, University of Delhi.</li>
    </ul>
    <h2>Zero-Commission Pledge</h2>
    <p>Every journey—whether private or a 6–12 guest 2027 departure—is drafted and delivered without forced shopping detours or hidden broker markups. Craft workshops are visited only if you ask.</p>
  </div>
  <aside class="info-box">
    <h3>Direct Contact</h3>
    <p style="font-size:0.9rem;">Vasant Kunj, New Delhi 110070, India</p>
    <a href="https://wa.me/{SITE['phone_wa']}" target="_blank" rel="noopener" class="btn btn-gold" style="width:100%;margin-bottom:8px;">WhatsApp {esc(SITE['phone_display'])}</a>
    <a href="{prefix}/departures/" class="btn btn-navy" style="width:100%;margin-bottom:8px;">2027 Small Groups</a>
    <a href="{prefix}/tours/" class="btn btn-outline" style="width:100%;">23 Private Tours</a>
  </aside>
</div></section>"""
    layout(lang, "/about/", "/ru/about/", title, desc, body, nav_active="about", priority="0.7")

def build_terms_faq(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    if is_ru:
        faqs = [
            ("Какой минимальный размер группы и когда принимается решение Go/No-Go?", "Основные выезды 2027 года требуют минимум 6 участников (модуль Варанаси Дев Дипавали — 4 участника). Решение Go/No-Go принимается ровно за 15 дней до даты старта каждого выезда. При недоборе депозит 15% возвращается на 100% либо переносится на частный тур."),
            ("Какой депозит требуется для бронирования?", "Для малых групп 2027 года — 15% от стоимости пакета. Для частных туров с отелями — 15–30%. Для базового тарифа Land-Only Tier 1 возможна бронь по скриншотам билетов с расчётом в первый день в Дели."),
            ("Что входит и что не входит в стоимость?", "Включены: кондиционированный автомобиль/Tempo Traveller с водителем, лицензированный гид IITG, отели B&B (при выборе пакета) и все заявленные входные билеты/разрешения на сафари. Не включены: авиабилеты, виза, страховка, обеды/ужины, напитки и чаевые."),
            ("Нужна ли виза в Индию?", "Большинству путешественников доступна электронная виза e-Tourist Visa на официальном портале indianvisaonline.gov.in (перед поездкой всегда проверяйте актуальные сборы и правила для вашего гражданства)."),
            ("Как рассчитывается одноместное размещение?", "Базовая цена группы указана за человека при двухместном размещении (twin). Доплата за одноместный номер составляет примерно 30%."),
            ("Что если повысятся официальные цены на билеты в памятники?", "Государственные сборы ASI и заповедников — транзитные расходы. При изменении тарифов до поездки доплата взимается строго по факту разницы с чеком."),
        ]
        title = "Условия бронирования и FAQ (Go/No-Go 15 дней) | India Private Guide"
        desc = "Прозрачные условия для частных туров и малых групп 2027 года: депозит 15%, решение Go/No-Go за 15 дней, пакет Land-Only и визовые заметки."
        h1 = "Условия бронирования и частые вопросы"
        sub = "Единые прозрачные правила для всех 23 частных туров и 10+1 малых групп 2027 года (обновлено: v36, правило Go/No-Go — 15 дней)."
    else:
        faqs = [
            ("What is the minimum group size and Go/No-Go window?", "Main 2027 departures require 6 guests minimum (4 for the Varanasi Dev Deepawali Add-On). On each tour's unified Go/No-Go date—15 days before departure—we either confirm the run or refund 100% of deposits (or credit them toward a custom private itinerary)."),
            ("What deposit is required and how do payments work?", "Fixed-date 2027 group departures take a 15% deposit. Hotel-inclusive private packages take 15–30%. Private Land-Only Tier 1 bookings can be confirmed with flight screenshots and settled in USD/EUR cash on Day 1 in Delhi."),
            ("What is included and excluded in every quoted price?", "Included: AC private vehicle with driver, Pan-India IITG licensed guide, B&B hotels (where selected), and all listed monument/safari/permit tickets. Excluded: domestic & international flights, visa, travel insurance, lunches/dinners, drinks, and tips."),
            ("What visa is required?", "Most nationalities qualify for India's e-Tourist Visa at indianvisaonline.gov.in—always verify live fees and eligibility rules for your passport before booking."),
            ("How does the Single Supplement work on group departures?", "Base group prices are per person sharing a twin room. Solo travellers wanting a private room pay a ~30% single supplement."),
            ("What if monument ticket fees rise before travel?", "Monument fees are pass-through costs valid at booking date. If official ASI or state fees increase before travel, only the exact difference is adjusted at cost with receipt."),
        ]
        title = "Booking Terms & FAQ (15-Day Go/No-Go) | India Private Guide"
        desc = "Clear, unified terms for private tours and 2027 small-group departures: 15% deposit, 15-day Go/No-Go rule, Land-Only scope and e-Visa guidance."
        h1 = "Booking Terms & Frequently Asked Questions"
        sub = "Clear, transparent rules covering both private custom journeys and 2027 small-group departures (v36 — unified 15-day Go/No-Go window)."

    items = "\n".join(f'  <details class="faq-item"><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q, a in faqs)
    dep_rows = "\n".join(
        f'<tr><td>{esc(d["short_ru"] if is_ru else d["short_en"])}</td><td>{esc(d["dates_ru"] if is_ru else d["dates_en"])}</td><td><strong>{esc(d["gonogo_15d"])}</strong></td><td>{fmt_usd(round(d["price_3"]*0.15))}</td></tr>'
        for d in DEPARTURES
    )
    body = f"""<section class="page-hero"><div class="container">
  <ul class="breadcrumb"><li><a href="{prefix}/">{'Главная' if is_ru else 'Home'}</a> /</li><li>Terms &amp; FAQ</li></ul>
  <h1>{esc(h1)}</h1>
  <p>{esc(sub)}</p>
</div></section>
<section class="section"><div class="container">
{items}
  <h2 style="margin-top:32px;">{'Таблица контрольных дат Go/No-Go (15 дней)' if is_ru else '2027 Unified 15-Day Go/No-Go Schedule'}</h2>
  <div class="table-scroll">
    <table class="tier-table">
      <thead><tr><th>{'Выезд' if is_ru else 'Departure'}</th><th>{'Даты' if is_ru else 'Dates'}</th><th>Go / No-Go</th><th>{'Депозит 15%' if is_ru else '15% Deposit'}</th></tr></thead>
      <tbody>{dep_rows}</tbody>
    </table>
  </div>
</div></section>"""
    ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]
    }
    layout(lang, "/terms-faq/", "/ru/terms-faq/", title, desc, body, nav_active="faq", json_ld=ld, priority="0.7")

def build_privacy(lang):
    is_ru = lang == "ru"
    prefix = "/ru" if is_ru else ""
    if is_ru:
        title = "Политика конфиденциальности | India Private Guide"
        desc = "Обработка заявок и аналитика на сайте indiaprivateguide.com."
        body = f"""<section class="page-hero"><div class="container"><h1>Политика конфиденциальности</h1><p>Обновлено: 24 декабря 2026 г.</p></div></section>
<section class="section"><div class="container" style="max-width:760px;">
  <p>Заявки, отправленные через форму на сайте, обрабатываются через сервис Web3Forms исключительно для ответа Викрамджита Сингха по вашему запросу о поездке. Сайт не использует регистрацию аккаунтов или вход через Google/Apple ID.</p>
  <p>Для оценки посещаемости и работы рекламных кабинетов используется Google Tag Manager (GA4, Яндекс Метрика, пиксели VK и Meta). По любым вопросам удаления или уточнения данных пишите на <a href="mailto:{SITE['email']}">{esc(SITE['email'])}</a>.</p>
</div></section>"""
    else:
        title = "Privacy Policy | India Private Guide"
        desc = "How indiaprivateguide.com handles inquiry forms and analytics."
        body = f"""<section class="page-hero"><div class="container"><h1>Privacy Policy</h1><p>Updated: December 24, 2026</p></div></section>
<section class="section"><div class="container" style="max-width:760px;">
  <p>Inquiries submitted via our planning form are transmitted via Web3Forms solely so Vikramjeet Singh can reply to your travel request. We do not create user accounts or offer third-party OAuth logins.</p>
  <p>Aggregate traffic measurement runs through Google Tag Manager (GA4, Yandex Metrica, VK Pixel and Meta Pixel). To request deletion of an inquiry, email <a href="mailto:{SITE['email']}">{esc(SITE['email'])}</a>.</p>
</div></section>"""
    layout(lang, "/privacy/", "/ru/privacy/", title, desc, body, nav_active="", priority="0.3")

def build_404():
    body = f"""<section class="page-hero"><div class="container"><h1>404 — Page Not Found / Страница не найдена</h1><p>Return to India Private Guide to explore all 23 private tours and 10+1 2027 small-group departures.</p></div></section>
<section class="section"><div class="container" style="display:flex;flex-wrap:wrap;gap:12px;">
  <a href="/" class="btn btn-gold">English Home</a>
  <a href="/ru/" class="btn btn-navy">Главная (RU)</a>
  <a href="/departures/" class="btn btn-outline">2027 Groups</a>
  <a href="/tours/" class="btn btn-outline">23 Private Tours</a>
</div></section>"""
    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{gtm_head()}<title>404 | India Private Guide</title><link rel="stylesheet" href="/assets/css/styles.css?v=36"></head><body>{gtm_body()}<main id="main">{body}</main><script src="/assets/js/app.js?v=36" defer></script></body></html>"""
    write_page("404.html", doc, add_sitemap=False)

# BUILD EVERYTHING
for lg in ("en", "ru"):
    build_home(lg)
    build_departures_index(lg)
    for dep in DEPARTURES:
        build_departure_detail(dep, lg)
    build_tours_index(lg)
    for tour in TOURS:
        build_tour_detail(tour, lg)
    build_plan(lg)
    build_about(lg)
    build_terms_faq(lg)
    build_privacy(lg)

build_404()

# Write sitemap.xml, robots.txt, CNAME, .nojekyll
sm_items = "\n".join(
    f"  <url><loc>{html.escape(loc)}</loc><lastmod>{LASTMOD}</lastmod><priority>{prio}</priority></url>"
    for loc, prio in SITEMAP_URLS
)
with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
    f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{sm_items}\n</urlset>\n')

with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as f:
    f.write(f"User-agent: *\nAllow: /\nSitemap: {DOMAIN}/sitemap.xml\n")

with open(os.path.join(ROOT, "CNAME"), "w", encoding="utf-8") as f:
    f.write("indiaprivateguide.com\n")

with open(os.path.join(ROOT, ".nojekyll"), "w", encoding="utf-8") as f:
    f.write("")

print(f"Built {len(SITEMAP_URLS)} indexed HTML pages + 404.html + sitemap.xml + robots.txt + CNAME.")
