/**
 * Paramètres › Maintenance — phrase de protection des sauvegardes (ROADMAP « Sauvegarde », points 1 et 2).
 *
 * Une seule phrase : elle CHIFFRE les sauvegardes (manuelles et automatiques) et AUTORISE leur
 * suppression. Le serveur ne la stocke jamais : le worker chiffre avec une clé publique, et la
 * phrase ne sert qu'à relire (restauration) ou à supprimer.
 */
import { useCallback, useEffect, useState } from 'react'
import { Lock, Trash2 } from 'lucide-react'
import { systemApi, type ProtectionSauvegardes as Etat } from '../../api'
import { useToast } from '../common/Toast'
import { extractApiError } from './parametresUtils'

export function useProtectionSauvegardes() {
  const [etat, setEtat] = useState<Etat | null>(null)
  const recharger = useCallback(() => {
    systemApi.backupProtection().then(setEtat).catch(() => setEtat(null))
  }, [])
  useEffect(() => { recharger() }, [recharger])
  return { etat, recharger }
}

const champ = 'text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white w-full sm:w-56'
const bouton = 'px-3 py-1.5 text-sm border rounded-lg disabled:opacity-40 transition-colors'

export function ProtectionSauvegardes({ etat, recharger }: { etat: Etat | null; recharger: () => void }) {
  const toast = useToast()
  const [phrase, setPhrase] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [ancienne, setAncienne] = useState('')
  const [changer, setChanger] = useState(false)
  const [couper, setCouper] = useState(false)
  const [phraseCoupure, setPhraseCoupure] = useState('')
  const [occupe, setOccupe] = useState(false)

  if (!etat) return null
  const min = etat.phrase_min
  const nouvelleValide = phrase.length >= min && phrase === confirmation

  const vider = () => { setPhrase(''); setConfirmation(''); setAncienne(''); setPhraseCoupure('') }

  const enregistrer = async () => {
    setOccupe(true)
    try {
      await systemApi.definirPhraseBackup(phrase, etat.phrase_definie ? ancienne : undefined)
      toast.success(etat.phrase_definie ? 'Phrase changée' : 'Phrase de protection définie')
      vider(); setChanger(false); recharger()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally { setOccupe(false) }
  }

  const regler = async (actif: boolean) => {
    setOccupe(true)
    try {
      await systemApi.reglerChiffrementBackup(actif, actif ? undefined : phraseCoupure)
      toast.success(actif ? 'Les prochaines sauvegardes seront chiffrées' : 'Chiffrement des sauvegardes coupé')
      vider(); setCouper(false); recharger()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally { setOccupe(false) }
  }

  const formulaire = (
    <div className="mt-2 flex flex-col sm:flex-row sm:flex-wrap gap-2">
      {etat.phrase_definie && (
        <input type="password" autoComplete="current-password" aria-label="Phrase actuelle" placeholder="Phrase actuelle"
          value={ancienne} onChange={e => setAncienne(e.target.value)} className={champ} />
      )}
      <input type="password" autoComplete="new-password" aria-label="Nouvelle phrase" placeholder={`Phrase (${min} caractères min.)`}
        value={phrase} onChange={e => setPhrase(e.target.value)} className={champ} />
      <input type="password" autoComplete="new-password" aria-label="Confirmer la phrase" placeholder="Confirmer la phrase"
        value={confirmation} onChange={e => setConfirmation(e.target.value)} className={champ} />
      <button type="button" onClick={enregistrer}
        disabled={occupe || !nouvelleValide || (etat.phrase_definie && !ancienne)}
        className={`${bouton} border-green-200 text-green-700 hover:bg-green-50`}>
        {etat.phrase_definie ? 'Changer la phrase' : 'Définir la phrase'}
      </button>
      {confirmation && phrase !== confirmation && (
        <p role="alert" className="text-xs text-red-600 self-center">Les deux saisies diffèrent.</p>
      )}
    </div>
  )

  return (
    <div className="px-4 py-3 gap-4 border-t border-gray-100">
      <p className="text-sm font-medium text-gray-700 flex items-center gap-1.5">
        <Lock size={14} aria-hidden="true" /> Phrase de protection des sauvegardes
      </p>
      <p className="text-xs text-gray-500 mt-0.5">
        Elle chiffre les sauvegardes et autorise leur suppression. <strong>Elle n'est enregistrée nulle part</strong> :
        notez-la (gestionnaire de mots de passe). Perdue, une sauvegarde chiffrée devient illisible.
        Restauration : <code className="text-[11px]">python -m outils.dechiffrer_sauvegarde</code> (documentée).
      </p>

      {!etat.phrase_definie ? formulaire : (
        <div className="mt-2 space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            <span className={`text-xs px-2 py-0.5 rounded-full ${etat.chiffrement_actif ? 'bg-green-50 text-green-700' : 'bg-gray-100 text-gray-600'}`}
              role="status">
              {etat.chiffrement_actif ? 'Nouvelles sauvegardes chiffrées' : 'Nouvelles sauvegardes NON chiffrées'}
            </span>
            {etat.chiffrement_actif ? (
              <button type="button" onClick={() => setCouper(v => !v)} disabled={occupe}
                className={`${bouton} border-gray-200 text-gray-600 hover:bg-gray-50`}>Couper le chiffrement</button>
            ) : (
              <button type="button" onClick={() => regler(true)} disabled={occupe}
                className={`${bouton} border-green-200 text-green-700 hover:bg-green-50`}>Chiffrer les sauvegardes</button>
            )}
            <button type="button" onClick={() => { setChanger(v => !v); vider() }}
              className="text-xs text-blue-600 hover:text-blue-800">{changer ? 'Annuler' : 'Changer la phrase'}</button>
          </div>
          {couper && (
            <div className="flex flex-wrap gap-2">
              <input type="password" autoComplete="current-password" aria-label="Phrase pour couper le chiffrement"
                placeholder="Phrase de protection" value={phraseCoupure} onChange={e => setPhraseCoupure(e.target.value)} className={champ} />
              <button type="button" onClick={() => regler(false)} disabled={occupe || !phraseCoupure}
                className={`${bouton} border-red-200 text-red-700 hover:bg-red-50`}>Confirmer la coupure</button>
            </div>
          )}
          {changer && (
            <>
              {formulaire}
              <p className="text-xs text-gray-500">Les sauvegardes déjà faites restent lisibles avec la phrase de leur époque.</p>
            </>
          )}
        </div>
      )}
    </div>
  )
}

/** Cellule « Supprimer » d'une ligne du tableau des sauvegardes : la phrase est exigée. */
export function SupprimerSauvegarde({ fichier, phraseDefinie, onSupprimee }: {
  fichier: string; phraseDefinie: boolean; onSupprimee: () => void
}) {
  const toast = useToast()
  const [ouvert, setOuvert] = useState(false)
  const [phrase, setPhrase] = useState('')
  const [occupe, setOccupe] = useState(false)

  if (!phraseDefinie) {
    return (
      <button type="button" disabled title="Définissez d'abord la phrase de protection des sauvegardes"
        aria-label={`Supprimer ${fichier} (phrase de protection à définir)`}
        className="inline-flex items-center gap-1 text-gray-300 cursor-not-allowed">
        <Trash2 size={13} aria-hidden="true" />
      </button>
    )
  }
  if (!ouvert) {
    return (
      <button type="button" onClick={() => setOuvert(true)} aria-label={`Supprimer ${fichier}`} title="Supprimer cette sauvegarde"
        className="inline-flex items-center gap-1 text-red-600 hover:text-red-800">
        <Trash2 size={13} aria-hidden="true" />
      </button>
    )
  }
  const supprimer = async () => {
    setOccupe(true)
    try {
      await systemApi.supprimerBackup(fichier, phrase)
      toast.success('Sauvegarde supprimée')
      setOuvert(false); setPhrase(''); onSupprimee()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally { setOccupe(false) }
  }
  return (
    <span className="inline-flex items-center gap-1">
      <input type="password" autoComplete="current-password" autoFocus aria-label={`Phrase pour supprimer ${fichier}`}
        placeholder="Phrase" value={phrase} onChange={e => setPhrase(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && phrase) supprimer(); if (e.key === 'Escape') setOuvert(false) }}
        className="text-xs border border-gray-200 rounded px-1.5 py-0.5 w-28" />
      <button type="button" onClick={supprimer} disabled={occupe || !phrase}
        className="text-xs text-red-700 hover:text-red-900 disabled:opacity-40">Supprimer</button>
      <button type="button" onClick={() => { setOuvert(false); setPhrase('') }} className="text-xs text-gray-500">Annuler</button>
    </span>
  )
}
