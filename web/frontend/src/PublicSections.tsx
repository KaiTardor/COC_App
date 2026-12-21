import { useEffect } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import neutralShield from '../../../app/static/neutral-shield.svg'
import { group, ratio, selectRows, sum } from './analytics'
import type { Row } from './data'
import { Distribution, Matrix, Plot } from './plots'
import { LeagueAnalysis } from './LeagueAnalysis'
import type { LeagueAnalytics } from './LeagueAnalysis'
import { rateColumn } from './WarResults'
import { allowed, attackUseColumn, badgeUrl, Cards, column, copy, DataTable, divisionLabel, Empty, EntityName, Filters, fmt, Info, preferredSeason, seasonLabel, Select, Share, Status,
  useResource, useSelection } from './ui'
import type { ViewProps } from './ui'

type CoverageData = { wars: Row[]; attacks: Row[]; distribution: Row[]; matchups: Row[]; normal_coverage: Row[] }
type League = { summary: { wars: number; participations: number; clans: number }; coverage: Row[];
  divisions: { division_id: string; division_name: string }[]; rounds: Record<string, Row[]> }
type ObservedGroup = { group_key: string; month: string; wars: number; clans: number;
  division_name: string | null; rounds: number[] | null; participants: Row[] }

export function Coverage({ snapshot, lang }: ViewProps) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const filters = useSelection('clanreport.coverage')
  const source = useResource(async signal => {
    const [coverage, global] = await Promise.all([snapshot.coverage<CoverageData>(signal), snapshot.global(signal)])
    return { coverage, global }
  }, [snapshot])
  if (!source.value) return <Status lang={lang} error={source.error} retry={source.retry} />
  const { coverage, global } = source.value
  const months = [...new Set([...coverage.wars, ...coverage.attacks].map(row => row.month).filter(Boolean).map(String))].sort().reverse()
  const month = allowed(filters.get('temporada'), ['', ...months])
  const mode = allowed(filters.get('modalidad'), ['', 'cwl', 'normal'])
  const wars = selectRows(coverage.wars, month, mode)
  // These two Gold aggregates are integral decimals, emitted as strings by
  // the snapshot serializer. IDs are not converted.
  const attacks: Row[] = selectRows(coverage.attacks, month, mode).map(row => ({ ...row,
    attack_stars: row.attack_stars == null ? null : Number(row.attack_stars),
    triples: row.triples == null ? null : Number(row.triples),
  }))
  const scored = sum(attacks, 'scored')
  const allAttacks: Row[] = coverage.attacks.map(row => ({ ...row,
    attack_stars: row.attack_stars == null ? null : Number(row.attack_stars),
    triples: row.triples == null ? null : Number(row.triples),
  }))
  const normal = coverage.normal_coverage.filter(row => !month || row.season === month)
  const matchup = group(selectRows(coverage.matchups, month, mode), ['attacker_th', 'defender_th'], rows => ({
    attacks: sum(rows, 'attacks'),
  }))
  const attackerTH = allowed(filters.get('ataque'), ['', ...[...new Set(coverage.matchups.map(row => row.attacker_th))].map(String)])
  const defenderTH = allowed(filters.get('defensa'), ['', ...[...new Set(coverage.matchups.map(row => row.defender_th))].map(String)])
  const selectedMatchups = attackerTH && defenderTH ? selectRows(coverage.matchups, month, mode)
    .filter(row => String(row.attacker_th) === attackerTH && String(row.defender_th) === defenderTH) : []
  function selectMonthFormat(selection: { category?: string; seriesKey?: string }) {
    const category = (selection.category ?? '').slice(0, 7)
    const format = selection.seriesKey === 'cwl' || selection.seriesKey === 'normal' ? selection.seriesKey : ''
    if (category === month && (!format || mode === format)) {
      filters.update({ temporada: '', ...(format ? { modalidad: '' } : {}) })
    } else filters.update({ temporada: category, ...(format ? { modalidad: format } : {}) })
  }
  return <>
    <div className="hero panel panel-heading"><h1>{t('Data coverage', 'Cobertura de datos')}</h1>
      <Info label={t('About coverage', 'Acerca de la cobertura')}>{t('These are recovered observations, not the entire game. Differences by format reflect collection, not how common each format is.',
        'Son observaciones recuperadas, no todo el juego. Las diferencias entre modalidades reflejan la recopilación, no su frecuencia real.')}</Info></div>
    <Cards values={[[t('Clans', 'Clanes'), fmt(lang, global.clans)], [t('Players', 'Jugadores'), fmt(lang, global.players)],
      [t('Catalog wars', 'Guerras del catálogo'), fmt(lang, global.total_wars)], [t('Catalog attacks', 'Ataques del catálogo'), fmt(lang, global.attacks)]]} />
    <p>{months.length} {t('months observed', 'meses observados')}</p>
    <Filters lang={lang} onReset={() => filters.reset()} info={`${seasonLabel(lang, month)} · ${mode === 'cwl' ? 'CWL'
      : mode === 'normal' ? t('Normal wars', 'Guerras normales') : t('All formats', 'Todas las modalidades')}`}
      chips={attackerTH && defenderTH && <button type="button" className="active-selection mt-2"
        aria-label={`${t('Clear selection', 'Quitar selección')}: TH ${attackerTH} → TH ${defenderTH}`}
        onClick={() => filters.update({ ataque: '', defensa: '' })}>TH {attackerTH} → TH {defenderTH} <span aria-hidden="true">×</span></button>}>
      <Select label={t('Season', 'Temporada')} value={month} options={['', ...months].map(value => [value, seasonLabel(lang, value)])}
        onChange={value => filters.update({ temporada: value })} />
      <Select label={t('War format', 'Modalidad')} value={mode} options={[['', t('All', 'Todas')], ['cwl', 'CWL'], ['normal', t('Normal wars', 'Guerras normales')]]}
        onChange={value => filters.update({ modalidad: value })} />
      <Share lang={lang} compact selection={{ temporada: month, modalidad: mode, ataque: attackerTH, defensa: defenderTH }} />
    </Filters>
    <Cards values={[[t('Observed wars', 'Guerras observadas'), fmt(lang, month ? sum(wars, 'wars') ?? 0
      : mode === 'cwl' ? global.cwl_wars : mode === 'normal' ? global.normal_wars : global.total_wars)],
      [t('Attacks with detail', 'Ataques con detalle'), fmt(lang, sum(attacks, 'attacks') ?? 0)]]} />
    <div className="grid gap-4 md:grid-cols-2">
      <Plot lang={lang} title={t('Recorded wars', 'Guerras registradas')} rows={coverage.wars} x="month" y="wars" split="war_type" kind="bar"
        selected={{ category: month || undefined, seriesKey: mode || undefined }} onSelect={selectMonthFormat} />
      <Plot lang={lang} title={t('Recorded attacks', 'Ataques registrados')} rows={allAttacks} x="month" y="attacks" split="war_type" kind="bar"
        selected={{ category: month || undefined, seriesKey: mode || undefined }} onSelect={selectMonthFormat} />
    </div>
    {mode !== 'cwl' && (!normal.length ? <Empty lang={lang} message={t('No normal wars observed for this selection.',
      'No hay guerras normales observadas para la selección.')} /> : <>
      <DataTable lang={lang} title={t('Normal war capture coverage', 'Cobertura de captura de guerras normales')}
        info={t('This shows how much detail was captured for normal wars in each season: total wars observed, wars with attack details, wars with participant data, and wars with only clan-level results. Partial captures are possible.',
          'Muestra cuánta información se capturó de las guerras normales por temporada: guerras observadas, guerras con detalle de ataques, con participantes y guerras que solo tienen resultado a nivel de clan. Puede haber capturas parciales.')}
        rows={normal} columns={[c('season', 'Season', 'Temporada'), c('wars', 'Wars', 'Guerras'),
          c('with_attacks', 'With attacks', 'Con ataques'), c('with_players', 'With participants', 'Con participantes'),
          { ...c('collective_only', 'Collective only', 'Solo resultados de clan'), hidden: true }]} />
    </>)}
    {mode !== 'normal' && <Link to="/cwl">{t('Explore CWL seasons and divisions', 'Explorar temporadas y divisiones de CWL')}</Link>}
    <details className="panel space-y-3"><summary>{t('Performance sample detail', 'Detalle de rendimiento de la muestra')}</summary>
      <Cards values={[[t('Average stars', 'Estrellas por ataque'), fmt(lang, ratio(sum(attacks, 'attack_stars'), scored))],
        [t('Triples (%)', 'Triples (%)'), fmt(lang, ratio(sum(attacks, 'triples'), scored, 100))],
        [t('Average destruction (%)', 'Destrucción media (%)'), fmt(lang, ratio(sum(attacks, 'destruction'), sum(attacks, 'measured')))]]} />
      <Distribution lang={lang} rows={selectRows(coverage.distribution, month, mode)} />
      <Plot lang={lang} title={t('Stars by season', 'Estrellas medias por temporada')}
        rows={allAttacks.map(row => ({ ...row, average: ratio(typeof row.attack_stars === 'number' ? row.attack_stars : null, Number(row.scored)) }))}
        x="month" y="average" split="war_type" selected={{ category: month || undefined, seriesKey: mode || undefined }} onSelect={selectMonthFormat} />
      <Matrix lang={lang} rows={matchup} metric="attacks" sample="attacks"
        selected={attackerTH && defenderTH ? { attacker: attackerTH, defender: defenderTH } : undefined}
        onSelect={(attacker, defender) => {
          if (attackerTH === attacker && defenderTH === defender) filters.update({ ataque: '', defensa: '' })
          else filters.update({ ataque: attacker, defensa: defender })
        }} />
      {!!selectedMatchups.length && <DataTable lang={lang} title={t('Selected matchup', 'Cruce seleccionado')}
        rows={selectedMatchups} columns={[c('month', 'Season', 'Temporada'), c('war_type', 'War format', 'Modalidad'),
          c('attacker_th', 'Attacker TH', 'TH atacante'), c('defender_th', 'Defender TH', 'TH defensor'),
          c('attacks', 'Attacks', 'Ataques'), c('scored', 'Scored', 'Puntuados'), c('triples', 'Triples (%)', 'Triples (%)')]} />}
    </details>
  </>
}

