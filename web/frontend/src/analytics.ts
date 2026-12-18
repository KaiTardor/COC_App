import type { Row } from './data'

export function number(value: Row[string]): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

export function sum(rows: Row[], field: string): number | null {
  let total: number | null = null
  for (const row of rows) {
    const value = number(row[field])
    if (value !== null) total = (total ?? 0) + value
  }
  return total
}

export function ratio(numerator: number | null, denominator: number | null, scale = 1) {
  return numerator !== null && denominator !== null && denominator > 0 ? scale * numerator / denominator : null
}

export function selectRows(rows: Row[], month: string, mode: string) {
  return rows.filter(row => (!month || String(row.month).slice(0, 7) === month) && (!mode || row.war_type === mode))
}

export function group(rows: Row[], keys: string[], map: (rows: Row[]) => Row): Row[] {
  const grouped = new Map<string, Row[]>()
  for (const row of rows) {
    const key = JSON.stringify(keys.map(field => row[field] ?? null))
    const bucket = grouped.get(key)
    if (bucket) bucket.push(row)
    else grouped.set(key, [row])
  }
  return Array.from(grouped.values(), bucket => ({
    ...Object.fromEntries(keys.map(key => [key, bucket[0][key] ?? null])), ...map(bucket),
  }))
}

export function usage(rows: Row[]) {
  const eligible = rows.filter(row => number(row.attacks_used) !== null && number(row.attacks_available) !== null)
  const used = sum(eligible, 'attacks_used')
  const available = sum(eligible, 'attacks_available')
  return { used, available, usage: ratio(used, available, 100) }
}

export function clanSummary(rows: Row[]) {
  const wins = rows.filter(row => row.result === 'win').length
  const losses = rows.filter(row => row.result === 'lose').length
  const ties = rows.filter(row => row.result === 'tie').length
  const sample = wins + losses + ties
  return { wars: rows.length, wins, losses, ties, sample,
    rate: ratio(wins, sample, 100), drawRate: ratio(ties, sample, 100),
    unbeaten: ratio(wins + ties, sample, 100), ...usage(rows) }
}

export function playerSummary(rows: Row[]) {
  const scored = sum(rows, 'scored_attacks')
  const triples = sum(rows, 'triples')
  return { wars: rows.length, scored, triples, average: ratio(sum(rows, 'attack_stars'), scored),
    rate: ratio(triples, scored, 100), ...usage(rows) }
}

export function attackStats(rows: Row[]) {
  const scored = rows.filter(row => number(row.stars) !== null)
  const attacks = sum(rows, 'attacks') ?? 0
  const sample = sum(scored, 'attacks') ?? 0
  const stars = scored.reduce((total, row) => total + Number(row.stars) * Number(row.attacks), 0)
  const triples = sum(scored.filter(row => row.stars === 3), 'attacks') ?? 0
  const measured = sum(rows, 'attacks_with_destruction') ?? 0
  return { attacks, sample, measured, stars, triples, average: ratio(stars, sample),
    rate: ratio(triples, sample, 100), destruction: ratio(sum(rows, 'destruction_sum'), measured) }
}

export function defenseStats(rows: Row[]) {
  const sample = sum(rows, 'scored')
  const measured = sum(rows, 'measured')
  return { attacks: sum(rows, 'attacks'), sample, measured,
    average: ratio(sum(rows, 'stars_sum'), sample), rate: ratio(sum(rows, 'triples'), sample, 100),
    destruction: ratio(sum(rows, 'destruction_sum'), measured),
  }
}
export function roster(rows: Row[]) {
  return group(rows, ['tag', 'player', 'observed_th'], members => {
    const stars = sum(members, 'stars')
    const sample = sum(members, 'sample')
    return { stars, sample, avg_stars: ratio(stars, sample), triple_rate: ratio(sum(members, 'triples'), sample, 100),
      participations: sum(members, 'participations'),
      used: sum(members, 'attacks_used'), available: sum(members, 'attacks_available'),
      usage: ratio(sum(members, 'eligible_used'), sum(members, 'eligible_available'), 100),
      destruction: ratio(sum(members, 'destruction_sum'), sum(members, 'measured')) }
  }).sort((a, b) => Number(a.stars === null) - Number(b.stars === null)
    || Number(b.stars) - Number(a.stars) || Number(a.sample === null) - Number(b.sample === null)
    || Number(b.sample) - Number(a.sample) || (String(a.tag) < String(b.tag) ? -1 : String(a.tag) > String(b.tag) ? 1 : 0)
  )
}

export function benchmark(rows: Row[]) {
  return group(rows, ['war_type'], cells => {
    const matched = sum(cells, 'matched') ?? 0
    return { total: sum(cells, 'total'), matched, peers: sum(cells, 'peers'),
      player_rate: matched >= 5 ? ratio(sum(cells, 'own_triples'), matched, 100) : null,
      peer_rate: matched >= 5 ? ratio(sum(cells, 'peer_triples'), matched, 100) : null }
  })
}
