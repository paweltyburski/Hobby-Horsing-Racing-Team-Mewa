import MiniSearch from 'minisearch'
import type { Ev } from './types'
import { hourOf, todayIso } from './time'

/**
 * Wyszukiwanie wydarzeń na żywo, w całości w aplikacji (bez serwera).
 *
 * Jak w Google (Vertex AI Search) zapytanie dzielimy na dwie części:
 * 1. filtry, które rozumiemy (dzień, pora, okolica, cena, dla kogo, pod dachem): muszą być spełnione;
 * 2. resztę tekstu: szukamy jej w tytule, miejscu, dzielnicy, kategorii, odbiorcach i opisie, z wagami pól,
 *    dopasowaniem początku słowa (wynik w trakcie pisania) i tolerancją literówek.
 * Polski: bez znaków diakrytycznych i z obcięciem końcówek (koncerty, koncertu → koncert).
 */

export const fold = (s: string) =>
  s.toLowerCase().replace(/ł/g, 'l').normalize('NFD').replace(/[̀-ͯ]/g, '')

/** Obcięcie końcówek: najprostszy skuteczny stemmer dla języków fleksyjnych. */
const stem = (w: string) => (w.length > 6 ? w.slice(0, 6) : w)

const STOP = new Set(['w', 'we', 'na', 'o', 'od', 'do', 'po', 'i', 'a', 'dla', 'z', 'ze', 'kolo', 'przy', 'obok', 'mnie',
  'cos', 'gdzie', 'co', 'jest', 'sa', 'chce', 'ide', 'isc', 'jakis', 'jakies', 'moze', 'sie', 'ten', 'ta', 'to', 'pod', 'nad', 'u'])

/** Słowa, którymi ludzie szukają danej kategorii. */
const CATEGORY_WORDS: Record<string, string> = {
  muzyka: 'muzyka koncert koncerty muzyczny jazz rock recital festiwal dj',
  teatr: 'teatr spektakl przedstawienie sztuka teatralna kabaret',
  film: 'film kino seans pokaz filmowy',
  wystawa: 'wystawa galeria muzeum sztuka ekspozycja wernisaz',
  taniec: 'taniec tance potancowka balet',
  literatura: 'literatura ksiazka czytanie autor poezja biblioteka',
  warsztaty: 'warsztaty zajecia kurs',
  wyklad: 'wyklad nauka prelekcja spotkanie naukowe',
  sport: 'sport ruch joga bieg trening fitness pilates rower',
  spacer: 'spacer wycieczka zwiedzanie przewodnik',
  spotkanie: 'spotkanie rozmowa dyskusja',
  inne: '',
}

export type Place = { name: string; lat: number; lng: number; kind: 'district' | 'landmark' }

export type Parsed = {
  text: string
  day: 0 | 1 | null
  from: number | null
  to: number | null
  free: boolean
  kids: boolean
  seniors: boolean
  indoor: boolean
  outdoor: boolean
  accessible: boolean
  near: 'me' | null
  districts: string[]
  landmark: Place | null
  chips: string[]
}

const MOMENTS: [RegExp, number, number, string][] = [
  [/\brano\b|\brankiem\b|\bporanek\b/, 6, 11, 'rano'],
  [/\bprzed ?poludniem\b/, 9, 12, 'przed południem'],
  [/\bpo ?poludniu\b|\bpopoludni\w*/, 14, 18, 'po południu'],
  [/\bw poludnie\b|\bpoludnie\b/, 11, 14, 'w południe'],
  [/\bwieczor\w*|\bwieczo\w*/, 17, 22.5, 'wieczorem'],
  [/\bw nocy\b|\bnoc\w*/, 21, 24, 'w nocy'],
]

/** Słowa z nazw miejsc zbyt ogólne, żeby same oznaczały to miejsce („teatr”, „muzeum”). */
const GENERIC = new Set(['teatr', 'muzeum', 'centrum', 'katedra', 'bazylika', 'fontanna', 'molo', 'gdansk', 'glowny', 'europejskie',
  'wojny', 'swiatowej', 'plus', 'arena', 'polsat', 'dolny', 'gorny', 'wielkie', 'male', 'nowy', 'port', 'swiety', 'wojciech', 'gorna', 'poludnie'])

