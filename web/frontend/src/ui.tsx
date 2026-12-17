import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import cup from '../../../app/static/league-cup.svg'
import type { Cell, Kind, Row, Snapshot } from './data'

export type Lang = 'en' | 'es'
export type ViewProps = { snapshot: Snapshot; lang: Lang }
export const copy = (lang: Lang, en: string, es: string) => lang === 'es' ? es : en
export const entityUrl = (kind: Kind, tag: string) => `/${kind}/${encodeURIComponent(tag)}`
export const fmt = (lang: Lang, value: number | null, digits = 2) =>
  value === null ? '—' : new Intl.NumberFormat(lang, { maximumFractionDigits: digits }).format(value)
export const percent = (lang: Lang, value: number | null) => value === null ? '—' :
  new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 2 }).format(value / 100)
export const badgeUrl = (value: unknown) => typeof value === 'string' &&
  /^https:\/\/api-assets\.clashofclans\.com\/badges\//u.test(value) ? value : null
export function seasonLabel(lang: Lang, season: string) {
  if (!season) return copy(lang, 'All history', 'Todo el histórico')
  const month = season.slice(0, 7)
  const label = new Intl.DateTimeFormat(lang, { month: 'long', year: 'numeric', timeZone: 'UTC' })
    .format(new Date(`${month}-01T00:00:00Z`))
  const title = label[0].toLocaleUpperCase(lang) + label.slice(1)
  return month === new Date().toISOString().slice(0, 7) ? `${title} · ${copy(lang, 'in progress', 'en curso')}` : title
}
export function divisionLabel(lang: Lang, name: string) {
  if (lang === 'en') return name
  const names: Record<string, string> = { Bronze: 'Bronce', Silver: 'Plata', Gold: 'Oro',
    Crystal: 'Cristal', Master: 'Maestros', Champion: 'Campeones', Titan: 'Titanes', Legend: 'Leyendas' }
  const [tier, level] = name.split(' League ')
  if (name === 'Legend League') return 'Liga de Leyendas'
  return level && names[tier] ? `Liga de ${names[tier]} ${level}` : name
}

export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, dependencies: readonly unknown[]) {
  const [attempt, retry] = useState(0)
  const identity = useMemo(() => ({}), [...dependencies, attempt])
  const [state, set] = useState<{ identity: object; value?: T; error?: true }>()
  useEffect(() => {
    const request = new AbortController()
    load(request.signal).then(
      value => { if (!request.signal.aborted) set({ identity, value }) },
      () => { if (!request.signal.aborted) set({ identity, error: true }) },
    )
    return () => request.abort()
  }, [identity])
  return { ...(state?.identity === identity ? state : {}), retry: () => retry(i => i + 1) }
}

export function Status({ lang, error, retry }: { lang: Lang; error?: boolean; retry?: () => void }) {
  return error ? <div role="alert" className="panel">{copy(lang, 'Data unavailable', 'Datos no disponibles')} ·
    {' '}<button onClick={retry}>{copy(lang, 'Try again', 'Reintentar')}</button></div>
    : <p role="status" className="muted">{copy(lang, 'Loading', 'Cargando')}…</p>
}

export function Empty({ lang, message }: { lang: Lang; message?: string }) {
  return <p className="panel muted" role="status">{message ?? copy(lang, 'No observations', 'Sin observaciones')}</p>
}

export function Cards({ values }: { values: [string, ReactNode, ('cup' | 'star')?][] }) {
  return <dl className={`grid grid-cols-2 gap-3 ${values.length === 3 ? 'lg:grid-cols-3' : values.length >= 4 ? 'lg:grid-cols-4' : ''}`}>{values.map(([key, value, icon]) => (
    <div className="metric-card panel" key={key}><dt className="muted">
      {icon === 'cup' && <img className="metric-icon" src={cup} alt="" />}
      {icon === 'star' && <span className="metric-icon" aria-hidden="true">★</span>}
      {key}</dt><dd className="mt-1">{value}</dd></div>
  ))}</dl>
}

export function LimitedList({ items, more, less }: { items: ReactNode[]; more: (count: number) => string; less: string }) {
  const [expanded, setExpanded] = useState(false)
  const remaining = items.length - 3
  return <>
    {expanded ? items : items.slice(0, 3)}
    {remaining > 0 && <button className="subtle mt-2" aria-expanded={expanded} type="button"
      onClick={() => setExpanded(!expanded)}>{expanded ? less : more(remaining)}</button>}
  </>
}

export function Select({ label, value, options, onChange }: {
  label: string; value: string; options: [string, string][]; onChange: (value: string) => void
}) {
  return <label>{label}<select value={value} onChange={event => onChange(event.target.value)} disabled={!options.length}>
    {options.map(([key, title]) => <option key={key} value={key}>{title}</option>)}
  </select></label>
}

