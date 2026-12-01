# Architektura – serwis danych („data-service”)

Cel: **dodanie nowego źródła = jeden nowy plik adaptera + test.**
Zero zmian w API, w bazie i w innych serwisach (planer, frontend, agent głosowy).

Model danych i ograniczenia: [DATA_MODEL.md](DATA_MODEL.md). Źródła: [SOURCES.md](SOURCES.md).

---

## 1. Podział na serwisy (monorepo)

```
                         ┌───────────────────────────────────────────────┐
                         │              data-service (MY)                │
  Strony źródłowe        │                                               │
  ───────────────        │  ┌──────────┐   ┌────────────────────────┐    │
  UG, NCK (JSON:API) ───►│  │ Adaptery │──►│ Pipeline (wspólny)     │    │
  Jestem z Gdańska ─────►│  │ 1 plik = │   │ normalizacja → wzbog.  │    │
  GAK, IKM, WBP (HTML) ─►│  │ 1 źródło │   │ → deduplikacja → zapis │    │
  KML, CKAN (miejsca) ──►│  └──────────┘   └───────────┬────────────┘    │
                         │       ▲ scheduler (cron)    ▼                 │
                         │       │              ┌────────────┐           │
                         │                      │  SQLite    │           │
                         │                      │ raw/events/│           │
                         │                      │ venues     │           │
                         │                      └─────┬──────┘           │
                         │                            ▼                  │
                         │                 ┌─────────────────────┐       │
                         │                 │ REST API (FastAPI)  │       │
                         │                 │ /events /venues     │       │
                         │                 │ /sources /health    │       │
                         │                 └──────────┬──────────┘       │
                         └────────────────────────────┼──────────────────┘
                                                      │  kontrakt: OpenAPI
                         ┌────────────────────────────┼────────────────┐
                         ▼                            ▼                ▼
                  ┌─────────────┐            ┌───────────────┐   ┌────────────┐
                  │  planner    │◄───────────│  frontend     │   │ agent      │
                  │ (plan dnia, │            │ (lista, mapa, │   │ ElevenLabs │
                  │  dojazd,    │───────────►│  plan dnia)   │   │ (narzędzia)│
                  │  pogoda)    │            └───────────────┘   └─────┬──────┘
                  └──────▲──────┘                                      │
                         └─────────────────────────────────────────────┘
```

**Zasada:** inne serwisy znają tylko **kontrakt REST** (`Event`, `Venue`, słownik kategorii).
Nie wiedzą, ile jest źródeł ani skąd pochodzą dane. Pole `sources[]` to dla nich zwykła lista linków.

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
services/data-service/
├── data_service/
│   ├── adapters/
│   │   ├── base.py              # Protocol, RawEvent/RawVenue, @register
│   │   ├── _drupal_jsonapi.py   # wspólna baza dla UG i NCK
│   │   ├── ug.py
│   │   ├── nck.py
│   │   ├── jestemzgdanska.py
│   │   ├── ikm.py
│   │   ├── gak.py
│   │   ├── wbp.py
│   │   ├── domy_sasiedzkie.py   # kind = "venues"
│   │   └── kluby_sportowe.py    # kind = "venues"
│   ├── pipeline/
│   │   ├── normalize.py         # daty, ceny, kategorie
│   │   ├── enrich.py            # geokodowanie, dzielnice, venue match
│   │   ├── dedup.py
│   │   └── run.py               # orkiestracja: adapter → … → DB
│   ├── data/
│   │   ├── categories.yaml      # nasz słownik kategorii
│   │   └── venues_manual.yaml   # ręczna tabela miejsc (dostępność, indoor, godziny)
│   ├── db.py                    # SQLite + schemat
│   ├── api.py                   # FastAPI
│   └── scheduler.py
├── tests/
│   ├── fixtures/<source>/…      # zapisane HTML/JSON
│   └── adapters/test_<source>.py
├── pyproject.toml
├── .env.example
└── README.md
```

---

## 5. API (kontrakt dla innych serwisów)

| Endpoint | Opis |
|---|---|
| `GET /events` | filtry: `date`, `from`, `to`, `category`, `free`, `max_price`, `indoor`, `accessible`, `near=lat,lng`, `radius_km`, `district`, `q` |
| `GET /events/{id}` | szczegóły + pełne `sources[]` |
| `GET /venues` | filtry: `type`, `near`, `radius_km`, `open_at=ISO`, `indoor`, `accessible` |
| `GET /venues/{id}` | |
| `GET /categories` | słownik kategorii (z `categories.yaml`) |
| `GET /sources` | lista z registry + ostatni run: czas, liczba rekordów, błąd |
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
- **Stack:** Python 3.11+, FastAPI, httpx, selectolax, pydantic v2, SQLite, APScheduler. Playwright tylko w razie konieczności (na razie żadne źródło go nie wymaga).
