/**
 * Mes abonnements (plan mails-tri-pj, M3) — les lettres d'info de la réception, un expéditeur par ligne.
 * ======================================================================================================
 * Reconnues sans IA par leurs en-têtes. Gestes : « Tout marquer lu » (cet expéditeur) et « Se
 * désinscrire » — une SORTIE INTERNET, jamais sans l'accord de l'utilisateur (décision T-2) :
 * - en un clic (RFC 8058), c'est le serveur qui prévient l'expéditeur, après vérification de l'adresse ;
 * - sinon, la page (ou le mail) de désinscription s'ouvre chez l'utilisateur.
 */
import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Loader2, MailOpen, Newspaper, UserMinus } from 'lucide-react'
import { extractApiError, mailApi, type MailAbonnement } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import { dateCourte } from '../../utils/mails'

interface Props {
  compteId?: string
  /** Après un geste (lu, désinscrit) : la page relit ses compteurs et sa liste. */
  onChange: () => void
  onFermer: () => void
}

export default function AbonnementsMails({ compteId, onChange, onFermer }: Props) {
  const toast = useToast()
  const [liste, setListe] = useState<MailAbonnement[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const charger = useCallback(() => {
    mailApi.abonnements(compteId || undefined)
      .then(r => setListe(r.abonnements))
      .catch(e => { setListe([]); toast.error(extractApiError(e, 'Abonnements illisibles')) })
  }, [compteId, toast])
  useEffect(() => { charger() }, [charger])

  const cle = (a: MailAbonnement) => `${a.compte_id}:${a.expediteur}`

  const toutLu = async (a: MailAbonnement) => {
    setBusy(cle(a))
    try {
      const r = await mailApi.marquerLus(a.ids)
      if (r.erreurs.length) toast.error(r.erreurs.join(' · '))
      else toast.success(`${r.marques} mail${r.marques > 1 ? 's' : ''} marqué${r.marques > 1 ? 's' : ''} lu${r.marques > 1 ? 's' : ''}`)
      charger(); onChange()
    } catch (e) { toast.error(extractApiError(e)) } finally { setBusy(null) }
  }

  const desinscrire = async (a: MailAbonnement) => {
    if (!a.message_id || !a.desinscription) return
    const qui = a.expediteur_nom || a.expediteur || 'cet expéditeur'
    const comment = a.desinscription.un_clic
      ? "Matothèque prévient l'expéditeur directement (désinscription en un clic)."
      : a.desinscription.lien
        ? "La page de désinscription de l'expéditeur va s'ouvrir dans un nouvel onglet ; terminez-y la démarche."
        : 'Votre messagerie va ouvrir un mail de désinscription prêt à envoyer.'
    if (!await confirmerTexte(`Se désinscrire de ${qui} ?\n${comment} C'est une connexion vers Internet.`,
      'Se désinscrire')) return
    setBusy(cle(a))
    try {
      const r = await mailApi.desinscrire(a.message_id)
      if (r.mode === 'un_clic') {
        if (r.fait) toast.success(`Désinscription envoyée à ${qui}`)
        else toast.error(`L'expéditeur a refusé la désinscription (code ${r.statut_http ?? '?'})`)
      } else if (r.mode === 'lien' && r.url) {
        window.open(r.url, '_blank', 'noopener,noreferrer')
      } else if (r.mailto) {
        window.location.href = r.mailto
      }
    } catch (e) { toast.error(extractApiError(e, 'Désinscription impossible')) } finally { setBusy(null) }
  }

  return (
    <section className="min-h-0 flex-1 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden" aria-label="Mes abonnements">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-gray-100 text-sm">
        <Newspaper size={15} className="text-gray-500" />
        <strong className="text-gray-800">Mes abonnements</strong>
        <span className="text-xs text-gray-500">
          {liste ? `${liste.length} expéditeur${liste.length > 1 ? 's' : ''}` : ''} — lettres d'info reconnues à leurs en-têtes
        </span>
        <button type="button" onClick={onFermer} className="ml-auto flex items-center gap-1 text-xs text-gray-600 hover:text-blue-700">
          <ArrowLeft size={12} /> Retour aux mails
        </button>
      </div>
      <ul className="flex-1 overflow-y-auto divide-y divide-gray-100">
        {liste === null && <li className="p-4 text-sm text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Chargement…</li>}
        {liste?.length === 0 && <li className="p-6 text-sm text-gray-400 text-center">Aucune lettre d'info dans la fenêtre relevée.</li>}
        {liste?.map(a => (
          <li key={cle(a)} className="px-3 py-2 flex flex-wrap items-center gap-2">
            <div className="min-w-0 flex-1">
              <div className="text-sm text-gray-900 truncate">
                <strong>{a.expediteur_nom || a.expediteur}</strong>
                {a.expediteur_nom && <span className="text-xs text-gray-500"> &lt;{a.expediteur}&gt;</span>}
              </div>
              <div className="text-xs text-gray-500 truncate">
                {a.nb} mail{a.nb > 1 ? 's' : ''}{a.non_lus ? `, dont ${a.non_lus} non lu${a.non_lus > 1 ? 's' : ''}` : ''}
                {a.dernier ? ` · dernier le ${dateCourte(a.dernier)}` : ''}{a.dernier_objet ? ` · « ${a.dernier_objet} »` : ''}
              </div>
            </div>
            <button type="button" onClick={() => void toutLu(a)} disabled={busy === cle(a) || a.non_lus === 0}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
              <MailOpen size={12} /> Tout marquer lu
            </button>
            <button type="button" onClick={() => void desinscrire(a)} disabled={busy === cle(a) || !a.desinscription}
              title={a.desinscription ? undefined : "Cet expéditeur ne donne pas de moyen de se désinscrire"}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-red-200 text-red-700 hover:bg-red-50 disabled:opacity-50">
              {busy === cle(a) ? <Loader2 size={12} className="animate-spin" /> : <UserMinus size={12} />} Se désinscrire
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
