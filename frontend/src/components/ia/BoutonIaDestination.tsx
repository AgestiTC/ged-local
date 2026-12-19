/**
 * BoutonIaDestination — le bouton « IA LOCAL | IA GECO » de l'en-tête (et des Paramètres).
 * Deux positions écrites en toutes lettres, l'état courant porté par `aria-pressed` ET la couleur
 * (vert foncé = local, ambre = GECO) ; aucune position pressée tant que l'état est inconnu.
 * ADMINISTRATEUR SEUL : pour le rôle Utilisateur le bouton n'est pas rendu du tout (il garde l'INFORMATION :
 * badges, libellé « Auto »). Passer sur GECO est direct (plus de confirmation depuis le 11/12/2026) ; « IA LOCAL » reste TOUJOURS actif pour l'admin, même sur un écran qui affiche
 * déjà local (arrêt d'urgence quand l'écran est périmé).
 */
import { clsx } from 'clsx'
import { useIaDestinationStore } from '../../stores/iaDestinationStore'
import { useAuthStore } from '../../stores/authStore'
import { estAdmin } from '../../utils/acces'
import type { EtatIa } from '../../utils/iaDestination'
import { useActionsIa } from './useActionsIa'
import { useEntete } from '../layout/enteteIntegre'

interface Props {
  destination: EtatIa
  admin: boolean
  occupe: boolean
  /** La dernière lecture a échoué : l'état affiché n'est pas vérifié (pastille discrète). */
  nonVerifie?: boolean
  onLocal: () => void
  onGeco: () => void
  /** Dans l'en-tête intégré à la barre colorée (md et plus) : contour et texte clairs. */
  integre?: boolean
  /** Sur GECO par BASCULE AUTOMATIQUE (PC-GAME arrêté), et depuis quand (ISO). */
  auto?: boolean
  depuis?: string
}

/** « 14:05 » (heure de Paris) d'un horodatage ISO ; '' s'il est illisible. PURE (testée). */
export function heureBascule(iso?: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Paris' })
}

export function BoutonIaDestinationVue({ destination, admin, occupe, nonVerifie, onLocal, onGeco, integre = false, auto = false, depuis }: Props) {
  if (!admin) return null
  const enAuto = auto && destination === 'geco'
  const heure = heureBascule(depuis)
  const aide = enAuto
    ? `PC-GAME arrêté${heure ? ` depuis ${heure}` : ''} : bascule automatique sur IA GECO. Retour à l'IA locale dès son retour (ou cliquez « IA LOCAL »). L'indexation attend PC-GAME.`
    : "Où partent les demandes interactives (chat, rapports, comparatifs). IA GECO = service externe de confiance ; l'indexation reste locale."
  const base = 'px-2 py-0.5 text-[11px] md:px-1.5 md:py-px md:text-[10px] font-bold tracking-wide whitespace-nowrap transition-colors '
    + 'focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-400 md:focus-visible:ring-white disabled:cursor-default'
  return (
    <div role="group" aria-label="Destination de l'IA" title={aide} aria-busy={occupe}
      className="flex items-center gap-1 shrink-0">
      <div className={clsx('flex rounded-full border overflow-hidden', integre ? 'ia-integree border-gray-400 bg-white md:border-white/60 md:bg-white/15' : 'border-gray-400 bg-white')}>
        <button type="button" aria-pressed={destination === 'local'} disabled={occupe}
          title="Revenir à l'IA locale (immédiat)"
          onClick={onLocal}
          className={clsx(base, destination === 'local' ? 'bg-emerald-800 text-white' : clsx('text-gray-700 enabled:hover:bg-gray-100', integre && 'md:text-white md:enabled:hover:bg-white/25'))}>
          {/* « IA » masqué sur téléphone : la place manque dans l'en-tête. */}
          <span className="hidden sm:inline">IA </span>LOCAL
        </button>
        <button type="button" aria-pressed={destination === 'geco'} disabled={occupe}
          title={enAuto ? aide : 'Passer sur IA GECO'}
          onClick={() => { if (destination !== 'geco') onGeco() }}
          className={clsx(base, destination === 'geco' ? 'bg-amber-200 text-amber-950' : clsx('text-gray-700 enabled:hover:bg-gray-100', integre && 'md:text-white md:enabled:hover:bg-white/25'))}>
          {occupe ? '…' : <><span className="hidden sm:inline">IA </span>GECO</>}
          {/* Bascule automatique (PC-GAME arrêté) : repère « auto » collé au nom. */}
          {enAuto && !occupe && <span className="ml-0.5 text-[8px] font-semibold uppercase opacity-80">auto</span>}
        </button>
      </div>
      {(nonVerifie || destination === 'inconnu') && (
        <span role="img" aria-label="état non vérifié"
          title={destination === 'inconnu'
            ? "Destination de l'IA en cours de vérification."
            : "État non vérifié : la dernière lecture de la destination de l'IA a échoué."}
          className="w-2 h-2 rounded-full bg-amber-500 shrink-0 cursor-help" />
      )}
    </div>
  )
}

/** `listeDisponible` : fourni par les Paramètres (qui lisent la liste GECO) ; l'en-tête l'ignore. */
export default function BoutonIaDestination({ listeDisponible }: { listeDisponible?: boolean }) {
  const destination = useIaDestinationStore(s => s.destination)
  const occupe = useIaDestinationStore(s => s.enCours)
  const nonVerifie = useIaDestinationStore(s => s.erreurLecture)
  const auto = useIaDestinationStore(s => s.motif === 'auto')
  const depuis = useIaDestinationStore(s => s.depuis)
  const admin = useAuthStore(s => estAdmin(s))
  const { versGeco, versLocal } = useActionsIa()
  const { integre } = useEntete()
  return (
    <BoutonIaDestinationVue destination={destination} admin={admin} occupe={occupe} nonVerifie={nonVerifie} integre={integre}
      auto={auto} depuis={depuis}
      onLocal={versLocal} onGeco={() => versGeco(listeDisponible)} />
  )
}
