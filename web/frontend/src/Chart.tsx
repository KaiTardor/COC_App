import { useEffect, useRef } from 'react'
import { init, use } from 'echarts/core'
import type { ECElementEvent } from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { copy, fmt, percent, signedDifference } from './ui'
import type { Lang } from './ui'

use([BarChart, LineChart, AriaComponent, GridComponent, LegendComponent, TooltipComponent, SVGRenderer])

export type Series = { name: string; key?: string; color?: string; points: [string, number | null, string?][] }
export type ChartSelection = { category?: string; seriesKey?: string; seriesName?: string }
export const darkTooltip = { confine: true, renderMode: 'richText' as const, backgroundColor: '#211a17',
  borderColor: '#59483d', textStyle: { color: '#f6eee8', fontSize: 13 } }

export default function Chart({ lang, label, series, kind = 'line', stacked = false, percentage, normalized, horizontal, signed,
  order, selected, onSelect }: {
  lang: Lang; label: string; series: Series[]; kind?: 'line' | 'bar'; stacked?: boolean; percentage?: boolean
  normalized?: boolean; horizontal?: boolean; signed?: 'percent' | 'stars'; order?: string[]
  selected?: Omit<ChartSelection, 'seriesName'>; onSelect?: (selection: ChartSelection) => void
}) {
  const element = useRef<HTMLDivElement>(null)
  const axis = order ?? [...new Set(series.flatMap(group => group.points.map(point => point[0])))].sort(
    (a, b) => a.localeCompare(b, undefined, { numeric: true }))
  const values = series.map(group => new Map(group.points.map(([key, value]) => [key, value])))
  const details = series.map(group => new Map(group.points.map(([key, , text]) => [key, text])))
  const totals = stacked ? axis.map(key => values.reduce((total, group) => total + (group.get(key) ?? 0), 0)) : []
  const display = (value: number | null, index?: number) => {
    if (signed) return signedDifference(lang, value, signed === 'percent')
    if (percentage) return percent(lang, value)
    const count = fmt(lang, value)
    const total = index === undefined ? 0 : totals[index]
    return value !== null && total ? `${count} (${percent(lang, 100 * value / total)})` : count
  }
  const activeSelection = Boolean(selected?.category || selected?.seriesKey)
  const matches = (category: string, key: string) => Boolean(activeSelection && selected &&
    (!selected.category || category === selected.category) && (!selected.seriesKey || key === selected.seriesKey))
  useEffect(() => {
    const node = element.current!
    const chart = init(node, undefined, { renderer: 'svg' })
    const extent = Math.max(signed === 'percent' ? 1 : .1, ...series.flatMap(group =>
      group.points.map(([, value]) => Math.abs(value ?? 0))))
    const categoryAxis = { type: 'category' as const, data: axis, inverse: horizontal, axisLabel: {
      color: '#c6b7ad', margin: 10, hideOverlap: true, overflow: 'truncate' as const, width: horizontal ? 76 : 94,
    }, axisTick: { alignWithLabel: true } }
    const valueAxis = { type: 'value' as const, max: signed ? extent : percentage || normalized ? 100 : undefined,
      min: signed ? -extent : undefined, minInterval: stacked && !normalized ? 1 : undefined,
      axisLabel: { color: '#c6b7ad', formatter: (value: number) => normalized ? percent(lang, value) : display(value) },
      splitLine: { lineStyle: { color: '#392e28' } } }
    chart.setOption({
      aria: { enabled: true, label: { description: label } },
      animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
      legend: series.length > 1 ? { type: 'scroll', top: 0, left: 0, right: 0, itemWidth: 18, itemHeight: 10,
          itemGap: 14, textStyle: { color: '#f6eee8' }, inactiveColor: '#928277',
          pageIconColor: '#f6eee8', pageIconInactiveColor: '#675a51', pageTextStyle: { color: '#c6b7ad' },
          selectedMode: !stacked } : undefined,
      grid: { top: series.length > 1 ? 40 : 20, bottom: 38, left: horizontal ? 85 : percentage || normalized ? 56 : 49, right: 23 },
      xAxis: horizontal ? valueAxis : categoryAxis,
      yAxis: horizontal ? categoryAxis : valueAxis,
      tooltip: { ...darkTooltip, trigger: 'axis', formatter: (input: unknown) => {
        const items = (Array.isArray(input) ? input : [input]) as { dataIndex: number; seriesIndex: number }[]
        const index = items[0]?.dataIndex
        if (index === undefined) return ''
        const category = axis[index]
        const entries = items.map(({ seriesIndex: i }) => ({ group: series[i].name, value: values[i].get(category) ?? null,
          detail: details[i].get(category) })).filter(entry => !normalized || entry.value)
        const common = entries[0]?.detail && entries.every(entry => entry.detail === entries[0].detail) ? entries[0].detail : undefined
        return [category, ...entries.flatMap(({ group, value, detail }) => [
          `${series.length > 1 ? `${group}: ` : ''}${display(value, index)}`,
          ...(detail && !common && value !== null ? [detail] : []),
        ]), ...(common ? [common] : [])].join('\n')
      } },
      series: series.map((group, i) => {
        const groupKey = group.key ?? group.name
        const seriesDimmed = Boolean(selected?.seriesKey && groupKey !== selected.seriesKey)
        return { name: group.name, type: kind, stack: stacked ? 'observations' : undefined,
          barMaxWidth: 44,
          data: axis.map((key, index) => {
            const count = values[i].get(key) ?? null
            const value = normalized && count !== null && totals[index] ? 100 * count / totals[index] : count
            if (value === null || (!activeSelection && !signed)) return value
            return { value, itemStyle: { opacity: !activeSelection || matches(key, groupKey) ? 1 : 0.25,
              ...(signed ? { color: value > 0 ? '#71bd91' : value < 0 ? '#dd7b7b' : '#c6b7ad' } : {}) } }
          }),
          itemStyle: { color: group.color ?? ['#f58a3a', '#7ca9d3', '#f5c27a', '#b6a1d8'][i % 4],
            opacity: seriesDimmed ? 0.25 : 1 },
          lineStyle: { width: 2, opacity: seriesDimmed ? 0.3 : 1 } }
      }),
    })
    const click = (params: ECElementEvent) => {
      if (!onSelect || params.seriesIndex === undefined || !params.name) return
      const group = series[params.seriesIndex]
      onSelect({ category: params.name, seriesKey: group?.key ?? group?.name, seriesName: params.seriesName })
    }
    if (onSelect) chart.on('click', click)
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(node)
    return () => { observer.disconnect(); chart.dispose() }
  }, [lang, label, series, kind, stacked, percentage, normalized, horizontal, signed, order, selected, onSelect])
  return <figure>
    <div ref={element} className="h-52 w-full" style={horizontal ? { height: Math.max(208, 60 + axis.length * 26) } : undefined}
      role="img" aria-label={label} />
    <details className="muted text-sm chart-keyboard">
      <summary className="cursor-pointer">{copy(lang, 'Chart data', 'Datos del gráfico')}</summary>
      <div className="mt-2 overflow-auto">
        <table className="w-full chart-data">
          <caption className="sr-only">{label}</caption>
          <thead><tr><th scope="col">{copy(lang, 'Category', 'Categoría')}</th>
            {series.map(group => <th scope="col" key={group.name}>{group.name}</th>)}</tr></thead>
          <tbody>{axis.map((category, index) => <tr key={category}><th scope="row">{category}</th>
            {series.map((group, i) => {
              const value = values[i].get(category) ?? null
              const key = group.key ?? group.name
              const sample = details[i].get(category)
              const text = sample && value !== null ? `${display(value, index)} · ${sample}` : display(value, index)
              return <td key={key}>{onSelect && value !== null ? <button type="button" className="chart-value"
                aria-label={`${category} · ${group.name}: ${text}`} aria-pressed={matches(category, key)}
                onClick={() => onSelect({ category, seriesKey: key, seriesName: group.name })}>{text}</button> : text}</td>
            })}</tr>)}</tbody>
        </table>
      </div>
    </details>
  </figure>
}
