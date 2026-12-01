"""Źródło: Jestem z Gdańska (jestemzgdanska.pl), portal Gdańskiej Karty Mieszkańca.

Lista: POST n-filtruj-wydarzenia (fragment HTML z <article>), szczegóły: strona wydarzenia.
Zasada: pole, którego strona nie podaje, zostaje None ("brak danych"). Nic nie zgadujemy.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

BASE = "https://jestemzgdanska.pl"
LIST_URL = f"{BASE}/n-filtruj-wydarzenia?ajax&pokazWszystkie&trybSzukania&kodJezyka=pl"
TZ = ZoneInfo("Europe/Warsaw")
UA = {"User-Agent": "mewa-hackathon/0.1 (BEST Coding Marathon)", "X-Requested-With": "XMLHttpRequest"}

FLAG_MAP = {
    "Wydarzenie przystosowane dla osób z niepełnosprawnością": "accessible_declared",
    "Wydarzenie dedykowane dla rodzin": "family",
    "Parking zapewniony przez organizatora": "parking",
}

MONTHS = {
    "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5, "czerwca": 6,
    "lipca": 7, "sierpnia": 8, "września": 9, "października": 10, "listopada": 11, "grudnia": 12,
}


def _clean(s: str | None) -> str | None:
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def fetch_list(client: httpx.Client, day_from: date, day_to: date) -> list[dict]:
    r = client.post(LIST_URL, data={"iDataOd": day_from.isoformat(), "iDataDo": day_to.isoformat()}, headers=UA)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    out = []
    for art in soup.select("article"):
        a = art.select_one("h3 a[aria-label]")
        if not a:
            continue
        label = a["aria-label"]
        m = re.search(r"^Wydarzenie: (.*), Kiedy\? (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}), Gdzie\? (.*)$", label, re.S)
        if not m:
            continue
        title, d, hm, where = m.groups()
        href = a["href"]
        img = art.select_one(".postbox-2__thumb img")
        flags = sorted({FLAG_MAP[f] for f in (s.get("data-tippy-content") for s in art.select("[data-tippy-content]")) if f in FLAG_MAP})
        tags = [t.get_text(strip=True) for t in art.select(".tagcloud a")]
        desc = art.select_one(".postbox-2__text p")
        out.append({
            "url": BASE + href,
            "slug_id": re.search(r"-(\d+)\?", href).group(1) if re.search(r"-(\d+)\?", href) else href,
            "title": _clean(title),
            "date": d,
            "list_time": hm,
            "where": _clean(where),
            "image": img["src"] if img and img.get("src") else None,
            "flags": flags,
            "tags": tags,
            "teaser": _clean(desc.get_text(" ")) if desc else None,
        })
    return out


def _detail_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def fetch_detail(client: httpx.Client, url: str) -> dict:
    r = client.get(url, headers={"User-Agent": UA["User-Agent"]})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    text = _detail_text(r.text)
    d: dict = {}
    og = soup.select_one('meta[property="og:image"]')
    if og and og.get("content"):
        d["og_image"] = og["content"]
    h1 = soup.select_one("h1")
    if h1:
        d["title"] = _clean(h1.get_text(" "))
    m = re.search(r"Wstęp (Bezpłatny|Płatny)", text)
    d["entry"] = m.group(1) if m else None
    m = re.search(r"Godzina: (\d{1,2}:\d{2})(?: do (\d{1,2}:\d{2}))?", text)
    if m:
        d["time_from"], d["time_to"] = m.group(1), m.group(2)
    m = re.search(r"Organizator: (.*?) Lokalizacja", text)
    d["organizer"] = _clean(m.group(1)) if m else None
    m = re.search(r"Lokalizacja (.*?) Zobacz na mapie", text)
    d["location"] = _clean(m.group(1)) if m else None
    d["covered"] = "Dostępne zadaszenie" in text
    m = re.search(r"Wstęp (?:Bezpłatny|Płatny)", text)
    body_end = m.start() if m else None
    # opis: tekst między tytułem a polem "Wstęp" (bez menu strony)
    if d.get("title") and body_end:
        start = text.rfind(d["title"], 0, body_end)
        if start != -1:
            d["description"] = _clean(text[start + len(d["title"]):body_end])[:1200]
    return d


def _dt(day: str, hm: str | None) -> str | None:
    if not hm:
        return None
    y, mo, da = map(int, day.split("-"))
    h, mi = map(int, hm.split(":"))
    return datetime(y, mo, da, h, mi, tzinfo=TZ).isoformat()


def to_event(item: dict, det: dict, fetched_at: str) -> dict:
    """Mapuje surowe pola na wspólny format (docs/kontrakt.md)."""
    t_from = det.get("time_from")
    # Lista podaje 00:00, gdy organizator nie wpisał godziny; wtedy godzina = brak danych.
    if not t_from and item["list_time"] != "00:00":
        t_from = item["list_time"]
    entry = det.get("entry")
    is_free = True if entry == "Bezpłatny" else (False if entry == "Płatny" else None)
    return {
        "id": f"jzg-{item['slug_id']}-{item['date']}",
        "source": "jestemzgdanska",
        "source_name": "Jestem z Gdańska",
        "source_url": item["url"],
        "added_by": "portal",
        "title": det.get("title") or item["title"],
        "description": det.get("description") or item.get("teaser"),
        "image": det.get("og_image") or item.get("image"),
        "date": item["date"],
        "start": _dt(item["date"], t_from),
        "end": _dt(item["date"], det.get("time_to")),
        "venue": None,
        "address": det.get("location") or item["where"],
        "organizer": det.get("organizer"),
        "lat": None,
        "lon": None,
        "price_pln": 0 if is_free else None,
        "price_text": entry,  # "Bezpłatny" / "Płatny" / None; kwoty strona nie podaje w polu
        "is_free": is_free,
        "category": None,
        "tags": item["tags"],
        "indoor": None,
        "covered": True if det.get("covered") else None,
        "accessible_declared": True if "accessible_declared" in item["flags"] else None,
        "family": True if "family" in item["flags"] else None,
        "visibility": "public",
        "accessibility": {"elevator": None, "stairs": None, "toilet": None, "induction_loop": None},
        "fetched_at": fetched_at,
    }


def fetch(day_from: date, day_to: date, delay: float = 0.3) -> list[dict]:
    fetched_at = datetime.now(TZ).isoformat(timespec="seconds")
    events = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        items = fetch_list(client, day_from, day_to)
        for it in items:
            try:
                det = fetch_detail(client, it["url"])
            except httpx.HTTPError:
                det = {}
            events.append(to_event(it, det, fetched_at))
            time.sleep(delay)
    return events
