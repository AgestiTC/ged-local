/**
 * Paramètres › Communication › Traitement automatique des mails (plan mails-traitement-automatique, étape 1).
 * Trois interrupteurs (A1) : le MODE global (éteint / à blanc / actif), les CATÉGORIES ouvertes à l'exécution,
 * le SEUIL de confiance. La boîte s'ouvre à part, par sa personne, dans Mes mails › Mes boîtes (A4).
 * À l'étape 1, « actif » ne fait encore rien de plus qu'« à blanc » : l'exécution arrive étape par étape.
 * Plan mails-ecrire-boite (étape 2, B7) : la RACINE D'ARCHIVAGE des mails (.eml) dans la GED, sur le NAS.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Archive, Loader2, Wand2 } from 'lucide-react'
import { extractApiError, systemApi } from '../../api'
import { useToast } from '../common/Toast'
import { CHOIX_CATEGORIES, MODES_AUTO } from '../../utils/mails'

type Mode = 'eteint' | 'a_blanc' | 'actif'
const MODES: { v: Mode; l: string; aide: string }[] = [
  { v: 'eteint', l: 'Éteint', aide: 'Rien n\'est calculé : les mails restent triés, sans suite prévue.' },
  { v: 'a_blanc', l: 'À blanc', aide: 'Chaque mail trié reçoit sa suite prévue, visible dans « Mes mails » avec sa raison. Rien n\'est fait.' },
  { v: 'actif', l: 'Actif', aide: 'Les suites des catégories ouvertes ci-dessous sont faites, pour les boîtes que leur personne a ouvertes.' },
]

function lireCategories(texte: string | undefined): string[] {
  return (texte ?? '').split(',').map(c => c.trim().toLowerCase()).filter(Boolean)
}

export default function MailsTraitementAuto() {
  const toast = useToast()
  const [charge, setCharge] = useState(false)
  const [mode, setMode] = useState<Mode>('eteint')
  const [categories, setCategories] = useState<string[]>([])
  const [seuil, setSeuil] = useState('0.8')
  const [racine, setRacine] = useState('')
  const [initial, setInitial] = useState('')
  const [occupe, setOccupe] = useState(false)

  useEffect(() => {
    systemApi.getConfig().then(c => {
      const m = (c.mail_auto_mode?.valeur as Mode) || 'eteint'
      const cats = lireCategories(c.mail_auto_categories?.valeur)
      const s = c.mail_auto_seuil?.valeur || '0.8'
      const r = c.mail_archive_racine?.valeur ?? ''
      setMode(m); setCategories(cats); setSeuil(s); setRacine(r)
      setInitial(JSON.stringify([m, cats, s, r]))
      setCharge(true)
    }).catch(e => toast.error(extractApiError(e, 'Réglages illisibles')))
  }, [toast])

  const modifie = charge && JSON.stringify([mode, categories, seuil, racine]) !== initial
  const basculer = (code: string) =>
    setCategories(c => c.includes(code) ? c.filter(x => x !== code) : [...c, code])

  const enregistrer = async () => {
    setOccupe(true)
    try {
      await systemApi.updateConfig({ mail_auto_mode: mode, mail_auto_categories: categories.join(','), mail_auto_seuil: seuil.trim(),
        mail_archive_racine: racine.trim() })
      setInitial(JSON.stringify([mode, categories, seuil, racine]))
      toast.success(`Traitement automatique : ${MODES_AUTO[mode] ?? mode}`)
    } catch (e) {
      toast.error(extractApiError(e, 'Enregistrement impossible'))
    } finally {
      setOccupe(false)
    }
  }

  return (
    <div className="flex flex-col gap-4 text-sm">
      <p className="text-xs text-gray-500 flex items-start gap-1.5">
        <Wand2 size={14} className="text-violet-600 shrink-0 mt-0.5" aria-hidden />
        <span>
          Chaque mail trié reçoit une <strong>suite prévue</strong> d'après sa catégorie : ranger la pièce jointe sûre, créer la
          tâche ou proposer le rendez-vous, préparer un brouillon de réponse, marquer traité. Commencez <strong>à blanc</strong> :
          Matothèque montre ce qu'elle ferait, dans « Mes mails », sans rien faire. Rien ne part jamais seul (aucun envoi,
          aucun désabonnement) et rien n'est effacé ni déplacé sur la boîte.
        </span>
      </p>

      <fieldset className="flex flex-col gap-1.5">
        <legend className="text-xs font-semibold text-gray-700 mb-1">Mode</legend>
        {MODES.map(o => (
          <label key={o.v} className="flex items-start gap-2 text-sm text-gray-700">
            <input type="radio" name="mail_auto_mode" value={o.v} checked={mode === o.v} disabled={!charge}
              onChange={() => setMode(o.v)} className="mt-1" />
            <span><span className="font-medium">{o.l}</span> <span className="text-xs text-gray-500">— {o.aide}</span></span>
          </label>
        ))}
      </fieldset>

      <fieldset>
        <legend className="text-xs font-semibold text-gray-700 mb-1">Catégories ouvertes à l'exécution</legend>
        <p className="text-xs text-gray-400 mb-1.5">Ouvrez-les une par une, quand la suite prévue à blanc vous convient. Fermée : la suite reste montrée, jamais faite.</p>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-1">
          {CHOIX_CATEGORIES.map(c => (
            <label key={c.code} className="flex items-center gap-1.5 text-sm text-gray-700">
              <input type="checkbox" checked={categories.includes(c.code)} disabled={!charge} onChange={() => basculer(c.code)} />
              {c.label}
            </label>
          ))}
        </div>
      </fieldset>

      <label className="flex flex-col gap-0.5 max-w-xs">
        <span className="text-xs font-semibold text-gray-700">Seuil de confiance</span>
        <input type="number" min={0} max={1} step={0.05} value={seuil} disabled={!charge} onChange={e => setSeuil(e.target.value)}
          aria-label="Seuil de confiance" className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white" />
        <span className="text-xs text-gray-400">Entre 0 et 1. En dessous, la suite n'est pas faite : le mail va dans « À décider », avec la raison.</span>
      </label>

      <label className="flex flex-col gap-0.5">
        <span className="text-xs font-semibold text-gray-700 flex items-center gap-1"><Archive size={12} /> Racine d'archivage des mails dans la GED</span>
        <input value={racine} disabled={!charge} onChange={e => setRacine(e.target.value)} aria-label="Racine d'archivage des mails"
          placeholder="smb://nas/Documents/Archives" className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white font-mono" />
        <span className="text-xs text-gray-400">
          « Archiver dans la GED » écrit le mail d'origine (.eml) à côté de ses pièces jointes déjà rangées, sinon dans
          <span className="font-mono"> Mails/‹Catégorie›/‹Année›</span> sous cette racine (un partage <span className="font-mono">smb://hote/partage/dossier</span>,
          ou un dossier local de la racine documents). Vide : le dossier se choisit à la main, parmi les profils de rangement.
        </span>
      </label>

      <p className="text-xs text-gray-500">
        Chaque personne ouvre <strong>sa boîte</strong> dans <Link to="/mails/boites" className="text-blue-600 hover:underline">Mes mails › Mes boîtes</Link>
        (« traitement automatique »). Tant qu'une boîte n'est pas ouverte, ses suites restent à blanc.
      </p>

      <div>
        <button type="button" onClick={enregistrer} disabled={!modifie || occupe}
          className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-violet-600 text-white hover:bg-violet-700 disabled:bg-gray-200 disabled:text-gray-400">
          {occupe ? <Loader2 size={13} className="animate-spin" /> : <Wand2 size={13} />} Enregistrer
        </button>
      </div>
    </div>
  )
}
