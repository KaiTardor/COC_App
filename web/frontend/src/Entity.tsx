import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useParams, useSearchParams } from 'react-router-dom'
import neutralShield from '../../../app/static/neutral-shield.svg'
import type { ClanHeader, Kind, PlayerHeader, Row } from './data'
import { attackStats, clanSummary, defenseStats, group, number, playerSummary, ratio, roster, selectRows, sum } from './analytics'
import { Distribution, Matrix, Plot, RosterScatter } from './plots'
import type { PlotSelection } from './plots'
import { calendarRows, NormalResults, outcomeColumns, outcomesInfo, rateColumn, ResultBalance, resultColumns, ResultRates, resultTimeline, warCountColumn } from './WarResults'
import { differenceColumn, References } from './References'
import { allowed, attackUseColumn, badgeUrl, Cards, column, copy, DataTable, divisionLabel, Empty, EntityName, entityUrl, Favorite, Filters, fmt, Icon, Info, LimitedList, linkedColumn, percent, seasonLabel, Select, Share,
  Status, useRecents, useResource, useSelection } from './ui'
import type { Lang, ViewProps } from './ui'

const tabs = {
  clan: [['resumen', 'Summary', 'Resumen'], ['cwl', 'CWL', 'CWL'], ['normal', 'Normal wars', 'Guerras normales'],
    ['jugadores', 'Players', 'Jugadores'], ['ataques', 'Attack analysis', 'Análisis de ataques']],
  player: [['resumen', 'Summary', 'Resumen'], ['ataque', 'Attack', 'Ataque'], ['defensa', 'Defense', 'Defensa'],
    ['comparativas', 'Comparisons', 'Comparativas'], ['historial', 'History', 'Historial']],
}
const modes = new Set(['normal', 'cwl'])
const count = (rows: Row[], field: string) => rows.filter(row => number(row[field]) !== null).length
const monthRows = (rows: Row[]): Row[] => rows.map(row => ({ ...row, month: typeof row.month === 'string' ? row.month.slice(0, 7) : null }))
const numeric = (lang: Lang, row: Row, field: string) => fmt(lang, number(row[field]))
const rate = percent
type GroupLink = { month: string; group_key: string; division_name: string | null; names: string[] | null; wars: number
  links?: [string | null, string][] }

function History({ lang, kind, rows, resultFilter = '', roundFilter = '', format = '' }: {
  lang: Lang; kind: Kind; rows: Row[]; resultFilter?: string; roundFilter?: string; format?: string
}) {
  const visible = rows.filter(row => (!resultFilter || row.result === resultFilter) &&
    (!roundFilter || String(row.round_number) === roundFilter))
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const clanName = { ...linkedColumn('clan', 'Clan', 'clan', 'clan_tag'), render: (row: Row) =>
    <span className="entity-cell"><img src={badgeUrl(row.clan_badge) ?? neutralShield} width="22" height="22" alt="" />
      <EntityName kind="clan" tag={row.clan_tag}>{row.clan}</EntityName></span> }
  const title = format === 'normal' ? copy(lang, 'Normal war history', 'Historial de guerras normales')
    : format === 'cwl' ? copy(lang, 'CWL war history', 'Historial de guerras CWL') : copy(lang, 'War history', 'Historial de guerras')
  return <DataTable lang={lang} rows={visible} searchText={copy(lang, 'Search history', 'Buscar en el historial')} title={title}
    info={copy(lang, 'Only observed wars in this selection. A dash means that the value was not recorded.',
      'Solo guerras observadas en esta selección. Un guion indica que el valor no se registró.')} columns={[
    c('month', 'Season', 'Temporada'), ...(format ? [] : [c('war_type', 'War format', 'Modalidad')]),
    ...(format === 'normal' ? [] : [c('round_number', 'Round', 'Ronda')]), ...(kind === 'player' ? [
      clanName, c('th', 'TH', 'TH'),
    ] : [{ ...c('opponent', 'Opponent', 'Rival'), render: (row: Row) => <span className="entity-cell">
      <img src={badgeUrl(row.opponent_badge) ?? neutralShield} width="22" height="22" alt="" />
      <EntityName kind="clan" tag={row.opponent_tag}>{row.opponent}</EntityName></span> },
      c('result', 'Result', 'Resultado'), c('stars', 'Stars', 'Estrellas'),
      c('destruction_pct', 'Destr. (%)', 'Destr. (%)')]),
    ...(format !== 'normal' || count(visible, 'attacks_used') || count(visible, 'attacks_available')
      ? [attackUseColumn(lang, 'attacks_used', 'attacks_available')] : []),
  ]} />
}

