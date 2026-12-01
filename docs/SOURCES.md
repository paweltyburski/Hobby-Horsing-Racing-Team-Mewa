# Źródła danych – „Gdańsk na dziś” (mikroserwis pozyskiwania danych)

Rozpoznanie wykonane 2026-12-01. Na każdą stronę poszło tylko kilka zapytań (robots.txt, strona listy, 1–2 strony szczegółów, 1–2 próby endpointów API).
Wszystko poniżej jest **zweryfikowane** zapytaniem, chyba że oznaczono to jako *niezweryfikowane*.
User-Agent użyty w testach: `Mozilla/5.0 (compatible; GdanskNaDzisHackathonBot/0.1)`.

> Uwaga prawna (dotyczy wszystkich źródeł): fakty takie jak tytuł, data, godzina, miejsce i cena nie są utworami. Opisy, zdjęcia i plakaty już są.
> Bezpieczna praktyka: przechowujemy fakty i krótki zajawkowy fragment (prawo cytatu), **zawsze z linkiem do źródła**, a zdjęć nie kopiujemy (najwyżej hotlink do og:image albo brak obrazka).
> Ograniczamy częstotliwość pobierania (np. raz na 1–6 h, cache, przerwa ≥1 s między zapytaniami).

---

## Tabela podsumowująca

| # | Źródło | URL listy wydarzeń / danych | Metoda | Trudność | Regulamin OK? | Rekomendacja |
|---|--------|-----------------------------|--------|----------|---------------|--------------|
| 1 | Kluby i domy sąsiedzkie | https://www.gdansk.pl/urzad-miejski/wydzial-rozwoju-spolecznego/organizacje-pozarzadowe-i-aktywnosc-obywatelska/Kluby-i-domy-sasiedzkie,a,2785 | Eksport KML z Google My Maps (34 punkty z GPS) + tabela HTML (33 pozycje) | łatwa | tak, z zastrzeżeniem (dozwolony użytek, fakty; robots OK) | **TAK**: statyczna baza miejsc (POI), bez wydarzeń |
| 2 | Kluby sportowe | https://ckan.multimediagdansk.pl/dataset/kluby-spo (CKAN, CC-BY) oraz https://www.gdansk.pl/urzad-miejski/wydzial-rozwoju-spolecznego/Kluby-sportowe,a,13529 | Pliki XLSX z otwartych danych (CC-BY) / tabele HTML | łatwa | **tak** (CC-BY) | TAK jako katalog POI; dane stare (2018–2021), brak wydarzeń |
| 3 | Trójmiasto.pl – Kultura/Imprezy | https://www.trojmiasto.pl/imprezy/dzien,RRRR-MM-DD.html | JSON-LD `Event` w HTML (SSR) | łatwa technicznie | **ryzyko** (komercyjny portal, robots `ai-train=no`, © wszelkie prawa) | Opcjonalnie: tylko fakty + link, niska częstotliwość; nie jako fundament |
| 4 | Gdański Archipelag Kultury | https://gak.gda.pl/kalendarz-wydarzen/ | Scrape HTML (SSR, WordPress); REST `wp/v2/posts` bez dat | średnia | tak (brak zakazu; robots `Disallow:` puste) | TAK, scrape listy + strony szczegółów |
| 5 | UG – Najbliższe wydarzenia | https://ug.edu.pl/news/pl/events | **Drupal JSON:API** `node--wydarzenie` (strukturalne daty/miejsce) | **łatwa** | tak (brak regulaminu treści; robots OK) | **TAK, priorytet** |
| 6 | Politechnika Gdańska – Wydarzenia | https://pg.edu.pl/wydarzenia | Scrape HTML (SSR, Drupal 11) + JSON-LD `Event` na stronie szczegółów | łatwa | tak (brak regulaminu treści; robots OK) | TAK (mały wolumen, ~4–7 wydarzeń) – adapter `pg` |
| 7 | Otwarty IKM (+ Kalendarium IKM) | https://otwarty.ikm.gda.pl/ (REST `wp/v2/theevent`) i https://ikm.gda.pl/kalendarium/ | WP REST (lista, bez dat) + HTML; kalendarium IKM to SSR HTML | średnia | tak (robots zezwala; brak zakazu) | TAK, przede wszystkim **Kalendarium IKM** (SSR, data+godzina+miejsce+bilety) |
| 8 | Nadbałtyckie Centrum Kultury | https://nck.org.pl/pl/kalendarium (uwaga: domena **nck.org.pl**, nie nck.pl) | **Drupal JSON:API** `node--events_news` | łatwa/średnia | tak (brak zakazu; robots OK) | **TAK, priorytet** (godzina z `body`, nie z `field_date_start`) |
| 9 | gr3miasto.pl | https://gr3miasto.pl/ (lista ładowana JS z `/funcs/trips_data`, ścieżka **zablokowana w robots**) | sitemap.xml + strony `/trips/...` (SSR, JSON-LD `TouristTrip`) | średnia | częściowo (regulamin PDF niezweryfikowany; `/funcs` Disallow) | TAK, ale tylko przez sitemap + strony szczegółów |
| 10 | WBP (WiMBP) w Gdańsku | https://wbpg.org.pl/nadchodzace-wydarzenia/ | Scrape HTML (SSR) + wbudowany JS-obiekt `var data = {...}` z kalendarzem | średnia | tak (robots `Disallow:` puste; brak zakazu) | TAK |
| 11 | Jestem z Gdańska (Karta Mieszkańca) | https://jestemzgdanska.pl/pl/wydarzenia?dataFiltra=RRRR-MM-DD | Scrape HTML (SSR); `aria-label` zawiera tytuł+datę+adres | łatwa/średnia | tak (robots pusty; „Wszystkie prawa zastrzeżone”) | **TAK, priorytet** (wydarzenia „na dziś” w 1 zapytaniu, cena „Wstęp”, GPS) |
| B1 | gdansk.pl – Wydarzenia (dodatkowo) | https://www.gdansk.pl/wydarzenia | SSR HTML (55 linków); API `api2.multimediagdansk.pl/wydarzenias.json` wymaga JWT | średnia | dozwolony użytek (GCM) | Opcjonalnie: scrape HTML |
| B2 | Otwarte dane Gdańsk (CKAN) | https://ckan.multimediagdansk.pl/ | CKAN API v3 / pliki | łatwa | **tak** (CC-BY) | Kluby sportowe, granice dzielnic, ZTM |
| B3 | ZTM Gdańsk GTFS | https://ckan.multimediagdansk.pl/dataset/tristar | GTFS ZIP (aktualizowany codziennie) + JSON real-time | łatwa | tak (osobny „Regulamin korzystania z danych”, PDF *niezweryfikowany*) | TAK do dojazdu |

