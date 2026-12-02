# Architektura

Dwa serwisy backendu z wyraźną granicą:

| Serwis | Port | Odpowiada za | Nie wie o |
|---|---|---|---|
| **data-service** (`services/data-service`) | 8001, tylko lokalnie | pobieranie źródeł, czyszczenie, wspólny format, dzielnice, baza, API wydarzeń | użytkownikach, kontach, planach |
| **mewa-backend** (`services/mewa-backend`) | 8000 | wszystko, co dotyczy użytkownika: plan dnia, dojazd, pogoda, konto i widoczność, formularz organizatora, punkty na mapie | skąd i jak pobierane są wydarzenia |

Cel po stronie danych: **dodanie nowego źródła = jeden nowy plik adaptera + test.**
Zero zmian w API, w bazie i w innych serwisach (Mewa, frontend, agent głosowy).

Model danych i ograniczenia: [DATA_MODEL.md](DATA_MODEL.md). Źródła: [SOURCES.md](SOURCES.md).

---

## 1. Podział na serwisy (monorepo)

```
  Strony źródłowe            data-service (127.0.0.1:8001)                mewa-backend (:8000)            klienci
  ───────────────       ┌──────────────────────────────────────┐      ┌───────────────────────┐
  UG, NCK (JSON:API) ──►│ Adaptery ─► Pipeline ─► SQLite        │      │ plan dnia + plan B    │
  Jestem z Gdańska  ───►│ (1 plik =   normalizacja, miejsca,    │ HTTP │ dojazd (Transitous)   │◄──── frontend
  GAK, GOS (HTML)   ───►│  1 źródło)  GPS, dzielnica, duplikaty │◄─────│ pogoda (Open-Meteo)   │      (React, iOS,
                        │                                       │      │ konto + widoczność    │       Android)
                        │ GET  /events?visibility=…  /venues    │      │ organizator ──────────┼─┐
                        │ GET  /districts  /districts/locate    │      │ proxy /events, …      │◄──── agent
                        │ GET  /sources  /categories            │      └───────────────────────┘ │    ElevenLabs
                        │ POST /ingest/events ◄─────────────────┼────────────────────────────────┘
                        └──────────────────────────────────────┘   (wydarzenia organizatorów = kolejne źródło)
```

**Zasady granicy:**
- Mewa dostaje wydarzenia **wyłącznie** przez HTTP z serwisu danych (`mewa/datasource.py`). Nie zna bazy.
- Serwis danych **nie zna użytkowników**. Widoczność („tylko studenci”) to cecha rekordu; które poziomy pokazać, mówi wołający w parametrze `visibility` (domyślnie tylko `public`).
- Wydarzenia organizatorów Mewa **dosyła** do serwisu danych (`POST /ingest/events`, klucz `X-Ingest-Key`). Przechodzą ten sam pipeline co dane z adapterów, ale nie są scalane z innymi (mogą mieć ograniczoną widoczność).
- Frontend rozmawia tylko z Mewą (port 8000). Serwis danych słucha tylko na 127.0.0.1.
- Kontrakt: `Event`, `Venue`, słownik kategorii (OpenAPI na `/docs`). Mewa trzyma kopię modelu w `mewa/contract.py`; serwis danych zmienia kontrakt tylko przez dodawanie pól opcjonalnych.

---

## 2. Przepływ danych wewnątrz data-service

```
 Adapter (specyficzny dla źródła)            Pipeline (wspólny, nie zna źródeł)
 ─────────────────────────────────           ──────────────────────────────────────────
 fetch()  ──► surowy HTML/JSON ─────────────► [1] zapis raw (tabela raw_pages)
 parse()  ──► list[RawEvent]  ──────────────► [2] walidacja (pydantic)
                                              [3] normalizacja
                                                  daty → ISO + Europe/Warsaw
                                                  cena (price_raw) → {kind, min, max}
                                                  kategoria (category_raw) → słownik
                                              [4] wzbogacanie
                                                  geokodowanie adresu (jeśli brak GPS)
                                                  dzielnica (granice z CKAN)
                                                  dopasowanie Venue → indoor, dostępność
                                              [5] deduplikacja między źródłami
                                                  (data+godzina+miejsce+podobny tytuł)
                                                  → scalanie, sources[] rośnie
                                              [6] upsert do tabeli events
                                                  + status źródła (tabela source_runs)
```

