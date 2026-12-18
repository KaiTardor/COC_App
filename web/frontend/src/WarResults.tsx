import { clanSummary, group, number, ratio, selectRows } from './analytics'
import type { Row } from './data'
import { Plot } from './plots'
import type { PlotSelection } from './plots'
import { Cards, column, copy, DataTable, fmt, Info, percent } from './ui'
import type { Column, Lang } from './ui'

export function ResultRates({ lang, stats }: { lang: Lang; stats: ReturnType<typeof clanSummary> }) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const metrics = [
    [t('Win rate', 'Tasa de victorias'), stats.rate, stats.wins],
    [t('Draw rate', 'Tasa de empates'), stats.drawRate, stats.ties],
    [t('Unbeaten rate', 'Tasa de imbatibilidad'), stats.unbeaten, stats.wins + stats.ties],
  ] as const
  const denominator = t('Wars with a known result', 'Guerras con resultado conocido')
  const definitions = [
    t('Wins ÷ known results. Draws are not wins.', 'Victorias ÷ resultados conocidos. Los empates no son victorias.'),
    t('Draws ÷ known results.', 'Empates ÷ resultados conocidos.'),
    t('(Wins + draws) ÷ known results.', '(Victorias + empates) ÷ resultados conocidos.'),
  ]
  return <section className="panel result-rate-panel" aria-label={t('Result rates', 'Tasas de resultados')}>
    <div className="result-rate-info"><Info label={t('About result rates', 'Acerca de las tasas de resultados')}>
      {denominator}: {fmt(lang, stats.sample)}.
      {definitions.map((definition, i) => <span className="block" key={definition}>{definition}
        {stats.sample > 0 && ` ${fmt(lang, metrics[i][2])} / ${fmt(lang, stats.sample)}.`}</span>)}
      {t('Unknown results are excluded.', 'Se excluyen los resultados desconocidos.')}
    </Info></div>
    <dl className="result-rates">{metrics.map(([label, rate, count], i) => <div key={label}>
      <dt className="muted" title={definitions[i]}>{label}</dt>
      <dd title={stats.sample ? `${fmt(lang, count)} / ${fmt(lang, stats.sample)}` : undefined}>{percent(lang, rate)}</dd>
    </div>)}</dl>
  </section>
}

export function calendarRows(rows: Row[], earliest: string | undefined, latest: string | undefined) {
  const byMonth = new Map(rows.map(row => [row.month, row]))
  if (!earliest || !latest) return []
  const timeline: Row[] = []
  const date = new Date(`${earliest}-01T00:00:00Z`)
  for (let month = earliest; month <= latest; month = date.toISOString().slice(0, 7)) {
    timeline.push(byMonth.get(month) ?? { month })
    date.setUTCMonth(date.getUTCMonth() + 1)
  }
  return timeline
}
export function resultTimeline(rows: Row[], earliest: string | undefined, latest: string | undefined) {
  return calendarRows(group(rows, ['month'], clanSummary), earliest, latest)
    .map(row => row.sample ? row : { ...row, wins: null, ties: null, losses: null })
}

export function ResultBalance({ lang, title, rows, selected, onSelect }: {
  lang: Lang; title: string; rows: Row[]; selected?: PlotSelection; onSelect: (selection: PlotSelection) => void
}) {
  const counts = rows.flatMap(row => ([
    ['win', row.wins], ['tie', row.ties], ['lose', row.losses],
  ] as const).map(([result, count]) => ({ month: row.month, result, count })))
  return <Plot lang={lang} title={title} rows={counts} x="month" y="count" split="result" kind="bar" stacked
    selected={selected} onSelect={onSelect} />
}

export function rateColumn(lang: Lang, key: string, en: string, es: string, sample?: string): Column {
  return { ...column(key, en, es, lang), render: row => {
    const value = percent(lang, number(row[key]))
    if (!sample || number(row[sample]) === null) return value
    const detail = `${copy(lang, 'Sample', 'Muestra')}: ${fmt(lang, number(row[sample]))}`
    return <span tabIndex={0} className="sample-value" title={detail} aria-label={`${value} · ${detail}`}>{value}
      <span className="sample-detail" aria-hidden="true">{detail}</span></span>
  },
    exportValue: row => number(row[key]) === null ? null : Number(Number(row[key]).toFixed(2)) }
}

export const outcomesInfo = (lang: Lang) => copy(lang,
  'W / D / L: wins, draws and losses. A dash means unavailable.',
  'V / E / D: victorias, empates y derrotas. Un guion indica que no hay datos.')

export function outcomeColumns(lang: Lang): Column[] {
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  return [
    { key: 'wins', title: copy(lang, 'W / D / L', 'V / E / D'), export: false, render: row => <span className="outcome-counts">
      <span className="outcome-win">{fmt(lang, number(row.wins))}</span> /{' '}
      <span className="outcome-draw">{fmt(lang, number(row.ties))}</span> /{' '}
      <span className="outcome-loss">{fmt(lang, number(row.losses))}</span>
    </span> },
    { ...c('wins', 'Wins', 'Victorias'), hidden: true },
    { ...c('ties', 'Draws', 'Empates'), hidden: true },
    { ...c('losses', 'Losses', 'Derrotas'), hidden: true },
  ]
}

