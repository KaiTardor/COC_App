import { Component, lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useNavigationType, useSearchParams } from 'react-router-dom'
import shield from '../../../app/static/clan-shield.svg'
import player from '../../../app/static/player-helm.svg'
import cup from '../../../app/static/league-cup.svg'
import ranks from '../../../app/static/ranking-bars.svg'
import logo from '../../../app/static/coc-analytics.svg'
import fontLicense from '../../../app/static/silkscreen-OFL.txt?url&no-inline'
import { connect } from './data'
import { ClanRequestDialog } from './ClanRequest'
import type { Row } from './data'
import { badgeUrl, Cards, copy, DataTable, Empty, entityUrl, favorites, fmt, forgetFavorite, LimitedList, linkedColumn, percent,
  readPreference, Status, useRecents, useResource, writePreference } from './ui'
import type { Lang, ViewProps } from './ui'
import './style.css'

const Entity = lazy(() => import('./Entity'))
const Rankings = lazy(() => import('./Rankings'))
const Coverage = lazy(() => import('./PublicSections').then(module => ({ default: module.Coverage })))
const Leagues = lazy(() => import('./PublicSections').then(module => ({ default: module.Leagues })))
const LeagueGroup = lazy(() => import('./PublicSections').then(module => ({ default: module.LeagueGroup })))
const About = lazy(() => import('./PublicSections').then(module => ({ default: module.About })))

const areas = [
  ['/clanes', 'Clans', 'Clanes', shield, 'clan'], ['/jugadores', 'Players', 'Jugadores', player, 'player'],
  ['/cwl', 'CWL Leagues', 'Ligas CWL', cup, 'cwl'], ['/rankings', 'Rankings', 'Rankings', ranks, 'rankings'],
] as const
type Preview = { month: string; latest: string; attack: number; defense: number; rows: Row[] }

class RouteBoundary extends Component<{ lang: Lang; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    return this.state.failed ? <Status lang={this.props.lang} error retry={() => window.location.reload()} />
      : this.props.children
  }
}

