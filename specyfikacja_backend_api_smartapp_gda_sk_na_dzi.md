# Specyfikacja Backendu — SmartApp: Gdańsk na dziś
**Cel:** Zapewnienie deterministycznego API dla aplikacji webowej oraz asystenta głosowego **ElevenAgents (Mewa)**, które zwraca wyłącznie prawdziwe dane z bazy (zero halucynacji AI) i obsługuje rozmowy telefoniczne (Twilio) oraz interfejs WWW.

---

## 1. Krytyczne zasady biznesowe (Wymagania Hackathonu)

1. **Zero halucynacji (0 pkt za wymyślone dane):** Backend nigdy nie może zwracać wydarzeń wygenerowanych przez AI. Każdy rekord musi pochodzić ze zweryfikowanego źródła (min. 3 źródła: np. GAK, IKM, NCK, Trójmiasto.pl, UG, PG, WBP) i zawierać prawdziwy `source_url`.
2. **Brakujące dane = `"brak danych"` (lub `null`):** Jeśli źródło nie podaje ceny, godziny zakończenia lub informacji o udogodnieniach (winda, schody, pętla indukcyjna), nie wolno ich zgadywać — API ma jawnie zwrócić wartość `"brak danych"`.
3. **Niska latencja dla głosu (< 300 ms):** Endpointy wywoływane przez ElevenAgents muszą działać na gotowej bazie danych (SQLite / PostgreSQL / Supabase) — scraper działa w tle jako osobny skrypt, **nigdy** w trakcie zapytania HTTP od agenta.
4. **Okrojone payloady dla LLM:** Endpointy narzędziowe (`Tools`) zwracają maksymalnie **3–5 najlepiej dopasowanych wyników** ze skróconym opisem (bez surowego HTML-a), aby agent głosowy nie zacinał się na czytaniu zbyt długiego JSON-a.

---

## 2. Model danych (Baza wydarzeń i użytkowników)

### Tabela `events` (Zunifikowany format z wielu źródeł — wymóg B1)
```json
{
  "id": "evt_001",
  "title": "Poranny bieg nad Motławą — Gdańsk Biega",
  "category": "sport",
  "tags": ["bieganie", "ruch", "na zewnątrz", "dla początkujących"],
  "description_short": "Wspólny trening biegowy na dystansie 5 km w spokojnym tempie.",
  "start_time": "2026-12-01T17:30:00+01:00",
  "end_time": "2026-12-01T18:45:00+01:00",
  "district": "Śródmieście",
  "address": "ul. Chmielna 10, Gdańsk",
  "lat": 54.3475,
  "lon": 18.6552,
  "price_pln": 0,
  "price_label": "0 zł (wstęp wolny)",
  "is_indoor": false,
  "accessibility": {
    "wheelchair": "tak",
    "elevator": "nie dotyczy",
    "accessible_toilet": "brak danych",
    "hearing_loop": "brak danych",
    "notes": "Trasa płaska po utwardzonym bulwarze"
  },
  "source_name": "Trójmiasto.pl",
  "source_url": "https://trojmiasto.pl/sport/gdansk-biega-001"
}
```

### Tabela `users` oraz `user_schedules` (Terminarz web + telefon)
```json
{
  "user_id": "usr_krystyna",
  "pin_code": "4821",
  "phone_number": "+48500600700",
  "name": "Pani Krystyna",
  "preferences": {
    "no_transfers": true,
    "step_free": true,
    "language": "pl"
  },
  "schedule": [
    {
      "slot_id": "sch_99",
      "event_id": "evt_012",
      "title": "Spotkanie sąsiedzkie przy herbacie",
      "start_time": "2026-12-01T15:00:00+01:00",
      "end_time": "2026-12-01T16:30:00+01:00"
    }
  ]
}
```

---

## 3. Kontrakty API dla narzędzi ElevenAgents (Webhooks)

Wszystkie narzędzia dla agenta ElevenLabs przyjmują metodę `POST` z nagłówkiem `Content-Type: application/json` i zwracają status `200 OK`.

