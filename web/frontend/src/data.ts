/** Static v2 client. A client instance never switches snapshot mid-request. */
export type Kind = 'clan' | 'player'
export type Cell = string | number | boolean | null
export type Row = Record<string, Cell>
export type SearchHit = [tag: string, name: string, badge: string | null, level: number | null, wars: number]
type LexRow = [...SearchHit, string | null]
export type ProfileSummary = [wars: number, numerator: number, denominator: number,
  successes: number, measured: number, timeline: [string, number][]]
export type ClanHeader = [id: string, name: string | null, badge: string | null, level: number | null,
  published: boolean, summary: ProfileSummary | null]
export type PlayerHeader = [id: string, name: string | null, level: number | null, summary: ProfileSummary | null]
type Ladder = Record<string, string>
type RankingKind = { aliases: string; cold: string; hot: string }
type SearchLayout = {
  tag: string; tagAlphabet: string; tagLengths: number[]; lex: string
  short: string; grams: string; counts: string; count: number
}
type RankLayout = Record<Kind, RankingKind> & { selectors: string; scopes: string }
type Manifest = {
  snapshot_id: string; format_version: 2; published_at_utc: string; global: string; coverage: string
  case: string; search: Record<Kind, SearchLayout>; profiles: Record<string, string>
  ranking: RankLayout; history_fields: Record<string, string[]>; ranking_fields: Record<Kind, string[]>
  public_views?: Record<string, [string, 0 | 1 | 2, string[]?]>
  search_highlights?: Record<string, string>
}
type Pointer = { snapshot_id: string; format_version: number; sha256: string }
export type Global = Record<'clans' | 'players' | 'cwl_wars' | 'normal_wars' | 'total_wars' | 'attacks', number>
export type Scopes = [Record<string, Record<string, string[]>>, Record<string, string[]>, Record<string, string>?,
  Record<string, Record<string, number>>?]
export type RankFilter = {
  kind: Kind; month: string; mode: string; division: string; metric: string
  minimum: number; pair: string
}

const hashPattern = /^[0-9a-f]{64}$/
const idPattern = /^\d{8}T\d{6}Z-[a-f0-9]{8}$/
const encoder = new TextEncoder()
const decoder = new TextDecoder('utf-8', { fatal: true })
const hex = (bytes: Uint8Array) => Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
const fingerprint = async (input: BufferSource) => hex(new Uint8Array(await crypto.subtle.digest('SHA-256', input)))
const keyHash = (key: string) => fingerprint(encoder.encode(key))
const slot = (hash: string, count: number) => Number.parseInt(hash.slice(0, 8), 16) % count
const records = (fields: string[], rows: Cell[][]): Row[] =>
  rows.map(row => Object.fromEntries(fields.map((field, i) => [field, row[i]])))
const own = <T>(record: Record<string, T>, key: string): T | undefined =>
  Object.hasOwn(record, key) ? record[key] : undefined

async function readJson<T>(url: string, signal?: AbortSignal, digest?: string, revalidate = false): Promise<T> {
  let bytes: ArrayBuffer
  for (let attempt = 0; ; attempt += 1) {
    try {
      const response = await fetch(url, { signal, cache: revalidate ? 'no-cache' : 'default' })
      if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
        throw new Error('Missing or invalid data asset')
      }
      bytes = await response.arrayBuffer()
      break
    } catch (error) {
      signal?.throwIfAborted()
      // Fetch rejects with TypeError for an interrupted connection. Retries
      // are bounded and apply only to these idempotent reads, never to a 404
      // or a checksum mismatch. Keep the same URL and snapshot throughout.
      if (!(error instanceof TypeError) || attempt >= 2) throw error
      performance.mark('clanreport:data-retry', { detail: { path: url, retry: attempt + 1 } })
      await new Promise(resolve => setTimeout(resolve, (attempt + 1) * 120 + Math.random() * 80))
      signal?.throwIfAborted()
    }
  }
  if (digest && await fingerprint(bytes) !== digest) throw new Error('Corrupt data asset')
  signal?.throwIfAborted()
  return JSON.parse(decoder.decode(bytes)) as T
}

export async function connect(signal?: AbortSignal): Promise<Snapshot> {
  const pointer = await readJson<Pointer>('/current.json', signal, undefined, true)
  if (pointer.format_version !== 2 || !idPattern.test(pointer.snapshot_id) || !hashPattern.test(pointer.sha256)) {
    throw new Error('Unsupported publication')
  }
  const manifest = await readJson<Manifest>(`/versions/${pointer.snapshot_id}.json`, signal, pointer.sha256, true)
  if (manifest.snapshot_id !== pointer.snapshot_id || manifest.format_version !== 2 ||
      !Number.isFinite(Date.parse(manifest.published_at_utc))) throw new Error('Inconsistent publication')
  return new Snapshot(manifest)
}

