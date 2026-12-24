/**
 * DeplacerMail — « Déplacer vers… » un mail, ou une sélection, dans un dossier du serveur (plan mails-ecrire-boite,
 * étape 3). L'arbre est celui de la boîte (même `LIST` que le volet Dossiers) ; le dossier d'origine et les dossiers
 * sans mails (`\Noselect`) ne se choisissent pas. Le geste est écrit sur le serveur (`UID MOVE`), journalisé dans la
 * suite du mail et annulable depuis elle (« Annuler » = retour au même endroit). Le dossier cible devient suivi.
 */
import { useEffect, useMemo, useState } from 'react'
import { clsx } from 'clsx'
import { ChevronDown, ChevronRight, Folder, FolderInput, Loader2 } from 'lucide-react'
import Fenetre from '../common/Fenetre'
import { useToast } from '../common/Toast'
import { extractApiError, mailApi, type MailDossier, type MailResume } from '../../api'
import { arbreDe } from './DossiersMails'

export interface MailADeplacer { id: string; compte_id: string; dossier?: string }

interface Noeud { d: MailDossier; enfants: Noeud[] }

/** Le nom dans le cache du dossier d'un mail (`INBOX`, `Spam`, ou le nom serveur) ↔ le dossier de l'arbre. */
export function estLeDossierDe(d: MailDossier, mail: { dossier?: string }): boolean {
  const cache = mail.dossier || 'INBOX'
  if (cache === 'INBOX') return d.usage === 'inbox'
  if (cache === 'Spam') return d.usage === 'junk'
  return d.nom === cache
}

export default function DeplacerMail({ mails, onFermer, onDeplace }: {
  mails: (MailResume | MailADeplacer)[]
  onFermer: () => void
  /** Après le déplacement : la page relit sa liste (les mails ont quitté la vue), avec le dossier d'arrivée. */
  onDeplace: (dossier: MailDossier, nb: number) => void
}) {
  const toast = useToast()
  const compteId = mails[0]?.compte_id ?? ''
  const [dossiers, setDossiers] = useState<MailDossier[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [choisi, setChoisi] = useState<MailDossier | null>(null)
  const [replies, setReplies] = useState<Set<string>>(() => new Set())
  const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    let actif = true
    mailApi.dossiers(compteId || undefined)
      .then(liste => { if (actif) setDossiers(liste.filter(d => d.compte_id === compteId)) })
      .catch(e => { if (actif) setErreur(extractApiError(e, 'Dossiers illisibles')) })
    return () => { actif = false }
  }, [compteId])

  const arbre = useMemo(() => arbreDe(dossiers ?? []), [dossiers])
  const plusieursBoites = new Set(mails.map(m => m.compte_id)).size > 1
  // Un dossier d'où viennent TOUS les mails sélectionnés ne se choisit pas (ils y sont déjà).
  const origineCommune = (d: MailDossier) => mails.length > 0 && mails.every(m => estLeDossierDe(d, m))

  const deplacer = async () => {
    if (!choisi) return
    setEnvoi(true)
    try {
      const r = await mailApi.deplacerMails(mails.map(m => m.id), choisi.id)
      toast.success(r.deplaces > 1
        ? `${r.deplaces} mails déplacés vers « ${r.dossier.chemin} ». Annulable depuis la suite de chaque mail, dans ce dossier.`
        : `Mail déplacé vers « ${r.dossier.chemin} ». Annulable depuis sa suite, dans ce dossier.`)
      onDeplace(r.dossier, r.deplaces)
      onFermer()
    } catch (e) {
      toast.error(extractApiError(e, 'Déplacement impossible'))
      setEnvoi(false)
    }
  }

  const basculer = (nom: string) => setReplies(s => { const n = new Set(s); if (n.has(nom)) n.delete(nom); else n.add(nom); return n })

  const ligne = (n: Noeud, niveau: number) => {
    const d = n.d
    const interdit = !d.selectionnable || origineCommune(d)
    const actif = choisi?.id === d.id
    const replie = replies.has(d.nom)
    return (
      <li key={d.id}>
        <div className={clsx('flex items-center gap-1 rounded-md pr-1 text-sm', actif ? 'bg-blue-50 text-blue-800' : 'text-gray-700')}
          style={{ paddingLeft: `${niveau * 12 + 4}px` }}>
          {n.enfants.length > 0 ? (
            <button type="button" onClick={() => basculer(d.nom)} className="p-0.5 text-gray-400 hover:text-gray-700"
              aria-label={replie ? `Déplier ${d.libelle}` : `Replier ${d.libelle}`}>
              {replie ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
            </button>
          ) : <span className="w-[17px] shrink-0" />}
          <button type="button" disabled={interdit} onClick={() => setChoisi(actif ? null : d)}
            aria-pressed={actif}
            title={!d.selectionnable ? `${d.chemin} — ne contient que des sous-dossiers` : origineCommune(d) ? `${d.chemin} — le mail y est déjà` : d.chemin}
            className={clsx('flex-1 min-w-0 flex items-center gap-1.5 py-1 text-left rounded-md px-1',
              interdit ? 'text-gray-400 cursor-default' : 'hover:bg-gray-50')}>
            <Folder size={14} className="shrink-0" />
            <span className="truncate">{d.libelle}</span>
            {!d.suivi && d.selectionnable && !interdit && <span className="ml-auto text-[11px] text-gray-400">non suivi</span>}
          </button>
        </div>
        {!replie && n.enfants.length > 0 && <ul>{n.enfants.map(e => ligne(e, niveau + 1))}</ul>}
      </li>
    )
  }

  return (
    <Fenetre titre={mails.length > 1 ? `Déplacer ${mails.length} mails vers…` : 'Déplacer vers…'} onFermer={onFermer}>
      <div className="flex flex-col gap-3 text-sm">
        {plusieursBoites ? (
          <p className="text-red-700">Les mails choisis viennent de plusieurs boîtes : déplacez-les boîte par boîte.</p>
        ) : (
          <>
            <p className="text-xs text-gray-500">
              Le mail est déplacé <strong>sur le serveur</strong> (votre téléphone et vos autres appareils le verront dans ce
              dossier). Le dossier d'arrivée devient suivi : le mail reste visible dans Matothèque, avec « Annuler » dans sa suite.
            </p>
            {erreur && <p className="text-red-700">{erreur}</p>}
            {dossiers === null && !erreur && <p className="text-xs text-gray-400 flex items-center gap-1"><Loader2 size={12} className="animate-spin" /> Chargement des dossiers…</p>}
            {dossiers !== null && arbre.length === 0 && <p className="text-xs text-gray-400">Aucun dossier connu : relevez la boîte d'abord.</p>}
            {arbre.length > 0 && (
              <ul className="max-h-72 overflow-y-auto border border-gray-200 rounded-md p-1" aria-label="Dossier de destination">
                {arbre.map(n => ligne(n, 0))}
              </ul>
            )}
          </>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onFermer} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">Fermer</button>
          <button type="button" onClick={() => void deplacer()} disabled={!choisi || envoi || plusieursBoites}
            className="text-sm px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 flex items-center gap-1">
            {envoi ? <Loader2 size={14} className="animate-spin" /> : <FolderInput size={14} />}
            Déplacer{choisi ? ` vers « ${choisi.libelle} »` : ''}
          </button>
        </div>
      </div>
    </Fenetre>
  )
}
