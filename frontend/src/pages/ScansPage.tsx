/**
 * Page Scans — la boîte à scans
 * =============================
 * Tout scan y passe : capturé depuis Matothèque (eSCL) ou déposé dans le dossier de la
 * boîte par le bouton de l'appareil. Chaque ligne dit où il en est (numérisation, OCR,
 * indexé, rangé) et permet de ranger — ou de corriger un rangement avant qu'il parte.
 *
 * Plan scans, phase 5 : l'IA LOCALE lit chaque scan, propose un nom et un dossier (selon la
 * personne connectée) ; GECO peut donner un second avis (administrateur, bouton « IA GECO »,
 * consentement pour un scan sensible). RIEN ne se range sans un clic : « Confirmer », « Modifier »
 * puis « Ranger », ou « Valider les propositions sûres ».
 */
import { useCallback, useEffect, useState } from 'react'
import { usePolling } from '../hooks/usePolling'
import { AlertTriangle, CheckCheck, CheckCircle2, Eye, EyeOff, Loader2, RefreshCw, ScanLine, Settings, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { clsx } from 'clsx'
import {
  scanApi, suivreJob, extractApiError, type ScanItem, type ScanProfil, type ScanPropositionIA,
} from '../api'
import ScanModal from '../components/ged/ScanModal'
import PropositionScanIA from '../components/ged/PropositionScanIA'
import { useToast } from '../components/common/Toast'
import { confirmerTexte } from '../components/common/Confirmation'
import { useAuthStore } from '../stores/authStore'
import { useIaDestinationStore } from '../stores/iaDestinationStore'
import { estAdmin } from '../utils/acces'
import { cheminCourt, consentementRequis, enAttenteIA, pourcent, scansSurs } from '../utils/scanProposition'
import { lienAideWiki } from '../utils/aideWiki'

// Page d'aide du wiki (livre Matothèque › Utilisation), trouvée par son titre exact.
// Texte source : docs/aide/scans-proposition-ia.md.
export const PAGE_AIDE_SCANS = "Comment l'IA propose où ranger un scan"

const STATUTS: Record<ScanItem['statut'], { label: string; cls: string }> = {
  en_cours: { label: 'numérisation', cls: 'bg-blue-100 text-blue-700' },
  recu: { label: 'reçu, OCR en cours', cls: 'bg-amber-100 text-amber-700' },
  indexe: { label: 'indexé, à ranger', cls: 'bg-violet-100 text-violet-700' },
  range: { label: 'rangé', cls: 'bg-emerald-100 text-emerald-700' },
  erreur: { label: 'erreur', cls: 'bg-red-100 text-red-700' },
}

const ORIGINES: Record<ScanItem['origine'], string> = {
  escl: 'depuis Matothèque', boite: 'déposé dans la boîte', remarkable: 'depuis la reMarkable',
}

interface Choix { profil_id: string; nom: string; dossier: string }

function quand(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export default function ScansPage() {
  const toast = useToast()
  const admin = useAuthStore(s => estAdmin(s))
  const gecoActif = useIaDestinationStore(s => s.destination) === 'geco'
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_SCANS)
  const [items, setItems] = useState<ScanItem[]>([])
  const [profils, setProfils] = useState<ScanProfil[]>([])
  const [boite, setBoite] = useState('')
  const [seuil, setSeuil] = useState(0.8)
  const [tout, setTout] = useState(false)
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  // Saisie à la main (« Modifier », « Ignorer », ou pas de proposition de l'IA).
  const [choix, setChoix] = useState<Record<string, Choix>>({})
  const [ignores, setIgnores] = useState<Record<string, boolean>>({})
  const [busy, setBusy] = useState<string | null>(null)

  const charger = useCallback(async (silencieux = false) => {
    if (!silencieux) setLoading(true)
    try {
      const [r, p] = await Promise.all([scanApi.inbox(tout), scanApi.profils()])
      setItems(r.scans); setBoite(r.boite_chemin); setProfils(p.filter(x => x.actif))
      if (typeof r.seuil_sure === 'number') setSeuil(r.seuil_sure)
    } catch (e) { if (!silencieux) toast.error(extractApiError(e, 'Chargement impossible')) } finally { setLoading(false) }
  }, [tout, toast])
  useEffect(() => { void charger() }, [charger])

  // Tant qu'un scan est en cours, en OCR, ou que l'IA le lit encore, on relit toutes les 4 s.
  const enTraitement = items.some(i => i.statut === 'en_cours' || i.statut === 'recu' || enAttenteIA(i))
  usePolling(() => charger(true), { intervalle: 4000, desactive: !enTraitement, immediat: false })

  const enSaisie = (it: ScanItem) => !!choix[it.id] || ignores[it.id] || !it.proposition_ia?.local
  const saisie = (it: ScanItem): Choix => choix[it.id] ?? {
    profil_id: it.proposition?.profil_id ?? it.profil_id ?? '', nom: '', dossier: '',
  }
  const majChoix = (it: ScanItem, patch: Partial<Choix>) => setChoix(c => ({ ...c, [it.id]: { ...saisie(it), ...patch } }))
  const oublierChoix = (id: string) => setChoix(c => { const n = { ...c }; delete n[id]; return n })

  const lancerRangement = async (it: ScanItem, body: { profil_id: string; nom?: string | null; dossier?: string | null }) => {
    setBusy(it.id)
    try {
      const r = await scanApi.ranger(it.id, body)
      const job = await suivreJob(r.job_id, undefined, 1000)
      if (job.statut === 'completed') toast.success(`Rangé : ${String(job.resultat?.nom ?? '')}`)
      else toast.error(job.erreur || 'Rangement échoué')
      oublierChoix(it.id)
      await charger(true)
    } catch (e) { toast.error(extractApiError(e, 'Rangement impossible')) } finally { setBusy(null) }
  }

  const confirmer = (it: ScanItem, p: ScanPropositionIA) => {
    if (!p.profil_id) return
    void lancerRangement(it, { profil_id: p.profil_id, nom: p.nom, dossier: p.destination })
  }

  const modifier = (it: ScanItem, p: ScanPropositionIA) =>
    setChoix(c => ({ ...c, [it.id]: { profil_id: p.profil_id ?? '', nom: p.nom ?? '', dossier: p.destination ?? '' } }))

  const rangerALaMain = (it: ScanItem) => {
    const s = saisie(it)
    if (!s.profil_id) { toast.info('Choisis un profil'); return }
    void lancerRangement(it, { profil_id: s.profil_id, nom: s.nom || null, dossier: s.dossier || null })
  }

  const reproposer = async (it: ScanItem) => {
    setBusy(it.id)
    try {
      const r = await scanApi.proposerIA(it.id, { destination: 'local' })
      toast.info(r.deja_en_file ? "L'IA lit déjà ce scan." : "L'IA locale relit ce scan…")
      setIgnores(i => ({ ...i, [it.id]: false }))
      await charger(true)
    } catch (e) { toast.error(extractApiError(e, 'Demande impossible')) } finally { setBusy(null) }
  }

  const avisGeco = async (it: ScanItem) => {
    if (!await confirmerTexte(
      "Demander l'avis de GECO ?\nLe texte de ce scan (OCR) sera envoyé à l'IA externe GECO, hors de votre réseau, "
      + 'pour proposer un nom et un dossier. Rien ne sera rangé sans votre confirmation.', 'Envoyer à GECO')) return
    setBusy(it.id)
    try {
      try {
        await scanApi.proposerIA(it.id, { destination: 'geco' })
      } catch (e) {
        const avertissement = consentementRequis(e)
        if (!avertissement) throw e
        if (!await confirmerTexte(`Scan sensible\n${avertissement}`, "J'accepte l'envoi à GECO")) return
        await scanApi.proposerIA(it.id, { destination: 'geco', consentement: true })
      }
      toast.success('Avis de GECO reçu')
      await charger(true)
    } catch (e) { toast.error(extractApiError(e, "GECO n'a pas pu répondre")) } finally { setBusy(null) }
  }

  const surs = scansSurs(items)
  const validerSurs = async () => {
    const liste = surs.map(s => `• ${s.proposition_ia?.local?.nom ?? s.document?.nom ?? ''} → ${cheminCourt(s.proposition_ia?.local?.destination)}`).join('\n')
    if (!await confirmerTexte(`Ranger ${surs.length} scan(s) comme l'IA le propose ?\n${liste}`, 'Ranger')) return
    setBusy('surs')
    try {
      const r = await scanApi.rangerSures(surs.map(s => s.id))
      toast.success(`${r.jobs.length} rangement(s) lancé(s)${r.ignores ? `, ${r.ignores} laissé(s) (proposition changée entre-temps)` : ''}`)
      await Promise.all(r.jobs.map(j => suivreJob(j.job_id, undefined, 1000).catch(() => null)))
      await charger(true)
    } catch (e) { toast.error(extractApiError(e, 'Rangement impossible')) } finally { setBusy(null) }
  }

  const retirer = async (it: ScanItem) => {
    if (!await confirmerTexte('Retirer cette ligne de la boîte ? Le document, lui, reste dans la GED.')) return
    try { await scanApi.retirer(it.id); await charger(true) } catch (e) { toast.error(extractApiError(e)) }
  }

  return (
    <div className="p-3 sm:p-6 max-w-5xl mx-auto">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2"><ScanLine size={20} className="text-teal-600" /> Scans</h1>
          <p className="text-sm text-gray-500">
            La boîte à scans : ce qui vient d'être numérisé, où ça en est, et où le ranger. L'IA propose un nom et un
            dossier ; vous validez.
            {aide && <> <a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Comment ça marche ?</a></>}
            {boite ? <> Dossier de dépôt : <code className="text-xs bg-gray-100 px-1 rounded">{boite}</code>.</> : <> Aucun dossier de dépôt configuré (<Link to="/settings?section=set-sources" className="text-blue-600 underline">Paramètres</Link>).</>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {surs.length > 0 && (
            <button type="button" onClick={() => void validerSurs()} disabled={busy === 'surs'}
              className="flex items-center gap-1 text-sm px-3 py-1.5 rounded-lg bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-60"
              title={`Propositions de l'IA locale avec une confiance d'au moins ${pourcent(seuil)} (réglable dans Paramètres)`}>
              {busy === 'surs' ? <Loader2 size={14} className="animate-spin" /> : <CheckCheck size={15} />} Valider les propositions sûres ({surs.length})
            </button>
          )}
          <button type="button" onClick={() => setTout(t => !t)} className="flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-300 hover:bg-gray-50" title={tout ? 'Masquer les scans rangés' : 'Afficher aussi les scans rangés'}>
            {tout ? <EyeOff size={13} /> : <Eye size={13} />} {tout ? 'Masquer les rangés' : 'Voir les rangés'}
          </button>
          <button type="button" onClick={() => void charger()} className="p-1.5 rounded-md border border-gray-300 hover:bg-gray-50" title="Actualiser"><RefreshCw size={14} /></button>
          <Link to="/settings?section=set-sources" className="p-1.5 rounded-md border border-gray-300 hover:bg-gray-50" title="Scanners & profils"><Settings size={14} /></Link>
          <button type="button" onClick={() => setModal(true)} className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg bg-teal-600 text-white hover:bg-teal-700">
            <ScanLine size={15} /> Scanner
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-16 text-center text-gray-400"><Loader2 className="animate-spin mx-auto" /></div>
      ) : items.length === 0 ? (
        <div className="py-16 text-center text-gray-500 text-sm">
          Rien dans la boîte. Clique <strong>Scanner</strong>, ou dépose un PDF dans le dossier de la boîte.
        </div>
      ) : (
        <ul className="space-y-2">
          {items.map(it => {
            const st = STATUTS[it.statut]
            const s = saisie(it)
            const peutRanger = it.statut === 'indexe' || (it.statut === 'erreur' && !!it.document)
            const profilSaisi = profils.find(p => p.id === s.profil_id)
            return (
              <li key={it.id} className={clsx('border rounded-lg p-3 bg-white', it.statut === 'erreur' ? 'border-red-200' : 'border-gray-200')}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className={clsx('text-xs px-2 py-0.5 rounded-full font-medium', st.cls)}>{st.label}</span>
                  <span className="text-xs text-gray-400">{ORIGINES[it.origine]} · {quand(it.created_at)}{it.nb_pages ? ` · ${it.nb_pages} p.` : ''}</span>
                  <span className="flex-1" />
                  {it.document && (
                    <Link to={`/ged?doc=${it.document.id}`} className="text-xs text-blue-600 hover:underline flex items-center gap-1"><Eye size={12} /> voir dans la GED</Link>
                  )}
                  <button type="button" onClick={() => retirer(it)} className="p-1 text-gray-400 hover:text-red-600" title="Retirer de la boîte"><Trash2 size={14} /></button>
                </div>
                {it.document ? (
                  <div className="mt-1.5">
                    <div className="text-sm font-medium truncate">{it.document.nom}</div>
                    <div className="text-xs text-gray-500 truncate">{it.document.chemin}</div>
                    {(it.document.categorie || it.document.tags.length > 0) && (
                      <div className="text-xs text-gray-600 mt-1">
                        {it.document.categorie && <span className="mr-2">catégorie : <strong>{it.document.categorie}</strong></span>}
                        {it.document.tags.map(t => <span key={t} className="inline-block mr-1 px-1.5 py-0.5 bg-gray-100 rounded text-[11px]">{t}</span>)}
                      </div>
                    )}
                  </div>
                ) : it.statut === 'en_cours' ? (
                  <p className="text-sm text-gray-600 mt-1.5 flex items-center gap-1.5"><Loader2 size={13} className="animate-spin" /> Numérisation en cours — pages capturées : {it.nb_pages}</p>
                ) : null}
                {it.erreur && <p className="text-xs text-red-700 mt-1.5 flex items-center gap-1"><AlertTriangle size={12} /> {it.erreur}</p>}
                {it.statut === 'range' && (
                  <p className="text-xs text-emerald-700 mt-1.5 flex items-center gap-1"><CheckCircle2 size={12} /> rangé le {quand(it.range_at)}</p>
                )}

                {peutRanger && (
                  <div className="mt-2 pt-2 border-t border-gray-100 space-y-2">
                    {!ignores[it.id] && !choix[it.id] && (
                      <PropositionScanIA item={it} gecoPossible={admin && gecoActif} busy={busy === it.id}
                        onConfirmer={p => confirmer(it, p)} onModifier={p => modifier(it, p)}
                        onIgnorer={() => setIgnores(i => ({ ...i, [it.id]: true }))}
                        onReproposer={() => void reproposer(it)} onGeco={() => void avisGeco(it)} />
                    )}
                    {enSaisie(it) && (
                      <div className="flex flex-wrap items-center gap-2">
                        {it.proposition && !choix[it.id] && !it.proposition_ia?.local && (
                          <span className="text-xs text-violet-700" title={it.proposition.raisons.join(' · ')}>
                            mots-clés : <strong>{it.proposition.nom}</strong>
                          </span>
                        )}
                        <select value={s.profil_id} onChange={e => majChoix(it, { profil_id: e.target.value, dossier: '' })}
                          className="text-sm border border-gray-300 rounded-md px-2 py-1 bg-white" aria-label="Profil de rangement">
                          <option value="">— profil —</option>
                          {profils.map(p => <option key={p.id} value={p.id}>{p.icone ? `${p.icone} ` : ''}{p.nom}{p.a_moi ? ' (à moi)' : ''} → {p.destination}</option>)}
                        </select>
                        <input value={s.dossier} onChange={e => majChoix(it, { dossier: e.target.value })}
                          placeholder={profilSaisi ? `dossier (défaut : ${profilSaisi.destination})` : 'dossier (défaut : celui du profil)'}
                          aria-label="Dossier de rangement" className="text-sm border border-gray-300 rounded-md px-2 py-1 flex-1 min-w-[12rem]" />
                        <input value={s.nom} onChange={e => majChoix(it, { nom: e.target.value })}
                          placeholder="nom (optionnel, sinon selon le profil)" aria-label="Nom du fichier"
                          className="text-sm border border-gray-300 rounded-md px-2 py-1 flex-1 min-w-[12rem]" />
                        <button type="button" onClick={() => rangerALaMain(it)} disabled={busy === it.id || !s.profil_id}
                          className="text-sm px-3 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60 flex items-center gap-1">
                          {busy === it.id ? <Loader2 size={13} className="animate-spin" /> : null} Ranger
                        </button>
                        {(choix[it.id] || ignores[it.id]) && it.proposition_ia?.local && (
                          <button type="button" className="text-xs text-gray-600 hover:underline"
                            onClick={() => { oublierChoix(it.id); setIgnores(i => ({ ...i, [it.id]: false })) }}>
                            revoir la proposition de l'IA
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}

      <ScanModal open={modal} onClose={() => setModal(false)} onDone={() => void charger(true)} />
    </div>
  )
}
