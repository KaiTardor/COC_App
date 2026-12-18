import { useEffect, useId, useMemo, useRef, useState } from 'react'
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
export function signedDifference(lang: Lang, value: number | null, percentage: boolean) {
  if (value === null) return '—'
  const result = new Intl.NumberFormat(lang, { maximumFractionDigits: 2, signDisplay: 'exceptZero' }).format(Math.abs(value) < .005 ? 0 : value)
  return `${result}${percentage ? ' pp' : ''}`
}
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

export function Info({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const pointer = useRef('')
  const id = useId()
  return <span className="info-control" onPointerEnter={event => event.pointerType === 'mouse' && setOpen(true)}
    onPointerLeave={event => event.pointerType === 'mouse' && setOpen(false)}>
    <button type="button" className="icon-action" aria-label={label} aria-describedby={id} aria-expanded={open}
      onPointerDown={event => { pointer.current = event.pointerType }}
      onFocus={event => event.currentTarget.matches(':focus-visible') && setOpen(true)} onBlur={() => setOpen(false)}
      onClick={event => { if (event.detail === 0 || pointer.current === 'mouse') setOpen(true); else setOpen(!open) }}
      onKeyDown={event => { if (event.key === 'Escape') setOpen(false) }}>ⓘ</button>
    <span className="info-note" id={id} role="tooltip" hidden={!open}>{children}</span>
  </span>
}

const iconPaths = {
  search: 'M15 15l5 5M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z',
  share: 'M12 16V3m-4 4 4-4 4 4M5 11v9h14v-9',
  reset: 'M4 10a8 8 0 1 1 1 8m-1-8V4m0 6h6',
} as const
export function Icon({ name }: { name: keyof typeof iconPaths }) {
  return <svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={iconPaths[name]} /></svg>
}

export function Filters({ lang, children, onReset, info, chips, headerActions }: {
  lang: Lang; children: ReactNode; onReset: () => void; info?: ReactNode; chips?: ReactNode; headerActions?: ReactNode
}) {
  const title = copy(lang, 'Filters', 'Filtros')
  const reset = copy(lang, 'Reset filters', 'Restablecer filtros')
  const actions = <div className="filter-actions">{headerActions}
      <button type="button" className="icon-action" aria-label={reset} data-label={reset} onClick={onReset}><Icon name="reset" /></button>
      {info && <Info label={copy(lang, 'Filter scope', 'Alcance de los filtros')}>{info}</Info>}
    </div>
  return <section className="panel compact-filters" aria-label={title}>
    {headerActions ? <><div className="panel-heading filter-heading"><strong>{title}</strong>{actions}</div>{children}</>
      : <div className="filter-row">{children}{actions}</div>}{chips}
  </section>
}

export function Cards({ values }: { values: [string, ReactNode, ('cup' | 'star')?][] }) {
  return <dl className={`grid gap-3 ${values.length === 1 ? 'grid-cols-1' : 'grid-cols-2'} ${values.length === 3 ? 'lg:grid-cols-3' : values.length >= 4 ? 'lg:grid-cols-4' : ''}`}>{values.map(([key, value, icon]) => (
    <div className="metric-card panel" key={key}><dt className="muted">
      {icon === 'cup' && <img className="metric-icon" src={cup} alt="" />}
      {icon === 'star' && <span className="metric-icon" aria-hidden="true">★</span>}
      {key}</dt><dd className="mt-1">{value}</dd></div>
  ))}</dl>
}

export function LimitedList({ items, more, less, inline = false }: {
  items: ReactNode[]; more: (count: number) => string; less: string; inline?: boolean
}) {
  const [expanded, setExpanded] = useState(false)
  const remaining = items.length - 3
  const action = remaining > 0 && <button className="subtle list-toggle" aria-expanded={expanded} type="button"
    onClick={() => setExpanded(!expanded)}>{expanded ? less : more(remaining)}</button>
  if (inline && remaining > 0) {
    const visible = expanded ? items : items.slice(0, 3)
    return <>{visible.slice(0, -1)}<div className="list-end">{visible.at(-1)}{action}</div></>
  }
  return <>
    {expanded ? items : items.slice(0, 3)}
    {action}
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
  key: string; title: string; render?: (row: Row) => ReactNode; exportValue?: (row: Row) => Cell; hidden?: boolean; export?: boolean
}
export function attackUseColumn(lang: Lang, used = 'used', available = 'available'): Column {
  return {
    key: used, title: copy(lang, 'Used / available', 'Usados / disponibles'),
    render: row => `${fmt(lang, typeof row[used] === 'number' ? row[used] : null)} / ${fmt(lang, typeof row[available] === 'number' ? row[available] : null)}`,
    exportValue: row => row[used] == null && row[available] == null ? null : `${row[used] ?? ''}/${row[available] ?? ''}`,
  }
}
export const column = (key: string, en: string, es: string, lang: Lang): Column =>
  ({ key, title: copy(lang, en, es),
    render: key === 'division_name' ? row => typeof row[key] === 'string' ? divisionLabel(lang, String(row[key])) : '—'
      : key === 'war_type' ? row => row[key] === 'cwl' ? 'CWL' : row[key] === 'normal'
      ? copy(lang, 'Normal wars', 'Guerras normales') : '—'
      : key === 'result' ? row => row[key] === 'win' ? copy(lang, 'Win', 'Victoria')
        : row[key] === 'lose' ? copy(lang, 'Loss', 'Derrota') : row[key] === 'tie' ? copy(lang, 'Tie', 'Empate') : '—'
        : undefined })
export function EntityName({ kind, tag, children, state, search = '' }: {
  kind: Kind; tag: Cell | undefined; children: ReactNode; state?: unknown; search?: string
}) {
  return typeof tag === 'string' && /^#[A-Z0-9]+$/u.test(tag)
    ? <Link className="entity-link" to={entityUrl(kind, tag) + search} state={state}>{children ?? tag}</Link>
    : <>{children ?? '—'}</>
}

export const linkedColumn = (key: string, title: string, kind: Kind, tag: string): Column => ({
  key, title, render: row => <EntityName kind={kind} tag={row[tag]}>{row[key]}</EntityName>,
})

export const TABLE_SEARCH_MIN_ROWS = 13

type TableProps = {
  lang: Lang; title: string; rows: Row[]; columns: Column[]
  compact?: boolean; fixed?: boolean; info?: ReactNode; heading?: boolean; controls?: ReactNode
  quickSort?: [field: string, label: string][]
  /** Translated action shown as the local-search label and placeholder. */
  searchText?: string
}

export function DataTable(props: TableProps) {
  const { key, state } = useLocation()
  const storage = `clanreport.table.${typeof state?.restoreEntry === 'string' ? state.restoreEntry : key}.${props.title}`
  return <Table key={storage} {...props} storage={storage} />
}

function Table({ lang, title, rows, columns, searchText, compact = false, fixed = false, heading = true, info, controls, quickSort, storage }: TableProps & { storage: string }) {
  const showSearch = rows.length >= TABLE_SEARCH_MIN_ROWS
  const searchAction = searchText ?? copy(lang, 'Search table', 'Buscar en la tabla')
  const [saved] = useState(() => readPreference<{ sort?: { field: string; ascending: boolean }; page: number; query: string }>(
    storage, { page: 0, query: '' }, sessionStorage))
  const [sort, setSort] = useState(saved.sort)
  const [page, setPage] = useState(saved.page)
  const [query, setQuery] = useState(saved.query)
  const sizes = ['5', '10', '20', 'all']
  const [size, setSize] = useState(() => allowed(readPreference<string>('clanreport.table-size', '10'), sizes, '10'))
  const visibleColumns = columns.filter(col => !col.hidden)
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
  const pageSize = fixed || size === 'all' ? Math.max(1, ordered.length) : Number(size)
  const last = Math.max(0, Math.ceil(ordered.length / pageSize) - 1)
  // Async profile data can mount the table before the rows arrive on Back.
  const index = rows.length ? Math.min(page, last) : page
  useEffect(() => {
    writePreference(storage, { sort, page: index, query }, sessionStorage)
  }, [storage, sort, index, query])
  useEffect(() => { if (page !== index) setPage(index) }, [page, index])
  function download() {
    const exported = columns.filter(col => col.export !== false)
    const text = [exported.map(col => csvCell(col.title)).join(','),
      ...ordered.map(row => exported.map(col => csvCell(col.exportValue ? col.exportValue(row) : row[col.key])).join(','))].join('\r\n')
    const url = URL.createObjectURL(new Blob(['\uFEFF', text], { type: 'text/csv;charset=utf-8' }))
    const anchor = Object.assign(document.createElement('a'), { href: url, download: 'clanreport.csv' })
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  if (!rows.length) return <Empty lang={lang} />
  return <section className={heading ? 'panel space-y-3' : 'space-y-3 pt-2'}>
    <div className="table-actions">{heading && <h2>{title}</h2>}
      <div>{controls}{quickSort && <Select label={copy(lang, 'Quick sort', 'Orden rápido')}
        value={sort && !sort.ascending && quickSort.some(([field]) => field === sort.field) ? sort.field : ''} options={[
          ['', copy(lang, 'Table order', 'Orden de la tabla')], ...quickSort,
        ]} onChange={field => { setSort(field ? { field, ascending: false } : undefined); setPage(0) }} />}
        {showSearch && <label>{searchAction}
        <input type="search" placeholder={searchAction} aria-label={searchAction} value={query}
          onChange={event => { setQuery(event.target.value); setPage(0) }} /></label>}
        <button onClick={download}>CSV</button>{info && <Info label={copy(lang, 'About this table', 'Acerca de esta tabla')}>{info}</Info>}</div></div>
    {!ordered.length && <Empty lang={lang} />}
    <div className="overflow-auto"><table className={compact ? 'w-full text-center compact-table' : 'w-full text-left'}>
      <caption className="sr-only">{title}</caption>
      <thead><tr>{visibleColumns.map(col => <th scope="col" key={col.key} aria-sort={
        sort?.field === col.key ? sort.ascending ? 'ascending' : 'descending' : 'none'}>
        <button onClick={() => {
          setSort({ field: col.key, ascending: sort?.field === col.key ? !sort.ascending : true })
          setPage(0)
        }}>{col.title}</button></th>)}</tr></thead>
      <tbody>{ordered.slice(index * pageSize, (index + 1) * pageSize).map((row, i) => <tr key={i}>
        {visibleColumns.map(col => <td key={col.key} className={col.key.endsWith('tag') ? 'tag-cell' : undefined}>{col.render ? col.render(row) :
          typeof row[col.key] === 'number' ? fmt(lang, Number(row[col.key])) : row[col.key] ?? '—'}</td>)}
      </tr>)}</tbody>
    </table></div>
    {!fixed && rows.length > 5 && <div className="pagination">
      <Select label={copy(lang, 'Rows per page', 'Filas por página')} value={size} options={sizes.map(value =>
        [value, value === 'all' ? copy(lang, 'All', 'Todas') : value])}
        onChange={value => { setSize(value); writePreference('clanreport.table-size', value); setPage(0) }} />
      <button disabled={!index} onClick={() => setPage(index - 1)}>{copy(lang, 'Previous', 'Anterior')}</button>
      <span aria-live="polite">{ordered.length ? `${index * pageSize + 1}–${Math.min(ordered.length, (index + 1) * pageSize)}` : '0'}
        {' '}{copy(lang, 'of', 'de')} {fmt(lang, ordered.length, 0)}</span>
      <button disabled={index === last} onClick={() => setPage(index + 1)}>{copy(lang, 'Next', 'Siguiente')}</button>
    </div>}
  </section>
}

export function Share({ lang, selection = {}, compact = false }: { lang: Lang; selection?: Record<string, string>; compact?: boolean }) {
  const [url, setUrl] = useState('')
  const [copied, setCopied] = useState(false)
  const label = copy(lang, 'Share this view', 'Compartir esta vista')
  return <div>
    <button className={compact ? 'icon-action' : 'subtle'} aria-label={label} data-label={compact ? label : undefined} onClick={async () => {
      const target = new URL(location.href)
      for (const [key, value] of Object.entries(selection)) target.searchParams.set(key, value)
      target.searchParams.set('lang', lang)
      try { await navigator.clipboard.writeText(target.href); setCopied(true) } catch { setUrl(target.href) }
    }}>{compact ? <Icon name="share" /> : label}</button>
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
export function Favorite({ lang, entry, compact = false }: { lang: Lang; entry: Saved; compact?: boolean }) {
  const matches = (row: Saved) => row.kind === entry.kind && row.tag === entry.tag
  const [saved, setSaved] = useState(() => favorites().some(matches))
  const label = saved ? copy(lang, 'Remove favorite', 'Quitar favorito') : copy(lang, 'Save favorite', 'Guardar favorito')
  return <button className={compact ? 'icon-action' : 'subtle'} aria-pressed={saved} aria-label={label} data-label={compact ? label : undefined} onClick={() => {
    const rest = favorites().filter(row => !matches(row))
    writePreference(favoritesKey, saved ? rest : [entry, ...rest])
    setSaved(!saved)
  }}><span aria-hidden="true">{saved ? '★' : '☆'}</span>{compact ? null : ` ${label}`}</button>
}
