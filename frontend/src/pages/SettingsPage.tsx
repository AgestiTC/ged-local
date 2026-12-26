/**
 * Page Paramètres — tableau de bord par thème + sections (une par composant, dans components/settings/).
 * L'état partagé (configuration, services, modèles) vit dans `useParametres` ; chaque section lit ce
 * dont elle a besoin dans `ctx`, et la page lui donne `nav` (ouverture, recherche, section active).
 */
import { useState } from 'react'
import { AlertTriangle, Bell, BookOpen, Bot, ChevronLeft, Database, CalendarDays, Inbox, Send, FileText, Globe, HardDrive, Landmark, MessageSquare, Cast, FileSignature, Search, ShieldCheck, UserRound, type LucideIcon, Fingerprint, KeyRound, Mic, Tablet, Users, SquareTerminal, Palette, Download, Network, Images, Wand2, Receipt } from 'lucide-react'
import { PromptsSysteme } from '../components/settings/PromptsSysteme'
import { clsx } from 'clsx'
import { ConfirmationSortieInternet } from '../components/common/ConfirmationSortieInternet'
import CollapsibleSection from '../components/common/CollapsibleSection'
import NotificationsSettings from '../components/settings/NotificationsSettings'
import ReglesNommage from '../components/rangement/ReglesNommage'
import UtilisateursAdmin from '../components/settings/UtilisateursAdmin'
import JetonsAdmin from '../components/settings/JetonsAdmin'
import MesClesAcces from '../components/settings/MesClesAcces'
import ReglagesApparence from '../components/settings/ReglagesApparence'
import AuthentificationAdmin from '../components/settings/AuthentificationAdmin'
import AgendasEtContacts from '../components/settings/AgendasEtContacts'
import BoitesMail from '../components/settings/BoitesMail'
import MailsTraitementAuto from '../components/settings/MailsTraitementAuto'
import MailjetMailing from '../components/settings/MailjetMailing'
import { useAuthStore } from '../stores/authStore'
import { grouperSections, libelleTheme, type ThemeParametres } from '../utils/themesParametres'
import { useParametres, type ParametresNav } from '../components/settings/useParametres'
import SourcesIndexation from '../components/settings/SourcesIndexation'
import GenerationPrompts from '../components/settings/GenerationPrompts'
import StatistiquesSection from '../components/settings/StatistiquesSection'
import MaisonDiffusion from '../components/settings/MaisonDiffusion'
import AntivirusSection from '../components/settings/AntivirusSection'
import VosCoordonnees from '../components/settings/VosCoordonnees'
import DossiersParents from '../components/settings/DossiersParents'
import RecherchePertinence from '../components/settings/RecherchePertinence'
import MaintenanceSection from '../components/settings/MaintenanceSection'
import ServicesModelesIA from '../components/settings/ServicesModelesIA'
import DemandesInternet from '../components/settings/DemandesInternet'
import WikiBookStack from '../components/settings/WikiBookStack'
import HuggingFaceSection from '../components/settings/HuggingFaceSection'
import AdministrationLiens from '../components/settings/AdministrationLiens'
import RemarkableTablette from '../components/settings/RemarkableTablette'
import PlaudReglages from '../components/settings/PlaudReglages'
import TelechargementsReglages from '../components/settings/TelechargementsReglages'
import MediasReglages from '../components/settings/MediasReglages'
import SynologyPhotosReglage from '../components/settings/SynologyPhotosReglage'
import NetsightReglages from '../components/settings/NetsightReglages'
import TiersFactures from '../components/settings/TiersFactures'
import LogsHistorique from '../components/settings/LogsHistorique'
import AProposSection from '../components/settings/AProposSection'

// ── Sections de la page (accès rapide + recherche) ────────────────────────────
// Le tableau de bord les range par THÈME (`groupe`, cf. utils/themesParametres) : toute nouvelle
// section DOIT porter un thème. Dans un thème, l'ordre de ce tableau est l'ordre des cartes.
// `mots` = mots-clés supplémentaires pour la recherche de section (sujets traités DANS la
// section mais absents de son titre — ex. Drive/Dropbox, repliés sous « Sources & indexation »).
/** Anciens identifiants de section, encore dans des favoris ou des pages d'aide : ils ouvrent la section qui les a absorbés. */
const ANCIENNES_SECTIONS: Record<string, string> = { 'set-medias': 'set-telechargements' }

