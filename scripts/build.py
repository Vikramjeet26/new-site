#!/usr/bin/env python3
"""
IndiaPrivateGuide.com — Zero-Dependency Static Site Generator (v37)
Reads central JSON files in data/, renders reusable templates/base.html,
writes clean static HTML preserving 100% of existing indexed URLs.

Usage:
  py scripts/build.py --mode pilot --out _staging
  py scripts/build.py --mode full  --out _staging
  py scripts/build.py --mode full  --out .
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import shutil
import struct
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TPL = ROOT / "templates"

DOMAIN = "https://indiaprivateguide.com"
LEGACY_HASH_MAP = {
    "taj-mahal-agra-fort-day": "taj-mahal-day-tour-from-delhi",
    "imperial-delhi-spiritual-heritage": "delhi-private-day-tour",
    "jaipur-royal-express": "jaipur-day-tour-from-delhi",
    "express-golden-triangle-2d": "agra-jaipur-tour-2-days",
    "khajuraho-panna-2d": "khajuraho-panna-tour-2-days",
    "golden-triangle-expedition-3d": "golden-triangle-tour-3-days",
    "express-golden-triangle-4d": "golden-triangle-tour-4-days",
    "khajuraho-varanasi-4d": "khajuraho-varanasi-tour-4-days",
    "sacred-india-express-5d": "buddhist-circuit-varanasi-bodh-gaya-tour-5-days",
    "classic-golden-triangle-5d": "golden-triangle-tour-5-days",
    "himalayan-triangle-5d": "darjeeling-gangtok-tour-5-days",
    "golden-triangle-wildlife-6d": "golden-triangle-wildlife-tour-6-days",
    "temples-ganges-buddha-trail-7d": "varanasi-khajuraho-bodh-gaya-tour-7-days",
    "taj-temples-rajputana-8d": "golden-triangle-khajuraho-tour-8-days",
    "rajputana-citadel-quest-8d": "rajasthan-forts-tour-8-days",
    "himalayan-heritage-rail-8d": "himachal-toy-train-tour-8-days",
    "himalayan-panorama-9d": "himachal-golden-temple-tour-9-days",
    "taj-tiger-forts-16d": "rajasthan-tiger-forts-tour-16-days",
    "agra-fatehpur-sikri-2d": "agra-fatehpur-sikri-tour-2-days",
    "jaipur-pink-city-abhaneri-2d": "jaipur-abhaneri-tour-2-days",
    "deccan-citadel-caves-9d": "ajanta-ellora-tour-9-days",
    "sahyadri-empires-13d": "maharashtra-forts-caves-tour-13-days",
}


def esc(s: str) -> str:
    return html.escape(str(s or ""), quote=True)


def jld(obj: dict) -> str:
    return f'<script type="application/ld+json">{json.dumps(obj, ensure_ascii=False)}</script>'


def file_hash(path: Path) -> str:
    if not path.exists():
        return "v37"
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def wa_link(phone: str, msg: str) -> str:
    return f"https://wa.me/{phone}?text={urllib.parse.quote(msg, safe='')}"


class SiteBuilder:
    def __init__(self, out_dir: Path, mode: str) -> None:
        self.out = out_dir.resolve()
        self.mode = mode
        self.site = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
        self.journeys = json.loads((DATA / "journeys.json").read_text(encoding="utf-8"))
        self.collections = json.loads((DATA / "collections.json").read_text(encoding="utf-8"))
        self.departures = json.loads((DATA / "departures.json").read_text(encoding="utf-8"))
        self.destinations = json.loads((DATA / "destinations.json").read_text(encoding="utf-8"))
        self.monuments = json.loads((DATA / "monuments.json").read_text(encoding="utf-8"))
        self.reviews = json.loads((DATA / "reviews.json").read_text(encoding="utf-8"))
        self.faqs = json.loads((DATA / "faq.json").read_text(encoding="utf-8"))
        self.credits = json.loads((DATA / "credits.json").read_text(encoding="utf-8"))
        blog_path = DATA / "blog.json"
        self.blog_posts = json.loads(blog_path.read_text(encoding="utf-8")) if blog_path.exists() else []
        self.base_tpl = (TPL / "base.html").read_text(encoding="utf-8")

        self.j_by_slug = {j["slug"]: j for j in self.journeys}
        self.c_by_slug = {c["slug"]: c for c in self.collections}
        self.d_by_slug = {d["slug"]: d for d in self.destinations}
        self.mon_by_key = {(m["region"], m["slug"]): m for m in self.monuments}
        self.dep_by_id = {d["departure_id"]: d for d in self.departures}

        self.rub_rate = float(self.site["currency"]["rates"]["RUB"])
        self.inr_rate = float(self.site["currency"]["rates"]["INR"])

        # Real images present on disk (used to drop missing optional _02/_03 monument photos)
        self.existing_imgs = {
            p.relative_to(ROOT).as_posix().lower()
            for p in (ROOT / "images").rglob("*")
            if p.is_file()
        }
        self._img_dims_cache: dict[str, tuple[int, int] | None] = {}

        self.css_v = file_hash(ROOT / "assets/ipg.css")
        self.site_js_v = file_hash(ROOT / "js/site.js")
        self.filters_js_v = file_hash(ROOT / "js/filters.js")
        self.deps_js_v = file_hash(ROOT / "js/departures.js")

        self.sitemap_paths: list[str] = []
        self.written_files: list[str] = []

    def img_exists(self, rel_path: str) -> bool:
        return rel_path.lower() in self.existing_imgs

    def get_img_dims(self, rel_path: str) -> tuple[int, int] | None:
        """Zero-dependency cached pixel dimension reader for JPEG, PNG & WebP."""
        key = rel_path.lstrip("/").split("?")[0].lower()
        if key in self._img_dims_cache:
            return self._img_dims_cache[key]
        fp = ROOT / rel_path.lstrip("/").split("?")[0]
        dims: tuple[int, int] | None = None
        if fp.is_file():
            try:
                data = fp.read_bytes()
                if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
                    w, h = struct.unpack(">II", data[16:24])
                    dims = (w, h)
                elif data[:2] == b"\xff\xd8":
                    i = 2
                    n = len(data)
                    while i < n:
                        if data[i] != 0xFF:
                            break
                        while i < n and data[i] == 0xFF:
                            i += 1
                        if i >= n:
                            break
                        marker = data[i]
                        i += 1
                        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                            continue
                        if i + 2 > n:
                            break
                        seg_len = struct.unpack(">H", data[i:i + 2])[0]
                        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                            if i + 7 <= n:
                                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                                dims = (w, h)
                            break
                        i += seg_len
                elif data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
                    chunk = data[12:16]
                    if chunk == b"VP8X":
                        w = 1 + int.from_bytes(data[24:27], "little")
                        h = 1 + int.from_bytes(data[27:30], "little")
                        dims = (w, h)
                    elif chunk == b"VP8L":
                        b0, b1, b2, b3 = data[21:25]
                        w = 1 + (((b1 & 0x3F) << 8) | b0)
                        h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
                        dims = (w, h)
                    elif chunk == b"VP8 ":
                        w, h = struct.unpack("<HH", data[26:30])
                        dims = (w & 0x3FFF, h & 0x3FFF)
            except Exception:
                dims = None
        self._img_dims_cache[key] = dims
        return dims

    def inject_img_dims(self, html_str: str, page_rel_url: str) -> str:
        """Emit explicit width/height attributes on every <img> missing them."""
        clean = page_rel_url.strip("/")
        base_dir = (ROOT / clean) if clean else ROOT

        def _repl(m: re.Match) -> str:
            tag = m.group(0)
            if 'width="' in tag and 'height="' in tag:
                return tag
            sm = re.search(r'\bsrc="([^"]+)"', tag)
            if not sm:
                return tag
            src = sm.group(1).split("?")[0]
            if src.startswith(("http://", "https://", "data:")):
                return tag
            target = (ROOT / src.lstrip("/")).resolve() if src.startswith("/") else (base_dir / src).resolve()
            try:
                rel_img = target.relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                return tag
            dims = self.get_img_dims(rel_img)
            if not dims:
                return tag
            w, h = dims
            insert = f' width="{w}" height="{h}"'
            if tag.endswith("/>"):
                return tag[:-2] + insert + " />"
            return tag[:-1] + insert + ">"

        return re.sub(r"<img\b[^>]*>", _repl, html_str)

    def smart_title(self, title: str) -> str:
        """Keep <title> concise (<=65ch when possible) while preserving uniqueness."""
        t = str(title or "").strip()
        if "India Private Guide" in t:
            return t
        if len(t) <= 43:
            return f"{t} | India Private Guide"
        if len(t) <= 65:
            return t
        no_par = re.sub(r"\s*\([^)]*\)\s*$", "", t).strip()
        if 20 <= len(no_par) <= 65:
            return no_par
        for sep in (" — ", ": "):
            if sep in no_par:
                left = no_par.split(sep)[0].strip()
                if 26 <= len(left) <= 65:
                    return left
        if len(no_par) <= 65:
            return no_par
        cut = no_par[:64].rsplit(" ", 1)[0].rstrip(" ,;:-–—·(")
        return cut + "…"

    def prefix(self, rel_url: str) -> str:
        """Relative path prefix from page folder back to site root."""
        clean = rel_url.strip("/")
        if not clean:
            return ""
        return "../" * (clean.count("/") + 1)

    def fmt_usd(self, usd: int | float) -> str:
        return f"${round(usd):,}"

    def fmt_rub(self, usd: int | float) -> str:
        r = round((usd * self.rub_rate) / 100) * 100
        return "~" + f"{r:,}".replace(",", "\u00a0") + "\u00a0₽"

    def price_span(self, usd: int | float, lang: str, dual: bool | None = None, no_dual: bool = False) -> str:
        if dual is None:
            dual = (lang == "ru" and not no_dual)
        if lang == "ru":
            txt = f"{self.fmt_rub(usd)} ({self.fmt_usd(usd)})" if dual else self.fmt_rub(usd)
        else:
            txt = self.fmt_usd(usd)
        attrs = f'data-usd="{round(usd)}"'
        if dual:
            attrs += ' data-fmt="dual"'
        elif no_dual:
            attrs += ' data-no-dual="1"'
        return f"<span {attrs}>{txt}</span>"

    def card_price_label(self, j: dict, lang: str) -> str:
        usd = j["pricing"]["headline_usd"]
        if j["days"] == 1:
            tier = "1 день" if lang == "ru" else "Day tour"
        else:
            tier = "4★ B&B"
        from_lbl = "От " if lang == "ru" else "From "
        pp_lbl = " / чел." if lang == "ru" else " / pp"
        return f'{from_lbl}{self.price_span(usd, lang, dual=(lang=="ru"))}{pp_lbl}<small>{tier}</small>'

    def copy_staging_assets(self) -> None:
        """Ensure _staging preview has assets, js, images, favicons without touching originals."""
        if self.out == ROOT:
            return
        for d in ["assets", "js", "data"]:
            src = ROOT / d
            dst = self.out / d
            shutil.copytree(src, dst, dirs_exist_ok=True)
        # Copy root icons & manifest
        for f in ["favicon.ico", "favicon-16x16.png", "favicon-32x32.png", "apple-touch-icon.png",
                  "android-chrome-192x192.png", "android-chrome-512x512.png", "site.webmanifest", "CNAME", ".nojekyll"]:
            if (ROOT / f).exists():
                shutil.copy2(ROOT / f, self.out / f)
        # Copy images folder once (or hardlink/junction avoided for safety; copy only if missing)
        img_dst = self.out / "images"
        if not img_dst.exists():
            shutil.copytree(ROOT / "images", img_dst)

    def render_page(
        self,
        rel_url: str,
        lang: str,
        title: str,
        meta_desc: str,
        main_content: str,
        active_nav: str = "",
        jsonld_list: list[dict] | None = None,
        extra_scripts: str = "",
        noindex: bool = False,
        og_image: str = "images/site/og_share_01.jpeg",
        og_type: str = "website",
        preload_image: str | None = None,
        in_sitemap: bool = True,
        alt_url_override: str | None = None,
        output_filename: str | None = None,
    ) -> None:
        """Render one page using templates/base.html."""
        clean = rel_url.strip("/")
        norm = f"{clean}/" if clean else ""
        pref = self.prefix(clean) if output_filename is None else ""

        if lang == "ru":
            en_rel = re.sub(r"^ru/?", "", norm)
            ru_rel = norm if norm.startswith("ru/") else f"ru/{norm}"
        else:
            en_rel = norm
            ru_rel = f"ru/{norm}" if norm else "ru/"

        en_url = f"{DOMAIN}/{en_rel}"
        ru_url = f"{DOMAIN}/{ru_rel}"
        canon_url = f"{DOMAIN}/{norm}"
        alt_href = alt_url_override or (f"{pref}{en_rel}" if lang == "ru" else f"{pref}{ru_rel}")
        if not alt_href:
            alt_href = pref or "./"

        home_rel = "ru/" if lang == "ru" else ""
        home_href = f"{pref}{home_rel}" if (pref or home_rel) else "./"
        plan_href = f"{pref}{home_rel}plan/"

        nav_items = [
            ("tours", "Туры" if lang == "ru" else "Tours", f"{pref}{home_rel}tours/"),
            ("departures", "Групповые туры" if lang == "ru" else "Group Departures", f"{pref}{home_rel}departures/"),
            ("destinations", "Направления" if lang == "ru" else "Destinations", f"{pref}{home_rel}destinations/"),
            ("collections", "Темы" if lang == "ru" else "Collections", f"{pref}{home_rel}collections/"),
            ("blog", "Блог" if lang == "ru" else "Blog", f"{pref}{home_rel}blog/"),
            ("reviews", "Отзывы" if lang == "ru" else "Reviews", f"{pref}{home_rel}reviews/"),
            ("about", "О гиде" if lang == "ru" else "About", f"{pref}{home_rel}about/"),
        ]
        nav_html = "".join(
            f'<a href="{href}"{" class=\"on\"" if key == active_nav else ""}>{esc(lbl)}</a>'
            for key, lbl, href in nav_items
        )

        # Social links from site.json (localized)
        social_html = "".join(
            f'<a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["label"])}</a>'
            for s in self.site["social"][lang]
        )

        tour_cnt = len(self.journeys)
        footer_links_data = (
            [
                (f"Частные туры ({tour_cnt})", f"{pref}ru/tours/"),
                ("Групповые туры 2027", f"{pref}ru/departures/"),
                ("Направления", f"{pref}ru/destinations/"),
                ("Темы", f"{pref}ru/collections/"),
                ("Блог", f"{pref}ru/blog/"),
                ("Отзывы", f"{pref}ru/reviews/"),
                ("Условия и FAQ", f"{pref}ru/terms-faq/"),
                ("О гиде", f"{pref}ru/about/"),
                ("Конфиденциальность", f"{pref}ru/privacy/"),
                ("Источники фото", f"{pref}ru/photo-credits/"),
            ]
            if lang == "ru"
            else [
                (f"Private Tours ({tour_cnt})", f"{pref}tours/"),
                ("Group Departures (2027)", f"{pref}departures/"),
                ("Destinations", f"{pref}destinations/"),
                ("Collections", f"{pref}collections/"),
                ("Blog", f"{pref}blog/"),
                ("Reviews", f"{pref}reviews/"),
                ("Terms & FAQ", f"{pref}terms-faq/"),
                ("About", f"{pref}about/"),
                ("Privacy Policy", f"{pref}privacy/"),
                ("Photo Credits", f"{pref}photo-credits/"),
            ]
        )
        footer_links_html = "".join(f'<a href="{href}">{esc(lbl)}</a>' for lbl, href in footer_links_data)

        fonts_url = (
            "https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;1,400&family=Inter:wght@300;400;500;600&subset=cyrillic,latin&display=swap"
            if lang == "ru"
            else "https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;1,400&family=Inter:wght@300;400;500;600&display=swap"
        )

        full_title = self.smart_title(title)
        jsonld_html = "".join(jld(x) for x in (jsonld_list or []))
        preload_links = (
            f'<link rel="preload" as="image" href="{pref}{preload_image.lstrip("/")}">\n'
            if preload_image else ""
        )

        repl = {
            "{{lang}}": lang,
            "{{rub_rate}}": str(self.rub_rate),
            "{{inr_rate}}": str(self.inr_rate),
            "{{gtm_id}}": self.site["gtm_id"],
            "{{title}}": esc(full_title),
            "{{og_title}}": esc(title),
            "{{meta_description}}": esc(meta_desc),
            "{{robots_meta}}": '<meta name="robots" content="noindex">' if noindex else "",
            "{{canonical_url}}": canon_url,
            "{{en_url}}": en_url,
            "{{ru_url}}": ru_url,
            "{{og_image}}": f"{DOMAIN}/{og_image.lstrip('/')}",
            "{{og_type}}": og_type,
            "{{fonts_url}}": fonts_url,
            "{{preload_links}}": preload_links,
            "{{css_href}}": f"{pref}assets/ipg.css?v={self.css_v}",
            "{{jsonld_scripts}}": jsonld_html,
            "{{skip_label}}": "К содержимому" if lang == "ru" else "Skip to content",
            "{{home_href}}": home_href,
            "{{nav_aria}}": "Главное меню" if lang == "ru" else "Main",
            "{{nav_links}}": nav_html,
            "{{plan_href}}": plan_href,
            "{{plan_label}}": "Спланировать поездку" if lang == "ru" else "Plan Your Journey",
            "{{cur_aria}}": "Выбор валюты" if lang == "ru" else "Currency",
            "{{alt_lang_href}}": alt_href,
            "{{alt_lang}}": "en" if lang == "ru" else "ru",
            "{{alt_lang_label}}": "EN" if lang == "ru" else "RU",
            "{{header_cta_label}}": "Заявка" if lang == "ru" else "Plan Your Journey",
            "{{menu_aria}}": "Меню" if lang == "ru" else "Menu",
            "{{main_content}}": main_content,
            "{{mbar_cta_label}}": "Заявка / Место" if lang == "ru" else "Plan / Reserve",
            "{{phone_wa}}": self.site["phone_wa"],
            "{{footer_tagline}}": (
                "Всеиндийская лицензия гида IITG · 20+ лет · Частные и мини-группы"
                if lang == "ru"
                else "Pan-India IITG Licensed Guide · 20+ years · Private & Small-Group Tours"
            ),
            "{{public_address}}": self.site["address"],
            "{{footer_social}}": social_html,
            "{{email}}": self.site["email"],
            "{{footer_links}}": footer_links_html,
            "{{copyright}}": (
                f"© {self.site['copyright_years']} India Private Guide. Все права защищены."
                if lang == "ru"
                else f"© {self.site['copyright_years']} India Private Guide. All rights reserved."
            ),
            "{{site_js_href}}": f"{pref}js/site.js?v={self.site_js_v}",
            "{{extra_scripts}}": extra_scripts,
        }

        out_html = self.base_tpl
        for k, v in repl.items():
            out_html = out_html.replace(k, v)
        out_html = self.inject_img_dims(out_html, clean)

        if output_filename:
            target = self.out / output_filename
        else:
            target = (self.out / clean / "index.html") if clean else (self.out / "index.html")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(out_html, encoding="utf-8")
        self.written_files.append(target.relative_to(self.out).as_posix())

        if in_sitemap and not noindex and output_filename is None:
            self.sitemap_paths.append(canon_url)

    def render_cta(self, pref: str, lang: str) -> str:
        home_rel = "ru/" if lang == "ru" else ""
        if lang == "ru":
            return (
                '<section class="cta"><div class="wrap">'
                '<span class="eb">Спланируйте частное путешествие</span>'
                '<h2>Расскажите о датах и интересах</h2>'
                '<p>Я лично подготовлю программу и расчёт стоимости в течение 24 часов. '
                'Индивидуально на ваши даты или в авторских мини-группах 2027 года (1–12 гостей, 100% гарантированный выезд даже от 1 участника).</p>'
                '<div class="acts" style="justify-content:center">'
                f'<a class="btn" href="{pref}{home_rel}plan/">Запросить программу</a>'
                f'<a class="btn ghost" href="https://wa.me/{self.site["phone_wa"]}" target="_blank" rel="noopener">WhatsApp</a>'
                f'<a class="btn ghost" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
                '</div></div></section>'
            )
        return (
            '<section class="cta"><div class="wrap">'
            '<span class="eb">Plan Your Private Journey</span>'
            '<h2>Tell me your dates and interests</h2>'
            '<p>I will personally prepare an itinerary and quotation within 24 hours. '
            'Private journeys on your dates, or join a 2027 small-group departure (1–12 guests, 100% guaranteed from 1 guest).</p>'
            '<div class="acts" style="justify-content:center">'
            f'<a class="btn" href="{pref}plan/">Request an itinerary</a>'
            f'<a class="btn ghost" href="https://wa.me/{self.site["phone_wa"]}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="btn ghost" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
            '</div></div></section>'
        )

    def render_ta_card(self, lang: str) -> str:
        ta_url = self.site["tripadvisor_url"]
        ta_write = self.site["tripadvisor_review_url"]
        loc_id = self.site["tripadvisor_location_id"]
        if lang == "ru":
            return (
                '<section class="sec alt" id="reviews"><div class="wrap"><div class="ta-card"><div class="ta-copy">'
                '<span class="eb">Проверенные отзывы путешественников</span>'
                '<h2>Независимые отзывы на TripAdvisor</h2>'
                '<p>Читайте честные отзывы путешественников, которые уже побывали в Дели, Агре, Раджастане, Варанаси и Гималаях в индивидуальных турах с Викрамджитом Сингхом.</p>'
                f'<div class="acts"><a class="btn" href="{ta_url}" target="_blank" rel="noopener">Читать отзывы на TripAdvisor →</a>'
                f'<a class="btn ol" href="{ta_write}" target="_blank" rel="noopener">Оставить отзыв</a></div></div>'
                f'<div class="ta-widget"><div id="TA_rated348" class="TA_rated"><ul id="ta348list" class="TA_links"><li id="ta348item"><a target="_blank" rel="noopener" href="{ta_url}">India Private Guide на TripAdvisor</a></li></ul></div>'
                f'<script async src="https://www.jscache.com/wejs?wtype=rated&amp;uniq=348&amp;locationId={loc_id}&amp;lang=ru&amp;display_version=2" data-loadtrk onload="this.loadtrk=true"></script></div></div></div></section>'
            )
        return (
            '<section class="sec alt" id="reviews"><div class="wrap"><div class="ta-card"><div class="ta-copy">'
            '<span class="eb">Verified Traveller Reviews</span>'
            '<h2>Independent reviews on TripAdvisor</h2>'
            '<p>Read unedited reviews from international guests who have travelled across Delhi, Agra, Rajasthan, Varanasi and the Himalayas with Vikramjeet Singh.</p>'
            f'<div class="acts"><a class="btn" href="{ta_url}" target="_blank" rel="noopener">Read reviews on TripAdvisor →</a>'
            f'<a class="btn ol" href="{ta_write}" target="_blank" rel="noopener">Write a review</a></div></div>'
            f'<div class="ta-widget"><div id="TA_rated348" class="TA_rated"><ul id="ta348list" class="TA_links"><li id="ta348item"><a target="_blank" rel="noopener" href="{ta_url}">India Private Guide on TripAdvisor</a></li></ul></div>'
            f'<script async src="https://www.jscache.com/wejs?wtype=rated&amp;uniq=348&amp;locationId={loc_id}&amp;lang=en_US&amp;display_version=2" data-loadtrk onload="this.loadtrk=true"></script></div></div></div></section>'
        )

    def departures_for_monument(self, m: dict) -> list[dict]:
        """Match 2027 group departures visiting this exact monument (text-only; never by temp image)."""
        reg, slug = m["region"], m["slug"]
        title_base = m["title"]["en"].split("(")[0].split(",")[0].strip().lower()
        exact_rules = {
            ("delhi", "humayuns-tomb"): ["humayun"],
            ("delhi", "qutub-minar"): ["qutub minar"],
            ("delhi", "india-gate"): ["india gate"],
            ("delhi", "jama-masjid"): ["jama masjid"],
            ("delhi", "chandni-chowk"): ["chandni chowk"],
            ("agra", "taj-mahal"): ["taj mahal"],
            ("agra", "agra-fort"): ["agra fort"],
            ("agra", "fatehpur-sikri"): ["fatehpur sikri"],
            ("agra", "mehtab-bagh"): ["mehtab bagh"],
            ("agra", "itimad-ud-daulah"): ["baby taj", "itimad-ud-daulah", "itimad ud daulah"],
            ("agra", "prem-mandir-vrindavan"): ["prem mandir"],
            ("jaipur", "amber-fort"): ["amber fort"],
            ("jaipur", "hawa-mahal"): ["hawa mahal"],
            ("jaipur", "jal-mahal"): ["jal mahal"],
            ("jaipur", "jantar-mantar-jaipur"): ["jantar mantar"],
            ("jaipur", "nahargarh-fort"): ["nahargarh"],
            ("jaipur", "jaigarh-fort"): ["jaigarh"],
            ("jaipur", "chand-baori"): ["chand baori", "abhaneri"],
            ("jodhpur", "mehrangarh-fort"): ["mehrangarh"],
            ("jodhpur", "jaswant-thada"): ["jaswant thada"],
            ("jodhpur", "jodhpur-blue-city"): ["blue city"],
            ("jodhpur", "ranakpur-jain-temple"): ["ranakpur"],
            ("jodhpur", "kumbhalgarh-fort"): ["kumbhalgarh"],
            ("udaipur", "lake-pichola"): ["lake pichola"],
            ("udaipur", "jagdish-temple-udaipur"): ["jagdish temple"],
            ("udaipur", "chittorgarh-fort"): ["chittorgarh"],
            ("ranthambore", "ranthambore-tiger-safari"): ["ranthambore"],
            ("ranthambore", "ranthambore-fort"): ["ranthambore fort"],
            ("ranthambore", "keoladeo-national-park"): ["keoladeo", "bharatpur"],
            ("himachal", "viceregal-lodge-shimla"): ["viceregal lodge"],
            ("himachal", "christ-church-shimla"): ["christ church"],
            ("himachal", "the-ridge-shimla"): ["the ridge"],
            ("himachal", "bhootnath-temple-mandi"): ["bhootnath"],
            ("himachal", "naggar-castle"): ["naggar castle"],
            ("himachal", "roerich-art-gallery-naggar"): ["roerich"],
            ("himachal", "hadimba-devi-temple"): ["hadimba"],
            ("himachal", "vashisht-hot-springs"): ["vashisht hot springs", "vashisht springs", "источники вашишт", "manali & vashisht"],
            ("himachal", "solang-valley"): ["solang"],
            ("himachal", "bir-billing-paragliding"): ["bir-billing", "paragliding"],
            ("himachal", "mcleod-ganj"): ["mcleod ganj"],
            ("amritsar", "golden-temple"): ["golden temple"],
            ("varanasi", "dashashwamedh-ghat"): ["dashashwamedh"],
            ("varanasi", "kashi-vishwanath-temple"): ["kashi vishwanath"],
            ("varanasi", "dhamek-stupa"): ["dhamek stupa", "sarnath"],
            ("varanasi", "varanasi-sunrise-boat-ride"): ["sunrise boat"],
        }
        # Disambiguate shared monument names strictly by region context
        ctx_rules = {
            ("jaipur", "city-palace-jaipur"): ("jaipur", "city palace"),
            ("udaipur", "city-palace-udaipur"): ("udaipur", "city palace"),
            ("varanasi", "ganga-aarti"): ("varanasi", "aarti"),
        }
        # Direct region-to-departure mappings for the 2027 clusters (zero false positives)
        direct_region_map = {
            "ladakh": "DEP-LAD-2027-07",
            "spiti-kinnaur": "DEP-SPITI-2027-06",
            "haridwar-rishikesh": "DEP-UK-2027-04",
        }
        direct_mon_map = {
            ("jaipur", "pushkar-camel-fair"): "DEP-PUSH-2027-11",
            ("jaipur", "brahma-temple-pushkar-lake"): "DEP-PUSH-2027-11",
        }
        if reg in direct_region_map:
            dep_id = direct_region_map[reg]
            return [d for d in self.departures if d["departure_id"] == dep_id and d.get("status") != "completed"]
        if (reg, slug) in direct_mon_map:
            dep_id = direct_mon_map[(reg, slug)]
            return [d for d in self.departures if d["departure_id"] == dep_id and d.get("status") != "completed"]
        matched = []
        for d in self.departures:
            if d.get("status") == "completed":
                continue
            hay = " ".join([
                d.get("title_en", ""), d.get("summary_en", ""),
                " ".join(" ".join(x) for x in d.get("itinerary_en", []))
            ]).lower()
            if (reg, slug) in ctx_rules:
                req_reg, req_term = ctx_rules[(reg, slug)]
                if req_reg in hay and req_term in hay:
                    matched.append(d)
                continue
            keys = exact_rules.get((reg, slug))
            if keys:
                if any(k in hay for k in keys):
                    matched.append(d)
                continue
            if len(title_base) >= 7 and title_base in hay:
                # Extra guard against generic region leakage
                if reg == "varanasi" and "varanasi" not in hay:
                    continue
                if reg == "himachal" and "himachal" not in hay and "shimla" not in hay and "manali" not in hay:
                    continue
                matched.append(d)
        matched.sort(key=lambda x: x["start_date"])
        return matched

    def render_booking_reassurance(self, lang: str) -> str:
        if lang == "ru":
            return (
                '<div class="reassure-bar">'
                '<strong>100% гарантированный выезд (состоится даже при 1 участнике) · Можно ехать одному · Без оплаты картой на сайте · Сначала письменное подтверждение, затем предоплата 15% · Авиабилеты не включены</strong>'
                '<ul class="reassure-list">'
                '<li>Лично ведёт всеиндийский гид с лицензией IITG — Викрамджит Сингх</li>'
                '<li>1–3 участника едут на индивидуальном седане AC / Innova Crysta вместо Tempo Traveller</li>'
                '</ul></div>'
            )
        return (
            '<div class="reassure-bar">'
            '<strong>100% guaranteed departures (runs even for 1 guest) · Solo travelers welcome · No online card checkout · Written confirmation first, then 15% deposit · Flights excluded</strong>'
            '<ul class="reassure-list">'
            '<li>Personally led by Pan-India IITG-licensed guide Vikramjeet Singh</li>'
            '<li>1–3 guests travel in a private AC Sedan/Innova Crysta instead of a Tempo Traveller</li>'
            '</ul></div>'
        )

    def render_terms_strip(self, lang: str) -> str:
        visa = self.site["visa_note"][lang]
        if lang == "ru":
            rate_note = self.site["currency"]["rub_rate_note_ru"]
            return (
                f'<div class="terms-strip"><b>Единые условия:</b> {esc(rate_note)} Цены <b>включают</b> входные билеты в памятники '
                '(актуально на дату брони; при повышении госпошлин доплачивается разница по чеку), кондиционированное авто с водителем и всеиндийского гида IITG. '
                '<b>Отели (многодневные):</b> завтраки (B&amp;B, twin). '
                f'<b>Не включено:</b> авиабилеты, виза ({esc(visa)}), страховка, обеды, ужины и личные расходы. '
                '<b>Оплата:</b> депозит <b>15–30%</b> для туров с отелями и групповых выездов (доплата за 1-местное размещение на группах 25–35%).</div>'
            )
        rate_note = self.site["currency"]["rub_rate_note_en"]
        return (
            f'<div class="terms-strip"><b>Standard Terms:</b> {esc(rate_note)} All prices <b>include</b> monument entry fees '
            '(valid at booking date; adjusted at cost if official fees change prior to travel), AC private vehicle with driver, and Pan-India IITG licensed guide. '
            '<b>Hotels (multi-day):</b> daily breakfast (B&amp;B) twin share. '
            f'<b>Excluded:</b> domestic/international flights, visa ({esc(visa)}), insurance, lunches, dinners &amp; personal expenses. '
            '<b>Booking:</b> Private Land-Only (Tier 1) requires flexible advance / balance on Day 1; hotel packages &amp; fixed-date group departures take a '
            '<b>15–30% deposit</b> (single supplement 25–35% on groups).</div>'
        )

    def render_tour_card(self, j: dict, pref: str, lang: str, include_data_attrs: bool = False) -> str:
        home_rel = "ru/" if lang == "ru" else ""
        href = f'{pref}{home_rel}tours/{j["slug"]}/'
        day_lbl = (f'{j["days"]} дн.' if lang == "ru" else (f'1 Day' if j["days"] == 1 else f'{j["days"]} Days'))
        more_lbl = "Подробнее →" if lang == "ru" else "View journey →"
        new_badge = f'<span class="tag new">{"Новинка" if lang=="ru" else "New"}</span>' if j.get("is_new") else ""
        data_attrs = ""
        if include_data_attrs:
            data_attrs = (
                f' data-days="{j["days"]}"'
                f' data-collections="{",".join(j["collections"])}"'
                f' data-regions="{",".join(j["regions"])}"'
                f' data-pace="{j["pace_code"]}"'
            )
        return (
            f'<a class="card"{data_attrs} href="{href}">'
            f'<div class="th"><img class="cover" src="{pref}{j["hero_image"]}" alt="{esc(j["hero_alt"][lang])}" loading="lazy" decoding="async">'
            f'<span class="tag">{day_lbl}</span>{new_badge}</div>'
            f'<div class="bd"><div class="rt">{esc(j["card_route"][lang])}</div>'
            f'<h3>{esc(j["card_title"][lang])}</h3><p>{esc(j["card_blurb"][lang])}</p>'
            f'<div class="cfoot"><span class="cprice">{self.card_price_label(j, lang)}</span><span class="more">{more_lbl}</span></div></div></a>'
        )

    def render_dep_card(self, d: dict, pref: str, lang: str) -> str:
        home_rel = "ru/" if lang == "ru" else ""
        href = f'{pref}{home_rel}departures/{d["slug"]}/'
        status_map = {
            "en": {"open": "Open", "few_seats": "Few seats", "confirmed": "Confirmed", "sold_out": "Sold out", "completed": "Completed"},
            "ru": {"open": "Открыто", "few_seats": "Мало мест", "confirmed": "Гарантирован", "sold_out": "Мест нет", "completed": "Завершён"},
        }
        st_cls = "addon" if d.get("is_addon") else d["status"]
        st_txt = ("Адд-он" if lang == "ru" else "Add-On") if d.get("is_addon") else status_map[lang].get(d["status"], d["status"])
        opt_badge = (
            f'<span class="dep-badge opt">{"Опция" if lang=="ru" else "Optional"}</span>'
            if d.get("optional") and not d.get("is_addon") else ""
        )
        title = d["title_ru"] if lang == "ru" else d["title_en"]
        dates = d["dates_ru"] if lang == "ru" else d["dates_en"]
        summary = d["summary_ru"] if lang == "ru" else d["summary_en"]
        tag = d["highlight_tag_ru"] if lang == "ru" else d["highlight_tag_en"]
        lang_hint = " · RU мини-группа" if lang == "ru" else " · RU group (EN on req.)"
        days_lbl = f'{d["days"]} дн.' if lang == "ru" else f'{d["days"]} days'
        pp = " / чел." if lang == "ru" else " / pp"
        seats = (
            f'{d["seats_left"]} из {d["seats_total"]} мест'
            if lang == "ru"
            else f'{d["seats_left"]}/{d["seats_total"]} left'
        )
        img_alt = (d.get("image_alt_ru") if lang == "ru" else d.get("image_alt_en")) or title
        return (
            f'<a class="dep-card" href="{href}" data-month="{d["month"]}" data-region="{d["region"]}" '
            f'data-status="{d["status"]}" data-addon="{1 if d.get("is_addon") else 0}" '
            f'data-tour-format="group_departure" data-departure-id="{d["departure_id"]}" '
            f'data-tour-code="{d["tour_code"]}" data-price-usd="{d["price_twin_usd"]}">'
            f'<div class="dth"><img src="{pref}{d["image"]}" alt="{esc(img_alt)}" loading="lazy" decoding="async">'
            f'<span class="dep-badge {st_cls}">{st_txt}</span>{opt_badge}</div>'
            f'<div class="dbd"><span class="dep-dates">{esc(dates)} · {days_lbl}</span>'
            f'<h3>{esc(title)}</h3><p>{esc(summary)}</p>'
            f'<span class="dep-tag">{esc(tag)}</span>'
            f'<div class="dep-foot"><div class="dep-price"><b>{self.price_span(d["price_twin_usd"], lang)}{pp}</b>'
            f'<small>3★ B&amp;B · {seats}{lang_hint}</small></div>'
            f'<span class="more">{"Подробнее →" if lang=="ru" else "View →"}</span></div></div></a>'
        )

    def similar_journeys(self, target: dict) -> list[dict]:
        """Smart similarity by shared collections, regions, and duration proximity."""
        tc = set(target["collections"])
        tr = set(target["regions"])
        scored = []
        for j in self.journeys:
            if j["slug"] == target["slug"]:
                continue
            c_overlap = len(tc & set(j["collections"]))
            r_overlap = len(tr & set(j["regions"]))
            d_close = max(0, 10 - abs(j["days"] - target["days"])) / 10.0
            score = c_overlap * 3 + r_overlap * 2 + d_close
            scored.append((score, j))
        scored.sort(key=lambda x: (-x[0], abs(x[1]["days"] - target["days"])))
        return [j for _, j in scored[:3]]

    def render_route_svg(self, stops: list[str], lang: str) -> str:
        if not stops:
            return ""
        xs = [60, 250, 440, 630, 820]
        pts = []
        coords = []
        for i, stop in enumerate(stops):
            row = i // 5
            col = i % 5
            if row % 2 == 1:
                col = 4 - col
            x = xs[col]
            y = 36 + row * 96
            coords.append((x, y, stop))
            pts.append(f"{x},{y}")
        rows = math.ceil(len(stops) / 5)
        h = rows * 96
        aria = ("Маршрут: " + " — ".join(stops)) if lang == "ru" else ("Route: " + " to ".join(stops))
        circles = []
        for idx, (x, y, label) in enumerate(coords):
            is_end = idx == 0 or idx == len(coords) - 1
            r = 7 if is_end else 5
            fill = "#c9a961" if is_end else "#0d1620"
            short = label if len(label) <= 18 else label[:17] + "…"
            circles.append(
                f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="#c9a961" stroke-width="2"/>'
                f'<text x="{x}" y="{y + 26}" text-anchor="middle" font-size="12" fill="currentColor">{esc(short)}</text>'
            )
        return (
            f'<svg class="rmap" viewBox="0 0 880 {h}" role="img" aria-label="{esc(aria)}">'
            f'<polyline fill="none" stroke="#c9a961" stroke-width="2" stroke-dasharray="4 5" points="{" ".join(pts)}"/>'
            + "".join(circles) + "</svg>"
            + f'<p style="font-size:.74rem;color:var(--mut);margin:6px 0 14px">{"Схематичный маршрут, не в масштабе." if lang=="ru" else "Schematic route, not to scale."}</p>'
        )

    def render_month_strip(self, scores: list[int], lang: str) -> str:
        letters = ["Я", "Ф", "М", "А", "М", "И", "И", "А", "С", "О", "Н", "Д"] if lang == "ru" else ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
        names = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"] if lang == "ru" else ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        labels = {0: ("нежелательно" if lang == "ru" else "avoid"), 1: ("возможно" if lang == "ru" else "fair"), 2: ("лучшее время" if lang == "ru" else "best")}
        spans = "".join(
            f'<span class="m m{scores[i]}" title="{names[i]}: {labels[scores[i]]}">{letters[i]}</span>'
            for i in range(min(12, len(scores)))
        )
        leg = (
            '<p class="leg"><i class="m m2"></i>Лучшее <i class="m m1"></i>Возможно <i class="m m0"></i>Нежелательно</p>'
            if lang == "ru"
            else '<p class="leg"><i class="m m2"></i>Best <i class="m m1"></i>Fair <i class="m m0"></i>Avoid</p>'
        )
        return f'<div class="mstrip">{spans}</div>{leg}'

    def render_currency_bar(self, lang: str) -> str:
        lbl = "Валюта отображения:" if lang == "ru" else "Display currency:"
        return (
            f'<div class="cur-bar"><span>{lbl}</span>'
            f'<div class="cur-sw" role="group" aria-label="{lbl}">'
            '<button type="button" data-cur="USD">USD</button>'
            '<button type="button" data-cur="RUB">RUB</button>'
            '<button type="button" data-cur="INR">INR</button>'
            '</div></div>'
        )

    def render_tour_pricing(self, j: dict, lang: str) -> str:
        p = j["pricing"]
        bar = self.render_currency_bar(lang)
        terms = self.render_terms_strip(lang)
        if p["type"] == "day_tour":
            heading = "Ориентировочная стоимость однодневного тура" if lang == "ru" else "Indicative Private Day Tour Prices"
            if lang == "ru":
                hdr = "<tr><th>Состав группы</th><th>Автомобиль</th><th class=\"rec\">За человека</th><th>Итого за группу</th></tr>"
                rows = [
                    f'<tr><td>1 гость (индивидуально)</td><td>Седан Swift Dzire AC</td><td class="rec"><strong>{self.price_span(p["solo"]["pp"], lang)}</strong></td><td>{self.price_span(p["solo"]["total"], lang, no_dual=True)}</td></tr>',
                    f'<tr><td>2 гостя (пара)</td><td>Седан Swift Dzire AC</td><td class="rec"><strong>{self.price_span(p["couple"]["pp"], lang)}</strong></td><td>{self.price_span(p["couple"]["total"], lang, no_dual=True)}</td></tr>',
                ]
                if "group_3" in p:
                    rows.append(f'<tr><td>Мини-группа (3 гостя)</td><td>Toyota Innova Crysta</td><td class="rec"><strong>{self.price_span(p["group_3"]["pp"], lang)}</strong></td><td>{self.price_span(p["group_3"]["total"], lang, no_dual=True)}</td></tr>')
                    rows.append(f'<tr><td>Мини-группа (4 гостя)</td><td>Toyota Innova Crysta</td><td class="rec"><strong>{self.price_span(p["group_4"]["pp"], lang)}</strong></td><td>{self.price_span(p["group_4"]["total"], lang, no_dual=True)}</td></tr>')
                else:
                    g3 = p["group_3_4"]["pp"] * 3
                    g4 = p["group_3_4"]["pp"] * 4
                    rows.append(f'<tr><td>Мини-группа (3–4 гостя)</td><td>Toyota Innova Crysta</td><td class="rec"><strong>{self.price_span(p["group_3_4"]["pp"], lang)}</strong></td><td><span data-usd="{g3}" data-usd-max="{g4}" data-fmt="range">{self.fmt_rub(g3)}–{self.fmt_rub(g4).replace("~","")}</span></td></tr>')
            else:
                hdr = "<tr><th>Group Size</th><th>Vehicle</th><th class=\"rec\">Price Per Person</th><th>Total Group Price</th></tr>"
                rows = [
                    f'<tr><td>Solo Traveller (1 Guest)</td><td>Swift Dzire AC Sedan</td><td class="rec"><strong>{self.price_span(p["solo"]["pp"], lang)}</strong></td><td>{self.price_span(p["solo"]["total"], lang)}</td></tr>',
                    f'<tr><td>Couple (2 Guests)</td><td>Swift Dzire AC Sedan</td><td class="rec"><strong>{self.price_span(p["couple"]["pp"], lang)}</strong></td><td>{self.price_span(p["couple"]["total"], lang)}</td></tr>',
                ]
                if "group_3" in p:
                    rows.append(f'<tr><td>Small Group (3 Guests)</td><td>Toyota Innova Crysta</td><td class="rec"><strong>{self.price_span(p["group_3"]["pp"], lang)}</strong></td><td>{self.price_span(p["group_3"]["total"], lang)}</td></tr>')
                    rows.append(f'<tr><td>Small Group (4 Guests)</td><td>Toyota Innova Crysta</td><td class="rec"><strong>{self.price_span(p["group_4"]["pp"], lang)}</strong></td><td>{self.price_span(p["group_4"]["total"], lang)}</td></tr>')
                else:
                    g3 = p["group_3_4"]["pp"] * 3
                    g4 = p["group_3_4"]["pp"] * 4
                    rows.append(f'<tr><td>Small Group (3–4 Guests)</td><td>Toyota Innova Crysta</td><td class="rec"><strong>{self.price_span(p["group_3_4"]["pp"], lang)}</strong></td><td><span data-usd="{g3}" data-usd-max="{g4}" data-fmt="range">{self.fmt_usd(g3)}–{self.fmt_usd(g4)}</span></td></tr>')
            intro = j["price_intro"][lang] or (
                "Включены частный автомобиль с кондиционером и водителем, гид IITG и входные билеты."
                if lang == "ru"
                else "Includes private AC vehicle with driver, Pan-India IITG licensed guide, and monument entry fees."
            )
            note = j["price_note"][lang]
            return f'<div class="price-sec" id="pricing"><h2>{heading}</h2>{bar}<p class="pmeta">{esc(intro)}</p><div class="ptbl-wrap"><table class="ptbl"><thead>{hdr}</thead><tbody>{"".join(rows)}</tbody></table></div><p class="pnote">{esc(note)}</p>{terms}</div>'

        # Multi-day 4-tier matrix
        heading = "Ориентировочная стоимость частного тура" if lang == "ru" else "Indicative Private Tour Prices"
        if lang == "ru":
            hdr = '<tr><th>Состав группы</th><th>Без отеля<small>Авто · Гид · Билеты</small></th><th>Отели 3★<small>с завтраком</small></th><th class="rec">Отели 4★<small>Рекомендуем · B&amp;B</small></th><th>Отели 5★ / Бутик<small>Люкс · B&amp;B</small></th></tr>'
            rlabels = [("couple_pp", "2 гостя (за человека)"), ("couple_total", "2 гостя (всего за пару)"), ("solo_pp", "1 гость (индивидуально)"), ("small_group_pp", "3–4 гостя (Innova · /чел.)")]
        else:
            hdr = '<tr><th>Group Size</th><th>Land-Only<small>Car · Guide · Tickets</small></th><th>3★ Comfort<small>with Breakfast</small></th><th class="rec">4★ Superior<small>Headline · B&amp;B</small></th><th>5★ / Boutique<small>Luxury · B&amp;B</small></th></tr>'
            rlabels = [("couple_pp", "Couple (2 Guests · /pp)"), ("couple_total", "Couple Total (2 Guests)"), ("solo_pp", "Solo Traveller (1 Guest)"), ("small_group_pp", "Small Group (3–4 Guests · Innova · /pp)")]
        rows = []
        for rk, rlbl in rlabels:
            rv = p[rk]
            rows.append(
                f'<tr><td>{rlbl}</td>'
                f'<td>{self.price_span(rv["land"], lang, no_dual=(rk!="couple_pp"))}</td>'
                f'<td>{self.price_span(rv["3star"], lang, no_dual=(rk!="couple_pp"))}</td>'
                f'<td class="rec"><strong>{self.price_span(rv["4star"], lang, no_dual=False if rk=="couple_pp" else True)}</strong></td>'
                f'<td>{self.price_span(rv["5star"], lang, no_dual=(rk!="couple_pp"))}</td></tr>'
            )
        return (
            f'<div class="price-sec" id="pricing"><h2>{heading}</h2>{bar}'
            f'<p class="pmeta">{esc(j["price_intro"][lang])}</p>'
            f'<div class="ptbl-wrap"><table class="ptbl"><thead>{hdr}</thead><tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="pnote">{esc(j["price_note"][lang])}</p>{terms}</div>'
        )

    # ------------------------------------------------------------------ PAGE BUILDERS
    def build_home(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        pref = self.prefix(home_rel)
        featured = sorted([j for j in self.journeys if j.get("featured")], key=lambda x: x["featured_order"])[:6]
        sig_cards = "".join(self.render_tour_card(j, pref, lang) for j in featured)
        upcoming = [d for d in self.departures if not d.get("is_addon") and d["status"] != "completed"][:4]
        dep_cards = "".join(self.render_dep_card(d, pref, lang) for d in upcoming)
        next_pills = "".join(
            f'<a class="fmt-pill" href="{pref}{home_rel}departures/{d["slug"]}/">'
            f'{esc(d["dates_ru"].split("–")[0].strip() if lang=="ru" else d["dates_en"].split("–")[0].strip())} · '
            f'{esc((d["region_ru"] if lang=="ru" else d["region_en"]))}</a>'
            for d in upcoming[:3]
        )
        top_dests = self.destinations[:6]
        dest_tiles = "".join(
            f'<a class="tile" href="{pref}{home_rel}destinations/{d["slug"]}/">'
            f'<img class="cover" src="{pref}{d["image"]}" alt="{esc(d["alt"][lang])}" loading="lazy" decoding="async">'
            f'<div class="ov"></div><div class="ci"><h3>{esc(d["title"][lang])}</h3><p>{esc(d["description"][lang])}</p></div></a>'
            for d in top_dests
        )
        if lang == "ru":
            fmt_strip = (
                '<section class="fmt-strip" aria-label="Форматы путешествий"><div class="wrap"><div class="fmt-grid">'
                '<div class="fmt-card private"><div>'
                '<div class="fmt-top"><span class="fmt-badge">Индивидуально</span><span class="fmt-meta">Ваши даты · 1–16 дней</span></div>'
                f'<h2>Частные туры ({len(self.journeys)})</h2>'
                '<p>Только для вас и ваших спутников: личный гид, авто с водителем, отели от 3★ до дворцов 5★ (или только гид и авто).</p></div>'
                f'<div class="fmt-acts"><a class="btn dk sm" href="{pref}ru/tours/">Смотреть {len(self.journeys)} маршрута</a>'
                '<a class="fmt-link" href="#signature-private">Авторские ↓</a></div></div>'
                '<div class="fmt-card group"><div>'
                '<div class="fmt-top"><span class="fmt-badge">100% гарантия · от 1 чел.</span><span class="fmt-meta">Фиксированные даты 2027</span></div>'
                '<h2>Групповые выезды 2027</h2>'
                '<p>10 выездов + Дев Дипавали (1–12 гостей). Состоятся даже при 1 участнике — можно ехать одному. Отели 3★ B&amp;B и все билеты включены.</p>'
                f'<div class="fmt-dates">{next_pills}</div></div>'
                f'<div class="fmt-acts"><a class="btn sm" href="{pref}ru/departures/">Все выезды 2027</a>'
                '<a class="fmt-link" href="#upcoming-groups">Ближайшие ↓</a></div></div>'
                '</div></div></section>'
            )
            main = (
                f'<section class="hero"><img class="cover" src="{pref}images/site/hero_01.jpeg" alt="Тадж-Махал на рассвете с отражением в центральном бассейне, Агра" fetchpriority="high">'
                '<div class="ov"></div><div class="hc"><span class="eb">Частные туры и мини-группы</span>'
                '<h1>Индия, <em>созданная</em> специально для вас.</h1>'
                '<p>Индивидуальные маршруты и мини-группы 2027 года (100% гарантированный выезд даже для 1 человека) с гидом с всеиндийской лицензией IITG и опытом 20+ лет — на русском или английском.</p>'
                f'<div class="acts"><a class="btn" href="{pref}ru/tours/">Частные туры ({len(self.journeys)})</a><a class="btn gold-ol" href="{pref}ru/departures/">Групповые выезды 2027</a><a class="btn ghost" href="{pref}ru/plan/">Спланировать поездку</a></div></div></section>'
                '<div class="trust"><span>Гид с всеиндийской лицензией IITG</span><span>Опыт 20+ лет</span><span>Русский и английский</span><span>Гарантированно от 1 гостя</span></div>'
                + fmt_strip
                + f'<section class="sec" id="signature-private"><div class="wrap"><div class="sh"><h2>Авторские частные маршруты</h2><p>Шесть программ, показывающих разнообразие Индии — от Золотого треугольника до Гималаев.</p></div>'
                f'<div class="grid">{sig_cards}</div>'
                f'<p style="text-align:center;margin-top:42px"><a class="btn dk" href="{pref}ru/tours/">Все {len(self.journeys)} частных маршрута</a></p></div></section>'
                f'<section class="sec alt" id="upcoming-groups"><div class="wrap"><div class="sh"><h2>Ближайшие групповые выезды 2027</h2><p>Камерные мини-группы (1–12 гостей, 100% гарантия даже от 1 участника) с фиксированными датами, отелями 3★ B&amp;B и всеми билетами. Лично с Викрамджитом.</p></div>'
                f'<div class="dep-grid" id="upcoming-deps">{dep_cards}</div>'
                f'<p style="text-align:center;margin-top:34px"><a class="btn dk" href="{pref}ru/departures/">Все 10 выездов + адд-он Дев Дипавали →</a></p></div></section>'
                f'<section class="sec"><div class="wrap"><div class="sh"><h2>Куда вы хотите поехать?</h2><p>Путеводители по направлениям: памятники и маршруты, которые их посещают.</p></div>'
                f'<div class="grid">{dest_tiles}</div>'
                f'<p style="text-align:center;margin-top:42px"><a class="btn dk" href="{pref}ru/destinations/">Все направления</a></p></div></section>'
                '<section class="sec alt"><div class="wrap"><div class="sh"><h2>Почему выбирают лицензированного гида</h2><p>Каждый маршрут строится вокруг глубины впечатлений, комфорта и полной свободы.</p></div>'
                '<div class="cols4">'
                '<div class="val"><h3>Ваш ритм</h3><p>В частных турах темп полностью ваш; в мини-группах 2027 года — спокойный ритм (1–12 чел., гарантированный выезд даже для 1 гостя). Мы задерживаемся там, где вам интересно.</p></div>'
                '<div class="val"><h3>Один гид от начала до конца</h3><p>Один и тот же аккредитованный эксперт сопровождает вас на всём маршруте на комфортном личном автомобиле с проверенным водителем.</p></div>'
                '<div class="val"><h3>Глубина на вашем языке</h3><p>Свободный русский и английский. Образование в области права и русской литературы позволяет рассказывать об Индии глубоко и живым языком.</p></div>'
                '<div class="val"><h3>Без навязанного шопинга</h3><p>Никаких комиссионных заездов и туристических лавок. Визиты в ремесленные мастерские — только по вашему желанию.</p></div>'
                '</div></div></section>'
                '<section class="sec"><div class="wrap"><div class="sh"><h2>Как это работает</h2><p>Прямое и прозрачное планирование с гидом, который лично проведёт вашу поездку.</p></div>'
                '<div class="steps"><div><span>01</span><h3>Опишите пожелания</h3><p>Укажите примерные даты, регионы, темп и уровень отелей — или выберите любой маршрут как основу.</p></div>'
                '<div><span>02</span><h3>Получите программу</h3><p>В течение 24 часов я подготовлю подробный план по дням и прозрачный расчёт стоимости, который мы доработаем вместе.</p></div>'
                '<div><span>03</span><h3>Путешествуйте спокойно</h3><p>Вас встречает личный автомобиль с кондиционером, опытный водитель и ваш гид — все билеты, тайминг и логистика уже решены.</p></div></div></div></section>'
                f'<section class="sec alt"><div class="wrap split"><div class="ph"><img class="cover" src="{pref}images/site/guide_portrait_01.jpeg" alt="Викрамджит Сингх" loading="lazy"></div>'
                f'<div><span class="eb">Ваш частный гид</span><h2>Намасте, меня зовут Викрамджит Сингх</h2>'
                '<p>Более двадцати лет я вожу путешественников со всего мира по великим памятникам, храмам и диким уголкам Индии. Каждый маршрут, который я составляю, — частный, неторопливый и построен вокруг вас.</p>'
                f'<a class="btn ol" href="{pref}ru/about/">Моя история</a></div></div></section>'
                + self.render_ta_card("ru")
                + self.render_cta(pref, "ru")
            )
            title = "Частные туры по Индии с русскоязычным гидом"
            desc = "Частные путешествия по Индии с гидом с всеиндийской лицензией IITG: Золотой треугольник, Раджастан, Гималаи, Варанаси, Каджурахо — на русском или английском."
            extra = f'<script src="{pref}js/departures.js?v={self.deps_js_v}" defer></script>'
        else:
            legacy_json = json.dumps(LEGACY_HASH_MAP, ensure_ascii=False)
            fmt_strip = (
                '<section class="fmt-strip" aria-label="Travel formats"><div class="wrap"><div class="fmt-grid">'
                '<div class="fmt-card private"><div>'
                '<div class="fmt-top"><span class="fmt-badge">Bespoke</span><span class="fmt-meta">Your dates · 1–16 days</span></div>'
                f'<h2>Private Custom Tours ({len(self.journeys)})</h2>'
                '<p>Exclusively for your party with a dedicated guide, AC car and driver—from Land-Only to 5★ heritage stays.</p></div>'
                f'<div class="fmt-acts"><a class="btn dk sm" href="{pref}tours/">Explore {len(self.journeys)} private tours</a>'
                '<a class="fmt-link" href="#signature-private">Highlights ↓</a></div></div>'
                '<div class="fmt-card group"><div>'
                '<div class="fmt-top"><span class="fmt-badge">100% Guaranteed · 1+</span><span class="fmt-meta">Fixed 2027 dates</span></div>'
                '<h2>2027 Group Departures</h2>'
                '<p>10 dated departures + Dev Deepawali (1–12 guests). Runs even for 1 guest—solo travelers welcome. 3★ B&amp;B &amp; tickets included.</p>'
                f'<div class="fmt-dates">{next_pills}</div></div>'
                f'<div class="fmt-acts"><a class="btn sm" href="{pref}departures/">View 2027 calendar</a>'
                '<a class="fmt-link" href="#upcoming-groups">Upcoming ↓</a></div></div>'
                '</div></div></section>'
            )
            main = (
                f'<section class="hero"><img class="cover" src="{pref}images/site/hero_01.jpeg" alt="Taj Mahal at sunrise reflected in the central pool, Agra" fetchpriority="high">'
                '<div class="ov"></div><div class="hc"><span class="eb">Private &amp; small-group journeys</span>'
                '<h1>India, <em>thoughtfully</em> crafted around you.</h1>'
                '<p>Private custom tours and 2027 small-group departures (100% guaranteed to run even for 1 guest), led personally by a Pan-India IITG licensed guide with 20+ years of experience.</p>'
                f'<div class="acts"><a class="btn" href="{pref}tours/">Private Tours ({len(self.journeys)})</a><a class="btn gold-ol" href="{pref}departures/">2027 Group Departures</a><a class="btn ghost" href="{pref}plan/">Plan Your Journey</a></div></div></section>'
                '<div class="trust"><span>Pan-India IITG licensed guide</span><span>20+ years</span><span>English &amp; Russian</span><span>Guaranteed from 1 guest</span></div>'
                + fmt_strip
                + f'<section class="sec" id="signature-private"><div class="wrap"><div class="sh"><h2>Signature private journeys</h2><p>Six itineraries that show the range of India, from the Golden Triangle to the Himalayas.</p></div>'
                f'<div class="grid">{sig_cards}</div>'
                f'<p style="text-align:center;margin-top:42px"><a class="btn dk" href="{pref}tours/">All {len(self.journeys)} private journeys</a></p></div></section>'
                f'<section class="sec alt" id="upcoming-groups"><div class="wrap"><div class="sh"><h2>Upcoming 2027 Group Departures</h2><p>Curated small-group journeys (1–12 guests, 100% guaranteed even for 1 guest) with fixed dates, 3★ B&amp;B hotels and all monument entries included. Primarily Russian-speaking groups; English on request.</p></div>'
                f'<div class="dep-grid" id="upcoming-deps">{dep_cards}</div>'
                f'<p style="text-align:center;margin-top:34px"><a class="btn dk" href="{pref}departures/">View all 10 departures + Dev Deepawali Add-On →</a></p></div></section>'
                f'<section class="sec"><div class="wrap"><div class="sh"><h2>Where would you like to go?</h2><p>Destination guides with the monuments and the journeys that visit them.</p></div>'
                f'<div class="grid">{dest_tiles}</div>'
                f'<p style="text-align:center;margin-top:42px"><a class="btn dk" href="{pref}destinations/">All destinations</a></p></div></section>'
                '<section class="sec alt"><div class="wrap"><div class="sh"><h2>Why travel with a Pan-India licensed guide</h2><p>Every journey is built around unhurried insight, comfort and complete independence.</p></div>'
                '<div class="cols4">'
                '<div class="val"><h3>Your pace</h3><p>Private journeys move strictly at your pace; small-group departures stay unhurried at 1–12 guests (100% guaranteed from 1). We linger where you are curious.</p></div>'
                '<div class="val"><h3>One guide, start to finish</h3><p>The same Pan-India IITG licensed guide accompanies you throughout, paired with a private AC vehicle and vetted chauffeur.</p></div>'
                '<div class="val"><h3>Depth in your language</h3><p>Fluent English and Russian, backed by degrees in law and Russian literature that bring India\'s history and culture vividly to life.</p></div>'
                '<div class="val"><h3>Zero forced shopping</h3><p>No commission detours or tourist-trap emporiums. Every hour belongs solely to your itinerary.</p></div>'
                '</div></div></section>'
                '<section class="sec"><div class="wrap"><div class="sh"><h2>How it works</h2><p>Simple, direct planning with the guide who will actually travel with you.</p></div>'
                '<div class="steps"><div><span>01</span><h3>Share your vision</h3><p>Tell me your preferred dates, pace, regions and hotel style—or pick any route as a starting point.</p></div>'
                '<div><span>02</span><h3>Receive a bespoke plan</h3><p>Within 24 hours I send a day-by-day draft and transparent quotation, refined together until every detail fits.</p></div>'
                '<div><span>03</span><h3>Travel effortlessly</h3><p>Arrive to your private AC vehicle, vetted driver and personal guide—handling timing, tickets and logistics smoothly.</p></div></div></div></section>'
                f'<section class="sec alt"><div class="wrap split"><div class="ph"><img class="cover" src="{pref}images/site/guide_portrait_01.jpeg" alt="Vikramjeet Singh" loading="lazy"></div>'
                f'<div><span class="eb">Your private guide</span><h2>Namaste, I am Vikramjeet Singh</h2>'
                '<p>For over twenty years I have guided travellers from around the world through India\'s great monuments, temples and wild places. Every journey I design is private, unhurried and shaped around the person I am guiding.</p>'
                f'<a class="btn ol" href="{pref}about/">Read my story</a></div></div></section>'
                + self.render_ta_card("en")
                + self.render_cta(pref, "en")
                + f'<script>(function(){{var h=location.hash;if(h.indexOf("#/")!==0)return;var p=h.slice(2).split("/"),m={legacy_json};if(p[0]==="journeys"&&m[p[1]])location.replace("tours/"+m[p[1]]+"/");else if(p[0]==="journeys")location.replace("tours/");else if(p[0]==="destinations")location.replace("destinations/");else if(p[0]==="collections")location.replace("collections/");else if(p[0]==="about")location.replace("about/");else if(p[0]==="plan")location.replace("plan/");}})();</script>'
            )
            title = "Private Guided Tours of India"
            desc = "Private guided India tours with an IITG-licensed guide: Golden Triangle, Rajasthan, Himalaya, Varanasi & Khajuraho in English or Russian."
            extra = f'<script src="{pref}js/departures.js?v={self.deps_js_v}" defer></script>'

        agency_id = f"{DOMAIN}/{home_rel}#agency"
        person_id = f"{DOMAIN}/{home_rel}#vikramjeet"
        schema = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "TravelAgency",
                    "@id": agency_id,
                    "name": self.site["brand"],
                    "url": f"{DOMAIN}/{home_rel}",
                    "email": self.site["email"],
                    "telephone": "+91-97113-49497",
                    "description": desc,
                    "areaServed": "Индия" if lang == "ru" else "India",
                    "availableLanguage": ["Russian", "English"] if lang == "ru" else ["English", "Russian"],
                    "address": {
                        "@type": "PostalAddress",
                        "streetAddress": "Vasant Kunj",
                        "addressLocality": "Нью-Дели" if lang == "ru" else "New Delhi",
                        "addressRegion": "Дели" if lang == "ru" else "Delhi",
                        "postalCode": "110070",
                        "addressCountry": "IN"
                    },
                    "sameAs": self.site["same_as"][lang],
                    "founder": {"@id": person_id}
                },
                {
                    "@type": "Person",
                    "@id": person_id,
                    "name": self.site["guide_ru"] if lang == "ru" else self.site["guide_en"],
                    "jobTitle": "Частный гид по Индии с всеиндийской лицензией IITG" if lang == "ru" else "Pan-India IITG Licensed Private Tour Guide",
                    "worksFor": {"@id": agency_id},
                    "knowsLanguage": ["Russian", "English", "Hindi"] if lang == "ru" else ["English", "Russian", "Hindi"],
                    "url": f"{DOMAIN}/{home_rel}about/"
                }
            ]
        }
        self.render_page(home_rel, lang, title, desc, main, active_nav="", jsonld_list=[schema], extra_scripts=extra, preload_image="images/site/hero_01.jpeg")

    def build_tour_detail(self, j: dict, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f'{home_rel}tours/{j["slug"]}/'
        pref = self.prefix(rel)
        dur_lbl = (
            f'{j["days"]} дн. (без ночлега)' if (lang == "ru" and j["nights"] == 0)
            else f'1 Day (no overnight)' if (lang == "en" and j["nights"] == 0)
            else f'{j["days"]} дн., {j["nights"]} ноч.' if lang == "ru"
            else f'{j["days"]} Days, {j["nights"]} Nights'
        )
        pace_cls = j["pace_code"].replace("very-fast", "Very").replace("fast", "Fast").replace("moderate", "Moderate")
        hl_html = "".join(f"<li>{esc(x)}</li>" for x in j["highlights"][lang])
        days_html = "".join(
            f'<details class="dday"{" open" if idx == 0 else ""}><summary><b>{esc(d["label"])}</b><span>{esc(d["title"])}</span></summary>'
            f'<div class="dbody">{"".join(f"<p>{esc(p)}</p>" for p in d["paragraphs"])}</div></details>'
            for idx, d in enumerate(j["itinerary"][lang])
        )
        expand_btn = (
            f'<button class="expand" id="ea" type="button" data-o="0" data-c="{"Свернуть все дни" if lang=="ru" else "Collapse all days"}" data-e="{"Развернуть все дни" if lang=="ru" else "Expand all days"}">{"Развернуть все дни" if lang=="ru" else "Expand all days"}</button>'
            if len(j["itinerary"][lang]) > 1 else ""
        )

        # Linked 2027 group departures — properly localized! (Fixes Russian-on-EN leak)
        dep_callouts = []
        for dep in self.departures:
            if j["slug"] in dep.get("linked_private_slugs", []):
                dt = dep["dates_ru"] if lang == "ru" else dep["dates_en"]
                tt = dep["title_ru"] if lang == "ru" else dep["title_en"]
                if dep.get("is_addon"):
                    prefix_lbl = "Опция расширения:" if lang == "ru" else "Optional extension:"
                else:
                    prefix_lbl = "Также проводится в мини-группе:" if lang == "ru" else "Also runs as a 2027 small group:"
                seats_txt = f'{dep["seats_left"]} мест свободно' if lang == "ru" else f'{dep["seats_left"]} seats left'
                btn_txt = "Смотреть даты →" if lang == "ru" else "View departure →"
                dep_callouts.append(
                    f'<div class="dep-callout" data-tour-format="group_departure" data-departure-id="{dep["departure_id"]}" data-price-usd="{dep["price_twin_usd"]}">'
                    f'<div><strong>{prefix_lbl} {esc(dt)}</strong>'
                    f'<span>{esc(tt)} · {self.price_span(dep["price_twin_usd"], lang)} / {"чел." if lang=="ru" else "pp"} (3★ B&amp;B) · {seats_txt}</span></div>'
                    f'<a class="btn sm" href="{pref}{home_rel}departures/{dep["slug"]}/">{btn_txt}</a></div>'
                )

        inc_html = "".join(f"<li>{esc(x)}</li>" for x in j["included"][lang])
        exc_html = "".join(f"<li>{esc(x)}</li>" for x in j["excluded"][lang])
        gtk_html = (
            f'<h2>{"Полезно знать" if lang=="ru" else "Good to know"}</h2><ul class="good">'
            + "".join(f"<li>{esc(x)}</li>" for x in j["good_to_know"][lang]) + "</ul>"
            if j["good_to_know"][lang] else ""
        )
        mon_html = ""
        if j["monuments"]:
            m_items = []
            for m in j["monuments"]:
                if not self.img_exists(m["image"]):
                    continue
                mobj = self.mon_by_key.get((m["region"], m["slug"]))
                mlbl = mobj["card_label"][lang] if mobj else m["label"]
                malt = mobj["card_alt"][lang] if mobj else mlbl
                m_items.append(
                    f'<a class="mon" href="{pref}{home_rel}destinations/{m["region"]}/{m["slug"]}/">'
                    f'<img class="cover" src="{pref}{m["image"]}" alt="{esc(malt)}" loading="lazy" decoding="async">'
                    f'<span>{esc(mlbl)}</span></a>'
                )
            m_cards = "".join(m_items)
            if m_cards:
                mon_html = f'<h2>{"Места этого маршрута" if lang=="ru" else "Places on this journey"}</h2><div class="mgrid lb">{m_cards}</div>'

        faq_html = "".join(
            f'<div class="fq"><details><summary>{esc(f["q"])}</summary><p>{esc(f["a"])}</p></details></div>'
            for f in j["faqs"][lang]
        )
        theme_chips = " ".join(
            f'<a class="chip" href="{pref}{home_rel}collections/{cs}/">{esc(self.c_by_slug[cs]["card_title"][lang] if "card_title" in self.c_by_slug[cs] else self.c_by_slug[cs]["title"][lang])}</a>'
            for cs in j["collections"] if cs in self.c_by_slug
        )
        dest_chips = " ".join(
            f'<a class="chip" href="{pref}{home_rel}destinations/{ds}/">{esc(self.d_by_slug[ds]["title"][lang])}</a>'
            for ds in j["destinations"] if ds in self.d_by_slug
        )
        sim_cards = "".join(self.render_tour_card(s, pref, lang) for s in self.similar_journeys(j))

        wa_msg = (
            f'Здравствуйте, Викрамджит! Меня интересует тур «{j["title"]["ru"]}» ({j["code"]}).'
            if lang == "ru"
            else f'Hello Vikramjeet, I am interested in "{j["title"]["en"]}" ({j["code"]}).'
        )
        price_fact_lbl = ("От " if lang == "ru" else "From ") + self.price_span(j["pricing"]["headline_usd"], lang) + (" / чел." if lang == "ru" else " / pp")
        tier_suffix = " (1 день)" if (lang == "ru" and j["days"] == 1) else (" (Day Tour)" if j["days"] == 1 else " (4★ B&B)")

        main = (
            f'<section class="jh"><img class="cover" src="{pref}{j["hero_image"]}" alt="{esc(j["hero_alt"][lang])}" fetchpriority="high">'
            '<div class="ov" style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,22,32,.45),rgba(13,22,32,.9))"></div>'
            f'<div class="hc"><div class="bc" style="color:#fff"><a href="{pref}{home_rel}tours/">{"Туры" if lang=="ru" else "Tours"}</a> · {esc(j["code"])}</div>'
            f'<h1>{esc(j["title"][lang])}</h1><p>{esc(j["route_line"][lang])}</p></div></section>'
            f'<div class="facts"><div class="wrap">'
            f'<div class="fact"><span>{"Длительность" if lang=="ru" else "Duration"}</span><b>{dur_lbl}</b></div>'
            f'<div class="fact"><span>{"Темп" if lang=="ru" else "Pace"}</span><b><i class="pace {pace_cls}" style="font-style:normal">{esc(j["pace"][lang])}</i></b></div>'
            f'<div class="fact"><span>{"Лучшее время" if lang=="ru" else "Best time"}</span><b>{esc(j["best_time_short"][lang])}</b></div>'
            f'<div class="fact"><span>{"Тип путешествия" if lang=="ru" else "Journey type"}</span><b>{esc(j["journey_type"][lang])}</b></div>'
            f'<div class="fact"><span>{"Цена" if lang=="ru" else "Price"}</span><b>{price_fact_lbl}{tier_suffix}</b></div>'
            '</div></div>'
            f'<div class="jb" data-tour-format="private" data-tour-code="{esc(j["code"])}" data-price-usd="{j["pricing"]["headline_usd"]}"><div>'
            f'<h2>{"О путешествии" if lang=="ru" else "The journey"}</h2><p class="lead">{esc(j["lead"][lang])}</p>'
            + (f'<p style="color:var(--mut);font-size:.9rem">{esc(j["overview"][lang])}</p>' if j["overview"][lang] else "")
            + f'<h2>{"Главное" if lang=="ru" else "Highlights"}</h2><ul class="chips">{hl_html}</ul>'
            + f'<h2>{"Маршрут и программа по дням" if lang=="ru" else "Route and day by day"}</h2>'
            + self.render_route_svg(j["stops"][lang], lang)
            + expand_btn + days_html
            + f'<h2>{"Лучшее время для поездки" if lang=="ru" else "Best time to visit"}</h2><div class="bt">'
            + self.render_month_strip(j["month_scores"], lang)
            + f'<p>{esc(j["best_time_summary"][lang])}</p>'
            + f'<p style="color:var(--mut);font-size:.9rem">{esc(j["best_time_note"][lang])}</p></div>'
            + "".join(dep_callouts)
            + self.render_tour_pricing(j, lang)
            + f'<h2>{"Что включено" if lang=="ru" else "What is included"}</h2><div class="ie">'
            f'<div><h3>{"Включено" if lang=="ru" else "Included"}</h3><ul class="ck">{inc_html}</ul></div>'
            f'<div><h3>{"Не включено" if lang=="ru" else "Not included"}</h3><ul class="xx">{exc_html}</ul></div></div>'
            + f'<p style="color:var(--mut);font-size:.82rem;margin-top:12px">{"Единые прозрачные условия для всех маршрутов; точная категория отеля и итоговая сумма подтверждаются в вашем расчёте." if lang=="ru" else "Uniform policy across all private journeys; your personal quotation confirms your exact hotel tier and final total."}</p>'
            + gtk_html + mon_html
            + f'<h2>{"Вопросы" if lang=="ru" else "Questions"}</h2>{faq_html}'
            + f'<h2>{"Темы" if lang=="ru" else "Themes"}</h2><p>{theme_chips}</p>'
            + f'<h2>{"Направления" if lang=="ru" else "Destinations"}</h2><p>{dest_chips}</p></div>'
            f'<aside><div class="panel"><h3>{"Запросить это путешествие" if lang=="ru" else "Request this journey"}</h3>'
            f'<p>{"Сообщите даты, и я пришлю частную программу и расчёт стоимости в течение 24 часов." if lang=="ru" else "Tell me your dates and I will send a private itinerary and quotation within 24 hours."}</p>'
            f'<a class="btn full" href="{pref}{home_rel}plan/?tour={j["slug"]}">{"Запросить программу" if lang=="ru" else "Request an itinerary"}</a>'
            f'<a class="btn ghost full" href="{wa_link(self.site["phone_wa"], wa_msg)}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="btn ghost full" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
            f'<a class="badge" href="{pref}{home_rel}about/#licence">{"Частный гид с всеиндийской лицензией IITG" if lang=="ru" else "Pan-India IITG licensed guide"}</a>'
            '</div></aside></div>'
            f'<section class="sec alt"><div class="wrap"><div class="sh"><h2>{"Похожие путешествия" if lang=="ru" else "Similar journeys"}</h2></div>'
            f'<div class="grid">{sim_cards}</div></div></section>'
            + self.render_cta(pref, lang)
        )

        trip_schema = {
            "@context": "https://schema.org",
            "@type": "TouristTrip",
            "name": j["title"][lang],
            "description": j["schema_description"][lang],
            "provider": {"@type": "TravelAgency", "name": self.site["brand"], "url": DOMAIN},
            "offers": {"@type": "Offer", "price": str(j["pricing"]["headline_usd"]), "priceCurrency": "USD", "url": f"{DOMAIN}/{rel}"},
            "itinerary": {
                "@type": "ItemList",
                "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": s} for i, s in enumerate(j["stops"][lang])]
            }
        }
        faq_schema = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in j["faqs"][lang]]
        }
        bc_schema = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Туры" if lang == "ru" else "Tours", "item": f"{DOMAIN}/{home_rel}tours/"},
                {"@type": "ListItem", "position": 3, "name": j["title"][lang], "item": f"{DOMAIN}/{rel}"},
            ]
        }
        self.render_page(
            rel, lang, j["meta_title"][lang], j["meta_description"][lang], main,
            active_nav="tours", jsonld_list=[trip_schema, faq_schema, bc_schema], og_image=j["hero_image"]
        )

    def build_tours_index(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f"{home_rel}tours/"
        pref = self.prefix(rel)
        cards = "".join(self.render_tour_card(j, pref, lang, include_data_attrs=True) for j in self.journeys)
        col_opts = "".join(
            f'<option value="{c["slug"]}">{esc(c.get("card_title", c["title"])[lang])}</option>'
            for c in self.collections if c["kind"] == "journeys"
        )
        regions = [
            ("delhi", "Дели" if lang == "ru" else "Delhi"),
            ("agra", "Агра" if lang == "ru" else "Agra"),
            ("jaipur", "Джайпур" if lang == "ru" else "Jaipur"),
            ("golden-triangle", "Золотой треугольник" if lang == "ru" else "Golden Triangle"),
            ("rajasthan", "Раджастан" if lang == "ru" else "Rajasthan"),
            ("central-india", "Каджурахо / Панна / Орчха" if lang == "ru" else "Khajuraho / Panna / Orchha"),
            ("varanasi", "Варанаси" if lang == "ru" else "Varanasi"),
            ("bihar", "Буддийский маршрут (Бихар)" if lang == "ru" else "Buddhist Circuit (Bihar)"),
            ("himachal", "Химачал-Прадеш" if lang == "ru" else "Himachal Pradesh"),
            ("punjab", "Пенджаб (Амритсар)" if lang == "ru" else "Punjab (Amritsar)"),
            ("east-himalaya", "Дарджилинг и Сикким" if lang == "ru" else "Darjeeling & Sikkim"),
            ("maharashtra", "Махараштра (Декан)" if lang == "ru" else "Maharashtra (Deccan)"),
        ]
        reg_opts = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in regions)
        main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if lang=="ru" else "Home"}</a> · {"Туры" if lang=="ru" else "Tours"}</div>'
            f'<h1>{"Частные путешествия" if lang=="ru" else "Private journeys"}</h1>'
            f'<p>{len(self.journeys)} {"программы — каждая настраивается под вас после запроса. Цены многодневных туров показаны за 4★ B&amp;B." if lang=="ru" else "itineraries, each tailored to you after you enquire. Multi-day cards show the 4★ B&amp;B headline price."}</p></div></section>'
            f'<section class="sec"><div class="wrap">'
            + self.render_currency_bar(lang)
            + '<div class="filter-bar">'
            f'<select id="tf-duration" aria-label="{"Длительность" if lang=="ru" else "Duration"}">'
            f'<option value="">{"Любая длительность" if lang=="ru" else "All durations"}</option>'
            f'<option value="1-1">{"1 день" if lang=="ru" else "1 day"}</option>'
            f'<option value="2-3">{"2–3 дня" if lang=="ru" else "2–3 days"}</option>'
            f'<option value="4-7">{"4–7 дней" if lang=="ru" else "4–7 days"}</option>'
            f'<option value="8-14">{"8–14 дней" if lang=="ru" else "8–14 days"}</option>'
            f'<option value="15-99">{"15+ дней" if lang=="ru" else "15+ days"}</option></select>'
            f'<select id="tf-collection" aria-label="{"Тема" if lang=="ru" else "Collection"}"><option value="">{"Все темы" if lang=="ru" else "All collections"}</option>{col_opts}</select>'
            f'<select id="tf-region" aria-label="{"Регион" if lang=="ru" else "Region"}"><option value="">{"Все регионы" if lang=="ru" else "All regions"}</option>{reg_opts}</select>'
            f'<select id="tf-pace" aria-label="{"Темп" if lang=="ru" else "Pace"}"><option value="">{"Любой темп" if lang=="ru" else "Any pace"}</option>'
            f'<option value="moderate">{"Умеренный" if lang=="ru" else "Moderate"}</option>'
            f'<option value="fast">{"Быстрый" if lang=="ru" else "Fast"}</option>'
            f'<option value="very-fast">{"Очень быстрый" if lang=="ru" else "Very fast"}</option></select>'
            f'<button type="button" id="tf-reset">{"Сбросить" if lang=="ru" else "Reset"}</button>'
            '<span class="filter-meta" id="tf-count"></span></div>'
            f'<h2 class="sr-only">{"Каталог частных туров" if lang=="ru" else "Private tour catalogue"}</h2>'
            f'<div class="grid" id="tour-catalog">{cards}</div></div></section>'
            + self.render_cta(pref, lang)
        )
        bc = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Туры" if lang == "ru" else "Tours", "item": f"{DOMAIN}/{rel}"},
            ]
        }
        self.render_page(
            rel, lang,
            "Частные туры по Индии" if lang == "ru" else "Private Tours of India",
            f'{len(self.journeys)} {"частных путешествий по Индии: от однодневных поездок до 16-дневных одиссей." if lang=="ru" else "private guided journeys across India, from one-day trips to 16-day odysseys."}',
            main, active_nav="tours", jsonld_list=[bc],
            extra_scripts=f'<script src="{pref}js/filters.js?v={self.filters_js_v}" defer></script>'
        )

    def build_collections(self, lang: str, only_slugs: set[str] | None = None) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f"{home_rel}collections/"
        pref = self.prefix(rel)
        cnt = len(self.collections)
        tiles = "".join(
            f'<a class="tile" href="{pref}{home_rel}collections/{c["slug"]}/">'
            f'<img class="cover" src="{pref}{c["image"]}" alt="{esc(c["alt"][lang])}" loading="lazy" decoding="async">'
            f'<div class="ov"></div><div class="ci"><h3>{esc(c.get("card_title", c["title"])[lang])}</h3><p>{esc(c.get("card_description", c["description"])[lang])}</p></div></a>'
            for c in self.collections
        )
        main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if lang=="ru" else "Home"}</a> · {"Темы" if lang=="ru" else "Collections"}</div>'
            f'<h1>{"Темы путешествий" if lang=="ru" else "Journey collections"}</h1>'
            f'<p>{cnt} {"авторских тем. Каждая объединяет путешествия одного духа." if lang=="ru" else "curated collections. Each gathers journeys with one shared spirit."}</p></div></section>'
            f'<section class="sec"><div class="wrap"><h2 class="sr-only">{"Все темы путешествий" if lang=="ru" else "All journey collections"}</h2><div class="grid">{tiles}</div></div></section>'
            + self.render_cta(pref, lang)
        )
        bc = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Темы" if lang == "ru" else "Collections", "item": f"{DOMAIN}/{rel}"},
            ]
        }
        self.render_page(
            rel, lang,
            "Темы путешествий" if lang == "ru" else "Journey Collections",
            f'{cnt} {"авторских тем частных туров по Индии." if lang=="ru" else "curated collections for private tours of India."}',
            main, active_nav="collections", jsonld_list=[bc]
        )

        for c in self.collections:
            if only_slugs and c["slug"] not in only_slugs:
                continue
            crel = f'{home_rel}collections/{c["slug"]}/'
            cpref = self.prefix(crel)
            if c["kind"] == "departures":
                items = [d for d in self.departures if c["slug"] in d.get("collections", [])]
                body_grid = f'<div class="dep-grid">{"".join(self.render_dep_card(d, cpref, lang) for d in items)}</div>'
            else:
                items = [j for j in self.journeys if c["slug"] in j["collections"]]
                body_grid = f'<div class="grid">{"".join(self.render_tour_card(j, cpref, lang) for j in items)}</div>'
            ctitle = c["title"][lang]
            cdesc = c["description"][lang]
            cmain = (
                f'<section class="pg"><div class="wrap"><div class="bc"><a href="{cpref}{home_rel}">{"Главная" if lang=="ru" else "Home"}</a> · '
                f'<a href="{cpref}{home_rel}collections/">{"Темы" if lang=="ru" else "Collections"}</a> · {esc(c.get("card_title", c["title"])[lang])}</div>'
                f'<h1>{esc(ctitle)}</h1><p>{esc(cdesc)}</p></div></section>'
                f'<section class="sec"><div class="wrap"><h2 class="sr-only">{"Маршруты подборки" if lang=="ru" else "Journeys in this collection"}</h2>{self.render_currency_bar(lang)}{body_grid}</div></section>'
                + self.render_cta(cpref, lang)
            )
            cbc = {
                "@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                    {"@type": "ListItem", "position": 2, "name": "Темы" if lang == "ru" else "Collections", "item": f"{DOMAIN}/{home_rel}collections/"},
                    {"@type": "ListItem", "position": 3, "name": ctitle, "item": f"{DOMAIN}/{crel}"},
                ]
            }
            self.render_page(
                crel, lang, c.get("meta_title", c["title"])[lang], c.get("meta_description", c["description"])[lang],
                cmain, active_nav="collections", jsonld_list=[cbc], og_image=c["image"]
            )

    def build_departures(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f"{home_rel}departures/"
        pref = self.prefix(rel)
        cards = "".join(self.render_dep_card(d, pref, lang) for d in self.departures)
        months = sorted({d["month"]: (d["month_ru"] if lang == "ru" else d["month_en"]) for d in self.departures}.items())
        regions = sorted({d["region"]: (d["region_ru"] if lang == "ru" else d["region_en"]) for d in self.departures}.items())
        m_opts = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in months)
        r_opts = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in regions)
        main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if lang=="ru" else "Home"}</a> · {"Групповые туры 2027" if lang=="ru" else "Group Departures 2027"}</div>'
            f'<h1>{"Авторские мини-группы 2027" if lang=="ru" else "2027 Hosted Small-Group Departures"}</h1>'
            f'<p>{"10 фиксированных выездов (1–12 гостей, 100% гарантированный выезд даже от 1 участника) + расширение «Дев Дипавали в Варанаси» — каждый тур лично ведёт Викрамджит Сингх (всеиндийская лицензия IITG)." if lang=="ru" else "10 dated departures (1–12 guests, 100% guaranteed to run even for 1 guest) plus our Varanasi Dev Deepawali add-on — every journey personally led by Vikramjeet Singh (Pan-India IITG Licensed Guide)."}</p></div></section>'
            f'<section class="sec"><div class="wrap">{self.render_booking_reassurance(lang)}{self.render_currency_bar(lang)}'
            f'<div class="filter-bar">'
            f'<select id="f-month" aria-label="{"Месяц" if lang=="ru" else "Month"}"><option value="">{"Все месяцы" if lang=="ru" else "All months"}</option>{m_opts}</select>'
            f'<select id="f-region" aria-label="{"Регион" if lang=="ru" else "Region"}"><option value="">{"Все регионы" if lang=="ru" else "All regions"}</option>{r_opts}</select>'
            f'<select id="f-status" aria-label="{"Статус" if lang=="ru" else "Status"}"><option value="">{"Любой статус" if lang=="ru" else "All statuses"}</option>'
            f'<option value="open">{"Открыто" if lang=="ru" else "Open"}</option><option value="few_seats">{"Мало мест" if lang=="ru" else "Few seats"}</option>'
            f'<option value="confirmed">{"Гарантирован" if lang=="ru" else "Confirmed"}</option><option value="sold_out">{"Мест нет" if lang=="ru" else "Sold out"}</option></select>'
            f'<span class="filter-meta">{"100% гарантия от 1 гостя · Можно ехать одному · Предоплата 15% после подтверждения" if lang=="ru" else "100% guaranteed from 1 guest · Solo travelers welcome · 15% deposit once confirmed"}</span></div>'
            f'<h2 class="sr-only">{"Календарь групповых выездов 2027" if lang=="ru" else "2027 group departure calendar"}</h2>'
            f'<div class="dep-grid" id="dep-catalog">{cards}</div>'
            + self.render_terms_strip(lang) + '</div></section>'
            + self.render_cta(pref, lang)
        )
        bc = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Групповые туры 2027" if lang == "ru" else "Group Departures 2027", "item": f"{DOMAIN}/{rel}"},
            ]
        }
        self.render_page(
            rel, lang,
            "Групповые туры по Индии 2027 (100% гарантия от 1 чел.)" if lang == "ru" else "2027 Small-Group Departures in India (100% Guaranteed from 1 Guest)",
            "Групповые туры по Индии 2027 от 1 участника с гидом IITG: Раджастхан, Холи, Ардх-Кумбха, Гималаи, Ладакх, Пушкар и Дев Дипавали." if lang == "ru" else "2027 small-group India tours guaranteed from 1 guest: Rajasthan, Holi, Ardh Kumbh, Himachal, Ladakh, Pushkar & Dev Deepawali.",
            main, active_nav="departures", jsonld_list=[bc],
            extra_scripts=f'<script src="{pref}js/departures.js?v={self.deps_js_v}" defer></script>'
        )

        for d in self.departures:
            self.build_departure_detail(d, lang)

    def build_departure_detail(self, d: dict, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f'{home_rel}departures/{d["slug"]}/'
        pref = self.prefix(rel)
        title = d["title_ru"] if lang == "ru" else d["title_en"]
        dates = d["dates_ru"] if lang == "ru" else d["dates_en"]
        summary = d["summary_ru"] if lang == "ru" else d["summary_en"]
        region = d["region_ru"] if lang == "ru" else d["region_en"]
        inc = d["included_ru"] if lang == "ru" else d["included_en"]
        itin = d["itinerary_ru"] if lang == "ru" else d["itinerary_en"]
        flights = d["flights_note_ru"] if lang == "ru" else d["flights_note_en"]
        pace = d["pace_ru"] if lang == "ru" else d["pace_en"]
        lang_note = d["language_ru"] if lang == "ru" else d["language_en"]
        min_g = d["min_group_size"]
        inc_html = "".join(f"<li>{esc(x)}</li>" for x in inc)
        days_html = "".join(
            f'<details class="dday" open><summary><b>{esc(day[0])}</b><span>{esc(day[1])}</span></summary><div class="dbody"><p>{esc(day[2])}</p></div></details>'
            for day in itin
        )
        # Properly URL-encoded WhatsApp message (fixes broken & truncation!)
        wa_msg = (
            f'Здравствуйте, Викрамджит! Хочу забронировать место в группе {title} ({dates}, {d["departure_id"]}).'
            if lang == "ru"
            else f'Hello Vikramjeet, I want to reserve a seat on {title} ({dates}, {d["departure_id"]}).'
        )
        img_alt = (d.get("image_alt_ru") if lang == "ru" else d.get("image_alt_en")) or title
        seats_str = f'{d["seats_left"]} / {d["seats_total"]} ({"от 1 чел." if lang=="ru" else "1+ guaranteed"})'
        main = (
            f'<section class="jh"><img class="cover" src="{pref}{d["image"]}" alt="{esc(img_alt)}" fetchpriority="high">'
            '<div class="ov" style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,22,32,.45),rgba(13,22,32,.92))"></div>'
            f'<div class="hc"><div class="bc" style="color:#fff"><a href="{pref}{home_rel}departures/">{"Групповые туры" if lang=="ru" else "Group Departures"}</a> · {d["departure_id"]}</div>'
            f'<h1>{esc(title)}</h1><p>{esc(dates)} · {esc(region)}</p></div></section>'
            f'<div class="facts"><div class="wrap">'
            f'<div class="fact"><span>{"Даты" if lang=="ru" else "Dates"}</span><b>{esc(dates)}</b></div>'
            f'<div class="fact"><span>{"Цена (twin, 3★ B&B)" if lang=="ru" else "Price (twin, 3★ B&B)"}</span><b>{self.price_span(d["price_twin_usd"], lang)}</b></div>'
            f'<div class="fact"><span>{"Одномест. доплата" if lang=="ru" else "Single supplement"}</span><b>+{self.price_span(d["single_supplement_usd"], lang, no_dual=True)}</b></div>'
            f'<div class="fact"><span>{"Мест свободно" if lang=="ru" else "Seats open"}</span><b>{seats_str}</b></div>'
            f'<div class="fact"><span>{"Набор группы" if lang=="ru" else "Booking"}</span><b>{"От 1 чел. · Гарантия 100%" if lang=="ru" else "1+ guests · Guaranteed"}</b></div></div></div>'
            f'<div class="jb" data-tour-format="group_departure" data-departure-id="{d["departure_id"]}" data-tour-code="{d["tour_code"]}" data-price-usd="{d["price_twin_usd"]}"><div>'
            f'<h2>{"О выезде" if lang=="ru" else "Overview & Highlights"}</h2><p class="lead">{esc(summary)}</p>'
            + self.render_currency_bar(lang)
            + f'<div class="terms-strip" style="margin:14px 0 22px"><b>{"Личное сопровождение:" if lang=="ru" else "Personally Led Guarantee:"}</b> '
            f'{"Этот выезд от встречи до вылета лично ведёт Викрамджит Сингх — всеиндийский лицензированный гид (IITG)." if lang=="ru" else "Personally led from arrival to departure by Vikramjeet Singh, Pan-India Licensed Guide (IITG, Ministry of Tourism, Government of India)."}<br>'
            f'<b>{"Варианты отелей" if lang=="ru" else "Hotel Tier Options"} ({d["nights"]} {"ноч." if lang=="ru" else "nights"} · twin B&amp;B):</b> '
            f'3★ {self.price_span(d["price_twin_usd"], lang, no_dual=True)} · '
            f'4★ {self.price_span(d["price_4star_usd"], lang, no_dual=True)} · '
            f'5★ {self.price_span(d["price_5star_usd"], lang, no_dual=True)}.</div>'
            f'<h2>{"Что включено и не включено" if lang=="ru" else "Included & Excluded"}</h2><div class="ie">'
            f'<div><h3>{"Включено" if lang=="ru" else "Included"}</h3><ul class="ck">{inc_html}</ul></div>'
            f'<div><h3>{"Не включено" if lang=="ru" else "Not included"}</h3><ul class="xx">'
            f'<li>{"Международные и внутренние авиабилеты" if lang=="ru" else "International & domestic flights"}</li>'
            f'<li>{esc(self.site["visa_note"][lang])}</li>'
            f'<li>{"Медицинская страховка" if lang=="ru" else "Travel insurance"}</li>'
            f'<li>{"Обеды, ужины и личные расходы (чаевые — исключительно по желанию)" if lang=="ru" else "Lunches, dinners, personal expenses &amp; optional gratuities"}</li></ul></div></div>'
            f'<h2>{"Программа по дням" if lang=="ru" else "Day-by-Day Itinerary"}</h2>{days_html}'
            f'<h2>{"Размер группы, темп и перелёты" if lang=="ru" else "Group Size, Pace & Flights"}</h2>'
            f'<p><b>{"Группа и темп:" if lang=="ru" else "Group & pace:"}</b> {("1–12 гостей (100% гарантия от 1 чел.)" if not d.get("is_addon") else "1–10 гостей (100% гарантия от 1 чел.)") if lang=="ru" else ("1–12 guests (100% guaranteed from 1)" if not d.get("is_addon") else "1–10 guests (100% guaranteed from 1)")} · {esc(pace)} · {esc(lang_note)}. '
            f'<span style="color:var(--mut);font-size:.88rem">{"Примечание: для 1–3 гостей предоставляется индивидуальный седан с кондиционером / Innova Crysta вместо Tempo Traveller." if lang=="ru" else "Note: 1–3 guests travel in a private AC Sedan/Innova Crysta instead of a Tempo Traveller."}</span></p>'
            f'<p style="margin-top:8px"><b>{"Авиабилеты и логистика:" if lang=="ru" else "Flights guidance:"}</b> {esc(flights)}</p>'
            f'<h2>{"Виза, оплата и условия отмены" if lang=="ru" else "Visa, Deposit & Cancellation Terms"}</h2><ul class="good">'
            f'<li><b>{"Депозит:" if lang=="ru" else "Deposit:"}</b> 15% ({self.price_span(d["deposit_usd"], lang, no_dual=True)} / {"чел." if lang=="ru" else "pp"})</li>'
            f'<li><b>{"Условия бронирования:" if lang=="ru" else "Booking & payment:"}</b> {"100% гарантированный выезд (состоится даже при 1 участнике) · Можно ехать одному · Без оплаты картой на сайте · Сначала письменное подтверждение, затем предоплата 15% · Авиабилеты не включены. Лично ведёт Викрамджит Сингх (лицензия IITG)." if lang=="ru" else "100% guaranteed departures (runs even for 1 guest) · Solo travelers welcome · No online card checkout · Written confirmation first, then 15% deposit · Flights excluded. Personally led by Vikramjeet Singh (Pan-India IITG-licensed guide)."}</li>'
            f'<li><b>{"Авиабилеты:" if lang=="ru" else "Flights:"}</b> {"Международные и внутренние авиабилеты не включены. Покупайте билеты только после письменного подтверждения брони." if lang=="ru" else "International and domestic flight tickets are never included. Please book flights only after receiving written confirmation."}</li>'
            f'<li><b>{"Билеты:" if lang=="ru" else "Ticket clause:"}</b> {"Билеты в памятники включены по ценам на дату бронирования; при изменении госпошлин доплачивается разница по чеку." if lang=="ru" else "Monument fees are valid at booking date and adjusted at cost if official rates change prior to travel."}</li></ul>'
            f'<h2>{"Ведущий группы" if lang=="ru" else "Your Guide & Host"}</h2>'
            f'<p>{"Викрамджит Сингх — всеиндийский лицензированный гид IITG (опыт 20+ лет, русский и английский)." if lang=="ru" else "Vikramjeet Singh — Pan-India IITG licensed guide (20+ years, fluent English & Russian)."} <a href="{pref}{home_rel}about/" style="text-decoration:underline">{"О гиде →" if lang=="ru" else "About Vikramjeet →"}</a></p>'
            + (
                f'<div class="dep-callout" style="margin-top:24px"><div><strong>{"Нужен индивидуальный маршрут на ваши даты?" if lang=="ru" else "Want a private itinerary on your own dates?"}</strong>'
                f'<span>{"Запросите персональный расчёт — Викрамджит составит программу и стоимость в течение 24 часов." if lang=="ru" else "Request a custom quote — Vikramjeet will send a tailored plan and quotation within 24 hours."}</span></div>'
                f'<a class="btn sm" href="{pref}{home_rel}plan/">{"Запросить персональный расчёт" if lang=="ru" else "Request a custom quote"}</a></div>'
                if not d.get("linked_private_slugs") else ""
            )
            + '</div>'
            f'<aside><div class="panel"><h3>{"Забронировать место" if lang=="ru" else "Reserve a seat"}</h3>'
            f'<p>{esc(dates)}<br><b>{self.price_span(d["price_twin_usd"], lang)} / {"чел." if lang=="ru" else "pp"}</b> (3★ B&amp;B)<br>'
            f'{"Депозит 15%:" if lang=="ru" else "15% deposit:"} {self.price_span(d["deposit_usd"], lang, no_dual=True)}</p>'
            f'<p style="font-size:.8rem;color:rgba(255,255,255,.84);margin-top:-6px">{"Можно ехать одному — бронь от 1 места (одноместный номер +$" + str(d["single_supplement_usd"]) + ")." if lang=="ru" else "Solo travelers welcome — book 1 seat (private room +$" + str(d["single_supplement_usd"]) + ")."}</p>'
            f'<a class="btn full" href="{pref}{home_rel}plan/?format=group&amp;trip={d["departure_id"]}" data-cta="reserve" data-loc="sidebar">{"Забронировать место" if lang=="ru" else "Reserve a seat"}</a>'
            f'<a class="btn ghost full" href="{wa_link(self.site["phone_wa"], wa_msg)}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="btn ghost full" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
            f'<a class="badge" href="{pref}{home_rel}about/#licence">{"Всеиндийская лицензия IITG" if lang=="ru" else "Pan-India IITG Licensed Guide"}</a></div></aside></div>'
            + self.render_cta(pref, lang)
        )
        schema = {
            "@context": "https://schema.org", "@type": "TouristTrip",
            "name": title, "description": summary, "url": f"{DOMAIN}/{rel}",
            "departureTime": d["start_date"], "arrivalTime": d["end_date"],
            "touristType": "Мини-группа (1–12 гостей, 100% гарантия от 1)" if lang == "ru" else "Small Group (1–12 guests, 100% guaranteed from 1)",
            "provider": {
                "@type": "Person",
                "name": self.site["guide_ru"] if lang == "ru" else self.site["guide_en"],
                "jobTitle": "Всеиндийский лицензированный гид IITG" if lang == "ru" else "Pan-India IITG Licensed Tourist Guide",
            },
            "offers": {"@type": "Offer", "price": str(d["price_twin_usd"]), "priceCurrency": "USD", "availability": "https://schema.org/InStock", "validThrough": d["start_date"], "url": f"{DOMAIN}/{rel}"}
        }
        bc = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Групповые туры" if lang == "ru" else "Group Departures", "item": f"{DOMAIN}/{home_rel}departures/"},
                {"@type": "ListItem", "position": 3, "name": title, "item": f"{DOMAIN}/{rel}"},
            ]
        }
        extra = f'<script>window.dataLayer=window.dataLayer||[];window.dataLayer.push({json.dumps({"event":"view_departure","tour_format":"group_departure","departure_id":d["departure_id"],"tour_code":d["tour_code"],"departure_date":d["start_date"],"price_usd":d["price_twin_usd"],"seats_left":d["seats_left"],"status":d["status"],"site_lang":lang})});</script>'
        dep_meta_desc = (d.get("meta_description_ru") if lang == "ru" else d.get("meta_description_en")) or summary
        dep_title_tag = f"{title} ({dates})" if len(f"{title} ({dates})") <= 62 else (title if "2027" in title or len(title) > 58 else f"{title} 2027")
        self.render_page(rel, lang, dep_title_tag, dep_meta_desc, main, active_nav="departures", jsonld_list=[schema, bc], extra_scripts=extra, og_image=d["image"], preload_image=d["image"])

    def build_destinations_and_monuments(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f"{home_rel}destinations/"
        pref = self.prefix(rel)
        tiles = "".join(
            f'<a class="tile" href="{pref}{home_rel}destinations/{d["slug"]}/">'
            f'<img class="cover" src="{pref}{d["image"]}" alt="{esc(d["alt"][lang])}" loading="lazy" decoding="async">'
            f'<div class="ov"></div><div class="ci"><h3>{esc(d["title"][lang])}</h3><p>{esc(d["description"][lang])}</p></div></a>'
            for d in self.destinations
        )
        main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if lang=="ru" else "Home"}</a> · {"Направления" if lang=="ru" else "Destinations"}</div>'
            f'<h1>{"Направления" if lang=="ru" else "Destinations"}</h1><p>{"Куда приведёт вас Индия?" if lang=="ru" else "Where will India take you?"}</p></div></section>'
            f'<section class="sec"><div class="wrap"><h2 class="sr-only">{"Все направления в Индии" if lang=="ru" else "All destinations in India"}</h2><div class="grid">{tiles}</div></div></section>'
            + self.render_cta(pref, lang)
        )
        bc = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Направления" if lang == "ru" else "Destinations", "item": f"{DOMAIN}/{rel}"},
            ]
        }
        self.render_page(
            rel, lang,
            "Направления в Индии" if lang == "ru" else "Destinations in India",
            "Путеводители по направлениям Индии: Дели, Агра, Джайпур, Каджурахо, Варанаси, Раджастан, Гималаи и Махараштра." if lang == "ru" else "Destination guides for private tours across India: Delhi, Agra, Jaipur, Khajuraho, Varanasi, Rajasthan, the Himalaya and Maharashtra.",
            main, active_nav="destinations", jsonld_list=[bc]
        )

        mon_by_key = {(m["region"], m["slug"]): m for m in self.monuments}
        for d in self.destinations:
            drel = f'{home_rel}destinations/{d["slug"]}/'
            dpref = self.prefix(drel)
            mc = "".join(
                f'<a class="mon" href="{dpref}{home_rel}destinations/{d["slug"]}/{ms}/">'
                f'<img class="cover" src="{dpref}{mon_by_key[(d["slug"], ms)]["hero_image"]}" alt="{esc(mon_by_key[(d["slug"], ms)]["card_alt"][lang])}" loading="lazy" decoding="async">'
                f'<span>{esc(mon_by_key[(d["slug"], ms)]["card_label"][lang])}</span></a>'
                for ms in d["monument_slugs"] if (d["slug"], ms) in mon_by_key
            )
            d_tours = [j for j in self.journeys if d["slug"] in j["destinations"]]
            t_cards = "".join(self.render_tour_card(j, dpref, lang) for j in d_tours)
            dmain = (
                f'<section class="pg"><div class="wrap"><div class="bc"><a href="{dpref}{home_rel}">{"Главная" if lang=="ru" else "Home"}</a> · '
                f'<a href="{dpref}{home_rel}destinations/">{"Направления" if lang=="ru" else "Destinations"}</a> · {esc(d["title"][lang])}</div>'
                f'<h1>{esc(d["title"][lang])}</h1><p>{esc(d["description"][lang])}</p></div></section>'
                f'<section class="sec"><div class="wrap"><div class="sh"><h2>{"Достопримечательности и памятники" if lang=="ru" else "Sights and monuments"}</h2></div><div class="mgrid">{mc}</div></div></section>'
                f'<section class="sec alt"><div class="wrap"><div class="sh"><h2>{"Путешествия, которые посещают это направление" if lang=="ru" else "Journeys that visit " + d["title"]["en"]}</h2></div>{self.render_currency_bar(lang)}<div class="grid">{t_cards}</div></div></section>'
                + self.render_cta(dpref, lang)
            )
            dbc = {
                "@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                    {"@type": "ListItem", "position": 2, "name": "Направления" if lang == "ru" else "Destinations", "item": f"{DOMAIN}/{home_rel}destinations/"},
                    {"@type": "ListItem", "position": 3, "name": d["title"][lang], "item": f"{DOMAIN}/{drel}"},
                ]
            }
            self.render_page(drel, lang, d["meta_title"][lang], d["description"][lang], dmain, active_nav="destinations", jsonld_list=[dbc], og_image=d["image"])

        for m in self.monuments:
            mrel = f'{home_rel}destinations/{m["region"]}/{m["slug"]}/'
            mpref = self.prefix(mrel)
            parent = self.d_by_slug.get(m["region"], {"title": {"en": m["region"], "ru": m["region"]}})
            facts_html = "".join(f'<div class="fact"><span>{esc(f["label"])}</span><b>{esc(f["value"])}</b></div>' for f in m["facts"][lang])
            ov_html = "".join(f'<p class="lead">{esc(p)}</p>' for p in m["overview"][lang])
            look_html = (f'<h2>{"На что обратить внимание" if lang=="ru" else "What to look for"}</h2><ul class="chips">' + "".join(f"<li>{esc(x)}</li>" for x in m["look_for"][lang]) + "</ul>") if m["look_for"][lang] else ""
            tips_html = (f'<h2>{"Советы по посещению" if lang=="ru" else "Visiting tips"}</h2><ul class="good">' + "".join(f"<li>{esc(x)}</li>" for x in m["tips"][lang]) + "</ul>") if m["tips"][lang] else ""
            why_html = (f'<h2>{"Почему стоит идти с частным гидом" if lang=="ru" else "Why visit with a private guide"}</h2><p class="lead">{esc(m["why_guide"][lang])}</p>') if m["why_guide"][lang] else ""
            # Only emit gallery photos that actually exist on disk! (Fixes 462 broken image requests!)
            real_gal = [g for g in m.get("gallery", []) if self.img_exists(g)]
            gal_html = ""
            if real_gal:
                gc = "".join(f'<div class="mon"><img class="cover" src="{mpref}{g}" alt="{esc(m["title"][lang])}" loading="lazy" decoding="async"></div>' for g in real_gal)
                gal_html = f'<h2>{"Ещё фотографии" if lang=="ru" else "More photographs"}</h2><div class="mgrid lb">{gc}</div>'
            seen_nb = set()
            nb_chips = []
            for nb in m["nearby"][lang]:
                key = (nb["region"], nb["slug"])
                if key in seen_nb:
                    continue
                seen_nb.add(key)
                nb_chips.append(f'<a class="chip" href="{mpref}{home_rel}destinations/{nb["region"]}/{nb["slug"]}/">{esc(nb["label"])}</a>')
            nb_html = (f'<h2>{"Рядом" if lang=="ru" else "Nearby"}</h2><p>{" ".join(nb_chips)}</p>') if nb_chips else ""

            m_tours = [j for j in self.journeys if any(jm["slug"] == m["slug"] and jm["region"] == m["region"] for jm in j["monuments"])]
            t_sec = ""
            if m_tours:
                tc = "".join(self.render_tour_card(j, mpref, lang) for j in m_tours)
                t_sec = f'<section class="sec alt"><div class="wrap"><div class="sh"><h2>{"Путешествия, включающие это место" if lang=="ru" else "Journeys that include " + m["title"]["en"]}</h2></div>{self.render_currency_bar(lang)}<div class="grid">{tc}</div></div></section>'

            m_deps = self.departures_for_monument(m)
            dep_sec = ""
            if m_deps:
                dep_items = []
                for d in m_deps:
                    dt = d["dates_ru"] if lang == "ru" else d["dates_en"]
                    tt = d["title_ru"] if lang == "ru" else d["title_en"]
                    pp_lbl = "/ чел." if lang == "ru" else "/ pp"
                    btn_lbl = "Смотреть выезд →" if lang == "ru" else "View departure →"
                    terms_lbl = (
                        "Гарантированный выезд · От 1 человека · Авиабилеты не включены"
                        if lang == "ru"
                        else "Guaranteed departure · 1+ guests · Flights excluded"
                    )
                    dep_items.append(
                        f'<div class="dep-callout" data-tour-format="group_departure" data-departure-id="{d["departure_id"]}" data-price-usd="{d["price_twin_usd"]}">'
                        f'<div><strong>{esc(tt)} · {esc(dt)}</strong>'
                        f'<span>{self.price_span(d["price_twin_usd"], lang)} {pp_lbl} (3★ B&amp;B)</span>'
                        f'<span class="dep-callout-terms">{terms_lbl}</span></div>'
                        f'<a class="btn sm" href="{mpref}{home_rel}departures/{d["slug"]}/">{btn_lbl}</a></div>'
                    )
                dep_hd = "Групповые выезды 2027 с посещением этого места" if lang == "ru" else "2027 Group Departures Visiting This Site"
                dep_sec = f'<div class="mon-deps"><h2>{dep_hd}</h2>{"".join(dep_items)}</div>'

            wa_msg = (
                f'Здравствуйте, Викрамджит! Я хочу посетить «{m["title"]["ru"]}» с частным гидом.'
                if lang == "ru"
                else f'Hello Vikramjeet, I would like to visit {m["title"]["en"]} with a private guide.'
            )
            mmain = (
                f'<section class="jh"><img class="cover" src="{mpref}{m["hero_image"]}" alt="{esc(m["title"][lang])}" fetchpriority="high">'
                '<div class="ov" style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,22,32,.45),rgba(13,22,32,.9))"></div>'
                f'<div class="hc"><div class="bc" style="color:#fff"><a href="{mpref}{home_rel}destinations/">{"Направления" if lang=="ru" else "Destinations"}</a> · '
                f'<a href="{mpref}{home_rel}destinations/{m["region"]}/">{esc(parent["title"][lang])}</a></div>'
                f'<h1>{esc(m["title"][lang])}</h1><p>{esc(m["subtitle"][lang])}</p></div></section>'
                f'<div class="facts"><div class="wrap">{facts_html}</div></div>'
                f'<div class="jb"><div><h2>{"Обзор" if lang=="ru" else "Overview"}</h2>{ov_html}{look_html}{tips_html}{why_html}{gal_html}{dep_sec}{nb_html}</div>'
                f'<aside><div class="panel"><h3>{"Посетите это место со мной" if lang=="ru" else "Visit " + m["title"]["en"] + " with me"}</h3>'
                f'<p>{"Сообщите даты — и я построю частный маршрут вокруг него." if lang=="ru" else "Tell me your dates and I will build a private itinerary around it."}</p>'
                f'<a class="btn full" href="{mpref}{home_rel}plan/">{"Запросить программу" if lang=="ru" else "Request an itinerary"}</a>'
                f'<a class="btn ghost full" href="{wa_link(self.site["phone_wa"], wa_msg)}" target="_blank" rel="noopener">WhatsApp</a>'
                f'<a class="badge" href="{mpref}{home_rel}about/#licence">{"Частный гид с всеиндийской лицензией IITG" if lang=="ru" else "Pan-India IITG licensed guide"}</a></div></aside></div>'
                + t_sec + self.render_cta(mpref, lang)
            )
            attr_schema = {
                "@context": "https://schema.org", "@type": "TouristAttraction",
                "name": m["title"][lang], "description": m["schema_description"][lang],
                "touristType": "Cultural tourism",
                "address": m["address"][lang] or {"@type": "PostalAddress", "addressCountry": "IN"}
            }
            mbc = {
                "@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Главная" if lang == "ru" else "Home", "item": f"{DOMAIN}/{home_rel}"},
                    {"@type": "ListItem", "position": 2, "name": "Направления" if lang == "ru" else "Destinations", "item": f"{DOMAIN}/{home_rel}destinations/"},
                    {"@type": "ListItem", "position": 3, "name": parent["title"][lang], "item": f"{DOMAIN}/{home_rel}destinations/{m['region']}/"},
                    {"@type": "ListItem", "position": 4, "name": m["title"][lang], "item": f"{DOMAIN}/{mrel}"},
                ]
            }
            self.render_page(mrel, lang, m["meta_title"][lang], m["meta_description"][lang], mmain, active_nav="destinations", jsonld_list=[attr_schema, mbc], og_image=m["hero_image"])

    def build_plan(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        rel = f"{home_rel}plan/"
        pref = self.prefix(rel)
        dep_opts = "".join(
            f'<option value="{d["departure_id"]}" data-label="{esc((d["dates_ru"] + " — " + d["title_ru"]) if lang=="ru" else (d["dates_en"] + " — " + d["title_en"]))}">'
            f'{esc((d["dates_ru"] + " — " + d["title_ru"]) if lang=="ru" else (d["dates_en"] + " — " + d["title_en"]))} (${d["price_twin_usd"]}/{"чел." if lang=="ru" else "pp"})</option>'
            for d in self.departures if d["status"] != "completed"
        )
        tour_opts = "".join(
            f'<option value="{esc(j["title"][lang])}" data-s="{j["slug"]}">{esc(j["card_title"][lang])}</option>'
            for j in self.journeys
        )
        ru = lang == "ru"
        main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"Планирование" if ru else "Plan"}</div>'
            f'<h1>{"Спланируйте путешествие" if ru else "Plan your journey"}</h1>'
            f'<p>{"Расскажите о ваших датах и интересах — я лично подготовлю индивидуальную программу или подтвержу место в мини-группе 2027 года в течение 24 часов." if ru else "Share a few details and I will personally prepare a tailored itinerary or confirm seats on a 2027 small-group departure within 24 hours."}</p></div></section>'
            '<section class="sec"><div class="wrap planwrap">'
            f'<h2 class="sr-only">{"Форма заявки на путешествие" if ru else "Journey enquiry form"}</h2>'
            f'<form class="form" action="https://api.web3forms.com/submit" method="POST" id="pf">'
            f'<input type="hidden" name="access_key" value="{self.site["web3forms_key"]}">'
            '<input type="hidden" name="from_name" value="India Private Guide Website">'
            f'<input type="hidden" name="subject" id="pf_subject" value="{"Новый запрос на частный тур (RU) — India Private Guide" if ru else "New Private Tour Enquiry (EN) — India Private Guide"}">'
            f'<input type="hidden" name="redirect" value="{DOMAIN}/{home_rel}thanks/">'
            '<input type="checkbox" name="botcheck" style="display:none" tabindex="-1" autocomplete="off" aria-hidden="true">'
            '<div style="position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden" aria-hidden="true"><label>Leave empty<input type="text" name="website" id="hp_web" tabindex="-1" autocomplete="off"></label></div>'
            f'<div class="fmt-toggle" role="radiogroup" aria-label="{"Формат поездки" if ru else "Booking format"}">'
            f'<label id="lbl_private"><input type="radio" name="booking_format" id="fmt_private" value="private" checked> {"Частный маршрут" if ru else "Private custom journey"}</label>'
            f'<label id="lbl_group"><input type="radio" name="booking_format" id="fmt_group" value="group_departure"> {"Групповой выезд 2027" if ru else "Join a 2027 small group"}</label></div>'
            f'<label id="dep_wrap" style="display:none">{"Выберите дату выезда 2027" if ru else "Select 2027 group departure"}<select name="departure_id" id="dep_select" disabled><option value="">{"Выберите дату выезда" if ru else "Select a departure date"}</option>{dep_opts}</select></label>'
            f'<label id="tour_wrap">{"Интересующее путешествие" if ru else "Journey of interest"}<select name="tour" id="tour"><option value="">{"Пока не решил(а) — помогите составить маршрут" if ru else "Not decided yet — help me design a route"}</option>{tour_opts}</select></label>'
            f'<div class="frow"><label>{"Ваше имя" if ru else "Your name"}<input name="name" autocomplete="name" placeholder="{"Как к вам обращаться" if ru else "Full name"}" required></label>'
            f'<label>{"Страна" if ru else "Country"}<input name="country" autocomplete="country-name" placeholder="{"Например: Россия, Казахстан" if ru else "e.g., United Kingdom, USA"}" required></label></div>'
            f'<div class="frow"><label>{"Количество путешественников" if ru else "Number of travellers"}<select name="travellers"><option>1</option><option selected>2</option><option>3–4</option><option>5–8</option><option>9+</option></select></label>'
            f'<label>{"Даты или месяц поездки" if ru else "Travel dates or month"}<input name="dates" placeholder="{"Например: ноябрь 2027 или 10–18 фев" if ru else "e.g., Nov 2027 or 10–18 Feb"}"></label></div>'
            f'<div class="frow"><label id="hotel_wrap">{"Уровень отелей и комфорта" if ru else "Hotel & comfort style"}<select name="hotel_tier" id="hotel_tier">'
            f'<option value="{"Бутик и исторические отели 4*" if ru else "4-Star Boutique & Heritage"}" selected>{"Бутик и исторические отели 4*" if ru else "4-Star Boutique & Heritage"}</option>'
            f'<option value="{"Отели 3* с завтраком" if ru else "3-Star Comfort B&B"}">{"Отели 3* с завтраком" if ru else "3-Star Comfort B&B"}</option>'
            f'<option value="{"Люкс 5*" if ru else "5-Star Luxury"}">{"Люкс 5*" if ru else "5-Star Luxury"}</option>'
            f'<option value="{"Дворцы-отели" if ru else "Heritage Palaces & Iconic Stays"}">{"Дворцы-отели" if ru else "Heritage Palaces & Iconic Stays"}</option>'
            f'<option value="{"Только гид и авто" if ru else "Private Guide & Car Only"}">{"Только гид и авто" if ru else "Private Guide & Car Only"}</option></select></label>'
            f'<label>{"Язык экскурсий" if ru else "Preferred guiding language"}<select name="language">'
            + (f'<option value="Русский" selected>Русский</option><option value="Английский">Английский (English)</option>' if ru else '<option value="English" selected>English</option><option value="Russian">Russian (Русский)</option>')
            + f'</select></label></div>'
            f'<label>{"WhatsApp, Telegram или e-mail" if ru else "WhatsApp, Telegram or email"}<input name="contact" minlength="5" placeholder="{"Например: @username, телефон или email" if ru else "e.g., +44 7... or your@email.com"}" required></label>'
            f'<label>{"Пожелания и интересы" if ru else "Special interests & notes"}<textarea name="message" rows="4" placeholder="{"Темп поездки, любимые места, город прилёта…" if ru else "Pace, must-see places, photography, food preferences, or arrival city…"}"></textarea></label>'
            f'<button class="btn full" type="submit" id="subbtn">{"Запросить программу" if ru else "Request tailored itinerary"}</button>'
            '<p class="note" id="fstat" role="status" aria-live="polite" style="display:none"></p>'
            f'<div class="divider">{"Или напишите мне напрямую" if ru else "Or message me directly"}</div>'
            f'<div class="direct"><button class="btn wa" type="button" id="wab">WhatsApp</button>'
            f'<a class="btn tg" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
            f'<a class="btn ol" id="em" href="mailto:{self.site["email"]}">{"E-mail" if ru else "Email"}</a></div>'
            f'<p class="note">{"Личный ответ в течение 24 часов. Ваши данные не передаются третьим лицам." if ru else "Personal reply within 24 hours. Your details are never shared with third parties."} '
            f'<a href="{pref}{home_rel}privacy/" style="text-decoration:underline">{"Политика конфиденциальности" if ru else "Privacy Policy"}</a></p></form>'
            f'<aside><div class="panel"><span class="eb" style="color:var(--gold)">{"Напрямую с вашим гидом" if ru else "Direct with your guide"}</span>'
            f'<h3 style="margin-top:8px">{"Что будет дальше" if ru else "What happens next"}</h3>'
            f'<p>{"Каждый запрос попадает лично Викрамджиту Сингху в Нью-Дели — никаких колл-центров." if ru else "Every enquiry goes straight to Vikramjeet Singh in New Delhi—never a call centre."}</p>'
            '<ul class="pcheck">'
            f'<li>{"Личный ответ и план по дням в течение 24 часов" if ru else "Personal reply and custom day-by-day draft within 24 hours"}</li>'
            f'<li>{"Прозрачный расчёт стоимости" if ru else "Transparent quotation tailored to your dates and group size"}</li>'
            f'<li>{"Всеиндийский лицензированный гид IITG (20+ лет)" if ru else "Pan-India IITG licensed guide with 20+ years of experience"}</li>'
            f'<li>{"Без навязанного шопинга" if ru else "Private AC car, vetted chauffeur and zero forced shopping stops"}</li></ul>'
            f'<div class="panel-reassure"><b>{"Оплата и бронь:" if ru else "Booking & payment:"}</b> '
            f'{"100% гарантированный выезд (состоится даже при 1 участнике) · Можно ехать одному · Без оплаты картой на сайте · Сначала письменное подтверждение, затем предоплата 15% · Авиабилеты не включены." if ru else "100% guaranteed departures (runs even for 1 guest) · Solo travelers welcome · No online card checkout · Written confirmation first, then 15% deposit · Flights excluded."}</div>'
            f'<div class="pdirect"><a href="https://wa.me/{self.site["phone_wa"]}" target="_blank" rel="noopener">WhatsApp: {self.site["phone_display"]}</a>'
            f'<a href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram: {self.site["tg_handle"]}</a>'
            f'<a href="mailto:{self.site["email"]}">Email: {self.site["email"]}</a>'
            f'<a href="{self.site["tripadvisor_url"]}" target="_blank" rel="noopener">TripAdvisor</a></div>'
            f'<a class="badge" href="{pref}{home_rel}about/#licence">{"Гид с всеиндийской лицензией IITG" if ru else "Pan-India IITG Licensed Guide"}</a></div></aside></div></section>'
        )
        # Fixed form script: handles group vs private cleanly for form submit, WhatsApp, Email, and analytics!
        plan_js = f"""<script>(function(){{
var pf=document.getElementById('pf'),sl=document.getElementById('tour'),ds=document.getElementById('dep_select'),
btn=document.getElementById('subbtn'),st=document.getElementById('fstat'),
rp=document.getElementById('fmt_private'),rg=document.getElementById('fmt_group'),
dw=document.getElementById('dep_wrap'),tw=document.getElementById('tour_wrap'),hw=document.getElementById('hotel_wrap'),
ht=document.getElementById('hotel_tier'),subj=document.getElementById('pf_subject'),
lp=document.getElementById('lbl_private'),lg=document.getElementById('lbl_group');
var RU={'true' if ru else 'false'};
function sync(){{
  var g=rg&&rg.checked;
  if(dw)dw.style.display=g?'':'none';
  if(ds)ds.disabled=!g;
  if(tw)tw.style.display=g?'none':'';
  if(sl)sl.disabled=g;
  if(hw)hw.style.display=g?'none':'';
  if(ht)ht.disabled=g;
  if(lp)lp.classList.toggle('active',!g);
  if(lg)lg.classList.toggle('active',g);
  if(subj)subj.value=g?(RU?'Запрос места в группе 2027 (RU) — India Private Guide':'New 2027 Group Departure Enquiry (EN) — India Private Guide'):(RU?'Новый запрос на частный тур (RU) — India Private Guide':'New Private Tour Enquiry (EN) — India Private Guide');
}}
if(rp)rp.addEventListener('change',sync);
if(rg)rg.addEventListener('change',sync);
var qp=new URLSearchParams(location.search);
var qt=qp.get('tour'),qtrip=qp.get('trip'),qfmt=qp.get('format');
if(qfmt==='group'||qtrip){{if(rg)rg.checked=true;}}
sync();
if(qt&&sl)[].forEach.call(sl.options,function(o){{if(o.dataset.s===qt)sl.value=o.value;}});
if(qtrip&&ds)ds.value=qtrip;
function buildMsg(){{
  var f=new FormData(pf),lines=[];
  var isGrp=rg&&rg.checked;
  function add(k,v){{v=(v||'').trim();if(v)lines.push(k+': '+v);}}
  add(RU?'Формат':'Format',isGrp?(RU?'Групповой выезд 2027':'2027 Small-Group Departure'):(RU?'Частный маршрут':'Private Custom Journey'));
  if(isGrp&&ds&&ds.value){{add(RU?'Выезд':'Departure',ds.options[ds.selectedIndex].text);}}
  else{{add(RU?'Тур':'Tour',f.get('tour'));add(RU?'Отели':'Hotel style',f.get('hotel_tier'));}}
  add(RU?'Имя':'Name',f.get('name'));
  add(RU?'Страна':'Country',f.get('country'));
  add(RU?'Путешественников':'Travellers',f.get('travellers'));
  add(RU?'Даты':'Dates',f.get('dates'));
  add(RU?'Язык':'Language',f.get('language'));
  add(RU?'Контакт':'Contact',f.get('contact'));
  add(RU?'Пожелания':'Notes',f.get('message'));
  return lines.length?lines.join('\\n'):(RU?'Здравствуйте, Викрамджит! Хочу спланировать путешествие по Индии.':'Hello Vikramjeet, I would like to plan a journey in India.');
}}
document.getElementById('em').onclick=function(){{this.href='mailto:{self.site["email"]}?subject='+encodeURIComponent(subj.value)+'&body='+encodeURIComponent(buildMsg());}};
document.getElementById('wab').onclick=function(){{window.open('https://wa.me/{self.site["phone_wa"]}?text='+encodeURIComponent(buildMsg()),'_blank');}};
pf.addEventListener('submit',function(e){{
  e.preventDefault();
  var hp=document.getElementById('hp_web');
  if((pf.botcheck&&pf.botcheck.checked)||(hp&&hp.value.trim()!=='')){{location.href='{pref}{home_rel}thanks/';return;}}
  var fd=new FormData(pf);fd.delete('website');fd.delete('redirect');
  var ct=(fd.get('contact')||'').trim();
  if(/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(ct))fd.append('email',ct);
  var fmt=(rg&&rg.checked)?'group_departure':'private';
  var depId=(ds&&!ds.disabled)?ds.value:'';
  btn.disabled=true;btn.textContent=RU?'Отправка…':'Sending…';st.style.display='none';
  fetch('https://api.web3forms.com/submit',{{method:'POST',headers:{{'Accept':'application/json'}},body:fd}})
    .then(function(r){{return r.json().then(function(d){{return {{ok:r.ok,data:d}};}});}})
    .then(function(res){{
      if(res.ok&&res.data&&res.data.success){{
        window.dataLayer=window.dataLayer||[];
        window.dataLayer.push({{event:'form_submit_plan',tour_format:fmt,departure_id:depId,site_lang:'{lang}',page_path:location.pathname}});
        location.href='{pref}{home_rel}thanks/';
      }}else{{throw new Error((res.data&&res.data.message)||'Failed');}}
    }})
    .catch(function(){{
      btn.disabled=false;btn.textContent=RU?'Запросить программу':'Request tailored itinerary';
      st.style.display='block';st.style.color='#8a1f11';
      st.textContent=RU?'Не удалось отправить форму сейчас. Попробуйте ещё раз или напишите в WhatsApp / Telegram / на e-mail ниже.':'Could not send the form right now. Please try again or use WhatsApp / Telegram / email below.';
    }});
}});
}})();</script>"""
        bc = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if ru else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Планирование" if ru else "Plan", "item": f"{DOMAIN}/{rel}"},
            ]
        }
        self.render_page(
            rel, lang,
            "Спланируйте частное путешествие" if ru else "Plan Your Private Journey",
            "Запросите частную программу и расчёт стоимости путешествия по Индии. Ответ в течение 24 часов." if ru else "Request a private itinerary and quotation for your India journey. Reply within 24 hours.",
            main, active_nav="plan", jsonld_list=[bc], extra_scripts=plan_js
        )

    def fmt_blog_date(self, iso_date: str, lang: str) -> str:
        parts = str(iso_date).split("-")
        if len(parts) != 3:
            return iso_date
        year, month_s, day_s = parts
        try:
            m_idx = int(month_s) - 1
            day = int(day_s)
        except ValueError:
            return iso_date
        months_en = ["January", "February", "March", "April", "May", "June",
                     "July", "August", "September", "October", "November", "December"]
        months_ru = ["января", "февраля", "марта", "апреля", "мая", "июня",
                     "июля", "августа", "сентября", "октября", "ноября", "декабря"]
        if not (0 <= m_idx < 12):
            return iso_date
        return f"{day} {months_ru[m_idx]} {year}" if lang == "ru" else f"{day} {months_en[m_idx]} {year}"

    def reading_time_minutes(self, post_lang: dict, lang: str) -> int:
        chunks = [post_lang.get("title", ""), post_lang.get("excerpt", "")]
        for sec in post_lang.get("sections", []):
            chunks.append(sec.get("heading", ""))
            chunks.extend(sec.get("paragraphs", []))
            chunks.extend(sec.get("bullets", []))
        words = len(re.findall(r"\w+", " ".join(chunks)))
        wpm = 180 if lang == "ru" else 200
        return max(1, math.ceil(words / wpm))

    def render_blog_card(self, post: dict, pref: str, lang: str) -> str:
        home_rel = "ru/" if lang == "ru" else ""
        href = f'{pref}{home_rel}blog/{post["slug"]}/'
        lp = post[lang]
        cat = post["category_ru"] if lang == "ru" else post["category_en"]
        dt = self.fmt_blog_date(post["date_published"], lang)
        mins = self.reading_time_minutes(lp, lang)
        min_lbl = f"{mins} мин чтения" if lang == "ru" else f"{mins} min read"
        more_lbl = "Читать →" if lang == "ru" else "Read guide →"
        return (
            f'<a class="card" href="{href}">'
            f'<div class="th"><img class="cover" src="{pref}{post["hero_image"]}" alt="{esc(lp["alt"])}" loading="lazy" decoding="async">'
            f'<span class="tag">{esc(cat)}</span></div>'
            f'<div class="bd"><div class="rt">{esc(dt)} · {esc(min_lbl)}</div>'
            f'<h3>{esc(lp["title"])}</h3><p>{esc(lp["excerpt"])}</p>'
            f'<div class="cfoot"><span class="cprice"><small>{esc(self.site["guide_ru"] if lang == "ru" else self.site["guide_en"])}</small></span><span class="more">{more_lbl}</span></div></div></a>'
        )

    def build_blog(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        ru = lang == "ru"
        rel = f"{home_rel}blog/"
        pref = self.prefix(rel)
        ordered = sorted(self.blog_posts, key=lambda p: (p["date_published"], p["slug"]), reverse=True)
        cards = "".join(self.render_blog_card(p, pref, lang) for p in ordered)
        main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"Блог" if ru else "Blog"}</div>'
            f'<h1>{"Блог и советы о поездке в Индию" if ru else "India Travel Notes & Guides"}</h1>'
            f'<p>{"Практические гиды по фестивалям, безопасности, маршрутам и подготовке к путешествию — от всеиндийского гида IITG Викрамджита Сингха." if ru else "Practical festival guides, safety advice, seasonal planning, and cultural insights from Pan-India IITG-licensed guide Vikramjeet Singh."}</p></div></section>'
            f'<section class="sec"><div class="wrap"><h2 class="sr-only">{"Все статьи блога" if ru else "All blog guides"}</h2><div class="grid">{cards}</div></div></section>'
            + self.render_cta(pref, lang)
        )
        blog_schema = {
            "@context": "https://schema.org",
            "@type": "Blog",
            "name": "Блог India Private Guide" if ru else "India Private Guide Blog",
            "description": (
                "Практические гиды по фестивалям и путешествиям по Индии от гида IITG."
                if ru else "Practical festival, safety, and route planning guides for India from an IITG-licensed guide."
            ),
            "url": f"{DOMAIN}/{rel}",
            "inLanguage": lang,
            "author": {
                "@type": "Person",
                "name": self.site["guide_ru"] if ru else self.site["guide_en"],
                "url": f"{DOMAIN}/{home_rel}about/",
            },
            "blogPost": [
                {
                    "@type": "BlogPosting",
                    "headline": p[lang]["title"],
                    "url": f'{DOMAIN}/{home_rel}blog/{p["slug"]}/',
                    "datePublished": p["date_published"],
                }
                for p in ordered
            ],
        }
        bc_schema = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if ru else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Блог" if ru else "Blog", "item": f"{DOMAIN}/{rel}"},
            ],
        }
        self.render_page(
            rel, lang,
            "Блог об Индии: советы и фестивали" if ru else "India Travel Blog & Festival Guides",
            "Практические советы по поездкам в Индию, фестивалям, безопасности и планированию маршрутов от гида IITG." if ru else "Practical guides to India festivals, travel safety, seasons, and private itineraries from an IITG-licensed guide.",
            main, active_nav="blog", jsonld_list=[blog_schema, bc_schema],
        )

        for post in ordered:
            self.build_blog_post(post, lang)

    def build_blog_post(self, post: dict, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        ru = lang == "ru"
        rel = f'{home_rel}blog/{post["slug"]}/'
        pref = self.prefix(rel)
        lp = post[lang]
        cat = post["category_ru"] if ru else post["category_en"]
        pub_str = self.fmt_blog_date(post["date_published"], lang)
        upd_str = self.fmt_blog_date(post.get("date_updated", post["date_published"]), lang)
        mins = self.reading_time_minutes(lp, lang)
        min_lbl = f"{mins} мин чтения" if ru else f"{mins} min read"
        author_name = self.site["guide_ru"] if ru else self.site["guide_en"]

        sec_html = []
        for s in lp.get("sections", []):
            h = f'<h2>{esc(s["heading"])}</h2>' if s.get("heading") else ""
            ps = "".join(f"<p>{esc(p)}</p>" for p in s.get("paragraphs", []))
            bs = (
                "<ul>" + "".join(f"<li>{esc(b)}</li>" for b in s["bullets"]) + "</ul>"
                if s.get("bullets") else ""
            )
            sec_html.append(h + ps + bs)

        # Related 2027 group departures (dynamic from departures.json)
        dep_callouts = []
        for dep_id in post.get("related_departure_ids", []):
            d = self.dep_by_id.get(dep_id)
            if not d:
                continue
            dt = d["dates_ru"] if ru else d["dates_en"]
            tt = d["title_ru"] if ru else d["title_en"]
            pp_lbl = "/ чел." if ru else "/ pp"
            terms_lbl = (
                "Гарантированный выезд · От 1 человека · Авиабилеты не включены"
                if ru else "Guaranteed departure · 1+ guests · Flights excluded"
            )
            dep_callouts.append(
                f'<div class="dep-callout" data-tour-format="group_departure" data-departure-id="{d["departure_id"]}" data-price-usd="{d["price_twin_usd"]}">'
                f'<div><strong>{esc(tt)} · {esc(dt)}</strong>'
                f'<span>{self.price_span(d["price_twin_usd"], lang)} {pp_lbl} (3★ B&amp;B)</span>'
                f'<span class="dep-callout-terms">{terms_lbl}</span></div>'
                f'<a class="btn sm" href="{pref}{home_rel}departures/{d["slug"]}/">{"Смотреть выезд →" if ru else "View departure →"}</a></div>'
            )

        # Related private tours (dynamic from journeys.json)
        rel_tours = [self.j_by_slug[s] for s in post.get("related_tour_slugs", []) if s in self.j_by_slug]
        tour_cards = "".join(self.render_tour_card(j, pref, lang) for j in rel_tours)
        related_html = ""
        if dep_callouts or tour_cards:
            parts = []
            if dep_callouts:
                parts.append(
                    f'<h2>{"Связанный групповой выезд 2027" if ru else "Related 2027 Group Departure"}</h2>'
                    + "".join(dep_callouts)
                )
            if tour_cards:
                grid_cls = "grid two" if len(rel_tours) <= 2 else "grid"
                parts.append(
                    f'<h2 style="margin-top:{28 if dep_callouts else 0}px">{"Похожие частные маршруты" if ru else "Related Private Tours"}</h2>'
                    + self.render_currency_bar(lang)
                    + f'<div class="{grid_cls}">{tour_cards}</div>'
                )
            related_html = f'<div class="blog-related">{"".join(parts)}</div>'

        wa_msg = (
            f'Здравствуйте, Викрамджит! Прочитал статью «{lp["title"]}» и хочу обсудить поездку.'
            if ru else f'Hello Vikramjeet, I read "{lp["title"]}" and would like to plan a trip.'
        )
        upd_fact = (
            f'<div class="fact"><span>{"Обновлено" if ru else "Updated"}</span><b>{esc(upd_str)}</b></div>'
            if post.get("date_updated") and post.get("date_updated") != post["date_published"] else ""
        )

        cta_box = (
            '<div class="blog-cta-box">'
            f'<span class="eb" style="color:var(--gold)">{"Индивидуальное планирование" if ru else "Plan with Vikramjeet"}</span>'
            f'<h3>{"Готовы спланировать поездку по Индии?" if ru else "Ready to plan your journey in India?"}</h3>'
            f'<p>{"Получите персональную программу и расчёт стоимости в течение 24 часов — для частного маршрута или мини-группы 2027 года (100% гарантия даже от 1 гостя, без оплаты картой на сайте)." if ru else "Get a tailored itinerary and transparent quotation within 24 hours — private on your dates or in a 2027 small group (100% guaranteed from 1 guest, no online card checkout)."}</p>'
            '<div class="acts">'
            f'<a class="btn" href="{pref}{home_rel}plan/">{"Спланировать поездку" if ru else "Plan Your Journey"}</a>'
            f'<a class="btn ghost" href="{wa_link(self.site["phone_wa"], wa_msg)}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="btn ghost" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
            '</div></div>'
        )

        main = (
            f'<section class="jh"><img class="cover" src="{pref}{post["hero_image"]}" alt="{esc(lp["alt"])}" fetchpriority="high">'
            '<div class="ov" style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,22,32,.48),rgba(13,22,32,.92))"></div>'
            f'<div class="hc"><div class="bc" style="color:#fff"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · '
            f'<a href="{pref}{home_rel}blog/">{"Блог" if ru else "Blog"}</a> · {esc(cat)}</div>'
            f'<h1>{esc(lp["title"])}</h1><p>{esc(lp["excerpt"])}</p></div></section>'
            f'<div class="facts"><div class="wrap">'
            f'<div class="fact"><span>{"Рубрика" if ru else "Category"}</span><b>{esc(cat)}</b></div>'
            f'<div class="fact"><span>{"Опубликовано" if ru else "Published"}</span><b>{esc(pub_str)}</b></div>'
            f'{upd_fact}'
            f'<div class="fact"><span>{"Время чтения" if ru else "Reading time"}</span><b>{esc(min_lbl)}</b></div>'
            f'<div class="fact"><span>{"Автор" if ru else "Author"}</span><b>{esc(author_name)}</b></div>'
            '</div></div>'
            '<div class="jb"><article class="blog-body">'
            + "".join(sec_html)
            + related_html
            + cta_box
            + '</article>'
            f'<aside><div class="panel"><h3>{"Нужна консультация гида?" if ru else "Ask the guide"}</h3>'
            f'<p>{"Напишите ваши даты — лично отвечу в течение 24 часов и помогу с маршрутом и логистикой." if ru else "Share your travel dates — I will reply personally within 24 hours with route and timing advice."}</p>'
            f'<a class="btn full" href="{pref}{home_rel}plan/">{"Запросить программу" if ru else "Plan Your Journey"}</a>'
            f'<a class="btn ghost full" href="{wa_link(self.site["phone_wa"], wa_msg)}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="btn ghost full" href="{self.site["tg_dm"]}" target="_blank" rel="noopener">Telegram</a>'
            f'<a class="btn ghost full" href="{pref}{home_rel}blog/">{"← Все статьи блога" if ru else "← All blog guides"}</a>'
            f'<a class="badge" href="{pref}{home_rel}about/#licence">{"Всеиндийская лицензия IITG" if ru else "Pan-India IITG Licensed Guide"}</a></div></aside></div>'
            + self.render_cta(pref, lang)
        )

        post_schema = {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": lp["title"],
            "description": lp["meta_description"],
            "image": f'{DOMAIN}/{post["hero_image"]}',
            "datePublished": post["date_published"],
            "dateModified": post.get("date_updated", post["date_published"]),
            "inLanguage": lang,
            "mainEntityOfPage": {"@type": "WebPage", "@id": f"{DOMAIN}/{rel}"},
            "author": {
                "@type": "Person",
                "name": author_name,
                "jobTitle": "Всеиндийский лицензированный гид IITG" if ru else "Pan-India IITG Licensed Tourist Guide",
                "url": f"{DOMAIN}/{home_rel}about/",
            },
            "publisher": {
                "@type": "Organization",
                "name": self.site["brand"],
                "url": DOMAIN,
            },
        }
        bc_schema = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная" if ru else "Home", "item": f"{DOMAIN}/{home_rel}"},
                {"@type": "ListItem", "position": 2, "name": "Блог" if ru else "Blog", "item": f"{DOMAIN}/{home_rel}blog/"},
                {"@type": "ListItem", "position": 3, "name": lp["title"], "item": f"{DOMAIN}/{rel}"},
            ],
        }
        self.render_page(
            rel, lang, lp["meta_title"], lp["meta_description"], main,
            active_nav="blog", jsonld_list=[post_schema, bc_schema],
            og_image=post["hero_image"], og_type="article",
        )

    def build_utility_pages(self, lang: str) -> None:
        home_rel = "ru/" if lang == "ru" else ""
        pref = self.prefix(f"{home_rel}about/")
        ru = lang == "ru"

        # About
        about_main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"О гиде" if ru else "About"}</div>'
            f'<h1>{"Знакомьтесь: Викрамджит Сингх" if ru else "Meet Vikramjeet Singh"}</h1>'
            f'<p>{"Гид с всеиндийской лицензией IITG · 20+ лет в Дели · русский и английский" if ru else "Pan-India IITG licensed guide · 20+ years in Delhi · English and Russian"}</p></div></section>'
            f'<section class="sec"><div class="wrap split"><div class="ph"><img class="cover" src="{pref}images/site/guide_portrait_01.jpeg" alt="{"Викрамджит Сингх" if ru else "Vikramjeet Singh"}" loading="lazy"></div>'
            f'<div><p>{"India Private Guide — частная консультация по культурному наследию, специализирующаяся на экспертных путешествиях по Индии." if ru else "India Private Guide is a private heritage travel consultancy specialising in expertly guided cultural journeys across India."}</p>'
            f'<p>{"Её возглавляет Викрамджит Сингх — всеиндийский лицензированный гид (IITG) с более чем 20-летним опытом работы в Дели. Он имеет дипломы по юриспруденции (LL.B., University of Delhi) и русской литературе (M.A., JNU) — редкое сочетание, определяющее глубину его экскурсий." if ru else "It is led by Vikramjeet Singh, a Ministry-licensed Pan-India IITG tour guide with over 20 years of experience in Delhi. He holds degrees in Law (LL.B., University of Delhi) and Russian Literature (M.A., JNU)."}</p>'
            f'<p>{"Индивидуальные маршруты под ваши даты и камерные групповые выезды (1–12 человек, 100% гарантия даже от 1 гостя), лично с Викрамджитом." if ru else "Private custom journeys and curated small-group departures (1–12 guests, 100% guaranteed from 1), personally led by Vikramjeet in English or Russian."}</p>'
            f'<a class="btn" href="{pref}{home_rel}plan/">{"Спланировать поездку" if ru else "Plan your journey"}</a></div></div></section>'
            f'<section class="sec alt" id="licence"><div class="wrap split lic"><div class="ph"><img class="cover" src="{pref}images/site/licence_01.jpeg" alt="{"Лицензия гида IITG" if ru else "Government of India IITG guide licence"}" loading="lazy"></div>'
            f'<div><span class="eb">{"Аккредитация" if ru else "Accreditation"}</span><h2>{"Гид с всеиндийской лицензией IITG" if ru else "Pan-India IITG licensed guide"}</h2>'
            f'<p>{"Викрамджит Сингх обладает обновлённой всеиндийской лицензией гида Incredible India Tourist Guide (IITG) Министерства туризма Правительства Индии с правом работы по всей стране." if ru else "Vikramjeet Singh holds the upgraded Incredible India Tourist Guide (IITG) Pan-India licence issued by the Ministry of Tourism, Government of India, authorised to guide across India."}</p></div></div></section>'
            f'<section class="sec"><div class="wrap"><div class="sh"><h2>{"Как проходят поездки" if ru else "Guiding in practice"}</h2></div><div class="mgrid g3 lb">'
            f'<div class="mon"><img class="cover" src="{pref}images/site/guide_with_guests_01.jpeg" alt="Vikramjeet Singh guiding guests" loading="lazy"></div>'
            f'<div class="mon"><img class="cover" src="{pref}images/site/guide_with_guests_02.jpeg" alt="Vikramjeet Singh with private guests" loading="lazy"></div>'
            f'<div class="mon"><img class="cover" src="{pref}images/site/guide_with_guests_03.jpeg" alt="Private heritage guiding in India" loading="lazy"></div></div></div></section>'
            + self.render_ta_card(lang) + self.render_cta(pref, lang)
        )
        self.render_page(
            f"{home_rel}about/", lang,
            "О Викрамджите Сингхе — частный гид по Индии" if ru else "About Vikramjeet Singh, Private Guide in India",
            "Всеиндийский лицензированный гид (IITG) с опытом более 20 лет в Дели, русский и английский." if ru else "Pan-India IITG licensed guide in Delhi with 20+ years of experience, fluent in English and Russian.",
            about_main, active_nav="about",
            jsonld_list=[{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Главная" if ru else "Home", "item": f"{DOMAIN}/{home_rel}"}, {"@type": "ListItem", "position": 2, "name": "О гиде" if ru else "About", "item": f"{DOMAIN}/{home_rel}about/"}]}]
        )

        # Reviews
        ta_verified_url = "https://www.tripadvisor.com/Attraction_Review-g304551-d34800368-Reviews-India_Private_Guide-New_Delhi_National_Capital_Territory_of_Delhi.html"
        rcards = "".join(f'<div class="rev-card"><div class="rev-stars">{r["stars"]}</div><p>{esc(r["text"][lang])}</p><small>{esc(r["meta"][lang])}</small></div>' for r in self.reviews)
        rev_main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"Отзывы" if ru else "Reviews"}</div>'
            f'<h1>{"Отзывы путешественников · 5.0★" if ru else "Guest Reviews · 5.0★"}</h1>'
            f'<p>{"Проверенные 5-звёздочные отзывы гостей на TripAdvisor (d34800368). Все оригиналы доступны напрямую на независимой площадке." if ru else "Verified 5-star guest reviews from our TripAdvisor listing (d34800368). Read all original unedited reviews directly on TripAdvisor."}</p></div></section>'
            f'<section class="sec"><div class="wrap"><div class="rev-grid">{rcards}</div>'
            f'<p style="text-align:center;margin-top:34px"><a class="btn dk" href="{ta_verified_url}" target="_blank" rel="noopener">{"Читать все оригиналы на TripAdvisor →" if ru else "Read all reviews on TripAdvisor →"}</a></p>'
            f'<p class="note" style="margin-top:12px">{"Проверенная страница на TripAdvisor: " if ru else "Verified TripAdvisor listing: "}<a href="{ta_verified_url}" target="_blank" rel="noopener" style="color:var(--gd);text-decoration:underline;overflow-wrap:anywhere">{ta_verified_url}</a></p></div></section>'
            + self.render_cta(pref, lang)
        )
        self.render_page(
            f"{home_rel}reviews/", lang,
            "Отзывы путешественников (5.0★ TripAdvisor)" if ru else "Verified Guest Reviews (5.0★ TripAdvisor)",
            "Проверенные отзывы гостей о путешествиях с Викрамджитом Сингхом." if ru else "Verified guest feedback highlights from private India journeys led by Vikramjeet Singh (5.0★ TripAdvisor).",
            rev_main, active_nav="reviews",
            jsonld_list=[{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Главная" if ru else "Home", "item": f"{DOMAIN}/{home_rel}"}, {"@type": "ListItem", "position": 2, "name": "Отзывы" if ru else "Reviews", "item": f"{DOMAIN}/{home_rel}reviews/"}]}]
        )

        # Terms & FAQ
        fitems = "".join(f'<div class="faq-item"><h3>{esc(f["q"][lang])}</h3><p>{esc(f["a"][lang])}</p></div>' for f in self.faqs)
        faq_main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"Условия и FAQ" if ru else "Terms & FAQ"}</div>'
            f'<h1>{"Условия бронирования и частые вопросы" if ru else "Booking Terms & Frequently Asked Questions"}</h1>'
            f'<p>{"Прозрачные правила для частных маршрутов и групповых выездов 2027 года." if ru else "Clear, transparent rules covering both private custom journeys and 2027 small-group departures."}</p></div></section>'
            f'<section class="sec"><div class="wrap" style="max-width:860px"><h2 class="sr-only">{"Частые вопросы и условия" if ru else "Frequently asked questions and terms"}</h2>{fitems}</div></section>'
            + self.render_cta(pref, lang)
        )
        faq_schema = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": f["q"][lang], "acceptedAnswer": {"@type": "Answer", "text": f["a"][lang]}} for f in self.faqs]}
        self.render_page(
            f"{home_rel}terms-faq/", lang,
            "Условия бронирования и FAQ" if ru else "Booking Terms & FAQ",
            "Правила бронирования, депозит 15%, 100% гарантированный выезд от 1 гостя, одноместная доплата, авиабилеты и виза." if ru else "Booking terms, 15% deposit, 100% guaranteed departures from 1 guest, single supplement, flights, monument tickets & visa rules.",
            faq_main, active_nav="", jsonld_list=[faq_schema]
        )

        # Photo Credits
        clist = "".join(f'<li><b>{esc(c["title"][lang])}</b><span>{c["html"][lang]}</span></li>' for c in self.credits)
        cred_main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"Источники фото" if ru else "Photo Credits"}</div>'
            f'<h1>{"Источники фото и лицензии" if ru else "Photo Credits & Attribution"}</h1>'
            f'<p>{"Указание авторов фотографий Wikimedia Commons, используемых на сайте India Private Guide." if ru else "Attribution for Wikimedia Commons photographs used across India Private Guide."}</p></div></section>'
            f'<section class="sec"><div class="wrap"><ul class="credits">{clist}</ul>'
            f'<p class="note" style="text-align:left;margin-top:28px"><a href="mailto:{self.site["email"]}" style="color:var(--gd);text-decoration:underline">{self.site["email"]}</a></p></div></section>'
        )
        self.render_page(
            f"{home_rel}photo-credits/", lang,
            "Источники фото и лицензии" if ru else "Photo Credits & Attribution",
            "Атрибуция и лицензии фотографий Wikimedia Commons на сайте India Private Guide." if ru else "Creative Commons attribution and photography credits for monuments featured on India Private Guide.",
            cred_main, active_nav=""
        )

        # Privacy Policy (unified brand template!)
        priv_main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a> · {"Политика конфиденциальности" if ru else "Privacy Policy"}</div>'
            f'<h1>{"Политика конфиденциальности" if ru else "Privacy Policy"}</h1>'
            f'<p>{"Обновлено: 25 декабря 2026 г." if ru else "Updated: December 25, 2026"}</p></div></section>'
            f'<section class="sec"><div class="wrap" style="max-width:780px">'
            f'<p class="lead">{"Заявки, отправленные через форму планирования на сайте, передаются через Web3Forms исключительно для того, чтобы Викрамджит Сингх мог ответить на ваш запрос о поездке. Мы не создаём учётные записи пользователей и не передаём контакты третьим лицам." if ru else "Enquiries submitted via our planning form are transmitted via Web3Forms solely so Vikramjeet Singh can reply to your travel request. We do not create user accounts or share personal details with third parties."}</p>'
            f'<p style="color:var(--mut);margin-bottom:14px">{"Для обобщённой аналитики посещаемости используется Google Tag Manager (GA4, Яндекс Метрика, пиксели VK и Meta). Связь через WhatsApp и Telegram регулируется политиками соответствующих мессенджеров." if ru else "Aggregate traffic measurement runs through Google Tag Manager (GA4, Yandex Metrica, VK Pixel and Meta Pixel). Direct conversations on WhatsApp and Telegram are governed by their respective platform privacy policies."}</p>'
            f'<p style="color:var(--mut)">{"По вопросам удаления или уточнения данных пишите на " if ru else "To request deletion or correction of an enquiry, email "}'
            f'<a href="mailto:{self.site["email"]}" style="color:var(--gd);text-decoration:underline">{self.site["email"]}</a>. '
            f'{"Адрес: " if ru else "Location: "}{esc(self.site["address"])}.</p></div></section>'
        )
        self.render_page(
            f"{home_rel}privacy/", lang,
            "Политика конфиденциальности" if ru else "Privacy Policy",
            "Как indiaprivateguide.com обрабатывает заявки и аналитику." if ru else "How indiaprivateguide.com handles enquiry forms and analytics.",
            priv_main, active_nav=""
        )

        # Thanks (noindex)
        thx_main = (
            f'<section class="pg"><div class="wrap"><div class="bc"><a href="{pref}{home_rel}">{"Главная" if ru else "Home"}</a></div>'
            f'<h1>{"Спасибо" if ru else "Thank you"}</h1>'
            f'<p>{"Ваш запрос получен. Я отвечу персональной программой и расчётом стоимости в течение 24 часов." if ru else "Your request has reached me. I will reply with a personal itinerary and quotation within 24 hours."}</p></div></section>'
            f'<section class="sec"><div class="wrap" style="text-align:center"><p class="lead" style="margin:0 auto 24px">{"Пока вы ждёте, можно посмотреть туры или написать мне напрямую." if ru else "While you wait, you can browse journeys or message me directly."}</p>'
            f'<a class="btn" href="{pref}{home_rel}tours/">{"Смотреть туры" if ru else "Browse journeys"}</a> '
            f'<a class="btn ol" href="https://wa.me/{self.site["phone_wa"]}" target="_blank" rel="noopener">WhatsApp</a></div></section>'
        )
        self.render_page(
            f"{home_rel}thanks/", lang,
            "Спасибо" if ru else "Thank you",
            "Ваш запрос отправлен." if ru else "Your request has been sent.",
            thx_main, noindex=True, in_sitemap=False
        )

    def build_404(self) -> None:
        main = (
            '<section class="pg"><div class="wrap"><div class="bc"><a href="/">Home</a> · 404</div>'
            '<h1>Page not found</h1><p>This page may have moved. Explore our private tours, 2027 group departures or destinations below.</p></div></section>'
            '<section class="sec"><div class="wrap" style="text-align:center">'
            '<div class="acts" style="justify-content:center">'
            '<a class="btn" href="/tours/">Private Tours (23)</a>'
            '<a class="btn dk" href="/departures/">2027 Group Departures</a>'
            '<a class="btn ol" href="/destinations/">Destinations</a>'
            '<a class="btn ol" href="/ru/">Русская версия</a></div></div></section>'
        )
        self.render_page("", "en", "Page Not Found", "Page not found on India Private Guide.", main, noindex=True, in_sitemap=False, output_filename="404.html")

    def write_sitemap_and_robots(self) -> None:
        lastmod = self.site["lastmod"]
        items = "".join(f"<url><loc>{u}</loc><lastmod>{lastmod}</lastmod></url>\n" for u in self.sitemap_paths)
        sm = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{items}</urlset>\n'
        (self.out / "sitemap.xml").write_text(sm, encoding="utf-8")
        (self.out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {DOMAIN}/sitemap.xml\n", encoding="utf-8")

    def build(self) -> None:
        self.copy_staging_assets()
        if self.mode == "pilot":
            pilot_codes = {"IND-01", "IND-10", "IND-16"}
            pilot_colls = {"golden-triangle", "unesco-world-heritage", "himalayan-escapes"}
            for lang in ("en", "ru"):
                self.build_home(lang)
                self.build_tours_index(lang)
                for j in self.journeys:
                    if j["code"] in pilot_codes:
                        self.build_tour_detail(j, lang)
                self.build_collections(lang, only_slugs=pilot_colls)
                self.build_blog(lang)
                self.build_plan(lang)
                self.build_utility_pages(lang)
            self.build_404()
        else:
            for lang in ("en", "ru"):
                self.build_home(lang)
                self.build_tours_index(lang)
                for j in self.journeys:
                    self.build_tour_detail(j, lang)
                self.build_collections(lang)
                self.build_departures(lang)
                self.build_destinations_and_monuments(lang)
                self.build_blog(lang)
                self.build_plan(lang)
                self.build_utility_pages(lang)
            self.build_404()
            self.write_sitemap_and_robots()
        print(f"BUILD COMPLETE ({self.mode}) -> {self.out} | files written: {len(self.written_files)} | sitemap urls: {len(self.sitemap_paths)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    ap.add_argument("--out", default="_staging")
    args = ap.parse_args()
    out_path = ROOT / args.out if not Path(args.out).is_absolute() else Path(args.out)
    SiteBuilder(out_path, args.mode).build()


if __name__ == "__main__":
    main()
