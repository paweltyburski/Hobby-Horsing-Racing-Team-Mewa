import { useEffect, useRef, useState } from 'react'
import { ConversationProvider, useConversation } from '@elevenlabs/react'
import { api, API } from './api'
import type { District, Ev, Plan } from './types'
import { hhmm, hourOf, nowHour, todayIso } from './time'
import Gull from './Gull'

const AGENT_ID = (import.meta.env.VITE_ELEVENLABS_AGENT_ID as string | undefined) ?? ''

export type MascotTools = {
  setTime: (h: number) => void
  showPlace: (lat: number, lng: number) => void
  showPlan: (p: Plan) => void
  showEvents: (ids: string[]) => void
  setSimpleMode: (on: boolean) => void
  simulateRain: (h: number | null) => void
  getPlan: () => Plan | null
}

// Profile rozmówcy: głos i sposób mówienia dopasowane do osoby (C2, próg 9 pkt)
const PROFILES = {
  zwykly: { label: 'Zwykle', lang: 'pl', speed: 1.0, profile: 'ogólny' },
  senior: { label: 'Senior: wolniej i wyraźnie', lang: 'pl', speed: 0.82, profile: 'senior (mów wolno, prosto, krótkie zdania)' },
  student: { label: 'Student: szybko i tanio', lang: 'pl', speed: 1.1, profile: 'student (luźno, akcent na darmowe i tanie)' },
  rodzina: { label: 'Rodzina z dziećmi', lang: 'pl', speed: 1.0, profile: 'rodzina z dziećmi' },
  uk: { label: 'Українська', lang: 'uk', speed: 0.95, profile: 'osoba ukraińskojęzyczna (odpowiadaj po ukraińsku)' },
  en: { label: 'English', lang: 'en', speed: 1.0, profile: 'English speaker (answer in English)' },
} as const
type ProfileKey = keyof typeof PROFILES

type Line = { who: 'mewa' | 'ty'; text: string }

function compactEvent(e: Ev) {
  return {
    id: e.id,
    title: e.title,
    start: hhmm(e.start),
    end: hhmm(e.end),
    place: [e.venue_name, e.address].filter(Boolean).join(', ') || null,
    district: e.district,
    price: e.price.kind === 'free' ? 'bezpłatne' : e.price.min != null ? `${e.price.min} zł` : e.price.kind === 'paid' ? 'płatne, kwoty źródło nie podaje' : null,
    indoor: e.indoor.value,
    accessibility: e.accessibility ? Object.entries(e.accessibility).filter(([k, v]) => v === true && k !== 'origin').map(([k]) => k) : null,
    distance_km: e.distance_km,
    source: e.sources[0]?.display_name,
    added_by_organizer: e.added_by === 'organizator',
  }
}

function compactPlan(p: Plan) {
  return {
    plan_id: p.id,
    start: p.start_label,
    summary: p.summary,
    change: p.change_summary,
    items: p.items.map(i => ({
      kind: i.kind, from: i.start, to: i.end, title: i.title, detail: i.detail,
      event_id: i.event?.id, cost: i.kind === 'event' ? (i.cost_known ? i.cost_pln : 'cena nieznana') : i.cost_pln,
      rain_risk: i.rain_risk || undefined, end_unknown: i.assumed_end || undefined,
    })),
    total_cost_pln: p.total_cost_pln,
    unknown_prices: p.unknown_cost_titles,
    plan_b: p.plan_b.map(b => ({ instead_of: b.instead_of_title, alternative: b.alternative.title, reason: b.reason })),
    warnings: p.warnings,
    rain_hours: p.rain_hours,
  }
}