export function Leagues({ snapshot, lang }: ViewProps) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const filters = useSelection('clanreport.leagues')
  const months = useResource(signal => snapshot.view<string[]>('league-months', null, signal), [snapshot])
  const month = allowed(filters.get('temporada')?.slice(0, 7) ?? null, months.value ?? [], preferredSeason(months.value ?? []))
  const data = useResource(signal => month ? snapshot.view<League>('leagues', month, signal) : Promise.resolve(undefined), [snapshot, month])
  const divisions = (data.value?.divisions ?? []).map(row => ({ ...row, division_id: String(row.division_id) }))
  const byDivision = filters.get('pestana') === 'divisiones'
  const analytics = useResource(signal => byDivision ? snapshot.view<LeagueAnalytics>('league-analytics', null, signal)
    : Promise.resolve(undefined), [snapshot, byDivision])
  const division = allowed(filters.get('division'), ['', ...divisions.map(row => row.division_id)])
  const roundFilter = /^\d+$/u.test(filters.get('ronda') ?? '') ? filters.get('ronda')! : ''
  const rounds = data.value?.rounds[division] ?? []
  const selectedDivision = divisions.find(row => row.division_id === division)
  return <>
    <div className="hero panel panel-heading identity-cwl"><h1>{t('CWL Leagues', 'Ligas CWL')}</h1>
      <Info label={t('Partial league coverage', 'Cobertura parcial de ligas')}>{t('This sample contains observed clans, wars and participants. It does not represent the whole league.',
        'La muestra contiene clanes, guerras y participantes observados. No representa a toda la liga.')}</Info></div>
    {!months.identity || months.error ? <Status lang={lang} error={months.error} retry={months.retry} /> :
      !month ? <Empty lang={lang} /> : <>
        <nav className="section-tabs" aria-label={t('CWL sections', 'Secciones de CWL')}>
          <button aria-pressed={!byDivision} onClick={() => filters.update({ pestana: 'resumen' })}>{t('Overview', 'Resumen')}</button>
          <button aria-pressed={byDivision} onClick={() => filters.update({ pestana: 'divisiones' })}>{t('Divisions', 'Divisiones')}</button>
        </nav>
        <Filters lang={lang} onReset={() => filters.reset({ pestana: byDivision ? 'divisiones' : 'resumen' })}
          info={`${seasonLabel(lang, month)} · ${selectedDivision ? divisionLabel(lang, selectedDivision.division_name) : t('All divisions', 'Todas las divisiones')}`}
          chips={byDivision && roundFilter && <button type="button" className="active-selection mt-2"
            aria-label={`${t('Clear selection', 'Quitar selección')}: ${t('Round', 'Ronda')} ${roundFilter}`}
            onClick={() => filters.update({ ronda: '' })}>{t('Round', 'Ronda')} {roundFilter} <span aria-hidden="true">×</span></button>}>
          <Select label={t('Season', 'Temporada')} value={month} options={(months.value ?? []).map(v => [v, seasonLabel(lang, v)])}
            onChange={value => filters.update({ temporada: value, ronda: '' })} />
          {byDivision && <Select label={t('Division', 'División')} value={division} onChange={value => filters.update({ division: value })}
            options={[['', t('All', 'Todas')], ...divisions.map(row => [row.division_id, divisionLabel(lang, row.division_name)] as [string, string])]} />}
          <Share lang={lang} compact selection={{ temporada: month, division, ronda: roundFilter, pestana: byDivision ? 'divisiones' : 'resumen',
            metrica: filters.get('metrica') ?? '', ataque: filters.get('ataque') ?? '', defensa: filters.get('defensa') ?? '',
            comparar_div: filters.get('comparar_div') ?? '' }} />
        </Filters>
        {!data.value ? <Status lang={lang} error={data.error} retry={data.retry} /> : !byDivision ? <>
          <Cards values={[[t('Observed groups', 'Grupos observados'), fmt(lang, sum(data.value.coverage, 'groups'))],
            [t('Recorded clans', 'Clanes registrados'), fmt(lang, data.value.summary.clans)],
            [t('Unique wars', 'Guerras únicas'), fmt(lang, data.value.summary.wars)],
            [t('Observed sides', 'Bandos observados'), fmt(lang, data.value.summary.participations)]]} />
          <Plot lang={lang} title={t('Wars by division', 'Guerras por división')} rows={data.value.coverage}
             x="division_name" y="wars" kind="bar"
             selected={selectedDivision ? { category: divisionLabel(lang, selectedDivision.division_name) } : undefined}
             onSelect={selection => {
               const match = divisions.find(row => divisionLabel(lang, row.division_name) === selection.category)
               if (match) filters.update({ division: division === match.division_id ? '' : match.division_id })
             }} />
          <DataTable lang={lang} title={t('Division coverage', 'Cobertura por división')}
            rows={selectedDivision ? data.value.coverage.filter(row => row.division_name === selectedDivision.division_name) : data.value.coverage}
            columns={[c('division_name', 'Division', 'División'), c('wars', 'Wars', 'Guerras'), c('groups', 'Groups', 'Grupos')]} />
           <button className="subtle" onClick={() => filters.update({ pestana: 'divisiones', temporada: month })}>
             {t('See division details', 'Ver detalle por división')}</button>
        </> : <>
          <div className="grid gap-4 md:grid-cols-2">
            <Plot lang={lang} title={t('Stars per attack by round', 'Estrellas por ataque y ronda')} rows={rounds}
              x="round_number" y="avg_stars" selected={roundFilter ? { category: roundFilter } : undefined}
              detail={row => `${t('Attacks analyzed', 'Ataques analizados')}: ${fmt(lang, typeof row.sample === 'number' ? row.sample : null)}`}
              onSelect={selection => { if (selection.category) filters.update({ ronda: roundFilter === selection.category ? '' : selection.category }) }} />
            <Plot lang={lang} title={t('Available and used attacks', 'Ataques disponibles y usados')}
              rows={rounds.flatMap(row => [{ ...row, attacks: row.used, measure: t('Used', 'Usados') },
                { ...row, attacks: row.available, measure: t('Available', 'Disponibles') }])}
              x="round_number" y="attacks" split="measure" kind="bar" selected={roundFilter ? { category: roundFilter } : undefined}
              onSelect={selection => { if (selection.category) filters.update({ ronda: roundFilter === selection.category ? '' : selection.category }) }} />
          </div>
          <DataTable lang={lang} title={t('CWL round performance', 'Rendimiento por ronda de CWL')}
            rows={roundFilter ? rounds.filter(row => String(row.round_number) === roundFilter) : rounds} compact fixed
            info={t('Stars and triples use scored attacks. Use divides used by available attacks. The CSV retains the scored denominator.',
              'Estrellas y triples usan ataques puntuados. El uso divide ataques usados entre disponibles. El CSV conserva el denominador puntuado.')}
            columns={[c('round_number', 'Round', 'Ronda'), c('avg_stars', 'Stars per attack', 'Estrellas por ataque'),
              rateColumn(lang, 'triples', 'Triple %', '% triples', 'sample'), { ...c('sample', 'Scored attacks', 'Ataques puntuados'), hidden: true },
              attackUseColumn(lang), rateColumn(lang, 'usage', 'Use %', '% uso', 'available')]} />
          {analytics.value ? <LeagueAnalysis lang={lang} month={month} division={division} data={analytics.value} filters={filters} />
            : !analytics.identity || analytics.error ? <Status lang={lang} error={analytics.error} retry={analytics.retry} />
              : <Empty lang={lang} message={t('Division analytics are unavailable in this snapshot.', 'Este snapshot no incluye el análisis por división.')} />}
        </>}
      </>}
  </>
}

