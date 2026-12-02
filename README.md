# Mewa: Gdańsk z lotu ptaka, godzina po godzinie

**Hobby Horsing Racing Team** · V Best Coding Marathon (BEST Gdańsk), temat „SmartApp: Gdańsk na dziś”.

Mewa odpowiada na pytanie „Mam trochę wolnego czasu. Co ciekawego mogę dziś zrobić w Gdańsku?”. Zamiast kolejnej listy pokazuje **mapę Gdańska, na której wydarzenia są miniaturami**, a **oś czasu na dole** (jak w aplikacji Windy) pokazuje, co dzieje się o danej godzinie i kiedy może padać. W rogu siedzi **Mewa, asystentka głosowa ElevenLabs**: rozmawia po polsku (i po ukraińsku, i po angielsku), sama szuka wydarzeń, układa plan dnia z dojazdem i zmienia go w trakcie rozmowy, a wszystko, o czym mówi, pojawia się na mapie.

## Dla kogo

| Osoba | Co dostaje |
|---|---|
| Pani Krystyna, 68 lat, Orunia | tryb prosty (duży tekst, bez mapy, trzy propozycje) i rozmowa z Mewą, która mówi wolniej i prościej |
| Kuba, 21 lat, 0 zł budżetu | filtr „Bezpłatne”, plan z budżetem 0 zł, wydarzenia tylko dla studentów po weryfikacji maila uczelni |
| Nowakowie z dziećmi, deszcz | zainteresowanie „z dziećmi”, warstwa deszczu na osi i plan B pod dachem |
| Olena, 34 lata, UA/EN | Mewa po ukraińsku lub angielsku |

## Co działa (wymagania z zadania)

| Wymaganie | Jak |
|---|---|
| B1: dane z wielu źródeł | 10 źródeł (lista niżej), ok. 470 wydarzeń na najbliższe 14 dni: wspólny format (co, kiedy, gdzie, ile kosztuje, kategoria, link), deduplikacja między źródłami, odświeżanie w tle co 6 do 12 godzin |
| B2: propozycje na dziś | „Ułóż mi dzień”: skąd ruszasz (dzielnica, lokalizacja albo punkt na mapie), godziny, budżet, zainteresowania |
| B3: czytelna prezentacja | mapa z miniaturami i karta: kiedy, gdzie, ile kosztuje, jak daleko, link do źródła |
| C1: plan całego dnia | kolejność bez nakładania, **dojazd komunikacją ZTM z prawdziwego rozkładu** (Transitous), przerwy, koszt biletów; zmiana poleceniem: „coś bliżej”, „bez wieczoru”, „taniej”, „pod dachem”, „więcej ruchu”, „wymień” |
| C2: asystent ElevenLabs | agent sam wywołuje nasze narzędzia (`search_events`, `build_plan`, `change_plan`, `get_weather`) i steruje widokiem (`set_time`, `show_events`, `set_simple_mode`); dopytuje o brakujące dane; profile głosu: senior wolniej, student szybciej, UA, EN |
| C3: dostępność | tryb prosty z dużym tekstem; przy wydarzeniach bariery (winda, podjazd, toaleta, pętla indukcyjna, PJM) z cytatem źródła albo „brak danych”; filtr „Dostępne” |
| C4: plan B | pogoda godzinowa z Open-Meteo na osi; przy deszczu (prawdziwym albo symulowanym przyciskiem „deszcz?”) plan woli miejsca pod dachem i podaje zamienniki |

## Własne funkcje

1. **Oś czasu jak w Windy.** Problem: lista nie mówi, co dzieje się teraz i za godzinę. Przesuwasz suwak albo odtwarzasz dzień i widzisz, jak zmienia się mapa, z warstwą deszczu na górze. Dla każdego, kto ma „wolne okienko”.
2. **Wydarzenia od organizatorów z widocznością** (osobna funkcja, uzgodniona z jury). Problem: małe lokale i domy sąsiedzkie nie trafiają do portali miejskich. Organizator dodaje wydarzenie z linkiem do swojej strony i wybiera, kto je widzi: wszyscy, studenci albo tylko zweryfikowani studenci. W aplikacji ma znaczek „dodane przez organizatora”.
3. **Konto opcjonalne i weryfikacja statusu studenta** mailem w domenie uczelni (PG, UG, GUMed, UMG, AWFiS, ASP, AMuz). Bez konta widać wszystko, co publiczne. Na demo kod pokazuje się na ekranie zamiast w mailu („tryb demo”).
4. **Tryb prosty** dla osób, którym mapa przeszkadza.
5. **Mewa przez zwykły telefon.** Problem: Pani Krystyna ma zwykłą komórkę, bez aplikacji. Dzwoni na numer Mewy (Twilio + ElevenLabs), agent rozpoznaje ją po numerze, bez kodu i hasła, szuka wydarzeń i układa plan tymi samymi narzędziami co aplikacja. Numer podajemy na prezentacji i na Discordzie (nie w repo, żeby nie zbierał przypadkowych połączeń).
6. **Aplikacja na iOS i Androida** (Capacitor) obok wersji webowej i PWA.