/** Potoczne nazwy okolic → dzielnice. */
const ALIASES: [RegExp, string[]][] = [
  [/\b(stare miasto|starowk\w*|glowne miasto|dlugi targ|dlugiej|centrum|srodmiesci\w*)\b/, ['Śródmieście']],
  [/\bprzymorz\w*/, ['Przymorze Małe', 'Przymorze Wielkie']],
  [/\bjelitkow\w*|\bzabiank\w*/, ['Żabianka-Wejhera-Jelitkowo-Tysiąclecia']],
]

function matchPlace(tokens: string[], places: Place[]): Place[] {
  // słowo pasuje do miejsca, gdy zgadzają się 4 pierwsze litery słowa z nazwy (Oliwie → Oliwa, Wrzeszczu → Wrzeszcz)
  const hits: Place[] = []
  for (const p of places) {
    const words = fold(p.name).split(/[\s-]+/).filter(w => w.length >= 4 && !GENERIC.has(w))
    if (tokens.some(t => t.length >= 5 || words.includes(t) ? words.some(w => w.slice(0, 4) === t.slice(0, 4)) : false)) hits.push(p)
  }
  return hits
}

/** Słowa, które rozpoznajemy już w trakcie pisania (od 4 liter): „wiecz” → wieczorem. */
const KEYWORDS = ['wieczorem', 'popoludniu', 'rano', 'jutro', 'dzisiaj', 'teraz', 'bezplatne', 'darmowe', 'dzieci', 'seniorzy', 'plener', 'dostepne', 'blisko']

