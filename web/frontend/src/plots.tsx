import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { group, number } from './analytics'
import type { Row } from './data'
import { Empty, Status, fmt, copy, divisionLabel, entityUrl, Info, Select } from './ui'
import type { Lang } from './ui'

const Chart = lazy(() => import('./Chart'))
const Scatter = lazy(() => import('./Scatter'))
const categoryColors: Record<string, string> = { cwl: '#f58a3a', normal: '#7ca9d3', win: '#71bd91', tie: '#c6a262', lose: '#dd7b7b' }

export type PlotSelection = { category?: string; seriesKey?: string }

const townHallColors = ['#7ca9d3', '#f58a3a', '#b6a1d8', '#71bd91', '#dd7b7b', '#e3b46d', '#72c3cb', '#c389ab',
  '#bdcf75', '#a8a9e3', '#df924a', '#d2a89a', '#96b5ae', '#9c92c3', '#df81a0', '#809fc7', '#72bd76', '#e4c572']
export const townHallColor = (level: number | null) => level === null ? '#7c7169' : townHallColors[(level - 1) % townHallColors.length]

export function RosterScatter({ lang, rows, metric, onMetric }: { lang: Lang; rows: Row[]; metric: string; onMetric: (metric: string) => void }) {
  const navigate = useNavigate()
  const title = copy(lang, 'Offensive effectiveness and participation', 'Eficacia ofensiva y participación')
  const options: [string, string][] = [
    ['triple_rate', copy(lang, 'Triple rate', 'Tasa de triples')],
    ['avg_stars', copy(lang, 'Stars per attack', 'Estrellas por ataque')],
    ['destruction', copy(lang, 'Average destruction', 'Destrucción media')],
  ]
  const sample = metric === 'destruction' ? copy(lang, 'Measured attacks', 'Ataques medidos') : copy(lang, 'Attacks analyzed', 'Ataques analizados')
  const points = rows.flatMap(row => {
    const attacks = number(row[metric === 'destruction' ? 'measured' : 'sample'])
    const score = number(row[metric])
    const th = number(row.observed_th)
    return attacks !== null && attacks > 0 && score !== null && typeof row.tag === 'string' && /^#[A-Z0-9]+$/u.test(row.tag)
      ? [{ attacks, score, th, color: townHallColor(th), tag: row.tag, name: String(row.player ?? row.tag) }] : []
  })
  return <section className="panel">
    <div className="panel-heading"><h2>{title}</h2><Info label={copy(lang, 'About player observations', 'Acerca de las observaciones')}>
      {copy(lang, 'Each point is a player in the selected scope. Counts are captured scored attacks, or measured attacks for destruction. The table provides keyboard-accessible profile links.',
        'Cada punto es un jugador del alcance seleccionado. Se cuentan ataques puntuados capturados, o ataques medidos para la destrucción. La tabla ofrece enlaces accesibles a los perfiles.')}
    </Info></div>
    <div className="filter-row"><Select label={copy(lang, 'Effectiveness metric', 'Métrica de eficacia')} value={metric} options={options} onChange={onMetric} /></div>
    {points.length ? <Suspense fallback={<Status lang={lang} />}><Scatter lang={lang} title={title}
      metric={options.find(([key]) => key === metric)![1]} percentage={metric !== 'avg_stars'} sample={sample} points={points}
      onSelect={tag => navigate(entityUrl('player', tag))} /></Suspense> : <Empty lang={lang} />}
  </section>
}

export function Plot({ lang, title, rows, x, y, split, kind, stacked, percentage, normalized, horizontal, signed, order, selected, onSelect, detail, info }: {
  lang: Lang; title: string; rows: Row[]; x: string; y: string; split?: string;
  kind?: 'line' | 'bar'; stacked?: boolean; percentage?: boolean; selected?: PlotSelection
  normalized?: boolean; horizontal?: boolean; signed?: 'percent' | 'stars'; order?: string[]
  onSelect?: (selection: PlotSelection & { seriesName?: string }) => void
  detail?: (row: Row) => string
  info?: ReactNode
}) {
  if (!rows.some(row => number(row[y]) !== null)) return <section className="panel"><h2>{title}</h2><Empty lang={lang} /></section>
  const labels = split ? [...new Set(rows.map(row => String(row[split] ?? '—')))] : [title]
  const series = labels.map(name => ({
    key: name,
    name: name === 'normal' ? copy(lang, 'Normal wars', 'Guerras normales') : name === 'cwl' ? 'CWL' :
      name === 'win' ? copy(lang, 'Wins', 'Victorias') : name === 'lose' ? copy(lang, 'Losses', 'Derrotas') :
        name === 'tie' ? copy(lang, 'Draws', 'Empates') : name,
    color: /^TH \d+$/u.test(name) ? townHallColor(Number(name.slice(3))) : categoryColors[name],
    points: rows.filter(row => !split || String(row[split] ?? '—') === name).map(
       row => [x === 'division_name' ? divisionLabel(lang, String(row[x] ?? '—')) : String(row[x] ?? '—'),
         number(row[y]), detail?.(row)] as [string, number | null, string?]),
  }))
  return <section className="panel">
    <div className="panel-heading"><h2>{title}</h2>{info && <Info label={copy(lang, 'About this chart', 'Acerca de este gráfico')}>{info}</Info>}</div>
    <Suspense fallback={<Status lang={lang} />}>
      <Chart lang={lang} label={title} series={series} kind={kind} stacked={stacked} percentage={percentage} normalized={normalized}
        horizontal={horizontal} signed={signed} order={order} selected={selected} onSelect={onSelect} />
    </Suspense>
  </section>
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
  return <section className="panel space-y-3"><div className="panel-heading"><h2>{title}</h2>
    <Info label={copy(lang, 'About the matchup matrix', 'Acerca de la matriz de cruces')}>{copy(lang,
      'Rows are the recorded attacker Town Hall; columns are the defender Town Hall. Each cell shows its eligible attack sample.',
      'Las filas son el TH atacante registrado y las columnas el TH defensor. Cada celda muestra su muestra de ataques elegibles.')}</Info></div>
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
            {fmt(lang, value)}<small className="muted block">{copy(lang, 'Attacks', 'Ataques')}: {row[sample] ?? '—'}</small></button>
            : <>{fmt(lang, value)}{row && <small className="muted block">{copy(lang, 'Attacks', 'Ataques')}: {row[sample] ?? '—'}</small>}</>}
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
