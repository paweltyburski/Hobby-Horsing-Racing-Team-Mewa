# Konto użytkownika – API dla frontendu

Backend: Mewa API (`services/mewa-backend`, moduł `accounts.py`). Konto jest **opcjonalne**: bez logowania aplikacja działa jak dotąd (wydarzenia publiczne).

Jedno konto obsługuje aplikację i agenta telefonicznego:
- **aplikacja:** e-mail i hasło,
- **telefon:** 4-cyfrowy PIN albo numer dzwoniącego.

Preferencje ustawione w profilu działają też w rozmowie telefonicznej (dzielnica, bez barier, bez przesiadek, zainteresowania, bilet ulgowy). Profil opisuje tylko stałe cechy osoby; budżet, godziny i „pod dachem” ustawia się przy konkretnym wyjściu (zob. [Co zniknęło z profilu](#co-zniknęło-z-profilu-i-dlaczego)).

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
| GET | `/me/schedule?date=RRRR-MM-DD` | – | terminarz (to, co agent zapisał przez telefon): lista `ScheduleItem` rosnąco po `start_time`. Z `date` – tylko ten dzień; bez `date` – wszystkie wpisy. Zły format daty → `422` |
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

`Preferences` (wszystko opcjonalne; puste oznacza „bez filtra”, `null` = brak danych):

```json
{
  "home_district": "Wrzeszcz Górny",
  "interests": ["muzyka", "ruch"],
  "step_free": false,
  "no_transfers": false,
  "reduced_ticket": true,
  "language": "pl"
}
```

| Pole | Typ | Domyślnie | Znaczenie |
|---|---|---|---|
| `home_district` | string \| null | `null` | dzielnica startu w postaci kanonicznej, czyli nazwa z `/districts` (`/profile/options` → `districts`). Potoczne nazwy są zamieniane przy zapisie: „Wrzeszcz” → „Wrzeszcz Górny”, „Orunia” → „Orunia - Święty Wojciech - Lipce”, „Morena” → „Piecki-Migowo”, „Przymorze” → „Przymorze Wielkie”. Nieznana dzielnica → `400` |
| `interests` | string[] | `[]` | id z `/profile/options`: `muzyka, ruch, sztuka, teatr, film, warsztaty, nauka, rodzina, seniorzy, jedzenie` |
| `step_free` | bool | `false` | potrzebuje miejsc bez barier |
| `no_transfers` | bool | `false` | dojazd bez przesiadek |
| `reduced_ticket` | bool | `false` | bilet ulgowy ZTM zaznaczony w profilu (np. senior). Status studenta daje ulgę niezależnie od tego pola, zob. `plan.reduced_ticket` w `/me/filters` |
| `language` | `pl` \| `en` \| `uk` \| `de` | `"pl"` | język rozmowy z Mewą |

### Co zniknęło z profilu i dlaczego

Z profilu usunęliśmy `free_only`, `max_price_pln`, `day_budget_pln`, `indoor_preferred`, `max_distance_km`, `time_from` i `time_to`. To nie są cechy osoby, tylko ustawienia jednego wyjścia: dziś ktoś ma 50 zł i wolny wieczór, jutro cały dzień i zero budżetu, a „pod dachem” zależy od pogody. Zapisane w profilu po cichu zawężały wyniki i plany, także w rozmowie telefonicznej. Teraz ustawia się je w planerze i filtrach na froncie, a agent telefoniczny pyta o nie w rozmowie.

Zgodność wsteczna:
- **Wejście:** `POST /auth/register`, `PATCH /me` i `PUT /me/preferences` nadal przyjmują stare pola (stary frontend), ale je pomijają. Nie ma błędu.
- **Wyjście:** stare pola nigdy nie wracają w `User.preferences`.
- **Baza:** stare pola i potoczne nazwy dzielnic są czyszczone przy odczycie, a przy starcie (`seed_demo`) preferencje wszystkich kont są zapisywane na nowo w odchudzonym kształcie.

## Automatyczne wypełnianie filtrów

`GET /me/filters` przekłada stałą część profilu na gotowe ustawienia. Backend robi to w jednym miejscu, więc aplikacja nie musi tego liczyć sama:

```json
{
  "app": {"only_accessible": true, "only_free": false, "only_indoor": false},
  "events_query": {"category": ["muzyka", "teatr"], "lat": 54.3717, "lng": 18.6197, "sort": "distance"},
  "plan": {"district": "Wrzeszcz Górny", "interests": ["muzyka", "teatr"], "accessible_first": true,
           "reduced_ticket": true, "no_transfers": false},
  "notes": ["…czego nie dało się przełożyć na filtr…"]
}
```

Pola odpowiedzi:
- **`app.only_accessible`:** początkowe położenie przełącznika „♿ Dostępne” (z `step_free`). Użytkownik może je potem zmienić.
- **`app.only_free`, `app.only_indoor`:** przestarzałe, **zawsze `false`**. Zostały tylko po to, żeby stary frontend nie dostał `undefined`; nowy frontend ich nie czyta. „Bezpłatne” i „Pod dachem” ustawia użytkownik przy danym wyszukiwaniu.
- **`events_query`:** parametry do `GET /events`; wystarczy dopisać `date`. Może zawierać tylko `category` (z zainteresowań, gdy każde ma kategorię w źródłach) oraz `lat`, `lng`, `sort: "distance"` (środek dzielnicy z profilu). Bez `radius_km`, `free`, `max_price`, `indoor`. Pusty profil → `{}`.
- **`plan`:** domyślne pola formularza „Ułóż mi dzień”, zgodne z `POST /plan`: `district` (kanoniczna nazwa albo `null`), `interests`, `accessible_first` (z `step_free`), `reduced_ticket`, `no_transfers`. Godziny (`from_time`, `to_time`), budżet (`budget_pln`), odległość i „pod dachem” ustawia użytkownik w planerze.
- **`plan.reduced_ticket`:** ulga efektywna = `preferences.reduced_ticket` **lub** status studenta `declared`/`verified`. Tę samą regułę stosuje `plan_day` agenta telefonicznego.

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
| Pani Krystyna | `krystyna@mewa.demo` | 4821 | Orunia - Święty Wojciech - Lipce, bez barier, bez przesiadek, seniorzy i warsztaty, ulga |
| Kuba | `kuba@mewa.demo` | 1357 | Wrzeszcz Górny, muzyka i ruch, ulga |
| Rodzina Nowaków | `nowakowie@mewa.demo` | 2468 | Piecki-Migowo (Morena), bez barier, rodzina |
| Olena | `olena@mewa.demo` | 3690 | Przymorze Wielkie, język: uk |

## Bezpieczeństwo (stan na hackathon)

- Hasła są zapisywane jako `scrypt` z solą, PIN-y i tokeny resetu jako HMAC.
- Token jest podpisany kluczem `AUTH_SECRET`. Na maszynie z demo warto ustawić własny klucz w `.env`.
- Blokada po błędnych logowaniach i kody studenckie są trzymane w pamięci procesu, więc restart je czyści.
- Maile nie są wysyłane (`AUTH_DEMO_CODES=true`). Po podpięciu wysyłki trzeba ustawić `AUTH_DEMO_CODES=false`.
