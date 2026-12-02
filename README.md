<div align="center">

<img src="docs/img/logo.png" width="120" alt="Logo Mewy: biała mewa na pomarańczowym tle">

# Mewa

### Gdańsk z lotu ptaka, godzina po godzinie

**„Mam trochę wolnego czasu. Co ciekawego mogę dziś zrobić w Gdańsku?”**<br>
Mewa odpowiada mapą, planem dnia z dojazdem i rozmową głosową, a nie kolejną listą wydarzeń.

**Hobby Horsing Racing Team** · V Best Coding Marathon (BEST Gdańsk) · temat „SmartApp: Gdańsk na dziś”

![10 źródeł](https://img.shields.io/badge/źródła_danych-10-ff5a00)
![wydarzenia](https://img.shields.io/badge/wydarzenia-~470_na_14_dni-ff9a00)
![wymagania](https://img.shields.io/badge/wymagania_A_do_C4-spełnione-2e7d32)
![testy](https://img.shields.io/badge/testy-247_zielonych-2e7d32)
![ElevenLabs](https://img.shields.io/badge/głos-ElevenLabs_Agents-111)
![platformy](https://img.shields.io/badge/web_·_PWA_·_iOS_·_Android-0a66ff)

<img src="docs/img/mapa.jpg" width="200" alt="Mapa Gdańska z wydarzeniami i osią czasu">&nbsp;
<img src="docs/img/plan.jpg" width="200" alt="Plan dnia z trasą na mapie">&nbsp;
<img src="docs/img/asystentka.jpg" width="200" alt="Rozmowa z asystentką Mewą">&nbsp;
<img src="docs/img/wydarzenie.jpg" width="200" alt="Karta wydarzenia z linkiem do źródła">

</div>

---

## ✨ W skrócie

| | |
|---|---|
| 🗺️ **Mapa zamiast listy** | wydarzenia jako miniatury na mapie Gdańska, a na dole **oś czasu jak w Windy**: przesuwasz godzinę i widzisz, co dzieje się teraz, za godzinę i kiedy może padać |
| 🧭 **Plan całego dnia** | „skąd ruszasz, ile masz czasu i pieniędzy, co lubisz” → harmonogram z godzinami, **prawdziwym dojazdem ZTM**, przerwami, kosztem i planem B na deszcz |
| 🎙️ **Mewa, asystentka głosowa** | agent ElevenLabs po polsku, ukraińsku i angielsku **sam wywołuje nasze narzędzia**, układa i zmienia plan w rozmowie, a wynik pojawia się na mapie |
| ☎️ **Zwykły telefon wystarczy** | Pani Krystyna dzwoni na numer Mewy ze zwykłej komórki; agent rozpoznaje ją po numerze i układa plan tymi samymi narzędziami |
| ♿ **Dla każdego** | Prosty widok z dużym tekstem, bariery (winda, toaleta, pętla indukcyjna, PJM) z cytatem źródła, głos wolniejszy dla seniora |
| ✅ **Tylko prawdziwe dane** | 10 źródeł, każde wydarzenie z linkiem; czego źródło nie podaje, to **„brak danych”**, nigdy zgadywanie |

---

## ✅ Zgodność z wymaganiami

Każde wymaganie z karty zadania, jak je spełniamy i **jak to sprawdzić w minutę**.

### A. Ogólne

| Wymaganie | Status | Jak spełniamy | Jak sprawdzić |
|---|:---:|---|---|
| Forma dowolna | ✅ | web, PWA, aplikacja iOS i Android (Capacitor), rozmowa telefoniczna | otwórz w przeglądarce albo na telefonie |
| **Prawdziwe dane, link do źródła** | ✅ | wydarzenia wyłącznie z serwisu danych; każde ma `sources[]` z adresem strony źródłowej | karta wydarzenia → „Źródło: …” na dole |
| AI nie dopisuje cen, godzin, udogodnień | ✅ | brakujące pole = `null` → „brak danych”; agent ma zakaz dopowiadania, czyta tylko wyniki narzędzi | wydarzenie bez ceny pokazuje „Wstęp: płatny, kwota: brak danych” |
| Pierwsza propozycja w kilku krokach | ✅ | po starcie od razu mapa i lista „Co dziś robimy?” z porami dnia; jedno dotknięcie „Ułóż mi dzień” | otwórz aplikację: propozycje są na pierwszym ekranie |

### B. Podstawowe (9 pkt)

| Wymaganie | Status | Jak spełniamy | Jak sprawdzić |
|---|:---:|---|---|
| **B1** Dane z wielu źródeł | ✅ 3 pkt | **10 źródeł** (min. 3), wspólny format: co, kiedy, gdzie, ile kosztuje, kategoria, link; deduplikacja między portalami; odświeżanie w tle | Menu → „O danych”: liczba wydarzeń i godzina pobrania z każdego źródła |
| **B2** Propozycje na dziś | ✅ 3 pkt | uwzględniają **czas** (od i do), **punkt startu** (dzielnica, moja lokalizacja, punkt na mapie), **budżet** (za darmo, 30, 50, 100 zł, inna kwota), **zainteresowania** (11 kategorii), bilet ulgowy | „Ułóż mi dzień” → wypełnij → plan |
| **B3** Czytelna prezentacja | ✅ 3 pkt | mapa z miniaturami + lista; przy każdej propozycji: kiedy, gdzie, ile kosztuje, **jak daleko** (od startu albo lokalizacji), link do źródła | dotknij pinezki albo pozycji na liście |

### C. Zaawansowane (24 pkt)

| Wymaganie | Status | Jak spełniamy | Jak sprawdzić |
|---|:---:|---|---|
| **C1** Plan całego dnia | ✅ 9 pkt | ✔ kolejność i godziny bez nakładania · ✔ **dojazd komunikacją ZTM z prawdziwego rozkładu** (Transitous, GTFS), dojście pieszo i przerwy · ✔ **zmiana prostym poleceniem**: *Coś bliżej*, *Bez wieczoru*, *Taniej*, *Pod dachem*, *Więcej ruchu*, *Wymień* (przy każdym punkcie) | ułóż plan, potem dotknij „Coś bliżej” albo „Bez wieczoru” |
| **C2** Asystent głosowy ElevenLabs | ✅ 9 pkt | ✔ rozmowa po polsku, agent **sam** wywołuje nasze narzędzia (`search_events`, `build_plan`, `change_plan`, `get_weather` w aplikacji; `find_events`, `plan_day`, `manage_schedule`, `identify_caller` w telefonie) · ✔ dopytuje o brakujące dane, zmienia plan w trakcie rozmowy, daje się przerwać, krótkie odpowiedzi · ✔ **głos + obraz**: steruje mapą (`show_events`, `set_time`, `set_simple_mode`), plan pojawia się na mapie w trakcie rozmowy · ✔ **głos dopasowany do rozmówcy**: profile *Senior* (wolniej), *Student*, *Rodzina*, *Українська*, *English* | dotknij mewy → „Porozmawiaj”: „Mieszkam na Zaspie, mam wolne od 12 do 20, 50 zł, lubię muzykę” |
| **C3** Dostępność | ✅ 3 pkt | **Prosty widok**: duży tekst, lista zamiast mapy · przy wydarzeniach bariery: **schody / podjazd, winda, toaleta, pętla indukcyjna, PJM** z cytatem źródła albo „brak danych” · filtr „♿ Dostępne” · telefon dla osób bez smartfona | Menu → „Prosty widok”; karta wydarzenia → sekcja dostępności |
| **C4** Plan B | ✅ 3 pkt | pogoda godzinowa z Open-Meteo na osi czasu; przy deszczu plan wybiera miejsca **pod dachem** i podaje komunikat; **„Wymień”** daje zamiennik, gdy coś odpada | Menu → „Symuluj deszcz (demo)”, potem „Ułóż mi dzień” |

### Oddanie

| Wymóg | Status |
|---|:---:|
| Publiczne repo na GitHubie | ✅ |
| Klucze w `.env` (w `.gitignore`), pliki `.env.example` | ✅ |
| Uruchamialne według README | ✅ ([niżej](#-jak-uruchomić)) |
| README: jak uruchomić, opis, dla kogo, własne funkcje, źródła | ✅ |
| Wersja online | ✅ na czas demo przez tunel (adres na Discordzie) |
| Prezentacja dla jury | ✅ [docs/prezentacja/Mewa_prezentacja.pdf](docs/prezentacja/Mewa_prezentacja.pdf) |

---

## 👥 Dla kogo

<table>
<tr>
<td width="25%" valign="top">

**👵 Pani Krystyna, 68**<br>Orunia, zwykła komórka, laska<br><br>Dzwoni na numer Mewy i rozmawia jak z sąsiadką. W aplikacji: Prosty widok, duży tekst, profil głosu *Senior*, filtr „Dostępne”, plan bez przesiadek.

</td>
<td width="25%" valign="top">

**🎓 Kuba, 21**<br>akademik we Wrzeszczu, 0 zł<br><br>Budżet „Za darmo”, filtr „Bezpłatne”, wydarzenia uczelni (UG, PG), wydarzenia tylko dla studentów po weryfikacji maila uczelni.

</td>
<td width="25%" valign="top">

**👨‍👩‍👧 Nowakowie**<br>Morena, dzieci 4 i 9 lat, wózek<br><br>Zainteresowanie „z dziećmi”, deszcz na osi czasu i plan B pod dachem, informacja o podjeździe i windzie.

</td>
<td width="25%" valign="top">

**🌍 Olena, 34**<br>Przymorze, UA i EN<br><br>Mewa mówi po ukraińsku albo angielsku i tak samo wywołuje narzędzia, pokazuje plan na mapie.

</td>
</tr>
</table>

---

## 🧩 Funkcje

### 🗺️ Mapa i oś czasu
- Mapa Gdańska z **miniaturami wydarzeń** (plakaty ze źródeł), pinezki bez nakładania, nadmiar jako „+N”.
- **Oś czasu jak w Windy**: dziś i jutro na jednym torze, odtwarzanie dnia, słupki gęstości wydarzeń i **pogoda z deszczem** na torze; przełącznik na widok 7 dni.
- Filtry jednym dotknięciem: *O tej godzinie*, *Bezpłatne*, *Pod dachem*, *♿ Dostępne*; pory dnia: *Teraz, Rano, Południe, Popołudnie, Wieczór, Noc*.
- **Wyszukiwanie po polsku**: rozumie porę, dzień, dzielnicę z odmianą („na Zaspie”), punkty orientacyjne, „za darmo”, „dla dzieci”, „pod dachem”.

### 🧭 Ułóż mi dzień
- Start: dzielnica, **moja lokalizacja** albo punkt wskazany na mapie.
- Godziny od i do z podpowiedzią „Masz 7 h”, budżet, zainteresowania, bilet ulgowy.
- Harmonogram bez nakładania, **dojazd tramwajem i autobusem z rozkładu ZTM**, dojście, przerwy, koszt biletów (75 min: 6 zł / 3 zł), trasa na mapie, „następny krok”.
- Zmiany jednym dotknięciem albo głosem: bliżej, bez wieczoru, taniej, pod dachem, więcej ruchu, wymień punkt.

### 🎙️ Mewa: asystentka głosowa (ElevenLabs Agents)
- Rozmowa głosowa albo tekstowa w aplikacji, **6 profili** mówienia, 3 języki.
- Narzędzia klienckie w aplikacji (wynik od razu na mapie) i serwerowe w telefonie (webhooki Mewa API).
- **Linia telefoniczna** (Twilio): rozpoznanie dzwoniącego po numerze, bez kodu i hasła; terminarz z kontrolą kolizji (`check_slots`, `book`, `cancel`), zapis widoczny w aplikacji.
- Zakończenie rozmowy na „dziękuję, do widzenia”, filtr szumów, polskie potakiwania („mhm”, „aha”) nie przerywają.

### ♿ Dostępność
- **Prosty widok**: duży tekst, lista zamiast mapy, mniej elementów.
- Bariery przy wydarzeniach z cytatem z deklaracji dostępności; tabela ponad 30 miejsc z deklaracji instytucji.
- Zaprzeczenia w opisach („bez windy”, „brak PJM”) nie są czytane jako udogodnienia.

### 👤 Konto i organizatorzy (opcjonalnie)
- Bez konta widać wszystko, co publiczne. Konto zapamiętuje dzielnicę, zainteresowania i ulgę i wypełnia nimi plan.
- **Weryfikacja studenta** mailem w domenie uczelni (PG, UG, GUMed, UMG, AWFiS, ASP, AMuz).
- **Wydarzenia od organizatorów**: małe lokale i domy sąsiedzkie dodają wydarzenie z linkiem do swojej strony i wybierają, kto je widzi.

---

## 💡 Własne funkcje (poza wymaganiami)

| Funkcja | Jaki problem rozwiązuje | Dla kogo |
|---|---|---|
| **Oś czasu jak w Windy** | lista nie mówi, co dzieje się *teraz* i *za godzinę*, ani kiedy będzie padać | każdy, kto ma „wolne okienko” |
| **Mewa przez zwykły telefon** | najbardziej potrzebujący nie mają smartfona ani aplikacji | seniorzy, osoby o niskich kompetencjach cyfrowych |
| **Rozpoznanie dzwoniącego po numerze** | kody i hasła to bariera przez telefon | Pani Krystyna |
| **Wydarzenia od organizatorów z widocznością** | małe lokale nie trafiają do portali miejskich | organizatorzy, mieszkańcy dzielnic |
| **Weryfikacja studenta** | zniżki i wydarzenia tylko dla studentów | Kuba |
| **Aplikacja iOS i Android** | mikrofon i lokalizacja działają natywnie, ikona na ekranie | wszyscy na telefonie |

---

## 🔒 Zasada danych

> Każde wydarzenie ma link do źródła. Pole, którego źródło nie podaje, ma wartość `null`, a aplikacja i Mewa mówią **„brak danych”**. Ani backend, ani agent niczego nie dopisują.

- Gdy źródło nie podaje godziny końca, planer przyjmuje 90 minut i mówi to wprost.
- Ceny nieznane nie są liczone do budżetu.
- Agent ma w instrukcji zakaz wymyślania wydarzeń, godzin i cen; mówi tylko to, co zwróciły narzędzia.

---

## 📚 Źródła danych

| Źródło | Co bierzemy | Metoda |
|---|---|---|
| [Jestem z Gdańska](https://jestemzgdanska.pl/pl/wydarzenia) | wydarzenia, godziny, adres, GPS, wstęp, obrazek, filtry (bezpłatne, pod dachem, dostępne, dla dzieci) | HTML (formularz strony) |
| [gdansk.pl: Wydarzenia](https://www.gdansk.pl/wydarzenia) | miejskie wydarzenia | HTML |
| [Gdański Archipelag Kultury](https://gak.gda.pl/kalendarz-wydarzen/) | wydarzenia w domach kultury, wstęp, adres, dla kogo, dostępność | HTML (WordPress) |
| [Nadbałtyckie Centrum Kultury](https://nck.org.pl/pl/kalendarium) | wydarzenia, wstęp, udogodnienia (pętla, PJM), obrazek | Drupal JSON:API |
| [Instytut Kultury Miejskiej](https://ikm.gda.pl/kalendarium/) | kalendarium IKM | HTML |
| [Wojewódzka i Miejska Biblioteka Publiczna w Gdańsku](https://wbpg.org.pl/nadchodzace-wydarzenia/) | spotkania i warsztaty w filiach biblioteki | HTML |
| [GOS „Aktywuj się w Gdańsku”](https://sportgdansk.pl/harmonogram-zajec-aktywuj-sie-w-gdansku-w-2026-roku/) | bezpłatne zajęcia ruchowe w dzielnicach | HTML (harmonogram) |
| [Uniwersytet Gdański](https://ug.edu.pl/news/pl/events) | wydarzenia uczelni | Drupal JSON:API |
| [Politechnika Gdańska](https://pg.edu.pl/wydarzenia) | wydarzenia uczelni | HTML |
| [Grupa Rekreacyjna 3miasto](https://gr3miasto.pl) | wycieczki piesze z Gdańska | HTML |

Usługi pomocnicze: [Transitous](https://transitous.org/) (GTFS ZTM Gdańsk, połączenia), [ZTM Gdańsk](https://ztm.gda.pl/bilety/bilety-jednorazowe,a,3019) (cena biletu), [Open-Meteo](https://open-meteo.com/) (pogoda), [OpenStreetMap](https://www.openstreetmap.org/copyright) / Nominatim i [OpenFreeMap](https://openfreemap.org/) (dzielnice, geokodowanie, mapa).

Szczegóły: [docs/SOURCES.md](docs/SOURCES.md) · [docs/DATA_MODEL.md](docs/DATA_MODEL.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/ELEVENLABS_TOOLS.md](docs/ELEVENLABS_TOOLS.md)

---

## 🏗️ Architektura

```mermaid
flowchart LR
  subgraph Źródła
    S1[10 portali<br>wydarzeń]
  end
  subgraph Backend
    DS[Serwis danych<br>:8001<br>adaptery, czyszczenie,<br>deduplikacja, SQLite]
    API[Mewa API<br>:8000<br>plan dnia, dojazd,<br>pogoda, konto, narzędzia]
  end
  subgraph Klienci
    APP[Aplikacja<br>web · PWA · iOS · Android]
    TEL[Zwykły telefon]
  end
  EL[ElevenLabs<br>agent Mewa]
  S1 --> DS --> API
  API <--> APP
  APP <-- narzędzia klienckie --> EL
  TEL <-- Twilio --> EL
  EL -- webhooki --> API
  API --> T[Transitous ZTM]
  API --> W[Open-Meteo]
```

**Stos:** React + Vite + TypeScript, MapLibre GL, Capacitor (iOS, Android) · Python 3.11, FastAPI, SQLite · ElevenLabs Agents, Twilio · testy: pytest (247), `tsc`.

---

## 🚀 Jak uruchomić

Wymagania: Python 3.11+, Node 20+. Klucze: żadnych do samej aplikacji; agent ElevenLabs jest publiczny (id w `frontend/.env.example`).

Backend to dwa serwisy: **serwis danych** (pobiera i czyści wydarzenia, port 8001) i **Mewa API** (plan dnia, konto, pogoda, organizatorzy; z nim rozmawia aplikacja, port 8000).

```bash
./scripts/setup.sh              # raz: środowiska Pythona obu serwisów + pierwsze pobranie wydarzeń
./scripts/dev.sh                # oba serwisy; Mewa API: http://localhost:8000/docs
./scripts/dev.sh --web          # to samo + frontend na http://localhost:5173
```

Ręcznie (każdy serwis w osobnym terminalu):

```bash
cd services/data-service && python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]" && cp .env.example .env
python -m data_service run      # pobiera wydarzenia ze wszystkich źródeł
python -m data_service serve    # serwis danych na http://127.0.0.1:8001

cd services/mewa-backend && python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]" && cp .env.example .env
python -m mewa                  # Mewa API na http://localhost:8000

pytest                          # w każdym serwisie: testy bez sieci
```

Frontend (http://localhost:5173):

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

### Telefony w sieci Wi-Fi (iOS i Android)

Telefon i komputer z backendem muszą być w tej samej sieci Wi-Fi.

```bash
./scripts/start-lan.sh          # oba serwisy; telefonom wystawia tylko Mewę i wypisuje adres, np. http://192.168.1.20:8000
./scripts/build-mobile.sh       # buduje aplikację z tym adresem i synchronizuje iOS i Android
```

1. **iPhone:** `cd frontend && npx cap open ios`, w Xcode: Signing & Capabilities → swój zespół (wystarczy darmowe Apple ID), wybierz podłączony telefon, Run. Przy pierwszym uruchomieniu zezwól na dostęp do sieci lokalnej; na telefonie: Ustawienia → Ogólne → VPN i urządzenia → zaufaj deweloperowi.
2. **Android:** `cd frontend/android && ./gradlew assembleDebug`, plik `app/build/outputs/apk/debug/app-debug.apk` zainstaluj na telefonie (albo `npx cap open android` i Run w Android Studio).
3. Gdy zmieni się sieć: w aplikacji Konto → „Serwer Mewy” i wpisz nowy adres (bez przebudowy). Okno pojawia się samo, gdy aplikacja nie może połączyć się z serwerem.
4. macOS może zapytać o połączenia przychodzące dla Pythona: kliknij Zezwól.

Wersja webowa instaluje się też jako PWA, ale mikrofon (rozmowa z Mewą) w przeglądarce telefonu wymaga HTTPS; w aplikacji działa.

Wydarzenie organizatora na demo: przycisk „＋ Dodaj wydarzenie”, klucz `demo` (zmienna `ORGANIZER_KEY`).

---

## 📁 Struktura

```
services/data-service/   serwis danych (port 8001): adaptery 10 źródeł, pipeline, SQLite, API wydarzeń
services/mewa-backend/   Mewa API (port 8000): plan dnia, dojazd, pogoda, konto, organizatorzy,
                         narzędzia ElevenLabs; wydarzenia bierze wyłącznie z serwisu danych
scripts/                 setup, uruchamianie (dev.sh, start-lan.sh, tunnel.sh), build aplikacji mobilnej
frontend/                React + Vite + MapLibre; ios/ i android/ z Capacitora
brand/                   logo i generator ikon
docs/                    architektura, model danych, źródła, narzędzia agenta, zrzuty ekranu
```

<div align="center">

<br>

Zrobione w 24 godziny przez **Hobby Horsing Racing Team** · Gdańsk, grudzień 2026

</div>
