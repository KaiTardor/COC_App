import { useEffect, useRef } from 'react'
import { init, use } from 'echarts/core'
import type { ECElementEvent } from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'

use([BarChart, LineChart, AriaComponent, GridComponent, LegendComponent, TooltipComponent, SVGRenderer])

export type Series = { name: string; key?: string; color?: string; points: [string, number | null][] }
export type ChartSelection = { category?: string; seriesKey?: string; seriesName?: string }
export default function Chart({ label, points = [], series, kind = 'line', stacked = false, selected, onSelect }: {
  label: string; points?: [string, number | null][]; series?: Series[]; kind?: 'line' | 'bar'; stacked?: boolean
  selected?: Omit<ChartSelection, 'seriesName'>; onSelect?: (selection: ChartSelection) => void
}) {
  const element = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = element.current!
    const chart = init(node, undefined, { renderer: 'svg' })
    const groups = series ?? [{ name: label, points }]
    const axis = [...new Set(groups.flatMap(group => group.points.map(point => point[0])))].sort(
      (a, b) => a.localeCompare(b, undefined, { numeric: true }))
    chart.setOption({
      aria: { enabled: true },
      animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
      legend: groups.length > 1 ? { type: 'scroll', top: 0, left: 0, right: 0, itemWidth: 18, itemHeight: 10,
          itemGap: 14, textStyle: { color: '#f6eee8' }, inactiveColor: '#928277',
          selected: selected?.seriesKey ? Object.fromEntries(groups.map(group => [group.name, (group.key ?? group.name) === selected.seriesKey])) : undefined } : undefined,
      grid: { top: groups.length > 1 ? 40 : 20, bottom: 38, left: 42, right: 20, containLabel: false },
      xAxis: { type: 'category', data: axis, axisLabel: { color: '#c6b7ad', margin: 10, hideOverlap: true },
        axisTick: { alignWithLabel: true, margin: 6 } },
      yAxis: { type: 'value', axisLabel: { color: '#c6b7ad' }, splitLine: { lineStyle: { color: '#392e28' } } },
      tooltip: { trigger: 'axis', confine: true, renderMode: 'richText' },
      series: groups.map((group, i) => {
        const values = new Map(group.points)
        const groupKey = group.key ?? group.name
        const seriesDimmed = Boolean(selected?.seriesKey && groupKey !== selected.seriesKey)
        return { name: group.name, type: kind, stack: stacked ? 'observations' : undefined,
          data: axis.map(key => {
            const value = values.get(key) ?? null
            if (!selected || value === null) return value
            const matches = (!selected.category || key === selected.category) &&
              (!selected.seriesKey || groupKey === selected.seriesKey)
            return { value, itemStyle: { opacity: matches ? 1 : 0.18 } }
          }),
          itemStyle: { color: group.color ?? ['#f58a3a', '#7ca9d3', '#f5c27a', '#b6a1d8'][i % 4],
            opacity: seriesDimmed ? 0.25 : 1 },
          lineStyle: { width: 2, opacity: seriesDimmed ? 0.3 : 1 } }
      }),
    })
    const click = (params: ECElementEvent) => {
      if (!onSelect || params.seriesIndex === undefined || !params.name) return
      const group = groups[params.seriesIndex]
      onSelect({ category: params.name, seriesKey: group?.key ?? group?.name, seriesName: params.seriesName })
    }
    if (onSelect) chart.on('click', click)
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(node)
    return () => { observer.disconnect(); chart.dispose() }
  }, [label, points, series, kind, stacked, selected, onSelect])
  return <figure>
    <div ref={element} className="h-52 w-full" role="img" aria-label={label} />
    <details className="muted text-sm">
      <summary className="cursor-pointer">{label}</summary>
      <ul className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {(series ?? [{ name: label, points }]).flatMap(group => group.points.map(([month, value]) =>
          <li key={`${group.name}/${month}`}>{series && `${group.name} · `}{month}: {value ?? '—'}</li>))}
      </ul>
    </details>
  </figure>
}