const SETTINGS_SECTIONS: { id: string; groupe: ThemeParametres; title: string; Icon: LucideIcon; color: string; defaultOpen?: boolean; mots?: string }[] = [
  { id: 'set-sources', groupe: 'documents',     title: 'Sources & indexation',             Icon: Database,      color: 'text-blue-600',   defaultOpen: true,
    mots: 'connecteurs cloud google drive dropbox oauth nas smb partage import dossiers indexés scanner scan escl profil boîte à scans canon brother' },
  { id: 'set-generation', groupe: 'ia',  title: 'Génération — prompts & templates', Icon: MessageSquare, color: 'text-amber-600' },
  { id: 'set-prompts-systeme', groupe: 'ia', title: 'Prompts système',             Icon: SquareTerminal, color: 'text-amber-600',
    mots: 'prompt système ia enrichissement vision consigne version origine historique essayer relire modèle' },
  { id: 'set-notifications', groupe: 'communication', title: 'Notifications',                 Icon: Bell,          color: 'text-rose-500',
    mots: 'cloche bilan idées évolution mensuel trimestriel' },
  { id: 'set-stats', groupe: 'systeme',       title: 'Statistiques',                     Icon: Database,      color: 'text-blue-600' },
  { id: 'set-recherche', groupe: 'documents',   title: 'Recherche & pertinence',           Icon: Search,        color: 'text-blue-600' },
  { id: 'set-maintenance', groupe: 'systeme', title: 'Maintenance',                      Icon: AlertTriangle, color: 'text-amber-600',
    mots: 'documents en erreur échec fichier nul zéros restaurer relancer rattrapage sauvegarde' },
  { id: 'set-services', groupe: 'ia',    title: 'Services & modèles IA',            Icon: HardDrive,     color: 'text-gray-600' },
  { id: 'set-internet', groupe: 'securite',    title: 'Demandes Mise à jour internet',    Icon: Globe,         color: 'text-blue-600' },
  { id: 'set-wiki', groupe: 'integrations',        title: 'Wiki BookStack',                   Icon: BookOpen,      color: 'text-purple-600',
    mots: 'passerelle publication projet jeton token api sapyn étagère bandeau' },
  { id: 'set-hf', groupe: 'integrations',          title: 'HuggingFace 🤗',                    Icon: Bot,           color: 'text-yellow-500' },
  { id: 'set-remarkable', groupe: 'integrations',  title: 'reMarkable — tablette',            Icon: Tablet,        color: 'text-teal-600',
    mots: 'tablette note manuscrite carnet ssh wifi synchroniser transcription écriture' },
  { id: 'set-plaud', groupe: 'integrations',       title: 'PLAUD — enregistrements',          Icon: Mic,           color: 'text-rose-600',
    mots: 'openplaud réunion enregistreur dictaphone transcription audio clé api synchroniser' },
  // Une seule section pour les deux applis du téléchargement (demande du 23/12) : on cherche avec lycostorrent, SeedMover rapatrie.
  { id: 'set-telechargements', groupe: 'integrations', title: 'Téléchargements — lycostorrent et SeedMover', Icon: Download, color: 'text-indigo-600',
    mots: 'seedmover seedbox transfert torrent nas file compte mot de passe jeton lycostorrent lyco indexeur tracker recherche de médias film série musique clé api plex possédé' },
  { id: 'set-photos', groupe: 'integrations', title: 'Synology Photos — lien', Icon: Images, color: 'text-emerald-600',
    mots: 'synology photos images album nas lien adresse dsm' },
  { id: 'set-netsight', groupe: 'integrations', title: 'NetSight (MATO) — comptes et droits du NAS', Icon: Network, color: 'text-cyan-600',
    mots: 'netsight nas synology dsm comptes utilisateurs groupes partages droits acl lecteurs réseau clé lecture relevé rangement' },
  { id: 'set-tiers', groupe: 'integrations', title: 'Tiers et factures', Icon: Receipt, color: 'text-orange-600',
    mots: 'factures fournisseurs tiers edf foncia free veolia amazon cdc énergie eau loyer charges télécom expéditeur' },
  { id: 'set-admin', groupe: 'integrations',       title: 'Administration — liens',           Icon: Landmark,      color: 'text-blue-600' },
  { id: 'set-maison', groupe: 'personnel',      title: 'Maison — diffusion',               Icon: Cast,          color: 'text-sky-600',
    mots: 'home assistant enceinte haut-parleur podcast diffuser cast media_player' },
  { id: 'set-nommage', groupe: 'documents',     title: 'Rangement — règles de nommage',    Icon: FileSignature, color: 'text-blue-600',
    mots: 'nom fichier mal nommé série épisode film année musique piste photo date plex format renommer' },
  { id: 'set-antivirus', groupe: 'securite',   title: 'Antivirus',                        Icon: ShieldCheck,   color: 'text-emerald-600',
    mots: 'clamav virus scan securite non examine infecte jamais scanne' },
  { id: 'set-mails', groupe: 'communication',       title: 'Boîtes mail',                      Icon: Inbox,         color: 'text-teal-600',
    mots: 'mail courriel boîte imap smtp gmail yahoo outlook microsoft 365 exchange icloud orange free ovh synology mailplus connecter' },
  { id: 'set-mails-auto', groupe: 'communication',  title: 'Traitement automatique des mails', Icon: Wand2,         color: 'text-violet-600',
    mots: 'mail automatique suite prévue à blanc catégorie seuil confiance à décider pièce jointe tâche rendez-vous brouillon traité archiver archivage eml racine nas ged' },
  { id: 'set-mailjet', groupe: 'communication',     title: 'Mailing (Mailjet)',                Icon: Send,          color: 'text-teal-600',
    mots: 'mailjet mailing envoi groupé lettre information newsletter campagne gratuit' },
  { id: 'set-dav', groupe: 'communication',         title: 'Agendas et contacts',              Icon: CalendarDays,  color: 'text-emerald-600',
    mots: 'agenda calendrier caldav carddav synology contacts carnet tâches todo davx5 business calendar android rendez-vous' },
  { id: 'set-profil', groupe: 'personnel',      title: 'Vos coordonnées',                  Icon: UserRound,     color: 'text-violet-600',
    mots: 'adresse domicile email telephone contrat identite profil moi bareme smic minimum garanti nounou assistante maternelle' },
  { id: 'set-dossiers', groupe: 'personnel',    title: 'Dossiers — Parents',               Icon: CalendarDays,  color: 'text-emerald-600',
    mots: 'terme grossesse naissance accouchement planning retroplanning jalons enfant devenir parent' },
  { id: 'set-logs', groupe: 'systeme',        title: 'Logs & historique',                Icon: FileText,      color: 'text-gray-600' },
  { id: 'set-authentification', groupe: 'securite', title: 'Authentification (SSO)',     Icon: KeyRound,      color: 'text-indigo-600',
    mots: 'sso nas oidc openid connexion identifiant client secret émetteur issuer groupe activer éteindre sécurité hôtes réseau local autorisés liste blanche ssrf imap caldav ical proxy confiance' },
  { id: 'set-cles-acces', groupe: 'securite', title: "Mes clés d'accès",           Icon: Fingerprint,   color: 'text-indigo-600',
    mots: 'passkey clé accès empreinte visage code pin connexion webauthn sans mot de passe' },
  { id: 'set-utilisateurs', groupe: 'securite', title: 'Utilisateurs',                  Icon: Users,         color: 'text-indigo-600',
    mots: 'personnes comptes connexion sso nas groupe rôle bloquer déconnecter sessions authentification' },
  { id: 'set-apparence', groupe: 'systeme',     title: 'Apparence',                        Icon: Palette,       color: 'text-blue-600',
    mots: 'thème saison fête noël pâques halloween couleur barre menu latéral haut frise guirlande neige confettis calendrier' },
  { id: 'set-apropos', groupe: 'systeme',     title: 'À propos',                         Icon: FileText,      color: 'text-gray-500' },
]