function Home({ snapshot, lang }: ViewProps) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const totals = useResource(signal => snapshot.global(signal), [snapshot])
  const { hash } = useLocation()
  const [params, setParams] = useSearchParams()
  const term = params.get('q') ?? ''
  const [input, setInput] = useState(term)
  const [recent, remember] = useRecents('home')
  const [saved, setSaved] = useState(favorites)
  const [loadedPreview, loadPreview] = useState(false)
  useEffect(() => setInput(term), [term])
  useEffect(() => {
    if (hash === '#search') document.getElementById('search')?.scrollIntoView()
  }, [hash])
  useEffect(() => {
    if (!totals.value) return
    // Keep rankings off the initial KPI waterfall.
    const timer = setTimeout(() => loadPreview(true), 500)
    return () => clearTimeout(timer)
  }, [totals.value])
  const allowed = Array.from(term.replace(/^#+/u, '')).length >= 2
  const active = allowed && input.trim() === term
  const hits = useResource(signal => active ? snapshot.search(term, signal) : Promise.resolve(null), [snapshot, term, active])
  const preview = useResource(signal => loadedPreview ? snapshot.view<Preview>('preview', null, signal)
    : Promise.resolve(null), [snapshot, loadedPreview])
  useEffect(() => {
    if (hits.value?.clan.length || hits.value?.player.length) remember(term)
  }, [hits.value, term])
  function setTerm(q: string) {
    setInput(q)
    const next = new URLSearchParams(params)
    if (q) next.set('q', q)
    else next.delete('q')
    setParams(next)
  }
  function submit(event: FormEvent) { event.preventDefault(); setTerm(input.trim()) }
  return <>
    <section>
      <h1>{t('Explore the war history', 'Consulta tus guerras')}</h1>
      <p className="muted mt-3">{t('Search for a clan or player to review their history, compare formats and study their attacks.',
        'Busca un clan o jugador para revisar su historial, comparar modalidades y estudiar sus ataques.')}</p>
      <form className="mt-6 flex flex-wrap items-end gap-2" id="search" onSubmit={submit} role="search">
        <label className="min-w-0 flex-1">{t('Name or tag', 'Nombre o tag')}
          <input value={input} onChange={event => setInput(event.target.value)} maxLength={80} placeholder={t('e.g. #2YLGR8P88', 'Ej. #2YLGR8P88')} />
        </label>
        <button type="submit">{t('Search', 'Buscar')}</button>
      </form>
      {!!recent.length && <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="muted text-sm">{t('Recent searches', 'Búsquedas recientes')}</span>
        {recent.map(item => <button className="subtle" key={item}
          onClick={() => setTerm(item)}>{item}</button>)}
      </div>}
    </section>
    {term && !allowed && <p role="status">{t('Enter at least two characters or a full tag.', 'Escribe al menos dos caracteres o un tag completo.')}</p>}
    {active && (hits.value ? <section data-testid="search-results" aria-label={t('Search', 'Buscar')} className="space-y-4">
      <p className="sr-only" data-testid="examined">{hits.value.examined}</p>
      <div className="grid gap-4 md:grid-cols-2">{(['clan', 'player'] as const).map(kind => <section key={kind} className="panel">
        <h2>{kind === 'clan' ? t('Clans', 'Clanes') : t('Players', 'Jugadores')}</h2>
        {hits.value![kind].length ? <ul className="result-list">{hits.value![kind].map(([tag, name, badge, level, count]) =>
          <li key={tag}><Link className="result" to={entityUrl(kind, tag)}><span className="flex items-center gap-2">
            {badgeUrl(badge) && <img className="h-7 w-7" src={badge!} alt="" />}
            <span><b>{name}</b><small className="muted block">{tag}</small>{level !== null && <em className="text-xs">{kind === 'player' ? 'TH' : 'Lv'} {level}</em>}</span>
          </span><span>{fmt(lang, count)}</span></Link></li>)}</ul> : <p className="muted">{t('No results', 'No hay resultados')}</p>}
      </section>)}</div>
    </section> : <Status lang={lang} error={hits.error} retry={hits.retry} />)}
    {!!saved.length && <section className="panel"><h2>{t('Favorites', 'Favoritos')}</h2><LimitedList items={saved.map(item =>
      <div className="flex items-center justify-between gap-2" key={`${item.kind}/${item.tag}`}>
        <Link className="result" to={entityUrl(item.kind, item.tag)}>{item.name} · {item.tag}</Link>
        <button className="subtle" onClick={() => setSaved(forgetFavorite(item))}>{t('Remove favorite', 'Quitar favorito')}</button>
      </div>)} more={n => t(`View ${n} more`, `Ver ${n} más`)} less={t('Show fewer favorites', 'Ver menos favoritos')} /></section>}
    <section><h2>{t('Explore the archive', 'Explora el histórico')}</h2>
      <div className="grid grid-cols-2 gap-3">{areas.map(([path, en, es, icon, identity]) => <Link className={`shortcut identity-${identity}`} to={path} key={path}>
        <span>{t(en, es)}</span><img src={icon} alt="" /></Link>)}</div>
    </section>
    {totals.value ? <Cards values={[
      [t('Clans', 'Clanes'), fmt(lang, totals.value.clans)], [t('Players', 'Jugadores'), fmt(lang, totals.value.players)],
      [t('Tracked wars', 'Guerras registradas'), fmt(lang, totals.value.total_wars)], [t('Recorded attacks', 'Ataques registrados'), fmt(lang, totals.value.attacks)],
    ]} /> : <Status lang={lang} error={totals.error} retry={totals.retry} />}
    {loadedPreview && <section aria-label={t('CWL ranking preview', 'Vista previa del ranking CWL')}>
      {preview.error ? <Status lang={lang} error retry={preview.retry} /> : preview.value ? <>
        <p className="muted">{preview.value.month.slice(0, 7)} · TH {preview.value.attack} ↔ TH {preview.value.defense}
          {preview.value.month.slice(0, 7) !== preview.value.latest && t(' · Latest season with eligible attacks', ' · Última temporada con muestra')}</p>
        <DataTable lang={lang} title={t('CWL ranking preview', 'En el radar · Ranking CWL')} rows={preview.value.rows} columns={[
          { key: 'position', title: t('Position', 'Posición') }, linkedColumn('player', t('Player', 'Jugador'), 'player', 'tag'),
          { key: 'triples', title: 'Triples (%)', render: row => percent(lang, Number(row.triples)) },
          { key: 'sample', title: t('Attacks', 'Ataques') },
        ]} />
        <Link to={`/rankings?modalidad=cwl&temporada=${preview.value.month.slice(0, 7)}&ataque=${preview.value.attack}&defensa=${preview.value.defense}`}>
          {t('See full ranking', 'Ver ranking completo')}</Link>
      </> : preview.identity ? <Empty lang={lang} message={t('No CWL matchups meet the minimum.', 'No hay cruces CWL con muestra mínima.')} />
        : <Status lang={lang} />}
    </section>}
    <div className="flex flex-wrap gap-3">
      <Link to="/estadisticas">{t('Coverage', 'Cobertura')}</Link>
      <Link to="/proyecto#metodologia">{t('Methodology', 'Metodología')}</Link>
      <Link to="/proyecto#limitaciones">{t('Limitations', 'Limitaciones')}</Link>
      <Link to="/proyecto#aviso-legal">{t('Legal notice', 'Aviso legal')}</Link>
    </div>
  </>
}

function preferredLanguage(request: string | null): Lang {
  const requested = request?.toLowerCase()
  if (requested === 'en' || requested === 'es') return requested
  try { return localStorage.getItem('clanreport.locale') === 'en' ? 'en' : 'es' } catch { return 'es' }
}

function App() {
  const location = useLocation()
  const navigationType = useNavigationType()
  const [params, setParams] = useSearchParams()
  const [lang, setLang] = useState<Lang>(() => preferredLanguage(params.get('lang')))
  const [menu, setMenu] = useState(false)
  const [collapsed, setCollapsed] = useState(() => readPreference('clanreport.sidebar-collapsed', false))
  const scroll = useRef(new Map<string, number>())
  const previousPath = useRef(location.pathname)
  const [profiles, setProfiles] = useState(() =>
    readPreference<Record<string, string>>('clanreport.sidebar-profiles', {}, sessionStorage))
  const t = (en: string, es: string) => copy(lang, en, es)
  const connection = useResource(connect, [])
  const snapshot = connection.value
  const dev = document.documentElement.dataset.environment === 'dev'
  useEffect(() => {
    const requested = new URLSearchParams(location.search).get('lang')?.toLowerCase()
    if (requested === 'es' || requested === 'en') setLang(requested)
  }, [location.search])
  useEffect(() => {
    document.documentElement.lang = lang
    try { localStorage.setItem('clanreport.locale', lang) } catch { /* Locale remains available for this visit. */ }
  }, [lang])
  useEffect(() => {
    const previous = window.history.scrollRestoration
    window.history.scrollRestoration = 'manual'
    return () => { window.history.scrollRestoration = previous }
  }, [])
  useEffect(() => {
    setMenu(false)
  }, [location.pathname])
  useEffect(() => {
    const kind = location.pathname.startsWith('/clan/') ? 'clan'
      : location.pathname.startsWith('/player/') ? 'player'
        : location.pathname === '/clanes' && params.has('tag') ? 'clan'
          : location.pathname === '/jugadores' && params.has('tag') ? 'player' : null
    if (!kind) return
    const destination = location.pathname + location.search
    const next = { ...readPreference<Record<string, string>>('clanreport.sidebar-profiles', {}, sessionStorage),
      [kind]: destination }
    writePreference('clanreport.sidebar-profiles', next, sessionStorage)
    setProfiles(next)
  }, [location.pathname, location.search])
  useLayoutEffect(() => {
    const changedPath = previousPath.current !== location.pathname
    previousPath.current = location.pathname
    const entry = typeof location.state?.restoreEntry === 'string' ? location.state.restoreEntry : location.key
    const desired = navigationType === 'POP' || entry !== location.key ? scroll.current.get(entry) : undefined
    let restoring = desired !== undefined && !location.hash
    const remember = () => { if (!restoring) scroll.current.set(location.key, window.scrollY) }
    const resize = new ResizeObserver(() => {
      if (!restoring) return
      window.scrollTo(0, desired!)
      if (Math.abs(window.scrollY - desired!) < 2) { restoring = false; resize.disconnect(); remember() }
    })
    const interrupt = () => { restoring = false; resize.disconnect(); remember() }
    if (restoring) resize.observe(document.getElementById('content')!)
    else if (navigationType === 'PUSH' && changedPath && !location.hash) window.scrollTo(0, 0)
    if (!restoring) remember()
    window.addEventListener('scroll', remember, { passive: true })
    window.addEventListener('wheel', interrupt, { passive: true })
    window.addEventListener('touchstart', interrupt, { passive: true })
    document.addEventListener('click', remember, true)
    return () => {
      resize.disconnect()
      window.removeEventListener('scroll', remember)
      window.removeEventListener('wheel', interrupt)
      window.removeEventListener('touchstart', interrupt)
      document.removeEventListener('click', remember, true)
    }
  }, [location.key, location.pathname, location.hash, location.state, navigationType])
  function changeLanguage(nextLang: Lang) {
    setLang(nextLang)
    if (params.has('lang')) {
      const next = new URLSearchParams(params)
      next.set('lang', nextLang)
      setParams(next, { replace: true, state: location.state })
    }
  }
  function area(index: number) {
    const [path, en, es, , identity] = areas[index]
    const matchesProfile = (identity === 'clan' || identity === 'player') && location.pathname.startsWith(`/${identity}/`)
    const label = t(en, es)
    const remembered = profiles[identity]
    if (!matchesProfile && location.pathname !== path && remembered &&
      (remembered.startsWith(`/${identity}/`) || remembered.startsWith(`${path}?`))) {
      const target = new URL(remembered, window.location.origin)
      if (target.searchParams.has('lang')) target.searchParams.set('lang', lang)
      return <NavLink className={`identity-${identity}`} to={target.pathname + target.search}>{label}</NavLink>
    }
    return matchesProfile ? <Link className={`identity-${identity}`} to={path} aria-current="location">{label}</Link>
      : <NavLink className={`identity-${identity}`} to={path}>{label}</NavLink>
  }
  const sidebarAction = collapsed ? t('Expand sidebar', 'Expandir menú lateral') : t('Collapse sidebar', 'Contraer menú lateral')
  return <div className={`app-layout${collapsed ? ' sidebar-collapsed' : ''}`}>
    <a className="skip" href="#content">{t('Skip to content', 'Ir al contenido')}</a>
    <header className="sidebar">
      <div className="brand-row"><Link to="/" className="brand"><img src={logo} alt="ClanReport" width="146" height="32" /></Link>
        <button type="button" className="icon-action sidebar-toggle" aria-label={sidebarAction} data-label={sidebarAction}
          aria-expanded={!collapsed} aria-controls="sidebar-menu" onClick={() => {
            setCollapsed(!collapsed); writePreference('clanreport.sidebar-collapsed', !collapsed)
          }}>{collapsed ? '›' : '‹'}</button>
        <button type="button" className="subtle menu-toggle" aria-expanded={menu} aria-controls="sidebar-menu"
          onClick={() => setMenu(!menu)}>{t('Menu', 'Menú')}</button></div>
      <div className={`sidebar-menu${menu ? ' open' : ''}`} id="sidebar-menu">
        <nav className="side-nav" aria-label={t('Main', 'Principal')}>
          <p>{t('Main', 'Principal')}</p>
          <NavLink to="/" end>{t('Home', 'Inicio')}</NavLink>{area(0)}{area(1)}
          <p>{t('Explore', 'Explorar')}</p>{area(2)}{area(3)}
          <p>{t('Information', 'Información')}</p>
          <NavLink to="/proyecto">{t('Project', 'Sobre el proyecto')}</NavLink>
          <NavLink to="/estadisticas">{t('Coverage', 'Cobertura de datos')}</NavLink>
        </nav>
        <div className="languages" aria-label={t('Language', 'Idioma')}>
          {(['es', 'en'] as const).map(value => <button className="subtle" key={value} type="button"
            aria-pressed={lang === value} aria-label={value === 'es' ? 'Español' : 'English'}
            onClick={() => changeLanguage(value)}>{value.toUpperCase()}</button>)}
        </div>
      </div>
    </header>
    <main className="shell space-y-5" id="content">
      {dev && <aside className="dev-banner">{t('DEV · Experimental preview', 'DEV · Vista previa experimental')}</aside>}
      {!snapshot ? <Status lang={lang} error={connection.error} retry={connection.retry} /> : <>
        <RouteBoundary key={location.pathname} lang={lang}><Suspense fallback={<Status lang={lang} />}><Routes key={snapshot.id}>
          <Route path="/" element={<Home snapshot={snapshot} lang={lang} />} />
          {['/clan/:tag', '/clanes'].map(path => <Route key={path} path={path} element={<Entity snapshot={snapshot} lang={lang} kind="clan" />} />)}
          {['/player/:tag', '/jugadores'].map(path => <Route key={path} path={path} element={<Entity snapshot={snapshot} lang={lang} kind="player" />} />)}
          <Route path="/rankings" element={<Rankings snapshot={snapshot} lang={lang} />} />
          <Route path="/cwl" element={<Leagues snapshot={snapshot} lang={lang} />} />
          <Route path="/cwl/grupo/:group" element={<LeagueGroup snapshot={snapshot} lang={lang} />} />
          {['/estadisticas', '/guerras'].map(path => <Route key={path} path={path} element={<Coverage snapshot={snapshot} lang={lang} />} />)}
          <Route path="/proyecto" element={<About snapshot={snapshot} lang={lang} />} />
          <Route path="*" element={<p className="panel">{t('No results', 'No hay resultados')} · <Link to="/">{t('Home', 'Inicio')}</Link></p>} />
        </Routes></Suspense></RouteBoundary>
        <footer className="site-footer muted flex flex-wrap items-center justify-between gap-3 pt-4 text-sm">
          <div>{t('Published data', 'Datos publicados')}: <time dateTime={snapshot.date}>
            {new Date(snapshot.date).toLocaleString(lang, { timeZone: 'UTC' })} UTC</time>
            <span className="block" data-testid="snapshot">{snapshot.id} · {t('Snapshot age', 'Antigüedad de los datos')}: {Math.max(0,
              Math.floor((Date.now() - Date.parse(snapshot.date)) / 3_600_000))} h</span></div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="subtle" onClick={connection.retry}>{t('Check for updates', 'Buscar actualizaciones')}</button>
            {dev && <ClanRequestDialog lang={lang} />}
          </div>
          <p className="w-full">{t('ClanReport is an unofficial fan project.', 'ClanReport es un proyecto independiente y no oficial.')}{' '}
            <Link to="/proyecto#aviso-legal">{t('Fan content policy', 'Política de contenido de fans')}</Link>{' · '}
            <a href={fontLicense}>{t('Font license', 'Licencia tipográfica')}</a></p>
        </footer>
      </>}
    </main>
  </div>
}

createRoot(document.getElementById('root')!).render(<BrowserRouter><App /></BrowserRouter>)
