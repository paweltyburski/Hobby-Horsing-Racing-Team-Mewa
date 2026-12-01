# Narzędzia agenta ElevenLabs (Mewa) – konfiguracja

Backend: **Mewa API** (`services/mewa-backend`), endpointy `POST /api/tools/*`.
Kontrakt i scenariusze: [`specyfikacja_backend_api_smartapp_gda_sk_na_dzi.md`](../specyfikacja_backend_api_smartapp_gda_sk_na_dzi.md).

## Zanim zaczniesz

- **Telefon (Twilio) wymaga narzędzi serwerowych (webhook).** Narzędzia klienckie z przeglądarki (`clientTools` we froncie) w rozmowie telefonicznej nie działają.
- Webhook musi być dostępny **publicznie przez HTTPS**. Na demo wystarczy tunel do portu 8000, np. `cloudflared tunnel --url http://localhost:8000` albo `ngrok http 8000`. Adres z tunelu wpisujecie jako `BASE_URL` poniżej.
- Narzędzia zawsze odpowiadają `200 OK`. O wyniku mówi pole `status`: `success`, `empty`, `error`, `unauthorized`, `booked`, `conflict`, `already_booked`, `cancelled`.
- Odpowiedzi są krótkie: najwyżej 5 wydarzeń, bez HTML-a. Czas odpowiedzi na żywych danych: ~0,2 s.

## Tunel dla ElevenLabs

Przy działającym backendzie (`./scripts/dev.sh`) w osobnym terminalu:

```bash
./scripts/tunnel.sh
```

Skrypt stawia tunel Cloudflare (`cloudflared`, a bez niego `npx cloudflared`) do `http://localhost:8000` i wypisuje adres `https://….trycloudflare.com` (to `BASE_URL`) oraz pełne adresy trzech narzędzi. Ctrl+C kończy tunel. Adres zmienia się przy każdym restarcie tunelu – trzeba go wtedy podmienić w panelu agenta i opublikować. Tunel wystawia publicznie całe Mewa API; serwis danych zostaje lokalnie (127.0.0.1:8001).

## Wskazówki do promptu agenta

```
Mówisz wyłącznie o wydarzeniach zwróconych przez narzędzia. Nigdy nie wymyślaj wydarzeń, cen, godzin ani udogodnień.
Gdy pole ma wartość "brak danych", powiedz wprost, że źródło tego nie podaje.
Gdy narzędzie zwróci status "empty", przeczytaj suggestion_note i zaproponuj alternatives – nie wymyślaj innych.
Gdy jest weather_alert, powiedz o nim i zaproponuj opcje pod dachem (indoor_only / modifier "rain_plan_b").
Przy rozmowie telefonicznej użytkownik jest rozpoznawany po numerze automatycznie. Gdy narzędzie zwróci "unauthorized", poproś o 4-cyfrowy kod (user_pin).
Kod PIN bierz wyłącznie z wypowiedzi użytkownika. Nigdy nie podawaj ani nie zgaduj kodu sam.
Przy zapisie (book) używaj dokładnie id wydarzenia z ostatniego wyniku narzędzia.
Przed zapisem (action "book") sprawdź wolne godziny (action "check_slots"). Przy statusie "conflict" zaproponuj inną godzinę.
```

## Narzędzie 1: `search_events`

- **Metoda / URL:** `POST {BASE_URL}/api/tools/search-events`
- **Opis dla agenta:** Wyszukuje prawdziwe wydarzenia w Gdańsku. Używaj, gdy użytkownik pyta, co może dziś robić, szuka konkretnego typu aktywności, dzielnicy, godziny albo budżetu. Zwraca maks. 5 propozycji z linkiem do źródła.