## Zasada danych

Każde wydarzenie ma link do źródła. Pole, którego źródło nie podaje, ma wartość `null` i w aplikacji widać „brak danych”. Ani backend, ani agent niczego nie dopisują. Gdy źródło nie podaje godziny końca, planer przyjmuje 90 minut i mówi to wprost. Ceny nieznane nie są liczone do budżetu.

## Źródła danych

| Źródło | Co bierzemy | Metoda |
|---|---|---|
| [Jestem z Gdańska](https://jestemzgdanska.pl/pl/wydarzenia) | wydarzenia, godziny, adres, GPS, wstęp, obrazek, filtry (bezpłatne, pod dachem, dostępne, dla dzieci) | HTML (formularz strony) |
| [Nadbałtyckie Centrum Kultury](https://nck.org.pl/pl/kalendarium) | wydarzenia, wstęp, udogodnienia (pętla, PJM), obrazek | Drupal JSON:API |
| [Uniwersytet Gdański](https://ug.edu.pl/news/pl/events) | wydarzenia | Drupal JSON:API |
| [Gdański Archipelag Kultury](https://gak.gda.pl/kalendarz-wydarzen/) | wydarzenia w domach kultury, wstęp, adres, dla kogo, dostępność | HTML (WordPress) |
| [GOS „Aktywuj się w Gdańsku”](https://sportgdansk.pl/harmonogram-zajec-aktywuj-sie-w-gdansku-w-2026-roku/) | bezpłatne zajęcia ruchowe w dzielnicach | HTML (harmonogram) |
| [gdansk.pl: Wydarzenia](https://www.gdansk.pl/wydarzenia) | miejskie wydarzenia | HTML |
| [Instytut Kultury Miejskiej](https://ikm.gda.pl/kalendarium/) | kalendarium IKM | HTML |
| [Politechnika Gdańska](https://pg.edu.pl/wydarzenia) | wydarzenia uczelni | HTML |
| [Wojewódzka i Miejska Biblioteka Publiczna w Gdańsku](https://wbpg.org.pl/nadchodzace-wydarzenia/) | spotkania i warsztaty w filiach biblioteki | HTML |
| [Grupa Rekreacyjna 3miasto](https://gr3miasto.pl) | wycieczki piesze z Gdańska | HTML |
| [Transitous](https://transitous.org/) (GTFS ZTM Gdańsk) | połączenia tramwajem i autobusem | API MOTIS |
| [ZTM Gdańsk](https://ztm.gda.pl/bilety/bilety-jednorazowe,a,3019) | cena biletu 75 min: 6 zł, ulgowy 3 zł | ręcznie, z linkiem |
| [Open-Meteo](https://open-meteo.com/) | prognoza godzinowa | API |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) / Nominatim, [OpenFreeMap](https://openfreemap.org/) | granice dzielnic, geokodowanie, mapa | API, kafelki wektorowe |

Szczegóły źródeł i modelu danych: [docs/SOURCES.md](docs/SOURCES.md), [docs/DATA_MODEL.md](docs/DATA_MODEL.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Wersja online na demo

Na czas prezentacji aplikacja jest dostępna przez tunel Cloudflare z komputera drużyny (adres podajemy na Discordzie; zmienia się po restarcie tunelu). Aplikacja iOS jest instalowana na telefonach testowych z Xcode (instrukcja niżej).

## Jak uruchomić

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

## Struktura

```
services/data-service/   serwis danych (port 8001): adaptery źródeł, pipeline, SQLite, API wydarzeń
services/mewa-backend/   Mewa API (port 8000): plan dnia, dojazd, pogoda, konto, organizatorzy, mapa;
                         wydarzenia bierze wyłącznie z serwisu danych przez HTTP
scripts/                 setup, uruchamianie (dev.sh, start-lan.sh), build aplikacji mobilnej
frontend/                React + Vite + MapLibre; ios/ i android/ z Capacitora
docs/                    architektura, model danych, źródła
```
