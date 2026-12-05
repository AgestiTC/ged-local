/**
 * SourcesManager — Sources de fichiers (local / SMB) + exploration + indexation
 * Remplace la saisie manuelle de chemin : on déclare un serveur (NAS…), on liste
 * ses partages, on parcourt, et on indexe le dossier choisi. Identifiants chiffrés
 * côté backend (jamais renvoyés au front).
 */
import { useEffect, useState } from 'react'
import {
  Clock, FileX, HardDrive, Plus, RefreshCw, Server, Trash2, Pencil,
} from 'lucide-react'
import { sourcesApi, suivreJob, extractApiError, type Source, type SourceInput, type SyncRecap } from '../../api'
import { useToast } from '../common/Toast'
import IndexedFolders from './IndexedFolders'
import ExplorerSource from './ExplorerSource'
import AbsentsModal from './AbsentsModal'
import PartagesSource from './PartagesSource'
import { INTERVALLES, depuis } from './sourcesFormat'

/** Un chemin collé (`\\192.168.42.200\Partage\…` ou `smb://hôte/…`) → le serveur seul : le champ
 * n'attend que l'hôte, le dossier se choisit en parcourant la source (16/11/2026 : « Name or service not known »). */
export function hoteSeul(saisie: string): string {
  const t = saisie.trim()
  const m = /^(?:smb:)?[\\/]{2}([^\\/]+)/i.exec(t)
  return m ? m[1] : saisie
}

const FORM_VIDE: SourceInput = { libelle: '', type: 'smb', hote: '', identifiant: '', secret: '', chemin_base: '', usage: 'ged' }

/**
 * Des fichiers détectés mais pas indexés : ça se dit EN PREMIER, et en rouge. Avant (audit du
 * 28/09/2026, H5), « +50 nouveau(x) » s'affichait alors que 15 avaient échoué — on les croyait
 * dans l'index. Ils restent à traiter : la synchro suivante les retente.
 */
const texteEchecs = (n: number) =>
  `⚠ ${n} fichier${n > 1 ? 's' : ''} en échec, non indexé${n > 1 ? 's' : ''} — retenté${n > 1 ? 's' : ''} à la prochaine synchro`

/** Agrège les récaps par périmètre en une phrase unique. */
function resumeRecap(recap?: Record<string, SyncRecap> | null): string | null {
  const vals = Object.values(recap || {})
  if (!vals.length) return null
  const t = vals.reduce((a, r) => ({
    nouveaux: a.nouveaux + (r.nouveaux || 0), modifies: a.modifies + (r.modifies || 0),
    absents: a.absents + (r.absents || 0), deplaces: a.deplaces + (r.deplaces || 0),
    revenus: a.revenus + (r.revenus || 0), inchanges: a.inchanges + (r.inchanges || 0),
    echecs: a.echecs + (r.echecs || 0), copies: a.copies + (r.copies || 0),
  }), { nouveaux: 0, modifies: 0, absents: 0, deplaces: 0, revenus: 0, inchanges: 0, echecs: 0, copies: 0 })
  const parts = [
    t.nouveaux && `+${t.nouveaux} nouveau(x)`, t.copies && `${t.copies} copie(s) reconnue(s)`,
    t.modifies && `~${t.modifies} modifié(s)`,
    t.deplaces && `↔${t.deplaces} déplacé(s)`, t.revenus && `⟲${t.revenus} revenu(s)`,
    t.absents && `−${t.absents} absent(s)`,
  ].filter(Boolean) as string[]
  let texte = parts.length ? `${parts.join(' · ')} — ${t.inchanges} inchangé(s)` : `Aucun écart — ${t.inchanges} à jour`
  // Dossiers que le NAS a refusé d'ouvrir : non lus, leurs documents restent tels quels (jamais « absents »).
  const illisibles = vals.reduce((n, r) => n + (r.nb_dossiers_illisibles || 0), 0)
  if (illisibles) texte = `⚠ ${illisibles} dossier${illisibles > 1 ? 's' : ''} non lu${illisibles > 1 ? 's' : ''} (droits du compte) · ${texte}`
  return t.echecs ? `${texteEchecs(t.echecs)} · ${texte}` : texte
}

