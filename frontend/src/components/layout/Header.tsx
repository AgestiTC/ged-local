/**
 * Header — Barre du haut avec indicateurs d'état des services
 * Barre de navigation en haut (thèmes des saisons, étape 3) : l'en-tête se loge à droite de la barre
 * (`integre`), dans une capsule blanche, sur ordinateur ; sur téléphone il reste pleine largeur.
 */
import { useState } from 'react'
import { clsx } from 'clsx'
import { useNavigate } from 'react-router-dom'
import { usePolling } from '../../hooks/usePolling'
import { ChevronLeft, ChevronRight, Menu, Moon, PanelLeft, PanelTop, Pause, RefreshCw, Sun } from 'lucide-react'
import { systemApi } from '../../api'
import { useThemeStore } from '../../stores/themeStore'
import { useApparenceStore } from '../../stores/apparenceStore'
import JobsIndicator from './JobsIndicator'
import BoutonReleveMails from './BoutonReleveMails'
import BoutonMails from './BoutonMails'
import BoutonBriefing from './BoutonBriefing'
import NotificationsBell from './NotificationsBell'
import MenuUtilisateur from './MenuUtilisateur'
import VoyantServices, { type EtatService } from './VoyantServices'
import BoutonIaDestination from '../ia/BoutonIaDestination'
import { useAuthStore } from '../../stores/authStore'
import { estAdmin, estEnfant } from '../../utils/acces'
import { EnteteIntegreContext, boutonIntegre } from './enteteIntegre'

interface ServiceStatus {
  tika: boolean | null
  ollama: string | null   // 'ok' | 'busy' | 'down' — + 'inconnu' si lu chez la passerelle
  ollamaLibelle: string | null   // phrase de la passerelle AIGUILLEUR, affichée telle quelle
  clamav: boolean | null
  // Transcription audio : optionnelle → `null` tant que non configurée (badge masqué). 'geco' = servie par IA GECO.
  transcription: EtatService
  transcriptionLibelle: string | null
}

const etatDe = (ok: boolean | null): EtatService => (ok === null ? null : ok ? 'ok' : 'down')

/** Bascule clair / sombre (soleil ↔ lune). */
function ThemeToggle({ integre }: { integre: boolean }) {
  const { theme, toggle } = useThemeStore()
  const sombre = theme === 'dark'
  return (
    <button type="button" onClick={toggle}
      title={sombre ? 'Passer en thème clair' : 'Passer en thème sombre'}
      aria-label="Basculer le thème clair/sombre"
      className={clsx('p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md', boutonIntegre(integre))}>
      {sombre ? <Sun size={16} /> : <Moon size={16} />}
    </button>
  )
}

/** Barre en haut ↔ menu latéral (ordinateur seulement : sur téléphone, c'est toujours le tiroir). */
function DispositionToggle({ integre }: { integre: boolean }) {
  const disposition = useApparenceStore(s => s.disposition)
  const setDisposition = useApparenceStore(s => s.setDisposition)
  const haut = disposition === 'haut'
  return (
    <button type="button" onClick={() => setDisposition(haut ? 'lateral' : 'haut')}
      title={haut ? 'Passer au menu latéral' : 'Passer à la barre de menu en haut'}
      aria-label={haut ? 'Passer au menu latéral' : 'Passer à la barre de menu en haut'}
      className={clsx('hidden md:inline-flex p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md', boutonIntegre(integre))}>
      {haut ? <PanelLeft size={16} /> : <PanelTop size={16} />}
    </button>
  )
}

