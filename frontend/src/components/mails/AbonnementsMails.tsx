/**
 * Mes abonnements (plan mails-tri-pj, M3 ; écrire-boîte, étape 6) — les lettres d'info de la réception, un
 * expéditeur par ligne.
 * ======================================================================================================
 * Reconnues sans IA par leurs en-têtes. Gestes : « Tout marquer lu » (cet expéditeur) et « Se
 * désinscrire » — une SORTIE INTERNET, jamais sans l'accord de l'utilisateur (décision T-2) :
 * - en un clic (RFC 8058), c'est le serveur qui prévient l'expéditeur, après vérification de l'adresse ;
 * - par `mailto:`, le serveur ENVOIE le mail de désinscription depuis la boîte (étape 6) ;
 * - sinon, la page de désinscription s'ouvre chez l'utilisateur.
 * Étape 6 (B4) : Matothèque PROPOSE (badge « à décider » : lettres jamais ouvertes) ; la personne coche et se
 * désinscrit de toute la sélection avec UNE confirmation ; « désabonné le … » reste affiché ; puis elle peut
 * mettre les lettres de ces expéditeurs à la corbeille (route existante, annulable).
 */
import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Loader2, MailOpen, Newspaper, Trash2, UserMinus } from 'lucide-react'
import { extractApiError, mailApi, type MailAbonnement, type MailDesinscriptionResultat } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import { PAGE_AIDE_ECRIRE_BOITE, dateCourte } from '../../utils/mails'
import { lienAideWiki } from '../../utils/aideWiki'
import { useAuthStore } from '../../stores/authStore'
import { clsx } from 'clsx'

interface Props {
  compteId?: string
  /** Après un geste (lu, désinscrit, corbeille) : la page relit ses compteurs et sa liste. */
  onChange: () => void
  onFermer: () => void
}

const cle = (a: MailAbonnement) => `${a.compte_id}:${a.expediteur}`

/** Ce qui va se passer pour une ligne, dit avant la confirmation. */
export function commentDesinscrire(d: NonNullable<MailAbonnement['desinscription']>): string {
  if (d.un_clic) return "Matothèque prévient l'expéditeur directement (désinscription en un clic)."
  if (d.mailto) return 'Matothèque envoie le mail de désinscription depuis votre boîte.'
  return "La page de désinscription de l'expéditeur va s'ouvrir dans un nouvel onglet ; terminez-y la démarche."
}

