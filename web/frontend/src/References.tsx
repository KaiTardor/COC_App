import { group, number, ratio, selectRows, sum } from './analytics'
import type { Row } from './data'
import { Plot } from './plots'
import { allowed, column, copy, DataTable, Empty, fmt, Info, percent, Select, signedDifference } from './ui'
import type { Column, Lang } from './ui'
import { calendarRows } from './WarResults'

const scores = [0, 1, 2, 3]
type Metric = 'triples' | 'stars' | 'destruction'

export function referenceStats(rows: Row[], metric: Metric): Row {
  const measured = metric === 'destruction'
  const matched = sum(rows, measured ? 'measured_matched' : 'matched')
  const peers = sum(rows, measured ? 'measured_peers' : 'peers')
  const eligible = matched !== null && matched >= 5
  const counts = (side: 'own' | 'peer') => scores.map(stars => {
    const key = side === 'own' ? 'own_triples' : 'peer_triples'
    return sum(rows, `${side}_s${stars}`) ?? (stars === 3 ? sum(rows, key) : null)
  })
  const score = (distribution: (number | null)[]) => metric === 'triples' ? distribution[3]
    : distribution.every(value => value !== null) ? distribution.reduce<number>((total, value, i) => total + i * Number(value), 0) : null
  const own = measured ? sum(rows, 'own_damage') : score(counts('own'))
  const reference = measured ? sum(rows, 'reference_damage') : score(counts('peer'))
  const scale = metric === 'triples' ? 100 : 1
  const value = eligible ? ratio(own, matched, scale) : null
  const mean = eligible ? ratio(reference, matched, scale) : null
  return { total: sum(rows, measured ? 'measured_total' : 'total'), matched, peers, value, mean,
    difference: value !== null && mean !== null ? value - mean : null }
}

export function differenceColumn(lang: Lang, percentage = true, lowerIsBetter = false): Column {
  return { key: 'difference', title: copy(lang, 'Difference', 'Diferencia'), render: row => {
    const value = number(row.difference)
    const favorable = value !== null && (lowerIsBetter ? value < 0 : value > 0)
    return <span className={value === null || Math.abs(value) < .005 ? undefined : favorable ? 'outcome-win' : 'outcome-loss'}>
      {signedDifference(lang, value, percentage)}</span>
  } }
}

