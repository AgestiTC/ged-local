/**
 * Recherche de médias — Matothèque cliente de lycostorrent (plan lycostorrent + SeedMover, étape 6).
 * Une recherche fait sortir lycostorrent sur Internet : confirmation Internet avant (D3). Le navigateur relit la
 * recherche toutes les 2 s (rien n'est gardé côté Matothèque). Jamais de catégorie Adulte (D7).
 * Étape 7 : « Envoyer » confie un résultat à un client torrent de lycostorrent (confirmation Internet D3 avant). Le
 * navigateur n'envoie que cle + guid + client : le lien est relu côté serveur et ne passe jamais par ici.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, Loader2, Search, Send } from 'lucide-react'
import { extractApiError } from '../../api'
import { mediasApi, type CategorieMedia, type LectureRecherche, type ResultatMedia, type TrackerLyco } from '../../api/medias'
import { usePolling } from '../../hooks/usePolling'
import { formatOctets } from '../../utils/format'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import { BadgePlex, EnvoiClient, MentionEnvoye, NotePlex, URL_WEB, statutHttp, useEnvois, type Envois, type ResultatEnvoi } from './EnvoiClient'

const REGLAGE = '/settings?section=set-telechargements'
export const CATEGORIES: { id: CategorieMedia | ''; libelle: string }[] = [
  { id: '', libelle: 'Toutes' }, { id: 'video', libelle: 'Vidéo (films, séries)' }, { id: 'music', libelle: 'Musique' },
  { id: 'game', libelle: 'Jeux vidéo' }, { id: 'app', libelle: 'Applications' }, { id: 'other', libelle: 'Autres' },
]

const ECHECS_TOLERES = 2   // le 3e échec de lecture consécutif affiche la panne

/** `envois` : l'état des envois, monté au-dessus des onglets par la page (sinon un état local). */
export default function RechercheMedias({ envois }: { envois?: Envois } = {}) {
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
  const local = useEnvois()
  const { envoyes, dernier: dernierEnvoye, enCours: envoiEnCours, envoyer: suivreEnvoi } = envois ?? local     // clé `${cle}:${guid}` → client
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

  const envoyer = (cleRecherche: string, guid: string, clientId: string, categorie: string): Promise<ResultatEnvoi> =>
    suivreEnvoi(`${cleRecherche}:${guid}`,
      () => mediasApi.envoyer({ cle: cleRecherche, guid, client_id: clientId, ...(categorie ? { categorie } : {}) }),
      () => setAEnvoyer(null))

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
        <EnvoiClient titre={aEnvoyer.resultat.titre} enCours={envoiEnCours} onFermer={() => setAEnvoyer(null)}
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
      <NotePlex plex={lu.plex} />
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
            {r.deja_possede === true && <BadgePlex type={r.possede_type} />}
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
