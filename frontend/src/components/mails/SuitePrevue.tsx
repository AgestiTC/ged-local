/**
 * Suite prévue d'un mail (plan mails-traitement-automatique, étapes 1 et 2) : ce que Matothèque ferait — ou a fait —
 * d'après la catégorie et le statut proposé, pourquoi, et l'état de chaque action. À blanc, la ligne montre, rien
 * n'est fait. En mode actif, les actions sans risque (« marquer traité », pièce jointe d'un expéditeur déjà validé)
 * sont FAITES et chacune porte un bouton « Annuler » qui remet tout en place. Une action « à décider » attend la
 * personne : « Faire quand même » (son clic vaut validation) ou « Ne rien faire » (étape 5). Étape 3 : une tâche ou un
 * rendez-vous créé par Matothèque est montré sous la ligne, et « Refuser » le supprime (téléphone compris). Étape 4 :
 * un brouillon de réponse préparé s'« Ouvre » dans la fenêtre « Répondre » (modifiable, rien n'est parti) et
 * s'« Oublie ».
 */
import { Ban, Newspaper, PenLine, Play, Undo2, Wand2 } from 'lucide-react'
import { clsx } from 'clsx'
import type { MailResume, MailSuiteAction } from '../../api'
import { ACTIONS_MAIL, ETATS_SUITE, dateCourte } from '../../utils/mails'
import { lienAideWiki } from '../../utils/aideWiki'
import { useAuthStore } from '../../stores/authStore'

/** Titre exact de la page d'aide du wiki (docs/aide/mails-traitement-automatique.md) : retrouvée par recherche. */
export const PAGE_AIDE_TRAITEMENT = 'Comment Matothèque traite vos mails toute seule'

/** Ce que défait « Annuler » / « Refuser », dit avant le clic. */
export function explicationAnnuler(s: MailSuiteAction): string {
  if (s.action === 'ranger_piece') return 'Remet la pièce « à ranger » : le fichier écrit part en quarantaine (DOUBLON-MATOTEQUE), sa fiche est retirée.'
  if (s.action === 'marquer_traite') return 'Le statut proposé redevient ce qu\'il était avant.'
  if (s.action === 'creer_tache') return 'Supprime la tâche proposée, de votre liste et du téléphone. Le refus est gardé : elle ne sera pas recréée.'
  if (s.action === 'proposer_rdv') return 'Supprime le rendez-vous proposé, de votre agenda et du téléphone. Le refus est gardé : il ne sera pas recréé.'
  if (s.action === 'preparer_reponse') return 'Oublie le brouillon préparé dans Matothèque. Rien n\'avait été écrit dans la boîte ni envoyé ; il ne sera pas refait.'
  if (s.action === 'classer_dossier') return 'Remet le mail dans son dossier d\'origine, sur le serveur.'
  if (s.action === 'supprimer') return 'Sort le mail de la corbeille du serveur et le remet dans son dossier d\'origine.'
  if (s.action === 'archiver_ged') return 'Met le mail archivé (.eml) en quarantaine (DOUBLON-MATOTEQUE) et retire sa fiche de la GED.'
  if (s.action === 'marquer_indesirable') return 'Sort l\'expéditeur de votre liste noire ; le mail n\'est plus indésirable.'
  return 'Annule cette suite.'
}

/** Ce que fait « Faire quand même » sur une suite à décider, dit avant le clic. */
export function explicationFaire(s: MailSuiteAction): string {
  if (s.action === 'ranger_piece') return 'Range la pièce dans le dossier proposé, même si cet expéditeur n\'a jamais été validé : votre clic vaut validation.'
  if (s.action === 'creer_tache' || s.action === 'proposer_rdv') return 'Relance la création par l\'IA locale malgré le doute. Si elle ne lit toujours pas de date, utilisez les boutons Tâche / Rendez-vous.'
  if (s.action === 'preparer_reponse') return 'Relance la rédaction du brouillon par l\'IA locale. Rien ne part sans votre clic.'
  if (s.action === 'archiver_ged') return 'Archive le mail (.eml) dans la GED tout de suite : à côté de ses pièces jointes rangées, sinon sous la racine d\'archivage, même si ce dossier n\'a jamais servi.'
  if (s.action === 'classer_dossier') return 'Déplace le mail dans ce dossier du serveur tout de suite. Sans dossier appris, classez-le à la main : Matothèque s\'en souviendra.'
  if (s.action === 'supprimer') return 'Met le mail à la corbeille du serveur tout de suite, même si une pièce jointe n\'est pas rangée : votre clic vaut validation. Restaurable depuis la corbeille.'
  if (s.action === 'marquer_indesirable') return 'Met l\'expéditeur dans votre liste noire : ce mail et ses frères deviennent indésirables, les suivants aussi. Rien ne sort de Matothèque.'
  return 'Fait la suite tout de suite, malgré le doute.'
}

