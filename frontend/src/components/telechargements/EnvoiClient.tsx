/**
 * Pièces PARTAGÉES par la Recherche, les Nouveautés, Découvrir et la Veille de médias (lycostorrent, étapes 6 à 7b) :
 * la modale d'envoi à un client torrent (choix du client, catégorie, confirmation Internet D3), le suivi des envois
 * (état gardé ici, côté écran, jamais dans la liste), « Envoyé à … », le badge Plex et la lecture d'une liste.
 * Le navigateur n'envoie jamais un lien : seulement un identifiant que le serveur relit chez lycostorrent.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, Loader2 } from 'lucide-react'
import { extractApiError } from '../../api'
import { mediasApi, type ClientTorrent } from '../../api/medias'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import Modale from '../common/Modale'

export const statutHttp = (e: unknown): number | undefined =>
  (e as { response?: { status?: number }; status?: number })?.response?.status ?? (e as { status?: number })?.status

export const MESSAGE_INCERTAIN = "L'envoi a peut-être abouti : vérifie dans le client torrent avant de réessayer."
export const URL_WEB = /^https?:\/\//i

/** Issue d'un envoi : réussi, refusé (avec le message à montrer), ou ignoré parce qu'un autre envoi est déjà en vol. */
export type ResultatEnvoi =
  | { statut: 'ok' }
  | { statut: 'erreur'; message: string; incertain: boolean }
  | { statut: 'en_vol' }

/** L'envoi a-t-il pu partir ? Seulement sur un délai, une coupure en cours de route (requête partie, pas de réponse) ou un 504/524.
 *  Une erreur levée AVANT l'envoi (pas de requête) ou une réponse du serveur garde son message propre. */
export function envoiIncertain(e: unknown): boolean {
  const st = statutHttp(e)
  if (st === 504 || st === 524) return true
  if (st !== undefined) return false
  const x = e as { request?: unknown; code?: string; message?: string }
  return x?.request !== undefined || ['ECONNABORTED', 'ETIMEDOUT', 'ERR_NETWORK'].includes(x?.code ?? '') || x?.message === 'Network Error'
}

/** Suit les envois d'un écran. Un seul envoi à la fois (double clic = un appel). À monter AU-DESSUS des onglets : l'état « Envoyé »
 *  survit alors à la fermeture d'une fiche et au changement d'onglet. */
export function useEnvois() {
  const [envoyes, setEnvoyes] = useState<Map<string, string>>(new Map())      // clé de l'élément → nom du client
  const [dernier, setDernier] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)
  const enVol = useRef(false)
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  const envoyer = async (cle: string, appel: () => Promise<{ client: string }>, onSucces?: () => void,
    surErreur?: (e: unknown) => void): Promise<ResultatEnvoi> => {
    if (enVol.current) return { statut: 'en_vol' }
    enVol.current = true; setEnCours(true)
    try {
      const r = await appel()
      if (monte.current) { setEnvoyes(m => new Map(m).set(cle, r.client || 'le client torrent')); setDernier(cle); onSucces?.() }
      return { statut: 'ok' }
    } catch (e) {
      surErreur?.(e)
      if (envoiIncertain(e)) return { statut: 'erreur', message: MESSAGE_INCERTAIN, incertain: true }
      return { statut: 'erreur', message: extractApiError(e, 'Envoi impossible'), incertain: false }
    } finally {
      enVol.current = false
      if (monte.current) setEnCours(false)
    }
  }
  return { envoyes, dernier, enCours, envoyer }
}
export type Envois = ReturnType<typeof useEnvois>

/** « Envoyé à X » : annoncé aux lecteurs d'écran, et il reçoit le focus (le bouton cliqué a disparu avec la fenêtre). */
export function MentionEnvoye({ client, focaliser }: { client: string; focaliser: boolean }) {
  const ref = useRef<HTMLSpanElement>(null)
  useEffect(() => { if (focaliser) ref.current?.focus() }, [focaliser])
  return <span ref={ref} role="status" tabIndex={-1} className="flex items-center gap-1 text-xs text-emerald-700 whitespace-nowrap outline-none">
    <Check size={12} /> Envoyé à {client}</span>
}