export function parseQuery(raw: string, places: Place[], nowH: number): Parsed {
  let base = fold(raw)
  const last = base.match(/([a-z]{4,})$/)
  if (last) { const kw = KEYWORDS.find(k => k.startsWith(last[1]) && k !== last[1]); if (kw) base = base.slice(0, -last[1].length) + kw }
  let q = ' ' + base + ' '
  const p: Parsed = { text: '', day: null, from: null, to: null, free: false, kids: false, seniors: false, indoor: false,
    outdoor: false, accessible: false, near: null, districts: [], landmark: null, chips: [] }
  const take = (re: RegExp) => { const m = q.match(re); if (m) q = q.replace(re, ' '); return m }

  if (take(/\b(dzis|dzisiaj)\b/)) { p.day = 0; p.chips.push('Dziś') }
  if (take(/\bjutr\w*/)) { p.day = 1; p.chips.push('Jutro') }
  if (take(/\b(teraz|zaraz|w tej chwili)\b/)) { p.day = 0; p.from = nowH; p.to = nowH + 1.5; p.chips.push('Teraz') }
  for (const [re, a, b, label] of MOMENTS) {
    if (take(re)) { p.from = a; p.to = b; p.chips.push(label.charAt(0).toUpperCase() + label.slice(1)); break }
  }
  let m = take(/\b(o|okolo|kolo|na)\s+(\d{1,2})(?::(\d{2}))?\b/)
  if (m) { const h = +m[2] + (m[3] ? +m[3] / 60 : 0); if (h >= 6 && h <= 23.99) { p.from = h - 0.5; p.to = h + 1.5; p.chips.push(`Około ${m[2]}:${m[3] ?? '00'}`) } }
  m = take(/\b(od|po)\s+(\d{1,2})(?::(\d{2}))?\b/)
  if (m) { const h = +m[2] + (m[3] ? +m[3] / 60 : 0); p.from = h; p.to = p.to && p.to > h ? p.to : 24; p.chips.push(`Od ${m[2]}:${m[3] ?? '00'}`) }
  m = take(/\b(przed|do)\s+(\d{1,2})(?::(\d{2}))?\b/)
  if (m) { const h = +m[2] + (m[3] ? +m[3] / 60 : 0); p.to = h; p.from = p.from ?? 6; p.chips.push(`Przed ${m[2]}:${m[3] ?? '00'}`) }
  m = take(/\b(\d{1,2}):(\d{2})\b/)
  if (m) { const h = +m[1] + +m[2] / 60; p.from = h - 0.5; p.to = h + 1.5; p.chips.push(`Około ${m[1]}:${m[2]}`) }

  if (take(/\b(za darmo|darmow\w*|bezplatn\w*|gratis|free|wstep wolny)\b/)) { p.free = true; p.chips.push('Bezpłatne') }
  if (take(/\b(dla )?(dzieci|dziecka|dzieciak\w*|maluch\w*|rodzin\w*|rodzinn\w*)\b/)) { p.kids = true; p.chips.push('Dla dzieci') }
  if (take(/\b(dla )?senior\w*/)) { p.seniors = true; p.chips.push('Dla seniorów') }
  if (take(/\b(pod dachem|w srodku|wewnatrz|w deszcz|na deszcz)\b/)) { p.indoor = true; p.chips.push('Pod dachem') }
  if (take(/\b(plener\w*|na zewnatrz|na dworze|na powietrzu)\b/)) { p.outdoor = true; p.chips.push('Plener') }
  if (take(/\b(dostepn\w*|wozek|wozku|niepelnosprawn\w*|bez barier)\b/)) { p.accessible = true; p.chips.push('♿ Dostępne') }
  if (take(/\b(blisko( mnie)?|w poblizu|kolo mnie|obok mnie|niedaleko)\b/)) { p.near = 'me'; p.chips.push('Blisko mnie') }

  const aliasHits: string[] = []
  for (const [re, names] of ALIASES) if (take(re)) aliasHits.push(...names)
  let tokens = q.split(/[^a-z0-9]+/).filter(t => t && !STOP.has(t))
  const districts = [...places.filter(x => x.kind === 'district' && aliasHits.includes(x.name)), ...matchPlace(tokens, places.filter(x => x.kind === 'district'))]
  const landmarks = matchPlace(tokens, places.filter(x => x.kind === 'landmark'))
  // słowo nazwy miejsca zabieramy z tekstu (zostaje filtrem), chyba że to tylko „gdańsk”
  const placeWords = (pl: Place[]) => new Set(pl.flatMap(x => fold(x.name).split(/[\s-]+/)).filter(w => w.length >= 4 && !GENERIC.has(w)).map(w => w.slice(0, 4)))
  if (districts.length) {
    p.districts = districts.map(d => d.name)
    const pw = placeWords(districts)
    tokens = tokens.filter(t => !(t.length >= 4 && pw.has(t.slice(0, 4))))
    p.chips.push(districts.length > 2 ? `${districts.length} dzielnice` : districts.map(d => d.name).join(', '))
  } else if (landmarks.length) {
    p.landmark = landmarks[0]
    const pw = placeWords([landmarks[0]])
    tokens = tokens.filter(t => !(t.length >= 4 && pw.has(t.slice(0, 4))))
    p.chips = p.chips.filter(c => c !== 'Blisko mnie'); p.near = null
    p.chips.push(`Blisko: ${landmarks[0].name}`)
  }
  p.text = tokens.filter(t => t !== 'gdansk' && t !== 'gdansku').join(' ')
  return p
}

type Doc = { id: string; title: string; place: string; district: string; tags: string; audience: string; desc: string; org: string }

export function buildIndex(events: Ev[]): MiniSearch<Doc> {
  const ms = new MiniSearch<Doc>({
    fields: ['title', 'place', 'district', 'tags', 'audience', 'desc', 'org'],
    storeFields: ['id'],
    processTerm: t => { const f = fold(t); return f.length < 2 || STOP.has(f) ? null : stem(f) },
    searchOptions: {
      boost: { title: 3, tags: 2, place: 1.8, district: 1.5, audience: 1.5, org: 1, desc: 0.8 },
      prefix: true,
      fuzzy: (term: string) => (term.length >= 6 ? 0.25 : term.length >= 4 ? 1 : false),
      combineWith: 'AND',
      weights: { fuzzy: 0.15, prefix: 0.5 },
    },
  })
  const seen = new Set<string>()
  ms.addAll(events.filter(e => (seen.has(e.id) ? false : (seen.add(e.id), true))).map(e => ({
    id: e.id,
    title: e.title,
    place: [e.venue_name, e.address].filter(Boolean).join(' '),
    district: e.district ?? '',
    tags: [e.category, CATEGORY_WORDS[e.category] ?? '', e.category_raw ?? ''].join(' '),
    audience: e.audience_raw ?? '',
    desc: e.description_short ?? '',
    org: e.organizer ?? '',
  })))
  return ms
}