/** Étape 6 : la désinscription est une SORTIE INTERNET — elle ne se force pas d'un clic sur la suite, elle se fait
 *  depuis « Mes abonnements », une ligne ou toute une sélection, avec une confirmation. */
export const EXPLICATION_DESINSCRIRE = 'Se désinscrire prévient l\'expéditeur (connexion vers Internet) : ça se fait depuis « Mes abonnements », seul ou en lot, après votre accord.'

/** « Refuser » pour un objet proposé (tâche, RDV), « Oublier » pour un brouillon, « Annuler » pour le reste. */
export function libelleAnnuler(s: MailSuiteAction): string {
  if (s.action === 'supprimer') return 'Restaurer'
  if (s.action === 'creer_tache' || s.action === 'proposer_rdv') return 'Refuser'
  if (s.action === 'preparer_reponse') return 'Oublier'
  return 'Annuler'
}

/** « tâche « Payer la crèche », pour le 15/12/2026 » — l'objet créé par une suite faite. */
export function resumeObjet(o: NonNullable<MailSuiteAction['objet']>): string {
  const quoi = o.quoi === 'rdv' ? 'rendez-vous' : 'tâche'
  const quand = o.date ? ` ${o.quoi === 'rdv' ? 'le' : 'pour le'} ${new Date(`${o.date}T00:00:00`).toLocaleDateString('fr-FR')}` : ''
  return `${quoi} « ${o.titre || '(sans titre)'} »${quand}`
}