---

## 1. Kluby i domy sąsiedzkie

- **Oficjalny URL:** https://www.gdansk.pl/urzad-miejski/wydzial-rozwoju-spolecznego/organizacje-pozarzadowe-i-aktywnosc-obywatelska/Kluby-i-domy-sasiedzkie,a,2785
  (znaleziony przez sitemapę gdansk.pl; wydawca: Gdańskie Centrum Multimedialne Sp. z o.o.).
- **Charakter danych:** to **lista miejsc**, a nie wydarzeń. Tabela „Lista Domów i Klubów Sąsiedzkich” ma 33 pozycje: 20 domów i 13 klubów.
  Kolumny: L.p., Nazwa organizacji, Nazwa Domu/Klubu, Adres, Strona WWW/FB.
- **API:** brak. **Mapa Google My Maps** osadzona na stronie: `mid=1Iyh4ZLGo9Rmvt3d6pO0DfdSPy3qpxgs`.
  - Eksport KML działa (zweryfikowane, HTTP 200, 34 `<Placemark>` ze współrzędnymi):
    `https://www.google.com/maps/d/kml?mid=1Iyh4ZLGo9Rmvt3d6pO0DfdSPy3qpxgs&forcekml=1`
  - Nazwa warstwy: „Domy i Kluby Sąsiedzkie 2026”.
- **RSS/iCal/JSON-LD:** brak dla tej strony. gdansk.pl ma ogólne RSS (np. `https://www.gdansk.pl/subpages/rss/kultura_rss.xml`), ale to artykuły, nie wydarzenia.
- **Renderowanie:** SSR, tabela w HTML (`div.article` → `<table>`).
- **robots.txt (gdansk.pl):** blokuje tylko `/de/`, `/en/`, kilka konkretnych URL-i. Ścieżka `/urzad-miejski/...` jest dozwolona.
- **Regulamin:** https://www.gdansk.pl/redakcja/INFORMACJA-DOTYCZACA-PRAW-AUTORSKICH-DZIEL-ZAMIESZCZONYCH-NA-STRONIE-GDANSK-PL,a,268451
  - „Majątkowe prawa autorskie do tych dzieł przysługują Spółce Gdańskie Centrum Multimedialne Sp. z o.o.”
  - „korzystanie z tych dzieł ogranicza się jedynie do dozwolonego użytku” oraz „do prawa cytatu”.
  - Brak zakazu automatycznego pobierania. Lista adresów to fakty, więc bezpiecznie, z linkiem do źródła.
- **Pola:** nazwa ✔, organizacja prowadząca ✔, adres ✔, link FB/WWW ✔, współrzędne ✔ (KML).
  Brak: godzin otwarcia, programu zajęć, ceny, dostępności. Wydarzenia są tylko na profilach FB poszczególnych domów (FB = skip).
- **Wolumen:** 33–34 punkty, zmiany raz w roku (konkurs ofert).
- **Rekomendacja:** **KML → POI** (łatwa). Uzupełnienie: parsowanie tabeli HTML dla nazwy organizacji i linku. Odświeżanie raz w miesiącu.

## 2. Kluby sportowe

- **Oficjalne URL-e:**
  - Strona: https://www.gdansk.pl/urzad-miejski/wydzial-rozwoju-spolecznego/Kluby-sportowe,a,13529 („Rejestr klubów sportowych”, „Publikacja: 19 listopada 2008 r.”, 6 tabel, ~490 wierszy). Sekcje: kluby rejestrowane przez Sąd, u Starosty, jednostki podległe UM, Ogniska TKKF, UKS, związki sportowe. Kolumny: nazwa, adres/telefon, dyscypliny (często puste).
  - **Otwarte dane (lepsze):** https://ckan.multimediagdansk.pl/dataset/kluby-spo, licencja **CC-BY**, organizacja „Urząd Miejski w Gdańsku”. Zasoby XLSX:
    - Kluby Sportowe zarejestrowane przez Sąd (2021-06)
    - stowarzyszenia kultury fizycznej u starosty (2021-02)
    - UKS „stan na 07.2020”
    - Ogniska TKKF, związki sportowe (2018)
    - np. `https://ckan.multimediagdansk.pl/dataset/d241840b-38da-4b93-ac78-ed982e4a8330/resource/229c9788-78ca-4046-af19-61ed9871d3e6/download/kluby-sportowe-zarejestrowane-przez-sd.xlsx`