### Endpoint 1: `POST /api/tools/search-events`
Wyszukuje prawdziwe wydarzenia na podstawie intencji użytkownika (zarówno z kliknięć w UI, jak i z rozmowy głosowej).

#### Parametry wejściowe (Body JSON od ElevenAgents):
| Pole | Typ | Wymagane | Opis i dozwolone wartości |
| :--- | :--- | :---: | :--- |
| `query` | `string` | Nie | Słowo kluczowe z rozmowy, np. `"bieganie"`, `"jazz"`, `"warsztaty dla dzieci"` |
| `category` | `string` | Nie | Jedna z kategorii: `"sport"`, `"kultura"`, `"edukacja"`, `"kulinaria"`, `"muzyka"`, `"rodzina"` |
| `district` | `string` | Nie | Dzielnica Gdańska, np. `"Wrzeszcz"`, `"Zaspa"`, `"Orunia"`, `"Morena"`, `"Przymorze"`, `"Śródmieście"` |
| `time_from` | `string` | Nie | Godzina startu w formacie `HH:MM` (np. `"18:00"`) |
| `time_to` | `string` | Nie | Godzina końca w formacie `HH:MM` (np. `"22:00"`) |
| `max_budget` | `number` | Nie | Maksymalna cena w PLN (`0` oznacza wyłącznie darmowe wydarzenia) |
| `indoor_only` | `boolean` | Nie | `true`, jeśli pada deszcz lub użytkownik chce aktywność pod dachem (Plan B) |
| `accessible_only` | `boolean` | Nie | `true`, jeśli potrzebny brak barier (wózek, laska, brak schodów) |
| `limit` | `number` | Nie | Domyślnie `4` (nigdy nie zwracać więcej niż 5 dla głosu) |

#### Okrojona odpowiedź (Response JSON do ElevenAgents):
```json
{
  "status": "success",
  "weather_alert": "Prognozowany deszcz po 17:00 — jeśli chcesz, mogę pokazać tylko opcje pod dachem.",
  "total_found": 2,
  "events": [
    {
      "id": "evt_001",
      "title": "Poranny bieg nad Motławą — Gdańsk Biega",
      "when": "Dziś, 17:30 - 18:45",
      "where": "Śródmieście, ul. Chmielna 10",
      "price": "0 zł (wstęp wolny)",
      "indoor": false,
      "accessibility": "Trasa płaska; toaleta: brak danych",
      "source_url": "https://trojmiasto.pl/sport/gdansk-biega-001"
    }
  ]
}
```

---

### Endpoint 2: `POST /api/tools/plan-day`
Układa harmonogram całego dnia (wymóg C1) z uwzględnieniem kolejności godzinowej, przerw i szacowanego dojazdu/dojścia.

#### Parametry wejściowe (Body JSON):
```json
{
  "start_district": "Zaspa",
  "time_from": "12:00",
  "time_to": "20:00",
  "max_budget": 50,
  "interests": ["muzyka", "sport"],
  "indoor_only": false,
  "no_transfers": false,
  "modifier": "none"
}
```
*(Pole `modifier` obsługuje szybkie zmiany poleceniem głosowym lub przyciskiem: `"none"`, `"closer"` [coś bliżej], `"no_evening"` [bez wieczoru], `"rain_plan_b"` [zamiana na pod dachem]).*

#### Odpowiedź (Response JSON):
```json
{
  "status": "success",
  "total_cost_pln": 25,
  "weather_plan_b_active": false,
  "timeline": [
    {
      "step": 1,
      "type": "event",
      "time": "12:30 - 14:00",
      "event_id": "evt_044",
      "title": "Otwarte zajęcia ruchowe w parku",
      "where": "Zaspa, Park Jana Pawła II",
      "price": "0 zł",
      "indoor": false,
      "accessibility": "brak danych",
      "source_url": "https://gak.gda.pl/wydarzenia/044"
    },
    {
      "step": 2,
      "type": "transit",
      "time": "14:00 - 14:35",
      "summary": "Przejazd tramwajem linii 2 (bez przesiadek, 18 min) + 15 min przerwy",
      "transfers": 0
    },
    {
      "step": 3,
      "type": "event",
      "time": "15:00 - 17:00",
      "event_id": "evt_089",
      "title": "Warsztaty muzyczne i koncert kameralny",
      "where": "Wrzeszcz, ul. Wajdeloty 14",
      "price": "25 zł",
      "indoor": true,
      "accessibility": "wejście z poziomu ulicy, brak pętli indukcyjnej",
      "source_url": "https://ikm.gda.pl/wydarzenia/089"
    }
  ]
}
```

