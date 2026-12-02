# data-service

Serwis danych „Gdańsk na dziś”. Pobiera wydarzenia i miejsca z prawdziwych źródeł, sprowadza je do wspólnego formatu i udostępnia przez REST.
Nie wie nic o użytkownikach: korzysta z niego Mewa API (`services/mewa-backend`), a frontend rozmawia tylko z Mewą. Najprościej uruchomić oba serwisy razem: `./scripts/dev.sh` w głównym katalogu.
Architektura: [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md). Model danych: [`docs/DATA_MODEL.md`](../../docs/DATA_MODEL.md). Źródła: [`docs/SOURCES.md`](../../docs/SOURCES.md).

## Uruchomienie

```bash
cd services/data-service
python -m venv .venv
.venv/Scripts/activate          # Windows (Git Bash: source .venv/Scripts/activate)
# source .venv/bin/activate     # Linux/macOS
pip install -e ".[dev]"
cp .env.example .env

python -m data_service run          # pobierz wszystkie źródła
python -m data_service run ug       # albo jedno
python -m data_service sources      # stan źródeł
python -m data_service serve        # API na http://127.0.0.1:8001  (dokumentacja: /docs)
pytest                              # testy (bez sieci, na fixtures)
```

Z `SCHEDULER_ENABLED=true` serwer sam odświeża źródła w tle (co `refresh_every` każdego adaptera).

## API

| Endpoint | Opis |
|---|---|
| `GET /events` | `date` (domyślnie dziś) albo `from`/`to`; `category` (wiele), `source`, `free`, `max_price`, `include_unknown_price`, `indoor`, `q`, `lat`+`lng`, `radius_km`, `sort=start\|distance`, `limit`, `offset`, `visibility` (wiele; domyślnie tylko `public`) |
| `GET /events/{id}` | szczegóły wydarzenia (też z `visibility`) |
| `GET /districts` | dzielnice Gdańska z punktem środkowym |
| `GET /districts/locate?lat=&lng=` | dzielnica dla punktu (`null` = poza Gdańskiem) |
| `POST /ingest/events` | dosłanie wydarzenia przez inny serwis (nagłówek `X-Ingest-Key` = `INGEST_KEY`); przechodzi ten sam pipeline co dane z adapterów |
| `GET /venues` | `type`, `indoor`, `lat`+`lng`, `radius_km` |
| `GET /venues/{id}` | |
| `GET /categories` | słownik kategorii (PL/EN/UK) |
| `GET /sources` | źródła i stan ostatniego pobrania |
| `POST /sources/{name}/refresh` | ręczne odświeżenie źródła |
| `GET /health` | |

Pełny kontrakt: `/openapi.json` albo `/docs`.
**`null` w dowolnym polu = brak danych w źródle.** Każde wydarzenie ma co najmniej jeden link w `sources[]`.

Przykład:
```
GET /events?date=2026-12-04&lat=54.3735&lng=18.612&radius_km=5&max_price=20&sort=distance
```

## Dodanie nowego źródła

1. Utwórz `data_service/adapters/<nazwa>.py`: klasa dziedzicząca po `SourceAdapter` (albo `DrupalJsonApiAdapter`), oznaczona `@register`, z metodami `fetch()` i `parse()` zwracającymi `RawEvent`/`RawVenue`.
2. Zapisz przykładową odpowiedź do `tests/fixtures/<nazwa>/` i dodaj `tests/adapters/test_<nazwa>.py`.
3. Jeśli źródło ma własne kategorie, uzupełnij `category_map` w adapterze.
4. Opcjonalnie dodaj miejsca do `data_service/data/venues_manual.yaml`.
5. `python -m data_service run <nazwa>` i sprawdź `/sources`.

Nie trzeba nic zmieniać w API, bazie, pipeline ani w innych serwisach. Wzór: `adapters/ug.py`.

## Źródła

| Nazwa | Źródło | Metoda |
|---|---|---|
| `ug` | [Uniwersytet Gdański – wydarzenia](https://ug.edu.pl/news/pl/events) | Drupal JSON:API |
| `nck` | [Nadbałtyckie Centrum Kultury](https://nck.org.pl/pl/kalendarium) | Drupal JSON:API + linie „Termin/Wstęp/Udogodnienia” z treści |
| `jestemzgdanska` | [Jestem z Gdańska](https://jestemzgdanska.pl/pl/wydarzenia) | HTML: lista dnia (POST formularza) + filtry strony (bezpłatne, pod dachem, dostępne, dla dzieci…) + szczegóły na 2 najbliższe dni |
| `gak` | [Gdański Archipelag Kultury](https://gak.gda.pl/kalendarz-wydarzen/) | HTML (WordPress): lista miesiąca `?msc=MM-RRRR` (terminy, kategoria z klasy CSS) + strona wydarzenia (godzina, wstęp, adres, dla kogo, sekcja „Dostępność”); bez kategorii `online` |
| `pg` | [Politechnika Gdańska – wydarzenia](https://pg.edu.pl/wydarzenia) | HTML (Drupal 11): lista `?field_start_date_value=` (30 dni wstecz, stronicowanie) + strona wydarzenia (daty z `<time>`, godziny, linie „Miejsce/Lokalizacja/Organizator” z treści); JSON-LD pomijany |
| `manual` | `data/venues_manual.yaml` | tabela 32 miejsc: adres, pod dachem, dostępność z deklaracji dostępności (każdy fakt z cytatem i linkiem); uzupełnia puste pola wydarzeń |

Geokodowanie (opcjonalne, `GEOCODER=nominatim`): © OpenStreetMap contributors, Nominatim.
