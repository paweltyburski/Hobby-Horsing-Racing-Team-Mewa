# mewa-backend

Mewa API: backend, z którym rozmawia aplikacja (web, iOS, Android) i asystent głosowy. Port **8000**.

Odpowiada za wszystko, co dotyczy użytkownika:
- **plan dnia** z dojazdem i planem B na deszcz (`/plan`, `/plan/{id}/change`),
- **dojazd** komunikacją ZTM (Transitous) i **pogodę** (Open-Meteo, `/weather`),
- **konto** i weryfikację statusu studenta (`/auth/...`), czyli kto widzi które wydarzenia,
- **formularz organizatora** (`/organizer/events`),
- punkty orientacyjne na mapę (`/landmarks`),
- **narzędzia asystenta głosowego** ElevenLabs (`/api/tools/search-events`, `/api/tools/plan-day`, `/api/tools/manage-schedule`) i **terminarz** użytkowników z PIN-em (`/api/user/schedule`, `/api/users`); konfiguracja agenta: [`docs/ELEVENLABS_TOOLS.md`](../../docs/ELEVENLABS_TOOLS.md).

Wydarzenia bierze **wyłącznie** z serwisu danych (`services/data-service`, port 8001) przez HTTP (`mewa/datasource.py`). Nie ma własnej bazy wydarzeń.

## Uruchomienie

Najprościej oba serwisy naraz, z głównego katalogu: `./scripts/setup.sh`, potem `./scripts/dev.sh`.

Ręcznie (serwis danych musi działać na `DATA_SERVICE_URL`):

```bash
cd services/mewa-backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv/Scripts/activate
pip install -e ".[dev]"
cp .env.example .env
python -m mewa                  # http://localhost:8000/docs
python -m mewa --host 0.0.0.0   # dla telefonów w sieci Wi-Fi
pytest                          # testy (atrapa serwisu danych, bez sieci)
```

## Jak Mewa korzysta z serwisu danych

| Mewa | Serwis danych |
|---|---|
| `GET /events` (te same parametry) | `GET /events` + `visibility` wynikające z konta użytkownika (`Viewer.allowed()`) |
| `GET /events/{id}`, `/sources`, `/categories`, `/venues`, `/districts` | to samo, przekazane 1:1 |
| `POST /plan` | `GET /events` dla dnia planu, `GET /districts`, `GET /districts/locate` |
| `POST /organizer/events` | `POST /ingest/events` (klucz `INGEST_KEY`); serwis danych przepuszcza rekord przez swój pipeline |

Klient nie może sam poprosić o wydarzenia „tylko dla studentów”: Mewa nadpisuje parametr `visibility` na podstawie tokenu.

Gdy serwis danych nie odpowiada, Mewa zwraca `502`, a `/health` pokazuje `"data_service": "unreachable"`.

## Konfiguracja (`.env`)

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `DATA_SERVICE_URL` | `http://127.0.0.1:8001` | adres serwisu danych |
| `INGEST_KEY` | `dev-ingest-key` | musi być taki sam jak w serwisie danych |
| `ORGANIZER_KEY` | `demo` | klucz organizatora w aplikacji |
| `AUTH_SECRET` | (deweloperski) | podpis tokenów kont |
| `AUTH_DEMO_CODES` | `true` | kod weryfikacyjny studenta pokazywany w aplikacji zamiast maila |
| `MEWA_DB_PATH` | `var/mewa.sqlite` | baza użytkowników i terminarzy (persony demo zakładane przy starcie) |
