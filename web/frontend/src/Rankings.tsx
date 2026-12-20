import { useEffect } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import neutralShield from '../../../app/static/neutral-shield.svg'
import type { RankFilter, Row, Scopes } from './data'
import { allowed, badgeUrl, Cards, copy, DataTable, divisionLabel, Empty, EntityName, Filters, fmt, Info, percent, preferredSeason,
  readPreference, seasonLabel, Select, Share, Status, useResource, writePreference } from './ui'
import type { ViewProps } from './ui'

const metrics = {
  triples: ['Triples (%)', 'Triples (%)'], avg_stars: ['Stars per attack', 'Estrellas por ataque'],
  destruction: ['Destruction (%)', 'Destrucción (%)'], wins: ['Win rate (%)', 'Tasa de victorias (%)'],
  usage: ['Attack usage (%)', 'Uso de ataques (%)'],
} as const
const aliases: Record<string, string> = { estrellas: 'avg_stars', destruccion: 'destruction', victorias: 'wins', uso: 'usage' }
const prefix = 'clanreport.rankings'

export default function Rankings({ snapshot, lang }: ViewProps) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const [params, setParams] = useSearchParams()
  const { key, state } = useLocation()
  const scopes = useResource(async signal => {
    const [rank, sample] = await Promise.all([snapshot.scopes(signal),
      snapshot.view<Record<string, Record<string, number>>>('ranking-seasons', null, signal)])
    return { rank, sample }
  }, [snapshot])
  const saved = (name: string) => readPreference<string>(`${prefix}.${name}`, '', sessionStorage)
  const explicitMode = [params.get('mode'), params.get('pestana'), params.get('modalidad')].find(value => value === 'cwl' || value === 'normal')
  const mode = explicitMode ?? (saved('mode') === 'normal' ? 'normal' : 'cwl')
  const kind = mode === 'cwl' && ['clan', 'clanes'].includes(params.get('kind') ?? params.get('tipo') ?? (explicitMode && params.has('temporada') ? '' : saved('cwl-kind')))
    ? 'clan' : 'player'
  const scope = `${prefix}.${mode}.${kind}`
  const preferences = readPreference<Record<string, string>>(scope, {}, sessionStorage)
  const explicitFilters = ['season', 'temporada', 'division', 'metric', 'metrica', 'minimum', 'minimo', 'pair', 'ataque', 'defensa']
    .some(name => params.has(name))
  const get = (name: string, legacy = name) => params.get(name) ?? params.get(legacy) ?? (explicitFilters ? null : preferences[name])
  const [players, clans, names, samples]: Scopes = scopes.value?.rank ?? [{}, {}]
  const seasonSamples = scopes.value?.sample?.[mode]
  const seasons = Object.keys(kind === 'player' ? players : clans)
    .filter(month => kind === 'clan' || Object.hasOwn(players[month], mode)).sort().reverse()
  const defaultSeason = preferredSeason(seasons, kind === 'player' ? seasons.filter(item =>
    (seasonSamples?.[item.slice(0, 7)] ?? samples?.[item]?.[mode] ?? 0) >= 100) : [])
  const request = get('season', 'temporada') ?? (explicitFilters ? '' : saved('last-season'))
  const season = allowed(request?.length === 7 ? `${request}-01` : request, seasons, defaultSeason)
  const divisions = kind === 'player' ? players[season]?.[mode] ?? [] : clans[season] ?? []
  const division = allowed(get('division'), divisions)
  const choices = kind === 'player' ? ['triples', 'avg_stars', 'destruction'] : ['wins', 'usage']
  const metricInput = get('metric', 'metrica') ?? ''
  const metric = allowed(Object.hasOwn(aliases, metricInput) ? aliases[metricInput] : metricInput, choices)
  const input = get('minimum', 'minimo') ?? ''
  const minimum = /^\d{1,3}$/u.test(input) && Number(input) >= 5 && Number(input) <= 100 ? Number(input) : 5
  const filter: RankFilter = { kind, month: season, mode, division, metric, minimum, pair: '' }
  const options = useResource(signal => season && kind === 'player' ? snapshot.pairs(filter, signal) : Promise.resolve([]),
    [snapshot, kind, season, mode, division, metric, minimum])
  const pairs = options.value ?? []
  const requested = get('pair')?.split('/') ?? [get('ataque'), get('defensa')]
  const attackers = [...new Set(pairs.map(pair => pair.split('/')[0]))]
  const attack = allowed(requested[0] ?? null, attackers)
  const defenders = pairs.filter(pair => pair.startsWith(attack + '/')).map(pair => pair.split('/')[1])
  const defense = allowed(requested[1] ?? null, defenders)
  const pair = attack && defense ? `${attack}/${defense}` : ''
  const ready = Boolean(season && (kind === 'clan' ? division : pair))
  const topN = allowed(get('top'), ['10', '25', '50', '100', 'all'], '100')
  const allRanks = topN === 'all'
  const result = useResource(signal => ready ? snapshot.ranking({ ...filter, pair }, signal, allRanks ? Infinity : 100) : Promise.resolve([]),
    [snapshot, kind, season, mode, division, metric, minimum, pair, ready, allRanks])
  const selected = { kind, mode, season, division, metric, minimum: String(minimum), pair, top: topN }
  const pairsLoaded = !!options.value
  useEffect(() => {
    if (!season || (kind === 'player' && !pairsLoaded)) return
    writePreference(scope, { season, division, metric, minimum: String(minimum), top: topN, pair: pair || requested.filter(Boolean).join('/') }, sessionStorage)
    writePreference(`${prefix}.mode`, mode, sessionStorage)
    if (mode === 'cwl') writePreference(`${prefix}.cwl-kind`, kind, sessionStorage)
    writePreference(`${prefix}.last-season`, season, sessionStorage)
  }, [scope, kind, mode, season, division, metric, minimum, pair, pairsLoaded, topN])

  const switchScope = (nextMode: string, nextKind: string) => setParams({
    mode: nextMode, kind: nextKind, ...(params.has('lang') ? { lang } : {}),
  })
  const update = (values: Record<string, string>) => {
    const next = { ...selected, pair: pair || requested.filter(Boolean).join('/'), ...values }
    writePreference(scope, next, sessionStorage)
    setParams({ ...next, ...(params.has('lang') ? { lang } : {}) })
  }
  const reset = () => {
    writePreference(scope, {}, sessionStorage)
    writePreference(`${prefix}.last-season`, '', sessionStorage)
    setParams({ kind, mode, season: '', ...(params.has('lang') ? { lang } : {}) })
  }
  const entityKey = kind === 'player' ? 'player' : 'clan_name'
  const tagKey = kind === 'player' ? 'tag' : 'clan_tag'
  const measure = metric === 'wins' ? 'win_rate' : metric
  const metricLabel = metrics[metric as keyof typeof metrics][lang === 'es' ? 1 : 0]
  const rows = allRanks ? result.value : result.value?.filter(row => Number(row.position) <= Number(topN))
  const top = rows?.[0]
  const display = (row: Row) => {
    const value = typeof row[measure] === 'number' ? row[measure] : null
    return metric === 'avg_stars' ? fmt(lang, value) : percent(lang, value)
  }
  const returnTo = `/rankings?${new URLSearchParams(selected)}`
  const context = `${seasonLabel(lang, season)} · ${metricLabel}${mode === 'cwl' ?
    ` · ${division ? divisionLabel(lang, names?.[division] ?? division) : t('All divisions', 'Todas las divisiones')}` : ''}${pair ? ` · TH ${attack} ↔ TH ${defense}` : ''}`
  const population = t('Rankings represent captured wars and available samples, not all players or wars. Equal scores share a position.',
    'Los rankings representan guerras capturadas y muestras disponibles, no todos los jugadores ni todas las guerras. Las puntuaciones iguales comparten posición.')
  const presets = ['5', '10', '20', '30']

  return <section className="space-y-5 identity-rankings">
    <div className="hero panel-heading"><h1>Rankings</h1><Info label={t('About ranking coverage', 'Acerca de la cobertura del ranking')}>{population}</Info></div>
    {!scopes.value ? <Status lang={lang} error={scopes.error} retry={scopes.retry} /> : <>
      <div className="section-tabs" aria-label={t('War format', 'Modalidad')}>
        <button aria-pressed={mode === 'cwl'} onClick={() => switchScope('cwl', saved('cwl-kind') || 'player')}>CWL</button>
        <button aria-pressed={mode === 'normal'} onClick={() => switchScope('normal', 'player')}>{t('Normal wars', 'Guerras normales')}</button>
      </div>
      <Filters lang={lang} onReset={reset} info={`${context}. ${population}`}
        headerActions={<Share lang={lang} compact selection={{ ...selected, pestana: mode, modalidad: mode, temporada: season.slice(0, 7),
          tipo: kind === 'clan' ? 'clanes' : 'jugadores', metrica: metric, minimo: String(minimum), ataque: attack, defensa: defense }} />}>
        <div className="ranking-filter-row ranking-filter-primary">
          {mode === 'cwl' && <Select label={t('Entity', 'Entidad')} value={kind}
            options={[[ 'player', t('Players', 'Jugadores')], ['clan', t('Clans', 'Clanes')]]} onChange={value => switchScope(mode, value)} />}
          <Select label={t('Season', 'Temporada')} value={season} options={seasons.map(value => [value, seasonLabel(lang, value)])}
            onChange={value => update({ season: value })} />
          {mode === 'cwl' && <Select label={t('Division', 'División')} value={division} options={divisions.map(value =>
            [value, value ? divisionLabel(lang, names?.[value] ?? value) : t('All', 'Todas')])} onChange={value => update({ division: value })} />}
          <Select label={t('Metric', 'Métrica')} value={metric} options={choices.map(value =>
            [value, metrics[value as keyof typeof metrics][lang === 'es' ? 1 : 0]])} onChange={value => update({ metric: value })} />
        </div>
        <div className="ranking-filter-row ranking-filter-secondary">
          {kind === 'player' && <>
            <Select label={t('Attacker Town Hall', 'Ayuntamiento atacante')} value={attack} options={attackers.map(value => [value, `TH ${value}`])}
              onChange={value => update({ pair: value })} />
            <Select label={t('Defender Town Hall', 'Ayuntamiento defensor')} value={defense} options={defenders.map(value => [value, `TH ${value}`])}
              onChange={value => update({ pair: `${attack}/${value}` })} />
          </>}
            <label>{kind === 'player' ? t('Minimum attacks', 'Mínimo de ataques') : t('Minimum wars', 'Mínimo de guerras')}
              <input key={minimum} defaultValue={minimum} type="number" min={5} max={100} step={1} list="rank-sample-presets"
                onBlur={event => {
                  const value = Number(event.currentTarget.value)
                  if (Number.isInteger(value) && value >= 5 && value <= 100) {
                    if (value !== minimum) update({ minimum: String(value) })
                  } else event.currentTarget.value = String(minimum)
                }} onKeyDown={event => { if (event.key === 'Enter') event.currentTarget.blur() }} />
              <datalist id="rank-sample-presets">{presets.map(value => <option key={value} value={value} />)}</datalist>
            </label>
        </div>
      </Filters>
      {!season ? <Empty lang={lang} message={t('No seasons with sufficient observations', 'No hay temporadas con observaciones suficientes')} />
        : options.error ? <Status lang={lang} error retry={options.retry} />
        : (kind === 'player' && !pairsLoaded) || !rows ? <Status lang={lang} error={result.error} retry={result.retry} />
        : !top ? <Empty lang={lang} message={t('No eligible candidates', 'No hay candidatos con muestra suficiente')} />
        : <>
          <Cards values={[
            [t('Participants shown', 'Participantes mostrados'), fmt(lang, rows.length)],
            [t('Ranking sample', 'Muestra del ranking'), fmt(lang, rows.reduce((total, row) => total + Number(row.sample), 0))],
          ]} />
          <DataTable lang={lang} title={t('Ranking results', 'Resultados del ranking')}
            info={<>{context}. {population} {metric === 'wins' && t('Win rate uses known outcomes and never counts draws as wins.',
              'La tasa de victorias usa resultados conocidos y nunca cuenta empates como victorias.')}{' '}
              {t('“All available” uses the full cohort when published; some materialized cohorts publish at most the first 100.',
                '«Todos los disponibles» usa la cohorte completa cuando está publicada; algunas cohortes precalculadas solo publican los 100 primeros.')}</>}
            controls={<Select label={t('Result limit', 'Límite de resultados')} value={topN}
              options={[...['10', '25', '50', '100'].map((value): [string, string] => [value, t(`Top ${value}`, `Primeros ${value}`)]),
                ['all', t('All available', 'Todos los disponibles')]]} onChange={value => update({ top: value })} />}
            searchText={kind === 'player' ? t('Search player', 'Buscar jugador') : t('Search clan', 'Buscar clan')} rows={rows} columns={[
            { key: 'position', title: t('Position', 'Posición') },
            { key: entityKey, title: kind === 'player' ? t('Player', 'Jugador') : 'Clan', render: row =>
              <span className="entity-cell">
                {kind === 'clan' && <img src={badgeUrl(row.badge_url) ?? neutralShield} width="24" height="24" alt="" />}
                <EntityName kind={kind} tag={row[tagKey]} search="?origen=rankings" state={{ returnTo, returnEntry: state?.restoreEntry ?? key }}>
                  {row[entityKey]}</EntityName></span> },
            { key: tagKey, title: 'Tag', hidden: true },
            { key: 'sample', title: kind === 'player' ? t('Attacks', 'Ataques') : t('Wars', 'Guerras') },
            { key: measure, title: metricLabel, render: display },
          ]} />
        </>}
    </>}
  </section>
}