- **API:** CKAN `package_show?id=kluby-spo` (zweryfikowane). Uwaga: `robots.txt` CKAN-a ma `Disallow: /api/` i `Crawl-Delay: 10`. Pobieramy więc pliki XLSX bezpośrednio, rzadko.
- **RSS/iCal/JSON-LD:** brak.
- **Regulamin:** CC-BY, wymaga atrybucji („Urząd Miejski w Gdańsku, otwarte dane”).
- **Pola:** nazwa ✔, adres ✔, czasem telefon/dyscyplina. Brak: współrzędnych (wymaga geokodowania), godzin, cen, wydarzeń (meczów), dostępności.
- **Wolumen:** kilkaset rekordów, dane **nieaktualizowane od 2021**.
- **Rekomendacja:** XLSX z CKAN → katalog POI „sport”. Łatwa. Wartość dla „co dziś robić” jest niska bez wydarzeń. Mecze lepiej brać z Trójmiasto.pl / gdansk.pl.

## 3. Trójmiasto.pl – Kultura / Imprezy

- **URL:** https://www.trojmiasto.pl/imprezy/ ; dzień: `https://www.trojmiasto.pl/imprezy/dzien,2026-12-01.html` ; filtr miasta: `.../dzien,2026-12-01,miasto,gda%C5%84sk.html` ; sekcja https://www.trojmiasto.pl/kultura/ (artykuły + 4 linki do imprez).
- **API:** brak publicznego. `/_ajax/` i `/ajax/` są **Disallow** w robots.
- **JSON-LD:** **TAK**. Strona dnia zawiera 20 bloków `@type: Event`, w tym `name`, `startDate`, `url`, `image`, `location.name`, `location.address.streetAddress`, `postalCode`, `offers.price`, `priceCurrency`, `eventStatus`.
  - Pułapka: `startDate` ma godzinę `T00:00:00`, a właściwa godzina jest tylko w `name` („…godz. 20:00”) lub w HTML. `price` to cena od (np. 246), czasem brak.
- **iCal:** istnieje, ale `Disallow: /*.ical$` w robots, więc **nie używać**.
- **Renderowanie:** SSR. Karty: `.event__item`, `.event__item__content`, kategoria `.event__item__category`.
- **Paginacja:** linki `dzien,2026-12-01,o0,1.html` / `o1,0.html` (sortowanie/strony, *dokładne znaczenie niezweryfikowane*). 20 wydarzeń na stronę.
- **robots.txt:** `Content-Signal: search=yes, ai-train=no, ai-input=yes`. Disallow: `/_ajax/`, `/ajax/`, `/bilety_online/`, `/*.ical$`, `/rd/`, `/ed/`. `/imprezy/` jest dozwolone.
- **Regulamin:**
  - „Regulamin Portalu” https://www.trojmiasto.pl/regulaminy/Regulamin-Portalu-Trojmiasto-pl-reg8.html oraz „Regulamin Kalendarza Imprez” …-reg20.html: **nie zawierają** zapisów o scrapingu/kopiowaniu (dotyczą treści użytkowników).
  - Stopka: „© Copyright 1998-2026 … Portal Regionalny trojmiasto.pl”.
  - Wg wyników wyszukiwarki regulamin ogłoszeń zakazuje trenowania AI na treściach (*niezweryfikowane bezpośrednio*).
  - Ryzyko: komercyjna baza danych (prawo sui generis do baz danych przy systematycznym pobieraniu).
- **Pola:** tytuł ✔, data ✔, godzina ~ (w nazwie/HTML), miejsce+adres ✔, cena ~ (często), kategoria ✔ (HTML), obraz ✔, link ✔, opis krótki ✔. Brak: dostępności.
- **Wolumen:** największy (dziesiątki imprez dziennie w Trójmieście).
- **Rekomendacja:** technicznie najłatwiejsze bogate źródło, ale **prawnie najbardziej ryzykowne**. Używać ostrożnie: tylko fakty + link, 1 zapytanie/dzień/dzień kalendarza, bez obrazków. Ewentualnie zapytać portal o zgodę. Nie stawiać na nim MVP.

## 4. Gdański Archipelag Kultury (GAK)

- **URL:** https://gak.gda.pl/kalendarz-wydarzen/ (domena **gak.gda.pl**; `gak.gdansk.pl` nie odpowiada).
- **API:** WordPress REST `https://gak.gda.pl/wp-json/`. Brak The Events Calendar (`tribe`).
  - Wydarzenia to zwykłe `posts` (np. `/wp-json/wp/v2/posts?slug=otwarte-spotkania-cyrkowe-2026`), ale **bez pól daty wydarzenia** (`acf: []`). Data jest tylko w HTML/treści.
  - Jest CPT `placowki` (`/wp-json/wp/v2/placowki`): lista domów kultury GAK, przydatna jako POI.
- **RSS:** `https://gak.gda.pl/rsslatest.xml` (ogólny). iCal: brak. JSON-LD: tylko Yoast (WebPage/Breadcrumb), brak `Event`.
- **Renderowanie:** SSR.
  - Lista: `a.gak-news-card__link` (href), `.gak-news-card-box__title`, `.gak-news-card-box__short`, data `.gak-black-date__number` + `.gak-black-date__text` (dzień + miesiąc słownie, **bez roku i godziny**), kategoria z klasy `gak-news-category-color--{warsztat|spotkanie|teatr|muzyka|kino|wystawa|literatura|taniec|online}`.
  - Szczegóły: `ol.gak-event-details > .gak-event-details__element` z parami `<p>etykieta</p><p>wartość</p>`: **data** („24.03.26 wtorek”), **godzina**, **wstęp** (np. „bezpłatny”), **adres**, **dla kogo?**.