export function References({ lang, rows, months, month, mode, defense = false, metricInput, th, onMetric, onMonth, onTh }: {
  lang: Lang; rows: Row[]; months: string[]; month: string; mode: string; defense?: boolean
  metricInput: string | null; th: string; onMetric: (metric: string) => void; onMonth: (month: string) => void
  onTh?: (th: string) => void
}) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const options: [Metric, string][] = [
    ['triples', defense ? t('Triple rate received', 'Tasa de triples recibidos') : t('Triple rate', 'Tasa de triples')],
    ['stars', defense ? t('Stars received per attack', 'Estrellas recibidas por ataque') : t('Stars per attack', 'Estrellas por ataque')],
    ['destruction', defense ? t('Destruction received', 'Destrucción recibida') : t('Average destruction', 'Destrucción media')],
  ]
  const available = options.filter(([key]) => key === 'triples' || rows.some(row =>
    number(row[key === 'stars' ? 'own_s0' : 'measured_total']) !== null))
  const metric = allowed(metricInput, available.map(([key]) => key)) as Metric
  const percentage = metric !== 'stars'
  const display = (value: Row[string]) => percentage ? percent(lang, number(value)) : fmt(lang, number(value))
  const ownName = t('Player', 'Jugador')
  const refName = t('Reference mean', 'Media de referencia')
  const ownSample = defense ? t('Comparable defenses', 'Defensas comparables') : t('Comparable own attacks', 'Ataques propios comparables')
  const refSample = defense ? t('Reference defenses', 'Defensas de referencia') : t('Reference attacks', 'Ataques de referencia')
  const totalSample = defense ? t('Own defenses in scope', 'Defensas propias en el alcance') : t('Own attacks in scope', 'Ataques propios en el alcance')
  const diff = (row: Row) => `${t('Difference', 'Diferencia')}: ${signedDifference(lang, number(row.difference), percentage)}`
  const format = (war: Row[string]) => war === 'cwl' ? 'CWL' : t('Normal wars', 'Guerras normales')
  const scoped = selectRows(rows, '', mode)
  const byTH = scoped.filter(row => !th || String(row.opponent_th) === th)
  const current = selectRows(byTH, month, '')
  const compare = (items: Row[]) => referenceStats(items, metric)
  const compact = group(current, ['war_type'], compare).map(row => ({ ...row, format: format(row.war_type) }))
  const timeline = calendarRows(group(byTH, ['month'], compare), months.at(-1), months[0])
  const paired = (items: Row[]) => items.flatMap(row => [
    { ...row, series: ownName, score: row.value, note: `${ownSample}: ${fmt(lang, number(row.matched))}` },
    { ...row, series: refName, score: row.mean, note: `${refSample}: ${fmt(lang, number(row.peers))} · ${diff(row)}` },
  ])
  const gaps = group(selectRows(scoped, month, '').filter(row => number(row.opponent_th) !== null), ['opponent_th'], compare)
  const dist = referenceStats(current, 'triples')
  const distribution = scores.flatMap(stars => [ownName, refName].map((series, i) => ({
    stars, series, score: Number(dist.matched) >= 5 ? ratio(sum(current, `${i ? 'peer' : 'own'}_s${stars}`), number(dist.matched), 100) : null,
    note: `${i ? refSample : ownSample}: ${fmt(lang, number(i ? dist.peers : dist.matched))}`,
  })))
  const title = defense ? t('Defense against equivalent players', 'Defensa ante jugadores equivalentes')
    : t('Weighted peer benchmark', 'Referencia ponderada de ataques equivalentes')
  const referenceInfo = <>
    {t('The reference is the average of comparable players (not this player) in the same season, war format, attacker/defender TH, and division when recorded. “Player”/own values are this player’s own performance. Each cohort needs 30 peer observations from 3 peers and 5 comparable own observations; destruction uses measured attacks and its own sample. The reference is weighted by this player’s comparable mix.',
      'La referencia es el promedio de jugadores comparables (no este jugador) en la misma temporada, modalidad, TH atacante/defensor y división cuando consta. Los valores «Jugador»/propios son el rendimiento de este jugador. Cada cohorte exige 30 observaciones de referencia de 3 jugadores y 5 observaciones propias comparables; la destrucción usa ataques medidos y su propia muestra. La referencia se pondera según la mezcla comparable de este jugador.')}
    {' '}{t('pp means percentage points.', 'pp significa puntos porcentuales.')}
    {defense && <> {t('Lower is better for defense.', 'En defensa, los valores menores son mejores.')}</>}
  </>
  if (!rows.length) return <Empty lang={lang} message={t('No equivalent reference observations.', 'Sin observaciones de referencia equivalentes.')} />
  return <>
    <section className="panel space-y-3">
      <div className="panel-heading"><h2>{title}</h2><Info label={t('About the equivalent reference', 'Acerca de la referencia equivalente')}>
        {referenceInfo}
      </Info></div>
      <div className="filter-row">
        <Select label={t('Reference metric', 'Métrica de referencia')} value={metric} options={available} onChange={onMetric} />
        {onTh && th && <button className="active-selection" type="button" onClick={() => onTh('')}>
          {t('Clear opponent TH', 'Quitar TH rival')}: {th} ×</button>}
      </div>
      <DataTable lang={lang} title={title} heading={false} rows={compact} fixed info={referenceInfo} columns={[
        column('war_type', 'War format', 'Modalidad', lang),
        { key: 'matched', title: ownSample, render: row => <span tabIndex={0} className="sample-value">
          {fmt(lang, number(row.matched))}<span className="sample-detail">
            {totalSample}: {fmt(lang, number(row.total))} · {refSample}: {fmt(lang, number(row.peers))}</span></span> },
        { key: 'value', title: ownName, render: row => display(row.value) },
        { key: 'mean', title: refName, render: row => display(row.mean) },
        differenceColumn(lang, percentage, defense),
        { ...column('total', totalSample, totalSample, lang), hidden: true },
        { ...column('peers', refSample, refSample, lang), hidden: true },
      ]} />
    </section>
    <div className="grid gap-4 lg:grid-cols-2">
      <Plot lang={lang} title={defense ? t('Defense vs reference', 'Defensa frente a referencia') : t('Player vs reference', 'Jugador frente a referencia')}
        rows={paired(compact)} x="format" y="score" split="series" kind="bar" horizontal percentage={percentage} detail={row => String(row.note)}
        info={referenceInfo} />
      <Plot lang={lang} title={t('Seasonal comparison with reference', 'Comparación con referencia por temporada')}
        rows={paired(timeline)} x="month" y="score" split="series" percentage={percentage} detail={row => String(row.note)}
        selected={month ? { category: month } : undefined} onSelect={selection => { if (selection.category) onMonth(selection.category) }}
        info={referenceInfo} />
      {!defense && gaps.length > 0 && <Plot lang={lang} title={t('Difference by opponent TH', 'Diferencia por TH rival')}
        rows={gaps} x="opponent_th" y="difference" kind="bar" horizontal signed={percentage ? 'percent' : 'stars'}
        selected={th ? { category: th } : undefined} onSelect={selection => { if (selection.category && onTh) onTh(selection.category === th ? '' : selection.category) }}
        detail={row => `${ownName}: ${display(row.value)} · ${refName}: ${display(row.mean)}\n${ownSample}: ${fmt(lang, number(row.matched))} · ${refSample}: ${fmt(lang, number(row.peers))}`}
        info={referenceInfo} />}
      {!defense && distribution.some(row => row.score !== null) && <Plot lang={lang}
        title={t('Star distribution vs equivalent reference', 'Distribución de estrellas frente a la referencia equivalente')}
        rows={distribution} x="stars" y="score" split="series" kind="bar" percentage detail={row => String(row.note)}
        info={referenceInfo} />}
    </div>
  </>
}