export function LeagueGroup({ snapshot, lang }: ViewProps) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const id = useParams().group ?? ''
  const navigate = useNavigate()
  const filters = useSelection('clanreport.group')
  const month = filters.params.get('temporada')
  const valid = /^\d{1,20}$/u.test(id) && /^\d{4}-\d{2}$/u.test(month ?? '')
  const scope = valid ? `${month}-01/${id}` : ''
  const resource = useResource(signal => scope ? snapshot.view<ObservedGroup>('groups', scope, signal) : Promise.resolve(undefined),
    [snapshot, scope])
  const from = filters.params.get('clan')
  const originatingMonth = filters.params.get('perfil_temporada') ?? month ?? 'historico'
  const groups = useResource(signal => from
    ? snapshot.view<{ month: string; group_key: string; division_name: string | null; names?: string[] }[]>('clan-groups', from, signal)
    : Promise.resolve([]), [snapshot, from])
  const choices = (groups.value ?? []).filter(group => originatingMonth === 'historico' || group.month.slice(0, 7) === originatingMonth)
    .sort((a, b) => b.month.localeCompare(a.month))
  const row = resource.value
  return <>
    {from && <Link className="mr-3" to={`/clan/${encodeURIComponent(from)}?pestana=cwl&temporada=${encodeURIComponent(originatingMonth)}`}>
      {t('Back to clan profile', 'Volver al perfil del clan')}</Link>}
    <Link to={month ? `/cwl?temporada=${encodeURIComponent(month)}` : '/cwl'}>{t('Back to CWL Leagues', 'Volver a Ligas CWL')}</Link>
    <h1 className="hero panel identity-cwl">{t('Observed CWL group', 'Grupo CWL observado')}</h1>
    {!resource.identity || resource.error ? <Status lang={lang} error={resource.error} retry={resource.retry} />
      : !row ? <Empty lang={lang} /> : <>
        {choices.length > 1 && <Select label={t('Observed group', 'Grupo observado')} value={row.group_key}
          options={choices.map(group => [group.group_key, `${group.month.slice(0, 7)} · ${divisionLabel(lang, group.division_name ?? '')} · ${(group.names ?? []).slice(0, 2).join(' / ')}`])}
          onChange={value => {
            const group = choices.find(item => item.group_key === value)!
            const next = new URLSearchParams(filters.params)
            next.set('temporada', group.month.slice(0, 7))
            navigate(`/cwl/grupo/${value}?${next}`)
          }} />}
        <p>{row.month.slice(0, 7)} · {row.division_name ? divisionLabel(lang, row.division_name) : t('No recorded division', 'Sin división registrada')} · {row.group_key}</p>
        <Cards values={[[t('Clans observed', 'Clanes observados'), row.clans], [t('Wars recovered', 'Guerras recuperadas'), row.wars],
          [t('Observed rounds', 'Rondas observadas'), row.rounds?.join(', ') || '—']]} />
        <p className="muted">{t('Official group standings are not available in this history.',
          'La clasificación oficial del grupo no está disponible en el histórico.')}</p>
        <DataTable lang={lang} title={t('Observed group participants', 'Participantes observados del grupo')} rows={row.participants}
          columns={[{ key: 'clan_name', title: 'Clan', render: item =>
            <span className="entity-cell"><img src={badgeUrl(item.badge_url) ?? neutralShield} width="24" height="24" alt="" />
              <EntityName kind="clan" tag={item.clan_tag}>{item.clan_name}</EntityName>
            </span> }, { key: 'clan_tag', title: 'Tag', hidden: true }, c('wars', 'Wars', 'Guerras')]} />
        <Share lang={lang} />
      </>}
  </>
}

