/**
 * Paramètres › Authentification, 4e temps — connexion par un lien reçu par mail (administrateurs).
 * On choisit UNE DE SES boîtes pour l'envoi, on allume. Chacun ajoute ensuite sa propre adresse : un administrateur
 * peut en retirer une, jamais en saisir une pour quelqu'un d'autre (il ouvrirait sa session).
 */
import { useEffect, useState } from 'react'
import { Mail, Trash2 } from 'lucide-react'
import { connexionMailApi, type ReglagesConnexionMail } from '../../api/connexionMail'
import { useAuthStore } from '../../stores/authStore'
import { useToast } from '../common/Toast'
import { extractApiError } from './parametresUtils'

export default function ConnexionMailAdmin() {
  const toast = useToast()
  const rechargerAuth = useAuthStore(s => s.charger)
  const [r, setR] = useState<ReglagesConnexionMail | null>(null)
  const [boite, setBoite] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)

  const appliquer = (n: ReglagesConnexionMail) => {
    setR(n)
    setBoite(n.compte_id ?? n.boites[0]?.id ?? '')
  }
  useEffect(() => {
    connexionMailApi.reglages().then(appliquer).catch(e => setErreur(extractApiError(e)))
  }, [])

  const faire = async (action: () => Promise<ReglagesConnexionMail>, message: string) => {
    setEnCours(true)
    try {
      appliquer(await action())
      toast.success(message)
      void rechargerAuth()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnCours(false)
    }
  }

  return (
    <section aria-label="Lien de connexion par mail" className="space-y-2 pt-4 border-t border-gray-200">
      <h3 className="flex items-center gap-1.5 text-sm font-semibold text-gray-800">
        <Mail size={15} className="text-indigo-600" /> 4. Lien de connexion par mail (facultatif)
      </h3>
      <p className="text-xs text-gray-500">
        Une porte de secours quand le SSO du NAS refuse ou ne répond pas. L'écran de connexion envoie un lien valable une
        fois, 15 minutes, aux personnes qui ont ajouté leur adresse (icône d'empreinte, en haut à droite). Le mail part par
        internet ; qui lit la boîte du destinataire, ou les messages envoyés de la boîte ci-dessous, peut utiliser le lien.
      </p>
      {erreur && <p role="alert" className="text-sm text-red-700">{erreur}</p>}
      {r && (
        <>
          {r.boites.length === 0 && !r.compte_id ? (
            <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
              Aucune de vos boîtes ne sait envoyer : réglez l'envoi (SMTP) dans <a href="/mails/boites" className="underline">Mes
              mails › Mes boîtes</a>, puis revenez ici.
            </p>
          ) : (
            <div className="flex flex-wrap items-end gap-2">
              <label className="flex flex-col text-xs text-gray-600">
                Boîte qui envoie les liens
                <select value={boite} onChange={e => setBoite(e.target.value)} disabled={enCours}
                  className="mt-0.5 px-2 py-1.5 text-sm border border-gray-300 rounded-lg">
                  {r.compte_a_un_autre && r.compte_id && <option value={r.compte_id}>Boîte d'un autre administrateur</option>}
                  {r.boites.map(b => <option key={b.id} value={b.id}>{b.libelle} — {b.adresse}</option>)}
                </select>
              </label>
              {r.active && boite !== r.compte_id && (
                <button type="button" disabled={enCours} onClick={() => void faire(() => connexionMailApi.regler(true, boite), "Boîte d'envoi changée.")}
                  className="px-3 py-1.5 text-sm text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-50">Enregistrer</button>
              )}
              {r.active ? (
                <button type="button" disabled={enCours} onClick={() => void faire(() => connexionMailApi.regler(false, r.compte_id), 'Connexion par mail désactivée.')}
                  className="px-3 py-1.5 text-sm border border-red-300 text-red-700 rounded-lg hover:bg-red-50 disabled:opacity-50">Désactiver</button>
              ) : (
                <button type="button" disabled={enCours || !boite} onClick={() => void faire(() => connexionMailApi.regler(true, boite), 'Connexion par mail activée.')}
                  className="px-3 py-1.5 text-sm text-white bg-green-600 rounded-lg hover:bg-green-700 disabled:opacity-50">Activer</button>
              )}
            </div>
          )}
          {r.active && r.personnes.length === 0 && (
            <p className="text-xs text-gray-600">
              Personne n'a encore ajouté d'adresse. <a href="/cles-acces" className="text-blue-600 hover:underline">Ajouter la mienne</a>
            </p>
          )}
          {r.personnes.length > 0 && (
            <ul aria-label="Personnes qui peuvent se connecter par mail" className="divide-y divide-gray-100 border border-gray-200 rounded-lg">
              {r.personnes.map(p => (
                <li key={p.id} className="flex items-center gap-3 px-3 py-1.5 text-sm">
                  <span className="flex-1 min-w-0 truncate"><strong>{p.nom}</strong> · {p.adresse}</span>
                  <button type="button" disabled={enCours} title="Retirer" aria-label={`Retirer l'adresse de ${p.nom}`}
                    onClick={() => void faire(() => connexionMailApi.retirerPersonne(p.id), 'Adresse retirée.')}
                    className="p-1.5 text-gray-400 hover:text-red-700 hover:bg-red-50 rounded-md"><Trash2 size={15} /></button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  )
}
