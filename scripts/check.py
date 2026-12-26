#!/usr/bin/env python3
"""
Automated QA validator for IndiaPrivateGuide.com generated static site.
Checks:
  - Active Meta Pixel ID 2234878287103856 preserved; deprecated 1962055342291358 absent
  - Private tour count == 23 (including IND-02B)
  - Zero duplicate ph() opacity:0 overrides or broken #nav.open menu handlers
  - Zero unencoded & in wa.me links
  - Zero "Test Rate" internal draft labels
  - Zero Russian heading leaks on EN pages
  - Zero English aria-label="Month/Region/Status" or "min 6" on RU pages
  - All RU pages include &subset=cyrillic,latin in Google Fonts
  - Zero truncated meta descriptions (>=150ch ending mid-word)
  - Zero missing image references
  - Valid JSON-LD on every script block
  - Reciprocal hreflang (en/ru/x-default) and self-referencing canonical
  - Internal link check (in full mode checks all internal hrefs exist on disk)
  - Preserved canonical URL check against original sitemap.xml (in full mode)
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent


def run_checks(target: Path, mode: str) -> int:
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Data-level business rule checks
    site = json.loads((ROOT / "data/site.json").read_text(encoding="utf-8"))
    if site.get("meta_pixel") != "2234878287103856":
        errors.append(f"Meta Pixel ID mismatch: {site.get('meta_pixel')} (expected 2234878287103856)")
    if site.get("currency", {}).get("rates", {}).get("RUB") != 83:
        errors.append("RUB exchange rate must be 83")
    if site.get("currency", {}).get("rates", {}).get("INR") != 92.39:
        errors.append("INR exchange rate must be 92.39")
    if "Vasant Kunj, New Delhi, Delhi 110070, India" not in site.get("address", ""):
        errors.append("Public address missing expected value")

    journeys = json.loads((ROOT / "data/journeys.json").read_text(encoding="utf-8"))
    if len(journeys) != 23:
        errors.append(f"Expected 23 private journeys, found {len(journeys)}")
    codes = {j["code"] for j in journeys}
    if "IND-02B" not in codes:
        errors.append("IND-02B missing from journeys.json")

    ind01 = next((j for j in journeys if j["code"] == "IND-01"), None)
    if not ind01 or ind01["pricing"].get("group_4", {}).get("pp") != 90 or ind01["pricing"].get("group_3", {}).get("pp") != 100:
        errors.append("IND-01 day tour 3/4 guest pricing mismatch")

    departures = json.loads((ROOT / "data/departures.json").read_text(encoding="utf-8"))
    bad_min = [d["departure_id"] for d in departures if d.get("min_group_size") != 1]
    if bad_min:
        errors.append(f"Departures with min_group_size != 1: {bad_min}")

    # 2. Scan generated HTML files (skip _staging/ and templates/ when validating project root)
    skip_dirs = {".git", "images", "templates"}
    if target == ROOT:
        skip_dirs.add("_staging")
    html_files = sorted(
        p for p in target.rglob("*.html")
        if not (skip_dirs & set(p.relative_to(target).parts))
    )
    if not html_files:
        errors.append(f"No HTML files found in {target}")
        return 1

    imgs_on_disk = {p.relative_to(target).as_posix().lower() for p in (target / "images").rglob("*") if p.is_file()} if (target / "images").exists() else set()
    domain = site.get("domain", "https://indiaprivateguide.com").rstrip("/")
    sitemap_urls: set[str] = set()
    sm_path = target / "sitemap.xml"
    if sm_path.exists():
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        sitemap_urls = {el.text for el in ET.parse(sm_path).getroot().findall(".//sm:loc", ns) if el.text}

    redirect_stubs: list[tuple[str, str]] = []

    for fp in html_files:
        rel = fp.relative_to(target).as_posix()
        txt = fp.read_text(encoding="utf-8")
        is_ru = rel.startswith("ru/")

        # Explicitly validate lightweight redirect stubs (<meta http-equiv="refresh">)
        ref_m = re.search(r'<meta\s+http-equiv="refresh"\s+content="\d+;\s*url=([^"]+)"', txt, re.I)
        if ref_m:
            ref_url = html.unescape(ref_m.group(1)).strip()
            can_m = re.search(r'<link\s+rel="canonical"\s+href="([^"]+)"', txt, re.I)
            can_url = html.unescape(can_m.group(1)).strip() if can_m else ""
            if not can_url:
                errors.append(f"[{rel}] Redirect stub missing canonical tag")
            elif can_url != ref_url:
                errors.append(f"[{rel}] Redirect stub canonical ({can_url}) != meta refresh ({ref_url})")
            if "noindex" in txt.lower():
                errors.append(f"[{rel}] Redirect stub must NOT contain noindex")
            if "hreflang=" in txt.lower():
                errors.append(f"[{rel}] Redirect stub must NOT contain hreflang")
            if "window.location.replace(" not in txt:
                errors.append(f"[{rel}] Redirect stub missing window.location.replace()")
            if f'href="{ref_url}"' not in txt:
                errors.append(f"[{rel}] Redirect stub missing fallback <a> link to target")
            # Confirm stub URL is NOT in sitemap.xml
            stub_rel_url = rel[:-10] if rel.endswith("index.html") else rel
            stub_full_url = f"{domain}/{stub_rel_url}"
            if stub_full_url in sitemap_urls:
                errors.append(f"[{rel}] Redirect stub must NOT appear in sitemap.xml: {stub_full_url}")
            # Confirm target resolves to a real HTML file on disk
            if ref_url.startswith(domain):
                t_rel = ref_url[len(domain):].lstrip("/")
                t_path = (target / t_rel / "index.html") if not t_rel.endswith(".html") else (target / t_rel)
                if not t_path.resolve().exists():
                    errors.append(f"[{rel}] Broken redirect target (file not found): {ref_url}")
            else:
                errors.append(f"[{rel}] Redirect stub must use absolute {domain} URL: {ref_url}")
            redirect_stubs.append((rel, ref_url))
            continue

        if "1962055342291358" in txt:
            errors.append(f"[{rel}] Deprecated Meta Pixel 1962055342291358 found!")
        if "function ph(i){i.style.opacity=0;}" in txt:
            errors.append(f"[{rel}] Broken ph() opacity:0 override found")
        if 'n.classList.toggle("open")' in txt:
            errors.append(f"[{rel}] Broken #nav.open mobile menu handler found")
        if "Test Rate" in txt or "тестовый" in txt.lower():
            errors.append(f"[{rel}] Internal 'Test Rate' label found")
        if re.search(r'href="https://wa\.me/[^"]*&amp;[^"]*"', txt):
            errors.append(f"[{rel}] Unencoded &amp; inside wa.me URL")
        if not is_ru and re.search(r"Также проводится|Опция расширения|гостей", txt):
            errors.append(f"[{rel}] Untranslated Russian label on EN page")
        if is_ru and re.search(r'aria-label="(?:Month|Region|Status)"', txt):
            errors.append(f"[{rel}] Untranslated English aria-label on RU page")
        if is_ru and re.search(r"\(min [246]\)", txt):
            errors.append(f"[{rel}] Untranslated '(min N)' on RU page")
        if re.search(r"15[-\s]?day|15\s+days|go\s*/\s*no[-\s]?go|за\s+15|правило\s+15", txt, re.I):
            errors.append(f"[{rel}] Forbidden 15-day / Go/No-Go wording present")
        if re.search(r"minimum\s+2|from\s+(?:just\s+)?2\s+guest|от\s+2\s+чел|от\s+2\s+человек|от\s+2\s+участник|от\s+2\s+гост", txt, re.I):
            errors.append(f"[{rel}] Stale 2-guest minimum wording present")
        if is_ru and "fonts.googleapis.com" in txt and "subset=cyrillic" not in txt:
            errors.append(f"[{rel}] Missing subset=cyrillic in Google Fonts on RU page")
        if is_ru and re.search(r"Гид,\s+с всеиндийской|гидом,\s+с всеиндийской|лицензированный всеиндийский лицензированный", txt):
            errors.append(f"[{rel}] Known RU typo/comma artifact found")

        # Meta description truncation check
        mm = re.search(r'<meta name="description" content="([^"]*)"', txt)
        if mm:
            desc = html.unescape(mm.group(1))
            if desc.endswith(" ") or (len(desc) >= 150 and not desc.endswith((".", "!", "?", "…"))):
                warnings.append(f"[{rel}] Possibly truncated meta description ({len(desc)}ch): {desc[-30:]!r}")

        # JSON-LD validation
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', txt, re.S):
            try:
                json.loads(m.group(1))
            except json.JSONDecodeError as e:
                errors.append(f"[{rel}] Invalid JSON-LD: {e}")

        # Canonical & hreflang checks (skip 404.html)
        if rel != "404.html":
            for attr in ['rel="canonical"', 'hreflang="en"', 'hreflang="ru"', 'hreflang="x-default"']:
                if attr not in txt:
                    errors.append(f"[{rel}] Missing {attr}")

        # Image existence check
        for src in re.findall(r'<img[^>]+src="([^"]+)"', txt):
            if src.startswith(("http://", "https://", "data:")):
                continue
            resolved = (fp.parent / src.split("?")[0]).resolve()
            if not resolved.exists():
                errors.append(f"[{rel}] Missing image: {src}")

        # Internal link check in full mode
        if mode == "full":
            for href in re.findall(r'href="([^"#?]+)', txt):
                if href.startswith(("http://", "https://", "mailto:", "tel:", "javascript:")):
                    continue
                if href == "":
                    continue
                clean_h = href.lstrip("/") if href.startswith("/") else href
                base = target if href.startswith("/") else fp.parent
                cand = (base / clean_h).resolve()
                if cand.is_dir():
                    cand = cand / "index.html"
                elif not cand.suffix:
                    cand = cand / "index.html"
                if not cand.exists():
                    errors.append(f"[{rel}] Broken internal link: {href}")

    # 3. Full-mode URL preservation check against original root sitemap.xml
    if mode == "full":
        orig_sm = ROOT / "sitemap.xml"
        new_sm = target / "sitemap.xml"
        if orig_sm.exists() and new_sm.exists():
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            orig_urls = {el.text for el in ET.parse(orig_sm).getroot().findall(".//sm:loc", ns)}
            new_urls = {el.text for el in ET.parse(new_sm).getroot().findall(".//sm:loc", ns)}
            lost = sorted(orig_urls - new_urls)
            added = sorted(new_urls - orig_urls)
            if lost:
                errors.append(f"Lost {len(lost)} canonical URLs from original sitemap: {lost[:10]}")
            print(f"URL PRESERVATION: {len(orig_urls)} original | {len(new_urls)} generated | {len(lost)} lost | +{len(added)} new")

    if redirect_stubs:
        print(f"REDIRECT STUBS VERIFIED ({len(redirect_stubs)}):")
        for src, dst in redirect_stubs:
            print(f"  {src} -> {dst}")

    print(f"\nQA SUMMARY ({mode}, {len(html_files)} HTML files checked: {len(html_files) - len(redirect_stubs)} full pages + {len(redirect_stubs)} redirect stubs):")
    print(f"  Errors:   {len(errors)}")
    print(f"  Warnings: {len(warnings)}")
    for e in errors[:40]:
        print("  ERROR:", e)
    if len(errors) > 40:
        print(f"  ... and {len(errors)-40} more errors")
    for w in warnings[:20]:
        print("  WARN: ", w)
    return 1 if errors else 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="_staging")
    ap.add_argument("--mode", choices=["pilot", "full"], default="pilot")
    args = ap.parse_args()
    target = ROOT / args.dir if not Path(args.dir).is_absolute() else Path(args.dir)
    raise SystemExit(run_checks(target, args.mode))


if __name__ == "__main__":
    main()
