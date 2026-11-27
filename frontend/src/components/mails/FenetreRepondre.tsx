/**
 * Fenêtre « Répondre » (plan mails, étapes 16 et 18 — capture de Thomas du 27/11/2026)
 * ====================================================================================
 * De haut en bas : « Répondre à » ; « Consigne pour l'IA » + « ✨ Rédiger » (IA LOCALE) ; le bandeau qui dit
 * qui a préparé le texte et quand ; le texte, modifiable ; la signature ajoutée automatiquement (celle de la
 * boîte, sinon le nom) ; la ligne d'aide ; Annuler · « Créer le brouillon » · « Envoyer maintenant ».
 *
 * Rien n'est écrit dans la boîte ni envoyé sans un de ces deux derniers clics. « Envoyer maintenant » part sans
 * confirmation de plus (décision R-2) et n'apparaît que si la boîte a un serveur d'envoi.
 */
import { useEffect, useRef, useState } from 'react'
import { Loader2, PenLine, Reply, Send, Sparkles } from 'lucide-react'
import { extractApiError, mailApi, type MailReponsePrete, type MailResume } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'

interface Props {
  mail: MailResume
  onFermer: () => void
  /** Après l'envoi : le mail est passé « traité ». */
  onEnvoye: (m: MailResume) => void
}

type Action = 'rediger' | 'brouillon' | 'envoyer' | null