export function rankCandidates(kind: Kind, metric: string, minimum: number, fields: string[], candidates: Cell[][], limit = 100): Row[] {
  const value = kind === 'player' ? metric : metric === 'wins' ? 'win_rate' : 'usage'
  const sample = kind === 'player' ? 'sample' : metric === 'wins' ? 'wars_with_result' : 'wars_with_attacks'
  const tag = kind === 'player' ? 'tag' : 'clan_tag'
  const sorted = records(fields, candidates).filter(row => Number(row[sample]) >= minimum)
  sorted.sort((a, b) => {
    if (a[value] === null && b[value] !== null) return 1
    if (b[value] === null && a[value] !== null) return -1
    return Number(b[value]) - Number(a[value]) || Number(b[sample]) - Number(a[sample]) ||
      (String(a[tag]) < String(b[tag]) ? -1 : String(a[tag]) > String(b[tag]) ? 1 : 0)
  })
  let position = 0
  return sorted.slice(0, limit).map((row, i) => {
    if (i === 0 || row[value] !== sorted[i - 1][value]) position = i + 1
    return { ...row, position, sample: row[sample] }
  })
}

export class Snapshot {
  private cache = new Map<string, unknown>()
  private pending = new Map<string, { controller: AbortController; result: Promise<unknown>; readers: number }>()
  constructor(private manifest: Manifest) {}
  get id() { return this.manifest.snapshot_id }
  get date() { return this.manifest.published_at_utc }

  private async blob<T>(hash: string, signal?: AbortSignal): Promise<T> {
    signal?.throwIfAborted()
    if (!hashPattern.test(hash)) throw new Error('Invalid asset reference')
    if (this.cache.has(hash)) {
      const cached = this.cache.get(hash) as T
      this.cache.delete(hash)
      this.cache.set(hash, cached)
      return cached
    }
    let active = this.pending.get(hash)
    if (!active) {
      const controller = new AbortController()
      const result = readJson<T>(`/blobs/${hash}.json`, controller.signal, hash).then(data => {
        controller.signal.throwIfAborted()
        if (this.cache.size >= 96) this.cache.delete(this.cache.keys().next().value!)
        this.cache.set(hash, data)
        return data
      }).finally(() => {
        if (this.pending.get(hash)?.controller === controller) this.pending.delete(hash)
      })
      active = { controller, result, readers: 0 }
      this.pending.set(hash, active)
    }

    const request = active
    request.readers += 1
    return new Promise<T>((resolve, reject) => {
      let joined = true
      const finish = () => {
        if (!joined) return false
        joined = false
        signal?.removeEventListener('abort', abort)
        request.readers -= 1
        return true
      }
      const abort = () => {
        if (!finish()) return
        reject(signal?.reason)
        if (!request.readers && this.pending.get(hash) === request) {
          this.pending.delete(hash)
          request.controller.abort()
        }
      }
      signal?.addEventListener('abort', abort, { once: true })
      request.result.then(value => { if (finish()) resolve(value as T) }, error => { if (finish()) reject(error) })
      if (signal?.aborted) abort()
    })
  }

  private async bucket<T>(directory: string, key: string, signal?: AbortSignal) {
    const [paths, hash] = await Promise.all([this.blob<string[]>(directory, signal), keyHash(key)])
    return this.blob<Record<string, T>>(paths[slot(hash, paths.length)], signal)
  }

  private async adaptive<T>(directory: string, hash: string, signal?: AbortSignal, paged = false) {
    const bits = Array.from(hash, digit => Number.parseInt(digit, 16).toString(2).padStart(4, '0')).join('')
    const paths = paged ? await this.blob<Ladder>(
      (await this.blob<string[]>(directory, signal))[Number.parseInt(bits.slice(0, 5), 2)], signal)
      : await this.blob<Ladder>(directory, signal)
    for (let length = 0; length <= bits.length; length += 1) {
      const address = own(paths, bits.slice(0, length))
      if (address) return this.blob<T>(address, signal)
    }
  }

  global(signal?: AbortSignal) { return this.blob<Global>(this.manifest.global, signal) }
  scopes(signal?: AbortSignal) { return this.blob<Scopes>(this.manifest.ranking.scopes, signal) }
  coverage<T>(signal?: AbortSignal) { return this.blob<T>(this.manifest.coverage, signal) }