function Examples({ snapshot, lang, kind }: ViewProps & { kind: Kind }) {
  const results = useResource(signal => snapshot.view<Record<Kind, Row[]>>('examples', null, signal), [snapshot])
  const [term, setTerm] = useState('')
  const [params, setParams] = useSearchParams()
  const submitted = params.get('q') ?? ''
  useEffect(() => setTerm(submitted), [submitted])
  const [recent, remember] = useRecents(kind)
  const valid = Array.from(submitted.replace(/^#+/u, '')).length >= 2
  const found = useResource(signal => valid ? snapshot.search(submitted, signal) : Promise.resolve(null),
    [snapshot, submitted])
  useEffect(() => {
    if (found.value?.[kind].length) remember(submitted)
  }, [found.value, kind, submitted])
  function submit(value: string) {
    const next = new URLSearchParams(params)
    if (value) next.set('q', value)
    else next.delete('q')
    setParams(next)
  }
  const label = kind === 'clan' ? copy(lang, 'Clan explorer', 'Explorador de clanes') : copy(lang, 'Player explorer', 'Explorador de jugadores')
  return <>
    <h1 className={`hero identity-${kind}`}>{label}</h1>
    <form className="panel flex items-end gap-3" role="search" onSubmit={event => {
      event.preventDefault()
      submit(term.trim())
    }}>
      <label className="flex-1">{copy(lang, 'Name or tag', 'Nombre o tag')}<input maxLength={80}
        value={term} onChange={event => setTerm(event.target.value)} /></label>
      <button>{copy(lang, 'Search', 'Buscar')}</button>
    </form>
    {!!recent.length && <div className="flex flex-wrap gap-2">{recent.map(item =>
      <button className="subtle" key={item} onClick={() => submit(item)}>{item}</button>)}</div>}
    {submitted && (!valid ? <Empty lang={lang} message={copy(lang, 'Enter at least two characters.', 'Escribe al menos dos caracteres.')} />
      : found.value ? found.value[kind].length ? <div className="panel">{found.value[kind].map(([tag, name, badge, level, wars]) =>
        <Link className="result" key={tag} to={entityUrl(kind, tag)}><span className="entity-cell">
          {kind === 'clan' && <img src={badgeUrl(badge) ?? neutralShield} width="28" height="28" alt="" />}
          <span>{name}<small className="muted block">{tag} {level !== null && `· ${kind === 'player' ? 'TH' : 'Lv'} ${level}`}</small></span>
        </span><span>{fmt(lang, wars)}</span></Link>)}</div>
        : <Empty lang={lang} /> : <Status lang={lang} error={found.error} retry={found.retry} />)}
    {!submitted && !!results.value?.[kind].length && <section className="panel"><h2>{copy(lang, 'Examples', 'Ejemplos')}</h2>
      {results.value[kind].map(row => <Link className="result" key={String(row.tag)} to={entityUrl(kind, String(row.tag))}>
        {row.name} · {row.tag}</Link>)}
    </section>}
  </>
}

type RecoveryRow = { status: string; months_from: string | null; months_to: string | null; last_recovered_month: string | null; updated_at: string | null }
type RecoveryNote = { lookback_months: number | null; note: string | null }

function recoveryLabel(lang: Lang, status: string) {
  const labels: Record<string, [string, string]> = {
    pending: ['Queued for recovery', 'En cola de recuperación'],
    in_progress: ['Recovery in progress', 'Recuperación en curso'],
    recovered: ['Recent recovery processed', 'Recuperación reciente procesada'],
    partial: ['Partial recovery', 'Recuperación parcial'],
    inaccessible: ['War log not public', 'Registro de guerras no público'],
    temporary_failure: ['Recovery pending retry', 'Recuperación pendiente de reintento'],
  }
  const [en, es] = labels[status] ?? ['Recovery status unavailable', 'Estado de recuperación no disponible']
  return copy(lang, en, es)
}

function ClanRecoveryStatus({ snapshot, lang, tag, hasSummary }: ViewProps & { tag: string; hasSummary: boolean }) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const row = useResource(signal => snapshot.view<RecoveryRow>('clan-recovery', tag, signal), [snapshot, tag])
  const tracking = useResource(signal => snapshot.view<{ status: string }>('clan-tracking', tag, signal), [snapshot, tag])
  const note = useResource(signal => snapshot.view<RecoveryNote>('clan-recovery-note', null, signal), [snapshot])
  const [open, setOpen] = useState(false)
  const [requestType, setRequestType] = useState('activate')
  const [contact, setContact] = useState('')
  const [comment, setComment] = useState('')
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle')

  const status = row.value?.status
  const active = tracking.value?.status === 'ACTIVE'
  const showDataPending = status === 'recovered' && !hasSummary
  const endpoint = (import.meta as any).env?.VITE_CLANREQUEST_URL || ''
  const turnstileKey = (import.meta as any).env?.VITE_TURNSTILE_SITE_KEY || ''

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!endpoint) { setState('error'); return }
    setState('sending')
    try {
      const turnstile = (window as any).turnstile
      const turnstileToken = turnstile?.getResponse?.() || ''
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ clan_tag: tag, request_type: requestType, contact, comment, turnstile_token: turnstileToken }),
      })
      if (!response.ok) throw new Error('request failed')
      setState('sent')
      setComment('')
    } catch {
      setState('error')
    }
  }

  return <section className="panel space-y-2" aria-label={t('Tracking and recovery', 'Seguimiento y recuperación')}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2>{t('Tracking and recovery', 'Seguimiento y recuperación')}</h2>
      <button type="button" className="subtle" onClick={() => setOpen(v => !v)}>
        {open ? t('Close form', 'Cerrar formulario') : t('Request activation / review', 'Solicitar activación / revisión')}
      </button>
    </div>
    <p><strong>{active ? t('Active tracking', 'Seguimiento activo') : t('Tracking status not public', 'Estado de seguimiento no público')}</strong></p>
    {status ? <p>{recoveryLabel(lang, status)}
      {row.value?.months_from && row.value?.months_to && <span className="muted"> · {row.value.months_from} → {row.value.months_to}</span>}
      {row.value?.last_recovered_month && <span className="muted"> · {t('last recovered month', 'último mes recuperado')}: {row.value.last_recovered_month}</span>}
    </p> : <p className="muted">{t('No public recovery request is recorded for this clan.', 'No hay una solicitud pública de recuperación registrada para este clan.')}</p>}
    {showDataPending && <p className="muted">{t('Recovery was processed, but the normal-war data will appear only after the published snapshot includes it.',
      'La recuperación se procesó, pero los datos de guerras normales aparecerán cuando la instantánea publicada los incluya.')}</p>}
    {status === 'inaccessible' && <p className="muted">{t('The clan war log was not public when checked. Make it public and request a review.',
      'El registro de guerras no era público al comprobarlo. Hazlo público y solicita una revisión.')}</p>}
    {note.value?.note && <p className="muted text-sm">{note.value.note}</p>}
    {open && <form className="space-y-3" onSubmit={submit}>
      <label>{t('Request type', 'Tipo de solicitud')}
        <select value={requestType} onChange={e => setRequestType(e.target.value)}>
          <option value="activate">{t('Activate tracking', 'Activar seguimiento')}</option>
          <option value="reactivate">{t('Reactivate tracking', 'Reactivar seguimiento')}</option>
          <option value="review">{t('Review / recovery', 'Revisión / recuperación')}</option>
        </select>
      </label>
      <label>{t('Contact (optional)', 'Contacto (opcional)')}
        <input value={contact} onChange={e => setContact(e.target.value)} maxLength={120} placeholder={t('Email or Discord', 'Correo o Discord')} />
      </label>
      <label>{t('Comment (optional)', 'Comentario (opcional)')}
        <textarea value={comment} onChange={e => setComment(e.target.value)} maxLength={500} rows={3} />
      </label>
      {turnstileKey && <div className="cf-turnstile" data-sitekey={turnstileKey}></div>}
      <button type="submit" disabled={state === 'sending'}>{state === 'sending' ? t('Sending...', 'Enviando...') : t('Send request', 'Enviar solicitud')}</button>
      {state === 'sent' && <p role="status">{t('Request received. It will be processed through the normal scheduled queue.',
        'Solicitud recibida. Se procesará en la cola programada normal.')}</p>}
      {state === 'error' && <p role="status">{t('The request could not be sent. Please try again later.',
        'No se pudo enviar la solicitud. Inténtalo más tarde.')}</p>}
      <p className="muted text-sm">{t('No account or password required. Contact details are used only to handle this request.',
        'No se requiere cuenta ni contraseña. Los datos de contacto solo se usan para gestionar esta solicitud.')}</p>
    </form>}
  </section>
}