export function BadgePlex({ type }: { type: 'film' | 'serie' | null }) {
  return <span className="text-[11px] px-1.5 py-0.5 rounded font-medium bg-emerald-100 text-emerald-800 whitespace-nowrap">
    {type === 'serie' ? 'Série dans Plex' : 'Déjà dans Plex'}</span>
}

/** Une note sur l'état du repérage Plex, au-dessus d'une liste. */
export function NotePlex({ plex }: { plex: string | null | undefined }) {
  if (plex === 'indisponible') return <p className="text-xs text-amber-700 mb-2">Plex ne répond pas : le repérage de ce que tu possèdes déjà n'est pas disponible.</p>
  if (plex === 'en_attente') return <p className="text-xs text-gray-400 mb-2">Repérage de ce que tu possèdes déjà dans Plex en préparation : il sera disponible dans quelques minutes.</p>
  return null
}

export function BoiteErreur({ message, onReessayer }: { message: string; onReessayer?: () => void }) {
  return (
    <div role="alert" className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-3 break-words flex flex-wrap items-center gap-2">
      <span className="flex-1">{message}</span>
      {onReessayer && <button type="button" onClick={onReessayer} className="text-xs px-2 py-1 rounded-md border border-amber-300 hover:bg-amber-100">Réessayer</button>}
    </div>
  )
}

/** Charge une donnée de lycostorrent, pour la clé `cles`. `nonRegle` : 409 (lycostorrent pas encore réglé).
 *  Les données, l'erreur et « non réglé » sont rangées avec LEUR clé : un changement de clé ne montre jamais, même une image,
 *  ce qui appartient à l'ancienne ; une réponse d'un chargement plus ancien est ignorée. */
export function useChargement<T>(charger: () => Promise<T>, cles: unknown[]) {
  const cle = JSON.stringify(cles)
  type Etat = { cle: string; donnees?: T; erreur?: string; nonRegle?: boolean }
  const [etat, setEtat] = useState<Etat | null>(null)
  const n = useRef(0)
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])
  const chargerRef = useRef(charger)
  chargerRef.current = charger
  const cleRef = useRef(cle)
  cleRef.current = cle

  const recharger = useCallback(() => {
    const mien = ++n.current
    const pour = cleRef.current
    setEtat(e => (e && e.cle === pour && e.donnees !== undefined ? { cle: pour, donnees: e.donnees } : null))   // garde les données le temps de relire
    chargerRef.current().then(r => {
      if (monte.current && mien === n.current) setEtat({ cle: pour, donnees: r })
    }).catch(e => {
      if (!monte.current || mien !== n.current) return
      if (statutHttp(e) === 409) setEtat({ cle: pour, nonRegle: true })
      else setEtat({ cle: pour, erreur: extractApiError(e, 'lycostorrent ne répond pas') })
    })
  }, [])
  useEffect(() => { recharger() }, [recharger, cle])

  const courant = etat && etat.cle === cle ? etat : null
  return {
    donnees: courant?.donnees ?? null, erreur: courant?.erreur ?? null, nonRegle: courant?.nonRegle ?? false,
    enCours: courant === null || (courant.donnees === undefined && !courant.erreur && !courant.nonRegle), recharger,
  }
}