  async view<T>(name: string, key: string | null, signal?: AbortSignal): Promise<T | undefined> {
    const layout = this.manifest.public_views?.[name]
    if (!layout) return undefined
    if (layout[1] === 0) return this.blob<T>(layout[0], signal)
    if (key === null) throw new Error('Public view key required')
    if (layout[1] === 2) {
      const block = await this.adaptive<Record<string, T | Cell[][]>>(layout[0], await keyHash(key), signal)
      const value = block && own(block, key)
      return (layout[2] && value ? records(layout[2], value as Cell[][]) : value) as T | undefined
    }
    return own(await this.bucket<T>(layout[0], key, signal), key)
  }

  private async searchKind(kind: Kind, term: string, lower: string, tag: string, signal?: AbortSignal) {
    const config = this.manifest.search[kind]
    const route = () => this.blob<string[]>(config.lex, signal)
    const pageFor = async (directory: string[], page: number, groups: Map<number, Promise<string[]>>) => {
      const group = Math.floor(page / 64)
      if (!groups.has(group)) groups.set(group, this.blob<string[]>(directory[group], signal))
      return this.blob<LexRow[]>((await groups.get(group)!)[page % 64], signal)
    }
    const lex = async (ids: number[]) => {
      if (!ids.length) return []
      const directory = await route()
      const pages = new Map<number, Promise<LexRow[]>>()
      const groups = new Map<number, Promise<string[]>>()
      return Promise.all(ids.map(async id => {
        const page = Math.floor(id / 512)
        if (!pages.has(page)) pages.set(page, pageFor(directory, page, groups))
        const [tag, name, badge, level, wars] = (await pages.get(page)!)[id % 512]
        return [tag, name, badge, level, wars] as SearchHit
      }))
    }
    const exactTag = (async () => {
      const chars = Array.from(tag)
      if (!config.tagLengths.includes(chars.length) || chars.some(char => !config.tagAlphabet.includes(char))) {
        return undefined
      }
      return own(await this.bucket<number>(config.tag, tag, signal), tag)
    })()
    const candidates = (async (): Promise<{ ids: number[]; hits: SearchHit[]; examined: number }> => {
      if (term.startsWith('#')) return { ids: [], hits: [], examined: 0 }
      const chars = Array.from(lower)
      if (chars.length === 0) {
        const directory = await route()
        const ids = []
        const groups = new Map<number, Promise<string[]>>()
        for (let page = 0; page < Math.ceil(config.count / 512); page += 1) {
          const rows = await pageFor(directory, page, groups)
          for (const [index, row] of rows.entries()) {
            if (row[5] !== null) ids.push(page * 512 + index)
            if (ids.length === 16) return { ids, hits: [], examined: page * 512 + index + 1 }
          }
        }
        return { ids, hits: [], examined: config.count }
      }
      if (chars.length <= 3) {
        const block = await this.adaptive<[Record<string, number[]>, SearchHit[]]>(
          config.short, await keyHash(lower), signal, true)
        const hits = block ? (own(block[0], lower) ?? []).map(i => block[1][i]) : []
        return { ids: [], hits, examined: hits.length }
      }
      const grams = Array.from(new Set(chars.slice(2).map((_, i) => chars.slice(i, i + 3).join(''))))
      const directory = await this.blob<string[]>(config.counts, signal)
      const countBlocks = new Map<number, Promise<string>>()
      const options = await Promise.all(grams.map(async gram => {
        const hash = await keyHash(gram)
        const index = slot(hash, directory.length * 4096)
        const page = Math.floor(index / 4096)
        if (!countBlocks.has(page)) {
          countBlocks.set(page, this.blob<string>(directory[page], signal).then(atob))
        }
        return { gram, hash, count: (await countBlocks.get(page)!).charCodeAt(index % 4096) }
      }))
      const best = options.reduce((a, b) => b.count < a.count ? b : a)
      if (!best.count) return { ids: [], hits: [], examined: 0 }
      const block = await this.adaptive<Record<string, [string, number[]][]>>(config.grams, best.hash, signal, true)
      const postings = block ? own(block, best.gram) ?? [] : []
      const matching = postings.filter(([name]) => name.includes(lower))
      matching.sort((a, b) => Number(b[0] === lower) - Number(a[0] === lower))
      return { ids: matching.flatMap(([, ids]) => ids).slice(0, 16), hits: [], examined: postings.length }
    })()
    const [exact, found] = await Promise.all([exactTag, candidates])
    const ids = (exact === undefined ? found.ids : [exact, ...found.ids.filter(id => id !== exact)]).slice(0, 15)
    const rows = [...await lex(ids), ...found.hits]
    const unique = new Map<string, SearchHit>()
    for (const row of rows) if (!unique.has(row[0])) unique.set(row[0], row)
    return { rows: Array.from(unique.values()).slice(0, 15), examined: found.examined }
  }

