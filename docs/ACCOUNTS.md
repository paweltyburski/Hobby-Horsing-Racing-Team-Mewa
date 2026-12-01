# Konto użytkownika – API dla frontendu

Backend: Mewa API (`services/mewa-backend`, moduł `accounts.py`). Konto jest **opcjonalne**: bez logowania aplikacja działa jak dotąd (wydarzenia publiczne).

Jedno konto obsługuje aplikację i agenta telefonicznego:
- **aplikacja:** e-mail i hasło,
- **telefon:** 4-cyfrowy PIN albo numer dzwoniącego.

Preferencje ustawione w profilu działają też w rozmowie telefonicznej (dzielnica, bez barier, bez przesiadek, zainteresowania, budżet, bilet ulgowy).

## Logowanie

Token z odpowiedzi wysyłamy w nagłówku `Authorization: Bearer <token>`, tak jak dotychczasowy token studenta (`auth.token` w `api.ts`). Token jest ważny 7 dni. Zmiana albo reset hasła unieważnia wszystkie wcześniejsze tokeny, czyli wylogowuje wszystkie urządzenia.

| Metoda | Ścieżka | Body | Odpowiedź |
|---|---|---|---|
| POST | `/auth/register` | `{email, password (min. 8), name, preferences?}` | `201 {token, user, viewer}` |
| POST | `/auth/login` | `{email, password}` | `{token, user, viewer}`; `401` zły e-mail/hasło; `429` po 10 błędnych próbach (15 min) |
| POST | `/auth/password/forgot` | `{email}` | `{sent, message, demo_reset_token}`. Odpowiedź jest zawsze taka sama, więc nie zdradza, czy konto istnieje. |
| POST | `/auth/password/reset` | `{token, new_password}` | `{token, user, viewer}` (od razu zalogowany); `400` zły albo wygasły token (30 min, jednorazowy) |
| GET | `/auth/me` | – | `Viewer` (jak dotąd), a przy koncie dodatkowo `user_id` i `name` |

**Reset hasła w trybie demo.** Maili nie wysyłamy. Token, który normalnie przyszedłby w linku, wraca w `demo_reset_token`. Aplikacja może pokazać „Tryb demo: link do zmiany hasła” i od razu przejść do formularza nowego hasła z tym tokenem. To ten sam wzorzec co `demo_code` przy weryfikacji studenta.

## Profil (wymaga logowania)

| Metoda | Ścieżka | Body | Odpowiedź |
|---|---|---|---|
| GET | `/me` | – | `User` |
| PATCH | `/me` | `{name?, phone_number?, preferences?}` (pusty `phone_number` usuwa numer) | `User` |
| PUT | `/me/preferences` | `Preferences` (całość) | `User` |
| PUT | `/me/password` | `{current_password, new_password}` | `{token, user, viewer}` (nowy token) |
| PUT | `/me/pin` | `{pin: "1234" \| null}` | `User` (PIN do rozmowy przez telefon) |
| DELETE | `/me` | `{password}` | `204` (konto i terminarz usunięte) |
| GET | `/me/schedule?date=RRRR-MM-DD` | – | terminarz (to, co agent zapisał przez telefon) |
| GET | `/profile/options` | – (bez logowania) | listy do formularza: `interests[{id,label}]`, `districts[]`, `languages[]`, `student_statuses[]` |

`User`:
```json
{
  "user_id": "usr_1a2b3c4d", "name": "Ania", "email": "ania@example.com",
  "phone_number": "+48500111222", "has_pin": true,
  "student_status": "none | declared | verified", "student_email_domain": "student.pg.edu.pl",
  "preferences": { ... }, "created_at": "2026-12-01T21:00:00"
}
```

`Preferences` (wszystko opcjonalne; puste oznacza „bez filtra”):

| Pole | Typ | Znaczenie |
|---|---|---|
| `home_district` | string | dzielnica startu, np. „Wrzeszcz” (sprawdzana z listą dzielnic) |
| `interests` | string[] | id z `/profile/options`: `muzyka, ruch, sztuka, teatr, film, warsztaty, nauka, rodzina, seniorzy, jedzenie` |
| `free_only` | bool | tylko bezpłatne |
| `max_price_pln` | number | maks. cena biletu na jedno wydarzenie |
| `day_budget_pln` | number | budżet na plan dnia |
| `indoor_preferred` | bool | woli pod dachem |
| `step_free` | bool | potrzebuje miejsc bez barier |
| `no_transfers` | bool | dojazd bez przesiadek |
| `reduced_ticket` | bool | bilet ulgowy ZTM |
| `max_distance_km` | number | jak daleko od domu |
| `time_from`, `time_to` | "HH:MM" | zwykle wolny od–do |
| `language` | `pl` \| `en` \| `uk` \| `de` | język rozmowy z Mewą |