/** Choix du client torrent + catégorie, puis confirmation Internet (D3) : ce n'est qu'après qu'on appelle le serveur. */
export function EnvoiClient({ titre, enCours, onFermer, onEnvoyer, z = 40 }:
  { titre: string; enCours: boolean; onFermer: () => void; onEnvoyer: (clientId: string, categorie: string) => Promise<ResultatEnvoi>; z?: 40 | 50 | 60 }) {
  const [clients, setClients] = useState<ClientTorrent[] | null>(null)
  const [panneClients, setPanneClients] = useState<string | null>(null)
  const [choix, setChoix] = useState('')
  const [categorie, setCategorie] = useState('')
  const [aConfirmer, setAConfirmer] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)
  const [incertain, setIncertain] = useState(false)
  const monte = useRef(true)
  const chargements = useRef(0)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  const charger = useCallback(() => {
    const mien = ++chargements.current            // une réponse d'un chargement plus ancien ne doit rien écraser
    setPanneClients(null)
    mediasApi.clients().then(r => {
      if (!monte.current || mien !== chargements.current) return
      setClients(r.clients); setChoix(c => c || r.clients[0]?.id || '')
    }).catch(e => { if (monte.current && mien === chargements.current) setPanneClients(extractApiError(e, 'lycostorrent ne répond pas')) })
  }, [])
  useEffect(() => { charger() }, [charger])

  const envoyer = async () => {
    setAConfirmer(false); setErreur(null); setIncertain(false)
    const r = await onEnvoyer(choix, categorie.trim())
    if (r.statut === 'erreur' && monte.current) { setErreur(r.message); setIncertain(r.incertain) }
  }
  const nomClient = clients?.find(c => c.id === choix)?.label ?? ''

  return (
    <Modale titre="Envoyer à un client torrent" onFermer={onFermer} occupe={enCours} z={z} largeur="md" classePanneau="p-5 overflow-y-auto">
      <p className="text-sm text-gray-700 break-words mb-3">{titre}</p>
      {panneClients && <div className="mb-3"><BoiteErreur message={panneClients} onReessayer={charger} /></div>}
      {clients === null && !panneClients && <p role="status" className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Chargement des clients…</p>}
      {clients !== null && clients.length === 0 && <p className="text-sm text-amber-700">Aucun client torrent dans lycostorrent.</p>}
      {clients !== null && clients.length > 0 && (
        <div className="flex flex-col gap-3">
          <label className="text-xs font-medium text-gray-600 flex flex-col gap-1">Client torrent
            <select value={choix} onChange={e => setChoix(e.target.value)} disabled={enCours} className="border border-gray-200 rounded-md px-2 py-1.5 text-sm bg-white font-normal">
              {clients.map(c => <option key={c.id} value={c.id}>{c.label}{c.provider ? ` (${c.provider})` : ''}</option>)}
            </select></label>
          <label className="text-xs font-medium text-gray-600 flex flex-col gap-1">Catégorie (facultative)
            <input type="text" value={categorie} onChange={e => setCategorie(e.target.value)} maxLength={100} disabled={enCours}
              className="border border-gray-200 rounded-md px-2 py-1.5 text-sm font-normal" /></label>
        </div>)}
      {erreur && <div role="alert" className="mt-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3 break-words">{erreur}</div>}
      <div className="flex justify-end gap-2 mt-4">
        <button type="button" onClick={onFermer} disabled={enCours} className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-50">Fermer</button>
        <button type="button" disabled={enCours || !choix || !clients?.length} onClick={() => setAConfirmer(true)}
          className="px-4 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 disabled:opacity-50">
          {enCours ? 'Envoi…' : incertain ? 'Renvoyer malgré tout' : erreur ? 'Réessayer l\'envoi' : 'Envoyer au client'}</button>
      </div>
      {aConfirmer && (
        <ConfirmationSortieInternet titre="Envoyer au client torrent"
          message={<p>Le client torrent{nomClient ? ` « ${nomClient} »` : ''} va télécharger depuis Internet. Seul l'élément choisi et la catégorie sont transmis à lycostorrent ; le lien reste côté serveur.</p>}
          onAnnuler={() => setAConfirmer(false)} onConfirmer={() => void envoyer()} />)}
    </Modale>
  )
}
