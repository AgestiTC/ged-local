/**
 * Page PLAUD — les réunions enregistrées, reçues par OpenPlaud (docs/plan-connecteur-plaud.md)
 * =============================================================================================
 * Chaque enregistrement devient un document de la GED. Le son reste dans OpenPlaud et s'écoute d'ici.
 * PC-GAME éteint n'est pas une erreur : ce qui est déjà reçu reste lisible.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Loader2, Mic, RefreshCw, Settings } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError, suivreJob } from '../api'
import { plaudApi, type EnregistrementPlaud, type ListePlaud } from '../api/plaud'
import { usePolling } from '../hooks/usePolling'
import { useToast } from '../components/common/Toast'
import { useAuthStore } from '../stores/authStore'
import { lienAideWiki } from '../utils/aideWiki'
import FicheEnregistrement from '../components/plaud/FicheEnregistrement'
import { duree, jour } from '../components/plaud/format'

// Page d'aide du wiki, trouvée par son titre exact. Texte source : docs/aide/plaud.md.
const PAGE_AIDE = 'Les enregistrements PLAUD'
const REGLAGE = '/settings?section=set-plaud'
const PAS = 50
const LIMITE_MAX = 200   // celle du serveur ; au-delà, la recherche

function pastille(e: EnregistrementPlaud): { texte: string; cls: string } {
  if (e.statut === 'erreur') return { texte: 'erreur', cls: 'bg-red-100 text-red-700' }
  if (e.actions_a_valider) return { texte: `${e.actions_a_valider} action(s) à valider`, cls: 'bg-violet-100 text-violet-700' }
  if (e.statut === 'transcrit') return { texte: 'transcrit', cls: 'bg-teal-100 text-teal-700' }
  if (e.statut === 'sans_parole') return { texte: 'sans parole', cls: 'bg-gray-100 text-gray-600' }
  return { texte: 'à transcrire', cls: 'bg-amber-100 text-amber-700' }
}

function etat(l: ListePlaud): { texte: string; cls: string } | null {
  const r = l.reglages
  if (!r) return null
  const derniere = r.derniere_synchro ? `Synchronisé le ${jour(r.derniere_synchro)}` : 'Jamais synchronisé'
  if (r.dernier_etat === 'injoignable') return { texte: `OpenPlaud ne répond pas (PC-GAME éteint ?). ${derniere}.`, cls: 'text-amber-700' }
  if (r.dernier_etat === 'cle_refusee') return { texte: "OpenPlaud refuse la clé : saisis-en une nouvelle dans le réglage.", cls: 'text-red-700' }
  if (r.dernier_etat?.startsWith('erreur')) return { texte: r.dernier_etat, cls: 'text-red-700' }
  return { texte: `${derniere}${r.actif ? '' : ' (synchronisation automatique éteinte)'}`, cls: 'text-gray-500' }
}

export default function PlaudPage() {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE)
  const [params, setParams] = useSearchParams()
  const choisi = params.get('id')
  const [liste, setListe] = useState<ListePlaud | null>(null)
  const [echec, setEchec] = useState<string | null>(null)
  const [saisie, setSaisie] = useState('')
  const [q, setQ] = useState('')
  const [limite, setLimite] = useState(PAS)
  const [occupe, setOccupe] = useState(false)
  const demande = useRef(0)

  useEffect(() => {
    const t = setTimeout(() => { setQ(saisie.trim()); setLimite(PAS) }, 300)
    return () => clearTimeout(t)
  }, [saisie])
  const charger = useCallback(async () => {
    const n = ++demande.current   // une réponse en retard ne remplace pas la recherche suivante
    try {
      const l = await plaudApi.lister(q, limite)
      if (n === demande.current) { setListe(l); setEchec(null) }
    } catch (e) { if (n === demande.current) setEchec(extractApiError(e, 'Chargement impossible')) }
  }, [q, limite])
  useEffect(() => { void charger() }, [charger])
  usePolling(charger, { intervalle: 5000, intervalleAuRepos: 60_000, actif: !!liste?.synchro_en_cours, immediat: false })

  const ouvrir = (id: string | null) => setParams(id ? { id } : {})
  const synchroniser = async () => {
    setOccupe(true)
    try {
      const job = await suivreJob(await plaudApi.synchroniser(), undefined, 1500)
      const message = String(job.resultat?.message ?? '')
      if (job.statut !== 'completed') toast.error(job.erreur || 'Synchronisation impossible')
      else if (job.resultat?.statut === 'ok') toast.success(message)
      else toast.info(message || 'OpenPlaud ne répond pas')
    } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false); void charger() }
  }

  const ligneEtat = liste && etat(liste)
  const choix = liste?.enregistrements.find(e => e.id === choisi)
  const version = choix ? `${choix.statut}-${choix.document_id}-${choix.presente}-${choix.titre}` : ''
  const reste = liste ? liste.total - liste.enregistrements.length : 0

  return (
    <div className="p-3 sm:p-6 max-w-7xl mx-auto">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-bold flex items-center gap-2"><Mic size={20} className="text-rose-600" /> PLAUD</h1>
          <p className="text-sm text-gray-500">
            Tes réunions enregistrées : résumé, transcription et actions, cherchables dans la GED.
            {aide && <> <a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Comment ça marche ?</a></>}
          </p>
          {ligneEtat && <p className={clsx('text-xs mt-1 break-words', ligneEtat.cls)}>{ligneEtat.texte}</p>}
        </div>
        <div className="flex items-center gap-2">
          <Link to={REGLAGE} className="p-2 rounded-md border border-gray-300 hover:bg-gray-50" title="Régler OpenPlaud" aria-label="Régler OpenPlaud"><Settings size={14} /></Link>
          {liste?.reglages && (
            <button type="button" onClick={() => void synchroniser()} disabled={occupe || liste.synchro_en_cours}
              className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg bg-rose-600 text-white hover:bg-rose-700 disabled:opacity-60">
              <RefreshCw size={14} className={clsx((occupe || liste.synchro_en_cours) && 'animate-spin')} /> Synchroniser
            </button>
          )}
        </div>
      </div>

      {echec && <p className="text-sm text-red-700 mb-3">{echec}</p>}
      {!liste ? (!echec && <div className="py-16 text-center text-gray-400"><Loader2 className="animate-spin mx-auto" /></div>)
        : liste.total === 0 && !q && !choisi ? (
          <div className="py-16 text-center text-gray-500 text-sm">
            {liste.reglages ? <>Aucun enregistrement pour l'instant. Clique <strong>Synchroniser</strong>.</>
              : <>Règle OpenPlaud dans <Link to={REGLAGE} className="text-blue-600 underline">Paramètres › Intégrations › PLAUD</Link>.</>}
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-[20rem_minmax(0,1fr)] gap-4 items-start">
            <div className={clsx('space-y-2 min-w-0', choisi && 'hidden lg:block')}>
              <input type="search" value={saisie} onChange={e => setSaisie(e.target.value)} placeholder="Chercher dans les enregistrements"
                aria-label="Chercher dans les enregistrements" className="w-full border border-gray-300 rounded-md px-2 py-1.5 text-sm bg-white" />
              {liste.total === 0 && <p className="text-sm text-gray-500">Aucun enregistrement ne correspond.</p>}
              <ul className="space-y-1">
                {liste.enregistrements.map(e => {
                  const p = pastille(e)
                  return (
                    <li key={e.id}>
                      <button type="button" onClick={() => ouvrir(e.id)} aria-current={e.id === choisi}
                        className={clsx('w-full text-left border rounded-lg px-2.5 py-2', e.id === choisi ? 'border-rose-500 bg-rose-50' : 'border-gray-200 bg-white hover:bg-gray-50')}>
                        <span className="block text-sm font-medium truncate" title={e.titre}>{e.titre}</span>
                        <span className="flex flex-wrap items-center gap-1.5 text-[11px] text-gray-500 mt-0.5">
                          <span className={clsx('px-1.5 py-0.5 rounded-full', p.cls)}>{p.texte}</span>
                          {[jour(e.enregistre_le), duree(e.duree_ms), !e.presente && 'supprimé à la source'].filter(Boolean).join(' · ')}
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
              {reste > 0 && (limite < LIMITE_MAX
                ? <button type="button" onClick={() => setLimite(l => l + PAS)} className="w-full text-sm py-1.5 rounded-md border border-gray-300 hover:bg-gray-50">Voir plus ({reste} autres)</button>
                : <p className="text-xs text-gray-500">{reste} enregistrements plus anciens : utilise la recherche.</p>)}
            </div>
            <div className={clsx('min-w-0', !choisi && 'hidden lg:block')}>
              {choisi ? <FicheEnregistrement key={choisi} id={choisi} version={version} voxtral={liste.voxtral}
                onFermer={() => ouvrir(null)} onChange={() => void charger()} />
                : <p className="py-16 text-center text-sm text-gray-500">Choisis un enregistrement dans la liste.</p>}
            </div>
          </div>
        )}
    </div>
  )
}