// ── Composant principal ───────────────────────────────────────────────────────

export default function SettingsPage() {
  const ctx = useParametres()
  const { netConfirm, setNetConfirm } = ctx
  const [recherche, setRecherche] = useState('')
  // Section ouverte en vue détail. Initialisée depuis `?section=<id>` : sans ça, un lien
  // profond (« saisir la date du terme dans les Paramètres ») déposait l'utilisateur sur le
  // tableau de bord, à lui de retrouver la bonne carte parmi treize. Un identifiant inconnu
  // est ignoré plutôt que d'ouvrir une section vide.
  const [active, setActive] = useState<string | null>(() => {
    const demandee = new URLSearchParams(window.location.search).get('section')
    const id = ANCIENNES_SECTIONS[demandee ?? ''] ?? demandee
    return id && SETTINGS_SECTIONS.some(s => s.id === id) ? id : null
  })
  const [openMap, setOpenMap] = useState<Record<string, boolean>>(() => {
    const m: Record<string, boolean> = {}
    for (const s of SETTINGS_SECTIONS) m[s.id] = true   // en vue détail la section est ouverte
    return m
  })
  const sectionMatch = (id: string) => {
    const t = recherche.trim().toLowerCase()
    if (!t) return true
    const s = SETTINGS_SECTIONS.find(x => x.id === id)
    // Titre OU mots-clés : un sujet replié dans une section reste trouvable (ex. « dropbox »).
    return !!s && `${s.title} ${s.mots ?? ''}`.toLowerCase().includes(t)
  }
  // En vue détail on n'affiche QUE la section active ; sur le tableau de bord, aucune.
  const secProps = (id: string) => ({
    open: openMap[id] ?? true,
    onToggle: (n: boolean) => setOpenMap(m => ({ ...m, [id]: n })),
    hidden: active !== id,
  })
  // Sous-blocs de « Sources & indexation » en ACCORDÉON : ouvrir l'un referme les autres.
  const ouvrir = (id: string) => { setActive(id); setOpenMap(m => ({ ...m, [id]: true })) }
  const activeMeta = SETTINGS_SECTIONS.find(s => s.id === active)
  // « Utilisateurs » et « Mes clés d'accès » n'existent que si l'authentification est active (sinon il n'y a personne à gérer).
  const authActive = useAuthStore(s => s.authActive)
  const sectionsVisibles = SETTINGS_SECTIONS.filter(s => sectionMatch(s.id) && (authActive || (s.id !== 'set-utilisateurs' && s.id !== 'set-cles-acces')))
  // Ce que les sections lisent de la page (ouverture, recherche, section active).
  const nav: ParametresNav = { secProps, recherche, active, ouvrir }
  return (
    <div className="max-w-7xl mx-auto p-3 sm:p-6 flex flex-col gap-3">

      {/* ── En-tête PERSISTANT : fil d'ariane (si vue détail) + recherche, toujours visibles. ──
          Avant, la recherche et le fil d'ariane disparaissaient dès qu'on ouvrait une section →
          il fallait ressortir au tableau de bord pour naviguer/chercher. */}
      <div className="flex flex-col gap-2">
        {active ? (
          <button
            type="button"
            onClick={() => setActive(null)}
            className="flex items-center gap-1.5 self-start text-left text-sm text-gray-500 hover:text-gray-800"
          >
            <ChevronLeft size={16} /> Tous les paramètres
            {activeMeta && <span className="text-gray-300">/ {libelleTheme(activeMeta.groupe)} / {activeMeta.title}</span>}
          </button>
        ) : (
          <h1 className="text-lg font-bold text-gray-800">Paramètres</h1>
        )}
        <div className="relative">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            type="search"
            value={recherche}
            // Chercher en vue détail ramène au tableau de bord pour voir les résultats filtrés.
            onChange={e => { setRecherche(e.target.value); if (active) setActive(null) }}
            placeholder="Rechercher une section (ex. modèles, doublons, wiki, logs…)"
            className="w-full pl-9 pr-3 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400"
          />
        </div>
      </div>

      {!active && (
        /* ── Tableau de bord : cartes rangées par thème, une grille par thème (reflow auto
              au zoom/résolution). Pendant une recherche, un thème sans carte disparaît. ── */
        <div className="flex flex-col gap-4">
          {grouperSections(sectionsVisibles).map(({ theme, sections }) => (
            <section key={theme.id} aria-labelledby={`theme-${theme.id}`} className="flex flex-col gap-2">
              <h2 id={`theme-${theme.id}`} className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                {theme.libelle}
              </h2>
              <div className="grid gap-2 grid-cols-[repeat(auto-fill,minmax(210px,1fr))]">
                {sections.map(s => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => ouvrir(s.id)}
                    className="flex items-center gap-2 p-3 bg-white border border-gray-200 rounded-lg hover:border-blue-300 hover:bg-blue-50/40 hover:shadow-sm text-left transition-all"
                  >
                    <s.Icon size={16} className={clsx('shrink-0', s.color)} />
                    <span className="text-sm font-medium text-gray-700 truncate">{s.title}</span>
                  </button>
                ))}
              </div>
            </section>
          ))}
          {sectionsVisibles.length === 0 && (
            <p className="text-sm text-gray-400 py-2">Aucune section ne correspond à « {recherche} ».</p>
          )}
        </div>
      )}

      <SourcesIndexation ctx={ctx} nav={nav} />

      <GenerationPrompts ctx={ctx} nav={nav} />

      {/* ── Prompts système (plan prompts A4-A5) : administrateur seul côté serveur ── */}
      <CollapsibleSection {...secProps('set-prompts-systeme')} id="set-prompts-systeme" icon={<SquareTerminal size={16} className="text-amber-600" />} title="Prompts système">
        <PromptsSysteme />
      </CollapsibleSection>

      <StatistiquesSection ctx={ctx} nav={nav} />

      <CollapsibleSection {...secProps('set-notifications')} id="set-notifications" icon={<Bell size={16} className="text-rose-500" />} title="Notifications">
        <div className="pt-1"><NotificationsSettings /></div>
      </CollapsibleSection>

      <MaisonDiffusion ctx={ctx} nav={nav} />

      <CollapsibleSection {...secProps('set-nommage')} id="set-nommage" icon={<FileSignature size={16} className="text-blue-600" />} title="Rangement — règles de nommage">
        <div className="pt-1"><ReglesNommage /></div>
      </CollapsibleSection>

      <AntivirusSection ctx={ctx} nav={nav} />

      {/* ── Vos coordonnées ────────────────────────────────────────────────────────
          Au niveau de l'APPLICATION, pas d'un module : une adresse sert à calculer une
          distance, à pré-remplir un contrat, à poser un point sur une carte. La ranger
          sous « Nounou » obligerait à la ressaisir au premier autre besoin.
          Ces données ne sortent jamais de Matothèque : elles vivent dans la base locale. */}
      <CollapsibleSection {...secProps('set-mails')} id="set-mails" icon={<Inbox size={16} className="text-teal-600" />} title="Boîtes mail">
        <div className="pt-1"><BoitesMail /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-mails-auto')} id="set-mails-auto" icon={<Wand2 size={16} className="text-violet-600" />} title="Traitement automatique des mails">
        {active === 'set-mails-auto' && <div className="pt-1"><MailsTraitementAuto /></div>}
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-mailjet')} id="set-mailjet" icon={<Send size={16} className="text-teal-600" />} title="Mailing (Mailjet)">
        <div className="pt-1"><MailjetMailing /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-dav')} id="set-dav" icon={<CalendarDays size={16} className="text-emerald-600" />} title="Agendas et contacts">
        <div className="pt-1"><AgendasEtContacts /></div>
      </CollapsibleSection>

      <VosCoordonnees ctx={ctx} nav={nav} />

      <DossiersParents ctx={ctx} nav={nav} />

      <RecherchePertinence nav={nav} />

      <MaintenanceSection ctx={ctx} nav={nav} />

      <ServicesModelesIA ctx={ctx} nav={nav} />

      <DemandesInternet ctx={ctx} nav={nav} />

      <WikiBookStack ctx={ctx} nav={nav} />

      <HuggingFaceSection ctx={ctx} nav={nav} />

      <CollapsibleSection {...secProps('set-remarkable')} id="set-remarkable" icon={<Tablet size={16} className="text-teal-600" />} title="reMarkable — tablette">
        {active === 'set-remarkable' && <div className="pt-1"><RemarkableTablette /></div>}
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-plaud')} id="set-plaud" icon={<Mic size={16} className="text-rose-600" />} title="PLAUD — enregistrements">
        {active === 'set-plaud' && <div className="pt-1"><PlaudReglages /></div>}
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-telechargements')} id="set-telechargements" icon={<Download size={16} className="text-indigo-600" />} title="Téléchargements — lycostorrent et SeedMover">
        {active === 'set-telechargements' && (
          <div className="pt-1 space-y-6">
            <section aria-labelledby="regl-lyco">
              <h3 id="regl-lyco" className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2"><Search size={14} className="text-indigo-600" aria-hidden /> lycostorrent — recherche de médias</h3>
              <MediasReglages />
            </section>
            <section aria-labelledby="regl-seedmover" className="pt-5 border-t border-gray-200">
              <h3 id="regl-seedmover" className="text-sm font-semibold text-gray-800 flex items-center gap-2 mb-2"><Download size={14} className="text-indigo-600" aria-hidden /> SeedMover — transferts de la seedbox vers le NAS</h3>
              <TelechargementsReglages />
            </section>
          </div>)}
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-photos')} id="set-photos" icon={<Images size={16} className="text-emerald-600" />} title="Synology Photos — lien">
        {active === 'set-photos' && <div className="pt-1"><SynologyPhotosReglage /></div>}
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-netsight')} id="set-netsight" icon={<Network size={16} className="text-cyan-600" />} title="NetSight (MATO) — comptes et droits du NAS">
        {active === 'set-netsight' && <div className="pt-1"><NetsightReglages /></div>}
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-tiers')} id="set-tiers" icon={<Receipt size={16} className="text-orange-600" />} title="Tiers et factures">
        {active === 'set-tiers' && <div className="pt-1"><TiersFactures /></div>}
      </CollapsibleSection>

      <AdministrationLiens ctx={ctx} nav={nav} />

      <LogsHistorique nav={nav} />

      <CollapsibleSection {...secProps('set-authentification')} id="set-authentification" icon={<KeyRound size={16} className="text-indigo-600" />} title="Authentification (SSO)">
        {active === 'set-authentification' && <AuthentificationAdmin />}
      </CollapsibleSection>

      {authActive && (
        <CollapsibleSection {...secProps('set-cles-acces')} id="set-cles-acces" icon={<Fingerprint size={16} className="text-indigo-600" />} title="Mes clés d'accès">
          {active === 'set-cles-acces' && <div className="pt-1"><MesClesAcces /></div>}
        </CollapsibleSection>
      )}

      {authActive && (
        <CollapsibleSection {...secProps('set-utilisateurs')} id="set-utilisateurs" icon={<Users size={16} className="text-indigo-600" />} title="Utilisateurs">
          {active === 'set-utilisateurs' && <><UtilisateursAdmin /><JetonsAdmin /></>}
        </CollapsibleSection>
      )}

      <CollapsibleSection {...secProps('set-apparence')} id="set-apparence" icon={<Palette size={16} className="text-blue-600" />} title="Apparence">
        {active === 'set-apparence' && <div className="pt-1"><ReglagesApparence /></div>}
      </CollapsibleSection>

      <AProposSection nav={nav} />

      {/* Garde-fou 100% local : confirmation avant toute action qui contacte Internet. */}
      {netConfirm && (
        <ConfirmationSortieInternet titre={netConfirm.titre} message={netConfirm.message}
          onAnnuler={() => setNetConfirm(null)}
          onConfirmer={() => { const a = netConfirm.action; setNetConfirm(null); a() }} />
      )}

    </div>
  )
}