export function warCountColumn(lang: Lang): Column {
  return { ...column('wars', 'Wars', 'Guerras', lang), render: row => {
    const count = fmt(lang, number(row.wars))
    if (number(row.sample) === null || row.sample === row.wars) return count
    const detail = `${copy(lang, 'Known results', 'Resultados conocidos')}: ${fmt(lang, number(row.sample))}`
    return <span tabIndex={0} className="sample-value" title={detail} aria-label={`${count} · ${detail}`}>{count}
      <span className="sample-detail" aria-hidden="true">{detail}</span></span>
  } }
}

export function resultColumns(lang: Lang, period = true, compact = false): Column[] {
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  return [
    ...(period ? [c('month', 'Season', 'Temporada')] : [c('war_type', 'War format', 'Modalidad')]),
    warCountColumn(lang), { ...c('sample', 'Known results', 'Resultados conocidos'), hidden: true },
    ...outcomeColumns(lang),
    rateColumn(lang, 'rate', 'Win %', '% victorias', compact ? 'sample' : undefined),
    rateColumn(lang, 'drawRate', 'Draw %', '% empates', compact ? 'sample' : undefined),
    rateColumn(lang, 'unbeaten', 'Unbeaten %', '% imbatibilidad', compact ? 'sample' : undefined),
  ]
}

export function NormalResults({ lang, stats, month, timeline, captures, resultSelection, onMonth, onResult }: {
  lang: Lang; stats: ReturnType<typeof clanSummary>; month: string; timeline: Row[]; captures: Row[]
  resultSelection?: PlotSelection; onMonth: (selection: PlotSelection) => void; onResult: (selection: PlotSelection) => void
}) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const sample = t('Monthly samples and capture', 'Muestra mensual y captura')
  const rates = [[t('Win rate', 'Tasa de victorias'), 'rate'], [t('Unbeaten rate', 'Tasa de imbatibilidad'), 'unbeaten']]
  const coverage = [
    { field: 'with_attacks', title: t('With individual attacks', 'Con ataques individuales') },
    { field: 'with_players', title: t('With participant records', 'Con participantes registrados') },
  ].filter(({ field }) => captures.some(row => (number(row[field]) ?? 0) > 0))
  const captureByMonth = new Map(captures.map(row => [row.month, row]))
  const selected = month ? { category: month } : undefined
  const samples = selectRows(timeline, month, '').map(row => ({ ...captureByMonth.get(row.month), ...row }))
  return <>
    <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
      <Cards values={[[t('Observed normal wars', 'Guerras normales observadas'), fmt(lang, stats.wars)]]} />
      <ResultRates lang={lang} stats={stats} />
    </div>
    <div className="grid gap-4 lg:grid-cols-2">
      <ResultBalance lang={lang} title={t('Normal war results by month', 'Balance mensual de guerras normales')}
        rows={timeline} selected={resultSelection} onSelect={onResult} />
      <Plot lang={lang} title={t('Win and unbeaten rates by month', 'Tasas de victorias e imbatibilidad por mes')}
        rows={timeline.flatMap(row => rates.map(([measure, field]) => ({ month: row.month, measure, value: row[field] ?? null, sample: row.sample })))}
        x="month" y="value" split="measure" percentage selected={selected} onSelect={onMonth}
        detail={row => `${t('Wars with known results', 'Guerras con resultado conocido')}: ${fmt(lang, number(row.sample))}`} />
      <Plot lang={lang} title={t('Observed normal wars by month', 'Guerras normales observadas por mes')} rows={timeline}
        x="month" y="wars" kind="bar" selected={selected} onSelect={onMonth} />
      <Plot lang={lang} title={t('Coverage within observed wars', 'Cobertura en las guerras observadas')}
        rows={timeline.flatMap(row => {
          const capture = captureByMonth.get(row.month)
          return [{ month: row.month, measure: t('Known result', 'Resultado conocido'),
            value: ratio(number(row.sample), number(row.wars), 100), sample: row.wars },
          ...coverage.map(({ field, title }) => ({ month: row.month, measure: title,
            value: capture ? ratio(number(capture[field]), number(capture.wars), 100) : null, sample: capture?.wars ?? null }))]
        })} x="month" y="value" split="measure" percentage selected={selected} onSelect={onMonth}
        detail={row => `${t('Observed wars', 'Guerras observadas')}: ${fmt(lang, number(row.sample))}`} />
    </div>
    <details className="panel"><summary>{sample}</summary>
      <DataTable lang={lang} heading={false} title={sample} rows={samples} compact info={t(
        'Coverage is measured within observed wars only. Attack and participant records can be partial. A dash means unavailable; zero is measured. The CSV includes all sample counts.',
        'La cobertura se mide solo en guerras observadas. Ataques y participantes pueden ser parciales. Un guion indica que no hay datos; cero es un valor observado. El CSV conserva los recuentos.') + ` ${outcomesInfo(lang)}`} columns={[
        ...resultColumns(lang, true, true), ...coverage.map(({ field, title }) => ({ key: field, title })),
      ]} />
    </details>
  </>
}
