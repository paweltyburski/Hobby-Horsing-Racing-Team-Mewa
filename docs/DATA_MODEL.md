# Model danych – „Gdańsk na dziś”

Ten dokument opisuje, jakie dane realnie możemy pozyskać, czego nie ma, i jaki z tego wynika wspólny format.
Szczegóły techniczne każdego źródła (endpointy, selektory, regulaminy): [SOURCES.md](SOURCES.md).

> **Zasada nadrzędna:** nie wymyślamy danych. Jeśli źródło czegoś nie podaje, pole ma wartość `null`, a UI pokazuje „brak danych”.
> Każdy rekord ma link do źródła.

---

## 1. Które strony dają wydarzenia, a które tylko miejsca

### Wydarzenia, gotowe do użycia (7)

| Źródło | Uwagi |
|---|---|
| Jestem z Gdańska | ~21 wydarzeń dziennie, najlepiej pasuje do „na dziś” |
| GAK (gak.gda.pl) | dużo bezpłatnych zajęć w dzielnicach, sporo cykli długoterminowych |
| NCK (nck.org.pl) | jedyne z informacjami o dostępności („Udogodnienia”) |
| Kalendarium IKM (+ Otwarty IKM) | Otwarty IKM ma mało nadchodzących pozycji |
| WBP (wbpg.org.pl) | wydarzenia w filiach bibliotek |
| UG | ~5 wydarzeń, czyste API |
| PG | tylko ~4 wydarzenia |

### Wydarzenia są, ale na razie odpadają (2)

| Źródło | Powód |
|---|---|
| Trójmiasto.pl | portal komercyjny z zastrzeżonymi treściami (ryzyko prawne), choć technicznie najłatwiejszy |
| gr3miasto.pl | regulamin (PDF) jeszcze nieprzeczytany |

### Tylko miejsca (POI), bez wydarzeń (2)

| Źródło | Co daje |
|---|---|
| Kluby i domy sąsiedzkie | 34 miejsca: nazwa, adres, GPS. Program zajęć jest tylko na ich Facebookach, którego nie pobieramy. |
| Kluby sportowe | rejestr: nazwa, adres; dane z lat 2018–2021, bez GPS |

### Dodatkowo

- **gdansk.pl/wydarzenia**: oficjalny kalendarz miasta, ale API wymaga tokenu, więc zostaje tylko scraping HTML (opcjonalnie).
- **GTFS ZTM**: rozkład jazdy do liczenia dojazdu.
- **Granice dzielnic** (CKAN): przypisanie dzielnicy.

**Wniosek:** wydarzenia bierzemy z 7 źródeł (na start 3–5 najlepszych). Miejsca z 2 źródeł służą jako punkty na mapie i wypełniacze planu.

---

## 2. Dostępność pól w źródłach wydarzeń

✔ = osobne pole albo łatwe do wyciągnięcia · ~ = parsowane z tekstu albo tylko czasem · ✗ = brak

| Źródło | Data | Godzina | Adres | GPS | Cena | Kategoria | Dla kogo | Dostępność | Wolumen |
|---|---|---|---|---|---|---|---|---|---|
| Jestem z Gdańska | ✔ | ✔ | ✔ | ✔ | ✔ | ~ | ✗ | ~ | ~21 dziennie |
| GAK | ✔ | ✔ | ✔ | ✗ | ✔ | ✔ | ✔ | ✗ | 43 (dużo cykli) |
| NCK | ✔ | ~ (z body) | ✔ | ✗ | ✔ | ✔ | ✗ | ✔ | ~14 (część poza Gdańskiem) |
| Kalendarium IKM | ✔ | ✔ | ✔ | ✗ | ~ | ~ | ✗ | ✗ | 15 |
| WBP | ✔ | ✔ | ✔ (filia) | ✗ | ~ | ~ | ~ | ✗ | kilka dziennie |
| UG | ✔ | ✔ | ~ (tekst) | ✗ | ✗ | ✗ | ✗ | ✗ | ~5 |
| PG | ✔ | ✔ | ~ | ✗ | ~ | ✗ | ✗ | ✗ | ~4 |

Po scaleniu duplikatów i odrzuceniu wydarzeń spoza Gdańska realnie wychodzi **~40–70 wydarzeń dziennie**.

---

## 3. Co liczymy sami (deterministycznie, bez AI)

To nie jest wymyślanie danych. Wartości wynikają z prawdziwych danych według stałych reguł, a w rekordzie oznaczamy je jako `derived`.

| Wartość | Skąd |
|---|---|
| GPS | geokodowanie adresu (np. Nominatim) |
| Dzielnica | GPS + granice dzielnic (CKAN) |
| Odległość, czas dojazdu, liczba przesiadek | GTFS ZTM |
| Pogoda | Open-Meteo / IMGW |
| Kategoria (nasz słownik) | stałe mapowanie kategorii każdego źródła |
| `free` / `paid` / `unknown` | parsowanie tekstu ceny („Wstęp wolny”, „bezpłatny”, „20 zł”) |
| Pod dachem, dostępność | dziedziczone z tabeli miejsc (`Venue`), patrz sekcja 5 |

---

## 4. Czego nie ma w żadnym źródle

1. **Pod dachem / na zewnątrz** dla pojedynczego wydarzenia. Potrzebne do planu B (C4).
2. **Dostępność**: dla wydarzeń daje ją tylko NCK (C3).
3. **Godziny otwarcia miejsc.** Bez nich nie wstawimy do planu wizyty w domu sąsiedzkim ani wystawy trwającej miesiącami.
4. **Język wydarzenia**: prawie wszystko jest po polsku, zostają słowa kluczowe w tytule.
5. **Wiek / „dla dzieci”**: mają to tylko GAK i częściowo WBP.

