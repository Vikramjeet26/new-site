# India Private Guide — v36 Full Static Site (GitHub Pages)

Generated: 2026-12-24
Domain: https://indiaprivateguide.com

## What Changed in v36 (All Requested Fixes)
1. **Equal-Visibility Homepage (`/` & `/ru/`):**
   - Hero now gives equal primary weight to **2027 Small-Group Departures (10+1)** and **23 Private Tours**.
   - Dual-Format comparison strip sits directly beneath the hero fold.
   - **Featured 2027 Small-Group Departures** appear immediately after the strip (no longer buried at the bottom).
2. **Permanent Mobile Hamburger Menu Fix (W3C WAI-ARIA Disclosure Pattern):**
   - Unified IDs/classes across every single generated HTML page: `#bg` / `.burger` button controlling `#nav` / `.nav-links`.
   - Zero `hamburger` selector mismatches anywhere in HTML, CSS, or JS.
   - Inner `<span>` bars use `pointer-events: none` so taps always hit `<button id="bg">`.
   - Proper fixed drawer layering (`z-index: 1200`), backdrop (`z-index: 1150`), `Escape` close + focus restore, outside-click close, resize reset, `inert` on closed mobile drawer, and 46x46px touch target.
3. **Zero-Touch Tracking Stack (NO dashboard edits required):**
   - Exact official Google Tag Manager snippets for **`GTM-NK6GJXPM`** placed at top of `<head>` and immediately after `<body>` on every page.
   - All existing `window.dataLayer` events preserved verbatim: `view_departure`, `select_reserve_seat`, `filter_departures`, `generate_lead`, `telegram_click`, `whatsapp_click`, `tripadvisor_click`.
   - Added `sessionStorage` deduplication so clicking a departure card to open its detail page fires `view_departure` **once**, while direct visitors landing on `/departures/<slug>/` still fire it **once**.
   - Connected existing Web3Forms access key `5a3b4919-9bd6-4193-938b-cbe926408658` on `/plan/` and `/ru/plan/`.
4. **Unified 15-Day Go/No-Go Schedule:**
   - All 10+1 departures and `/terms-faq/` + `/ru/terms-faq/` now calculate Go/No-Go strictly **15 days prior to departure** (replacing the older 32–87 day cached dates).
5. **Russia & Mobile Usability Enhancements:**
   - Zero YouTube embeds on `/ru/` (blocked in Russia since Feb 2026) and zero OAuth logins (152-FZ considerations).
   - `/ru/` quick-action dock & Contact desk prioritize **Telegram + VK + Web Form** ahead of WhatsApp.
   - Zero horizontal overflow down to `320px`, `16px` form font (prevents iOS focus zoom), WCAG 2.2 AA contrast (`#7E5E1A` darkened gold on ivory/white gives ~5.8:1–6.0:1).

## Items to Verify Against Your Master Excel Before Pushing Live
- **`IND-20` (Jaipur & Abhaneri 2-Day):** Built with **`$480` 2P Land ($240/pp)** from the v35/v32 Drive master table; one earlier chat note mentioned `$550`. Adjust in `data/tours.json` if needed and re-run `python3 build_site.py`.
- **`IND-16` (8-Day Himalayan Rail):** Built with **`$1,330` 2P Land ($665/pp)** from v35 master (older live `/ru/` cache had `$790/pp`).
- **Go/No-Go Dates:** Unified to 15 days prior (e.g., Rajasthan Feb 21 -> Feb 6; Ardh Kumbh Apr 3 -> Mar 19). If you prefer the older airline-booking cutoff dates (`Jan 18`, `Mar 1`, etc.), update `gonogo_15d` in `data/departures.json` (and remove the 15-day assertion in `build_site.py`) before running.
- **Photography:** Clean architectural CSS fallbacks render automatically so no broken-image icons appear. To add your real monument photos, place them inside `/assets/img/` and reference `<img class="card-visual-img" src="/assets/img/..." alt="..." loading="lazy">` inside `card-visual` in `build_site.py`.
- **Additional Pages:** If your current live repo also hosts `/collections/` or extra destination subpages, keep those folders intact when copying v36 files over.

## How to Deploy to GitHub Pages
1. Back up your current GitHub repo branch (or create a new branch `v36`).
2. Extract `indiaprivateguide-v36.zip` into your repo root (**do not delete** your existing `/assets/img/` photo folder if you have one).
3. Commit and push to `main` (GitHub Pages serves static HTML cleanly thanks to `.nojekyll` and `CNAME`).
4. On a real phone, hard-reload `/` and `/ru/departures/`, tap the `#bg` menu button, press Escape on desktop, and confirm `GTM-NK6GJXPM` fires unchanged in Tag Assistant.
5. Resubmit `https://indiaprivateguide.com/sitemap.xml` in Google Search Console, Bing Webmaster Tools, and Yandex Webmaster (no changes needed inside GTM, GA4, Yandex Metrica, VK Pixel, or Meta Pixel!).