Adapter robi **tylko** dwie rzeczy: pobiera i wyciąga pola tak, jak są w źródle.
Wszystko, co wspólne (ceny, daty, kategorie, geo, dostępność, duplikaty), jest w pipeline i działa od razu dla nowego źródła.

---

## 3. Kontrakt adaptera

```python
# data_service/adapters/base.py
class SourceAdapter(Protocol):
    name: str                     # "nck" – unikalny klucz, prefiks id
    display_name: str             # "Nadbałtyckie Centrum Kultury"
    kind: Literal["events", "venues"]
    homepage: str
    refresh_every: timedelta      # np. 3h dla wydarzeń, 30 dni dla miejsc
    category_map: dict[str, str]  # kategoria źródła → nasz słownik (opcjonalne)

    def fetch(self, ctx: FetchContext) -> Iterable[RawPage]: ...
    def parse(self, page: RawPage) -> Iterable[RawEvent | RawVenue]: ...
```

```python
# data_service/models/raw.py – to, co adapter zwraca (wszystko poza url/title opcjonalne)
class RawEvent(BaseModel):
    source_event_id: str
    url: HttpUrl                  # wymagany – bez linku rekord odpada
    title: str
    start_date: date | None
    start_time: time | None       # None = brak danych (nie zgadujemy!)
    end_date: date | None
    end_time: time | None
    address: str | None
    venue_name: str | None        # podpowiedź do dopasowania Venue
    lat: float | None
    lng: float | None
    price_raw: str | None         # oryginalny tekst, parsuje pipeline
    category_raw: str | None
    audience_raw: str | None
    accessibility_raw: str | None
    description_short: str | None
```

`FetchContext` daje adapterowi gotowe narzędzia: klient HTTP z User-Agentem, limitem zapytań i cache, „dzisiejszą datę” i zakres dni do pobrania.
Adapter nie konfiguruje tego sam.

### Rejestracja: automatyczna

```python
# data_service/adapters/nck.py
@register
class NckAdapter(SourceAdapter):
    name = "nck"
    ...
```

Registry skanuje pakiet `adapters/` przy starcie. Scheduler, endpoint `/sources` i CLI (`python -m data_service run nck`) biorą listę z registry.
**Nigdzie nie ma ręcznej listy źródeł do aktualizowania.**

---

## 4. Struktura katalogów

```
services/data-service/                 # serwis danych (port 8001)
├── data_service/
│   ├── adapters/                      # 1 plik = 1 źródło (@register)
│   │   ├── base.py                    # kontrakt adaptera, RawPage, rejestr
│   │   ├── _drupal_jsonapi.py         # wspólna baza dla UG i NCK
│   │   └── ug.py, nck.py, jestemzgdanska.py, gak.py, gos.py, pg.py
│   ├── pipeline/
│   │   ├── normalize.py               # daty, ceny, kategorie, dostępność
│   │   ├── enrich.py                  # miejsca, geokodowanie, dzielnica
│   │   ├── dedup.py                   # duplikaty między źródłami
│   │   ├── ingest.py                  # wydarzenia dosyłane przez inne serwisy
│   │   └── run.py                     # adapter → … → baza, tylko Gdańsk
│   ├── data/                          # słownik kategorii, tabela miejsc, granice dzielnic
│   ├── models/                        # RawEvent (z adaptera), Event/Venue (kontrakt API)
│   ├── db.py, api.py, scheduler.py, parsing.py, geo.py
└── tests/                             # bez sieci, na zapisanych stronach (fixtures/)

services/mewa-backend/                 # Mewa API (port 8000)
├── mewa/
│   ├── app.py                         # aplikacja + proxy /events, /sources, /districts…
│   ├── datasource.py                  # JEDYNY dostęp do danych: klient HTTP serwisu danych
│   ├── contract.py                    # kopia modelu Event z serwisu danych
│   ├── planner.py, transit.py         # plan dnia, plan B, dojazd
│   ├── weather.py, auth.py, organizer.py, landmarks.py
└── tests/                             # atrapa serwisu danych, bez sieci
```