export function readPreference<T>(name: string, fallback: T, storage = localStorage): T {
  try { return JSON.parse(storage.getItem(name) ?? 'null') ?? fallback } catch { return fallback }
}
export function writePreference(name: string, value: unknown, storage = localStorage) {
  try { storage.setItem(name, JSON.stringify(value)) } catch { /* The URL still carries active selections. */ }
}

export function useSelection(key: string) {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const [remembered, store] = useState(() => readPreference<Record<string, string>>(key, {}, sessionStorage))
  const get = (...names: string[]) => names.map(name => params.get(name)).find(value => value !== null) ?? remembered[names[0]] ?? null
  const remember = (values: Record<string, string>) => {
    const preferences = { ...readPreference<Record<string, string>>(key, {}, sessionStorage), ...values }
    writePreference(key, preferences, sessionStorage)
    store(preferences)
  }
  const update = (values: Record<string, string>) => {
    const next = new URLSearchParams(params)
    for (const [name, value] of Object.entries(values)) next.set(name, value)
    remember(values)
    setParams(next, { state })
  }
  const reset = (keep: Record<string, string> = {}) => {
    store({})
    writePreference(key, keep, sessionStorage)
    setParams({ ...Object.fromEntries([...params].filter(([name]) => ['tag', 'lang', 'origen'].includes(name))), ...keep }, { state })
  }
  return { get, update, remember, reset, params }
}

export function allowed(value: string | null, choices: string[], fallback = choices[0] ?? '') {
  return value !== null && choices.includes(value) ? value : fallback
}
export function preferredSeason(choices: string[], adequate: string[] = []) {
  const current = new Date().toISOString().slice(0, 7)
  return adequate.find(month => month.slice(0, 7) < current)
    ?? choices.find(month => month.slice(0, 7) < current) ?? choices[0] ?? ''
}

export function useRecents(key: string) {
  const name = `clanreport.recent.${key}`
  const [values, set] = useState(() => readPreference<string[]>(name, []))
  const remember = (term: string) => {
    if (Array.from(term.replace(/^#+/u, '')).length < 2) return
    const next = [term, ...values.filter(value => value !== term)].slice(0, 4)
    set(next)
    writePreference(name, next)
  }
  return [values, remember] as const
}

const csvCell = (value: unknown) => {
  const raw = value === null || value === undefined ? '' : String(value)
  const safe = typeof value === 'string' && /^[\s]*[=+\-@]/u.test(raw) ? `'${raw}` : raw
  return `"${safe.replaceAll('"', '""')}"`
}

export type Column = {
  key: string; title: string; render?: (row: Row) => ReactNode; exportValue?: (row: Row) => Cell
}
export const column = (key: string, en: string, es: string, lang: Lang): Column =>
  ({ key, title: copy(lang, en, es),
    render: key === 'division_name' ? row => typeof row[key] === 'string' ? divisionLabel(lang, String(row[key])) : '—'
      : key === 'war_type' ? row => row[key] === 'cwl' ? 'CWL' : row[key] === 'normal'
      ? copy(lang, 'Normal wars', 'Guerras normales') : '—'
      : key === 'result' ? row => row[key] === 'win' ? copy(lang, 'Win', 'Victoria')
        : row[key] === 'lose' ? copy(lang, 'Loss', 'Derrota') : row[key] === 'tie' ? copy(lang, 'Tie', 'Empate') : '—'
        : undefined })
export const linkedColumn = (key: string, title: string, kind: Kind, tag: string): Column => ({
  key, title, render: row => typeof row[tag] === 'string'
    ? <Link to={entityUrl(kind, row[tag])}>{row[key] ?? row[tag]}</Link> : row[key] ?? '—',
})

export const TABLE_SEARCH_MIN_ROWS = 13

export function DataTable({ lang, title, rows, columns, pageSize = 25, searchText, compact = false }: {
  lang: Lang; title: string; rows: Row[]; columns: Column[]; pageSize?: number
  compact?: boolean
  /** Translated action shown as the local-search label and placeholder. */
  searchText?: string
}) {
  const showSearch = rows.length >= TABLE_SEARCH_MIN_ROWS
  const searchAction = searchText ?? copy(lang, 'Search table', 'Buscar en la tabla')
  const [sort, setSort] = useState<{ field: string; ascending: boolean }>()
  const [page, setPage] = useState(0)
  const [query, setQuery] = useState('')
  useEffect(() => { setQuery(''); setPage(0) }, [rows])
  const ordered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase(lang)
    const visible = needle ? rows.filter(row => Object.values(row).some(value =>
      value !== null && String(value).toLocaleLowerCase(lang).includes(needle))) : rows
    if (!sort) return visible
    return [...visible].sort((a, b) => {
      const x = a[sort.field], y = b[sort.field]
      if (x == null || y == null) return Number(x == null) - Number(y == null)
      const order = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), lang)
      return sort.ascending ? order : -order
    })
  }, [rows, sort, lang, query])
  const last = Math.max(0, Math.ceil(ordered.length / pageSize) - 1)
  const index = Math.min(page, last)
  function download() {
    const text = [columns.map(col => csvCell(col.title)).join(','),
      ...ordered.map(row => columns.map(col => csvCell(col.exportValue ? col.exportValue(row) : row[col.key])).join(','))].join('\r\n')
    const url = URL.createObjectURL(new Blob(['\uFEFF', text], { type: 'text/csv;charset=utf-8' }))
    const anchor = Object.assign(document.createElement('a'), { href: url, download: 'clanreport.csv' })
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  if (!rows.length) return <Empty lang={lang} />
  return <section className="panel space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2>{title}</h2>
      <div className="flex items-end gap-2">{showSearch && <label>{searchAction}
        <input type="search" placeholder={searchAction} aria-label={searchAction} value={query}
          onChange={event => { setQuery(event.target.value); setPage(0) }} /></label>}
        <button onClick={download}>CSV</button></div></div>
    {!ordered.length && <Empty lang={lang} />}
    <div className="overflow-auto"><table className={compact ? 'w-full text-center compact-table' : 'w-full text-left'}>
      <caption className="sr-only">{title}</caption>
      <thead><tr>{columns.map(col => <th scope="col" key={col.key} aria-sort={
        sort?.field === col.key ? sort.ascending ? 'ascending' : 'descending' : 'none'}>
        <button onClick={() => {
          setSort({ field: col.key, ascending: sort?.field === col.key ? !sort.ascending : true })
          setPage(0)
        }}>{col.title}</button></th>)}</tr></thead>
      <tbody>{ordered.slice(index * pageSize, (index + 1) * pageSize).map((row, i) => <tr key={i}>
        {columns.map(col => <td key={col.key}>{col.render ? col.render(row) :
          typeof row[col.key] === 'number' ? fmt(lang, Number(row[col.key])) : row[col.key] ?? '—'}</td>)}
      </tr>)}</tbody>
    </table></div>
    {last > 0 && <div className="flex items-center gap-2">
      <button disabled={!index} onClick={() => setPage(index - 1)}>{copy(lang, 'Previous', 'Anterior')}</button>
      <span>{index + 1} / {last + 1}</span>
      <button disabled={index === last} onClick={() => setPage(index + 1)}>{copy(lang, 'Next', 'Siguiente')}</button>
    </div>}
  </section>
}

