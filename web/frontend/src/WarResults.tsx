import { clanSummary, group, number, ratio, selectRows } from './analytics'
import type { Row } from './data'
import { Plot } from './plots'
import type { PlotSelection } from './plots'
import { Cards, column, copy, DataTable, fmt, percent } from './ui'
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
  return <section className="panel" aria-label={t('Result rates', 'Tasas de resultados')}>
    <dl className="result-rates">{metrics.map(([label, rate, count], i) => <div key={label}>
      <dt className="muted" title={definitions[i]}>{label}</dt>
      <dd>{percent(lang, rate)}{stats.sample > 0 && <small className="muted block">{fmt(lang, count)} / {fmt(lang, stats.sample)}</small>}</dd>
    </div>)}</dl>
    <details className="mt-2 text-sm"><summary>{denominator}: {fmt(lang, stats.sample)} · {t('Definitions', 'Definiciones')}</summary>
      <ul className="mt-2 muted">{definitions.map((definition, i) => <li key={definition}>{metrics[i][0]}: {definition}</li>)}</ul>
      <p className="muted">{t('Unknown results are excluded from all three rates.', 'Los resultados desconocidos se excluyen de las tres tasas.')}</p>
    </details>
  </section>
}

export function resultTimeline(rows: Row[], earliest: string | undefined, latest: string | undefined) {
  const byMonth = new Map(group(rows, ['month'], clanSummary).map(row => [row.month, row]))
  if (!earliest || !latest) return []
  const timeline: Row[] = []
  const date = new Date(`${earliest}-01T00:00:00Z`)
  for (let month = earliest; month <= latest; month = date.toISOString().slice(0, 7)) {
    const observed = byMonth.get(month)
    timeline.push(observed?.sample ? observed : { ...observed, month, wins: null, ties: null, losses: null })
    date.setUTCMonth(date.getUTCMonth() + 1)
  }
  return timeline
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

export function rateColumn(lang: Lang, key: string, en: string, es: string): Column {
  return { ...column(key, en, es, lang), render: row => percent(lang, number(row[key])),
    exportValue: row => number(row[key]) === null ? null : Number(Number(row[key]).toFixed(2)) }
}

export function resultColumns(lang: Lang, period = true): Column[] {
  const c = (key: string, en: string, es: string) => column(key, en, es, lang)
  return [
    ...(period ? [c('month', 'Season', 'Temporada')] : [c('war_type', 'War format', 'Modalidad')]),
    c('wars', 'Observed wars', 'Guerras observadas'), c('sample', 'Known results', 'Resultados conocidos'),
    c('wins', 'Wins', 'Victorias'), c('ties', 'Draws', 'Empates'), c('losses', 'Losses', 'Derrotas'),
    rateColumn(lang, 'rate', 'Win rate (%)', 'Tasa de victorias (%)'),
    rateColumn(lang, 'drawRate', 'Draw rate (%)', 'Tasa de empates (%)'),
    rateColumn(lang, 'unbeaten', 'Unbeaten rate (%)', 'Tasa de imbatibilidad (%)'),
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
      <Cards values={[[t('Observed normal wars', 'Guerras normales observadas'), fmt(lang, stats.wars)],
        [t('Wars with a known result', 'Guerras con resultado conocido'), fmt(lang, stats.sample)]]} />
      <ResultRates lang={lang} stats={stats} />
    </div>
    <div className="grid gap-4 lg:grid-cols-2">
      <ResultBalance lang={lang} title={t('Normal war results by month', 'Balance mensual de guerras normales')}
        rows={timeline} selected={resultSelection} onSelect={onResult} />
      <Plot lang={lang} title={t('Win and unbeaten rates by month', 'Tasas de victorias e imbatibilidad por mes')}
        rows={timeline.flatMap(row => rates.map(([measure, field]) => ({ month: row.month, measure, value: row[field] ?? null })))}
        x="month" y="value" split="measure" percentage selected={selected} onSelect={onMonth} />
      <Plot lang={lang} title={t('Observed normal wars by month', 'Guerras normales observadas por mes')} rows={timeline}
        x="month" y="wars" kind="bar" selected={selected} onSelect={onMonth} />
      <Plot lang={lang} title={t('Coverage within observed wars', 'Cobertura en las guerras observadas')}
        rows={timeline.flatMap(row => {
          const capture = captureByMonth.get(row.month)
          return [{ month: row.month, measure: t('Known result', 'Resultado conocido'),
            value: ratio(number(row.sample), number(row.wars), 100) },
          ...coverage.map(({ field, title }) => ({ month: row.month, measure: title,
            value: capture ? ratio(number(capture[field]), number(capture.wars), 100) : null }))]
        })} x="month" y="value" split="measure" percentage selected={selected} onSelect={onMonth} />
    </div>
    <p className="muted text-sm">{t(
      'Coverage is measured within observed wars only. Individual attack and participant records may be partial. A dash means no data; zero is a measured value.',
      'La cobertura se mide solo en las guerras observadas. Los datos de ataques individuales y participantes pueden ser parciales. Un guion indica que no hay datos; cero es un valor observado.')}</p>
    <details className="panel"><summary>{sample}</summary>
      <DataTable lang={lang} title={sample} rows={samples} compact columns={[
        ...resultColumns(lang), ...coverage.map(({ field, title }) => ({ key: field, title })),
      ]} />
    </details>
  </>
}