---

### Endpoint 3: `POST /api/tools/manage-schedule`
Obsługuje autoryzację użytkownika (po numerze telefonu `Caller ID` z Twilio lub 4-cyfrowym PIN-ie), sprawdzanie wolnych slotów oraz dopisywanie wydarzeń do kalendarza użytkownika w bazie.

#### Parametry wejściowe (Body JSON):
```json
{
  "action": "book",
  "user_pin": "4821",
  "caller_phone": "+48500600700",
  "event_id": "evt_001",
  "date": "2026-12-01"
}
```
*(Dozwolone wartości `action`: `"check_slots"` — zwraca zajęte i wolne godziny użytkownika; `"book"` — sprawdza kolizję godzinową i zapisuje wydarzenie w bazie).*

#### Odpowiedź przy `action: "check_slots"`:
```json
{
  "status": "success",
  "user_name": "Pani Krystyna",
  "busy_slots": [
    {
      "time": "15:00 - 16:30",
      "title": "Spotkanie sąsiedzkie przy herbacie"
    }
  ],
  "free_windows": ["12:00 - 15:00", "16:30 - 20:00"]
}
```

#### Odpowiedź przy `action: "book"` (gdy slot wolny vs gdy jest kolizja):
```json
{
  "status": "booked",
  "conflict": false,
  "user_name": "Pani Krystyna",
  "message": "Zapisano wydarzenie 'Poranny bieg nad Motławą' na godzinę 17:30 w Twoim terminarzu."
}
```
*(W przypadku nakładania się godzin backend zwraca `"status": "conflict"`, `"conflict": true` oraz komunikat: `"Masz już zaplanowane inne wydarzenie w tych godzinach (15:00 - 16:30). Czy zaproponować inną godzinę?"`).*

---

## 4. Przypadki użycia (End-to-End Scenarios)

### Przypadek 1: Użytkownik pyta o konkretny typ aktywności (np. „same wydarzenia biegowe”)
* **Kontekst:** Użytkownik mówi do mikrofonu lub przez telefon: *„Pokaż mi dzisiaj tylko jakieś wydarzenia biegowe za darmo”*.
* **Krok 1 (ElevenAgents → Backend):** Agent rozpoznaje intencję i wywołuje `POST /api/tools/search-events`:
  ```json
  {
    "query": "bieg",
    "category": "sport",
    "max_budget": 0,
    "limit": 3
  }
  ```
* **Krok 2 (Logika Backendu):**
  1. Filtruje tabelę `events` po `price_pln == 0` oraz dopasowaniu `query` (`"bieg"`, `"bieganie"`, `"biegowy"`) w polach `title`, `tags` i `description_short`.
  2. Jeśli w bazie jest **0 wyników** biegowych na dziś, backend zwraca `{"status": "empty", "events": [], "suggestion_note": "Brak wydarzeń ściśle biegowych na dziś, dostępne są inne bezpłatne zajęcia ruchowe (np. nordic walking)."}` — dzięki temu agent nie wymyśli fikcyjnego biegu.
  3. Jeśli są wyniki, zwraca maksymalnie 3 najwcześniejsze z pełnym `source_url`.

---