- **robots.txt:** `Disallow:` (puste), wszystko dozwolone.
- **Regulamin:** https://gak.gda.pl/regulaminy/ zawiera tylko regulamin uczestnictwa w wydarzeniach. **Brak** regulaminu serwisu i zakazu pobierania.
- **Pola:** tytuł ✔, data ✔ (szczegóły), godzina ✔, adres ✔, cena/wstęp ✔, kategoria ✔, grupa docelowa ✔, opis ✔, obraz ✔, link ✔. Dostępność: osobna strona `/dostepnosc/` (ogólna), per-wydarzenie brak.
- **Wolumen:** 43 karty na liście (wiele to cykle długoterminowe, np. „28 stycznia – 31 grudnia”), bez paginacji.
- **Rekomendacja:** scrape listy + każdej strony szczegółów (≈43 zapytania/odświeżenie, raz dziennie). Średnia trudność (parsowanie polskich dat, zakresy dat).

## 5. Najbliższe wydarzenia – Uniwersytet Gdański

- **URL:** https://ug.edu.pl/news/pl/events (tytuł „Najbliższe wydarzenia”; Drupal 9).
- **API: Drupal JSON:API** (zweryfikowane): `https://ug.edu.pl/news/pl/jsonapi/node/wydarzenie`
  - Atrybuty: `title`, `field_data_wydarzenia[{value,end_value}]` (ISO 8601 z godziną), `field_miejsce_wydarzenia`, `field_organizator_wydarzenia`, `path.alias`. Relacje: `field_media_zdjecie`, `field_body_paragraphs` (opis w paragrafach).
  - Działający filtr nadchodzących (5 wyników na 2026-12-01):
    ```
    https://ug.edu.pl/news/pl/jsonapi/node/wydarzenie?filter[d][condition][path]=field_data_wydarzenia.end_value&filter[d][condition][operator]=>=&filter[d][condition][value]=2026-12-01&sort=field_data_wydarzenia.value&page[limit]=50&fields[node--wydarzenie]=title,field_data_wydarzenia,field_miejsce_wydarzenia,field_organizator_wydarzenia,path
    ```
    Paginacja: `links.next` (`page[offset]`).
  - Link publiczny: `https://ug.edu.pl/news/pl` + `path.alias` (np. `/news/pl/event/11093/...`).
- **RSS:** `https://ug.edu.pl/news/pl/rss.xml` zwraca 200, ale 0 elementów (pusty). iCal: brak. JSON-LD: brak.
- **Renderowanie HTML:** SSR, `.view-wydarzenia`, data `.date-display-range`, linki `a[href^="/news/pl/event/"]`.
- **robots.txt:** standardowy Drupal (blokuje `/admin/`, `/search/`, `/user/...`). `/news/` dozwolone.
- **Regulamin:** brak regulaminu treści serwisu (w stopce tylko „Deklaracja dostępności”). Brak zakazu.
- **Pola:** tytuł ✔, data+godzina ✔ (strukturalnie), miejsce ✔ (tekst), organizator ✔, opis ✔ (paragrafy), obraz ✔, link ✔. Brak: ceny (zwykle bezpłatne, ale nie jest to podane jako pole), kategorii, dostępności.
- **Wolumen:** mały, ok. 5 nadchodzących.
- **Rekomendacja:** **JSON:API, łatwa, priorytet**.
- **Status:** ✅ zaimplementowane (`adapters/ug.py`).

## 6. Wydarzenia – Politechnika Gdańska

- **URL:** https://pg.edu.pl/wydarzenia (Drupal 11).
- **API:** `/jsonapi` → 404 (wyłączone). `https://pg.edu.pl/rss.xml` to RSS aktualności (nie wydarzeń). iCal: brak.
- **Renderowanie:** SSR. Lista `a.event.block` (href `/wydarzenia/{id}-{slug}`), data `.text-heading-4` („03.12.2026 - 04.12.2026”), godzina `span.time` („09.00 - 18.00”), tytuł `h2 span`, obraz `img.event-teaser-img`.
  - Filtry GET: `event_categories`, `event_types`, `unit`, `field_start_date_value`, `field_end_date_value`, `keys`.
- **JSON-LD:** strona szczegółów ma `@type: Event` (`name`, `startDate`).
  - Pułapka: `location` w JSON-LD to **zawsze domyślny adres PG** (Narutowicza 11/12), nawet gdy wydarzenie jest gdzie indziej (sprawdzone: konferencja w Kunszcie Wodnym). Miejsce trzeba brać z treści.
- **robots.txt:** standardowy Drupal; `/wydarzenia` dozwolone.
- **Regulamin:** w stopce tylko „Polityka prywatności”. Brak zakazu.
- **Pola:** tytuł ✔, data ✔, godzina ✔, opis ✔, obraz ✔, link ✔. Miejsce ~ (tylko w treści). Cena ~ (w treści). Brak: kategorii na liście (jest filtr), dostępności.
- **Wolumen:** **4 nadchodzące** wydarzenia, bez paginacji.
- **Rekomendacja:** scrape HTML listy + JSON-LD/treść szczegółów. Łatwa, ale mała wartość.
- **Weryfikacja 2026-12-01 (adapter `pg`):** 7 nadchodzących (6 w oknie 14 dni). Lista sortowana rosnąco po starcie, **10 na stronę** (`&page=N`) – przy `field_start_date_value` sprzed miesiąca jest 2. strona. JSON-LD `startDate` ma godzinę 00:00 – też niewiarygodny; daty bierzemy z `<time datetime>` w nagłówku, godziny z `.page-header__event-time` („09.00 - 18.00” lub „16:00-19:00”). Miejsce: tylko gdy w treści jest linia „Miejsce:/Miejsce warsztatów:/Lokalizacja:” (4/6); w pozostałych miejsce tylko w prozie → brak danych. Cena: zdanie „Udział jest bezpłatny” (2/6). Filtr `event_types` nic nie zwraca (typy nieprzypisane), kategorie tylko Biznes/Startup – nie mapujemy.

