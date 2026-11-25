/**
 * MailjetMailing — Paramètres › Mailing (Mailjet), offre gratuite (25/11/2026).
 *
 * Les envois groupés (lettres d'information) passent par Mailjet plutôt que par une boîte
 * personnelle : limites d'envoi, réputation. Offre gratuite : environ 6 000 mails par mois et 200 par
 * jour (à revérifier sur mailjet.com). Ici : les clés et le test (expéditeurs validés). Le test est
 * une SORTIE INTERNET, confirmée avant l'appel. L'envoi de campagnes viendra avec la rédaction.
 */
import { useEffect, useState } from 'react'
import { Loader2, Send, Wifi } from 'lucide-react'
import { extractApiError, mailApi, systemApi } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'

export default function MailjetMailing() {
  const toast = useToast()
  const [cle, setCle] = useState('')
  const [secret, setSecret] = useState('')
  const [secretDefini, setSecretDefini] = useState(false)
  const [enCours, setEnCours] = useState(false)
  const [expediteurs, setExpediteurs] = useState<{ adresse: string; etat: string }[] | null>(null)

  useEffect(() => {
    systemApi.getConfig().then(c => {
      const conf = c as unknown as Record<string, { valeur?: string; defini?: boolean } | undefined>
      setCle(conf.mailjet_api_key?.valeur ?? '')
      setSecretDefini(Boolean(conf.mailjet_api_secret?.defini))
    }).catch(() => {})
  }, [])

  const enregistrer = async () => {
    try {
      await systemApi.updateConfig({ mailjet_api_key: cle.trim(), mailjet_api_secret: secret } as never)
      if (secret) setSecretDefini(true)
      setSecret('')
      toast.success('Clés Mailjet enregistrées')
    } catch (e) { toast.error(extractApiError(e)) }
  }

  const tester = async () => {
    if (!await confirmerTexte('Tester Mailjet : Matothèque va interroger api.mailjet.com par Internet avec vos clés. Continuer ?')) return
    setEnCours(true)
    try {
      const r = await mailApi.testerMailjet()
      if (r.ok) { setExpediteurs(r.expediteurs ?? []); toast.success('Mailjet répond') }
      else { setExpediteurs(null); toast.error(r.erreur ?? 'Échec') }
    } catch (e) { toast.error(extractApiError(e)) } finally { setEnCours(false) }
  }

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        Pour les <strong>envois groupés</strong> (lettre d'information, invitation à plusieurs) : Mailjet,
        offre <strong>gratuite</strong> (environ 6 000 mails par mois, 200 par jour). Créez un compte sur
        mailjet.com, validez votre adresse d'expéditeur, puis copiez ici la clé API et la clé secrète
        (Mailjet › Paramètres du compte › Clés API).
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="flex flex-col gap-0.5">
          <span className="text-xs font-medium text-gray-600">Clé API</span>
          <input value={cle} onChange={e => setCle(e.target.value)} autoComplete="off"
            className="border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
        </label>
        <label className="flex flex-col gap-0.5">
          <span className="text-xs font-medium text-gray-600">Clé secrète {secretDefini && <em className="text-emerald-700 not-italic">(enregistrée)</em>}</span>
          <input type="password" value={secret} onChange={e => setSecret(e.target.value)} autoComplete="new-password"
            placeholder={secretDefini ? 'laisser vide pour conserver' : ''}
            className="border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
        </label>
      </div>
      <div className="flex gap-2">
        <button type="button" onClick={enregistrer} className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700">
          <Send size={12} /> Enregistrer
        </button>
        <button type="button" onClick={tester} disabled={enCours || !cle.trim() || !(secretDefini || secret)}
          className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
          {enCours ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester
        </button>
      </div>
      {expediteurs && (
        expediteurs.length === 0
          ? <p className="text-xs text-amber-700">Aucun expéditeur validé : validez une adresse d'envoi sur Mailjet.</p>
          : <ul className="text-xs text-gray-600 flex flex-col gap-0.5">
              {expediteurs.map(x => <li key={x.adresse}>{x.adresse} — {x.etat === 'Active' ? 'validé' : x.etat}</li>)}
            </ul>
      )}
    </div>
  )
}