function ProfileView({ snapshot, lang, kind, tag }: ViewProps & { kind: Kind; tag: string }) {
  const filters = useSelection(`clanreport.view.${kind}.${tag}`)
  const location = useLocation()
  const header = useResource(signal => snapshot.header(kind, tag, signal), [snapshot, kind, tag])
  const data = header.value
  const summary = kind === 'clan' ? (data as ClanHeader | undefined)?.[5] : (data as PlayerHeader | undefined)?.[3]
  const view = allowed(filters.get('pestana'), tabs[kind].map(entry => entry[0]))
  const months = (summary?.[5] ?? []).map(point => point[0]).reverse()
  const month = allowed(filters.get('temporada')?.slice(0, 7) ?? null, ['', ...months])
  const requestMode = filters.get('modalidad')
  useEffect(() => {
    const fields = ['pestana', 'temporada', 'modalidad', 'metrica', 'ataque', 'jugadores', 'jugadores_th', 'resultado', 'ronda', 'defensa', 'th_defensa',
      'referencia', 'referencia_defensa', 'referencia_th', 'eficacia']
    if (fields.some(field => filters.params.has(field))) {
      filters.remember(Object.fromEntries(fields.filter(field => filters.params.has(field))
        .map(field => [field, filters.params.get(field)!])))
    }
  }, [location.search])
  const mode = kind === 'clan' && (view === 'cwl' || view === 'normal') ? view
    : requestMode && modes.has(requestMode) ? requestMode : ''
  const records = useResource(signal => summary ? snapshot.history(kind, tag, signal) : Promise.resolve([]),
    [snapshot, kind, tag, Boolean(summary)])
  const all = monthRows(records.value ?? [])
  const rows = selectRows(all, month, mode)
  const history = selectRows(all, '', mode)
  const attackDetails = useResource(signal => kind === 'player' && view === 'historial'
    ? snapshot.history('player_attacks', tag, signal) : Promise.resolve([]),
  [snapshot, kind, tag, view])
  const needsAttack = view === 'ataques' || view === 'ataque' || (kind === 'player' && view === 'resumen')
  const [extraKey, otherKey] = view === 'cwl' ? ['clan-cwl', 'clan-groups']
    : view === 'normal' ? ['clan-normal', null] : view === 'jugadores' ? ['roster', null]
    : view === 'defensa' ? ['player-defense', null]
    : needsAttack ? [`${kind}-attacks`, null] : [null, null]
  const extra = useResource(signal => extraKey ? snapshot.view<Row[]>(extraKey, tag, signal) : Promise.resolve([]),
    [snapshot, extraKey, tag])
  const equivalent = useResource(async signal => {
    if (kind !== 'player' || (view !== 'defensa' && view !== 'comparativas')) return []
    const rows = await snapshot.view<Row[]>('equivalent-attacks', tag, signal)
    if (rows) return rows.filter(row => row.role === (view === 'defensa' ? 'defense' : 'attack'))
    return view === 'comparativas' ? await snapshot.view<Row[]>('peers', tag, signal) ?? [] : []
  }, [snapshot, tag, kind, view])
  const links = useResource(signal => otherKey ? snapshot.view<GroupLink[]>(otherKey, tag, signal) : Promise.resolve([]),
    [snapshot, otherKey, tag])
  // Clan capture rows are already normal-war-only and have no war_type column.
  const selected = selectRows(extra.value ?? [], month, extraKey === 'clan-normal' ? '' : mode)
  const rosterMode = requestMode === 'todas' || (!requestMode && filters.get('jugadores') === 'all') ? ''
    : requestMode && modes.has(requestMode) ? requestMode : 'cwl'
  const rosterMonths = [...new Set(selectRows(extra.value ?? [], '', rosterMode).map(row => String(row.month)))].sort().reverse()
  const rosterMonth = allowed(month, ['', ...rosterMonths])
  const rosterSource = selectRows(extra.value ?? [], rosterMonth, rosterMode)
  const rosterTHValues = [...new Set(rosterSource.map(row => row.observed_th).filter(value => value !== null && value !== undefined)
    .map(String))].sort((a, b) => Number(b) - Number(a))
  const rosterTH = allowed(filters.get('jugadores_th'), ['', ...rosterTHValues])
  const rosterRows = rosterTH ? rosterSource.filter(row => String(row.observed_th) === rosterTH) : rosterSource
  const isRoster = kind === 'clan' && view === 'jugadores'
  const players = isRoster ? roster(rosterRows) : []
  const scopeMode = isRoster ? rosterMode : mode
  const hideMode = kind === 'clan' && (view === 'cwl' || view === 'normal')
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const t = (en: string, es: string) => copy(lang, en, es)
  const sampleLabel = (label: string, value: Row[string]) => `${label}: ${fmt(lang, number(value))}`
  const sampleText = (row: Row) => sampleLabel(view === 'defensa' ? t('Defenses analyzed', 'Defensas analizadas')
    : t('Attacks analyzed', 'Ataques analizados'), row.sample)
  const knownWars = (row: Row) => sampleLabel(t('Wars with known results', 'Guerras con resultado conocido'), row.sample)
  const availableAttacks = (row: Row) => sampleLabel(t('Attack slots', 'Plazas de ataque'), row.available)
  const formatScope = scopeMode === 'cwl' ? t('CWL only', 'Solo CWL')
    : scopeMode === 'normal' ? t('Normal wars only', 'Solo guerras normales')
      : t('CWL and normal wars', 'Guerras CWL y normales')
  const scopeText = `${seasonLabel(lang, isRoster ? rosterMonth : month)} · ${formatScope}`
  const th = kind === 'player' ? (data as PlayerHeader | undefined)?.[2] : (data as ClanHeader | undefined)?.[3]
  const insignia = kind === 'clan' ? badgeUrl((data as ClanHeader | undefined)?.[2]) ?? neutralShield : undefined
  const modalRows = selectRows(extra.value ?? [], '', mode)
  const availableTH = [...new Set((view === 'ataque' ? modalRows : selected).filter(row => number(row.stars) !== null &&
    (view === 'ataque' || number(row.defender_th) !== null) &&
    number(row.attacker_th) !== null).map(row => Number(row.attacker_th)))].sort((a, b) => b - a).map(String)
  const ownTH = allowed(filters.get('ataque'), availableTH)
  const resultFilter = allowed(filters.get('resultado'), ['', 'win', 'lose', 'tie'])
  const resultSelection = month || resultFilter ? { category: month || undefined, seriesKey: resultFilter || undefined } : undefined
  const roundFilter = /^\d+$/u.test(filters.get('ronda') ?? '') ? filters.get('ronda')! : ''
  const defenderTH = allowed(filters.get('defensa'), ['', ...[...new Set((view === 'ataque' ? modalRows : selected).map(row => row.defender_th)
    .filter(value => value !== null && value !== undefined).map(String))].sort((a, b) => Number(b) - Number(a))])
  const defenseTH = allowed(filters.get('th_defensa'), ['', ...[...new Set(modalRows.map(row => row.attacker_th)
    .filter(value => value !== null && value !== undefined).map(String))].sort((a, b) => Number(b) - Number(a))])
  const matrixAttacker = allowed(filters.get('ataque'), ['', ...availableTH])
  const matrixDefender = defenderTH
  function selectMonthFormat(selection: PlotSelection) {
    const category = (selection.category ?? '').slice(0, 7)
    const format = selection.seriesKey === 'cwl' || selection.seriesKey === 'normal' ? selection.seriesKey : ''
    if (category === month && (!format || mode === format)) {
      filters.update({ temporada: '', ...(format ? { modalidad: '' } : {}) })
    } else {
      filters.update({ temporada: category, ...(format ? { modalidad: format } : {}) })
    }
  }
  function selectMonthResult({ category, seriesKey: result }: PlotSelection, format?: string) {
    if (!category || !result || !['win', 'lose', 'tie'].includes(result)) return
    const clear = month === category && resultFilter === result && (!format || mode === format)
    filters.update({ temporada: clear ? '' : category, resultado: clear ? '' : result,
      ...(format ? { modalidad: clear ? '' : format } : {}) })
  }
  function toggleParam(name: string, value: string | undefined) {
    if (!value) return
    filters.update({ [name]: filters.get(name) === value ? '' : value })
  }
  const resultLabels: Record<string, string> = { win: t('Win', 'Victoria'), lose: t('Loss', 'Derrota'), tie: t('Tie', 'Empate') }
  const clanResults = kind === 'clan' && ['resumen', 'cwl', 'normal'].includes(view)
  const selectionChips: { label: string; clear: Record<string, string> }[] = [
    ...(clanResults && month ? [{ label: seasonLabel(lang, month), clear: { temporada: '' } }] : []),
    ...(clanResults && mode && !hideMode ? [{ label: formatScope, clear: { modalidad: '' } }] : []),
    ...((clanResults || view === 'historial') && resultFilter
      ? [{ label: `${t('Result', 'Resultado')}: ${resultLabels[resultFilter]}`, clear: { resultado: '' } }] : []),
    ...(view === 'cwl' && roundFilter ? [{ label: `${t('Round', 'Ronda')}: ${roundFilter}`, clear: { ronda: '' } }] : []),
    ...(view === 'ataque' && defenderTH ? [{ label: `TH → TH ${defenderTH}`, clear: { defensa: '' } }] : []),
    ...(view === 'defensa' && defenseTH ? [{ label: `${t('Attacker TH', 'Ayuntamiento atacante')}: TH ${defenseTH}`, clear: { th_defensa: '' } }] : []),
    ...(view === 'ataques' && matrixAttacker && matrixDefender ? [{ label: `TH ${matrixAttacker} → TH ${matrixDefender}`, clear: { ataque: '', defensa: '' } }] : []),
  ]
  const metric = allowed(filters.get('metrica'), ['triples', 'estrellas', 'destruccion', 'volumen'])
  const metricField = { triples: 'rate', estrellas: 'average', destruccion: 'destruction', volumen: 'attacks' }[metric]!
  const sampleField = metric === 'volumen' ? 'attacks' : metric === 'destruccion' ? 'measured' : 'sample'
  if (!header.identity || header.error) return <Status lang={lang} error={header.error} retry={header.retry} />
  if (!data) return <><h1>{t('Missing entity', 'Perfil no encontrado')}</h1><Examples snapshot={snapshot} lang={lang} kind={kind} /></>
  const displayName = data[1] ?? tag
  const title = kind === 'clan' ? t('Clans', 'Clanes') : t('Players', 'Jugadores')
  const findLabel = kind === 'clan' ? t('Find another clan', 'Buscar otro clan') : t('Find another player', 'Buscar otro jugador')
  const matches = (links.value ?? []).filter(row => !month || row.month.slice(0, 7) === month)
    .sort((a, b) => b.month.localeCompare(a.month))
  const legacyGroup = view === 'cwl' && matches.find(row => row.group_key === filters.params.get('grupo'))
  const groupUrl = (row: GroupLink) => `/cwl/grupo/${row.group_key}?${new URLSearchParams({
    temporada: row.month.slice(0, 7), clan: tag, perfil_temporada: month || 'historico',
  })}`
  if (legacyGroup) return <Navigate to={groupUrl(legacyGroup)} replace />
  const returnToRanking = filters.params.get('origen') === 'rankings'
  const returnTo = typeof location.state?.returnTo === 'string' && location.state.returnTo.startsWith('/rankings?')
    ? location.state.returnTo : '/rankings'
  return <>
    {returnToRanking && <Link to={returnTo} state={{ restoreEntry: location.state?.returnEntry }}>{t('Back to Rankings', 'Volver a Rankings')}</Link>}
    <section className={`hero panel profile-hero identity-${kind}`}>
      {insignia && <img className="profile-badge" src={insignia} alt="" />}
      <div>
      <p className="eyebrow">{title} · {tag}</p><h1>{displayName}</h1>
      <p className="muted"><span className="sr-only" data-testid="profile-id">{data[0]}</span>
        {typeof th === 'number' && <> · {kind === 'player' ? t('Town Hall', 'Ayuntamiento') : t('Level', 'Nivel')} {th}</>}
        {!!months.length && <> · {t('Latest observed month', 'Último mes observado')}: {seasonLabel(lang, months[0])}</>}</p></div>
      <div className="profile-actions"><Favorite lang={lang} entry={{ kind, tag, name: displayName }} compact />
        <Link className="icon-action" to={kind === 'clan' ? '/clanes' : '/jugadores'} aria-label={findLabel} data-label={findLabel}>
          <Icon name="search" /></Link>
        <Share lang={lang} compact selection={{ pestana: view, temporada: (isRoster ? rosterMonth : month) || 'historico',
          modalidad: scopeMode || 'todas',
          metrica: view === 'ataques' ? metric : '', ataque: view === 'ataque' ? ownTH : view === 'ataques' ? matrixAttacker : '',
          defensa: view === 'ataque' ? defenderTH : view === 'ataques' ? matrixDefender : '', resultado: resultFilter,
          ronda: view === 'cwl' ? roundFilter : '', th_defensa: view === 'defensa' ? defenseTH : '',
          jugadores: '', jugadores_th: isRoster ? rosterTH : '', referencia: filters.get('referencia') ?? '',
          referencia_th: filters.get('referencia_th') ?? '', referencia_defensa: filters.get('referencia_defensa') ?? '',
          eficacia: filters.get('eficacia') ?? '' }} /></div>
    </section>
    {!summary && kind === 'clan' && <ClanRecoveryStatus snapshot={snapshot} lang={lang} tag={tag} hasSummary={false} />}
    {!summary && <Empty lang={lang} message={kind === 'clan'
      ? t('No published normal wars yet. The clan may still have CWL history or be in the recovery queue.',
          'Aún no hay guerras normales publicadas. El clan puede tener historial de CWL o estar en la cola de recuperación.')
      : undefined} />}
    {summary && kind === 'clan' && <ClanRecoveryStatus snapshot={snapshot} lang={lang} tag={tag} hasSummary={true} />}
    {summary && <section className={`space-y-5 identity-${kind}`}>
      <nav className="section-tabs" aria-label={t('Profile sections', 'Secciones del perfil')}>
        {tabs[kind].map(([key, en, es]) => <button key={key} aria-pressed={key === view} onClick={() => filters.update({ pestana: key })}>
          {t(en, es)}</button>)}
        {kind === 'clan' && <span className="ms-auto"><Info label={t('Partial coverage', 'Cobertura parcial')}>
          {t('Historical collection began in March 2026. Available records are partial and vary by clan, season and war format.',
            'La recopilación histórica comenzó en marzo de 2026. Los registros disponibles son parciales y varían según el clan, la temporada y la modalidad de guerra.')}
        </Info></span>}
      </nav>
      <Filters lang={lang} onReset={() => filters.reset({ pestana: view })} info={<>{scopeText}
        {clanResults && resultFilter && <> · {t('The result selection filters history. Rates still use all known outcomes in scope.',
          'El resultado filtra el historial. Las tasas usan todos los resultados conocidos del alcance.')}</>}</>}
        chips={!!selectionChips.length && <div className="mt-2 flex flex-wrap gap-2">{selectionChips.map(chip =>
          <button type="button" className="active-selection" key={chip.label} aria-label={`${t('Clear selection', 'Quitar selección')}: ${chip.label}`}
            onClick={() => filters.update(chip.clear)}>{chip.label} <span aria-hidden="true">×</span></button>)}</div>}>
        <Select label={t('Season', 'Temporada')} value={isRoster ? rosterMonth : month}
          options={['', ...(isRoster ? rosterMonths : months)].map(value => [value, seasonLabel(lang, value)])}
          onChange={value => filters.update({ temporada: value })} />
        {!hideMode && <Select label={t('War format', 'Modalidad')} value={scopeMode}
          options={[['', t('All', 'Todas')], ...(['cwl', 'normal'] as const)
            .filter(value => !isRoster || extra.value?.some(row => row.war_type === value) || scopeMode === value)
            .map((value): [string, string] => [value, value === 'cwl' ? 'CWL' : t('Normal wars', 'Guerras normales')])]}
          onChange={value => filters.update(isRoster ? { modalidad: value || 'todas', temporada: '', jugadores_th: '' } : { modalidad: value })} />}
        {isRoster && <Select label={t('Observed Town Hall', 'Ayuntamiento observado')} value={rosterTH}
          options={['', ...rosterTHValues].map(value => [value, value ? `TH ${value}` : t('All', 'Todos')])}
          onChange={value => filters.update({ jugadores_th: value })} />}
        {view === 'ataque' && <Select label={t('Attacker TH', 'TH atacante')} value={ownTH}
          options={availableTH.map(value => [value, `TH ${value}`])} onChange={value => filters.update({ ataque: value, defensa: '' })} />}
        {view === 'defensa' && <Select label={t('Attacker TH', 'TH atacante')} value={defenseTH}
          options={['', ...[...new Set(modalRows.flatMap(row => typeof row.attacker_th === 'number' ? [String(row.attacker_th)] : []))]
            .sort((a, b) => Number(b) - Number(a))].map(value => [value, value ? `TH ${value}` : t('All', 'Todos')])}
          onChange={value => filters.update({ th_defensa: value })} />}
      </Filters>
      {!records.value && <Status lang={lang} error={records.error} retry={records.retry} />}
      {extraKey && !extra.identity && <Status lang={lang} />}
      {extra.error && <Status lang={lang} error retry={extra.retry} />}
      {records.value && view === 'resumen' && <>
        {!rows.length && <Empty lang={lang} />}
        {kind === 'clan' ? (() => {
          const stats = clanSummary(rows)
          const formats = ['cwl', 'normal'].map(format => ({ format,
            label: format === 'cwl' ? 'CWL' : t('Normal wars', 'Guerras normales'),
            rows: resultTimeline(selectRows(all, '', format), months.at(-1), months[0]),
          }))
          const trends = formats.flatMap(({ format, rows }) => rows.map((row): Row => ({ ...row, war_type: format })))
            .sort((a, b) => String(a.month).localeCompare(String(b.month)))
          const comparison = group(selectRows(all, month, ''), ['war_type'], clanSummary)
          return <>
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <Cards values={[[t('Tracked wars', 'Guerras observadas'), fmt(lang, stats.wars)],
                [t('Attack usage', 'Uso de ataques'), rate(lang, stats.usage)]]} />
              <ResultRates lang={lang} stats={stats} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {formats.map(format => <ResultBalance key={format.format} lang={lang} rows={format.rows}
                title={`${t('Results by season', 'Balance por temporada')} · ${format.label}`}
                selected={!mode || mode === format.format ? resultSelection : undefined}
                onSelect={selection => selectMonthResult(selection, format.format)} />)}
            </div>
            <Plot lang={lang} title={t('Win rate by season', 'Tasa de victorias por temporada')} rows={trends}
              x="month" y="rate" split="war_type" percentage detail={knownWars}
              selected={month || mode ? { category: month || undefined, seriesKey: mode || undefined } : undefined} onSelect={selectMonthFormat} />
            <details className="panel"><summary>{t('Season samples', 'Muestra por temporada')}</summary>
              <DataTable lang={lang} heading={false} title={t('Season samples', 'Muestra por temporada')} rows={selectRows(trends, month, mode)}
                columns={[c('war_type', 'War format', 'Modalidad'), ...resultColumns(lang)]} compact info={outcomesInfo(lang)} />
            </details>
            <details className="panel"><summary>{t('War-format comparison', 'Comparación por modalidad')}</summary>
              <DataTable lang={lang} heading={false} title={t('War-format comparison', 'Comparación por modalidad')} rows={comparison}
                columns={resultColumns(lang, false)} compact fixed info={t('If a format has fewer than five known results, its rate is descriptive only. The comparison does not rank the formats.',
                  'Si una modalidad tiene menos de cinco resultados conocidos, su tasa es solo descriptiva. La comparación no clasifica las modalidades.') + ` ${outcomesInfo(lang)}`} />
            </details>
            {resultFilter && <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} format={mode} />}
          </>
        })() : (() => {
          const stats = playerSummary(rows)
          const trend = group(all, ['month', 'war_type'], playerSummary)
          return <>
            <Cards values={[[t('Attack usage', 'Uso de ataques'), <>{rate(lang, stats.usage)}
              <small className="muted block text-sm">{fmt(lang, stats.used)} / {fmt(lang, stats.available)}</small></>],
              [t('Average stars', 'Estrellas por ataque'), fmt(lang, stats.average), 'star'], [t('Triples', 'Triples'), <>{rate(lang, stats.rate)}
                <small className="muted block text-sm">{fmt(lang, stats.triples)} / {fmt(lang, stats.scored)}</small></>, 'star']]} />
            <div className="grid gap-4 md:grid-cols-2">
              {([['average', 'Stars by season', 'Estrellas por temporada'], ['rate', 'Triples by season', 'Triples por temporada'],
                ['usage', 'Attack usage by season', 'Uso de ataques por temporada']] as const).map(([field, en, es]) =>
                <Plot key={field} lang={lang} title={t(en, es)} rows={trend} x="month" y={field} split="war_type" percentage={field !== 'average'}
                  detail={field === 'usage' ? availableAttacks : row => sampleLabel(t('Attacks analyzed', 'Ataques analizados'), row.scored)}
                  selected={{ category: month || undefined, seriesKey: mode || undefined }} onSelect={selectMonthFormat} />)}
              {extra.identity && <Distribution rows={selected} lang={lang} />}
            </div>
            <DataTable lang={lang} title={t('Volume by season', 'Muestra por temporada')} rows={trend}
              info={t('Attack usage uses records with both used and available attacks. Stars and triples use attacks with recorded stars.',
                'El uso requiere ataques usados y disponibles. Estrellas y triples usan ataques con estrellas registradas.')}
              columns={[c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'), attackUseColumn(lang), c('average', 'Stars/atk.', 'Est./ataque'),
                rateColumn(lang, 'rate', 'Triples %', '% triples', 'scored'), { ...c('scored', 'Scored attacks', 'Ataques puntuados'), hidden: true }]} />
          </>
        })()}
        <div className="flex flex-wrap justify-center gap-2">
          {kind === 'clan' ? <>
            <button className="subtle" onClick={() => filters.update({ pestana: 'cwl' })}>{t('See CWL details', 'Ver detalle de CWL')}</button>
            <button className="subtle" onClick={() => filters.update({ pestana: 'ataques' })}>{t('See attack analysis', 'Ver análisis de ataques')}</button>
          </> : <button className="subtle" onClick={() => filters.update({ pestana: 'ataque' })}>{t('See attack details', 'Ver detalle de ataque')}</button>}
          <button className="subtle" onClick={() => filters.update({ pestana: kind === 'clan' ? 'normal' : 'historial' })}>
            {kind === 'clan' ? t('Normal war history', 'Historial de guerras normales') : t('Show history', 'Ver historial')}</button>
        </div>
      </>}
      {view === 'cwl' && <>
        {!!matches.length && <section className="panel"><h2>{t('Observed groups', 'Grupos observados')}</h2>
          <LimitedList key={month} inline items={matches.map(row => <div className="group-entry" key={`${row.month}/${row.group_key}`}>
            <Link to={groupUrl(row)}>{row.month.slice(0, 7)} · {row.division_name ? divisionLabel(lang, row.division_name) : '—'} · {row.wars}
              {!row.links && ` · ${(row.names ?? []).slice(0, 2).join(' / ')}`}</Link>
            {row.links?.map(([name, tag]) => <EntityName key={tag} kind="clan" tag={tag}>{name}</EntityName>)}</div>)}
            more={n => t(`Expand (${n})`, `Extender (${n})`)} less={t('Collapse', 'Contraer')} />
        </section>}
        {records.value && (() => {
          const inRound = (row: Row) => !roundFilter || String(row.round_number) === roundFilter
          const stats = clanSummary(rows.filter(inRound))
          const timeline = resultTimeline(history.filter(inRound), months.at(-1), months[0])
          const rounds = group(rows.filter(row => number(row.round_number) !== null), ['round_number'], items => ({
            ...clanSummary(items), average: ratio(sum(items, 'stars'), count(items, 'stars')), scored: count(items, 'stars'),
          })).sort((a, b) => Number(a.round_number) - Number(b.round_number))
          const roundSelection = roundFilter ? { category: roundFilter } : undefined
          return <>
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <Cards values={[[t('Observed CWL wars', 'Guerras CWL observadas'), fmt(lang, stats.wars)],
                [t('Attack usage', 'Uso de ataques'), rate(lang, stats.usage)]]} />
              <ResultRates lang={lang} stats={stats} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <ResultBalance lang={lang} title={t('CWL results by season', 'Balance de CWL por temporada')} rows={timeline}
                selected={resultSelection} onSelect={selectMonthResult} />
              <Plot lang={lang} title={t('CWL win rate by season', 'Tasa de victorias de CWL por temporada')}
                rows={timeline} x="month" y="rate" percentage detail={knownWars} selected={month ? { category: month } : undefined} onSelect={selectMonthFormat} />
            </div>
            <details className="panel"><summary>{t('Season samples', 'Muestra por temporada')}</summary>
              <DataTable lang={lang} heading={false} title={t('Season samples', 'Muestra por temporada')} rows={selectRows(timeline, month, '')}
                columns={resultColumns(lang, true, true)} compact
                info={t('Rates use known results. Hover or focus a rate to see that season’s sample. The CSV includes all sample counts.',
                  'Las tasas usan resultados conocidos. Pasa el puntero o enfoca una tasa para consultar su muestra. El CSV conserva los recuentos.') + ` ${outcomesInfo(lang)}`} />
            </details>
            <div className="grid gap-4 lg:grid-cols-3">
              {([['rate', 'Win rate by round', 'Tasa de victorias por ronda', true],
                ['average', 'Stars by round', 'Estrellas por ronda', false],
                ['usage', 'Attack use by round', 'Uso de ataques por ronda', true]] as const).map(([field, en, es, percentage]) =>
                <Plot key={field} lang={lang} title={t(en, es)} rows={rounds} x="round_number" y={field} percentage={percentage}
                  detail={field === 'rate' ? knownWars : field === 'usage' ? availableAttacks : row => sampleLabel(t('Wars with stars', 'Guerras con estrellas'), row.scored)}
                  selected={roundSelection} onSelect={selection => toggleParam('ronda', selection.category)} />)}
            </div>
            <DataTable lang={lang} title={t('CWL round performance', 'Rendimiento por ronda CWL')} rows={rounds.filter(inRound)}
              fixed compact info={t('Wars are recorded clan-war sides. Win rate uses known outcomes; stars per war uses wars with recorded stars. Attack use uses matched used and available counts.',
                'Las guerras son observaciones del lado del clan. La tasa de victorias usa resultados conocidos; la media de estrellas usa guerras con estrellas registradas. El uso de ataques requiere ambos recuentos.') + ` ${outcomesInfo(lang)}`} columns={[
              c('round_number', 'Round', 'Ronda'), warCountColumn(lang), { ...c('sample', 'Known results', 'Resultados conocidos'), hidden: true },
              ...outcomeColumns(lang), rateColumn(lang, 'rate', 'Win %', '% victorias'),
              c('average', 'Stars/war', 'Est./guerra'), { ...c('scored', 'Wars with stars', 'Guerras con estrellas'), hidden: true },
              attackUseColumn(lang),
            ]} />
          </>
        })()}
        <DataTable lang={lang} title={t('CWL division history', 'Temporadas y división registrada')}
          info={t('Same season and division: at least five own results, three other clans and 30 peer results. The reference rate weights each known war result equally.',
            'Misma temporada y división: al menos cinco resultados propios, tres clanes pares y 30 resultados de referencia. La media pondera por igual cada guerra con resultado conocido.')}
          rows={(extra.value ?? []).filter(row => !month || row.season === month).map(row => ({
            ...row, difference: number(row.win_rate) !== null && number(row.peer_win_rate) !== null ? Number(row.win_rate) - Number(row.peer_win_rate) : null,
          }))} columns={[
            c('season', 'Season', 'Temporada'), c('division_name', 'Division', 'División'),
            rateColumn(lang, 'win_rate', 'Own win rate', 'Tasa de victorias', 'with_result'),
            rateColumn(lang, 'peer_win_rate', 'Reference mean', 'Media de referencia', 'peer_wars'),
            differenceColumn(lang),
            c('peer_clans', 'Comparable clans', 'Clanes comparables'),
            { ...c('with_result', 'Own results', 'Resultados propios'), hidden: true },
            { ...c('peer_wars', 'Peer results', 'Resultados de referencia'), hidden: true },
          ]} />
        <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} roundFilter={roundFilter} format="cwl" />
      </>}
      {view === 'normal' && records.value && <>
        <NormalResults lang={lang} stats={clanSummary(rows)} month={month}
          timeline={resultTimeline(history, months.at(-1), months[0])} captures={extra.value ?? []}
          resultSelection={resultSelection} onMonth={selectMonthFormat} onResult={selectMonthResult} />
        <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} format="normal" />
      </>}
      {view === 'jugadores' && <>
        <RosterScatter lang={lang} rows={players} metric={allowed(filters.get('eficacia'), ['triple_rate', 'avg_stars', 'destruction'])}
          onMetric={value => filters.update({ eficacia: value })} />
        <DataTable lang={lang} title={t('Clan player performance', 'Rendimiento de los jugadores')}
          searchText={t('Search player', 'Buscar jugador')}
          rows={players} info={t(
            'TH is the recorded level. Participations count player-war records. Stars per attack and triple rate use scored attacks; destruction uses measured attacks. Attack use compares used with available attacks. These are descriptive statistics.',
            'El TH es el nivel registrado. Las participaciones cuentan registros jugador–guerra. Estrellas por ataque y triples usan ataques puntuados; destrucción usa los medidos. El uso compara ataques usados y disponibles. Son cifras descriptivas.')}
          quickSort={[[ 'observed_th', t('Town Hall', 'Ayuntamiento')], ['avg_stars', t('Stars per attack', 'Estrellas por ataque')],
            ['triple_rate', t('Triple rate', 'Tasa de triples')], ['destruction', t('Destruction', 'Destrucción')],
            ['usage', t('Attack use', 'Uso de ataques')], ['participations', t('Participation', 'Participación')]]} columns={[
            linkedColumn('player', t('Player', 'Jugador'), 'player', 'tag'), { ...c('tag', 'Tag', 'Tag'), hidden: true },
            c('observed_th', 'TH', 'TH'), c('participations', 'Part.', 'Part.'),
            { ...attackUseColumn(lang), hidden: true }, rateColumn(lang, 'usage', 'Use %', '% uso'),
            { ...c('stars', 'Stars', 'Estrellas'), hidden: true }, c('sample', 'Attacks', 'Ataques'),
            c('avg_stars', 'Stars/atk.', 'Est./ataque'), rateColumn(lang, 'triple_rate', 'Triples %', '% triples'),
            rateColumn(lang, 'destruction', 'Destr. %', '% destr.', 'measured'),
          ]} />
      </>}
      {view === 'ataques' && (() => {
        const cells = group(selected.filter(row => number(row.attacker_th) !== null && number(row.defender_th) !== null),
          ['attacker_th', 'defender_th'], attackStats)
        const eligible = cells.filter(row => Number(row[sampleField]) >= 10 && number(row[metricField]) !== null)
          .sort((a, b) => Number(b[metricField]) - Number(a[metricField]))
        return <>
          <Select label={t('Metric', 'Métrica')} value={metric} onChange={value => filters.update({ metrica: value })}
            options={[[ 'triples', t('Triples (%)', 'Triples (%)')], ['estrellas', t('Average stars', 'Estrellas medias')],
              ['destruccion', t('Average destruction', 'Destrucción media')], ['volumen', t('Attack volume', 'Ataques')]]} />
          <Matrix lang={lang} rows={cells} metric={metricField} sample={sampleField}
            selected={matrixAttacker && matrixDefender ? { attacker: matrixAttacker, defender: matrixDefender } : undefined}
            onSelect={(attacker, defender) => {
              if (matrixAttacker === attacker && matrixDefender === defender) filters.update({ ataque: '', defensa: '' })
              else filters.update({ ataque: attacker, defensa: defender })
            }} />
          <div className="grid gap-4 lg:grid-cols-2">
          {((metric !== 'volumen' && eligible.length >= 2) || (matrixAttacker && matrixDefender)) && <DataTable lang={lang} fixed
            title={matrixAttacker && matrixDefender ? t('Selected matchup', 'Cruce seleccionado')
              : t('Best and worst matchups (at least 10 valid attacks)', 'Cruces extremos (al menos 10 ataques válidos)')}
            info={t('Matches compare observed attacker and defender TH. Extremes require at least ten qualifying attacks; small samples are descriptive.',
              'Los cruces comparan el TH atacante y defensor observado. Los extremos requieren al menos diez ataques elegibles; son cifras descriptivas.')}
            rows={matrixAttacker && matrixDefender
              ? cells.filter(row => String(row.attacker_th) === matrixAttacker && String(row.defender_th) === matrixDefender)
              : [eligible[0], eligible.at(-1)!]} columns={[c('attacker_th', 'Attacker TH', 'TH atacante'),
              c('defender_th', 'Defender TH', 'TH defensor'), c(metricField, 'Value', 'Valor'), c(sampleField, 'Sample', 'Muestra')]} />}
          <Distribution lang={lang} rows={selected} />
          </div>
        </>
      })()}
      {view === 'ataque' && (() => {
        const observations = modalRows.filter(row => String(row.attacker_th) === ownTH)
        const cells = group(selectRows(observations, month, '').filter(row => number(row.defender_th) !== null), ['defender_th'], attackStats)
        const visibleCells = defenderTH ? cells.filter(row => String(row.defender_th) === defenderTH) : cells
        const trend = calendarRows(group(observations.filter(row => !defenderTH || String(row.defender_th) === defenderTH),
          ['month'], attackStats), months.at(-1), months[0])
        if (extra.identity && !extra.error && !observations.length) return <Empty lang={lang}
          message={t('No attacks with a recorded attacker Town Hall and score.', 'No hay ataques con ayuntamiento atacante y puntuación registrados.')} />
        return <>
          <div className="grid gap-4 lg:grid-cols-2">
            <Plot lang={lang} title={t('Stars per attack by season', 'Estrellas por ataque por temporada')} rows={trend}
              x="month" y="average" detail={sampleText} selected={month ? { category: month } : undefined} onSelect={selectMonthFormat} />
            <Plot lang={lang} title={t('Triple rate by season', 'Tasa de triples por temporada')} rows={trend}
              x="month" y="rate" percentage detail={sampleText} selected={month ? { category: month } : undefined} onSelect={selectMonthFormat} />
          </div>
          {cells.length > 1 && <Plot lang={lang} title={t('Average stars by defender TH', 'Estrellas medias por TH rival')} rows={cells}
              x="defender_th" y="average" kind="bar" selected={defenderTH ? { category: defenderTH } : undefined}
              detail={sampleText} onSelect={selection => toggleParam('defensa', selection.category)} />}
          <DataTable lang={lang} title={t('Performance by opposing Town Hall', 'Rendimiento por ayuntamiento rival')}
            searchText={t('Search matchup', 'Buscar cruce')} rows={visibleCells}
            info={t('TH defender is the opponent’s observed level. Stars and triples use scored attacks; destruction uses attacks with measured destruction.',
              'TH defensor es el nivel observado del rival. Estrellas y triples usan ataques puntuados; la destrucción usa ataques con medición.')} columns={[
            c('defender_th', 'Defender TH', 'TH defensor'), c('average', 'Stars / attack', 'Estrellas / ataque'),
            rateColumn(lang, 'rate', 'Triple %', '% triples', 'sample'),
            rateColumn(lang, 'destruction', 'Destruction %', '% destrucción', 'measured'), c('sample', 'Scored', 'Puntuados'),
            { ...c('measured', 'Measured', 'Medidos'), hidden: true },
          ]} /></>
      })()}
      {view === 'defensa' && (() => {
        const observations = modalRows.filter(row => !defenseTH || String(row.attacker_th) === defenseTH)
        const visible = selectRows(observations, month, '')
        const cells = group(selected.filter(row => number(row.attacker_th) !== null), ['attacker_th'], defenseStats)
        const monthly = group(observations, ['month'], defenseStats)
        const trend = calendarRows(monthly, months.at(-1), months[0])
        const summary = defenseStats(visible)
        if (extra.identity && !modalRows.length) return <Empty lang={lang}
          message={t('No captured defensive attacks for this selection.', 'No hay ataques defensivos capturados para esta selección.')} />
        return <>
          <Cards values={[[t('Attacks received', 'Ataques recibidos'), fmt(lang, summary.attacks)],
            [t('Triple rate received', 'Tasa de triples recibidos'), rate(lang, summary.rate)],
            [t('Average stars received', 'Estrellas recibidas de media'), fmt(lang, summary.average)],
            [t('Scored attacks', 'Ataques puntuados'), fmt(lang, summary.sample)]]} />
          {!!equivalent.value?.length && <References lang={lang} rows={equivalent.value} months={months} month={month} mode={mode}
            defense metricInput={filters.get('referencia_defensa')} th={defenseTH}
            onMetric={value => filters.update({ referencia_defensa: value })} onMonth={category => selectMonthFormat({ category })} />}
          {equivalent.error && <Status lang={lang} error retry={equivalent.retry} />}
          {!equivalent.value?.length && <div className="grid gap-4 md:grid-cols-2">
            <Plot lang={lang} title={t('Stars received per attack by season', 'Estrellas recibidas por ataque y temporada')} rows={trend}
              x="month" y="average" detail={sampleText} selected={month ? { category: month } : undefined} onSelect={selectMonthFormat} />
            {trend.some(row => number(row.rate) !== null) && <Plot lang={lang} title={t('Triple rate received by season', 'Tasa de triples recibidos por temporada')}
              rows={trend} x="month" y="rate" percentage detail={sampleText} selected={month ? { category: month } : undefined} onSelect={selectMonthFormat} />}
          </div>}
          <div className="grid gap-4 md:grid-cols-2">
            <Plot lang={lang} title={t('Stars received by attacker TH', 'Estrellas recibidas por TH atacante')} rows={cells} x="attacker_th" y="average" kind="bar"
              detail={sampleText} selected={defenseTH ? { category: defenseTH } : undefined} onSelect={selection => toggleParam('th_defensa', selection.category)} />
            <Plot lang={lang} title={t('Destruction conceded', 'Destrucción recibida')} rows={cells} x="attacker_th" y="destruction" kind="bar"
              percentage detail={row => sampleLabel(t('Measured defenses', 'Defensas medidas'), row.measured)}
              selected={defenseTH ? { category: defenseTH } : undefined} onSelect={selection => toggleParam('th_defensa', selection.category)} />
          </div>
          <DataTable lang={lang} title={t('Defense by attacker TH', 'Defensa por TH atacante')} searchText={t('Search Town Hall', 'Buscar ayuntamiento')} rows={defenseTH ? cells.filter(row => String(row.attacker_th) === defenseTH) : cells}
            info={t('Only attacks with a recorded attacker TH are included. Stars and triples use scored incoming attacks; destruction uses measured ones.',
              'Solo se incluyen ataques con TH atacante registrado. Estrellas y triples usan ataques recibidos puntuados; la destrucción usa los medidos.')}
            columns={[c('attacker_th', 'Attacker TH', 'TH atacante'), c('average', 'Stars / attack', 'Estrellas / ataque'), c('sample', 'Scored', 'Puntuados'),
              rateColumn(lang, 'destruction', 'Destruction %', '% destrucción', 'measured')]} />
          <DataTable lang={lang} title={t('Defense history', 'Defensa histórica')} rows={selectRows(monthly, month, '')}
            info={t('Each row pools captured incoming attacks with a recorded attacker TH, following the war format and TH filters.',
              'Cada fila agrupa ataques recibidos capturados con TH atacante conocido según los filtros de modalidad y TH.')}
            columns={[c('month', 'Season', 'Temporada'), { ...c('attacks', 'Attacks received', 'Ataques recibidos'), hidden: true },
              c('sample', 'Scored', 'Puntuados'), c('average', 'Stars/atk.', 'Est./ataque'),
              rateColumn(lang, 'rate', 'Triple %', '% triples', 'sample')]} />
        </>
      })()}
      {view === 'comparativas' && <>
        {!equivalent.identity || equivalent.error ? <Status lang={lang} error={equivalent.error} retry={equivalent.retry} />
          : <References lang={lang} rows={equivalent.value ?? []} months={months} month={month} mode={mode}
            metricInput={filters.get('referencia')} th={filters.get('referencia_th') ?? ''}
            onMetric={value => filters.update({ referencia: value })} onTh={value => filters.update({ referencia_th: value })}
            onMonth={category => selectMonthFormat({ category })} />}
        <DataTable lang={lang} fixed title={t('War-format comparison', 'Comparación por modalidad')}
          info={t('Attack usage uses records with paired used/available counts. Triple rates use scored attacks; small samples are descriptive.',
            'El uso requiere recuentos de ataques usados y disponibles. Los triples usan ataques puntuados; las muestras pequeñas son descriptivas.')}
          rows={group(rows, ['war_type'], playerSummary)} columns={[c('war_type', 'War format', 'Modalidad'),
            c('wars', 'Wars', 'Guerras'), c('scored', 'Scored', 'Puntuados'), rateColumn(lang, 'rate', 'Triple %', '% triples'),
            rateColumn(lang, 'usage', 'Attack use %', '% uso de ataques')]} />
      </>}
      {view === 'historial' && <>
        <DataTable lang={lang} title={t('Historical clans', 'Clanes con los que participó')} searchText={t('Search clan', 'Buscar clan')}
          rows={group(rows.filter(row => row.clan_tag), ['clan', 'clan_tag', 'clan_badge'], items => ({ wars: items.length }))}
          columns={[linkedColumn('clan', 'Clan', 'clan', 'clan_tag'), c('wars', 'Wars', 'Guerras')]} />
        <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} />
        {!attackDetails.value ? <Status lang={lang} error={attackDetails.error} retry={attackDetails.retry} /> :
          <DataTable lang={lang} title={t('Attack history', 'Historial de ataques')} searchText={t('Search history', 'Buscar en el historial')}
            info={t('Up to 250 captured attacks per season and format are published. Opponents link to their profiles only when an identity is recorded.',
              'Se publican hasta 250 ataques capturados por temporada y modalidad. Solo se enlaza al perfil del rival si su identidad está registrada.')}
            rows={selectRows(attackDetails.value, month, mode)} columns={[
              c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'), linkedColumn('rival', t('Opponent', 'Rival'), 'player', 'rival_tag'),
              c('attacker_th', 'Attacker TH', 'TH atacante'), c('defender_th', 'Defender TH', 'TH defensor'),
              c('stars', 'Stars', 'Estrellas'), c('destruction_pct', 'Destr. (%)', 'Destr. (%)'),
            ]} />}
      </>}
    </section>}
  </>
}

export default function Entity({ snapshot, lang, kind }: ViewProps & { kind: Kind }) {
  const parameter = useParams().tag
  const filters = useSelection('clanreport.explorer')
  const raw = parameter ?? filters.params.get('tag')
  const tag = raw ? '#' + raw.trim().replace(/^#+/u, '').toUpperCase() : ''
  return tag ? <ProfileView key={`${kind}/${tag}`} snapshot={snapshot} lang={lang} kind={kind} tag={tag} />
    : <Examples snapshot={snapshot} lang={lang} kind={kind} />
}
