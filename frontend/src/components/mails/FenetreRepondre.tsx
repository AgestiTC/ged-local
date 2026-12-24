/**
 * Fenêtre de rédaction (plan mails, étapes 16 et 18 — capture de Thomas du 27/11/2026)
 * ====================================================================================
 * Une seule fenêtre pour RÉPONDRE, RÉPONDRE À TOUS, TRANSFÉRER et écrire un NOUVEAU mail (29/11/2026).
 * De haut en bas : (nouveau mail) la boîte d'envoi ; À ; Cc ; Objet ; (réponse) « Consigne pour l'IA » +
 * « ✨ Rédiger » (IA LOCALE) et le bandeau qui dit qui a préparé le texte et quand ; le texte, modifiable ;
 * les pièces jointes (celles du mail transféré, et celles ajoutées depuis le poste) ; la signature ajoutée
 * automatiquement ; la ligne d'aide ; Annuler · « Créer le brouillon » · « Envoyer maintenant ».
 *
 * Rien n'est écrit dans la boîte ni envoyé sans un de ces deux derniers clics. « Envoyer maintenant » part sans
 * confirmation de plus (décision R-2) et n'apparaît que si la boîte a un serveur d'envoi.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import Modale from '../common/Modale'
import { Forward, Loader2, Mail, Paperclip, PenLine, Reply, ReplyAll, Send, Sparkles, X } from 'lucide-react'
import {
  extractApiError, mailApi, type MailBrouillonPrepare, type MailCompte, type MailModele, type MailRedige,
  type MailReponsePrete, type MailResume, type ModeRedaction,
} from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import { remplirModele } from '../../utils/mails'
import { formatOctets } from '../../utils/format'

/** Pièces ajoutées depuis le poste : au plus 10 Mo (le proxy TLS refuse les envois plus lourds). */
const AJOUT_MAX = 10 * 1024 * 1024

export type CibleRedaction =
  /** `brouillon` (étape 4 du traitement automatique) : le texte préparé par Matothèque, pré-rempli, modifiable. */
  | { mode: 'repondre' | 'tous' | 'transferer'; mail: MailResume; brouillon?: MailBrouillonPrepare | null }
  | { mode: 'nouveau'; comptes: Pick<MailCompte, 'id' | 'libelle' | 'adresse'>[]; compteId?: string }

/** Qui a préparé le texte et quand ; `auto` : Matothèque seule (suite prévue), avec `depasse` si le fil a bougé. */
interface OrigineTexte { au_nom_de: string; le: string; auto?: boolean; depasse?: { date: string | null; objet: string | null } | null }

interface Props {
  cible: CibleRedaction
  onFermer: () => void
  /** Après l'envoi d'une réponse : le mail est passé « traité ». */
  onEnvoye?: (m: MailResume) => void
}

type Action = 'rediger' | 'brouillon' | 'envoyer' | null

const TITRES: Record<ModeRedaction, { libelle: string; Icone: typeof Reply }> = {
  repondre: { libelle: 'Répondre', Icone: Reply },
  tous: { libelle: 'Répondre à tous', Icone: ReplyAll },
  transferer: { libelle: 'Transférer', Icone: Forward },
  nouveau: { libelle: 'Nouveau mail', Icone: Mail },
}