function MascotInner({ tools, date }: { tools: MascotTools; date: string }) {
  const [open, setOpen] = useState(false)
  const [profile, setProfile] = useState<ProfileKey>('zwykly')
  const [lines, setLines] = useState<Line[]>([])
  const [text, setText] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const districts = useRef<District[]>([])
  const toolsRef = useRef(tools)
  const dateRef = useRef(date)
  useEffect(() => { toolsRef.current = tools; dateRef.current = date })
  useEffect(() => { api.districts().then(d => { districts.current = d }).catch(() => {}) }, [])

  const findDistrict = (name?: string) => {
    if (!name) return null
    const f = (s: string) => s.toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu, '').replace('ł', 'l')
    const n = f(name)
    const alias: Record<string, string> = { morena: 'piecki-migowo', zaspa: 'zaspa-mlyniec', orunia: 'orunia - swiety wojciech - lipce', wrzeszcz: 'wrzeszcz dolny', przymorze: 'przymorze wielkie', centrum: 'srodmiescie', 'stare miasto': 'srodmiescie', 'glowne miasto': 'srodmiescie' }
    const target = alias[n] ?? n
    return districts.current.find(d => f(d.name) === target) ?? districts.current.find(d => f(d.name).includes(target)) ?? null
  }
  const dayOf = (day?: string) => (day === 'tomorrow' ? todayIso(1) : dateRef.current)

  const clientTools = {
    search_events: async (p: { day?: string; from_hour?: number; to_hour?: number; free_only?: boolean; indoor_only?: boolean; query?: string; district?: string }) => {
      const day = dayOf(p.day)
      const d = findDistrict(p.district)
      const qs = new URLSearchParams({ date: day, limit: '500' })
      if (p.free_only) qs.set('free', 'true')
      if (p.indoor_only) qs.set('indoor', 'true')
      if (p.query) qs.set('q', p.query)
      if (d) { qs.set('lat', String(d.lat)); qs.set('lng', String(d.lng)); qs.set('sort', 'distance') }
      const res = await fetch(`${API}/events?${qs}`).then(r => r.json())
      const from = p.from_hour ?? (day === todayIso() ? nowHour() - 0.5 : 0)
      const to = p.to_hour ?? 24
      const items = (res.items as Ev[]).filter(e => e.start && hourOf(e.start) >= from && hourOf(e.start) <= to)
      if (p.from_hour != null) toolsRef.current.setTime(p.from_hour)
      return JSON.stringify({ count: items.length, events: items.slice(0, 8).map(compactEvent),
        note: items.length === 0 ? 'Brak wydarzeń z godziną w tym oknie. Zaproponuj inną porę albo inne kryteria.' : undefined })
    },
    build_plan: async (p: { start: string; day?: string; from_time: string; to_time: string; budget_pln?: number; interests?: string[]; reduced_ticket?: boolean }) => {
      let start: { lat: number; lng: number; label: string } | null = null
      if (/moja|my location|моя/i.test(p.start)) {
        start = await new Promise(resolve => navigator.geolocation?.getCurrentPosition(
          pos => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude, label: 'Moja lokalizacja' }), () => resolve(null)))
      } else {
        const d = findDistrict(p.start)
        if (d) start = { lat: d.lat, lng: d.lng, label: d.name }
      }
      if (!start) return JSON.stringify({ error: `Nie znam miejsca „${p.start}”. Zapytaj o dzielnicę Gdańska.` })
      try {
        const plan = await api.plan({ start, date: dayOf(p.day), from_time: p.from_time, to_time: p.to_time,
          budget_pln: p.budget_pln ?? null, interests: p.interests ?? [], reduced_ticket: !!p.reduced_ticket })
        toolsRef.current.showPlan(plan)
        return JSON.stringify(compactPlan(plan))
      } catch (e) { return JSON.stringify({ error: (e as Error).message }) }
    },
    change_plan: async (p: { command: string; event_id?: string }) => {
      const cur = toolsRef.current.getPlan()
      if (!cur) return JSON.stringify({ error: 'Nie ma jeszcze planu. Najpierw build_plan.' })
      const cmd = p.command === 'replace' ? `replace:${p.event_id ?? ''}` : p.command
      try {
        const plan = await api.change(cur.id, cmd)
        toolsRef.current.showPlan(plan)
        return JSON.stringify(compactPlan(plan))
      } catch (e) { return JSON.stringify({ error: (e as Error).message }) }
    },
    get_weather: async (p: { day?: string }) => {
      const w = await api.weather(dayOf(p.day), null)
      const rain = w.hours.filter(h => h.rain).map(h => h.hour)
      return JSON.stringify({ source: w.source, sunset: w.sunset, rain_hours: rain,
        hours: w.hours.filter(h => h.hour >= 8 && h.hour <= 22).map(h => ({ h: h.hour, temp: h.temperature_c, rain_mm: h.precipitation_mm })) })
    },
    set_time: (p: { hour: number }) => { toolsRef.current.setTime(Number(p.hour)) },
    show_events: (p: { event_ids: string[] }) => { toolsRef.current.showEvents(p.event_ids ?? []) },
    set_simple_mode: (p: { on: boolean }) => { toolsRef.current.setSimpleMode(!!p.on) },
  }

  const conv = useConversation({
    clientTools,
    onMessage: (m: { message: string; source?: string; role?: string }) => {
      const who = (m.source ?? m.role) === 'user' ? 'ty' : 'mewa'
      setLines(l => [...l.slice(-30), { who, text: m.message }])
    },
    onError: (msg: string) => setErr(String(msg)),
  })

  const connected = conv.status === 'connected'
  const connecting = conv.status === 'connecting'

  async function start(textOnly = false) {
    setErr(null)
    if (!AGENT_ID) { setErr('Brak VITE_ELEVENLABS_AGENT_ID w pliku .env frontendu.'); return }
    const pr = PROFILES[profile]
    try {
      if (!textOnly) await navigator.mediaDevices.getUserMedia({ audio: true })
      const now = new Date()
      conv.startSession({
        agentId: AGENT_ID,
        connectionType: textOnly ? 'websocket' : 'webrtc',
        textOnly,
        dynamicVariables: {
          today: todayIso(),
          weekday: now.toLocaleDateString('pl-PL', { weekday: 'long', timeZone: 'Europe/Warsaw' }),
          now_time: now.toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Warsaw' }),
          profile: pr.profile,
          // Agent ma w pierwszym zdaniu i prompcie zmienne z webhooka telefonicznego; w aplikacji
          // nie znamy rozmówcy, a bez nich ElevenLabs odrzuca rozmowę („Missing required dynamic variables”).
          user_greeting: '',
          user_name: '',
          user_profile: 'nieznany rozmówca (bez konta)',
        },
        overrides: {
          agent: { language: pr.lang as 'pl' },
          tts: { speed: pr.speed },
          conversation: { maxDurationSeconds: 1200, textOnly },
        },
      })
    } catch (e) { setErr(`Brak dostępu do mikrofonu: ${(e as Error).message}. Możesz pisać.`) }
  }

  return (
    <>
      <button id="mascot-btn" className={`mascot${connected ? ' mascot--live' : ''}${conv.isSpeaking ? ' mascot--speaking' : ''}`}
        aria-label="Zapytaj Mewę" aria-expanded={open} onClick={() => setOpen(o => !o)}>
        {!open && !connected && <span className="mascot__bub">Zapytaj mnie</span>}
        <Gull size={64} ring={connected ? '#00a4ff' : undefined} />
      </button>
      {open && (
        <section className="mascotpanel" aria-label="Rozmowa z Mewą">
          <header className="mascotpanel__head">
            <b>Mewa</b>
            <span className="hint">{connected ? (conv.isSpeaking ? 'mówi…' : 'słucha…') : connecting ? 'łączę…' : 'asystent głosowy'}</span>
            <button className="sheet__close" onClick={() => setOpen(false)} aria-label="Zamknij">✕</button>
          </header>
          {!connected && (
            <label className="field"><span>Jak mam mówić?</span>
              <select value={profile} onChange={e => setProfile(e.target.value as ProfileKey)}>
                {Object.entries(PROFILES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              </select>
            </label>
          )}
          <div className="mascotpanel__log" aria-live="polite">
            {lines.length === 0 && <p className="hint">Zapytaj np. „Co mogę dziś robić za darmo na Zaspie?” albo „Ułóż mi dzień od 12 do 20, mam 50 zł, lubię muzykę”.</p>}
            {lines.map((l, i) => <p key={i} className={`line line--${l.who}`}>{l.text}</p>)}
          </div>
          {err && <p className="err" role="alert">{err}</p>}
          <div className="row">
            {!connected ? (
              <>
                <button className="cta" disabled={connecting} onClick={() => start(false)}>🎙 Porozmawiaj</button>
                <button className="chip" disabled={connecting} onClick={() => start(true)}>⌨️ Pisz</button>
              </>
            ) : (
              <button className="chip" onClick={() => conv.endSession()}>Zakończ rozmowę</button>
            )}
          </div>
          {connected && (
            <form className="row" onSubmit={e => { e.preventDefault(); if (text.trim()) { conv.sendUserMessage(text.trim()); setLines(l => [...l, { who: 'ty', text: text.trim() }]); setText('') } }}>
              <input className="grow" value={text} onChange={e => setText(e.target.value)} placeholder="Napisz do Mewy…" aria-label="Wiadomość do Mewy" />
              <button className="chip">Wyślij</button>
            </form>
          )}
        </section>
      )}
    </>
  )
}

export default function Mascot(props: { tools: MascotTools; date: string }) {
  return <ConversationProvider><MascotInner {...props} /></ConversationProvider>
}