## 7. Otwarty IKM (Instytut Kultury Miejskiej)

- **URL:** `https://ikm.gda.pl/otwarty-ikm/` → przekierowanie do **https://otwarty.ikm.gda.pl/** (osobny WordPress). To program grantowy IKM, w ramach którego mieszkańcy organizują wydarzenia w IKM.
- **API:** WP REST, CPT `theevent`: `https://otwarty.ikm.gda.pl/wp-json/wp/v2/theevent?per_page=100` (`X-WP-Total: 104`, wszystkie, także archiwalne). Taksonomia `theevtype` (np. film, makieta, konkurs).
  - **Brak pól daty w REST** (`acf: []`). Data/godzina/miejsce są tylko w HTML.
- **HTML szczegółów (SSR):** `.boxevent.onsingle`
  - `.timezone .day` (np. „07”), `.month` („listopada”, **bez roku**), `.time` („13:00 - 19:00”)
  - `.evcolumn` z parami `.category` → `.place`: Typ wydarzenia, Miejsce, Prowadzący, Dla kogo, Wstęp, Zapisy.
- **Kalendarium głównego IKM (lepsze):** https://ikm.gda.pl/kalendarium/, SSR, 15 wydarzeń.
  - Struktura: `.month-header` („Grudzień 2026”) → `.calendarium-event`; `.daterow` („1.12 ● WT.” + godzina „18:00”); `a .calendarium-event-title` (link `/wydarzenie/...`); kolumna `.col-md-4` zawiera miejsce i „Bilety: …”.
  - CPT `wydarzenie` **nie jest wystawiony w REST** ikm.gda.pl.
- **RSS:** `https://ikm.gda.pl/feed/?post_type=wydarzenie` zwraca RSS, ale z wpisami-aktualnościami (*czy zawiera wydarzenia: niezweryfikowane*). JSON-LD: tylko Yoast.
- **robots.txt:** ikm.gda.pl `Disallow:` (puste); otwarty.ikm.gda.pl blokuje tylko `/wp-admin/`.
- **Regulamin:** `otwarty.ikm.gda.pl/regulamin/` to regulamin naboru (konkursu). W stopce tylko „© 2026 Instytut Kultury Miejskiej”. Brak zakazu pobierania.
- **Pola (kalendarium IKM):** tytuł ✔, data ✔, godzina ✔, miejsce ✔, bilety/cena ✔ (tekst), link ✔. Kategoria/obraz/opis tylko na stronie szczegółów. Dostępność: brak per-wydarzenie.
- **Rekomendacja:** **Kalendarium IKM**: scrape HTML (łatwa/średnia). Otwarty IKM: REST do listy + HTML po datę (średnia; mało nadchodzących pozycji).
- **Status:** ✅ zaimplementowane (`adapters/ikm.py`), tylko Kalendarium IKM. Lista (wszystkie nadchodzące na jednej stronie, sekcje `.month-sect`) daje datę, godzinę, miejsce i bilety; strona wydarzenia (`.content-section`) daje opis oraz linie „Udogodnienia:" (dostępność, np. PJM), „Organizator:", „Kategoria wiekowa:". Brak obrazków (brak `og:image`) i kategorii. Zakresy („22-23.04") nie mają godziny; strona wydarzenia pokazuje wtedy „00:00", więc godzinę bierzemy tylko z listy. Pozycje „online" (np. nabory) pomijamy. Otwarty IKM pominięty: najnowszy wpis to „Dziękujemy za fantastyczny rok 2026!”, brak nadchodzących wydarzeń.

## 8. Nadbałtyckie Centrum Kultury (NCK)

- **URL:** https://nck.org.pl/pl/kalendarium (dzień: `?start=01.12.2026&day=1`). Domena to **nck.org.pl** (nck.pl to inna instytucja).
- **API: Drupal JSON:API** (zweryfikowane): `https://nck.org.pl/pl/jsonapi/node/events_news`
  - Atrybuty: `title`, `field_date_start`, `field_date_end`, `field_event_place`, `field_teaser_text`, `body` (HTML), `path.alias`, `field_links`. Relacje: `field_category_tag`, `field_tags`, **`field_accessibility_note`**, `field_media_image`, `field_header_image`.
  - Działający filtr (14 nadchodzących):
    ```
    https://nck.org.pl/pl/jsonapi/node/events_news?filter[d][condition][path]=field_date_start&filter[d][condition][operator]=>=&filter[d][condition][value]=2026-12-01&sort=field_date_start&page[limit]=50
    ```
  - **Pułapka:** godzina w `field_date_start` jest często przypadkowa (np. `16:06:06`, czyli moment utworzenia wpisu), choć w `body` jest „Termin: 5.12.2026, godz. 18:00-20:00”. **Godzinę parsujemy z `body`** (`<strong>Termin:</strong>`). Datę z pola można przyjąć.
  - `body` ma też ustandaryzowane linie „Miejsce wydarzenia:”, „Wstęp:” (cena) i **„Udogodnienia:”** (np. „pętla indukcyjna”), czyli realne info o dostępności.
  - Część wydarzeń jest **poza Gdańskiem** (np. Kwidzyn), więc trzeba filtrować po `field_event_place`.
  - Uwaga: filtr na `field_date_start` pomija wydarzenia trwające (wystawy z wcześniejszym startem). Trzeba dodać grupę OR z `field_date_end >= dziś`.
