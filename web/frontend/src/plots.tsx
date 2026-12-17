import { lazy, Suspense } from 'react'
import { group, number } from './analytics'
import type { Row } from './data'
import { Empty, Status, fmt, copy, divisionLabel, percent } from './ui'
import type { Lang } from './ui'

const Chart = lazy(() => import('./Chart'))
const categoryColors: Record<string, string> = { cwl: '#f58a3a', normal: '#7ca9d3', win: '#71bd91', tie: '#c6a262', lose: '#dd7b7b' }

export type PlotSelection = { category?: string; seriesKey?: string }

export function Plot({ lang, title, rows, x, y, split, kind, stacked, percentage, selected, onSelect }: {
  lang: Lang; title: string; rows: Row[]; x: string; y: string; split?: string;
  kind?: 'line' | 'bar'; stacked?: boolean; percentage?: boolean; selected?: PlotSelection
  onSelect?: (selection: PlotSelection & { seriesName?: string }) => void
}) {
  if (!rows.some(row => number(row[y]) !== null)) return <section className="panel"><h2>{title}</h2><Empty lang={lang} /></section>
  const labels = split ? [...new Set(rows.map(row => String(row[split] ?? '—')))] : [title]
  const series = labels.map(name => ({
    key: name,
    name: name === 'normal' ? copy(lang, 'Normal wars', 'Guerras normales') : name === 'cwl' ? 'CWL' :
      name === 'win' ? copy(lang, 'Wins', 'Victorias') : name === 'lose' ? copy(lang, 'Losses', 'Derrotas') :
        name === 'tie' ? copy(lang, 'Draws', 'Empates') : name,
    color: categoryColors[name],
    points: rows.filter(row => !split || String(row[split] ?? '—') === name).map(
       row => [x === 'division_name' ? divisionLabel(lang, String(row[x] ?? '—')) : String(row[x] ?? '—'),
         number(row[y])] as [string, number | null]),
  }))
  return <section className="panel"><h2>{title}</h2><Suspense fallback={<Status lang={lang} />}>
    <Chart lang={lang} label={title} series={series} kind={kind} stacked={stacked} percentage={percentage} selected={selected} onSelect={onSelect} />
  </Suspense></section>
}

export function Matrix({ rows, lang, metric, sample, selected, onSelect }: {
  rows: Row[]; lang: Lang; metric: string; sample: string
  selected?: { attacker: string; defender: string }; onSelect?: (attacker: string, defender: string) => void
}) {
  const attackers = [...new Set(rows.map(row => Number(row.attacker_th)))].sort((a, b) => a - b)
  const defenders = [...new Set(rows.map(row => Number(row.defender_th)))].sort((a, b) => a - b)
  if (!attackers.length || !defenders.length) return <Empty lang={lang} />
  const max = Math.max(1, ...rows.map(row => number(row[metric]) ?? 0))
  const grid = new Map(rows.map(row => [`${row.attacker_th}/${row.defender_th}`, row]))
  const title = copy(lang, 'Town Hall matchup matrix', 'Matriz de cruces de ayuntamiento')
  return <section className="panel space-y-3"><h2>{title}</h2>
    <div className="overflow-auto"><table className="w-full text-center"><caption className="sr-only">{title}</caption>
      <thead><tr><th scope="col">TH ↘</th>{defenders.map(th => <th key={th} scope="col">{th}</th>)}</tr></thead>
      <tbody>{attackers.map(at => <tr key={at}><th scope="row">{at}</th>{defenders.map(df => {
        const row = grid.get(`${at}/${df}`)
        const value = row ? number(row[metric]) : null
        const isSelected = selected?.attacker === String(at) && selected?.defender === String(df)
        const label = `TH ${at} → TH ${df}: ${fmt(lang, value)}`
        return <td key={df} className={isSelected ? 'matrix-selected' : undefined}
          style={value === null ? undefined : { backgroundColor: `rgba(245,138,58,${0.10 + value / max * 0.32})` }}>
          {onSelect && row ? <button type="button" className="matrix-cell" aria-pressed={isSelected} aria-label={label}
            data-attacker={at} data-defender={df} onClick={() => onSelect(String(at), String(df))}>
            {fmt(lang, value)}<small className="muted block">n={row[sample] ?? '—'}</small></button>
            : <>{fmt(lang, value)}{row && <small className="muted block">n={row[sample] ?? '—'}</small>}</>}
        </td>
      })}</tr>)}</tbody></table></div>
  </section>
}

export function Distribution({ lang, rows }: { lang: Lang; rows: Row[] }) {
  const grouped = group(rows.filter(row => number(row.stars) !== null), ['stars', 'war_type'], bucket => ({
    attacks: bucket.reduce((total, row) => total + Number(row.attacks), 0),
  }))
  const modes = new Set(grouped.map(row => row.war_type))
  const counts = [...modes].flatMap(war_type => [0, 1, 2, 3].map(stars => ({
    stars, war_type, attacks: grouped.find(row => row.war_type === war_type && row.stars === stars)?.attacks ?? 0,
  })))
  return <Plot lang={lang} title={copy(lang, 'Star distribution', 'Distribución de estrellas')}
    rows={counts} x="stars" y="attacks" split="war_type" kind="bar" />
}

export function FormatComparison({ lang, rows, sample, threshold }: {
  lang: Lang; rows: Row[]; sample: string; threshold: number
}) {
  return <section className="format-comparison" aria-label={copy(lang, 'War-format comparison', 'Comparación por modalidad')}>
    {['cwl', 'normal'].map(mode => {
      const row = rows.find(item => item.war_type === mode)
      const value = row ? number(row.rate) : null
      const label = mode === 'cwl' ? 'CWL' : copy(lang, 'Normal wars', 'Guerras normales')
      return <div key={mode} className={`format-row format-${mode}`}>
        <div><strong>{label}</strong> · {percent(lang, value)}
          {!row ? <p className="muted">{copy(lang, 'No observations in this format.', 'Sin observaciones en esta modalidad.')}</p>
            : <p className="muted">{copy(lang, 'Sample', 'Muestra')}: {fmt(lang, number(row[sample]))}</p>}</div>
        {value === null ? <span className="format-missing" /> : <meter aria-label={label} min={0} max={100} value={value} />}
      </div>
    })}
    {rows.length === 2 && rows.some(row => number(row[sample]) !== null && Number(row[sample]) < threshold) &&
      <p className="muted">{copy(lang, 'One format has a small sample; the difference is descriptive.',
        'Una modalidad tiene una muestra pequeña; la diferencia es descriptiva.')}</p>}
  </section>
}