---

## 5. Ograniczenia, które z tego wynikają

**A. Mała pula wydarzeń.** Planer musi mieszać wydarzenia o stałej godzinie z **miejscami, do których można przyjść o dowolnej porze**: biblioteka, dom kultury, park, muzeum. Potrzebne jest dodatkowe źródło z godzinami otwarcia, np. filie WBP i domy kultury GAK.

**B. Pod dachem i dostępność przypisujemy do miejsca, nie do wydarzenia.** Robimy ręcznie uzupełnioną tabelę ~30 najczęstszych miejsc (filie WBP, domy kultury GAK, IKM, NCK, UG). Dla każdego zapisujemy, czy jest pod dachem, czy ma windę, toaletę i pętlę indukcyjną, oraz godziny otwarcia. Źródłem są **deklaracje dostępności**, które każda instytucja publiczna musi mieć na stronie. Przy każdej informacji jest link. Wydarzenie dziedziczy te pola po miejscu.

**C. Brak godziny.** Wydarzenie bez godziny (albo z niewiarygodną godziną, jak w polu `field_date_start` w NCK) nie trafia do planu z konkretną godziną. Może być tylko na liście z dopiskiem „godzina: brak danych”.

**D. Budżet.** Przy budżecie 0 zł pokazujemy tylko wydarzenia, które źródło wprost opisuje jako darmowe. Te z nieznaną ceną idą osobno, z dopiskiem „cena nieznana, sprawdź u źródła”.

**E. Duplikaty.** Jestem z Gdańska zbiera wydarzenia z miasta, więc te same wydarzenia GAK i IKM pojawią się dwa razy. Scalamy je po dacie, godzinie, miejscu i podobnym tytule, a linki do wszystkich źródeł zostają w `sources[]`.

**F. Pochodzenie każdego pola.** Przy każdym polu zapisujemy, skąd jest wartość: `source`, `derived` albo `null`. Jury sprawdzi linki, a my zawsze wiemy, skąd jest każda informacja.

---

## 6. Schemat (szkic)

### `Event`

```jsonc
{
  "id": "nck:12345",                  // {source}:{id w źródle}
  "title": "Koncert kolęd",
  "start_date": "2026-12-05",          // zawsze obecne
  "end_date": null,                    // null = źródło nie podaje końca
  "start": "2026-12-05T18:00:00+01:00", // null, jeśli źródło nie podaje godziny
  "end": "2026-12-05T20:00:00+01:00",   // null, jeśli brak
  "all_day": false,                    // true = znamy tylko datę, nie godzinę
  "venue_id": "nck-dworek-artusa",     // null, jeśli nie dopasowano miejsca
  "address": "ul. Długa 1, Gdańsk",
  "geo": { "lat": 54.348, "lng": 18.653, "origin": "source|derived" },
  "district": "Śródmieście",          // derived
  "price": {
    "kind": "free|paid|unknown",
    "min": 0, "max": 20,               // PLN; null, jeśli nie podano
    "raw": "Wstęp: 20 zł / ulgowy 0 zł" // oryginalny tekst ze źródła
  },
  "category": "muzyka",               // nasz słownik
  "category_raw": "Koncert",          // oryginalna kategoria źródła
  "audience": ["rodziny", "dzieci 4+"], // null, jeśli brak
  "indoor": { "value": true, "origin": "venue|source|null" },
  "accessibility": {                   // null = brak danych
    "step_free": true,
    "elevator": null,
    "toilet_accessible": true,
    "induction_loop": true,
    "origin": "source|venue",
    "raw": "Udogodnienia: pętla indukcyjna"
  },
  "description_short": "…",          // krótka zajawka (prawo cytatu), bez pełnych opisów
  "sources": [                        // min. 1; po scaleniu duplikatów więcej
    { "name": "NCK", "url": "https://nck.org.pl/pl/wydarzenie/…", "fetched_at": "2026-12-01T10:00:00Z" }
  ]
}
```

### `Venue`

```jsonc
{
  "id": "wbp-filia-zaspa",
  "name": "WiMBP Filia nr 13 Zaspa",
  "type": "biblioteka|dom_kultury|dom_sasiedzki|klub_sportowy|muzeum|uczelnia|inne",
  "address": "…",
  "geo": { "lat": 0, "lng": 0, "origin": "source|derived" },
  "district": "Zaspa-Młyniec",
  "indoor": true,
  "opening_hours": "Mo-Fr 10:00-19:00; Sa 10:00-15:00", // format OSM; null, jeśli brak
  "accessibility": {
    "step_free": true, "elevator": false, "toilet_accessible": true, "induction_loop": null,
    "source_url": "https://…/deklaracja-dostepnosci"
  },
  "sources": [{ "name": "…", "url": "…" }]
}
```

Reguła ogólna: `null` = brak danych w źródle. **Nigdy** nie wstawiamy wartości domyślnej, która udaje fakt (np. `price.min = 0` przy nieznanej cenie).

---

## 7. Do decyzji zespołu

1. Czy robimy ręczną tabelę ~30 miejsc na podstawie deklaracji dostępności? Rekomendacja: **tak**, to ~2 h pracy, a trzyma na sobie C3 i C4.
2. Czy dokładamy źródło miejsc z godzinami otwarcia (muzea, filie WBP), żeby planer miał czym wypełnić dzień?
3. Czy tłumaczymy tytuły na UA/EN przez AI? To nie jest wymyślanie danych, ale w UI trzeba to oznaczyć jako tłumaczenie.
4. Trójmiasto.pl i gr3miasto: zostawiamy na później, po decyzji prawnej / przeczytaniu regulaminu.
