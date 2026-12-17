import { useEffect } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import neutralShield from '../../../app/static/neutral-shield.svg'
import type { RankFilter, Row, Scopes } from './data'
import { allowed, badgeUrl, Cards, copy, DataTable, divisionLabel, Empty, entityUrl, fmt, percent, preferredSeason,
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
  const result = useResource(signal => ready ? snapshot.ranking({ ...filter, pair }, signal) : Promise.resolve([]),
    [snapshot, kind, season, mode, division, metric, minimum, pair, ready])
  const selected = { kind, mode, season, division, metric, minimum: String(minimum), pair }
  const pairsLoaded = !!options.value
  useEffect(() => {
    if (!season || (kind === 'player' && !pairsLoaded)) return
    writePreference(scope, { season, division, metric, minimum: String(minimum), pair: pair || requested.filter(Boolean).join('/') }, sessionStorage)
    writePreference(`${prefix}.mode`, mode, sessionStorage)
    if (mode === 'cwl') writePreference(`${prefix}.cwl-kind`, kind, sessionStorage)
    writePreference(`${prefix}.last-season`, season, sessionStorage)
  }, [scope, kind, mode, season, division, metric, minimum, pair, pairsLoaded])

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
  const rows = result.value
  const top = rows?.[0]
  const display = (row: Row) => {
    const value = typeof row[measure] === 'number' ? row[measure] : null
    return metric === 'avg_stars' ? fmt(lang, value) : percent(lang, value)
  }
  const returnTo = `/rankings?${new URLSearchParams(selected)}`

  return <section className="space-y-5 identity-rankings">
    <h1 className="hero">Rankings</h1>
    {!scopes.value ? <Status lang={lang} error={scopes.error} retry={scopes.retry} /> : <>
      <div className="section-tabs" aria-label={t('War format', 'Modalidad')}>
        <button aria-pressed={mode === 'cwl'} onClick={() => switchScope('cwl', saved('cwl-kind') || 'player')}>CWL</button>
        <button aria-pressed={mode === 'normal'} onClick={() => switchScope('normal', 'player')}>{t('Normal wars', 'Guerras normales')}</button>
      </div>
      <section className="panel space-y-3" aria-label={t('Ranking filters', 'Filtros de ranking')}>
        <div className="grid grid-cols-2 items-end gap-3 md:grid-cols-4">
          {mode === 'cwl' && <Select label={t('Entity', 'Entidad')} value={kind}
            options={[[ 'player', t('Players', 'Jugadores')], ['clan', t('Clans', 'Clanes')]]} onChange={value => switchScope(mode, value)} />}
          <Select label={t('Season', 'Temporada')} value={season} options={seasons.map(value => [value, seasonLabel(lang, value)])}
            onChange={value => update({ season: value })} />
          {mode === 'cwl' && <Select label={t('Division', 'División')} value={division} options={divisions.map(value =>
            [value, value ? divisionLabel(lang, names?.[value] ?? value) : t('All', 'Todas')])} onChange={value => update({ division: value })} />}
          <Select label={t('Metric', 'Métrica')} value={metric} options={choices.map(value =>
            [value, metrics[value as keyof typeof metrics][lang === 'es' ? 1 : 0]])} onChange={value => update({ metric: value })} />
          {kind === 'player' && <>
            <Select label={t('Attacker Town Hall', 'Ayuntamiento atacante')} value={attack} options={attackers.map(value => [value, `TH ${value}`])}
              onChange={value => update({ pair: value })} />
            <Select label={t('Defender Town Hall', 'Ayuntamiento defensor')} value={defense} options={defenders.map(value => [value, `TH ${value}`])}
              onChange={value => update({ pair: `${attack}/${value}` })} />
          </>}
        </div>
        <details open>
          <summary>{t('Advanced filters', 'Filtros avanzados')}</summary>
          <div className="mt-2 flex flex-wrap items-end gap-3">
            <Select label={kind === 'player' ? t('Minimum attacks', 'Mínimo de ataques') : t('Minimum wars', 'Mínimo de guerras')}
              value={String(minimum)} options={Array.from({ length: 96 }, (_, i) => [String(i + 5), String(i + 5)])}
              onChange={value => update({ minimum: value })} />
            <button className="subtle" onClick={reset}>{t('Reset filters', 'Restablecer filtros')}</button>
            <Share lang={lang} selection={{ ...selected, pestana: mode, modalidad: mode, temporada: season.slice(0, 7),
              tipo: kind === 'clan' ? 'clanes' : 'jugadores', metrica: metric, minimo: String(minimum), ataque: attack, defensa: defense }} />
          </div>
        </details>
      </section>
      {season && <p className="muted">{seasonLabel(lang, season)} · {metricLabel}
        {mode === 'cwl' && ` · ${division ? divisionLabel(lang, names?.[division] ?? division) : t('All divisions', 'Todas las divisiones')}`}
        {pair && ` · TH ${attack} ↔ TH ${defense}`}</p>}
      <p className="muted">{t('Ties share a position; sample size does not break ties.',
        'Los empates comparten posición; la muestra no rompe el empate.')}
        {metric === 'wins' && ` ${t('Win rate counts only wins, out of wars with known results.',
          'La tasa de victorias cuenta solo las victorias entre las guerras con resultado conocido.')}`}
        {mode === 'normal' && ` ${t('Normal wars have much lower individual coverage than CWL.',
          'Las guerras normales tienen una cobertura individual mucho menor que CWL.')}`}</p>
      {!season ? <Empty lang={lang} message={t('No seasons with sufficient observations', 'No hay temporadas con observaciones suficientes')} />
        : options.error ? <Status lang={lang} error retry={options.retry} />
        : (kind === 'player' && !pairsLoaded) || !rows ? <Status lang={lang} error={result.error} retry={result.retry} />
        : !top ? <Empty lang={lang} message={t('No eligible candidates', 'No hay candidatos con muestra suficiente')} />
        : <>
          <Cards values={[
            [t('Participants shown', 'Participantes mostrados'), fmt(lang, rows.length)],
            [t('Ranking sample', 'Muestra del ranking'), fmt(lang, rows.reduce((total, row) => total + Number(row.sample), 0))],
          ]} />
          <p className="muted">{t('Best result', 'Mejor resultado')}: {display(top)} · {metricLabel}
            {metric === 'triples' && <> · {top.player}: {fmt(lang, Number(top.triple_count))}/{fmt(lang, Number(top.sample))} {t('triple attacks', 'ataques triples')}</>}</p>
          <DataTable lang={lang} title={t('Top 100', 'Primeros 100')} searchText={kind === 'player' ? t('Search player', 'Buscar jugador') : t('Search clan', 'Buscar clan')} rows={rows} pageSize={100} columns={[
            { key: 'position', title: t('Position', 'Posición') },
            { key: entityKey, title: kind === 'player' ? t('Player', 'Jugador') : 'Clan', render: row =>
              <Link className="entity-cell" to={`${entityUrl(kind, String(row[tagKey]))}?origen=rankings`} state={{ returnTo }}>
                {kind === 'clan' && <img src={badgeUrl(row.badge_url) ?? neutralShield} width="24" height="24" alt="" />}
                {row[entityKey] ?? row[tagKey]}</Link> },
            { key: tagKey, title: 'Tag' },
            { key: 'sample', title: kind === 'player' ? t('Attacks', 'Ataques') : t('Wars', 'Guerras') },
            { key: measure, title: metricLabel, render: display },
          ]} />
        </>}
    </>}
  </section>
}