const km = (a: { lat: number; lng: number }, b: { lat: number; lng: number }) => {
  const r = Math.PI / 180, R = 6371
  const x = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lng - a.lng) * r / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(x))
}

/** Godziny wydarzenia danego dnia (wielodniowe: godziny dnia jak w źródle). */
function span(e: Ev): [number, number] | null {
  if (!e.start) return e.all_day ? [6, 24] : null
  const s = hourOf(e.start)
  const en = e.end ? hourOf(e.end) : s + 1.5
  return [s, en > s ? en : 24]
}

export type Hit = { ev: Ev; day: 0 | 1; score: number; terms: string[] }

/** Wydarzenie trwa danego dnia? */
const onDay = (e: Ev, iso: string) => e.start_date <= iso && (e.end_date ?? e.start_date) >= iso

export type SearchResult = { parsed: Parsed; hits: Hit[]; relaxed: string | null }

/** Wyszukiwanie; gdy filtry nic nie zostawią, luzujemy je po kolei (okolica, potem pora) i mówimy to wprost. */
export function runSearch(raw: string, index: MiniSearch<Doc>, byId: Map<string, Ev>, places: Place[],
  ctx: { nowH: number; me: { lat: number; lng: number } | null }): SearchResult {
  const parsed = parseQuery(raw, places, ctx.nowH)
  let hits = searchWith(parsed, index, byId, ctx)
  let relaxed: string | null = null
  if (!hits.length && (parsed.districts.length || parsed.landmark) && (parsed.text || parsed.free || parsed.kids)) {
    const where = parsed.landmark ? `blisko: ${parsed.landmark.name}` : parsed.districts.length > 2 ? 'w tej okolicy' : `w: ${parsed.districts.join(', ')}`
    hits = searchWith({ ...parsed, districts: [], landmark: null }, index, byId, ctx)
    if (hits.length) relaxed = `Nic ${where}. Pokazuję z całego Gdańska.`
  }
  if (!hits.length && parsed.from != null && (parsed.text || parsed.free || parsed.kids)) {
    hits = searchWith({ ...parsed, from: null, to: null, districts: [], landmark: null }, index, byId, ctx)
    if (hits.length) relaxed = 'Nic o tej porze. Pokazuję o innych godzinach.'
  }
  return { parsed, hits, relaxed }
}