/** Les fichiers en échec nommés, pour l'info-bulle : de quoi aller voir. */
function fichiersEnEchec(recap?: Record<string, SyncRecap> | null): string | undefined {
  const noms = Object.values(recap || {}).flatMap(r => r.fichiers_en_echec || [])
  const dossiers = Object.values(recap || {}).flatMap(r => r.dossiers_illisibles || [])
  const blocs = [noms.length ? `En échec :\n${noms.join('\n')}` : '',
    dossiers.length ? `Dossiers non lus (droits du compte) :\n${dossiers.join('\n')}` : ''].filter(Boolean)
  return blocs.length ? blocs.join('\n\n') : undefined
}

export default function SourcesManager() {
  const toast = useToast()
  const [sources, setSources] = useState<Source[]>([])
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState<SourceInput>(FORM_VIDE)
  const [editId, setEditId] = useState<string | null>(null)   // null = création ; sinon édition
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)

  // Explorateur
  const [indexedSrc, setIndexedSrc] = useState<Source | null>(null)
  const [explore, setExplore] = useState<Source | null>(null)
  const [reindexing, setReindexing] = useState<string | null>(null)   // id de la source en ré-indexation
  const [syncing, setSyncing] = useState<string | null>(null)         // id de la source en synchro
  const [recap, setRecap] = useState<Record<string, string>>({})      // récap du dernier diff, par source
  const [nbAbsents, setNbAbsents] = useState<Record<string, number>>({})  // compteur de disparus par source
  const [revueAbsents, setRevueAbsents] = useState<Source | null>(null)   // source dont on revoit les absents

  // Compte les documents disparus (statut='absent') de chaque source → badge de revue.
  const chargerAbsents = (liste: Source[]) => {
    liste.forEach(s => sourcesApi.absents(s.id)
      .then(d => setNbAbsents(m => ({ ...m, [s.id]: d.total })))
      .catch(() => {}))
  }
  // Ne montre ici que les sources local/smb : les comptes cloud (gdrive…) se gèrent dans
  // « Connecteurs cloud » (leurs boutons Explorer/Synchroniser ne s'appliquent pas).
  const charger = () => sourcesApi.list()
    .then(l => l.filter(s => s.type === 'local' || s.type === 'smb'))
    .then(l => { setSources(l); chargerAbsents(l) }).catch(() => {})
  useEffect(() => { charger() }, [])

  const tester = async () => {
    setTesting(true)
    try {
      const r = await sourcesApi.test(form)
      r.ok ? toast.success(form.type === 'smb' ? `Connexion OK — ${r.partages?.length ?? 0} partage(s)` : 'Dossier accessible')
           : toast.error(`Échec : ${r.erreur ?? 'inaccessible'}`)
    } catch (e) { toast.error(extractApiError(e, 'Test échoué')) } finally { setTesting(false) }
  }

  // Ouvre le formulaire en ÉDITION, pré-rempli depuis la source (le secret n'est jamais
  // renvoyé par le backend → champ mot de passe vide = « laisser inchangé »).
  const editer = (s: Source) => {
    fermerExplorateur(); setIndexedSrc(null)
    setEditId(s.id)
    setForm({
      // Le formulaire ne gère que local/smb ; les comptes cloud (gdrive) se gèrent dans Connecteurs.
      libelle: s.libelle, type: (s.type === 'smb' ? 'smb' : 'local'),
      hote: s.hote ?? '', identifiant: s.identifiant ?? '', secret: '',
      chemin_base: s.chemin_base ?? '', usage: s.usage ?? 'ged',
    })
    setShowForm(true)
  }

  const fermerForm = () => { setShowForm(false); setForm(FORM_VIDE); setEditId(null) }

  const enregistrer = async () => {
    if (!form.libelle.trim()) { toast.error('Donne un libellé'); return }
    setSaving(true)
    try {
      if (editId) {
        await sourcesApi.update(editId, form)
        toast.success('Source modifiée')
      } else {
        await sourcesApi.create(form)
        toast.success('Source ajoutée')
      }
      fermerForm(); charger()
    } catch (e) { toast.error(extractApiError(e, editId ? 'Modification échouée' : 'Création échouée')) } finally { setSaving(false) }
  }

  const supprimer = async (id: string) => {
    try { await sourcesApi.remove(id); charger(); if (explore?.id === id) fermerExplorateur() }
    catch (e) { toast.error(extractApiError(e, 'Suppression échouée')) }
  }

  const ouvrirExplorateur = (s: Source) => setExplore(s)
  const fermerExplorateur = () => setExplore(null)

  // Re-scanne d'un clic tous les dossiers déjà indexés de la source (rattrape les nouveautés).
  const reindexer = async (s: Source) => {
    setReindexing(s.id)
    try {
      const r = await sourcesApi.reindex(s.id)
      toast.success(r.message)
    } catch (e) { toast.error(extractApiError(e, 'Ré-indexation impossible')) } finally { setReindexing(null) }
  }

  // Règle la fréquence de synchro automatique. Mise à jour optimiste de la liste locale pour
  // que le sélecteur réagisse immédiatement (pas de rechargement complet).
  const reglerSync = async (s: Source, minutes: number) => {
    try {
      const maj = await sourcesApi.setSyncConfig(s.id, minutes || null)
      setSources(list => list.map(x => (x.id === s.id ? maj : x)))
      toast.success(minutes ? `Synchro auto : ${INTERVALLES.find(i => i.min === minutes)?.label.toLowerCase()}` : 'Synchro auto désactivée')
    } catch (e) { toast.error(extractApiError(e, 'Réglage impossible')) }
  }

  // Synchro incrémentale : lance un job par dossier indexé, puis agrège leurs résultats pour
  // afficher ce qui a RÉELLEMENT changé (une synchro à vide doit se voir comme telle).
  const synchroniser = async (s: Source) => {
    setSyncing(s.id)
    setRecap(r => ({ ...r, [s.id]: 'Comparaison en cours…' }))
    try {
      const { job_ids, nb, message } = await sourcesApi.sync(s.id)
      if (!job_ids.length) { toast.info(message); setRecap(r => ({ ...r, [s.id]: message })); return }
      toast.success(`Synchronisation lancée — ${nb} dossier(s) comparés`)

      const total = { nouveaux: 0, modifies: 0, absents: 0, deplaces: 0, revenus: 0, inchanges: 0, echecs: 0 }
      const echecs: string[] = []
      await Promise.all(job_ids.map(async id => {
        try {
          const job = await suivreJob(id)
          if (job.statut === 'failed') { echecs.push(job.erreur || 'échec'); return }
          const r = (job.resultat || {}) as Partial<typeof total>
          for (const k of Object.keys(total) as (keyof typeof total)[]) total[k] += r[k] ?? 0
        } catch { echecs.push('job introuvable') }
      }))

      const parts = [
        total.nouveaux && `+${total.nouveaux} nouveau(x)`,
        total.modifies && `~${total.modifies} modifié(s)`,
        total.deplaces && `↔${total.deplaces} déplacé(s)`,
        total.revenus && `⟲${total.revenus} revenu(s)`,
        total.absents && `−${total.absents} absent(s)`,
      ].filter(Boolean) as string[]
      const base = parts.length
        ? `${parts.join(' · ')} — ${total.inchanges} inchangé(s)`
        : `Aucun écart — ${total.inchanges} fichier(s) déjà à jour`
      const texte = total.echecs ? `${texteEchecs(total.echecs)} · ${base}` : base
      setRecap(r => ({ ...r, [s.id]: echecs.length ? `⚠ ${echecs[0]} · ${texte}` : texte }))
      if (total.echecs) toast.error(texteEchecs(total.echecs).replace('⚠ ', ''))
      // Rafraîchit le compteur de disparus (une synchro peut en produire).
      sourcesApi.absents(s.id).then(d => setNbAbsents(m => ({ ...m, [s.id]: d.total }))).catch(() => {})
      if (echecs.length) toast.error(echecs[0])
    } catch (e) {
      const msg = extractApiError(e, 'Synchronisation impossible')
      setRecap(r => ({ ...r, [s.id]: `⚠ ${msg}` }))
      toast.error(msg)
    } finally { setSyncing(null) }
  }

  return (
    <div className="space-y-3">
      {/* Liste des sources */}
      <div className="space-y-2">
        {sources.map(s => (
          <div key={s.id} className="border border-gray-200 rounded-lg p-2.5">
            <div className="flex items-center gap-2">
              {s.type === 'smb' ? <Server size={16} className="text-blue-600 shrink-0" /> : <HardDrive size={16} className="text-gray-500 shrink-0" />}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium truncate">
                  {s.libelle}
                  {s.usage === 'rangement' && (
                    <span title="Réservée au Rangement : la GED ne s'en sert jamais (ni lecture, ni indexation)."
                      className="ml-2 text-[10px] px-1.5 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-700 align-middle">
                      Rangement
                    </span>
                  )}
                </p>
                <p className="text-xs text-gray-400 truncate">
                  {s.type === 'smb' ? `\\\\${s.hote}${s.identifiant ? ` (${s.identifiant})` : ' (invité)'}` : s.chemin_base}
                </p>
              </div>
              <button type="button" onClick={() => { setIndexedSrc(null); ouvrirExplorateur(s) }} className="text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 shrink-0">Explorer</button>
              {s.usage !== 'rangement' && (<>
              <button type="button" onClick={() => { fermerExplorateur(); setIndexedSrc(s) }} className="text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 shrink-0">Indexés</button>
              {/* Action principale : ne traite QUE les écarts (rien à faire = quasi gratuit). */}
              <button type="button" onClick={() => synchroniser(s)} disabled={syncing === s.id}
                title="Comparer la source à l'index et ne traiter que les écarts : fichiers ajoutés, modifiés, déplacés ou disparus. Sans changement, rien n'est téléchargé."
                className="text-xs px-2 py-1 rounded-md border border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 disabled:opacity-50 shrink-0 flex items-center gap-1">
                <RefreshCw size={12} className={syncing === s.id ? 'animate-spin' : ''} /> {syncing === s.id ? '…' : 'Synchroniser'}
              </button>
              {/* Secours : re-scan complet, utile si l'index a dérivé ou après un incident. */}
              <button type="button" onClick={() => reindexer(s)} disabled={reindexing === s.id}
                title="Re-scan COMPLET des dossiers déjà indexés (plus lent : relit tous les fichiers). À réserver aux cas où l'index a dérivé — sinon préfère « Synchroniser »."
                className="text-xs px-2 py-1 rounded-md text-gray-500 hover:bg-gray-50 disabled:opacity-50 shrink-0">
                {reindexing === s.id ? '…' : 'Réindexer'}
              </button>
              </>)}
              <button type="button" onClick={() => editer(s)} title="Modifier / renommer" className="p-1 text-gray-400 hover:text-blue-600 shrink-0"><Pencil size={15} /></button>
              <button type="button" onClick={() => supprimer(s.id)} title="Supprimer" className="p-1 text-gray-400 hover:text-red-500 shrink-0"><Trash2 size={15} /></button>
            </div>
            {/* Planification + dernier résultat connu. `recap` (état local) prend le pas pendant
                et juste après une synchro manuelle ; sinon on affiche ce qu'a consigné le worker. */}
            {s.usage !== 'rangement' && (
            <div className="flex items-center gap-2 mt-1.5 pl-6 flex-wrap">
              <label className="text-xs text-gray-500 flex items-center gap-1.5">
                <Clock size={12} className="text-gray-400" />
                Synchro auto
                <select
                  value={s.sync_intervalle_minutes || 0}
                  onChange={e => reglerSync(s, Number(e.target.value))}
                  title="Fréquence à laquelle Matothèque compare seule cette source à l'index. Sans écart, l'opération ne transfère rien."
                  className="text-xs border border-gray-200 rounded px-1.5 py-0.5 bg-white text-gray-700"
                >
                  {INTERVALLES.map(i => <option key={i.min} value={i.min}>{i.label}</option>)}
                </select>
              </label>
              {(s.sync_intervalle_minutes || 0) > 0 && (
                <span className="text-xs text-gray-400">dernière : {depuis(s.dernier_sync)}</span>
              )}
              {(nbAbsents[s.id] || 0) > 0 && (
                <button type="button" onClick={() => setRevueAbsents(s)}
                  title="Documents disparus du NAS (à retirer de l'index)"
                  className="text-xs px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-700 hover:bg-amber-100 flex items-center gap-1">
                  <FileX size={11} /> {nbAbsents[s.id]} disparu(s)
                </button>
              )}
            </div>
            )}
            {(() => {
              // Le bilan en direct (juste après « Synchroniser ») prime ; sinon le dernier
              // mémorisé. Le rouge vaut pour les DEUX : un échec relu à l'ouverture de la page
              // ne doit pas passer en gris.
              const bilan = recap[s.id] || resumeRecap(s.dernier_sync_recap)
              if (!bilan) return null
              return (
                <p title={fichiersEnEchec(s.dernier_sync_recap)}
                  className={`text-xs mt-1 pl-6 ${bilan.startsWith('⚠') ? 'text-red-600' : 'text-gray-500'}`}>
                  {bilan}
                </p>
              )
            })()}
            {s.type === 'smb' && s.usage !== 'rangement' && <PartagesSource source={s} />}
          </div>
        ))}
        {sources.length === 0 && <p className="text-xs text-gray-400 py-2">Aucune source. Ajoute ton NAS pour indexer ses partages.</p>}
      </div>

      {/* Panneau « dossiers indexés » de la source sélectionnée */}
      {indexedSrc && <IndexedFolders source={indexedSrc} onClose={() => setIndexedSrc(null)} />}

      {revueAbsents && (
        <AbsentsModal source={revueAbsents} onClose={() => setRevueAbsents(null)}
          onPurge={() => sourcesApi.absents(revueAbsents.id).then(d => setNbAbsents(m => ({ ...m, [revueAbsents.id]: d.total }))).catch(() => {})} />
      )}

      {/* Bouton + formulaire d'ajout */}
      {!showForm ? (
        <button type="button" onClick={() => { setEditId(null); setForm(FORM_VIDE); setShowForm(true) }} className="flex items-center gap-1.5 text-sm px-3 py-2 rounded-lg border border-dashed border-gray-300 text-gray-600 hover:bg-gray-50 w-full justify-center">
          <Plus size={15} /> Ajouter une source
        </button>
      ) : (
        <div className="border border-gray-200 rounded-lg p-3 space-y-2 bg-gray-50">
          <p className="text-sm font-medium text-gray-700">{editId ? 'Modifier la source' : 'Nouvelle source'}</p>
          <div className="flex gap-2">
            {(['smb', 'local'] as const).map(t => (
              <button key={t} type="button" onClick={() => setForm(f => ({ ...f, type: t }))}
                className={`flex-1 text-sm py-1.5 rounded-md border ${form.type === t ? 'bg-blue-600 text-white border-blue-600' : 'border-gray-200 text-gray-600'}`}>
                {t === 'smb' ? 'Serveur réseau (SMB)' : 'Dossier local (monté)'}
              </button>
            ))}
          </div>
          <input type="text" placeholder="Libellé (ex: NAS-MATO)" value={form.libelle}
            onChange={e => setForm(f => ({ ...f, libelle: e.target.value }))}
            className="w-full text-sm border border-gray-200 rounded-md px-2 py-1.5" />
          {form.type === 'smb' ? (
            <>
              <input type="text" placeholder="Hôte / IP (ex: 192.168.42.200)" value={form.hote ?? ''}
                onChange={e => { const hote = hoteSeul(e.target.value); setForm(f => ({ ...f, hote })) }}
                title="Le serveur seul : le dossier se choisit ensuite, en parcourant la source"
                className="w-full text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono" />
              <div className="flex gap-2">
                <input type="text" placeholder="Identifiant (vide = invité)" value={form.identifiant ?? ''}
                  onChange={e => setForm(f => ({ ...f, identifiant: e.target.value }))}
                  className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5" />
                <input type="password" placeholder={editId ? 'Mot de passe (vide = inchangé)' : 'Mot de passe / token'} value={form.secret ?? ''}
                  onChange={e => setForm(f => ({ ...f, secret: e.target.value }))}
                  className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5" />
              </div>
              <p className="text-xs text-gray-400">🔒 Le mot de passe est chiffré en base (jamais renvoyé).
                {editId && ' Laisse le champ vide pour le conserver, ou re-saisis-le si l\'exploration échoue.'}</p>
              <label className="flex items-start gap-2 text-xs text-gray-600">
                <input type="checkbox" className="mt-0.5" checked={form.usage === 'rangement'}
                  onChange={e => setForm(f => ({ ...f, usage: e.target.checked ? 'rangement' : 'ged' }))} />
                <span>Réservée au <b>Rangement</b> (compte qui a le droit d'écrire, ex. <span className="font-mono">svc-rangement</span>).
                  La GED ne s'en sert jamais : ni pour lire ses documents, ni pour indexer.</span>
              </label>
            </>
          ) : (
            <input type="text" placeholder="Chemin dans le conteneur (ex: /app/documents)" value={form.chemin_base ?? ''}
              onChange={e => setForm(f => ({ ...f, chemin_base: e.target.value }))}
              className="w-full text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono" />
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={fermerForm} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 text-gray-600">Annuler</button>
            <button type="button" onClick={tester} disabled={testing} className="text-sm px-3 py-1.5 rounded-md border border-gray-300 text-gray-700 hover:bg-gray-100 disabled:opacity-50">{testing ? 'Test…' : 'Tester'}</button>
            <button type="button" onClick={enregistrer} disabled={saving} className="text-sm px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">{saving ? '…' : (editId ? 'Enregistrer' : 'Ajouter')}</button>
          </div>
        </div>
      )}

      {/* Explorateur */}
      {explore && (
        <ExplorerSource key={explore.id} source={explore} onClose={fermerExplorateur}
          onModifier={s => { fermerExplorateur(); editer(s) }} />
      )}
    </div>
  )
}