  async search(term: string, signal?: AbortSignal) {
    const tagTerm = term.replace(/^#+/u, '')
    let lower: string
    let tag: string
    // DuckDB and JS agree on ASCII casing; defer the Unicode asset otherwise.
    if (/^[\x00-\x7f]*$/u.test(term)) {
      lower = term.toLowerCase()
      tag = '#' + tagTerm.toUpperCase()
      const highlight = this.manifest.search_highlights && own(this.manifest.search_highlights, lower)
      if (highlight) return { ...await this.blob<Record<Kind, SearchHit[]>>(highlight, signal), examined: 0 }
    } else {
      const [low, high] = await this.blob<[Record<string, string>, Record<string, string>]>(this.manifest.case, signal)
      lower = Array.from(term, char => own(low, char) ?? char).join('')
      tag = '#' + Array.from(tagTerm, char => own(high, char) ?? char).join('')
    }
    const [clans, players] = await Promise.all([
      this.searchKind('clan', term, lower, tag, signal), this.searchKind('player', term, lower, tag, signal),
    ])
    return { clan: clans.rows, player: players.rows, examined: clans.examined + players.examined }
  }

  async header(kind: Kind, tag: string, signal?: AbortSignal) {
    return own(await this.bucket<ClanHeader | PlayerHeader>(this.manifest.profiles[`profile/${kind}`], tag, signal), tag)
  }

  async history(dataset: Kind | 'player_attacks', tag: string, signal?: AbortSignal) {
    const offset = this.manifest.profiles[`history/${dataset}`]
    return records(this.manifest.history_fields[dataset], own(await this.bucket<Cell[][]>(offset, tag, signal), tag) ?? [])
  }

  async pairs(filter: RankFilter, signal?: AbortSignal) {
    const key = [filter.month, filter.mode, filter.division, filter.metric === 'destruction' ? 'True' : 'False'].join('/')
    const bucket = await this.bucket<Record<string, [number, number][]>>(this.manifest.ranking.selectors, key, signal)
    return Object.entries(own(bucket, key) ?? {}).map(([pair, hist]) => {
      const eligible = hist.filter(([sample]) => sample >= filter.minimum)
      return { pair, players: eligible.reduce((n, [, count]) => n + count, 0),
        attacks: eligible.reduce((n, [sample, count]) => n + sample * count, 0) }
    }).filter(row => row.players > 0).sort((a, b) => {
      const [a1, a2] = a.pair.split('/').map(Number)
      const [b1, b2] = b.pair.split('/').map(Number)
      return b.players - a.players || b.attacks - a.attacks || b1 - a1 || b2 - a2
    }).map(row => row.pair)
  }

  async ranking(filter: RankFilter, signal?: AbortSignal, limit = 100) {
    const layout = this.manifest.ranking[filter.kind]
    const fields = this.manifest.ranking_fields[filter.kind]
    const minimum = filter.minimum
    if (!Number.isInteger(minimum) || minimum < 5 || minimum > 100) throw new Error('Invalid ranking minimum')
    let key = [filter.month, filter.division].join('/')
    if (filter.kind === 'player') {
      key = [filter.month, filter.mode, filter.division, filter.pair, filter.metric === 'destruction' ? 'True' : 'False'].join('/')
      if (filter.metric === 'destruction' && (await this.blob<string[]>(layout.aliases, signal)).includes(key)) {
        key = key.slice(0, -4) + 'False'
      }
    }
    const hot = own(await this.blob<Ladder>(layout.hot, signal), `${key}/${filter.metric}`)
    if (hot) {
      const variants = await this.blob<Record<string, Cell[][]>>(hot, signal)
      const selected = Math.max(...Object.keys(variants).map(Number).filter(x => x <= minimum))
      return records(['position', 'sample', ...fields], variants[selected] ?? [])
    }
    const block = await this.adaptive<Record<string, Cell[][]>>(layout.cold, await keyHash(key), signal)
    return rankCandidates(filter.kind, filter.metric, minimum, fields, block ? own(block, key) ?? [] : [], limit)
  }
}
