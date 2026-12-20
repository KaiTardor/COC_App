import { useEffect, useRef } from 'react'
import { init, use } from 'echarts/core'
import { ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { darkTooltip } from './Chart'
import { copy, fmt, percent } from './ui'
import type { Lang } from './ui'

use([ScatterChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer])

export type ScatterPoint = { name: string; tag: string; th: number | null; attacks: number; score: number; color: string }

export default function Scatter({ lang, title, metric, percentage, points, onSelect, sample }: {
  lang: Lang; title: string; metric: string; percentage: boolean; points: ScatterPoint[]; onSelect: (tag: string) => void; sample: string
}) {
  const element = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = element.current!
    const chart = init(node, undefined, { renderer: 'svg' })
    const observed = new Map<number | null, ScatterPoint[]>()
    for (const point of points) {
      const members = observed.get(point.th) ?? []
      members.push(point)
      observed.set(point.th, members)
    }
    const buckets = [...observed.entries()].sort(([a], [b]) => Number(b) - Number(a))
    const value = (score: number) => percentage ? percent(lang, score) : fmt(lang, score)
    const unknown = copy(lang, 'TH unavailable', 'TH no disponible')
    chart.setOption({
      animation: false,
      grid: { top: 52, left: 52, right: 23, bottom: 56 },
      legend: { type: 'scroll', top: 0, textStyle: { color: '#f6eee8' }, inactiveColor: '#928277' },
      xAxis: { type: 'value', name: sample, nameLocation: 'middle', nameGap: 32, nameTextStyle: { color: '#c6b7ad' },
        axisLabel: { color: '#c6b7ad', formatter: (count: number) => fmt(lang, count, 0) },
        splitLine: { lineStyle: { color: '#392e28' } } },
      yAxis: { type: 'value', max: percentage ? 100 : 3, name: metric, nameTextStyle: { color: '#c6b7ad' },
        axisLabel: { color: '#c6b7ad', formatter: value }, splitLine: { lineStyle: { color: '#392e28' } } },
      tooltip: { ...darkTooltip, trigger: 'item', formatter: (input: unknown) => {
        const { seriesIndex, dataIndex } = input as { seriesIndex: number; dataIndex: number }
        const point = buckets[seriesIndex]?.[1][dataIndex]
        if (!point) return ''
        return [point.name.replace(/[{}\r\n]/gu, ' '), point.th === null ? unknown : `TH ${point.th}`,
          `${sample}: ${fmt(lang, point.attacks)}`, `${metric}: ${value(point.score)}`].join('\n')
      } },
      series: buckets.map(([th, members]) => ({
        type: 'scatter', name: th === null ? unknown : `TH ${th}`, symbolSize: 10,
        itemStyle: { color: members[0].color }, data: members.map(point => [point.attacks, point.score]),
      })),
    })
    chart.on('click', event => {
      if (event.seriesIndex === undefined || event.dataIndex === undefined) return
      const point = buckets[event.seriesIndex]?.[1][event.dataIndex]
      if (point) onSelect(point.tag)
    })
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(node)
    return () => { observer.disconnect(); chart.dispose() }
  }, [lang, metric, percentage, points, onSelect, sample])
  return <div ref={element} className="h-64 w-full" role="img" aria-label={`${title} · ${copy(lang,
    'The player table below provides the same values and profile links.',
    'La tabla de jugadores ofrece los mismos valores y enlaces a los perfiles.')}`} />
}
