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
Do terminarza potrzebny jest 4-cyfrowy kod (user_pin). Przy rozmowie telefonicznej najpierw spróbuj z numerem dzwoniącego.
Przed zapisem (action "book") sprawdź wolne godziny (action "check_slots"). Przy statusie "conflict" zaproponuj inną godzinę.
Profil konta zna tylko stałe rzeczy: dzielnicę, zainteresowania, „bez barier”, „bez przesiadek” i ulgę. Budżetu, godzin ani „pod dachem” w profilu nie ma.
Zanim ułożysz plan dnia (plan_day), zapytaj, w jakich godzinach rozmówca ma czas i czy ma budżet, jeśli sam tego nie powiedział. Nie zakładaj budżetu ani godzin. Gdy nie chce podać budżetu, nie wysyłaj max_budget.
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
- **Opis dla agenta:** Układa plan całego dnia: kolejność wydarzeń bez nakładania się, dojazd, przerwy, koszt. Przy deszczu sam przechodzi na plan B (pod dachem). Użyj ponownie z `modifier`, gdy użytkownik chce zmiany („coś bliżej”, „bez wieczoru”, „pod dachem”). Godziny (`time_from`, `time_to`) i budżet (`max_budget`) podaj z rozmowy; jeśli rozmówca ich nie powiedział, najpierw zapytaj. Konto ich nie uzupełnia.

```json
{
  "type": "object",
  "properties": {
    "start_district": {"type": "string", "description": "Skąd rusza użytkownik: dzielnica Gdańska"},
    "time_from": {"type": "string", "description": "Początek wolnego czasu HH:MM, np. 12:00. Zapytaj rozmówcę; bez podania 12:00"},
    "time_to": {"type": "string", "description": "Koniec wolnego czasu HH:MM, np. 20:00. Zapytaj rozmówcę; bez podania 20:00"},
    "max_budget": {"type": "number", "description": "Budżet w zł na cały dzień (z biletami), tylko gdy rozmówca go podał; brak = bez limitu"},
    "interests": {"type": "array", "items": {"type": "string"}, "description": "Np. muzyka, sport, kultura, edukacja, kulinaria, rodzina"},
    "indoor_only": {"type": "boolean", "description": "Tylko pod dachem"},
    "accessible_only": {"type": "boolean", "description": "Pierwszeństwo dla miejsc bez barier"},
    "no_transfers": {"type": "boolean", "description": "Dojazdy bez przesiadek"},
    "modifier": {"type": "string", "enum": ["none", "closer", "no_evening", "rain_plan_b"], "description": "Zmiana planu: closer = coś bliżej, no_evening = bez wieczoru (do 18:00), rain_plan_b = pod dachem"},
    "date": {"type": "string", "description": "Dzień RRRR-MM-DD; domyślnie dziś"},
    "user_pin": {"type": "string", "description": "Kod użytkownika: bierze z konta dzielnicę, zainteresowania, bez barier, bez przesiadek i ulgę (też ze statusu studenta)"},
    "caller_phone": {"type": "string", "description": "Numer dzwoniącego (telefon)"}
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
    "user_pin": {"type": "string", "description": "4-cyfrowy kod użytkownika"},
    "caller_phone": {"type": "string", "description": "Numer dzwoniącego; w rozmowie telefonicznej ustaw na zmienną systemową z numerem (np. {{system__caller_id}})"},
    "event_id": {"type": "string", "description": "id wydarzenia z search_events albo plan_day (dla book / cancel)"},
    "slot_id": {"type": "string", "description": "id wpisu z check_slots (dla cancel)"},
    "date": {"type": "string", "description": "Dzień RRRR-MM-DD; domyślnie dziś"}
  }
}
```

Odpowiedzi: `check_slots` → `user_name`, `busy_slots[]`, `free_windows[]`; `book` → `booked` z `message` albo `conflict` z komunikatem o kolizji; brak użytkownika → `unauthorized`.

Nazwa zmiennej z numerem dzwoniącego zależy od integracji telefonicznej w ElevenLabs; sprawdźcie w panelu agenta listę zmiennych systemowych.

## Konta demo (dane fikcyjne)

| Persona | PIN | Telefon (testowy) | Preferencje |
|---|---|---|---|
| Pani Krystyna | 4821 | +48500600700 | Orunia - Święty Wojciech - Lipce, bez przesiadek, bez barier, ulga |
| Kuba | 1357 | – | Wrzeszcz Górny, ulga |
| Rodzina Nowaków | 2468 | – | Piecki-Migowo (Morena), bez barier (wózek) |
| Olena | 3690 | – | Przymorze Wielkie, język: uk |

Nowe konto: `POST /api/users` z `{"name", "pin" (4 cyfry), "phone_number"?, "preferences"?}`.

To te same konta co w aplikacji (e-mail i hasło, zob. [`ACCOUNTS.md`](ACCOUNTS.md)). Z profilu `plan_day` bierze tylko stałe rzeczy: dzielnicę startu (gdy rozmówca jej nie podał), zainteresowania (gdy ich nie podał), „bez barier”, „bez przesiadek” i ulgę na bilet (`reduced_ticket` z profilu albo status studenta). Budżetu, godzin i „pod dachem” profil nie zawiera; przychodzą wyłącznie z rozmowy.

## Podgląd na żywo w aplikacji

`GET /api/user/schedule?pin=4821&date=RRRR-MM-DD` zwraca terminarz (z `event_id`, godzinami, współrzędnymi i `source_url`). Frontend może odpytywać co 2–3 s, żeby zapis zrobiony przez telefon od razu pojawił się na mapie i osi czasu.