export default function SuitePrevue({ m, mode, onAnnuler, onOuvrirBrouillon, onFaire, onOuvrirAbonnements }: {
  m: MailResume; mode?: 'eteint' | 'a_blanc' | 'actif'
  /** Étape 2 : défaire une suite faite ; étape 5 : « Ne rien faire » d'une suite à décider. Sans lui, pas de bouton. */
  onAnnuler?: (s: MailSuiteAction) => void
  /** Étape 5 : « Faire quand même » une suite à décider. Sans lui, pas de bouton. */
  onFaire?: (s: MailSuiteAction) => void
  /** Étape 4 : ouvrir le brouillon préparé dans la fenêtre « Répondre ». Sans lui, pas de bouton. */
  onOuvrirBrouillon?: (s: MailSuiteAction) => void
  /** Écrire-boîte, étape 6 : une suite « se désinscrire » ne se force pas ici (sortie Internet) — ce bouton ouvre
   *  « Mes abonnements », où la désinscription se confirme. Sans lui, pas de bouton. */
  onOuvrirAbonnements?: () => void
}) {
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_TRAITEMENT)
  const suite = m.suite ?? []
  if (!suite.length || m.indesirable) return null
  // « À blanc » ne concerne que les suites du traitement automatique : un geste manuel (déplacer) est toujours réel.
  const auto = suite.filter(s => s.mode !== 'manuel')
  const aBlanc = auto.length > 0 && (mode !== 'actif' || auto.every(s => s.mode === 'a_blanc'))
  return (
    <div role="status" aria-label="Suite prévue"
      className="mx-4 mt-2 text-xs rounded-md border border-violet-200 bg-violet-50 text-violet-950 px-3 py-1.5 flex flex-col gap-1">
      <div className="flex items-center gap-1.5 font-medium">
        <Wand2 size={13} className="shrink-0" />
        Suite prévue
        {aBlanc && <span className="font-normal text-violet-700">— à blanc : rien n'est fait, Matothèque montre ce qu'elle ferait</span>}
        {aide && (
          <a href={aide} target="_blank" rel="noopener noreferrer" className="ml-auto font-normal text-[11px] text-violet-700 underline underline-offset-2 hover:text-violet-950"
            title="Ouvre l'aide du wiki : ce que Matothèque prévoit par catégorie, les réglages, comment défaire">
            Comment ça marche ?
          </a>
        )}
      </div>
      <ul className="flex flex-col gap-0.5">
        {suite.map(s => {
          const etat = ETATS_SUITE[s.etat] ?? { label: s.etat, cls: 'bg-gray-100 text-gray-600' }
          return (
            <li key={s.id} className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <span className={clsx('px-1.5 py-0.5 rounded text-[11px]', etat.cls)}>{etat.label}</span>
              <span className="font-medium">{s.libelle || ACTIONS_MAIL[s.action] || s.action}</span>
              {s.raison && <span className="text-violet-800/80">({s.raison})</span>}
              {s.confiance != null && s.etat === 'a_decider' && (
                <span className="text-[11px] text-violet-700" title="Confiance du tri ou de la proposition">confiance {Math.round(s.confiance * 100)} %</span>
              )}
              {(s.action === 'classer_dossier' || s.action === 'supprimer') && s.cible && <span className="text-violet-900">→ dossier « {s.cible} »</span>}
              {s.etat === 'faite' && s.faite_le && <span className="text-[11px] text-violet-700">le {dateCourte(s.faite_le)}</span>}
              {s.etat === 'faite' && s.objet && (
                <span className="text-violet-900" title="Créé par Matothèque, marqué « proposé » dans l’agenda / les tâches">→ {resumeObjet(s.objet)}</span>
              )}
              {s.etat === 'faite' && s.brouillon && (
                <span className="text-violet-900" title="Préparé par l’IA locale, gardé dans Matothèque : rien n’a été écrit dans la boîte ni envoyé">
                  → brouillon de réponse prêt : « {s.brouillon.apercu} »
                </span>
              )}
              {s.etat === 'faite' && s.brouillon && onOuvrirBrouillon && (
                <button type="button" onClick={() => onOuvrirBrouillon(s)}
                  title="Ouvre la fenêtre « Répondre » avec ce texte, à relire et corriger — rien ne part sans votre clic"
                  className="inline-flex items-center gap-1 text-[11px] text-violet-800 underline underline-offset-2 hover:text-violet-950">
                  <PenLine size={11} /> Ouvrir
                </button>
              )}
              {s.etat === 'faite' && onAnnuler && s.action !== 'supprimer_definitivement' && (
                <button type="button" onClick={() => onAnnuler(s)} title={explicationAnnuler(s)}
                  className="inline-flex items-center gap-1 text-[11px] text-violet-800 underline underline-offset-2 hover:text-violet-950">
                  <Undo2 size={11} /> {libelleAnnuler(s)}
                </button>
              )}
              {s.etat === 'a_decider' && s.action === 'desinscrire' && onOuvrirAbonnements && (
                <button type="button" onClick={onOuvrirAbonnements} title={EXPLICATION_DESINSCRIRE}
                  className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded border border-amber-300 bg-amber-100 text-amber-900 hover:bg-amber-200">
                  <Newspaper size={11} /> Voir Mes abonnements
                </button>
              )}
              {s.etat === 'a_decider' && s.action !== 'desinscrire' && onFaire && (
                <button type="button" onClick={() => onFaire(s)} title={explicationFaire(s)}
                  className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded border border-amber-300 bg-amber-100 text-amber-900 hover:bg-amber-200">
                  <Play size={11} /> Faire quand même
                </button>
              )}
              {s.etat === 'a_decider' && onAnnuler && (
                <button type="button" onClick={() => onAnnuler(s)} title="Annule cette suite : rien ne sera fait pour ce mail, la décision est gardée."
                  className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded border border-gray-300 bg-white text-gray-700 hover:bg-gray-50">
                  <Ban size={11} /> Ne rien faire
                </button>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
