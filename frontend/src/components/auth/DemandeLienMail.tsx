/**
 * « Recevoir un lien de connexion par mail » — sous les autres boutons de l'écran de connexion, quand l'option est
 * allumée. Le message est le même que l'adresse soit connue ou non : le serveur ne le dit pas, l'écran non plus.
 */
import { useState, type FormEvent } from 'react'
import { Mail } from 'lucide-react'
import { connexionMailApi } from '../../api/connexionMail'
import { retourDepuis } from '../../utils/acces'
import { extractApiError } from '../settings/parametresUtils'

export default function DemandeLienMail() {
  const [ouvert, setOuvert] = useState(false)
  const [adresse, setAdresse] = useState('')
  const [enCours, setEnCours] = useState(false)
  const [envoye, setEnvoye] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)

  const demander = async (e: FormEvent) => {
    e.preventDefault()
    if (!adresse.trim() || enCours) return
    setEnCours(true)
    setErreur(null)
    try {
      const { pathname, search } = window.location
      await connexionMailApi.demander(adresse.trim(), retourDepuis(pathname, search))
      setEnvoye(true)
    } catch (err) {
      setErreur(extractApiError(err))
    } finally {
      setEnCours(false)
    }
  }

  if (envoye) {
    return (
      <div role="status" className="text-sm text-green-800 bg-green-50 border border-green-200 rounded-lg px-3 py-2 space-y-1">
        <p>Si cette adresse est enregistrée dans Matothèque, un lien vient de lui être envoyé. Il est valable 15 minutes.</p>
        <p className="text-xs">Rien reçu ? Regardez les indésirables, ou connectez-vous avec le compte du NAS.</p>
      </div>
    )
  }
  if (!ouvert) {
    return (
      <button type="button" onClick={() => setOuvert(true)}
        className="inline-flex items-center justify-center gap-2 w-full px-4 py-2.5 text-sm font-medium rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50">
        <Mail size={16} /> Recevoir un lien de connexion par mail
      </button>
    )
  }
  return (
    <form onSubmit={e => void demander(e)} className="space-y-2 text-left">
      <label className="block text-xs text-gray-600">
        Votre adresse mail
        <input type="email" autoComplete="email" autoFocus required value={adresse} onChange={e => setAdresse(e.target.value)}
          className="mt-0.5 w-full px-3 py-2 text-sm border border-gray-300 rounded-lg" />
      </label>
      {erreur && <p role="alert" className="text-sm text-red-700">{erreur}</p>}
      <button type="submit" disabled={enCours || !adresse.trim()}
        className="inline-flex items-center justify-center gap-2 w-full px-4 py-2 text-sm font-medium rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-60">
        <Mail size={16} /> {enCours ? 'Envoi…' : 'Envoyer le lien'}
      </button>
    </form>
  )
}