/** Le bilan d'un lot, en une phrase ; les pages à finir s'ouvrent, les erreurs se listent. */
export function bilanLot(resultats: MailDesinscriptionResultat[]): { faits: number; aFinir: MailDesinscriptionResultat[]; erreurs: string[] } {
  return {
    faits: resultats.filter(r => r.fait).length,
    aFinir: resultats.filter(r => r.mode === 'lien' && r.url),
    erreurs: resultats.filter(r => r.erreur || (r.mode === 'un_clic' && !r.fait))
      .map(r => `${r.expediteur ?? r.message_id} : ${r.erreur ?? `l'expéditeur a refusé (code ${r.statut_http ?? '?'})`}`),
  }
}

export default function AbonnementsMails({ compteId, onChange, onFermer }: Props) {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_ECRIRE_BOITE)
  const [liste, setListe] = useState<MailAbonnement[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [coches, setCoches] = useState<Set<string>>(new Set())
  /** Après un lot : les expéditeurs désinscrits dont on propose de jeter les lettres. */
  const [aJeter, setAJeter] = useState<MailAbonnement[]>([])

  const charger = useCallback(() => {
    mailApi.abonnements(compteId || undefined)
      .then(r => setListe(r.abonnements))
      .catch(e => { setListe([]); toast.error(extractApiError(e, 'Abonnements illisibles')) })
  }, [compteId, toast])
  useEffect(() => { charger() }, [charger])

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
    if (!await confirmerTexte(`Se désinscrire de ${qui} ?\n${commentDesinscrire(a.desinscription)} C'est une connexion vers Internet.`,
      'Se désinscrire')) return
    setBusy(cle(a))
    try {
      const r = await mailApi.desinscrire(a.message_id)
      if (r.mode === 'un_clic') {
        if (r.fait) toast.success(`Désinscription envoyée à ${qui}`)
        else toast.error(`L'expéditeur a refusé la désinscription (code ${r.statut_http ?? '?'})`)
      } else if (r.mode === 'mailto') {
        toast.success(`Mail de désinscription envoyé à ${r.envoye_a ?? qui}`)
      } else if (r.mode === 'lien' && r.url) {
        window.open(r.url, '_blank', 'noopener,noreferrer')
      }
      if (r.fait) { setAJeter([a]); charger(); onChange() }
    } catch (e) { toast.error(extractApiError(e, 'Désinscription impossible')) } finally { setBusy(null) }
  }

  const selection = (liste ?? []).filter(a => coches.has(cle(a)) && a.message_id && a.desinscription)
  const cocher = (a: MailAbonnement, oui: boolean) => setCoches(prev => {
    const s = new Set(prev)
    if (oui) s.add(cle(a)); else s.delete(cle(a))
    return s
  })

  const desinscrireLot = async () => {
    if (!selection.length) return
    const noms = selection.map(a => a.expediteur_nom || a.expediteur || '?')
    const texte = `Se désinscrire de ${selection.length} expéditeur${selection.length > 1 ? 's' : ''} ?\n${noms.join(', ')}\n`
      + 'Matothèque prévient chacun (un clic ou mail envoyé depuis votre boîte) ; une page à finir s\'ouvrira pour les autres. '
      + 'C\'est une connexion vers Internet.'
    if (!await confirmerTexte(texte, 'Se désinscrire de la sélection')) return
    setBusy('lot')
    try {
      const r = await mailApi.desinscrireLot(selection.map(a => a.message_id as string))
      const b = bilanLot(r.resultats)
      if (b.faits) toast.success(`${b.faits} désinscription${b.faits > 1 ? 's' : ''} envoyée${b.faits > 1 ? 's' : ''}`)
      b.aFinir.forEach(x => window.open(x.url as string, '_blank', 'noopener,noreferrer'))
      if (b.erreurs.length) toast.error(b.erreurs.join(' · '))
      const faits = new Set(r.resultats.filter(x => x.fait).map(x => x.message_id))
      setAJeter(selection.filter(a => faits.has(a.message_id as string)))
      setCoches(new Set())
      charger(); onChange()
    } catch (e) { toast.error(extractApiError(e, 'Désinscription impossible')) } finally { setBusy(null) }
  }

  const jeter = async () => {
    const ids = aJeter.flatMap(a => a.ids)
    if (!ids.length) return
    setBusy('jeter')
    try {
      const r = await mailApi.supprimerMails(ids)
      toast.success(`${r.supprimes} lettre${r.supprimes > 1 ? 's' : ''} mise${r.supprimes > 1 ? 's' : ''} à la corbeille du serveur (restaurable)`)
      setAJeter([]); charger(); onChange()
    } catch (e) { toast.error(extractApiError(e, 'Mise à la corbeille impossible')) } finally { setBusy(null) }
  }

  const nbAJeter = aJeter.reduce((n, a) => n + a.ids.length, 0)
  const proposes = (liste ?? []).filter(a => a.a_decider).length

  return (
    <section className="min-h-0 flex-1 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden" aria-label="Mes abonnements">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-gray-100 text-sm">
        <Newspaper size={15} className="text-gray-500" />
        <strong className="text-gray-800">Mes abonnements</strong>
        <span className="text-xs text-gray-500">
          {liste ? `${liste.length} expéditeur${liste.length > 1 ? 's' : ''}` : ''} — lettres d'info reconnues à leurs en-têtes
          {proposes > 0 && ` · ${proposes} désinscription${proposes > 1 ? 's' : ''} proposée${proposes > 1 ? 's' : ''}`}
        </span>
        {aide && (
          <a href={aide} target="_blank" rel="noopener noreferrer" className="ml-auto text-[11px] text-blue-700 underline underline-offset-2 hover:text-blue-900"
            title="Ouvre l'aide du wiki : comment le désabonnement est proposé, le lot, le mailto envoyé depuis votre boîte">
            Comment ça marche ?
          </a>
        )}
        <button type="button" onClick={onFermer} className={clsx('flex items-center gap-1 text-xs text-gray-600 hover:text-blue-700', !aide && 'ml-auto')}>
          <ArrowLeft size={12} /> Retour aux mails
        </button>
      </div>
      {(selection.length > 0 || nbAJeter > 0) && (
        <div className="flex flex-wrap items-center gap-2 px-3 py-1.5 border-b border-amber-100 bg-amber-50 text-xs text-amber-900" role="toolbar" aria-label="Sélection">
          {selection.length > 0 && (
            <button type="button" onClick={() => void desinscrireLot()} disabled={busy !== null}
              className="flex items-center gap-1 px-2 py-1 rounded-md border border-red-200 bg-white text-red-700 hover:bg-red-50 disabled:opacity-50">
              {busy === 'lot' ? <Loader2 size={12} className="animate-spin" /> : <UserMinus size={12} />}
              Se désinscrire de la sélection ({selection.length})
            </button>
          )}
          {nbAJeter > 0 && (
            <button type="button" onClick={() => void jeter()} disabled={busy !== null}
              title="Les lettres de ces expéditeurs vont dans la corbeille du serveur : restaurables depuis la corbeille"
              className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-300 bg-white text-gray-800 hover:bg-gray-50 disabled:opacity-50">
              {busy === 'jeter' ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
              Mettre à la corbeille ses {nbAJeter} lettre{nbAJeter > 1 ? 's' : ''}
            </button>
          )}
          {nbAJeter > 0 && (
            <button type="button" onClick={() => setAJeter([])} className="text-amber-800 underline underline-offset-2">Garder les lettres</button>
          )}
        </div>
      )}
      <ul className="flex-1 overflow-y-auto divide-y divide-gray-100">
        {liste === null && <li className="p-4 text-sm text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Chargement…</li>}
        {liste?.length === 0 && <li className="p-6 text-sm text-gray-400 text-center">Aucune lettre d'info dans la fenêtre relevée.</li>}
        {liste?.map(a => (
          <li key={cle(a)} className="px-3 py-2 flex flex-wrap items-center gap-2">
            <input type="checkbox" checked={coches.has(cle(a))} onChange={e => cocher(a, e.target.checked)}
              disabled={!a.desinscription || !a.message_id || Boolean(a.desabonne_le)}
              aria-label={`Sélectionner ${a.expediteur_nom || a.expediteur || ''}`} className="rounded border-gray-300" />
            <div className="min-w-0 flex-1">
              <div className="text-sm text-gray-900 truncate">
                <strong>{a.expediteur_nom || a.expediteur}</strong>
                {a.expediteur_nom && <span className="text-xs text-gray-500"> &lt;{a.expediteur}&gt;</span>}
                {a.a_decider && !a.desabonne_le && (
                  <span className="ml-2 px-1.5 py-0.5 rounded text-[11px] bg-amber-100 text-amber-800"
                    title="Au moins 5 lettres en 60 jours, aucune ouverte : Matothèque propose de vous désinscrire. Rien ne part sans votre accord.">
                    jamais ouvertes — se désinscrire ?
                  </span>
                )}
                {a.desabonne_le && (
                  <span className="ml-2 px-1.5 py-0.5 rounded text-[11px] bg-emerald-100 text-emerald-800"
                    title={a.desabonne_mode === 'lien' ? 'Page de désinscription ouverte chez vous' : a.desabonne_mode === 'mailto' ? 'Mail de désinscription envoyé depuis votre boîte' : 'Désinscription en un clic envoyée par Matothèque'}>
                    désabonné le {dateCourte(a.desabonne_le)}
                  </span>
                )}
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