- **RSS/iCal:** nie znaleziono. JSON-LD: brak.
- **Renderowanie HTML:** SSR (linki `/pl/wydarzenie/{id}/{slug}`), ale API jest lepsze.
- **robots.txt:** standardowy Drupal (Disallow `/admin/`, `/search/`…). JSON:API nie jest blokowane.
- **Regulamin:** w stopce tylko regulamin newslettera. Brak zakazu.
- **Pola:** tytuł ✔, data ✔, godzina ~ (z body), miejsce ✔, cena ✔ (body „Wstęp”), kategoria ✔, dostępność ✔ (body „Udogodnienia” + relacja), opis ✔, obraz ✔, link ✔.
- **Rekomendacja:** **JSON:API + regex na body, łatwa/średnia, priorytet**.
- **Status:** ✅ zaimplementowane (`adapters/nck.py`). Wydarzenia spoza Gdańska i cykle bez rozpisanych dni są pomijane.

## 9. gr3miasto.pl (Grupa Rekreacyjna 3miasto)

- **URL:** https://gr3miasto.pl/ (platforma Vakanza). Oferta: wycieczki piesze, rowerowe, spływy, spacery, w tym bezpłatne miejskie „Aktywuj się w Gdańsku” (Miasto Gdańsk + GOS).
- **API:** lista na stronie głównej ładowana JS z `GET /funcs/trips_data?page=N` (z `homepage.js`). **`/funcs` jest `Disallow` w robots.txt**, więc nie używać.
- **Sitemap:** https://gr3miasto.pl/sitemap.xml, 542 URL-e, w tym `/trips/{slug}` z `lastmod`. Zawiera też archiwalne wycieczki.
- **Strona wycieczki (SSR):** JSON-LD `@type: TouristTrip` (`name`, `description`). W HTML sekcja „Rezerwacja”: **Termin** („6 grudnia 2026”), **Cena** („0 PLN”), **Ilość wolnych miejsc**, kategorie („Piesze wędrówki, Dla rodzin z dziećmi”), opis z miejscem zbiórki.
  - Godzina i miejsce zbiórki są tylko w opisie (tekst).
