/**
 * Page REMARKABLE — les notes manuscrites de la tablette (docs/plan-remarkable.md)
 * ================================================================================
 * Copiées en Wi-Fi local (sans rien modifier), lues par l'IA locale, corrigées ici, puis rangées par la boîte à
 * scans. La tablette dort presque tout le temps : « en veille » n'est pas une erreur.
 */
import { useCallback, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Folder, Loader2, RefreshCw, Settings, Tablet, Upload } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError, suivreJob } from '../api'
import { remarkableApi, type ListeRemarkable, type NoteRemarkable } from '../api/remarkable'
import { usePolling } from '../hooks/usePolling'
import { useToast } from '../components/common/Toast'
import { useAuthStore } from '../stores/authStore'
import { lienAideWiki } from '../utils/aideWiki'
import FicheNote from '../components/remarkable/FicheNote'

// Page d'aide du wiki, trouvée par son titre exact. Texte source : docs/aide/remarkable.md.
const PAGE_AIDE = 'Les notes de la tablette reMarkable'

const quand = (iso: string | null) => iso
  ? new Date(iso).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''

function pastille(n: NoteRemarkable): { texte: string; cls: string } {
  if (n.statut === 'erreur') return { texte: 'erreur', cls: 'bg-red-100 text-red-700' }
  if (!n.suivie) return { texte: 'non suivie', cls: 'bg-gray-100 text-gray-600' }
  if (n.statut === 'nouvelle') return { texte: 'à copier', cls: 'bg-blue-100 text-blue-700' }
  if (n.statut === 'rendue') return { texte: `lecture ${n.pages_lues}/${n.nb_pages}`, cls: 'bg-amber-100 text-amber-700' }
  if (n.pages_a_revoir) return { texte: `${n.pages_a_revoir} page(s) à revoir`, cls: 'bg-amber-100 text-amber-700' }
  if (n.pages_a_verifier) return { texte: `${n.pages_a_verifier} page(s) à vérifier`, cls: 'bg-amber-100 text-amber-700' }
  if (n.rangement === 'range') return { texte: 'rangée', cls: 'bg-emerald-100 text-emerald-700' }
  if (n.rangement === 'boite') return { texte: 'rangement à valider', cls: 'bg-violet-100 text-violet-700' }
  return n.pages_corrigees ? { texte: 'corrigée', cls: 'bg-emerald-100 text-emerald-700' } : { texte: 'lue', cls: 'bg-teal-100 text-teal-700' }
}

