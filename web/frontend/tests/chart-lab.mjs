import { chromium, devices } from 'playwright'
import { createRequire } from 'node:module'
import { readFile } from 'node:fs/promises'
import { gzipSync } from 'node:zlib'

const require = createRequire(import.meta.url)
const [plotlyPath, echartsChunk] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CLAN_CHROMIUM || undefined })
try {
  const results = []
  for (const [label, path, sizePath] of [
    ['ECharts', require.resolve('echarts/dist/echarts.min.js'), echartsChunk],
    ['Plotly.js Basic', plotlyPath, plotlyPath],
  ]) {
    const page = await browser.newPage({ ...devices['Pixel 7'] })
    await page.setContent('<meta name="viewport" content="width=device-width, initial-scale=1"><div id="chart" style="width: 100%; height: 220px"></div>')
    await page.addScriptTag({ path })
    const result = await page.evaluate(async label => {
      const target = document.querySelector('#chart')
      const x = ['Sep', 'Oct', 'Nov', 'Dec']
      const y = [21, 53, 38, 14]
      const start = performance.now()
      if (label === 'ECharts') {
        const chart = window.echarts.init(target, null, { renderer: 'svg' })
        chart.setOption({ aria: { enabled: true }, animation: false,
          xAxis: { type: 'category', data: x }, yAxis: { type: 'value' },
          series: [{ name: 'Wars', type: 'line', data: y }], tooltip: { trigger: 'axis' } })
        chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: 1 })
      } else {
        await window.Plotly.newPlot(target, [{ x, y, type: 'scatter', mode: 'lines+markers', name: 'Wars' }],
          { height: 220, margin: { t: 20, b: 35, l: 42, r: 12 } }, { responsive: true, displayModeBar: false })
        window.Plotly.Fx.hover(target, [{ curveNumber: 0, pointNumber: 1 }])
      }
      await new Promise(resolve => requestAnimationFrame(resolve))
      return { renderMs: performance.now() - start, viewport: innerWidth, scrollWidth: document.body.scrollWidth,
        ariaLabels: target.querySelectorAll('[aria-label]').length + Number(target.hasAttribute('aria-label')),
        tooltipReportsValue: target.textContent.includes('53') }
    }, label)
    await page.touchscreen.tap(200, 125)
    const bytes = await readFile(sizePath)
    results.push({ engine: label, raw: bytes.length, gzip: gzipSync(bytes, { level: 6 }).length, ...result })
    await page.close()
  }
  console.log(JSON.stringify(results, null, 2))
} finally {
  await browser.close()
}