export function About({ lang }: ViewProps) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const { hash } = useLocation()
  useEffect(() => {
    if (['#metodologia', '#limitaciones', '#aviso-legal'].includes(hash)) {
      document.getElementById(hash.slice(1))?.scrollIntoView()
    }
  }, [hash])
  return <>
    <h1 className="hero panel">{t('About ClanReport', 'Sobre ClanReport')}</h1>
    <section className="panel space-y-3">
      <h2>{t('Purpose', 'Qué es y para qué sirve')}</h2>
      <p>{t('ClanReport is an independent data engineering and learning project for exploring historical clan and player performance, their wars, attacks and matchup difficulty, from collection to publication.',
        'ClanReport es un proyecto independiente y formativo de ingeniería y análisis de datos para explorar el rendimiento histórico de clanes y jugadores, sus guerras, ataques y dificultad de enfrentamientos, desde la adquisición hasta la publicación.')}</p>
      <h2 id="metodologia">{t('Sources and methodology', 'Origen y metodología')}</h2>
      <p>{t('The data comes from observations recovered and validated from the official Clash of Clans API.',
        'Los datos proceden de observaciones recuperadas y validadas de la API oficial de Clash of Clans.')}</p>
      <ol className="list-decimal space-y-2 pl-6">
        <li>{t('Discovery starts with a limited sample (24 initial clans per CWL division under the documented configuration); discovering groups can add other participating clans.',
          'El descubrimiento parte de una selección limitada (24 clanes iniciales por división CWL según la configuración comunicada); al descubrir grupos se pueden incorporar otros clanes.')}</li>
        <li>{t('Accessible war history is collected, including collective results when individual details are missing.',
          'Se recupera el histórico de guerras accesibles, incluidos resultados colectivos cuando falta información individual.')}</li>
        <li>{t('Observations are transformed, deduplicated and validated before publishing.',
          'Las observaciones se transforman, se deduplican y se verifica su integridad antes de publicar.')}</li>
        <li>{t('ClanReport reads a validated snapshot. Its publication date may be later than the individual captures.',
          'ClanReport lee una publicación validada. Su fecha puede ser posterior a las capturas individuales.')}</li>
      </ol>
      <details><summary>{t('Architecture and repositories', 'Arquitectura y repositorios')}</summary>
        <p>Python + GitHub Actions → Databricks + Delta Lake → dbt → Parquet + DuckDB → React + Cloudflare Static Assets</p>
        <ul>{['COC_ingesta', 'COC_Medallion', 'COC_App'].map(name =>
          <li key={name}><a href={`https://github.com/KaiTardor/${name}`}>{name}</a></li>)}</ul>
      </details>
      <h2 id="limitaciones">{t('Limitations', 'Limitaciones')}</h2>
      <ul className="list-disc space-y-2 pl-6">
        <li>{t('The history and its initial sample do not represent every clan or player.',
          'El histórico y la selección inicial no representan a todos los clanes ni jugadores.')}</li>
        <li>{t('Some wars are private or have only collective results. Normal wars contain less individual attack detail than CWL.',
          'Algunas guerras son privadas o solo tienen resultados colectivos. Las guerras normales tienen mucho menos detalle individual que CWL.')}</li>
        <li>{t('Earlier seasons can be incomplete. Rankings reflect captured participants and are unofficial.',
          'Las temporadas anteriores pueden estar incompletas. Los rankings corresponden a participantes del histórico y no son oficiales.')}</li>
        <li>{t('Profiles and levels are historical observations, updated periodically, not real-time game data.',
          'Los perfiles y niveles son observaciones históricas que se actualizan periódicamente, no datos del juego en tiempo real.')}</li>
        <li>{t('Metrics depend on coverage and sample size. Missing data is not zero.',
          'Las métricas dependen de la cobertura y la muestra. Sin dato no equivale a cero.')}</li>
      </ul>
      <h2 id="aviso-legal">{t('Legal notice', 'Aviso legal')}</h2>
      <p>{t('ClanReport is an independent, unofficial learning and analytics project. It is not affiliated with, endorsed by, sponsored by or approved by Supercell. Data represents only observations collected from the Clash of Clans API.',
        'ClanReport es un proyecto independiente y no oficial, creado con fines formativos y analíticos. No está afiliado, respaldado, patrocinado ni aprobado por Supercell. Los datos representan solo observaciones recopiladas de la API de Clash of Clans.')}{' '}
        <a href={lang === 'es' ? 'https://supercell.com/en/fan-content-policy/es/' : 'https://supercell.com/en/fan-content-policy/'}>
          {t('Supercell Fan Content Policy', 'Política de contenido de fans de Supercell')}</a>.</p>
    </section>
  </>
}