export default function FenetreRepondre({ cible, onFermer, onEnvoye }: Props) {
  const toast = useToast()
  const mode = cible.mode
  const mail = cible.mode === 'nouveau' ? null : cible.mail
  const mailId = mail?.id ?? null
  const comptesEnvoi = cible.mode === 'nouveau' ? cible.comptes : []
  const prepare = cible.mode !== 'nouveau' ? cible.brouillon ?? null : null
  const [compteId, setCompteId] = useState(cible.mode === 'nouveau' ? (cible.compteId ?? cible.comptes[0]?.id ?? '') : '')
  const [pret, setPret] = useState<MailReponsePrete | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [a, setA] = useState('')
  const [cc, setCc] = useState('')
  const [objet, setObjet] = useState('')
  const [consigne, setConsigne] = useState('')
  const [texte, setTexte] = useState(prepare?.texte ?? '')
  const [origine, setOrigine] = useState<OrigineTexte | null>(prepare
    ? { au_nom_de: prepare.au_nom_de ?? '', le: prepare.redige_le ?? new Date().toISOString(), auto: true, depasse: prepare.depasse }
    : null)
  const [texteIA, setTexteIA] = useState<string | null>(prepare?.texte ?? null)
  const [garderPj, setGarderPj] = useState(true)
  const [fichiers, setFichiers] = useState<File[]>([])
  const [action, setAction] = useState<Action>(null)
  // Modèles de mail (étape 16) : sans eux (erreur, liste vide), la fenêtre marche comme avant.
  const [modeles, setModeles] = useState<MailModele[]>([])
  const zone = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    let actif = true
    Promise.resolve()
      .then(() => mailApi.modeles())
      .then(r => { if (actif) setModeles(r.modeles) })
      .catch(() => { /* pas de modèles : le choix n'apparaît pas */ })
    return () => { actif = false }
  }, [])
  const choixFichiers = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let actif = true
    setPret(null); setErreur(null)
    const charge = mailId ? mailApi.preparerReponse(mailId, mode) : compteId ? mailApi.preparerNouveau(compteId) : null
    if (!charge) { setErreur('Aucune boîte mail : ajoutez-en une dans Mes mails › Mes boîtes.'); return }
    charge
      .then(p => {
        if (!actif) return
        setPret(p)
        // Changer de boîte d'envoi ne vide pas ce qui est déjà saisi.
        setA(prev => prev || p.a); setCc(prev => prev || p.cc); setObjet(prev => prev || p.objet)
      })
      .catch(e => { if (actif) setErreur(extractApiError(e, mailId ? 'Mail illisible sur la boîte' : 'Boîte illisible')) })
    return () => { actif = false }
  }, [mailId, mode, compteId])

  // Tout ce que la personne a saisi ou fait écrire ; ce que la fenêtre a pré-rempli elle-même (dont le brouillon
  // préparé par Matothèque, qui reste gardé sur la suite) ne compte pas.
  const commence = Boolean((texte.trim() && texte !== (prepare?.texte ?? '')) || consigne.trim() || fichiers.length
    || a !== (pret?.a ?? '') || cc !== (pret?.cc ?? '') || objet !== (pret?.objet ?? ''))
  const questionPosee = useRef(false)
  /** Croix, Annuler, Échap, clic à côté et geste « retour » : on demande avant de perdre un mail commencé. */
  const abandonner = async () => {
    if (questionPosee.current) return
    if (commence) {
      questionPosee.current = true
      const oui = await confirmerTexte(
        `Abandonner ce mail ?\nCe que vous avez écrit sera perdu. « Créer le brouillon » le garde dans votre boîte.`,
        'Abandonner', 'Continuer à écrire')
      questionPosee.current = false
      if (!oui) return
    }
    onFermer()
  }

  const poidsAjout = useMemo(() => fichiers.reduce((s, f) => s + f.size, 0), [fichiers])
  const tropLourd = poidsAjout > AJOUT_MAX
  const piecesOrigine = pret?.pieces_origine ?? []

  const ajouter = (liste: FileList | null) => {
    if (!liste?.length) return
    setFichiers(prev => [...prev, ...Array.from(liste)])
    if (choixFichiers.current) choixFichiers.current.value = ''
  }

  const rediger = async () => {
    if (!mailId) return
    // Le texte retouché à la main n'est remplacé qu'avec l'accord de la personne.
    if (texte.trim() && texte !== texteIA
      && !await confirmerTexte("Remplacer votre texte ?\nL'IA va proposer une nouvelle version avec votre consigne.",
        'Remplacer')) return
    setAction('rediger')
    try {
      const r = await mailApi.redigerReponse(mailId, consigne)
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

  const insererModele = async (id: string) => {
    const m = modeles.find(x => x.id === id)
    if (!m || !pret) return
    // Le texte déjà écrit n'est remplacé qu'avec l'accord de la personne.
    if (texte.trim() && !await confirmerTexte(`Remplacer votre texte par le modèle « ${m.nom} » ?`, 'Remplacer')) return
    const valeurs = {
      personne: pret.personne,
      expediteur: mail && mode !== 'transferer' ? (mail.expediteur_nom || mail.expediteur) : '',
      objet: mail?.objet ?? '',
    }
    setTexte(remplirModele(m.texte, valeurs))
    // L'objet du modèle ne remplace jamais celui d'une réponse (« Re: … » garde la conversation).
    if (m.objet && mode === 'nouveau' && !objet.trim()) setObjet(remplirModele(m.objet, valeurs))
    zone.current?.focus()
  }

  const contenu = (): MailRedige => ({ a, cc, objet, texte, mode, garder_pj: garderPj, fichiers })

  const brouillon = async () => {
    setAction('brouillon')
    try {
      const r = mailId ? await mailApi.brouillonReponse(mailId, contenu()) : await mailApi.brouillonNouveau(compteId, contenu())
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
      if (mailId) {
        const r = await mailApi.envoyerReponse(mailId, contenu())
        onEnvoye?.(r.mail)
      } else {
        await mailApi.envoyerNouveau(compteId, contenu())
      }
      toast.success(mode === 'transferer' ? 'Mail transféré' : mode === 'nouveau' ? 'Mail envoyé' : 'Réponse envoyée')
      onFermer()
    } catch (e) {
      toast.error(extractApiError(e, 'Envoi impossible'))
    } finally {
      setAction(null)
    }
  }

  const occupe = action !== null
  // Un transfert peut partir sans mot d'accompagnement ; les autres non.
  const pretAPartir = Boolean(pret && a.trim() && objet.trim() && (texte.trim() || mode === 'transferer') && !tropLourd)
  const { libelle, Icone } = TITRES[mode]
  const champ = 'w-full min-w-0 border border-gray-300 rounded-md px-2 py-1.5'
  // Téléphone : le nom du champ passe au-dessus ; à côté, il repoussait le champ hors de la fenêtre.
  const ligne = 'grid grid-cols-1 sm:grid-cols-[9.5rem_minmax(0,1fr)] sm:items-center gap-1 sm:gap-2'

  return (
    <Modale titre={`${libelle}${mail ? ` — ${pret?.objet ?? mail.objet ?? '(sans objet)'}` : ''}`} etiquette={libelle}
      onFermer={() => void abandonner()} occupe={occupe} largeur="2xl" classePanneau="text-sm"
      icone={<Icone size={18} className="shrink-0 text-teal-700" />}>
      <div className="flex flex-col gap-3">
        {mode === 'nouveau' && comptesEnvoi.length > 1 && (
          <label className={ligne}>
            <span className="font-semibold text-gray-700">De</span>
            <select value={compteId} onChange={e => setCompteId(e.target.value)} aria-label="Boîte d'envoi" className={champ}>
              {comptesEnvoi.map(c => <option key={c.id} value={c.id}>{c.libelle} — {c.adresse}</option>)}
            </select>
          </label>
        )}

        {erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md p-2">{erreur}</p>}
        {!pret && !erreur && (
          <p className="text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" />
            {mailId ? 'Lecture du mail…' : 'Préparation…'}</p>
        )}

        {pret && (
          <>
            {mode === 'nouveau' && comptesEnvoi.length === 1 && (
              <p className="text-xs text-gray-500">Depuis {pret.boite.libelle} — {pret.boite.adresse}</p>
            )}
            <label className={ligne}>
              <span className="font-semibold text-gray-700">{mode === 'repondre' || mode === 'tous' ? 'Répondre à' : 'À'}</span>
              <input value={a} onChange={e => setA(e.target.value)} aria-label="Destinataires"
                placeholder={mode === 'transferer' || mode === 'nouveau' ? 'adresse@exemple.fr, autre@exemple.fr' : undefined}
                autoFocus={mode === 'transferer' || mode === 'nouveau'} className={champ} />
            </label>
            <label className={ligne}>
              <span className="font-semibold text-gray-700">Cc</span>
              <input value={cc} onChange={e => setCc(e.target.value)} aria-label="Copie à" className={champ} />
            </label>
            <label className={ligne}>
              <span className="font-semibold text-gray-700">Objet</span>
              <input value={objet} onChange={e => setObjet(e.target.value)} aria-label="Objet" maxLength={300} className={champ} />
            </label>

            {modeles.length > 0 && (
              <label className={ligne} title="Vos modèles se règlent dans Mes mails › Modèles">
                <span className="font-semibold text-gray-700">Modèle</span>
                <select value="" onChange={e => void insererModele(e.target.value)} disabled={occupe}
                  aria-label="Insérer un modèle" className={champ}>
                  <option value="">Insérer un modèle…</option>
                  {modeles.map(m => <option key={m.id} value={m.id}>{m.nom}</option>)}
                </select>
              </label>
            )}

            {(mode === 'repondre' || mode === 'tous') && (
              <div className="grid grid-cols-1 sm:grid-cols-[9.5rem_minmax(0,1fr)_auto] sm:items-center gap-1 sm:gap-2">
                <span className="font-semibold text-gray-700">Consigne pour l'IA</span>
                <input value={consigne} onChange={e => setConsigne(e.target.value)} aria-label="Consigne pour l'IA"
                  placeholder="ex. tutoie-la, accepte le rendez-vous de mardi"
                  onKeyDown={e => { if (e.key === 'Enter' && !occupe) { e.preventDefault(); void rediger() } }}
                  className={champ} />
                <button type="button" onClick={() => void rediger()} disabled={occupe}
                  className="flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-md bg-violet-600 text-white hover:bg-violet-700 disabled:opacity-60">
                  {action === 'rediger' ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Rédiger
                </button>
              </div>
            )}

            {origine && (
              <p className="text-xs text-violet-900 bg-violet-50 border border-violet-100 rounded-md px-2 py-1.5">
                {origine.auto ? 'Brouillon préparé par Matothèque (IA locale)' : "Réponse préparée par l'IA locale"} le{' '}
                {new Date(origine.le).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })} au
                nom de {origine.au_nom_de} : relisez et adaptez avant d'envoyer. « Rédiger » en produit une nouvelle
                version avec votre consigne.
                {origine.auto && ' Rien n\'a été écrit dans la boîte ni envoyé.'}
              </p>
            )}
            {origine?.depasse && (
              <p role="alert" className="text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-md px-2 py-1.5">
                Brouillon dépassé : un mail plus récent de cet expéditeur est arrivé dans ce fil
                {origine.depasse.date ? ` le ${new Date(origine.depasse.date).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}` : ''}
                {origine.depasse.objet ? ` (« ${origine.depasse.objet} »)` : ''}. Relisez-le avant de répondre.
              </p>
            )}

            <textarea ref={zone} value={texte} onChange={e => setTexte(e.target.value)} rows={10} aria-label="Texte du mail"
              placeholder={mode === 'transferer' ? 'Un mot pour accompagner le transfert (facultatif) — le mail transféré est recopié dessous.'
                : mode === 'nouveau' ? 'Votre message.'
                  : "Écrivez votre réponse, ou cliquez « Rédiger » pour une proposition de l'IA locale."}
              className="w-full border-2 border-gray-800 rounded-md px-3 py-2 resize-y min-h-[180px]" />

            <div className="flex flex-col gap-1.5">
              {piecesOrigine.length > 0 && (
                <label className="flex items-start gap-2 text-xs text-gray-700">
                  <input type="checkbox" checked={garderPj} onChange={e => setGarderPj(e.target.checked)} className="mt-0.5" />
                  <span>Joindre les pièces du mail transféré : {piecesOrigine.map(p => `${p.nom} (${formatOctets(p.taille, { absent: '' })})`).join(', ')}</span>
                </label>
              )}
              {fichiers.length > 0 && (
                <ul className="flex flex-wrap gap-1.5" aria-label="Pièces ajoutées">
                  {fichiers.map((f, i) => (
                    <li key={`${f.name}-${i}`} className="flex items-center gap-1 text-xs bg-gray-100 rounded-full pl-2 pr-1 py-0.5">
                      <Paperclip size={11} className="text-gray-400" /> {f.name} <span className="text-gray-400">{formatOctets(f.size, { absent: '' })}</span>
                      <button type="button" onClick={() => setFichiers(prev => prev.filter((_, j) => j !== i))}
                        aria-label={`Retirer ${f.name}`} className="p-0.5 text-gray-400 hover:text-red-600"><X size={11} /></button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="flex items-center gap-2">
                <button type="button" onClick={() => choixFichiers.current?.click()} disabled={occupe}
                  className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50 disabled:opacity-60">
                  <Paperclip size={12} /> Joindre des fichiers
                </button>
                <input ref={choixFichiers} type="file" multiple hidden onChange={e => ajouter(e.target.files)} />
                {fichiers.length > 0 && (
                  <span className={tropLourd ? 'text-xs text-red-700' : 'text-xs text-gray-400'}>
                    {formatOctets(poidsAjout, { absent: '' })} ajoutés{tropLourd ? ` — au plus ${formatOctets(AJOUT_MAX, { absent: '' })} depuis le poste` : ''}
                  </span>
                )}
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <span className="text-xs text-gray-500">
                Signature ajoutée automatiquement ({pret.signature_de_la_boite ? 'réglée sur la boîte'
                  : 'votre nom — à régler dans Mes mails › Mes boîtes'}) :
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
              <button type="button" onClick={() => void abandonner()} disabled={occupe}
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
    </Modale>
  )
}