export default function FenetreRepondre({ mail, onFermer, onEnvoye }: Props) {
  const toast = useToast()
  const [pret, setPret] = useState<MailReponsePrete | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [a, setA] = useState('')
  const [consigne, setConsigne] = useState('')
  const [texte, setTexte] = useState('')
  const [origine, setOrigine] = useState<{ au_nom_de: string; le: string } | null>(null)
  const [texteIA, setTexteIA] = useState<string | null>(null)
  const [action, setAction] = useState<Action>(null)
  const zone = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    let actif = true
    mailApi.preparerReponse(mail.id)
      .then(p => { if (actif) { setPret(p); setA(p.a) } })
      .catch(e => { if (actif) setErreur(extractApiError(e, 'Mail illisible sur la boîte')) })
    return () => { actif = false }
  }, [mail.id])

  // Échap ferme la fenêtre, sauf pendant une action (un envoi ne s'interrompt pas).
  useEffect(() => {
    const touche = (e: KeyboardEvent) => { if (e.key === 'Escape' && !action) onFermer() }
    window.addEventListener('keydown', touche)
    return () => window.removeEventListener('keydown', touche)
  }, [action, onFermer])

  const rediger = async () => {
    // Le texte retouché à la main n'est remplacé qu'avec l'accord de la personne.
    if (texte.trim() && texte !== texteIA
      && !await confirmerTexte("Remplacer votre texte ?\nL'IA va proposer une nouvelle version avec votre consigne.",
        'Remplacer')) return
    setAction('rediger')
    try {
      const r = await mailApi.redigerReponse(mail.id, consigne)
      setTexte(r.texte)
      setTexteIA(r.texte)
      setOrigine({ au_nom_de: r.au_nom_de, le: r.le })
      zone.current?.focus()
    } catch (e) {
      toast.error(extractApiError(e, "L'IA n'a pas pu rédiger"))
    } finally {
      setAction(null)
    }
  }

  const brouillon = async () => {
    setAction('brouillon')
    try {
      const r = await mailApi.brouillonReponse(mail.id, a, texte)
      toast.success(`Brouillon déposé dans « ${r.dossier} »`)
      onFermer()
    } catch (e) {
      toast.error(extractApiError(e, 'Brouillon impossible'))
    } finally {
      setAction(null)
    }
  }

  const envoyer = async () => {
    setAction('envoyer')
    try {
      const r = await mailApi.envoyerReponse(mail.id, a, texte)
      toast.success('Réponse envoyée')
      onEnvoye(r.mail)
      onFermer()
    } catch (e) {
      toast.error(extractApiError(e, 'Envoi impossible'))
    } finally {
      setAction(null)
    }
  }

  const occupe = action !== null
  const pretAPartir = Boolean(pret && a.trim() && texte.trim())

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4"
      onMouseDown={e => { if (e.target === e.currentTarget && !occupe) onFermer() }}>
      <div role="dialog" aria-modal="true" aria-label="Répondre"
        className="w-full max-w-2xl max-h-[92vh] overflow-y-auto bg-white rounded-lg shadow-xl p-4 flex flex-col gap-3 text-sm">
        <h2 className="text-lg font-semibold text-teal-700 flex items-center gap-2 min-w-0">
          <Reply size={18} className="shrink-0" />
          <span className="truncate">Répondre — {pret?.objet ?? mail.objet ?? '(sans objet)'}</span>
        </h2>

        {erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md p-2">{erreur}</p>}
        {!pret && !erreur && (
          <p className="text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Lecture du mail…</p>
        )}

        {pret && (
          <>
            <label className="grid grid-cols-[9.5rem_1fr] items-center gap-2">
              <span className="font-semibold text-gray-700">Répondre à</span>
              <input value={a} onChange={e => setA(e.target.value)} aria-label="Répondre à"
                className="border border-gray-300 rounded-md px-2 py-1.5" />
            </label>
            <div className="grid grid-cols-[9.5rem_1fr_auto] items-center gap-2">
              <span className="font-semibold text-gray-700">Consigne pour l'IA</span>
              <input value={consigne} onChange={e => setConsigne(e.target.value)} aria-label="Consigne pour l'IA"
                placeholder="ex. tutoie-la, accepte le rendez-vous de mardi"
                onKeyDown={e => { if (e.key === 'Enter' && !occupe) { e.preventDefault(); void rediger() } }}
                className="border border-gray-300 rounded-md px-2 py-1.5" />
              <button type="button" onClick={() => void rediger()} disabled={occupe}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-violet-600 text-white hover:bg-violet-700 disabled:opacity-60">
                {action === 'rediger' ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Rédiger
              </button>
            </div>

            {origine && (
              <p className="text-xs text-violet-900 bg-violet-50 border border-violet-100 rounded-md px-2 py-1.5">
                Réponse préparée par l'IA locale le {new Date(origine.le).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })} au
                nom de {origine.au_nom_de} : relisez et adaptez avant d'envoyer. « Rédiger » en produit une nouvelle
                version avec votre consigne.
              </p>
            )}

            <textarea ref={zone} value={texte} onChange={e => setTexte(e.target.value)} rows={10} aria-label="Texte de la réponse"
              placeholder="Écrivez votre réponse, ou cliquez « Rédiger » pour une proposition de l'IA locale."
              className="w-full border-2 border-gray-800 rounded-md px-3 py-2 resize-y min-h-[180px]" />

            <div className="flex flex-col gap-1">
              <span className="text-xs text-gray-500">
                Signature ajoutée automatiquement ({pret.signature_de_la_boite ? 'réglée sur la boîte'
                  : 'votre nom — à régler dans Paramètres › Mes boîtes'}) :
              </span>
              <p className="whitespace-pre-line text-gray-800 border border-dashed border-gray-300 rounded-md px-3 py-2 bg-gray-50">
                {pret.signature || '—'}
              </p>
            </div>

            <p className="text-xs text-gray-500">
              Brouillon = déposé dans votre boîte, à relire et envoyer depuis votre client mail.
              {pret.envoi_possible
                ? ' « Envoyer maintenant » part immédiatement (journalisé).'
                : " Cette boîte n'a pas de serveur d'envoi : seul le brouillon est possible."}
            </p>

            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" onClick={onFermer} disabled={occupe}
                className="px-3 py-1.5 rounded-md border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-60">
                Annuler
              </button>
              <button type="button" onClick={() => void brouillon()} disabled={occupe || !pretAPartir}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-60">
                {action === 'brouillon' ? <Loader2 size={14} className="animate-spin" /> : <PenLine size={14} />} Créer le brouillon
              </button>
              {pret.envoi_possible && (
                <button type="button" onClick={() => void envoyer()} disabled={occupe || !pretAPartir}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-red-600 text-white hover:bg-red-700 disabled:opacity-60">
                  {action === 'envoyer' ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />} Envoyer maintenant
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
