/// <reference types="vite/client" />

import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { copy } from './ui'
import type { Lang } from './ui'

type Turnstile = {
  render: (node: HTMLElement, options: {
    sitekey: string; language: Lang; action: string; size: 'flexible'; callback: (token: string) => void
    'expired-callback': () => void; 'error-callback': () => void
  }) => string
  remove: (id: string) => void
  reset: (id: string) => void
}

const endpoint: string | undefined = import.meta.env.VITE_CLANREQUEST_URL
const siteKey: string | undefined = import.meta.env.VITE_TURNSTILE_SITE_KEY
let script: Promise<Turnstile> | undefined

function loadTurnstile() {
  const browser = window as Window & { turnstile?: Turnstile }
  if (browser.turnstile) return Promise.resolve(browser.turnstile)
  script ??= new Promise<Turnstile>((resolve, reject) => {
    const node = document.createElement('script')
    node.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    node.async = true
    node.onload = () => browser.turnstile ? resolve(browser.turnstile) : reject()
    node.onerror = () => { node.remove(); reject() }
    document.head.append(node)
  }).catch(error => { script = undefined; throw error })
  return script
}

function RequestForm({ lang, onSent }: { lang: Lang; onSent: () => void }) {
  const t = (en: string, es: string) => copy(lang, en, es)
  const host = useRef<HTMLDivElement>(null)
  const widget = useRef<{ api: Turnstile; id: string } | null>(null)
  const [token, setToken] = useState('')
  const [requestTag, setTag] = useState('')
  const [type, setType] = useState('activate')
  const [state, setState] = useState<'idle' | 'sending' | 'error'>('idle')

  useEffect(() => {
    let active = true
    setToken('')
    if (endpoint && siteKey) loadTurnstile().then(api => {
      if (!active || !host.current) return
      const id = api.render(host.current, {
        sitekey: siteKey, language: lang, action: 'clan_request', size: 'flexible',
        callback: setToken,
        'expired-callback': () => setToken(''),
        'error-callback': () => { setToken(''); setState('error') },
      })
      widget.current = { api, id }
    }).catch(() => { if (active) setState('error') })
    return () => {
      active = false
      if (widget.current) widget.current.api.remove(widget.current.id)
      widget.current = null
    }
  }, [lang])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!endpoint || !token || state === 'sending') return
    const form = event.currentTarget
    const fields = new FormData(form)
    setState('sending')
    try {
      const response = await fetch(endpoint, {
        method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ clan_tag: requestTag, request_type: type, contact: fields.get('contact'),
          comment: fields.get('comment'), turnstile_token: token }),
        signal: AbortSignal.timeout(15000),
      })
      if (response.status !== 202) throw new Error('Request not accepted')
      if (form.isConnected) onSent()
    } catch {
      setState('error')
      setToken('')
      if (widget.current) widget.current.api.reset(widget.current.id)
    }
  }

  return <form className="space-y-3" onSubmit={submit}>
    <label>{t('Clan tag', 'Etiqueta del clan')}
      <input value={requestTag} onChange={event => setTag(event.target.value)}
        required pattern="#?[0289PYLQGRJCUV]{3,12}" maxLength={13} autoComplete="off" />
    </label>
    <label>{t('Request type', 'Tipo de solicitud')}<select value={type} onChange={event => setType(event.target.value)}>
      <option value="activate">{t('Activate tracking', 'Activar seguimiento')}</option>
      <option value="reactivate">{t('Reactivate tracking', 'Reactivar seguimiento')}</option>
      <option value="review">{t('Review / recovery', 'Revisión / recuperación')}</option>
    </select></label>
    <label>{t('Contact (optional)', 'Contacto (opcional)')}<input name="contact" maxLength={120} /></label>
    <label>{t('Comment (optional)', 'Comentario (opcional)')}<textarea name="comment" maxLength={500} rows={3} /></label>
    <div ref={host} />
    <div className="flex justify-end">
      <button type="submit" disabled={!token || state === 'sending'}>{t('Send request', 'Enviar solicitud')}</button>
    </div>
    {state === 'error' && <p role="status">{t('Could not send the request. Try again later.', 'No se pudo enviar la solicitud. Inténtalo más tarde.')}</p>}
    {(!endpoint || !siteKey) && <p>{t('Requests are unavailable on this site.', 'Las solicitudes no están disponibles en este sitio.')}</p>}
  </form>
}

export function ClanRequestDialog({ lang }: { lang: Lang }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const confirmation = useRef<HTMLButtonElement>(null)
  const titleId = useId()
  const messageId = useId()
  const [open, setOpen] = useState(false)
  const [sent, setSent] = useState(false)
  useEffect(() => {
    if (sent) confirmation.current?.focus()
  }, [sent])
  const title = copy(lang, 'Request tracking', 'Solicitar seguimiento')
  return <>
    <button type="button" className="subtle" aria-haspopup="dialog" onClick={() => {
      dialog.current?.showModal()
      setOpen(true)
    }}>{title}</button>
    <dialog ref={dialog} className="panel clan-request-dialog" aria-labelledby={titleId}
      aria-describedby={sent ? messageId : undefined} onClose={() => {
        setOpen(false)
        setSent(false)
      }}>
      {sent ? <div className="space-y-3">
        <h2 id={titleId}>{copy(lang, 'Request received', 'Solicitud recibida')}</h2>
        <p id={messageId} role="status">{copy(lang, 'Your request is pending approval.',
          'Tu solicitud está pendiente de aprobación.')}</p>
        <div className="flex justify-end">
          <button ref={confirmation} type="button" onClick={() => dialog.current?.close()}>
            {copy(lang, 'OK', 'Aceptar')}
          </button>
        </div>
      </div> : <>
        <div className="panel-heading mb-3">
          <h2 id={titleId}>{title}</h2>
          <button type="button" className="subtle" onClick={() => dialog.current?.close()}>
            {copy(lang, 'Close', 'Cerrar')}</button>
        </div>
        {open && <RequestForm lang={lang} onSent={() => {
          if (dialog.current?.open) setSent(true)
        }} />}
      </>}
    </dialog>
  </>
}
