# Kontrakt: format wydarzenia i API

Wspólny dla backendu, frontendu i agenta ElevenLabs. Zmiany tylko po uzgodnieniu w zespole.

## Format wydarzenia

```json
{
  "id": "jzg-168216170-2026-12-01",
  "source": "jestemzgdanska",
  "source_name": "Jestem z Gdańska",
  "source_url": "https://jestemzgdanska.pl/pl/wydarzenia/...",
  "added_by": "portal | organizator",
  "title": "Aniołki po Angielsku",
  "description": "…",
  "image": "https://…jpg",
  "date": "2026-12-01",
  "start": "2026-12-01T18:00:00+01:00",
  "end": "2026-12-01T19:30:00+01:00",
  "venue": null,
  "address": "Al. Zwycięstwa 43/43a",
  "organizer": "Rada Dzielnicy Aniołki",
  "lat": 54.36, "lon": 18.63,
  "price_pln": 0,
  "price_text": "Bezpłatny",
  "is_free": true,
  "category": null,
  "tags": ["seniorzy"],
  "indoor": null,
  "covered": true,
  "accessible_declared": null,
  "family": null,
  "visibility": "public | students | students_verified | seniors",
  "accessibility": {"elevator": null, "stairs": null, "toilet": null, "induction_loop": null},
  "fetched_at": "2026-12-01T15:04:36+01:00"
}
```

Zasady:
1. Pole, którego źródło nie podaje, ma wartość `null`; interfejs i agent mówią „brak danych”.
2. `start` jest `null`, gdy źródło nie podaje godziny (Jestem z Gdańska pokazuje wtedy 00:00).
3. `covered` i `accessible_declared` to deklaracje organizatora, nie nasza weryfikacja.
4. Pola w `accessibility` mają postać `{"value": true, "quote": "…", "url": "…"}` (cytat ze strony miejsca) albo `null`.
5. Czas zawsze lokalny Gdańska (Europe/Warsaw) z przesunięciem w ISO 8601.

## API (stan obecny)

| Metoda | Ścieżka | Co robi |
|---|---|---|
| GET | `/health` | liczba wydarzeń i czas pobrania |
| GET | `/events?date=&from=&to=&free=&bbox=&with_coords=` | wydarzenia (tylko publiczne) |
| GET | `/landmarks` | rozpoznawalne miejsca (GeoJSON) |

## API (plan)

| Metoda | Ścieżka | Co robi |
|---|---|---|
| POST | `/plan` | `{start, from_time, to_time, budget_pln, interests[], max_walk_m}` zwraca plan z dojazdem i przerwami |
| POST | `/plan/{id}/change` | `{command: "closer" | "no_evening" | "cheaper" | "indoor" | "replace:<id>"}` |
| GET | `/weather?from=&to=&simulate_rain=` | opady godzinowe z Open-Meteo, tryb symulacji na demo |
| POST | `/organizer/events` | wydarzenie od organizatora z wyborem widoczności |
| POST | `/auth/student` | weryfikacja maila w domenie uczelni |

Narzędzia agenta (serwerowe): `search_events`, `build_plan`, `change_plan`, `get_weather`. Klienckie: `show_on_map`, `set_time`, `show_plan`.