export function Share({ lang, selection = {} }: { lang: Lang; selection?: Record<string, string> }) {
  const [url, setUrl] = useState('')
  const [copied, setCopied] = useState(false)
  return <div>
    <button className="subtle" onClick={async () => {
      const target = new URL(location.href)
      for (const [key, value] of Object.entries(selection)) target.searchParams.set(key, value)
      target.searchParams.set('lang', lang)
      try { await navigator.clipboard.writeText(target.href); setCopied(true) } catch { setUrl(target.href) }
    }}>{copy(lang, 'Share this view', 'Compartir esta vista')}</button>
    {copied && <span role="status"> · {copy(lang, 'Link copied', 'Enlace copiado')}</span>}
    {url && <input readOnly value={url} aria-label={copy(lang, 'Copy this link', 'Copia este enlace')} />}
  </div>
}

export type Saved = { kind: Kind; tag: string; name: string }
const favoritesKey = 'clanreport.favorites.v1'
export function favorites() {
  const stored = readPreference<unknown>(favoritesKey, readPreference<unknown>('clanreport.favorites', []))
  if (!Array.isArray(stored)) return []
  return stored.flatMap(row => {
    const kind = row?.kind ?? (row?.path === 'clanes' ? 'clan' : row?.path === 'jugadores' ? 'player' : null)
    return (kind === 'clan' || kind === 'player') && typeof row.name === 'string' && typeof row.tag === 'string'
      ? [{ kind, tag: row.tag, name: row.name }] : []
  })
}
export function forgetFavorite(entry: Saved) {
  const next = favorites().filter(row => row.kind !== entry.kind || row.tag !== entry.tag)
  writePreference(favoritesKey, next)
  return next
}
export function Favorite({ lang, entry }: { lang: Lang; entry: Saved }) {
  const matches = (row: Saved) => row.kind === entry.kind && row.tag === entry.tag
  const [saved, setSaved] = useState(() => favorites().some(matches))
  return <button className="subtle" aria-pressed={saved} onClick={() => {
    const rest = favorites().filter(row => !matches(row))
    writePreference(favoritesKey, saved ? rest : [entry, ...rest])
    setSaved(!saved)
  }}><span aria-hidden="true">{saved ? '★ ' : '☆ '}</span>{saved ? copy(lang, 'Remove favorite', 'Quitar favorito') : copy(lang, 'Save favorite', 'Guardar favorito')}</button>
}
