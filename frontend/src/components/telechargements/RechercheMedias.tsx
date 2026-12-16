/**
 * Recherche de médias — Matothèque cliente de lycostorrent (plan lycostorrent + SeedMover, étape 6).
 * Une recherche fait sortir lycostorrent sur Internet : confirmation Internet avant (D3). Le navigateur relit la
 * recherche toutes les 2 s (rien n'est gardé côté Matothèque). Jamais de catégorie Adulte (D7).
 * Étape 7 : « Envoyer » confie un résultat à un client torrent de lycostorrent (confirmation Internet D3 avant). Le
 * navigateur n'envoie que cle + guid + client : le lien est relu côté serveur et ne passe jamais par ici.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, ExternalLink, Loader2, Search, Send } from 'lucide-react'
import { extractApiError } from '../../api'
import { mediasApi, type CategorieMedia, type ClientTorrent, type LectureRecherche, type ResultatMedia, type TrackerLyco } from '../../api/medias'
import { usePolling } from '../../hooks/usePolling'
import { formatOctets } from '../../utils/format'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import Modale from '../common/Modale'

const REGLAGE = '/settings?section=set-medias'
export const CATEGORIES: { id: CategorieMedia | ''; libelle: string }[] = [
  { id: '', libelle: 'Toutes' }, { id: 'video', libelle: 'Vidéo (films, séries)' }, { id: 'music', libelle: 'Musique' },
  { id: 'game', libelle: 'Jeux vidéo' }, { id: 'app', libelle: 'Applications' }, { id: 'other', libelle: 'Autres' },
]

const statutHttp = (e: unknown): number | undefined =>
  (e as { response?: { status?: number }; status?: number })?.response?.status ?? (e as { status?: number })?.status

const ECHECS_TOLERES = 2   // le 3e échec de lecture consécutif affiche la panne

const URL_WEB = /^https?:\/\//i
const MESSAGE_INCERTAIN = "L'envoi a peut-être abouti : vérifie dans le client torrent avant de réessayer."

export default function RechercheMedias() {
  const [trackers, setTrackers] = useState<TrackerLyco[] | null>(null)
  const [nonRegle, setNonRegle] = useState(false)
  const [panneTrackers, setPanneTrackers] = useState<string | null>(null)
  const [panne, setPanne] = useState<string | null>(null)
  const [coches, setCoches] = useState<Set<string>>(new Set())
  const [q, setQ] = useState('')
  const [cat, setCat] = useState<CategorieMedia | ''>('')
  const [aConfirmer, setAConfirmer] = useState(false)
  const [lancement, setLancement] = useState(false)
  const [cle, setCle] = useState<string | null>(null)
  const [lu, setLu] = useState<LectureRecherche | null>(null)
  const [aucunTracker, setAucunTracker] = useState(false)
  // Envois : l'état vit ICI (pas dans la liste) pour survivre à un rendu et ne pas se confondre d'une recherche à l'autre.
  const [aEnvoyer, setAEnvoyer] = useState<{ cle: string; guid: string; resultat: ResultatMedia } | null>(null)
  const [envoyes, setEnvoyes] = useState<Map<string, string>>(new Map())      // `${cle}:${guid}` → nom du client
  const [dernierEnvoye, setDernierEnvoye] = useState<string | null>(null)
  const [envoiEnCours, setEnvoiEnCours] = useState(false)
  const envoiEnVol = useRef(false)
  // La recherche COURANTE : une réponse qui arrive après une relance ne doit rien écraser.
  const courante = useRef<string | null>(null)
  const lancements = useRef(0)
  const echecs = useRef(0)
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  const chargerTrackers = useCallback(() => {
    setPanneTrackers(null)
    mediasApi.trackers().then(r => {
      if (!monte.current) return
      setTrackers(r.trackers); setCoches(new Set(r.trackers.map(t => t.id)))
    }).catch(e => {
      if (!monte.current) return
      if (statutHttp(e) === 409) setNonRegle(true); else setPanneTrackers(extractApiError(e, 'lycostorrent ne répond pas'))
    })
  }, [])
  useEffect(() => { chargerTrackers() }, [chargerTrackers])

  const enCours = cle !== null && (lu === null || lu.statut === 'en_cours') && !panne
  const relire = useCallback(async () => {
    const k = courante.current
    if (!k) return
    try {
      const r = await mediasApi.lire(k)
      if (courante.current !== k || !monte.current) return
      echecs.current = 0; setLu(r); setPanne(null)
    } catch (e) {
      if (courante.current !== k || !monte.current) return
      echecs.current += 1
      if (echecs.current > ECHECS_TOLERES) setPanne(extractApiError(e, 'lycostorrent ne répond pas'))
    }
  }, [])
  usePolling(relire, { intervalle: 2000, desactive: !enCours, immediat: false })

  const reessayerLecture = () => { echecs.current = 0; setPanne(null); void relire() }

  /** Rend null en cas de succès, sinon le message d'erreur. Un seul envoi à la fois (double clic = un appel). */
  const envoyer = async (cleRecherche: string, guid: string, clientId: string, categorie: string): Promise<string | null> => {
    if (envoiEnVol.current) return null
    envoiEnVol.current = true; setEnvoiEnCours(true)
    try {
      const r = await mediasApi.envoyer({ cle: cleRecherche, guid, client_id: clientId, ...(categorie ? { categorie } : {}) })
      const k = `${cleRecherche}:${guid}`
      if (monte.current) {
        setEnvoyes(m => new Map(m).set(k, r.client || 'le client torrent')); setDernierEnvoye(k); setAEnvoyer(null)
      }
      return null
    } catch (e) {
      const st = statutHttp(e)
      // Pas de réponse (délai, coupure) ou délai de la passerelle : l'envoi a pu partir, on ne laisse pas réessayer à l'aveugle.
      if (st === undefined || st === 504 || st === 524) return MESSAGE_INCERTAIN
      return extractApiError(e, 'Envoi impossible')
    } finally {
      envoiEnVol.current = false
      if (monte.current) setEnvoiEnCours(false)
    }
  }

  const lancer = async () => {
    const mien = ++lancements.current
    setAConfirmer(false); setLancement(true); setPanne(null); setLu(null); setCle(null); setAucunTracker(false)
    courante.current = null; echecs.current = 0
    // Tous les trackers cochés = « tous » : lycostorrent choisit lui-même ceux qui sont activés pour la catégorie.
    const choisis = trackers && coches.size < trackers.length ? [...coches] : []
    try {
      const r = await mediasApi.lancer({ q: q.trim(), cat: cat || null, trackers: choisis })
      if (mien !== lancements.current || !monte.current) return
      if (r.aucun_tracker || !r.cle) setAucunTracker(true); else { courante.current = r.cle; setCle(r.cle) }
    } catch (e) {
      if (mien === lancements.current && monte.current) setPanne(extractApiError(e, 'lycostorrent ne répond pas'))
    } finally { if (mien === lancements.current && monte.current) setLancement(false) }
  }

  if (nonRegle) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 p-6 text-sm text-gray-600 text-center">
        lycostorrent n'est pas encore réglé. <Link to={REGLAGE} className="text-blue-600 underline">Indiquer son adresse et sa clé d'API</Link>.
      </div>
    )
  }
  const sansTracker = trackers !== null && coches.size === 0
  const pret = q.trim().length > 0 && !lancement && !sansTracker && trackers !== null && !envoiEnCours

  return (
    <div className="flex flex-col gap-3">
      <form onSubmit={e => { e.preventDefault(); if (pret) setAConfirmer(true) }}
        className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4 flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Titre d'un film, d'une série, d'un album…"
            aria-label="Recherche" maxLength={200} className="flex-1 min-w-[12rem] border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
          <select value={cat} onChange={e => setCat(e.target.value as CategorieMedia | '')} aria-label="Catégorie"
            className="border border-gray-200 rounded-md px-2 py-1.5 text-sm bg-white">
            {CATEGORIES.map(c => <option key={c.id} value={c.id}>{c.libelle}</option>)}
          </select>
          <button type="submit" disabled={!pret}
            className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
            {lancement ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />} Rechercher</button>
        </div>
        {trackers && trackers.length > 0 && (
          <fieldset className="flex flex-wrap gap-x-4 gap-y-1">
            <legend className="text-xs font-medium text-gray-600 mb-1">Trackers interrogés</legend>
            {trackers.map(t => (
              <label key={t.id} className="flex items-center gap-1.5 text-xs text-gray-700">
                <input type="checkbox" checked={coches.has(t.id)}
                  onChange={() => setCoches(s => { const n = new Set(s); if (!n.delete(t.id)) n.add(t.id); return n })} />
                {t.label}</label>))}
          </fieldset>
        )}
        {sansTracker && <p className="text-xs text-amber-700">Coche au moins un tracker.</p>}
      </form>

      {panneTrackers && (
        <div role="alert" className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-3 break-words flex flex-wrap items-center gap-2">
          <span className="flex-1">{panneTrackers}</span>
          <button type="button" onClick={chargerTrackers} className="text-xs px-2 py-1 rounded-md border border-amber-300 hover:bg-amber-100">Réessayer</button>
        </div>)}
      {panne && (
        <div role="alert" className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-3 break-words flex flex-wrap items-center gap-2">
          <span className="flex-1">{panne}</span>
          {cle && <button type="button" onClick={reessayerLecture} className="text-xs px-2 py-1 rounded-md border border-amber-300 hover:bg-amber-100">Réessayer la lecture</button>}
        </div>)}
      {aucunTracker && <p className="text-sm text-gray-600">Aucun tracker n'est activé pour cette recherche dans lycostorrent.</p>}
      {(lancement || enCours) && (
        <p role="status" className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Recherche en cours…</p>
      )}
      {lu?.statut === 'inconnue' && <p className="text-sm text-amber-700">lycostorrent ne connaît plus cette recherche (redémarré ?). Relance la recherche.</p>}
      {lu?.statut === 'erreur' && <p className="text-sm text-red-700">lycostorrent n'a pas pu terminer la recherche.</p>}
      {lu?.statut === 'terminee' && cle && (
        <Resultats lu={lu} cle={cle} envoyes={envoyes} dernierEnvoye={dernierEnvoye}
          onEnvoyer={(guid, resultat) => setAEnvoyer({ cle, guid, resultat })} />)}
      {aEnvoyer && (
        <EnvoiClient resultat={aEnvoyer.resultat} enCours={envoiEnCours} onFermer={() => setAEnvoyer(null)}
          onEnvoyer={(clientId, categorie) => envoyer(aEnvoyer.cle, aEnvoyer.guid, clientId, categorie)} />)}

      {aConfirmer && (
        <ConfirmationSortieInternet
          titre={`Rechercher « ${q.trim()} »`}
          message={<p>lycostorrent va interroger ses indexeurs sur Internet{coches.size && trackers && coches.size < trackers.length ? ` (${coches.size} tracker${coches.size > 1 ? 's' : ''} choisi${coches.size > 1 ? 's' : ''})` : ''}. Seuls le texte de la recherche, la catégorie et les trackers choisis sont envoyés.</p>}
          onAnnuler={() => setAConfirmer(false)} onConfirmer={() => void lancer()} />
      )}
    </div>
  )
}

function Resultats({ lu, cle, envoyes, dernierEnvoye, onEnvoyer }:
  { lu: LectureRecherche; cle: string; envoyes: Map<string, string>; dernierEnvoye: string | null
    onEnvoyer: (guid: string, resultat: ResultatMedia) => void }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4">
      <h2 className="text-sm font-semibold text-gray-800 mb-2">
        {lu.resultats.length ? `${lu.resultats.length} résultat${lu.resultats.length > 1 ? 's' : ''}` : 'Aucun résultat'}</h2>
      {lu.plex === 'indisponible' && <p className="text-xs text-amber-700 mb-2">Plex ne répond pas : le repérage de ce que tu possèdes déjà n'est pas disponible pour cette recherche.</p>}
      {lu.plex === 'en_attente' && <p className="text-xs text-gray-400 mb-2">Repérage de ce que tu possèdes déjà dans Plex en préparation : il sera disponible dans quelques minutes.</p>}
      {lu.adultes_masques > 0 && <p className="text-xs text-gray-400 mb-2">{lu.adultes_masques} résultat{lu.adultes_masques > 1 ? 's' : ''} pour adultes masqué{lu.adultes_masques > 1 ? 's' : ''}.</p>}
      <ul>
        {lu.resultats.map((r, i) => {
          const cleEnvoi = r.guid ? `${cle}:${r.guid}` : null
          const client = cleEnvoi ? envoyes.get(cleEnvoi) : undefined
          return (
          <li key={`${r.guid ?? r.titre}-${i}`} className="py-2 border-b border-gray-100 last:border-0 flex flex-wrap items-start gap-x-3 gap-y-1">
            <div className="min-w-0 flex-1 basis-64">
              <div className="text-sm font-medium text-gray-800 break-words">{r.titre}</div>
              <div className="text-xs text-gray-500">{r.indexeur}{r.date && <> · {r.date}</>}</div>
            </div>
            {r.deja_possede === true && <span className="text-[11px] px-1.5 py-0.5 rounded font-medium bg-emerald-100 text-emerald-800 whitespace-nowrap">
              {r.possede_type === 'serie' ? 'Série dans Plex' : 'Déjà dans Plex'}</span>}
            <span className="text-xs text-gray-600 whitespace-nowrap">{formatOctets(r.taille)}</span>
            <span className="text-xs text-gray-600 whitespace-nowrap" title="Sources (seeders)">{r.sources} source{r.sources > 1 ? 's' : ''}</span>
            {r.info_url && URL_WEB.test(r.info_url) && <a href={r.info_url} target="_blank" rel="noopener noreferrer"
              className="flex items-center gap-1 text-xs text-blue-600 hover:underline"><ExternalLink size={12} /> Voir</a>}
            {client !== undefined
              ? <MentionEnvoye client={client} focaliser={cleEnvoi === dernierEnvoye} />
              : <button type="button" disabled={!r.guid} onClick={() => r.guid && onEnvoyer(r.guid, r)} aria-label={`Envoyer « ${r.titre} » à un client torrent`}
                  className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-blue-200 text-blue-700 hover:bg-blue-50 disabled:opacity-40">
                  <Send size={12} /> Envoyer</button>}
          </li>)})}
      </ul>
    </section>
  )
}

/** « Envoyé à X » : annoncé aux lecteurs d'écran, et il reçoit le focus (le bouton cliqué a disparu avec la fenêtre). */
function MentionEnvoye({ client, focaliser }: { client: string; focaliser: boolean }) {
  const ref = useRef<HTMLSpanElement>(null)
  useEffect(() => { if (focaliser) ref.current?.focus() }, [focaliser])
  return <span ref={ref} role="status" tabIndex={-1} className="flex items-center gap-1 text-xs text-emerald-700 whitespace-nowrap outline-none">
    <Check size={12} /> Envoyé à {client}</span>
}

/** Choix du client torrent + catégorie, puis confirmation Internet (D3) : ce n'est qu'après qu'on appelle le serveur. */
function EnvoiClient({ resultat, enCours, onFermer, onEnvoyer }:
  { resultat: ResultatMedia; enCours: boolean; onFermer: () => void; onEnvoyer: (clientId: string, categorie: string) => Promise<string | null> }) {
  const [clients, setClients] = useState<ClientTorrent[] | null>(null)
  const [panneClients, setPanneClients] = useState<string | null>(null)
  const [choix, setChoix] = useState('')
  const [categorie, setCategorie] = useState('')
  const [aConfirmer, setAConfirmer] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)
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
    setAConfirmer(false); setErreur(null)
    const e = await onEnvoyer(choix, categorie.trim())
    if (e && monte.current) setErreur(e)
  }
  const nomClient = clients?.find(c => c.id === choix)?.label ?? ''

  return (
    <Modale titre="Envoyer à un client torrent" onFermer={onFermer} occupe={enCours} z={40} largeur="md" classePanneau="p-5 overflow-y-auto">
      <p className="text-sm text-gray-700 break-words mb-3">{resultat.titre}</p>
      {panneClients && (
        <div role="alert" className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-3 mb-3 break-words flex flex-wrap items-center gap-2">
          <span className="flex-1">{panneClients}</span>
          <button type="button" onClick={charger} className="text-xs px-2 py-1 rounded-md border border-amber-300 hover:bg-amber-100">Réessayer</button>
        </div>)}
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
          {enCours ? 'Envoi…' : erreur ? 'Réessayer l\'envoi' : 'Envoyer au client'}</button>
      </div>
      {aConfirmer && (
        <ConfirmationSortieInternet titre="Envoyer au client torrent"
          message={<p>Le client torrent{nomClient ? ` « ${nomClient} »` : ''} va télécharger depuis Internet. Seul le résultat choisi et la catégorie sont transmis à lycostorrent ; le lien reste côté serveur.</p>}
          onAnnuler={() => setAConfirmer(false)} onConfirmer={() => void envoyer()} />)}
    </Modale>
  )
}
