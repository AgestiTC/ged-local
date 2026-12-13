/**
 * « Connexion par mail » — l'adresse qui reçoit MES liens de connexion. Chacun ajoute la sienne : un code envoyé à
 * l'adresse la confirme. Comme pour une clé, il faut s'être connecté avec le compte du NAS il y a moins de 15 minutes.
 * Rien ne s'affiche tant que l'option est éteinte (sauf pour retirer une adresse déjà là).
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { LogIn, Mail, Trash2 } from 'lucide-react'
import { connexionMailApi, type MonAdresse } from '../../api/connexionMail'
import { useConfirmation } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import { extractApiError } from './parametresUtils'

const CHAMP = 'mt-0.5 px-2 py-1.5 text-sm border border-gray-300 rounded-lg'
const BOUTON = 'inline-flex items-center gap-1 px-3 py-1.5 text-sm text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-50'

export default function MonAdresseConnexion({ lienNas }: { lienNas: string }) {
  const toast = useToast()
  const confirmer = useConfirmation()
  const [etat, setEtat] = useState<MonAdresse | null>(null)
  const [adresse, setAdresse] = useState('')
  const [enAttente, setEnAttente] = useState<string | null>(null)   // adresse à qui un code vient de partir
  const [code, setCode] = useState('')
  const [enCours, setEnCours] = useState(false)

  const charger = useCallback(async () => {
    try {
      const e = await connexionMailApi.monAdresse()
      setEtat(e)
      setAdresse(a => a || (e.adresse ? '' : e.adresse_nas ?? ''))
    } catch { /* bloc facultatif : les clés d'accès, au-dessus, disent déjà l'erreur */ }
  }, [])
  useEffect(() => { void charger() }, [charger])

  if (!etat || (!etat.active && !etat.adresse)) return null

  const faire = async (action: () => Promise<void>) => {
    if (enCours) return
    setEnCours(true)
    try {
      await action()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnCours(false)
    }
  }
  const envoyerCode = (e: FormEvent) => {
    e.preventDefault()
    void faire(async () => {
      setEnAttente(await connexionMailApi.proposer(adresse.trim()))
      setCode('')
    })
  }
  const valider = (e: FormEvent) => {
    e.preventDefault()
    void faire(async () => {
      const a = await connexionMailApi.confirmer(code)
      setEnAttente(null)
      setAdresse('')
      toast.success(`Les liens de connexion iront à ${a}.`)
      await charger()
    })
  }
  const retirer = async () => {
    if (!(await confirmer({
      titre: 'Retirer cette adresse ?', confirmer: 'Retirer',
      contenu: <p>Vous ne pourrez plus vous connecter par un lien reçu par mail.</p>,
    }))) return
    await faire(async () => {
      await connexionMailApi.retirer()
      toast.success('Adresse retirée.')
      await charger()
    })
  }

  return (
    <section aria-label="Connexion par mail" className="pt-4 border-t border-gray-200 space-y-3">
      <h3 className="flex items-center gap-1.5 text-sm font-semibold text-gray-800">
        <Mail size={15} className="text-indigo-600" /> Connexion par mail
      </h3>
      <p className="text-sm text-gray-600">
        Quand la connexion par le NAS échoue, l'écran de connexion peut vous envoyer un lien. Qui lit cette boîte mail peut
        alors entrer dans Matothèque à votre place : choisissez une adresse que vous êtes seul à lire.
      </p>
      {etat.adresse && (
        <div className="flex items-center gap-3 px-3 py-2 border border-gray-200 rounded-lg">
          <span className="flex-1 min-w-0 text-sm font-medium text-gray-800 truncate">{etat.adresse}</span>
          <button type="button" onClick={() => void retirer()} title="Retirer" aria-label="Retirer mon adresse"
            className="p-1.5 text-gray-400 hover:text-red-700 hover:bg-red-50 rounded-md"><Trash2 size={15} /></button>
        </div>
      )}
      {etat.active && !etat.ajout_possible && (
        <p className="text-sm text-amber-900 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
          Pour {etat.adresse ? 'changer' : 'ajouter'} l'adresse, il faut s'être connecté avec le compte du NAS il y a moins
          de 15 minutes. <a href={lienNas} className="inline-flex items-center gap-1 font-medium underline"><LogIn size={14} /> Se reconnecter</a>
        </p>
      )}
      {etat.active && etat.ajout_possible && !enAttente && (
        <form onSubmit={envoyerCode} className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col text-xs text-gray-600">
            {etat.adresse ? 'Nouvelle adresse' : 'Votre adresse mail'}
            <input type="email" autoComplete="email" required value={adresse} onChange={e => setAdresse(e.target.value)}
              className={`${CHAMP} w-64`} />
          </label>
          <button type="submit" disabled={enCours || !adresse.trim()} className={BOUTON}>
            {enCours ? 'Envoi…' : 'Recevoir un code'}
          </button>
        </form>
      )}
      {enAttente && (
        <form onSubmit={valider} className="space-y-2">
          <p role="status" className="text-sm text-gray-700">
            Un code vient de partir à <strong>{enAttente}</strong>. Recopiez-le ici (valable 15 minutes).
          </p>
          <div className="flex flex-wrap items-end gap-2">
            <label className="flex flex-col text-xs text-gray-600">
              Code reçu
              <input value={code} onChange={e => setCode(e.target.value)} required maxLength={12} autoComplete="one-time-code"
                className={`${CHAMP} w-36 font-mono uppercase`} />
            </label>
            <button type="submit" disabled={enCours || !code.trim()} className={BOUTON}>Confirmer</button>
            <button type="button" onClick={() => setEnAttente(null)}
              className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg hover:bg-gray-50">Annuler</button>
          </div>
        </form>
      )}
    </section>
  )
}