export default function RemarkablePage() {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE)
  const [params, setParams] = useSearchParams()
  const choisie = params.get('note')
  const [liste, setListe] = useState<ListeRemarkable | null>(null)
  const [echec, setEchec] = useState<string | null>(null)
  const [filtre, setFiltre] = useState('')
  const [occupe, setOccupe] = useState<'synchro' | 'depot' | null>(null)
  const champ = useRef<HTMLInputElement>(null)

  const charger = useCallback(async () => {
    try { setListe(await remarkableApi.lister()); setEchec(null) } catch (e) { setEchec(extractApiError(e, 'Chargement impossible')) }
  }, [])
  const enCours = !!liste && (liste.synchro_en_cours || liste.notes.some(n => n.statut === 'rendue'))
  usePolling(charger, { intervalle: 5000, intervalleAuRepos: 60_000, actif: enCours })

  const dossiers = useMemo(() => {
    const t = filtre.trim().toLocaleLowerCase('fr')
    const m = new Map<string, NoteRemarkable[]>()
    for (const n of liste?.notes ?? []) {
      if (t && !`${n.nom} ${n.dossier ?? ''}`.toLocaleLowerCase('fr').includes(t)) continue
      const d = n.dossier || (n.origine === 'depot' ? 'Déposées à la main' : 'Sans dossier')
      m.set(d, [...(m.get(d) ?? []), n])
    }
    return [...m]
  }, [liste, filtre])

  const ouvrir = (id: string | null) => setParams(id ? { note: id } : {})

  const synchroniser = async () => {
    setOccupe('synchro')
    try {
      const job = await suivreJob(await remarkableApi.synchroniser(), undefined, 1500)
      const message = String(job.resultat?.message ?? '')
      if (job.statut !== 'completed') toast.error(job.erreur || 'Synchronisation impossible')
      else if (job.resultat?.statut === 'ok') toast.success(message)
      else if (job.resultat?.statut === 'en_veille') toast.info(message)
      else toast.error(message || 'Synchronisation impossible')
      await charger()
    } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(null) }
  }

  const deposer = async (fichiers: File[]) => {
    if (!fichiers.length) return
    setOccupe('depot')
    for (const f of fichiers) {
      try {
        const r = await remarkableApi.deposer(f)
        ouvrir(r.id)
        if (r.erreur) toast.error(`${f.name} : ${r.erreur}`); else toast.success(`${f.name} ajouté`)
      } catch (e) { toast.error(`${f.name} : ${extractApiError(e, 'dépôt impossible')}`) }
    }
    await charger()
    setOccupe(null)
  }

  const a = liste?.appareil
  const note = liste?.notes.find(n => n.id === choisie)
  const etat = !a ? null : a.dernier_etat === 'ok' ? (a.derniere_synchro ? `Synchronisée le ${quand(a.derniere_synchro)}` : 'Tablette jointe, pas encore synchronisée')
    : a.dernier_etat === 'en_veille' ? `En veille au dernier essai (${quand(a.dernier_essai)})${a.derniere_synchro ? `, synchronisée le ${quand(a.derniere_synchro)}` : ''}`
      : a.dernier_etat ?? 'Jamais synchronisée'

  return (
    <div className="p-3 sm:p-6 max-w-7xl mx-auto">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-bold flex items-center gap-2"><Tablet size={20} className="text-teal-600" /> REMARKABLE</h1>
          <p className="text-sm text-gray-500">
            Tes notes manuscrites, lues par l'IA locale. Corrige le texte, puis range la note.
            {aide && <> <a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Comment ça marche ?</a></>}
          </p>
          {etat && <p className={clsx('text-xs mt-1', a?.dernier_etat?.startsWith('erreur') ? 'text-red-700' : 'text-gray-500')}>{etat}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input ref={champ} type="file" accept=".rmdoc,.pdf" multiple className="hidden" aria-label="Fichiers à déposer"
            onChange={e => { const f = Array.from(e.target.files ?? []); e.target.value = ''; void deposer(f) }} />
          <button type="button" onClick={() => champ.current?.click()} disabled={!!occupe}
            title="Un fichier .rmdoc ou PDF exporté de la tablette"
            className="flex items-center gap-1 text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-60">
            {occupe === 'depot' ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />} Déposer
          </button>
          <Link to="/settings?section=set-remarkable" className="p-2 rounded-md border border-gray-300 hover:bg-gray-50" title="Régler la tablette" aria-label="Régler la tablette"><Settings size={14} /></Link>
          {a && (
            <button type="button" onClick={() => void synchroniser()} disabled={!!occupe || liste?.synchro_en_cours}
              className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-60">
              <RefreshCw size={14} className={clsx((occupe === 'synchro' || liste?.synchro_en_cours) && 'animate-spin')} /> Synchroniser
            </button>
          )}
        </div>
      </div>

      {echec && <p className="text-sm text-red-700 mb-3">{echec}</p>}
      {!liste ? (!echec && <div className="py-16 text-center text-gray-400"><Loader2 className="animate-spin mx-auto" /></div>)
        : liste.notes.length === 0 ? (
          <div className="py-16 text-center text-gray-500 text-sm">
            {a ? <>Aucune note pour l'instant. Réveille la tablette, puis clique <strong>Synchroniser</strong>.</>
              : <>Règle ta tablette dans <Link to="/settings?section=set-remarkable" className="text-blue-600 underline">Paramètres › Intégrations › reMarkable</Link>, ou dépose un fichier exporté.</>}
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-[20rem_minmax(0,1fr)] gap-4 items-start">
            <div className={clsx('space-y-3', note && 'hidden lg:block')}>
              <input type="search" value={filtre} onChange={e => setFiltre(e.target.value)} placeholder="Chercher une note" aria-label="Chercher une note"
                className="w-full border border-gray-300 rounded-md px-2 py-1.5 text-sm bg-white" />
              {dossiers.length === 0 && <p className="text-sm text-gray-500">Aucune note ne correspond.</p>}
              {dossiers.map(([d, notes]) => (
                <section key={d}>
                  <h2 className="text-xs font-semibold text-gray-500 flex items-center gap-1 mb-1"><Folder size={12} /> {d} ({notes.length})</h2>
                  <ul className="space-y-1">
                    {notes.map(n => {
                      const p = pastille(n)
                      return (
                        <li key={n.id}>
                          <button type="button" onClick={() => ouvrir(n.id)} aria-current={n.id === choisie}
                            className={clsx('w-full text-left border rounded-lg px-2.5 py-2', n.id === choisie ? 'border-teal-500 bg-teal-50' : 'border-gray-200 bg-white hover:bg-gray-50')}>
                            <span className="block text-sm font-medium truncate" title={n.nom}>{n.nom}</span>
                            <span className="flex flex-wrap items-center gap-1.5 text-[11px] text-gray-500 mt-0.5">
                              <span className={clsx('px-1.5 py-0.5 rounded-full', p.cls)}>{p.texte}</span>
                              {n.type === 'notebook' ? 'carnet' : n.type.toUpperCase()} · {n.nb_pages} p. {quand(n.modifie_tablette)}
                            </span>
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                </section>
              ))}
            </div>
            <div className={clsx('min-w-0', !note && 'hidden lg:block')}>
              {note ? <FicheNote key={note.id} noteId={note.id} version={`${note.statut}-${note.pages_lues}-${note.modifie_tablette}`}
                onFermer={() => ouvrir(null)} onChange={() => void charger()} />
                : <p className="py-16 text-center text-sm text-gray-500">Choisis une note dans la liste.</p>}
            </div>
          </div>
        )}
    </div>
  )
}
