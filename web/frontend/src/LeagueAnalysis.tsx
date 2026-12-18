import { group, number, ratio, sum } from './analytics'
import type { Row } from './data'
import { Plot } from './plots'
import { allowed, column, copy, DataTable, divisionLabel, Filters, fmt, Info, percent, Select } from './ui'
import type { Lang, useSelection } from './ui'
import { calendarRows, rateColumn } from './WarResults'

export type LeagueAnalytics = {
  lineups: [string, string, string, number | null, number, number | null, number | null, number?][]
  attacks: [string, string, string, number | null, number | null, number, number | null, number | null, number, number | null][]
}

export function LeagueAnalysis({ lang, data, month, division, filters }: {
  lang: Lang; data: LeagueAnalytics; month: string; division: string; filters: ReturnType<typeof useSelection>
}) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  const options = [
    ['stars', t('Stars per attack', 'Estrellas por ataque')],
    ['triples', t('Triple rate', 'Tasa de triples')],
    ['destruction', t('Destruction', 'Destrucción')],
    ['usage', t('Attack use', 'Uso de ataques')],
  ] as const
  const metric = allowed(filters.get('metrica'), options.map(option => option[0]))
  const metricLabel = options.find(option => option[0] === metric)![1]
  const lineups = data.lineups.map(([month, division, division_name, th, participations, used, available, paired]) =>
    ({ month, division, division_name, th, participations, used, available, paired: paired ?? null }))
  const attacks = data.attacks.map(([month, division, division_name, attackerTH, defenderTH, scored, triples, stars, measured, destruction]) =>
    ({ month, division, division_name, attackerTH, defenderTH, scored, triples, stars, measured, destruction }))
  const active = attacks.filter(row => row.month === month && row.attackerTH !== null && row.defenderTH !== null)
    .map(row => ({ ...row, pair: `${row.attackerTH} → ${row.defenderTH}` }))
  const matchups = group(active, ['pair', 'attackerTH', 'defenderTH'], rows => ({ size: sum(rows, 'scored') }))
    .sort((a, b) => Number(b.size) - Number(a.size))
  const thOptions = (values: (number | null | undefined)[]) => [...new Set(values.flatMap(value =>
    typeof value === 'number' ? [value] : []))].sort((a, b) => b - a).map(String)
  const knownMatchups = attacks.filter(row => row.attackerTH !== null && row.defenderTH !== null)
  const attackers = thOptions(knownMatchups.map(row => row.attackerTH))
  const preferred = matchups[0]
  const attacker = allowed(filters.get('ataque'), attackers, preferred ? String(preferred.attackerTH) : attackers[0])
  const sameAttacker = matchups.filter(row => String(row.attackerTH) === attacker)
  const defenders = thOptions(knownMatchups.filter(row => String(row.attackerTH) === attacker).map(row => row.defenderTH))
  const defender = allowed(filters.get('defensa'), defenders, sameAttacker[0] ? String(sameAttacker[0].defenderTH) : defenders[0])
  const selectedPair = `${attacker} → ${defender}`
  const names = new Map([...lineups, ...attacks].map(row => [row.division, row.division_name]))
  const divisions = [...names.keys()].sort((a, b) => Number(b) - Number(a) || a.localeCompare(b))
  const label = (id: string) => divisionLabel(lang, names.get(id) ?? id)
  const metrics = (rows: Row[]) => {
    const scored = sum(rows, 'scored'), measured = sum(rows, 'measured'), available = sum(rows, 'available')
    return { stars: ratio(sum(rows, 'stars'), scored), triples: ratio(sum(rows, 'triples'), scored, 100),
      destruction: ratio(sum(rows, 'destruction'), measured), usage: ratio(sum(rows, 'used'), available, 100),
      scored, measured, available, used: sum(rows, 'used'), paired: sum(rows, 'paired'),
    }
  }
  const matched = attacks.filter(row => String(row.attackerTH) === attacker && String(row.defenderTH) === defender)
  const filtered = metric === 'usage' ? lineups : matched
  const comparison = group(filtered.filter(row => row.month === month), ['division', 'division_name'], metrics)
  const utilization = group(lineups.filter(row => row.month === month), ['division', 'division_name'], metrics)
  const months = [...new Set([...lineups, ...attacks].map(row => row.month))].sort()
  const seriesParam = (filters.get('comparar_div') ?? '').split(',').filter(id => names.has(id)).slice(0, 3)
  const series = seriesParam.length ? seriesParam : [division || String(comparison[0]?.division ?? divisions[0] ?? '')].filter(Boolean)
  const trend = series.flatMap(id => calendarRows(group(filtered.filter(row => row.division === id), ['month'], metrics), months[0], months.at(-1))
    .map(row => ({ ...row, league: label(id) })))
  const monthLineups = lineups.filter(row => row.month === month)
  const levels = [...new Set(monthLineups.map(row => row.th))].sort((a, b) => Number(b) - Number(a))
  const composition = divisions.flatMap(id => {
    const observed = monthLineups.filter(row => row.division === id)
    if (!observed.length) return []
    const count = sum(observed, 'participations')
    return levels.map(level => ({ name: label(id), th: level === null ? t('Unknown TH', 'TH desconocido') : `TH ${level}`,
      participations: sum(observed.filter(row => row.th === level), 'participations') ?? 0, count }))
  })
  const attackSample = (row: Row) => `${metric === 'destruction' ? t('Measured attacks', 'Ataques medidos')
    : t('Attacks analyzed', 'Ataques analizados')}: ${fmt(lang, number(row[metric === 'destruction' ? 'measured' : 'scored']))}`
  const usageSample = (row: Row) => `${t('Used / available', 'Usados / disponibles')}: ${fmt(lang, number(row.used))} / ${fmt(lang, number(row.available))}
${t('Player-war records with both counts', 'Registros jugador–guerra con ambos recuentos')}: ${fmt(lang, number(row.paired))}`
  const sample = metric === 'usage' ? usageSample : attackSample
  const comparisonOrder = divisions.filter(id => comparison.some(row => row.division === id)).map(label)
  const heatColumns = matchups.slice(0, 8).map(row => String(row.pair))
  if (heatColumns.length && attacker && defender && !heatColumns.includes(selectedPair)) {
    if (heatColumns.length >= 8) heatColumns.pop()
    heatColumns.unshift(selectedPair)
  }
  const heat = new Map(group(active, ['division', 'pair'], metrics).map(row => [`${row.division}/${row.pair}`, row]))
  const heatDivisions = divisions.filter(id => heatColumns.some(pair => heat.has(`${id}/${pair}`)))
  const showValue = (value: number | null) => metric === 'stars' ? fmt(lang, value) : percent(lang, value)
  function selectDivision(category?: string) {
    const row = comparison.find(item => divisionLabel(lang, String(item.division_name)) === category)
    if (row) filters.update({ division: division === row.division ? '' : String(row.division) })
  }
  return <>
    <Filters lang={lang} onReset={() => filters.update({ ataque: '', defensa: '', metrica: '' })} info={t(
      'Stars and triples use scored attacks; destruction uses attacks with measured damage. Attack use uses paired used and available slots in player-war records, so matchup filters do not apply to it. TH composition counts player-war records, not unique players.',
      'Estrellas y triples usan ataques puntuados; destrucción usa ataques medidos. El uso compara plazas usadas y disponibles del registro jugador–guerra, por lo que no se filtra por cruce. La composición TH cuenta registros jugador–guerra, no jugadores únicos.')}>
      <Select label={t('Offense metric', 'Métrica ofensiva')} value={metric} options={options.map(([key, title]) => [key, title])}
        onChange={value => filters.update({ metrica: value })} />
      {metric !== 'usage' && <>
        <Select label={t('Attacker TH', 'TH atacante')} value={attacker}
          options={attackers.map(value => [value, `TH ${value}`])} onChange={value => filters.update({ ataque: value, defensa: '' })} />
        <Select label={t('Defender TH', 'TH defensor')} value={defender}
          options={defenders.map(value => [value, `TH ${value}`])} onChange={value => filters.update({ defensa: value })} />
      </>}
    </Filters>
    <div className="grid gap-4 lg:grid-cols-2">
      <Plot lang={lang} title={t('Observed Town Hall composition', 'Composición de ayuntamientos observada')} rows={composition}
        x="name" y="participations" split="th" kind="bar" stacked normalized
        order={divisions.filter(id => monthLineups.some(row => row.division === id)).map(label)}
        selected={division ? { category: label(division) } : undefined}
        onSelect={selection => { const id = divisions.find(id => label(id) === selection.category); if (id) filters.update({ division: division === id ? '' : id }) }}
        detail={row => `${t('Observed player-war records', 'Registros jugador–guerra observados')}: ${fmt(lang, number(row.count))}`} />
      {metric !== 'usage' && <Plot lang={lang} title={`${metricLabel} · TH ${selectedPair}`} rows={comparison}
        x="division_name" y={metric} kind="bar" percentage={metric !== 'stars'} detail={sample} order={comparisonOrder}
        selected={division && comparison.some(row => row.division === division) ? {
          category: divisionLabel(lang, String(comparison.find(row => row.division === division)?.division_name)),
        } : undefined} onSelect={selection => selectDivision(selection.category)} />}
      <Plot lang={lang} title={t('Attack use by division', 'Uso de ataques por división')} rows={utilization}
        x="division_name" y="usage" kind="bar" percentage detail={usageSample}
        order={divisions.filter(id => utilization.some(row => row.division === id)).map(label)}
        selected={division ? { category: label(division) } : undefined} onSelect={selection => {
          const id = divisions.find(id => label(id) === selection.category)
          if (id) filters.update({ division: division === id ? '' : id })
        }} />
    </div>
    {metric !== 'usage' && heatDivisions.length > 0 && <section className="panel space-y-3">
      <div className="panel-heading"><h2>{t('Division × Town Hall matchup', 'División × cruce de ayuntamientos')}</h2>
        <Info label={t('About the heatmap', 'Acerca del mapa de calor')}>{t('Up to eight matchups, prioritized by scored attacks. Select a cell to compare its exact matchup and division. A dash is unavailable; zero is observed.',
          'Hasta ocho cruces, priorizados por ataques puntuados. Selecciona una celda para comparar su cruce y división exactos. Un guion indica que no hay datos; el cero es observado.')}</Info></div>
      <div className="heat-scale"><span>0</span><span className="heat-gradient" /><span>{metric === 'stars' ? '3' : '100%'}</span></div>
      <div className="overflow-auto"><table className="w-full compact-table">
        <caption className="sr-only">{metricLabel}</caption>
        <thead><tr><th scope="col">{t('Division', 'División')}</th>{heatColumns.map(pair => <th scope="col" key={pair}>{pair}</th>)}</tr></thead>
        <tbody>{heatDivisions.map(id => <tr key={id}><th scope="row">{label(id)}</th>{heatColumns.map(pair => {
          const row = heat.get(`${id}/${pair}`)
          const value = number(row?.[metric] ?? null)
          const selected = division === id && selectedPair === pair
          const [attack, defense] = pair.split(' → ')
          return <td key={pair} className={value === null ? 'heat-missing' : undefined}>
            {row && value !== null ? <button className="matrix-cell" type="button" aria-pressed={selected}
              title={`${label(id)} · TH ${pair} · ${metricLabel}: ${showValue(value)} · ${attackSample(row)}`}
              style={{ backgroundColor: `rgba(124,169,211,${.08 + value / (metric === 'stars' ? 3 : 100) * .55})` }}
              onClick={() => filters.update(selected ? { division: '', ataque: '', defensa: '' }
                : { division: id, ataque: attack, defensa: defense })}>
              {showValue(value)}<small className="block">{attackSample(row)}</small>
            </button> : '—'}</td>
        })}</tr>)}</tbody>
      </table></div>
    </section>}
    <fieldset className="panel history-divisions">
      <legend>{t('Divisions in seasonal comparison (up to 3)', 'Divisiones en la comparación temporal (hasta 3)')}</legend>
      {divisions.map(id => <label key={id}><input type="checkbox" checked={series.includes(id)}
        disabled={series.includes(id) ? series.length === 1 : series.length >= 3}
        onChange={event => filters.update({ comparar_div: (event.target.checked ? [...series, id] : series.filter(value => value !== id)).join(',') })} />
        {label(id)}</label>)}
    </fieldset>
    <Plot lang={lang} title={`${metricLabel} · ${t('by season', 'por temporada')}`} rows={trend}
      x="month" y={metric} split="league" percentage={metric !== 'stars'} detail={sample}
      selected={filters.get('temporada') ? { category: month } : undefined}
      onSelect={selection => { if (selection.category) filters.update({
        temporada: selection.category === filters.get('temporada') ? '' : selection.category,
        ...(metric === 'usage' ? {} : { ataque: attacker, defensa: defender }),
      }) }} />
    <DataTable lang={lang} title={t('Offense comparison sample', 'Muestra de comparación ofensiva')}
      rows={comparison.filter(row => !division || row.division === division)}
      columns={[c('division_name', 'Division', 'División'), metric === 'stars' ? c(metric, 'Stars / attack', 'Estrellas / ataque')
        : rateColumn(lang, metric, metricLabel, metricLabel),
        metric === 'usage' ? c('available', 'Slots', 'Plazas') : metric === 'destruction' ? c('measured', 'Measured', 'Medidos') : c('scored', 'Attacks', 'Ataques')]}
      info={metric === 'usage' ? t('Sample: available attack slots in observed player-war records.', 'Muestra: plazas disponibles en registros jugador–guerra.')
        : metric === 'destruction' ? t('Sample: attacks with measured destruction.', 'Muestra: ataques con destrucción medida.')
          : t('Sample: attacks with a recorded score.', 'Muestra: ataques con puntuación registrada.')} />
  </>
}