### Przypadek 2: Persona „Pani Krystyna” (68 lat, Orunia, telefon, bez przesiadek)
* **Kontekst:** Pani Krystyna dzwoni pod numer Twilio ze zwykłego telefonu. Pyta: *„Co mogę zrobić dziś po południu blisko Oruni, żeby nie przesiadać się w autobusach? Mój kod to 4821”*.
* **Krok 1 (Weryfikacja kalendarza):** Agent wywołuje `POST /api/tools/manage-schedule` z `{"action": "check_slots", "user_pin": "4821"}` i dowiaduje się, że Pani Krystyna ma wolne od `16:30`.
* **Krok 2 (Wyszukanie wydarzenia):** Agent wywołuje `POST /api/tools/search-events`:
  ```json
  {
    "district": "Orunia",
    "time_from": "16:30",
    "accessible_only": true,
    "limit": 3
  }
  ```
* **Krok 3 (Zapis do terminarza):** Pani Krystyna wybiera warsztaty w domu kultury na Oruni o `17:00`. Agent wywołuje `POST /api/tools/manage-schedule` z `{"action": "book", "user_pin": "4821", "event_id": "evt_022"}`.
* **Krok 4 (Synchronizacja z WWW):** Frontend odpytuje `GET /api/user/schedule?pin=4821` (lub nasłuchuje po WebSocket/pollingu co 2s) — nowy punkt natychmiast pojawia się na osi czasu i mapie w aplikacji.

---

### Przypadek 3: Persona „Rodzina Nowaków” (Morena, dzieci, wózek, pada deszcz — Plan B)
* **Kontekst:** Użytkownik wybiera w aplikacji kafelki `Rodzina i dzieci` + dzielnicę `Morena` + przełącznik `Bez barier (wózek)`.
* **Krok 1 (Sprawdzenie pogody przez Backend):** Backend odpytuje **Open-Meteo API** (`lat=54.3520, lon=18.6466`). Wykrywa opady deszczu (`precipitation_probability > 50%`).
* **Krok 2 (Automatyczny Plan B — wymóg C4):** Backend automatycznie wymusza filtr `is_indoor = true` oraz `accessibility.wheelchair == "tak"` (odrzuca wydarzenia plenerowe i miejsca ze schodami bez windy), a w odpowiedzi dodaje flagę `"weather_plan_b_active": true` z komunikatem o deszczu.

---

### Przypadek 4: Modyfikacja planu dnia w trakcie rozmowy („Coś bliżej” / „Bez wieczoru”)
* **Kontekst:** Użytkownik ma już wygenerowany plan od 12:00 do 21:00, ale mówi: *„Zmień ten plan, nie chcę wracać późno wieczorem”*.
* **Krok 1:** Agent wywołuje `POST /api/tools/plan-day` z parametrem `"modifier": "no_evening"` (lub zmienionym `"time_to": "18:00"`).
* **Krok 2:** Backend przelicza harmonogram na nowo, odrzuca wydarzenia kończące się po 18:00 i zwraca zaktualizowaną tablicę `timeline`.

---

## 5. Checklist wdrożeniowy dla Backend Developera

- [ ] **Baza danych (SQLite / Supabase):** Stworzenie tabel `events`, `users`, `user_schedules` + załadowanie min. 30–50 prawdziwych wydarzeń z Gdańska z min. 3 różnych źródeł (z linkami URL).
- [ ] **Pogoda (Open-Meteo):** Prosty wrapper z cache na 30 min (`GET https://api.open-meteo.com/v1/forecast?latitude=54.3520&longitude=18.6466&hourly=precipitation_probability,weather_code`).
- [ ] **Routing / Dystans:** Wyliczanie odległości Haversine + czas dojścia/przejazdu (Google Routes API `TRANSIT` lub OpenRouteService + heurystyka przesiadek).
- [ ] **Endpointy `/api/tools/*`:** Wdrożenie `search-events`, `plan-day` oraz `manage-schedule` z walidacją braku halucynacji (`"brak danych"` dla pustych pól).
- [ ] **Endpoint dla Frontendu:** `GET /api/user/schedule` umożliwiający podgląd na żywo zmian wprowadzonych przez telefon podczas prezentacji przed jury.