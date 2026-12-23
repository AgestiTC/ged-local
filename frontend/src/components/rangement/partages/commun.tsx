/**
 * Partages & droits — ce que les quatre volets partagent : libellés d'origine et de statut, badge, bloc de décision
 * (Valider / Refuser / Remettre en question), et la personne derrière un compte DSM (« Tom — Thomas »).
 * Convention visuelle : une ligne VALIDÉE est pleine, une PROPOSÉE est en pointillé, une REFUSÉE est grisée et barrée
 * mais reste visible (on ne perd rien).
 */
import type { ReactNode } from 'react'
import { Archive, Briefcase, Check, Folder, Home, RotateCcw, Server, X } from 'lucide-react'
import { clsx } from 'clsx'
import type { ActionPartage, Domaine, LigneCible, OrigineCible, Reprise, StatutCible, Volet } from '../../../api/partages'

export const LIBELLE_ACTION: Record<ActionPartage, string> = {
  renommer: 'à renommer', deplacer: 'à déplacer', garder: 'inchangé', creer: 'à créer', trier: 'à trier',
}
export const LIBELLE_DOMAINE: Record<Domaine, string> = { fam: 'famille', pro: 'pro', sys: 'système', bkp: 'sauvegardes', systeme: 'DSM / paquet' }
export const ICONE_DOMAINE: Record<Domaine, typeof Folder> = { fam: Home, pro: Briefcase, sys: Server, bkp: Archive, systeme: Folder }
/** L'ordre des domaines à l'écran et dans le PDF : famille, pro, système, sauvegardes, DSM. */
export const DOMAINES: Domaine[] = ['fam', 'pro', 'sys', 'bkp', 'systeme']
/** « Partage-Nas-Mato » ou « homes/Tom ». PURE. */
export const libelleReprise = (r: Reprise) => (r.dossier ? `${r.partage}/${r.dossier}` : r.partage)

export const LIBELLE_ORIGINE: Record<OrigineCible, string> = {
  gabarit: 'Plan du 13/11', regle: 'Par une règle', ia: "Proposé par l'IA locale", humain: 'Décidé à la main',
}
export const LIBELLE_STATUT: Record<StatutCible, string> = { proposee: 'À décider', validee: 'Validée', refusee: 'Refusée' }

/** Les rappels d'action que chaque volet reçoit du conteneur ; `occupe` grise les boutons pendant un appel. */
export interface ActionsCible {
  occupe: boolean
  decider: (volet: Volet, id: number, statut: StatutCible) => Promise<void>
  corriger: (volet: Volet, id: number, champs: Record<string, unknown>) => Promise<void>
}

/** « Tom — Thomas » quand Matothèque connaît la personne derrière le compte DSM, « Tom » sinon. PURE. */
export function personneDe(compte: string, personnes: ReadonlyMap<string, string>): string {
  const nom = personnes.get(compte) ?? personnes.get(compte.toLowerCase())
  return nom && nom !== compte ? `${compte} — ${nom}` : compte
}

/** Classes d'une ligne (ou d'une carte) selon sa décision : pleine, pointillée, ou grisée-barrée. PURE. */
export function classeStatut(statut: StatutCible): string {
  if (statut === 'validee') return 'border-solid border-green-600'
  if (statut === 'refusee') return 'border-solid border-gray-300 opacity-50 line-through'
  return 'border-dashed border-blue-400'
}

export const quand = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—'

export function BadgeStatut({ statut }: { statut: StatutCible }) {
  return (
    <span className={clsx('text-[10px] px-1.5 py-0.5 rounded border whitespace-nowrap',
      statut === 'validee' ? 'bg-green-50 text-green-800 border-green-300'
        : statut === 'refusee' ? 'bg-gray-100 text-gray-500 border-gray-300' : 'bg-blue-50 text-blue-800 border-blue-300 border-dashed')}>
      {LIBELLE_STATUT[statut]}
    </span>
  )
}

/** Sous une ligne : d'où elle vient, pourquoi, et qui l'a décidée. */
export function Origine({ ligne }: { ligne: LigneCible }) {
  return (
    <p className="text-xs text-gray-500">
      {LIBELLE_ORIGINE[ligne.par] ?? ligne.par}
      {ligne.raison ? ` — ${ligne.raison}` : ''}
      {ligne.confiance !== null && ligne.par === 'ia' ? ` (confiance ${Math.round(ligne.confiance * 100)} %)` : ''}
      {ligne.decide_par ? ` · décidé par ${ligne.decide_par} le ${quand(ligne.decide_le)}` : ''}
    </p>
  )
}

/**
 * Les boutons d'une ligne : Valider / Refuser quand elle est à décider ; « Remettre en question » quand elle est décidée
 * (elle redevient une proposition, la signature s'efface). `children` : les commandes de correction propres au volet.
 */
export function Decision({ volet, ligne, actions, children, libelleRefus = 'Refuser' }: {
  volet: Volet; ligne: LigneCible; actions: ActionsCible; children?: ReactNode; libelleRefus?: string
}) {
  const petit = 'flex items-center gap-1 text-xs px-2 py-1 rounded disabled:opacity-50'
  return (
    <div className="flex flex-wrap items-center gap-2">
      {ligne.statut === 'proposee' ? (
        <>
          <button type="button" disabled={actions.occupe} onClick={() => void actions.decider(volet, ligne.id, 'validee')}
            className={clsx(petit, 'bg-green-600 text-white hover:bg-green-700')}><Check size={13} /> Valider</button>
          <button type="button" disabled={actions.occupe} onClick={() => void actions.decider(volet, ligne.id, 'refusee')}
            className={clsx(petit, 'border border-gray-300 hover:bg-gray-50')}><X size={13} /> {libelleRefus}</button>
        </>
      ) : (
        <button type="button" disabled={actions.occupe} onClick={() => void actions.decider(volet, ligne.id, 'proposee')}
          title="La ligne redevient une proposition à décider ; la signature s'efface"
          className={clsx(petit, 'border border-gray-300 hover:bg-gray-50')}><RotateCcw size={13} /> Remettre en question</button>
      )}
      {children}
    </div>
  )
}
