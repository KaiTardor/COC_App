import { group, number, ratio, sum } from './analytics'
import type { Row } from './data'
import { Plot } from './plots'
import { allowed, column, copy, DataTable, divisionLabel, Filters, fmt, Select } from './ui'
import type { Lang, useSelection } from './ui'
import { calendarRows, rateColumn } from './WarResults'

export type LeagueAnalytics = {
  lineups: [string, string, string, number | null, number, number | null, number | null][]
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
  const lineups = data.lineups.map(([month, division, division_name, th, participations, used, available]) =>
    ({ month, division, division_name, th, participations, used, available }))
  const attacks = data.attacks.map(([month, division, division_name, attackerTH, defenderTH, scored, triples, stars, measured, destruction]) =>
    ({ month, division, division_name, attackerTH, defenderTH, scored, triples, stars, measured, destruction }))
  const thOptions = (values: (number | null)[]) => ['', ...[...new Set(values.filter(value => value !== null))]
    .sort((a, b) => b - a).map(String)]
  const attackers = thOptions(attacks.map(row => row.attackerTH))
  const attacker = allowed(filters.get('ataque'), attackers)
  const defenders = thOptions(attacks.filter(row => !attacker || String(row.attackerTH) === attacker).map(row => row.defenderTH))
  const defender = allowed(filters.get('defensa'), defenders)
  const metrics = (rows: Row[]) => {
    const scored = sum(rows, 'scored'), measured = sum(rows, 'measured'), available = sum(rows, 'available')
    return { stars: ratio(sum(rows, 'stars'), scored), triples: ratio(sum(rows, 'triples'), scored, 100),
      destruction: ratio(sum(rows, 'destruction'), measured), usage: ratio(sum(rows, 'used'), available, 100),
      sample: metric === 'usage' ? available : metric === 'destruction' ? measured : scored,
    }
  }
  const filtered = metric === 'usage' ? lineups : attacks.filter(row =>
    (!attacker || String(row.attackerTH) === attacker) && (!defender || String(row.defenderTH) === defender))
  const comparison = group(filtered.filter(row => row.month === month), ['division', 'division_name'], metrics)
  const months = [...new Set([...lineups, ...attacks].map(row => row.month))].sort()
  const trend = calendarRows(group(filtered.filter(row => !division || row.division === division), ['month'], metrics), months[0], months.at(-1))
  const composition = group(lineups.filter(row => row.month === month && (!division || row.division === division))
    .map(row => ({ ...row, th: row.th ?? t('Unknown', 'Desconocido') })), ['th'],
  rows => ({ participations: sum(rows, 'participations') }))
  const sample = (row: Row) => `n = ${fmt(lang, number(row.sample))}`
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
          options={attackers.map(value => [value, value || t('All levels', 'Todos los niveles')])} onChange={value => filters.update({ ataque: value, defensa: '' })} />
        <Select label={t('Defender TH', 'TH defensor')} value={defender}
          options={defenders.map(value => [value, value || t('All levels', 'Todos los niveles')])} onChange={value => filters.update({ defensa: value })} />
      </>}
    </Filters>
    <div className="grid gap-4 lg:grid-cols-2">
      <Plot lang={lang} title={t('Observed Town Hall composition', 'Composición de ayuntamientos observada')} rows={composition}
        x="th" y="participations" kind="bar" />
      <Plot lang={lang} title={`${metricLabel} · ${t('by division', 'por división')}`} rows={comparison}
        x="division_name" y={metric} kind="bar" percentage={metric !== 'stars'} detail={sample}
        selected={division && comparison.some(row => row.division === division) ? {
          category: divisionLabel(lang, String(comparison.find(row => row.division === division)?.division_name)),
        } : undefined} onSelect={selection => selectDivision(selection.category)} />
    </div>
    <Plot lang={lang} title={`${metricLabel} · ${t('by season', 'por temporada')}`} rows={trend}
      x="month" y={metric} percentage={metric !== 'stars'} detail={sample}
      selected={filters.get('temporada') ? { category: month } : undefined}
      onSelect={selection => { if (selection.category) filters.update({
        temporada: selection.category === filters.get('temporada') ? '' : selection.category,
      }) }} />
    <DataTable lang={lang} title={t('Offense comparison sample', 'Muestra de comparación ofensiva')}
      rows={comparison.filter(row => !division || row.division === division)}
      columns={[c('division_name', 'Division', 'División'), metric === 'stars' ? c(metric, 'Stars / attack', 'Estrellas / ataque')
        : rateColumn(lang, metric, metricLabel, metricLabel), c('sample', 'Sample', 'Muestra')]}
      info={metric === 'usage' ? t('Sample: available attack slots in observed player-war records.', 'Muestra: plazas disponibles en registros jugador–guerra.')
        : metric === 'destruction' ? t('Sample: attacks with measured destruction.', 'Muestra: ataques con destrucción medida.')
          : t('Sample: attacks with a recorded score.', 'Muestra: ataques con puntuación registrada.')} />
  </>
}