## Automatyczne wypełnianie filtrów

`GET /me/filters` przekłada preferencje na gotowe ustawienia. Backend robi to w jednym miejscu, więc aplikacja nie musi tego liczyć sama:

```json
{
  "app": {"only_free": false, "only_indoor": false, "only_accessible": true},
  "events_query": {"max_price": 30, "category": ["muzyka", "teatr"], "lat": 54.37, "lng": 18.62, "radius_km": 3, "sort": "distance"},
  "plan": {"district": "Wrzeszcz Górny", "from_time": "16:00", "to_time": "22:00", "budget_pln": null,
           "interests": ["muzyka", "teatr"], "reduced_ticket": true, "max_distance_km": 3,
           "prefer_indoor": false, "accessible_first": true, "no_transfers": false},
  "notes": ["…czego nie dało się przełożyć na filtr…"]
}
```

Pola odpowiedzi:
- **`app`:** początkowe położenie przełączników „Bezpłatne”, „Pod dachem” i „♿ Dostępne”. Użytkownik może je potem zmienić.
- **`events_query`:** parametry do `GET /events`; wystarczy dopisać `date`.
- **`plan`:** domyślne pola formularza „Ułóż mi dzień”, zgodne z `POST /plan`.

Gdy zainteresowanie nie ma odpowiednika wśród kategorii w źródłach (np. `rodzina`, `seniorzy`), `events_query` nie zawęża po kategorii, a `notes` mówi dlaczego.

Zalecenie: po zalogowaniu i po zapisaniu profilu pobrać `/me/filters` i ustawić nimi filtry.

## Status studenta

Zalogowany użytkownik:

| Metoda | Ścieżka | Body | Odpowiedź |
|---|---|---|---|
| GET | `/me/student` | – | `{status, email_domain, can_verify, demo_mode}` |
| POST | `/me/student/declare` | – | „Jestem studentem” bez weryfikacji |
| POST | `/me/student/start` | `{email}` (mail uczelniany z Gdańska) | `{sent, domain, demo_code}` |
| POST | `/me/student/verify` | `{email, code}` | status `verified` |
| DELETE | `/me/student` | – | status `none` |

Status zapisuje się w koncie i od razu zmienia widoczne wydarzenia (`students`, `students_verified`). Token zostaje ten sam.

Na razie wystarczy przycisk „Zweryfikuj status studenta” w profilu. Weryfikacja kodem z maila działa już w trybie demo (kod wraca w `demo_code`), więc przycisk można podpiąć, kiedy będzie czas.

Dotychczasowe `/auth/declare` i `/auth/student/*` dla osób bez konta działają bez zmian.

## Konta demo (dane fikcyjne)

Hasło do wszystkich kont demo: `mewa-demo`.

| Persona | E-mail | PIN (telefon) | Preferencje |
|---|---|---|---|
| Pani Krystyna | `krystyna@mewa.demo` | 4821 | Orunia, bez barier, bez przesiadek, seniorzy i warsztaty, ulga, 10–18 |
| Kuba | `kuba@mewa.demo` | 1357 | Wrzeszcz, muzyka i ruch, do 40 zł, ulga |
| Rodzina Nowaków | `nowakowie@mewa.demo` | 2468 | Morena, bez barier, rodzina, budżet 100 zł |
| Olena | `olena@mewa.demo` | 3690 | Przymorze, tylko bezpłatne, język: uk |

## Bezpieczeństwo (stan na hackathon)

- Hasła są zapisywane jako `scrypt` z solą, PIN-y i tokeny resetu jako HMAC.
- Token jest podpisany kluczem `AUTH_SECRET`. Na maszynie z demo warto ustawić własny klucz w `.env`.
- Blokada po błędnych logowaniach i kody studenckie są trzymane w pamięci procesu, więc restart je czyści.
- Maile nie są wysyłane (`AUTH_DEMO_CODES=true`). Po podpięciu wysyłki trzeba ustawić `AUTH_DEMO_CODES=false`.