- **robots.txt:** Disallow `/admin`, `/panel`, `/funcs`, `/trip_bookings`, `/newsletter`, `/storage`. `/trips/` dozwolone.
- **Regulamin:** PDF „Regulamin serwisu” (https://vakanza-storage.s3.waw.io.cloud.ovh.net/storage/tenantgrmiasto/app/public/docs/Regulamin_serwisu.pdf) ma rozdział „VIII. Prawa autorskie”. **Treść niezweryfikowana** (PDF skompresowany, nie udało się wyodrębnić tekstu). Do przeczytania ręcznie przed wdrożeniem.
- **Pola:** tytuł ✔, data ✔, cena ✔, kategoria ✔, wolne miejsca ✔, opis ✔, link ✔. Godzina/miejsce ~ (w opisie). Brak dostępności.
- **Wolumen:** kilka–kilkanaście nadchodzących (*dokładnie niezweryfikowane*).
- **Rekomendacja:** sitemap (filtr po `lastmod`) → strony `/trips/`. Średnia trudność. Najpierw przeczytać regulamin PDF.
- **Wdrożone (adapter `gr3miasto`, 2026-12-01):** sitemap → `/trips/` z `lastmod` z ostatnich 60 dni (maks. 50 stron; `lastmod` ≈ data publikacji/edycji, zwykle 1–3 tyg. przed terminem). JSON-LD ma też `departureTime`/`arrivalTime` (sama data) i `provider`. Sekcja „Mapa” = osadzona mapa Google z pinezką miejsca zbiórki → współrzędne (środek mapy z pinezką). Godzina = „Zbiórka o godz.” z opisu; godziny końca brak. Live: 5 wydarzeń w oknie 14 dni (wycieczki ze zbiórką poza Gdańskiem odrzuca filtr dzielnic). Regulaminu PDF nadal nie zweryfikowano.

## 10. Wojewódzka i Miejska Biblioteka Publiczna w Gdańsku (WBP/WiMBP)

- **URL:** https://wbpg.org.pl/nadchodzace-wydarzenia/ (instytucja: „Wojewódzka i Miejska Biblioteka Publiczna im. Josepha Conrada Korzeniowskiego w Gdańsku”).
- **API:** WP REST jest, ale CPT wydarzeń **nie jest wystawiony** (`/wp/v2/posts?slug=…` zwraca 0). Wystawione są m.in. `ciz_item`, `dzial_regionalny`, `wyd_ksiazka`, WooCommerce. Brak `tribe`.
- **Feed:** `https://wbpg.org.pl/wydarzenia/feed/` zwraca 404. JSON-LD: tylko Yoast.
- **Ciekawostka (zweryfikowane):** strona listy zawiera inline JS `var data = { 2021:{08:{02:[{text:'…',link:'https://wbpg.org.pl/wydarzenia/…'}]}} … }`, czyli cały kalendarz (rok → miesiąc → dzień → [tytuł, link]) od 2021 do teraz.
  - Jedno zapytanie (≈680 KB) daje indeks wszystkich wydarzeń z datą dnia. Trzeba parsować JS-literał (klucze bez cudzysłowów, przecinki końcowe), np. regexem lub `json5`.
- **Strona szczegółów (SSR):**
  - `.sidebar-post-filia a` (filia + link do `/filia/...`)
  - `.sidebar-post-date` (1. data, „01.12.2026”; 2. data zakończenia, „01/12/2026”)
  - `.sidebar-post-hour` („18.00”)
  - opis w treści, obraz `.event-thumb img`
- **robots.txt:** `Disallow:` (puste).
- **Regulamin:** https://wbpg.org.pl/regulaminy-2/ zawiera wyłącznie regulaminy usług bibliotecznych. Stopka „© 2022 WMBP w Gdańsku”. Brak zakazu pobierania.
- **Pola:** tytuł ✔, data ✔, godzina ✔, filia (miejsce) ✔ (adres filii na stronie `/filia/...`), opis ✔, obraz ✔, link ✔. Cena ~ (w opisie, zwykle bezpłatne). Kategoria/grupa docelowa ~ (strony `/grupa-docelowa-page/...`). Brak dostępności.
- **Wolumen:** 15 kart „nadchodzących” na liście. Kalendarz JS ma kilka–kilkanaście wpisów dziennie.
- **Rekomendacja:** `var data` → wybór dni [dziś, +7] → strony szczegółów. Średnia trudność.
- **Zaimplementowane (adapter `wbp`, weryfikacja 2026-12-01):** każde wydarzenie jest w `var data` tylko raz, pod dniem **rozpoczęcia** (także wystawy trwające tygodniami), więc dodatkowo pobieramy wpisy z „wystaw” w tytule do 60 dni wstecz i filtrujemy po dacie zakończenia. `/filie/` ma inline `const items = [{title, permalink, address, lat, lng, accessible}]` – katalog 32 filii z adresami i współrzędnymi jednym zapytaniem (Biblioteka Oliwska bez współrzędnych; flaga `accessible` = „Dla inwalidów”, bez szczegółów – nie używamy). Na stronie wydarzenia `.post-taxonomy-for` łączy grupę docelową („Wydarzenia dla seniorów”) i temat („Wydarzenia literackie”). Część wydarzeń nie ma pola „Filia” – wtedy filia tylko, gdy tytuł/opis wymienia dokładnie jedną z nazwy. Cena: tylko zdanie z opisu („Wstęp wolny.”). Wyszukiwarka `/s/?_sfm_…` nie zwraca wyników. Strony czasem odpowiadają 500 (ponowienia pomagają).

## 11. Jestem z Gdańska – Wydarzenia (Karta Mieszkańca)

- **URL:** https://jestemzgdanska.pl/pl/wydarzenia?dataFiltra=2026-12-01. Operator: Stowarzyszenie Gdańska Organizacja Turystyczna (GOT); system qb sp. z o.o.
- **API:** brak publicznego. Strona używa wewnętrznych wywołań `?ajax&trybSzukania&kodJezyka=` (*nie testowano*). Obrazy z `jestemzgdanska.bifrost.lepsze.it`.
- **Renderowanie:** SSR. **21 wydarzeń na dzień** w jednym zapytaniu.
  - Karta: `article.postbox-2__item`, data `.postbox-2__datebox`, tytuł `h3.postbox-2__title a`, organizator/miejsce `.postbox-2__author a`.
  - Najwygodniej: atrybut `aria-label` linku tytułu = „Wydarzenie: {tytuł}, Kiedy? 2026-12-01 18:00, Gdzie? {adres}”, czyli tytuł, data ISO, godzina i adres w jednym stringu.
- **Strona szczegółów:**
  - „Wstęp Bezpłatny” (cena)
  - „Data wydarzenia”, „Godzina: 18:00 do 19:30”
  - „Następne wydarzenia” (cykle)
  - „Organizator”, „Lokalizacja”
  - **współrzędne** w JS mapy Leaflet (`[54.368…, 18.630…]`)
  - cechy miejsca (np. „Dostępne zadaszenie”, *czy są tam też cechy dostępności: częściowo, niezweryfikowane*)
- **RSS/iCal/JSON-LD:** brak.
- **robots.txt:** pusty (200, 0 bajtów), brak ograniczeń.
- **Regulamin:** https://jestemzgdanska.pl/pl/regulamin (regulamin Karty w PDF, *treść PDF niezweryfikowana*). Na stronie i w stopce tylko „Wszystkie prawa zastrzeżone”. Brak wyraźnego zakazu scrapingu.
- **Pola:** tytuł ✔, data ✔, godzina ✔, adres ✔, GPS ✔, cena ✔ („Wstęp”), organizator ✔, opis ✔, obraz ✔, link ✔. Kategoria ~. Dostępność ~.
- **Rekomendacja:** **scrape listy dziennej (`dataFiltra`) + szczegóły. Łatwa/średnia, priorytet**: idealnie pasuje do „na dziś”, a źródło jest miejskie (GOT).
- **Status:** ✅ zaimplementowane (`adapters/jestemzgdanska.py`). Ustalenia z implementacji:
  - GET `?dataFiltra=` zwraca tylko pierwsze 21 wydarzeń **od** danego dnia (licznik: 470). Pełna lista dnia: `POST /pl/n-filtruj-wydarzenia?ajax&pokazWszystkie&trybSzukania&kodJezyka=pl` z `iDataOd=iDataDo=RRRR-MM-DD`.
  - Formularz ma filtry `iTylkoBezplatne`, `iTylkoPlatne`, `iTylkoPodDachem`, `iTylkoDlaOsobZNiepelnosprawnoscia`, `iTylkoDlaDzieci/Mlodziezy/Doroslych/Rodzin`, `iTylkoOnline`, czyli **cechy podane przez źródło** (m.in. „pod dachem”).
  - Wydarzenia wielodniowe są na liście każdego dnia, z datą startu w „Kiedy?”. Składamy je w jeden zakres dat.
  - „Kiedy? … 00:00” = godzina nieznana. Współrzędne: `srodekMapy = [lat, lng]; centrujNaPierwszymMarkerze = false` (pierwsza wartość to domyślny środek mapy, nie miejsce).

---

## Bonus

### B1. gdansk.pl – Wydarzenia (oficjalny kalendarz miasta)
- https://www.gdansk.pl/wydarzenia: SSR, 55 linków `…/wydarzenia/{slug},w,{id}`.
- Strona szczegółów (`.event-details`): kategoria, `h1`, „Data:”, „Godzina:”, „Miejsce:”, „Organizator:”, og:image. JSON-LD to błędny `NewsArticle` (puste pola).
- Wewnętrzne API `https://api2.multimediagdansk.pl/wydarzenias.json?page=1&per_page=999&dataOd=…&dataDo=…` zwraca `401 JWT Token not found`. Token Bearer pochodzi z cookie `GCMATABA`. Nie próbowano go pozyskać (wymagałoby obchodzenia autoryzacji), więc **nie używać bez zgody GCM**.
- Prawa: jak w pkt 1 (dozwolony użytek).
- **Adapter `gdanskpl` (2026-12-01):** tylko publiczny HTML (robots.txt nie blokuje `/wydarzenia/`).
  `/wydarzenia` ma ~61 unikalnych kart (polecane + sekcje), ale **nie wszystkie** wydarzenia, więc
  pobieramy też strony kategorii `/wydarzenia/{slug}` (koncerty, teatr-film, sport-rekreacja, wystawy,
  warsztaty, spotkania, konferencje-wyklady, targi, okolicznosciowe, opera; slug dopasowuje początek
  nazwy). Kalendarz „Zaplanuj swój czas” i `/hapi/wydarzenia` też wymagają JWT – nieużywane.
  Karty nie mają roku; rekord powstaje ze strony szczegółów: „Data:” (z rokiem; także zakresy i listy
  dni „5 i 12 grudnia”), „Godzina:”, „Miejsce:”, „Wstęp:”, „Organizator:”, opis, og:image,
  współrzędne pinezki (`const position = {lat, lng}`). Brak pola dostępności. Godzina „00:xx” to
  wartość zastępcza CMS → None. Live: ~66 wydarzeń w oknie 14 dni, ~25 scalonych z gak/jestemzgdanska.

### B2. Otwarte dane Gdańsk (CKAN)
- https://ckan.multimediagdansk.pl/ (adres `otwartedane.gdansk.pl` nie odpowiadał). 67 zbiorów, głównie **CC-BY**. `robots.txt`: `Disallow: /api/`, `Crawl-Delay: 10`.
- Przydatne:
  - `kluby-spo` (kluby sportowe, XLSX)
  - `granice-dzielnic-w-gdansku` (do przypisania dzielnicy)
  - `tristar` (ZTM)
  - `mevo` (rowery)
  - `ewidencja-zabytkow-gdansk`
  - `kultura-w-gdansku` to tylko **statystyki** (CSV 2000–2023), nie lista instytucji ani wydarzeń.
- **Brak zbioru wydarzeń i brak zbioru o dostępności miejsc.**

### B3. ZTM Gdańsk GTFS
- Zbiór https://ckan.multimediagdansk.pl/dataset/tristar (org. ZTM Gdańsk, CC-BY, aktualizowany codziennie, `metadata_modified` 2026-12-01).
- GTFS: `https://ckan.multimediagdansk.pl/dataset/c24aa637-3619-4dc2-a171-a23eec8f2172/resource/30e783e4-2bec-4a7d-bb22-ee3e3b26ca96/download/gtfsgoogle.zip`
- Real-time: `https://ckan2.multimediagdansk.pl/departures?stopId={id}`, `.../gpsPositions?v=2`, oraz `stops.json`, `routes.json` itd.
- Osobny „Regulamin korzystania z danych” (PDF w zbiorze, *treść niezweryfikowana*).

---

## Rekomendacja: od czego zacząć

1. **UG – JSON:API** (`node--wydarzenie`): czyste, strukturalne dane (data+godzina ISO, miejsce, organizator), bez scrapingu, bez ryzyka prawnego. ~1 h pracy. Mały wolumen, ale idealny „pierwszy adapter” i wzorzec.
2. **NCK – JSON:API** (`node--events_news`): ten sam mechanizm co UG (wspólny klient Drupal JSON:API). Daje cenę („Wstęp”) i **dostępność** („Udogodnienia”). Godzinę parsujemy z `body`, wydarzenia spoza Gdańska odfiltrowujemy.
3. **Jestem z Gdańska**: jedno zapytanie na dzień daje ~20 wydarzeń „na dziś” z godziną i adresem (`aria-label`), a szczegóły dają cenę i GPS. Źródło miejskie (GOT), robots bez ograniczeń. Najlepiej pasuje do idei aplikacji.
4. **Kalendarium IKM** (https://ikm.gda.pl/kalendarium/): prosty SSR, data+godzina+miejsce+bilety na liście, robots bez ograniczeń.
5. **GAK** (gak.gda.pl): dużo bezpłatnych zajęć w dzielnicach, pola „wstęp/adres/dla kogo” na stronach szczegółów. Średnia trudność (polskie daty, zakresy).

Uzupełniająco (POI, nie wydarzenia): **Domy i Kluby Sąsiedzkie (KML)**, **Kluby sportowe (CKAN CC-BY)**, **GTFS ZTM** do dojazdu.

Odkładamy:
- **Trójmiasto.pl**: najlepsze technicznie (JSON-LD), ale komercyjne i z sygnałami ograniczeń. Ewentualnie później, tylko fakty + link, po decyzji zespołu lub zgodzie portalu.
- **gr3miasto**: najpierw przeczytać regulamin PDF.
- **PG**: tylko ~4 wydarzenia.
- **API gdansk.pl**: wymaga JWT.

Wspólne zasady implementacji:
- Każdy rekord ma `source_url` (link do strony wydarzenia) i `source_name`.
- Brakujące pola zostawiamy jako `null`, nigdy nie zgadujemy ceny ani godziny. Dotyczy to zwłaszcza NCK (`field_date_start`) i Trójmiasto (`T00:00`).
- Cache + odświeżanie 1–4×/dobę, ≥1 s odstępu między zapytaniami, uczciwy User-Agent z kontaktem.