```json
{
  "type": "object",
  "properties": {
    "query": {"type": "string", "description": "Słowo kluczowe z rozmowy, np. bieganie, jazz, warsztaty dla dzieci"},
    "category": {"type": "string", "enum": ["sport", "kultura", "edukacja", "kulinaria", "muzyka", "rodzina"], "description": "Kategoria aktywności"},
    "district": {"type": "string", "description": "Dzielnica Gdańska, np. Wrzeszcz, Zaspa, Orunia, Morena, Przymorze, Śródmieście"},
    "time_from": {"type": "string", "description": "Najwcześniejsza godzina rozpoczęcia, HH:MM"},
    "time_to": {"type": "string", "description": "Najpóźniejsza godzina rozpoczęcia, HH:MM"},
    "max_budget": {"type": "number", "description": "Maksymalna cena w zł; 0 = tylko bezpłatne"},
    "indoor_only": {"type": "boolean", "description": "Tylko pod dachem (deszcz, plan B)"},
    "accessible_only": {"type": "boolean", "description": "Osoba potrzebuje miejsc bez barier (wózek, laska, bez schodów)"},
    "limit": {"type": "number", "description": "Ile propozycji (domyślnie 4, maks. 5)"},
    "date": {"type": "string", "description": "Dzień RRRR-MM-DD; domyślnie dziś"}
  }
}
```

Odpowiedź (skrót): `status`, `weather_alert`, `total_found`, `events[]` z polami `id`, `title`, `when`, `where`, `price`, `indoor`, `accessibility`, `source_url`. Przy `empty`: `suggestion_note` i `alternatives[]`. Przy `accessible_only`: `accessibility_note`, gdy część propozycji nie ma potwierdzonej dostępności (najpierw idą potwierdzone, potem „brak danych”).

## Narzędzie 2: `plan_day`

- **Metoda / URL:** `POST {BASE_URL}/api/tools/plan-day`
- **Opis dla agenta:** Układa plan całego dnia: kolejność wydarzeń bez nakładania się, dojazd, przerwy, koszt. Przy deszczu sam przechodzi na plan B (pod dachem). Użyj ponownie z `modifier`, gdy użytkownik chce zmiany („coś bliżej”, „bez wieczoru”, „pod dachem”).

```json
{
  "type": "object",
  "properties": {
    "start_district": {"type": "string", "description": "Skąd rusza użytkownik: dzielnica Gdańska"},
    "time_from": {"type": "string", "description": "Początek wolnego czasu HH:MM, np. 12:00"},
    "time_to": {"type": "string", "description": "Koniec wolnego czasu HH:MM, np. 20:00"},
    "max_budget": {"type": "number", "description": "Budżet w zł na cały dzień (z biletami)"},
    "interests": {"type": "array", "items": {"type": "string"}, "description": "Np. muzyka, sport, kultura, edukacja, kulinaria, rodzina"},
    "indoor_only": {"type": "boolean", "description": "Tylko pod dachem"},
    "accessible_only": {"type": "boolean", "description": "Pierwszeństwo dla miejsc bez barier"},
    "no_transfers": {"type": "boolean", "description": "Dojazdy bez przesiadek"},
    "modifier": {"type": "string", "enum": ["none", "closer", "no_evening", "rain_plan_b"], "description": "Zmiana planu: closer = coś bliżej, no_evening = bez wieczoru (do 18:00), rain_plan_b = pod dachem"},
    "date": {"type": "string", "description": "Dzień RRRR-MM-DD; domyślnie dziś"},
    "user_pin": {"type": "string", "description": "4-cyfrowy kod użytkownika, tylko jeśli podał go w tej rozmowie. Nigdy nie zgaduj. Backend bierze z konta dzielnicę i preferencje (bez przesiadek, bez barier)"},
    "caller_phone": "zmienna dynamiczna {{system__caller_id}}, nie podpowiedź LLM (zob. „Logowanie numerem dzwoniącego”)"
  }
}
```

Odpowiedź (skrót): `status`, `start`, `total_cost_pln`, `weather_plan_b_active`, `weather_alert`, `summary` (jedno zdanie do przeczytania), `timeline[]` z krokami `event` / `transit` / `break`, `warnings[]`.

Dojazd w rozmowie to **szacunek** (`"estimated": true`, `"transfers": "brak danych"`), żeby odpowiedź była szybka. Przy `no_transfers` połączenia są sprawdzane w prawdziwym rozkładzie (Transitous), co trwa dłużej (~1–3 s).

## Narzędzie 3: `manage_schedule`

- **Metoda / URL:** `POST {BASE_URL}/api/tools/manage-schedule`
- **Opis dla agenta:** Terminarz użytkownika. `check_slots`: zajęte i wolne godziny w danym dniu. `book`: zapis wydarzenia (sprawdza kolizje). `cancel`: usunięcie wpisu. Użytkownika rozpoznaje 4-cyfrowy kod albo numer telefonu dzwoniącego.