---

## 5. API serwisu danych (kontrakt dla innych serwisów)

| Endpoint | Opis |
|---|---|
| `GET /events` | `date` albo `from`/`to`; `category`, `source`, `free`, `max_price`, `include_unknown_price`, `indoor`, `q`, `lat`+`lng`, `radius_km`, `sort`, `limit`, `offset`; **`visibility`** (wiele, domyślnie `public`) |
| `GET /events/{id}` | szczegóły + pełne `sources[]`; też z `visibility` |
| `GET /venues`, `GET /venues/{id}` | miejsca (tabela ręczna + źródła miejsc) |
| `GET /districts` | dzielnice Gdańska z punktem środkowym |
| `GET /districts/locate?lat&lng` | dzielnica dla punktu, `null` = poza Gdańskiem |
| `POST /ingest/events` | dosłanie wydarzenia (nagłówek `X-Ingest-Key`), np. od organizatora |
| `GET /categories` | słownik kategorii (PL/EN/UK) |
| `GET /sources` | źródła i stan ostatniego pobrania |
| `POST /sources/{name}/refresh` | ręczne odświeżenie (np. przed demo) |
| `GET /health` | |

Specyfikacja OpenAPI generuje się automatycznie (`/openapi.json`). Inne serwisy generują z niej klienta albo typy.

**Stabilność kontraktu:** nowe pola dodajemy tylko jako opcjonalne. Słownik kategorii zmieniamy wyłącznie przez dodawanie nowych wartości, nigdy przez zmianę nazwy istniejących.

---

## 6. Dodanie nowego źródła: checklista

1. Utwórz `adapters/<nazwa>.py` z klasą `@register` i metodami `fetch` + `parse`.
2. Zapisz 1–2 przykładowe strony do `tests/fixtures/<nazwa>/` i napisz test parsera.
3. Jeśli źródło ma własne kategorie, uzupełnij `category_map` w adapterze.
4. *(Opcjonalnie)* jeśli wydarzenia odbywają się w nowych miejscach, dopisz je do `venues_manual.yaml`.
5. Dopisz wiersz w `docs/SOURCES.md`.
6. `python -m data_service run <nazwa>` → sprawdź `/sources` i `/events`.

**Nie zmieniasz:** API, schematu bazy, pipeline'u, planera, frontendu ani agenta.

---

## 7. Decyzje techniczne

- **Scraping w tle, API czyta tylko z bazy.** Awaria strony źródłowej nie psuje demo, bo serwujemy ostatnie dane.
- **Surowe odpowiedzi zapisane** (`raw_pages`) → można przeparsować bez ponownego pobierania i udowodnić pochodzenie danych.
- **Błąd jednego adaptera nie zatrzymuje pozostałych.** Zapisuje się w `source_runs` i widać go w `/sources`.
- **Snapshot bazy na demo** (`data/snapshot.sqlite`) jako awaryjne źródło danych.
- **Stack:** Python 3.11+, FastAPI, httpx, selectolax (lexbor), pydantic v2, SQLite, prosty scheduler na wątku. Playwright tylko w razie konieczności (na razie żadne źródło go nie wymaga).
- **Dwa serwisy, osobne środowiska Pythona.** Wspólny jest tylko kontrakt HTTP; Mewa nie importuje kodu serwisu danych (i odwrotnie).