function searchWith(parsed: Parsed, index: MiniSearch<Doc>, byId: Map<string, Ev>,
  ctx: { nowH: number; me: { lat: number; lng: number } | null }): Hit[] {
  const today = todayIso(), tomorrow = todayIso(1)
  let scored: { id: string; score: number; terms: string[] }[]
  if (parsed.text) {
    scored = index.search(parsed.text).map(r => ({ id: r.id as string, score: r.score, terms: r.terms }))
    // nic? najpierw luźniej z literówkami („jga” → joga), potem dowolne ze słów
    if (!scored.length) scored = index.search(parsed.text, { fuzzy: 1 }).map(r => ({ id: r.id as string, score: r.score * 0.7, terms: r.terms }))
    if (!scored.length) scored = index.search(parsed.text, { combineWith: 'OR' }).map(r => ({ id: r.id as string, score: r.score * 0.5, terms: r.terms }))
    // odcinamy przypadkowe dopasowania (literówka w opisie), gdy są dużo słabsze od najlepszego
    const top = Math.max(0, ...scored.map(s => s.score))
    scored = scored.filter(s => s.score >= top * 0.25)
  } else scored = [...byId.keys()].map(id => ({ id, score: 1, terms: [] }))
  const maxText = Math.max(1, ...scored.map(s => s.score))

  const center = parsed.near === 'me' ? ctx.me : parsed.landmark
  const hits: Hit[] = []
  for (const s of scored) {
    const e = byId.get(s.id)
    if (!e) continue
    const days: (0 | 1)[] = parsed.day != null ? [parsed.day] : [0, 1]
    const day = days.find(d => onDay(e, d === 0 ? today : tomorrow))
    if (day == null) continue
    const sp = span(e)
    // dziś bez podanej pory: pomijamy to, co już się skończyło
    if (day === 0 && parsed.from == null && sp && sp[1] <= ctx.nowH) continue
    if (parsed.from != null && parsed.to != null) {
      if (!sp || sp[1] <= parsed.from || sp[0] >= parsed.to) continue
    }
    if (parsed.free && e.price.kind !== 'free') continue
    if (parsed.indoor && e.indoor.value !== true) continue
    if (parsed.outdoor && e.indoor.value !== false) continue
    const aud = fold(e.audience_raw ?? '')
    if (parsed.kids && !/dzieci|rodzin|dziecko|malu/.test(aud) && !/dzieci|rodzin/.test(fold(e.title))) continue
    if (parsed.seniors && !/senior/.test(aud + fold(e.title))) continue
    if (parsed.accessible && !(e.accessibility && (e.accessibility.step_free || e.accessibility.declared_accessible || e.accessibility.elevator))) continue
    if (parsed.districts.length && !(e.district && parsed.districts.includes(e.district))) continue
    let dist: number | null = null
    if (center && e.geo) {
      dist = km(center, e.geo)
      if (parsed.landmark && dist > 1.5) continue
    } else if (parsed.landmark) continue

    // ranking: tekst + to, co dzieje się teraz albo zaraz + odległość
    let score = parsed.text ? s.score / maxText : 0.5
    if (day === 0 && sp) {
      if (sp[0] <= ctx.nowH && ctx.nowH < sp[1]) score += 0.25
      else if (sp[0] > ctx.nowH && sp[0] - ctx.nowH < 2) score += 0.2
      else if (sp[0] > ctx.nowH) score += 0.1
    }
    if (day === 1) score -= 0.05
    if (dist != null) score += Math.max(0, 0.4 - dist * 0.08)
    if (!e.geo) score -= 0.2
    hits.push({ ev: e, day, score, terms: s.terms })
  }
  hits.sort((a, b) => b.score - a.score || (a.ev.start ?? '9').localeCompare(b.ev.start ?? '9'))
  // to samo wydarzenie z dwóch portali (ten sam tytuł, dzień i godzina) pokazujemy raz
  const seen = new Set<string>()
  const unique = hits.filter(h => { const k = `${fold(h.ev.title)}|${h.day}|${h.ev.start ?? ''}`; if (seen.has(k)) return false; seen.add(k); return true })
  return unique
}

/** Podświetlenie dopasowanych słów w tytule: zwraca fragmenty [tekst, czy zaznaczony]. */
export function highlight(text: string, terms: string[]): [string, boolean][] {
  if (!terms.length) return [[text, false]]
  const f = fold(text)
  const marks = new Array(text.length).fill(false)
  for (const t of terms) {
    const re = new RegExp(`(^|[^a-z0-9])(${t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'g')
    let m: RegExpExecArray | null
    while ((m = re.exec(f))) { const st = m.index + m[1].length; for (let i = st; i < st + m[2].length; i++) marks[i] = true }
  }
  const out: [string, boolean][] = []
  for (let i = 0; i < text.length; i++) {
    const last = out[out.length - 1]
    if (last && last[1] === marks[i]) last[0] += text[i]
    else out.push([text[i], marks[i]])
  }
  return out
}

/** Ostatnie wyszukiwania (na telefonie, nic nie idzie na serwer). */
export const recent = {
  get: (): string[] => { try { return JSON.parse(localStorage.getItem('mewa.recent') ?? '[]') } catch { return [] } },
  add: (q: string) => {
    const v = q.trim()
    if (v.length < 2) return
    localStorage.setItem('mewa.recent', JSON.stringify([v, ...recent.get().filter(x => x !== v)].slice(0, 5)))
  },
}
