/**
 * CorbeilleMails — corbeille et suppression définitive, à la main (plan mails-ecrire-boite, étape 4, décision B1).
 *
 * - « Supprimer » met le mail dans la CORBEILLE DU SERVEUR (le téléphone le voit là) : c'est un déplacement, journalisé
 *   dans la suite du mail et annulable (« Restaurer ») ; la corbeille devient suivie, le mail reste visible sous elle.
 * - Dans la corbeille : « Restaurer » (retour au dossier d'origine, sinon la réception) et « Supprimer définitivement »
 *   (IRRÉVERSIBLE : `\Deleted` + `EXPUNGE`) — confirmation simple pour un mail, texte « SUPPRIMER » dès deux ; refusé par le
 *   serveur si une pièce jointe n'est pas rangée dans la GED et que le mail n'y est pas archivé (il le dit).
 * - « Vider la corbeille… » : tout, ou seulement les mails de plus de N jours, depuis le serveur ; texte « SUPPRIMER »
 *   toujours ; les suppressions définitives des 30 derniers jours (la trace) sont listées dans la fenêtre.
 */
import { useEffect, useState } from 'react'
import { clsx } from 'clsx'
import { Eraser, Loader2, RotateCcw, Trash2 } from 'lucide-react'
import Fenetre from '../common/Fenetre'
import { confirmerTexte, saisirTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import { extractApiError, mailApi, type MailDossier, type MailTraceSuppression } from '../../api'
import { dateCourte } from '../../utils/mails'

export const TEXTE_CONFIRMATION = 'SUPPRIMER'

/** La vue courante est-elle la corbeille du serveur ? (dossier `\Trash`, ou reconnu par son nom à la relève) */
export function estDansLaCorbeille(dossier: { usage: string | null } | null | undefined): boolean {
  return dossier?.usage === 'trash'
}

/** Le texte tapé vaut-il la confirmation ? Casse et espaces indifférents. */
export function confirmationValide(texte: string | null | undefined): boolean {
  return (texte ?? '').trim().toUpperCase() === TEXTE_CONFIRMATION
}

type Variante = 'bouton' | 'lien'
const CLASSES: Record<Variante, string> = {
  bouton: 'flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50 disabled:opacity-50',
  lien: 'inline-flex items-center gap-1 underline underline-offset-2 hover:text-amber-950 disabled:opacity-50',
}
const CLASSES_DANGER: Record<Variante, string> = {
  bouton: 'flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-red-200 text-red-700 hover:bg-red-50 disabled:opacity-50',
  lien: 'inline-flex items-center gap-1 underline underline-offset-2 text-red-800 hover:text-red-950 disabled:opacity-50',
}
const ICONE = { bouton: 12, lien: 11 }

/** « Supprimer » : vers la corbeille du serveur. Un mail (volet de lecture) ou la sélection (bandeau). */
export function BoutonSupprimer({ mails, variante, onFait }: { mails: { id: string }[]; variante: Variante; onFait: () => void }) {
  const toast = useToast()
  const [envoi, setEnvoi] = useState(false)
  const supprimer = async () => {
    setEnvoi(true)
    try {
      const r = await mailApi.supprimerMails(mails.map(m => m.id))
      toast.success(r.supprimes > 1
        ? `${r.supprimes} mails mis à la corbeille du serveur (« ${r.dossier.chemin} »). Restaurer : depuis la corbeille.`
        : `Mail mis à la corbeille du serveur (« ${r.dossier.chemin} »). Restaurer : depuis la corbeille, ou « Restaurer » dans sa suite.`)
      onFait()
    } catch (e) {
      toast.error(extractApiError(e, 'Suppression impossible'))
    } finally {
      setEnvoi(false)
    }
  }
  return (
    <button type="button" onClick={() => void supprimer()} disabled={envoi || mails.length === 0} className={CLASSES[variante]}
      title="Met le mail dans la corbeille du serveur (visible sur le téléphone) ; annulable depuis la corbeille">
      {envoi ? <Loader2 size={ICONE[variante]} className="animate-spin" /> : <Trash2 size={ICONE[variante]} />} Supprimer
    </button>
  )
}

/** Dans la corbeille : « Restaurer » et « Supprimer définitivement » (confirmation simple à 1, texte dès 2). */
export function BoutonsCorbeille({ mails, variante, onFait, definitif: avecDefinitif = true }: {
  mails: { id: string; objet?: string | null }[]; variante: Variante; onFait: () => void
  /** Boîte commune : la suppression définitive est réservée au propriétaire de la boîte. */
  definitif?: boolean
}) {
  const toast = useToast()
  const [envoi, setEnvoi] = useState<'restaurer' | 'definitif' | null>(null)
  const ids = mails.map(m => m.id)
  const restaurer = async () => {
    setEnvoi('restaurer')
    try {
      const r = await mailApi.restaurerMails(ids)
      toast.success(r.restaures > 1 ? `${r.restaures} mails restaurés (sortis de la corbeille du serveur).` : 'Mail restauré : il est sorti de la corbeille du serveur.')
      onFait()
    } catch (e) {
      toast.error(extractApiError(e, 'Restauration impossible'))
    } finally {
      setEnvoi(null)
    }
  }
  const definitif = async () => {
    let confirmation: string | undefined
    if (mails.length === 1) {
      const ok = await confirmerTexte(
        `Supprimer définitivement « ${mails[0].objet || '(sans objet)'} » ?\nLe mail n'existera plus sur le serveur ni sur vos appareils. Ce geste ne se défait pas ; une trace est gardée 30 jours.`,
        'Supprimer définitivement')
      if (!ok) return
    } else {
      const texte = await saisirTexte(`Tapez ${TEXTE_CONFIRMATION} pour supprimer définitivement ${mails.length} mails du serveur (irréversible ; trace gardée 30 jours) :`)
      if (texte === null) return
      if (!confirmationValide(texte)) { toast.info('Suppression annulée : le texte ne correspond pas.'); return }
      confirmation = TEXTE_CONFIRMATION
    }
    setEnvoi('definitif')
    try {
      const r = await mailApi.supprimerDefinitivement(ids, confirmation)
      toast.success(r.supprimes > 1 ? `${r.supprimes} mails supprimés définitivement du serveur. Trace gardée 30 jours.` : 'Mail supprimé définitivement du serveur. Trace gardée 30 jours.')
      onFait()
    } catch (e) {
      toast.error(extractApiError(e, 'Suppression définitive impossible'))
    } finally {
      setEnvoi(null)
    }
  }
  return (
    <>
      <button type="button" onClick={() => void restaurer()} disabled={envoi !== null || ids.length === 0} className={CLASSES[variante]}
        title="Sort le mail de la corbeille du serveur : retour dans son dossier d'origine, sinon dans la réception">
        {envoi === 'restaurer' ? <Loader2 size={ICONE[variante]} className="animate-spin" /> : <RotateCcw size={ICONE[variante]} />} Restaurer
      </button>
      {avecDefinitif && <button type="button" onClick={() => void definitif()} disabled={envoi !== null || ids.length === 0} className={CLASSES_DANGER[variante]}
        title="Irréversible : le mail n'existera plus sur le serveur. Refusé si une pièce jointe n'est pas rangée et que le mail n'est pas archivé dans la GED">
        {envoi === 'definitif' ? <Loader2 size={ICONE[variante]} className="animate-spin" /> : <Eraser size={ICONE[variante]} />} Supprimer définitivement
      </button>}
    </>
  )
}

/** « Vider la corbeille… » : fenêtre (tout / plus vieux que N jours, texte SUPPRIMER, trace des 30 derniers jours). */
export function ViderCorbeille({ dossier, onFait }: { dossier: MailDossier; onFait: () => void }) {
  const toast = useToast()
  const [ouvert, setOuvert] = useState(false)
  const [mode, setMode] = useState<'tout' | 'jours'>('tout')
  const [jours, setJours] = useState(30)
  const [texte, setTexte] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const [traces, setTraces] = useState<MailTraceSuppression[] | null>(null)

  useEffect(() => {
    if (!ouvert) return
    let actif = true
    mailApi.tracesCorbeille(dossier.compte_id).then(r => { if (actif) setTraces(r.traces) }).catch(() => { if (actif) setTraces([]) })
    return () => { actif = false }
  }, [ouvert, dossier.compte_id])

  const fermer = () => { setOuvert(false); setTexte(''); setMode('tout') }
  const vider = async () => {
    if (!confirmationValide(texte)) return
    setEnvoi(true)
    try {
      const r = await mailApi.viderCorbeille(dossier.id, { confirmation: TEXTE_CONFIRMATION, ...(mode === 'jours' ? { jours } : {}) })
      const gardes = r.gardes > 0 ? ` ${r.gardes} gardé${r.gardes > 1 ? 's' : ''} (${r.motifs}) : rangez la pièce jointe ou archivez le mail dans la GED.` : ''
      toast.success(`${r.supprimes} mail${r.supprimes > 1 ? 's' : ''} supprimé${r.supprimes > 1 ? 's' : ''} définitivement du serveur.${gardes}`)
      onFait()
      fermer()
    } catch (e) {
      toast.error(extractApiError(e, 'Vidage impossible'))
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <>
      <button type="button" onClick={() => setOuvert(true)} className="flex items-center gap-1 hover:text-red-700"
        title="Supprime définitivement les mails de la corbeille du serveur (tout, ou plus vieux que N jours)">
        <Trash2 size={12} /> Vider la corbeille…
      </button>
      {ouvert && (
        <Fenetre titre={`Vider « ${dossier.chemin} »`} onFermer={fermer}>
          <div className="flex flex-col gap-3 text-sm">
            <p className="text-xs text-gray-600">
              Les mails sont supprimés <strong>définitivement du serveur</strong>, mails mis là par vos autres appareils compris.
              Ce geste ne se défait pas. Un mail dont une pièce jointe n'est pas rangée dans la GED (et qui n'y est pas archivé) est gardé.
            </p>
            <fieldset className="flex flex-col gap-1.5">
              <legend className="sr-only">Quoi supprimer</legend>
              <label className="flex items-center gap-2"><input type="radio" name="vider-mode" checked={mode === 'tout'} onChange={() => setMode('tout')} /> Tout ce que contient la corbeille</label>
              <label className="flex items-center gap-2 flex-wrap">
                <input type="radio" name="vider-mode" checked={mode === 'jours'} onChange={() => setMode('jours')} /> Seulement les mails de plus de
                <input type="number" min={1} max={3650} value={jours} onChange={e => setJours(Math.max(1, Number(e.target.value) || 1))}
                  onFocus={() => setMode('jours')} aria-label="Nombre de jours" className="w-16 border border-gray-200 rounded-md px-1.5 py-0.5" /> jours
              </label>
            </fieldset>
            <label className="flex flex-col gap-1 text-xs text-gray-600">
              Tapez {TEXTE_CONFIRMATION} pour confirmer
              <input value={texte} onChange={e => setTexte(e.target.value)} autoComplete="off" spellCheck={false}
                aria-label="Texte de confirmation" className="border border-gray-200 rounded-md px-2 py-1.5 text-sm text-gray-900" />
            </label>
            <details className="text-xs text-gray-600">
              <summary className="cursor-pointer">
                {traces === null ? 'Trace des suppressions définitives…' : traces.length === 0 ? 'Aucune suppression définitive ces 30 derniers jours'
                  : `${traces.length} suppression${traces.length > 1 ? 's' : ''} définitive${traces.length > 1 ? 's' : ''} ces 30 derniers jours`}
              </summary>
              {traces && traces.length > 0 && (
                <ul className="mt-1 max-h-40 overflow-y-auto flex flex-col gap-0.5">
                  {traces.map(t => (
                    <li key={t.id} className="truncate" title={t.message_id ?? undefined}>
                      {dateCourte(t.faite_le)}{t.par ? ` · ${t.par}` : ''} — « {t.objet || '(sans objet)'} »{t.expediteur ? ` de ${t.expediteur}` : ''}
                    </li>
                  ))}
                </ul>
              )}
            </details>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={fermer} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">Fermer</button>
              <button type="button" onClick={() => void vider()} disabled={!confirmationValide(texte) || envoi}
                className={clsx('text-sm px-3 py-1.5 rounded-md bg-red-600 text-white hover:bg-red-700 disabled:opacity-50 flex items-center gap-1')}>
                {envoi ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                {mode === 'jours' ? `Vider (plus de ${jours} jours)` : 'Vider la corbeille'}
              </button>
            </div>
          </div>
        </Fenetre>
      )}
    </>
  )
}