export default function Header({ onBurger, integre = false, theme }: { onBurger?: () => void; integre?: boolean; theme?: string }) {
  const navigate = useNavigate()
  // Les voyants des services lisent /api/system/services (admin) : masqués pour le rôle utilisateur.
  const voirServices = useAuthStore(s => estAdmin(s))
  // Rôle « enfant » : ni mails, ni briefing (agenda, mails, tâches) — le serveur répond 403.
  const enfant = useAuthStore(s => estEnfant(s))
  // Menus fermés à la personne (plan menus par personne, D5) : les boutons suivent leur module ;
  // le briefing résume mails, agenda et tâches, il ne s'affiche que si les trois sont ouverts.
  const modulesFermes = useAuthStore(s => s.modulesFermes)
  const fermes = voirServices ? [] : modulesFermes   // voirServices = administrateur : il a tous les menus
  const voirMails = !enfant && !fermes.includes('mails')
  const voirBriefing = !enfant && !['mails', 'agenda', 'taches'].some(m => fermes.includes(m))
  // Connecté : sous `sm`, le thème se change dans le menu du compte (une icône de moins ici).
  const connecte = useAuthStore(s => s.authActive && !!s.utilisateur)
  const [status, setStatus] = useState<ServiceStatus>({ tika: null, ollama: null, ollamaLibelle: null, clamav: null, transcription: null, transcriptionLibelle: null })

  const check = async () => {
    try {
      const s = await systemApi.services()
      setStatus({
        tika: s.tika.ok,
        ollama: s.ollama.etat ?? (s.ollama.ok ? 'ok' : 'down'),
        ollamaLibelle: s.ollama.libelle ?? null,
        clamav: s.clamav?.ok ?? false,
        // Non configurée → `null` : le badge ne s'affiche pas (feature optionnelle).
        transcription: s.transcription?.configure
          ? (s.transcription.etat === 'geco' ? 'geco' : etatDe(!!s.transcription.ok)) : null,
        transcriptionLibelle: s.transcription?.libelle ?? null,
      })
    } catch {
      setStatus({ tika: false, ollama: 'down', ollamaLibelle: null, clamav: false, transcription: null, transcriptionLibelle: null })
    }
  }
  // Se tait onglet caché ; rien du tout pour le rôle utilisateur.
  usePolling(check, { intervalle: 30_000, desactive: !voirServices })

  // Pause IA : voyant pour TOUS les rôles. Le 02/11/2026, une pause oubliée a retenu les
  // comparatifs deux jours sans que rien ne la signale hors de la page Paramètres.
  const [iaPause, setIaPause] = useState(false)
  // Même leçon pour la plage horaire des lots : hors plage, les tâches de fond attendent — on le dit.
  const [plageLots, setPlageLots] = useState<{ debut: string; fin: string } | null>(null)
  const lireIaStatus = () => systemApi.iaStatus().then(s => {
    setIaPause(s.pause)
    setPlageLots(s.hors_plage && s.plage ? s.plage : null)
  }).catch(() => {})
  usePolling(lireIaStatus, { intervalle: 30_000 })

  return (
    <EnteteIntegreContext.Provider value={{ integre, theme }}>
    <header className={clsx(
      'entete min-h-11 py-1 bg-white border-b border-gray-200 flex items-center justify-between gap-1 px-2 sm:px-4 shrink-0',
      // Dans la barre du haut (ordinateur) : fondu dans la barre colorée (fond transparent, ni ombre ni bordure).
      integre ? 'entete-integree md:min-h-9 md:py-0.5 md:px-2 md:gap-2 md:bg-transparent md:border-0 md:shadow-none' : 'lg:h-11 lg:py-0',
    )}>
      {/* Navigation : burger (mobile) + précédent / suivant */}
      <div className="flex items-center gap-1">
        <button type="button" onClick={onBurger} title="Menu"
          className="md:hidden p-1.5 text-gray-500 hover:text-gray-800 hover:bg-gray-100 rounded-md">
          <Menu size={18} />
        </button>
        <button type="button" onClick={() => navigate(-1)} title="Précédent"
          className={clsx('hidden sm:block', integre && 'md:hidden', 'p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md')}>
          <ChevronLeft size={16} />
        </button>
        <button type="button" onClick={() => navigate(1)} title="Suivant"
          className={clsx('hidden sm:block', integre && 'md:hidden', 'p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md')}>
          <ChevronRight size={16} />
        </button>
      </div>
      {/* Sous `sm`, tout tient sur UNE ligne : précédent / suivant / rafraîchir sont masqués (gestes du
          téléphone), le thème et le compte sont dans un menu, et seuls les services en panne se montrent.
          Le passage à la ligne reste permis : plusieurs pannes à la fois ne doivent pas pousser la cloche
          hors de l'écran (09/12/2026), et sur tablette il n'y a pas la place de tout aligner.
          Pas de défilement horizontal ici : il couperait les menus déroulants (tâches, cloche…). */}
      <div className={clsx('flex flex-wrap lg:flex-nowrap items-center justify-end gap-x-1.5 gap-y-1 sm:gap-4 text-xs text-gray-500 min-w-0', integre && 'md:gap-x-1.5')}>
        {/* Rafraîchir : recharge la page (données à jour, sans passer par le menu du navigateur). */}
        <button type="button" onClick={() => window.location.reload()}
          title="Rafraîchir la page" aria-label="Rafraîchir la page"
          className={clsx('hidden sm:block', integre && 'md:hidden', 'p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md')}>
          <RefreshCw size={15} />
        </button>
        {/* Connecté : thème et disposition du menu sont dans le menu du compte (une barre sur une ligne). */}
        {!connecte && <><ThemeToggle integre={integre} /><DispositionToggle integre={integre} /></>}
        {/* Bouton IA LOCAL / IA GECO : visible de tous, actionnable par l'admin ; à côté de « IA en pause » (même famille).
            Sous `sm`, il est dans le menu du compte : à 105 px, il faisait passer l'en-tête sur deux lignes (24/12/2026). */}
        <div className="hidden sm:contents"><BoutonIaDestination /></div>
        {iaPause && (
          <button type="button" disabled={!voirServices}
            onClick={() => navigate('/settings')}
            title={voirServices
              ? "IA en pause pour les tâches de fond (analyses, indexation) ; vos demandes « Créer » passent quand même. Paramètres › Maintenance › Traitement IA › Reprendre."
              : "IA en pause pour les tâches de fond (analyses, indexation) ; vos demandes « Créer » passent quand même."}
            className="flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-100 text-amber-800 font-medium hover:bg-amber-200 disabled:hover:bg-amber-100 disabled:cursor-default">
            <Pause size={13} /> <span className="hidden sm:inline">IA en pause</span>
          </button>
        )}
        {!iaPause && plageLots && (
          <button type="button" disabled={!voirServices}
            onClick={() => navigate('/settings')}
            title={`Les tâches de fond (analyses, indexation) tournent de ${plageLots.debut} à ${plageLots.fin}, heure de Paris : elles attendent. Vos demandes « Créer » passent quand même.${voirServices ? ' Paramètres › Maintenance › Tâches de fond : plage horaire.' : ''}`}
            className="flex items-center gap-1 px-2 py-0.5 rounded-md bg-indigo-100 text-indigo-800 font-medium hover:bg-indigo-200 disabled:hover:bg-indigo-100 disabled:cursor-default">
            <Moon size={13} /> <span className="hidden sm:inline">Tâches de fond à {plageLots.debut}</span>
          </button>
        )}
        {/* Sous `sm` : « Relever maintenant » est dans la page Mes mails, ouverte par le ✉ voisin. */}
        {/* « Relever maintenant » : dans la page Mes mails sur téléphone et dans la barre du haut, où ce
            second ↻ se confondait avec « Rafraîchir la page » (16/12/2026). */}
        {voirMails && <span className={clsx('hidden sm:inline-flex', integre && 'md:hidden')}><BoutonReleveMails /></span>}
        <JobsIndicator />
        {/* ☕ Briefing du jour (plan mails/agenda, D8) : agenda, tâches, mails prioritaires, échéances. */}
        {voirBriefing && <BoutonBriefing />}
        {/* ✉ Mes mails, avec la pastille des non-lus, juste avant la cloche (25/11/2026). */}
        {voirMails && <BoutonMails />}
        {/* Cloche entre « Tâches » et « Tika » : bilan « idées d'évolution » (11/10/2026). */}
        <NotificationsBell />
        {voirServices && <VoyantServices services={[
          { nom: 'Tika', titre: 'Tika (lecture des documents)', etat: etatDe(status.tika) },
          { nom: 'Ollama', titre: 'Ollama (IA locale)', etat: (status.ollama as EtatService) ?? null, libelle: status.ollamaLibelle },
          { nom: 'Antivirus', etat: etatDe(status.clamav) },
          // Transcription : listée seulement si un serveur est configuré.
          ...(status.transcription !== null ? [{ nom: 'Transcription', titre: 'Transcription audio (parole → texte)', etat: status.transcription, libelle: status.transcriptionLibelle }] : []),
        ]} />}
        <MenuUtilisateur />
      </div>
    </header>
    </EnteteIntegreContext.Provider>
  )
}
