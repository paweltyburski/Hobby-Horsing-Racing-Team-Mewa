# Mewa: Gdańsk z lotu ptaka, godzina po godzinie

Hobby Horsing Racing Team · V Best Coding Marathon (BEST Gdańsk), temat „SmartApp: Gdańsk na dziś”.

Mewa odpowiada na pytanie „Mam trochę wolnego czasu. Co ciekawego mogę dziś zrobić w Gdańsku?”. Zamiast listy pokazuje mapę miasta, na której wydarzenia są miniaturami, a oś czasu na dole (jak w aplikacji Windy) pokazuje, co dzieje się o danej godzinie. W rogu jest maskotka Mewa: agent głosowy, który podpowiada i układa plan dnia.

> Stan: wersja robocza w trakcie hackathonu. Ta sekcja będzie uzupełniana.

## Dla kogo

Mieszkańcy Gdańska, którzy mają wolną chwilę i nie chcą przekopywać kilkunastu stron instytucji: studenci z budżetem 0 zł, rodziny szukające czegoś pod dachem, seniorzy (rozmowa głosowa zamiast klikania), osoby mówiące po ukraińsku lub angielsku.

## Co działa

1. Pobieranie wydarzeń z Jestem z Gdańska na dziś i jutro, geokodowanie adresów (tylko Gdańsk).
2. Mapa Gdańska bez punktów miejsc; jedyne punkty to miniatury wydarzeń i kilkanaście rozpoznawalnych miejsc.
3. Oś czasu z gęstością wydarzeń w ciągu dnia, odtwarzanie dnia, przycisk „Teraz”.
4. Karta wydarzenia: kiedy, gdzie, wstęp, organizator, link do źródła.

## Zasada danych

Każde wydarzenie ma link do źródła. Pole, którego źródło nie podaje, ma wartość `null` i w aplikacji widać „brak danych”. Model AI niczego nie dopisuje (cen, godzin, udogodnień).

## Źródła danych

| Źródło | Co bierzemy |
|---|---|
| [Jestem z Gdańska](https://jestemzgdanska.pl/pl/wydarzenia) | wydarzenia: data, godzina, adres, wstęp, organizator, obrazek, deklaracje organizatora (zadaszenie, dla osób z niepełnosprawnością, rodzinne) |
| [OpenStreetMap / Nominatim](https://nominatim.openstreetmap.org/) | współrzędne adresów |
| [OpenFreeMap](https://openfreemap.org/) | kafelki mapy |

## Jak uruchomić

Wymagania: Python 3.12+ z [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
cp .env.example .env
```

Backend (API na http://localhost:8000):

```bash
cd backend
uv sync
uv run python -m scripts.refresh --days 2   # pobiera wydarzenia do data/events.json
uv run uvicorn app.main:app --port 8000
```

Frontend (http://localhost:5173):

```bash
cd frontend
npm install
npm run dev
```

Aplikacje mobilne (Capacitor, ten sam kod co web; aplikacja na telefonie potrzebuje backendu pod publicznym adresem w `VITE_API_URL`):

```bash
cd frontend
npm run ios       # otwiera projekt w Xcode
npm run android   # otwiera projekt w Android Studio
```

## Struktura

```
backend/   FastAPI: /events, /landmarks, /health; scripts/refresh.py pobiera źródła
data/      migawka wydarzeń, cache geokodowania, rozpoznawalne miejsca
frontend/  React + Vite + MapLibre; ios/ i android/ z Capacitora
docs/      kontrakt API i format wydarzenia
```