```json
{
  "type": "object",
  "required": ["action"],
  "properties": {
    "action": {"type": "string", "enum": ["check_slots", "book", "cancel"]},
    "user_pin": {"type": "string", "description": "4-cyfrowy kod PIN dokładnie taki, jak podał użytkownik w tej rozmowie. Jeśli go nie podał, pomiń to pole i zapytaj o kod. Nigdy nie zgaduj ani nie używaj przykładowych kodów."},
    "caller_phone": "zmienna dynamiczna {{system__caller_id}}, nie podpowiedź LLM (zob. „Logowanie numerem dzwoniącego”)",
    "event_id": {"type": "string", "description": "Dokładna wartość pola id (w plan_day: event_id) z ostatniego wyniku search_events lub plan_day. Skopiuj ją bez zmian, nigdy jej nie twórz. Wymagane przy book."},
    "slot_id": {"type": "string", "description": "id wpisu z check_slots (dla cancel)"},
    "date": {"type": "string", "description": "Dzień RRRR-MM-DD; domyślnie dziś"}
  }
}
```

Odpowiedzi: `check_slots` → `user_name`, `busy_slots[]`, `free_windows[]`; `book` → `booked` z `message` albo `conflict` z komunikatem o kolizji; brak użytkownika → `unauthorized`.

## Logowanie numerem dzwoniącego

Backend rozpoznaje użytkownika najpierw po `user_pin`, a gdy go nie ma, po `caller_phone` (`UserStore.find`; numer jest normalizowany, więc `+48500600700` i `500 600 700` to ten sam numer). Po stronie backendu nic nie trzeba zmieniać.

W panelu ElevenLabs pole `caller_phone` w `manage_schedule` i `plan_day` ustawiamy jako **Zmienna dynamiczna** `{{system__caller_id}}`, a nie jako „Podpowiedź LLM”:

- numer pochodzi wtedy z połączenia Twilio, a nie z rozmowy, więc nikt nie zaloguje się na cudze konto, mówiąc „mój numer to …”,
- przy rozmowie z przeglądarki numeru nie ma i agent prosi o PIN (status `unauthorized`).

W „Edytuj jako JSON” panel zapisuje taką właściwość tak:

```json
{"id": "caller_phone", "type": "string", "value_type": "dynamic_variable", "dynamic_variable": "system__caller_id", "description": "", "required": false}
```

Żeby na demo zadzwonić i zostać rozpoznanym, prawdziwy numer, z którego dzwonicie, musi być przypisany do konta. Numery w kontach demo poniżej są fikcyjne. Konto z numerem zakłada `POST /api/users` (bez zmian w kodzie):

```bash
curl -X POST {BASE_URL}/api/users -H "Content-Type: application/json" \
  -d '{"name": "Demo", "pin": "1111", "phone_number": "+48XXXXXXXXX"}'
```

Prawdziwego numeru nie commitujcie do repozytorium (np. do kont demo w `users.py`).

## Format JSON w panelu ElevenLabs

Schematy powyżej to zwykły JSON Schema. Edytor „Edytuj jako JSON” w panelu używa innego formatu: `properties` jest **listą** obiektów z polem `id`, a każdy ma `value_type` (`llm_prompt`, `dynamic_variable` albo `constant_value`). Pole tablicowe (`interests`) ma `items` bez `id`. Najprościej dodać parametry w formularzu albo wkleić listę w tym formacie i przełączyć na formularz: jeśli panel nie chce się przełączyć, format jest błędny.

## Konta demo (dane fikcyjne)

| Persona | PIN | Telefon (testowy) | Preferencje |
|---|---|---|---|
| Pani Krystyna | 4821 | +48500600700 | Orunia, bez przesiadek, bez barier |
| Kuba | 1357 | – | Wrzeszcz |
| Rodzina Nowaków | 2468 | – | Morena, bez barier (wózek) |
| Olena | 3690 | – | Przymorze, język: uk |

Nowe konto: `POST /api/users` z `{"name", "pin" (4 cyfry), "phone_number"?, "preferences"?}`.

## Podgląd na żywo w aplikacji

`GET /api/user/schedule?pin=4821&date=RRRR-MM-DD` zwraca terminarz (z `event_id`, godzinami, współrzędnymi i `source_url`). Frontend może odpytywać co 2–3 s, żeby zapis zrobiony przez telefon od razu pojawił się na mapie i osi czasu.
