import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useParams, useSearchParams } from 'react-router-dom'
import neutralShield from '../../../app/static/neutral-shield.svg'
import playerHelm from '../../../app/static/player-helm.svg'
import type { ClanHeader, Kind, PlayerHeader, Row } from './data'
import { attackStats, benchmark, clanSummary, group, number, playerSummary, ratio, roster, selectRows, sum } from './analytics'
import { Distribution, FormatComparison, Matrix, Plot } from './plots'
import type { PlotSelection } from './plots'
import { NormalResults, rateColumn, ResultBalance, resultColumns, ResultRates, resultTimeline } from './WarResults'
import { allowed, badgeUrl, Cards, column, copy, DataTable, divisionLabel, Empty, entityUrl, Favorite, fmt, LimitedList, linkedColumn, percent, seasonLabel, Select, Share,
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
type GroupLink = { month: string; group_key: string; division_name: string | null; names: string[] | null; wars: number }

function History({ lang, kind, rows, resultFilter = '', roundFilter = '', normal = false }: {
  lang: Lang; kind: Kind; rows: Row[]; resultFilter?: string; roundFilter?: string; normal?: boolean
}) {
  const visible = rows.filter(row => (!resultFilter || row.result === resultFilter) &&
    (!roundFilter || String(row.round_number) === roundFilter))
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const clanName = { ...linkedColumn('clan', 'Clan', 'clan', 'clan_tag'), render: (row: Row) =>
    <span className="entity-cell"><img src={badgeUrl(row.clan_badge) ?? neutralShield} width="22" height="22" alt="" />
      {row.clan_tag ? <Link to={entityUrl('clan', String(row.clan_tag))}>{row.clan ?? row.clan_tag}</Link> : row.clan ?? '—'}</span> }
  return <DataTable lang={lang} rows={visible} searchText={copy(lang, 'Search history', 'Buscar en el historial')} title={copy(lang, 'War history', 'Historial de guerras')} columns={[
    c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'),
    ...(normal ? [] : [c('round_number', 'Round', 'Ronda')]), ...(kind === 'player' ? [
      clanName, c('th', 'Observed TH', 'TH observado'),
    ] : [{ ...c('opponent', 'Opponent', 'Rival'), render: (row: Row) => <span className="entity-cell">
      <img src={badgeUrl(row.opponent_badge) ?? neutralShield} width="22" height="22" alt="" />{row.opponent ?? '—'}</span> },
      c('result', 'Result', 'Resultado'), c('stars', 'Stars', 'Estrellas'),
      c('destruction_pct', 'Destruction (%)', 'Destrucción (%)')]),
    ...(!normal || count(visible, 'attacks_used') ? [c('attacks_used', 'Attacks used', 'Ataques usados')] : []),
    ...(!normal || count(visible, 'attacks_available') ? [c('attacks_available', 'Available', 'Disponibles')] : []),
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
    const fields = ['pestana', 'temporada', 'modalidad', 'metrica', 'ataque', 'jugadores', 'jugadores_th', 'resultado', 'ronda', 'defensa', 'th_defensa']
    if (fields.some(field => filters.params.has(field))) {
      filters.remember(Object.fromEntries(fields.filter(field => filters.params.has(field))
        .map(field => [field, filters.params.get(field)!])))
    }
  }, [location.search])
  const mode = kind === 'clan' && (view === 'cwl' || view === 'normal') ? view
    : view === 'comparativas' ? '' : requestMode && modes.has(requestMode) ? requestMode : ''
  const records = useResource(signal => summary ? snapshot.history(kind, tag, signal) : Promise.resolve([]),
    [snapshot, kind, tag, Boolean(summary)])
  const all = monthRows(records.value ?? [])
  const rows = selectRows(all, month, mode)
  const history = selectRows(all, '', mode)
  const [detail, showDetail] = useState(false)
  const attackDetails = useResource(signal => kind === 'player' && view === 'historial' && detail
    ? snapshot.history('player_attacks', tag, signal) : Promise.resolve([]),
  [snapshot, kind, tag, view, detail])
  const needsAttack = view === 'ataques' || view === 'ataque' || (kind === 'player' && view === 'resumen')
  const [extraKey, otherKey] = view === 'cwl' ? ['clan-cwl', 'clan-groups']
    : view === 'normal' ? ['clan-normal', null] : view === 'jugadores' ? ['roster', null]
    : view === 'defensa' ? ['player-defense', null] : view === 'comparativas' ? ['peers', null]
    : needsAttack ? [`${kind}-attacks`, null] : [null, null]
  const extra = useResource(signal => extraKey ? snapshot.view<Row[]>(extraKey, tag, signal) : Promise.resolve([]),
    [snapshot, extraKey, tag])
  const links = useResource(signal => otherKey ? snapshot.view<GroupLink[]>(otherKey, tag, signal) : Promise.resolve([]),
    [snapshot, otherKey, tag])
  // Clan capture rows are already normal-war-only and have no war_type column.
  const selected = selectRows(extra.value ?? [], month, extraKey === 'clan-normal' ? '' : mode)
  const rosterScope = filters.get('jugadores') ? (filters.get('jugadores') === 'all' ? 'all' : 'cwl')
    : filters.get('modalidad') ? 'all' : 'cwl'
  const cwlMonths = [...new Set((extra.value ?? []).filter(row => row.war_type === 'cwl')
    .map(row => String(row.month)))].sort().reverse()
  const rosterMonth = rosterScope === 'cwl' ? allowed(month, ['', ...cwlMonths]) : month
  const rosterSource = selectRows(extra.value ?? [], rosterMonth, rosterScope === 'cwl' ? 'cwl' : mode)
  const rosterTHValues = [...new Set(rosterSource.map(row => row.observed_th).filter(value => value !== null && value !== undefined)
    .map(String))].sort((a, b) => Number(b) - Number(a))
  const rosterTH = allowed(filters.get('jugadores_th'), ['', ...rosterTHValues])
  const rosterRows = rosterTH ? rosterSource.filter(row => String(row.observed_th) === rosterTH) : rosterSource
  const scopeMode = view === 'jugadores' && kind === 'clan' ? (rosterScope === 'cwl' ? 'cwl' : mode) : mode
  const hideMode = (kind === 'clan' && (view === 'cwl' || view === 'normal' || (view === 'jugadores' && rosterScope === 'cwl')))
    || (kind === 'player' && view === 'comparativas')
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const t = (en: string, es: string) => copy(lang, en, es)
  const formatScope = scopeMode === 'cwl' ? t('CWL only', 'Solo CWL')
    : scopeMode === 'normal' ? t('Normal wars only', 'Solo guerras normales')
      : t('CWL and normal wars', 'Guerras CWL y normales')
  const scopeText = `${seasonLabel(lang, rosterScope === 'cwl' && view === 'jugadores' && kind === 'clan' ? rosterMonth : month)} · ${formatScope}`
  const th = kind === 'player' ? (data as PlayerHeader | undefined)?.[2] : (data as ClanHeader | undefined)?.[3]
  const insignia = kind === 'clan' ? badgeUrl((data as ClanHeader | undefined)?.[2]) ?? neutralShield : playerHelm
  const availableTH = [...new Set(selected.filter(row => number(row.stars) !== null && number(row.defender_th) !== null &&
    number(row.attacker_th) !== null).map(row => Number(row.attacker_th)))].sort((a, b) => b - a).map(String)
  const ownTH = allowed(filters.get('ataque'), availableTH)
  const resultFilter = allowed(filters.get('resultado'), ['', 'win', 'lose', 'tie'])
  const resultSelection = month || resultFilter ? { category: month || undefined, seriesKey: resultFilter || undefined } : undefined
  const roundFilter = /^\d+$/u.test(filters.get('ronda') ?? '') ? filters.get('ronda')! : ''
  const defenderTH = allowed(filters.get('defensa'), ['', ...[...new Set(selected.map(row => row.defender_th)
    .filter(value => value !== null && value !== undefined).map(String))].sort((a, b) => Number(b) - Number(a))])
  const defenseTH = allowed(filters.get('th_defensa'), ['', ...[...new Set(selected.map(row => row.attacker_th)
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
    {returnToRanking && <Link to={returnTo}>{t('Back to Rankings', 'Volver a Rankings')}</Link>}
    <section className={`hero panel identity-${kind}`}>
      {insignia && <img className="float-right h-14 w-14" src={insignia} alt="" />}
      <p className="eyebrow">{title} · {tag}</p><h1>{displayName}</h1>
      <p className="muted"><span className="sr-only" data-testid="profile-id">{data[0]}</span>
        {typeof th === 'number' && <> · {kind === 'player' ? t('Town Hall', 'Ayuntamiento') : t('Level', 'Nivel')} {th}</>}
        {!!months.length && <> · {t('Latest observed month', 'Último mes observado')}: {seasonLabel(lang, months[0])}</>}</p>
      <div className="mt-4 flex flex-wrap gap-2"><Favorite lang={lang} entry={{ kind, tag, name: displayName }} />
        <Link className="profile-search" to={kind === 'clan' ? '/clanes' : '/jugadores'}>
          {kind === 'clan' ? t('Find another clan', 'Buscar otro clan') : t('Find another player', 'Buscar otro jugador')}</Link>
        <Share lang={lang} selection={{ pestana: view, temporada: month || 'historico',
          modalidad: view === 'jugadores' && kind === 'clan' && rosterScope === 'cwl' ? 'cwl' : mode || 'todas',
          metrica: view === 'ataques' ? metric : '', ataque: view === 'ataque' ? ownTH : view === 'ataques' ? matrixAttacker : '',
          defensa: view === 'ataque' ? defenderTH : view === 'ataques' ? matrixDefender : '', resultado: resultFilter,
          ronda: view === 'cwl' ? roundFilter : '', th_defensa: view === 'defensa' ? defenseTH : '',
          jugadores: view === 'jugadores' ? rosterScope : '', jugadores_th: view === 'jugadores' ? rosterTH : '' }} /></div>
    </section>
    {!summary && <Empty lang={lang} message={kind === 'clan' ? t('No published wars yet', 'Aún no hay guerras publicadas') : undefined} />}
    {summary && <section className={`space-y-5 identity-${kind}`}>
      <nav className="section-tabs" aria-label={t('Profile sections', 'Secciones del perfil')}>
        {tabs[kind].map(([key, en, es]) => <button key={key} aria-pressed={key === view} onClick={() => filters.update({ pestana: key })}>
          {t(en, es)}</button>)}
        {kind === 'clan' && <details className="coverage-info">
          <summary aria-label={t('Partial coverage', 'Cobertura parcial')} title={t('Partial coverage', 'Cobertura parcial')}>ⓘ</summary>
          <div className="panel"><strong>{t('Partial coverage', 'Cobertura parcial')}</strong>
            <p>{t('Historical collection began in March 2026. Available records are partial and vary by clan, season and war format.',
              'La recopilación histórica comenzó en marzo de 2026. Los registros disponibles son parciales y varían según el clan, la temporada y la modalidad de guerra.')}</p>
          </div>
        </details>}
      </nav>
      <details className="panel" open><summary>{t('Filters', 'Filtros')}</summary>
      <div className="mt-2 grid grid-cols-2 items-end gap-3 md:grid-cols-4">
        <Select label={t('Season', 'Temporada')} value={month} options={['', ...months].map(value => [value, seasonLabel(lang, value)])}
          onChange={value => filters.update({ temporada: value })} />
        {!hideMode && <Select label={t('War format', 'Modalidad')} value={mode}
          options={[['', t('All', 'Todas')], ['cwl', 'CWL'], ['normal', t('Normal wars', 'Guerras normales')]]}
          onChange={value => filters.update({ modalidad: value })} />}
        <button className="subtle" onClick={() => filters.reset({ pestana: view })}>{t('Reset filters', 'Restablecer filtros')}</button>
      </div>
      <p className="muted mt-2">{t('Scope', 'Alcance')}: {scopeText}</p>
      {!!selectionChips.length && <div className="mt-2 flex flex-wrap gap-2">{selectionChips.map(chip =>
        <button type="button" className="active-selection" key={chip.label} aria-label={`${t('Clear selection', 'Quitar selección')}: ${chip.label}`}
          onClick={() => filters.update(chip.clear)}>{chip.label} <span aria-hidden="true">×</span></button>)}</div>}
      {clanResults && resultFilter && <p className="muted mt-2 text-sm">{t(
        'The result selection filters war history. Rates still use all known results in the selected season, format and round.',
        'La selección de resultado filtra el historial. Las tasas siguen utilizando todos los resultados conocidos de la temporada, modalidad y ronda seleccionadas.')}</p>}</details>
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
              x="month" y="rate" split="war_type" percentage
              selected={month || mode ? { category: month || undefined, seriesKey: mode || undefined } : undefined} onSelect={selectMonthFormat} />
            <details className="panel"><summary>{t('Season samples', 'Muestra por temporada')}</summary>
              <DataTable lang={lang} title={t('Season samples', 'Muestra por temporada')} rows={selectRows(trends, month, mode)}
                columns={[c('war_type', 'War format', 'Modalidad'), ...resultColumns(lang)]} compact />
            </details>
            <details className="panel"><summary>{t('War-format comparison', 'Comparación por modalidad')}</summary>
              <DataTable lang={lang} title={t('War-format comparison', 'Comparación por modalidad')} rows={comparison}
                columns={resultColumns(lang, false)} compact />
              <p className="muted">{t('Small samples are descriptive; results do not rank the formats.',
                'Las muestras pequeñas son descriptivas; los resultados no clasifican las modalidades.')}</p>
            </details>
            {resultFilter && <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} normal={mode === 'normal'} />}
          </>
        })() : (() => {
          const stats = playerSummary(rows)
          const trend = group(all, ['month', 'war_type'], playerSummary)
          return <>
            <Cards values={[[t('Attack usage', 'Uso de ataques'), rate(lang, stats.usage)],
              [t('Average stars', 'Estrellas por ataque'), fmt(lang, stats.average), 'star'], [t('Triples', 'Triples'), rate(lang, stats.rate), 'star']]} />
            <p className="muted">{fmt(lang, stats.used)}/{fmt(lang, stats.available)} {t('attacks used', 'ataques usados')} · {fmt(lang, stats.triples)}/{fmt(lang, stats.scored)} {t('triples', 'triples')}</p>
            <div className="grid gap-4 md:grid-cols-3">
              {([['average', 'Stars by season', 'Estrellas por temporada'], ['rate', 'Triples by season', 'Triples por temporada'],
                ['usage', 'Attack usage by season', 'Uso de ataques por temporada']] as const).map(([field, en, es]) =>
                <Plot key={field} lang={lang} title={t(en, es)} rows={trend} x="month" y={field} split="war_type" percentage={field !== 'average'}
                  selected={{ category: month || undefined, seriesKey: mode || undefined }} onSelect={selectMonthFormat} />)}
            </div>
            <DataTable lang={lang} title={t('Volume by season', 'Muestra por temporada')} rows={trend}
              columns={[c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'), c('used', 'Used', 'Usados'),
                c('available', 'Available', 'Disponibles'), c('average', 'Stars per attack', 'Estrellas por ataque'),
                c('rate', 'Triples (%)', 'Triples (%)'), c('scored', 'Scored attacks', 'Ataques puntuados')]} />
            {extra.identity && <Distribution rows={selected} lang={lang} />}
          </>
        })()}
        <div className="flex flex-wrap gap-2">
          {kind === 'clan' ? <>
            <button className="subtle" onClick={() => filters.update({ pestana: 'cwl' })}>{t('See CWL details', 'Ver detalle de CWL')}</button>
            <button className="subtle" onClick={() => filters.update({ pestana: 'ataques' })}>{t('See attack analysis', 'Ver análisis de ataques')}</button>
          </> : <button className="subtle" onClick={() => filters.update({ pestana: 'ataque' })}>{t('See attack details', 'Ver detalle de ataque')}</button>}
          <button className="subtle" onClick={() => { showDetail(false); filters.update({ pestana: kind === 'clan' ? 'normal' : 'historial' }) }}>
            {t('Show history', 'Ver historial')}</button>
        </div>
      </>}
      {view === 'cwl' && <>
        {!!matches.length && <section className="panel"><h2>{t('Observed groups', 'Grupos observados')}</h2>
          <LimitedList key={month} items={matches.map(row => <Link className="result" key={`${row.month}/${row.group_key}`}
            to={groupUrl(row)}>
            {row.month.slice(0, 7)} · {row.division_name ? divisionLabel(lang, row.division_name) : '—'} · {(row.names ?? []).slice(0, 2).join(' / ')} · {row.wars}</Link>)}
            more={n => t(`View ${n} more ${n === 1 ? 'group' : 'groups'}`, n === 1 ? 'Ver el grupo restante' : `Ver los ${n} grupos restantes`)}
            less={t('Show fewer groups', 'Ver menos grupos')} />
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
                rows={timeline} x="month" y="rate" percentage selected={month ? { category: month } : undefined} onSelect={selectMonthFormat} />
            </div>
            <details className="panel"><summary>{t('Season samples', 'Muestra por temporada')}</summary>
              <DataTable lang={lang} title={t('Season samples', 'Muestra por temporada')} rows={selectRows(timeline, month, '')}
                columns={resultColumns(lang)} compact />
            </details>
            <div className="grid gap-4 lg:grid-cols-3">
              {([['rate', 'Win rate by round', 'Tasa de victorias por ronda', true],
                ['average', 'Stars by round', 'Estrellas por ronda', false],
                ['usage', 'Attack use by round', 'Uso de ataques por ronda', true]] as const).map(([field, en, es, percentage]) =>
                <Plot key={field} lang={lang} title={t(en, es)} rows={rounds} x="round_number" y={field} percentage={percentage}
                  selected={roundSelection} onSelect={selection => toggleParam('ronda', selection.category)} />)}
            </div>
            <DataTable lang={lang} title={t('Round samples', 'Muestra por ronda')} rows={rounds.filter(inRound)} compact columns={[
              c('round_number', 'Round', 'Ronda'), c('wars', 'Wars', 'Guerras'), c('sample', 'Known results', 'Resultados conocidos'),
              c('wins', 'Wins', 'Victorias'), c('ties', 'Draws', 'Empates'), c('losses', 'Losses', 'Derrotas'),
              rateColumn(lang, 'rate', 'Win rate (%)', 'Tasa de victorias (%)'),
              c('average', 'Stars per war', 'Estrellas por guerra'), c('scored', 'Wars with stars', 'Guerras con estrellas'),
              c('used', 'Attacks used', 'Ataques usados'), c('available', 'Available', 'Disponibles'),
            ]} />
          </>
        })()}
        <p className="muted">{t('Same season and division: at least five own results, three other clans and 30 peer results.',
          'Misma temporada y división: al menos cinco resultados propios, tres clanes pares y 30 resultados de referencia.')}</p>
        <DataTable lang={lang} title={t('CWL division history', 'Temporadas y división registrada')}
          rows={(extra.value ?? []).filter(row => !month || row.season === month)} columns={[
            c('season', 'Season', 'Temporada'), c('division_name', 'Division', 'División'), c('with_result', 'Known results', 'Con resultado'),
            rateColumn(lang, 'win_rate', 'Win rate (%)', 'Tasa de victorias (%)'), c('peer_wars', 'Peer results', 'Resultados de referencia'),
            rateColumn(lang, 'peer_win_rate', 'Peer win rate (%)', 'Tasa de victorias de referencia (%)'),
          ]} />
        <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} roundFilter={roundFilter} />
      </>}
      {view === 'normal' && records.value && <>
        <NormalResults lang={lang} stats={clanSummary(rows)} month={month}
          timeline={resultTimeline(history, months.at(-1), months[0])} captures={extra.value ?? []}
          resultSelection={resultSelection} onMonth={selectMonthFormat} onResult={selectMonthResult} />
        <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} normal />
      </>}
      {view === 'jugadores' && <>
        <section className="panel space-y-3" aria-label={t('Player performance scope', 'Alcance del rendimiento')}>
          <div className="section-tabs" aria-label={t('Player performance scope', 'Alcance del rendimiento')}>
            <button aria-pressed={rosterScope === 'cwl'} onClick={() => filters.update({ jugadores: 'cwl' })}>{t('CWL season', 'Temporada CWL')}</button>
            <button aria-pressed={rosterScope === 'all'} onClick={() => filters.update({ jugadores: 'all' })}>{t('Other war formats', 'Otras modalidades')}</button>
          </div>
          <div className="grid grid-cols-2 items-end gap-3 md:grid-cols-4">
            {rosterScope === 'cwl' && <Select label={t('CWL season', 'Temporada CWL')} value={rosterMonth}
              options={['', ...cwlMonths].map(value => [value, seasonLabel(lang, value)])}
              onChange={value => filters.update({ jugadores: 'cwl', temporada: value })} />}
            <Select label={t('Observed Town Hall', 'Ayuntamiento observado')} value={rosterTH}
              options={['', ...rosterTHValues].map(value => [value, value ? `TH ${value}` : t('All', 'Todos')])}
              onChange={value => filters.update({ jugadores_th: value })} />
          </div>
          <p className="muted">{rosterScope === 'cwl'
            ? t('CWL attacks only, for the selected season. Raw statistics are descriptive and are not a player-quality ranking.',
              'Solo ataques de CWL, para la temporada seleccionada. Las estadísticas brutas son descriptivas y no constituyen una clasificación de calidad del jugador.')
            : t('This selection follows the war-format filter above. Raw statistics are descriptive.',
              'Esta selección sigue el filtro de modalidad anterior. Las estadísticas brutas son descriptivas.')}</p>
        </section>
        <DataTable lang={lang} title={t('Clan player performance', 'Rendimiento de los jugadores')}
          searchText={t('Search player', 'Buscar jugador')}
          rows={roster(rosterRows)} pageSize={100} columns={[
            linkedColumn('player', t('Player', 'Jugador'), 'player', 'tag'), c('tag', 'Tag', 'Tag'),
            c('observed_th', 'Latest observed TH', 'Último TH observado'),
            c('participations', 'Participations', 'Participaciones'),
            { key: 'used', title: t('Attacks used / available', 'Ataques usados / disponibles'),
              render: row => `${fmt(lang, number(row.used))} / ${fmt(lang, number(row.available))}`,
              exportValue: row => number(row.used) === null && number(row.available) === null ? null : `${row.used ?? ''}/${row.available ?? ''}` },
            c('stars', 'Total stars', 'Estrellas totales'), c('sample', 'Scored attacks', 'Ataques puntuados'),
            c('avg_stars', 'Stars per attack', 'Estrellas por ataque'), c('triple_rate', 'Triples (%)', 'Triples (%)'),
            c('destruction', 'Average destruction (%)', 'Destrucción media (%)'),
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
          {((metric !== 'volumen' && eligible.length >= 2) || (matrixAttacker && matrixDefender)) && <DataTable lang={lang}
            title={matrixAttacker && matrixDefender ? t('Selected matchup', 'Cruce seleccionado')
              : t('Best and worst matchups (at least 10 valid attacks)', 'Cruces extremos (al menos 10 ataques válidos)')}
            rows={matrixAttacker && matrixDefender
              ? cells.filter(row => String(row.attacker_th) === matrixAttacker && String(row.defender_th) === matrixDefender)
              : [eligible[0], eligible.at(-1)!]} columns={[c('attacker_th', 'Attacker TH', 'TH atacante'),
              c('defender_th', 'Defender TH', 'TH defensor'), c(metricField, 'Value', 'Valor'), c(sampleField, 'Sample', 'Muestra')]} />}
          <Distribution lang={lang} rows={selected} />
        </>
      })()}
      {view === 'ataque' && (() => {
        const cells = group(selected.filter(row => String(row.attacker_th) === ownTH && number(row.defender_th) !== null &&
          number(row.stars) !== null), ['defender_th'], attackStats)
        const visibleCells = defenderTH ? cells.filter(row => String(row.defender_th) === defenderTH) : cells
        if (extra.identity && !extra.error && !cells.length) return <Empty lang={lang}
          message={t('No matchups with both Town Halls and a recorded score.', 'No hay cruces con ambos ayuntamientos y estrellas registradas.')} />
        return <><Select label={t('Observed attacker TH', 'Ayuntamiento atacante observado')} value={ownTH}
          options={availableTH.map(value => [value, `TH ${value}`])} onChange={value => filters.update({ ataque: value })} />
          {visibleCells.length === 1 ? <p className="panel">{t('Defender Town Hall', 'Ayuntamiento rival')} · TH {visibleCells[0].defender_th}
            {' · '}{fmt(lang, number(visibleCells[0].average))} {t('stars per attack', 'estrellas por ataque')}
            {' · '}{rate(lang, number(visibleCells[0].rate))} {t('triples', 'de triples')}</p>
            : <Plot lang={lang} title={t('Average stars by defender TH', 'Estrellas medias por TH rival')} rows={cells}
              x="defender_th" y="average" kind="bar" selected={defenderTH ? { category: defenderTH } : undefined}
              onSelect={selection => toggleParam('defensa', selection.category)} />}
          <DataTable lang={lang} title={t('Attack matchups', 'Cruces individuales')} searchText={t('Search matchup', 'Buscar cruce')} rows={visibleCells} columns={[
            c('defender_th', 'Defender TH', 'TH defensor'), c('average', 'Average stars', 'Estrellas medias'),
            c('rate', 'Triples (%)', 'Triples (%)'), c('sample', 'Sample', 'Muestra'),
          ]} /></>
      })()}
      {view === 'defensa' && (() => {
        const cells = group(selected, ['attacker_th'], items => ({
          scored: sum(items, 'scored'), measured: sum(items, 'measured'),
          stars: ratio(sum(items, 'stars_sum'), sum(items, 'scored')),
          destruction: ratio(sum(items, 'destruction_sum'), sum(items, 'measured')),
        }))
        const defense = (items: Row[]) => ({ sample: count(items, 'max_stars_conceded'),
          average: ratio(sum(items, 'max_stars_conceded'), count(items, 'max_stars_conceded')),
          defenses: sum(items, 'recorded_defenses'), triples: sum(items, 'triples_conceded') })
        const summary = defense(rows)
        if (records.value && !(Number(summary.defenses) > 0) && !cells.length) return <Empty lang={lang}
          message={t('No captured defensive attacks for this selection.', 'No hay ataques defensivos capturados para esta selección.')} />
        return <>
          {extra.identity && !cells.length && <p className="muted">{t('Defenses are recorded without the attacker Town Hall.',
            'Hay defensas registradas, pero no se dispone del nivel del atacante.')}</p>}
          <Cards values={[[t('Attacks received', 'Ataques recibidos'), fmt(lang, summary.defenses)],
            [t('Triples conceded', 'Triples concedidos'), fmt(lang, summary.triples)],
            [t('Average worst defense', 'Peor defensa media'), fmt(lang, summary.average)],
            [t('Scored wars', 'Guerras puntuadas'), fmt(lang, summary.sample)]]} />
          <div className="grid gap-4 md:grid-cols-2">
            <Plot lang={lang} title={t('Stars conceded', 'Estrellas recibidas')} rows={cells} x="attacker_th" y="stars" kind="bar"
              selected={defenseTH ? { category: defenseTH } : undefined} onSelect={selection => toggleParam('th_defensa', selection.category)} />
            <Plot lang={lang} title={t('Destruction conceded', 'Destrucción recibida')} rows={cells} x="attacker_th" y="destruction" kind="bar"
              percentage selected={defenseTH ? { category: defenseTH } : undefined} onSelect={selection => toggleParam('th_defensa', selection.category)} />
          </div>
          <DataTable lang={lang} title={t('Defense by attacker TH', 'Defensa por TH atacante')} searchText={t('Search Town Hall', 'Buscar ayuntamiento')} rows={defenseTH ? cells.filter(row => String(row.attacker_th) === defenseTH) : cells}
            columns={[c('attacker_th', 'Attacker TH', 'TH atacante'), c('stars', 'Stars', 'Estrellas'), c('scored', 'Scored', 'Puntuados'),
              c('destruction', 'Destruction', 'Destrucción'), c('measured', 'Measured', 'Medidos')]} />
          <DataTable lang={lang} title={t('Defense history', 'Defensa histórica')} rows={group(rows, ['month', 'war_type'], defense)}
            columns={[c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'),
              c('sample', 'Scored wars', 'Guerras puntuadas'), c('average', 'Average worst defense', 'Peor defensa media'),
              c('defenses', 'Attacks received', 'Ataques recibidos'), c('triples', 'Triples conceded', 'Triples concedidos')]} />
        </>
      })()}
      {view === 'comparativas' && <>
        <FormatComparison lang={lang} rows={group(rows, ['war_type'], playerSummary)} sample="scored" threshold={10} />
        <DataTable lang={lang} title={t('War-format comparison', 'Comparación por modalidad')}
          rows={group(rows, ['war_type'], playerSummary)} columns={[c('war_type', 'War format', 'Modalidad'),
            c('wars', 'Wars', 'Guerras'), c('triples', 'Triples', 'Triples'), c('scored', 'Scored', 'Puntuados'), c('rate', 'Triples (%)', 'Triples (%)')]} />
        <p className="muted">{t('Same month, format, TH matchup and division. Excludes this player; requires 30 peer attacks, three peers and five own matches for rates.',
          'Mismo mes, modalidad, cruce y división. Se excluye al jugador: 30 ataques de tres pares y cinco ataques propios comparables para las tasas.')}</p>
        <DataTable lang={lang} title={t('Weighted peer benchmark', 'Referencia ponderada de ataques equivalentes')}
          rows={benchmark(selected)} columns={[c('war_type', 'War format', 'Modalidad'), c('total', 'Total', 'Total'),
            c('matched', 'Matched', 'Comparables'), c('peers', 'Peer sample', 'Ataques de referencia'),
            c('player_rate', 'Player triples (%)', 'Triples del jugador (%)'), c('peer_rate', 'Peer triples (%)', 'Triples de referencia (%)')]} />
      </>}
      {view === 'historial' && <>
        <DataTable lang={lang} title={t('Historical clans', 'Clanes con los que participó')} searchText={t('Search clan', 'Buscar clan')}
          rows={group(rows.filter(row => row.clan_tag), ['clan', 'clan_tag', 'clan_badge'], items => ({ wars: items.length }))}
          columns={[linkedColumn('clan', 'Clan', 'clan', 'clan_tag'), c('wars', 'Wars', 'Guerras')]} />
        <History lang={lang} kind={kind} rows={rows} resultFilter={resultFilter} />
        <button aria-expanded={detail} onClick={() => showDetail(!detail)}>
          {t('Captured individual attacks', 'Ataques individuales capturados')}</button>
        {detail && (!attackDetails.value ? <Status lang={lang} error={attackDetails.error} retry={attackDetails.retry} /> :
          <DataTable lang={lang} title={t('Captured individual attacks', 'Ataques individuales capturados')} searchText={t('Search history', 'Buscar en el historial')}
            rows={selectRows(attackDetails.value, month, mode).slice(0, 250)} columns={[
              c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'), c('rival', 'Rival', 'Rival'),
              c('attacker_th', 'Attacker TH', 'TH atacante'), c('defender_th', 'Defender TH', 'TH defensor'),
              c('stars', 'Stars', 'Estrellas'), c('destruction_pct', 'Destruction (%)', 'Destrucción (%)'),
            ]} />)}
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
