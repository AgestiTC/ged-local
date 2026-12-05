/**
 * Page Paramètres — Configuration des dossiers surveillés, prompts, templates, stats, services
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useDropzone } from 'react-dropzone'
import {
  AlertTriangle, Bell, BookOpen, Bot, CheckCircle, ChevronDown, ChevronLeft, ChevronRight, Cloud, Database, Download,
  CalendarDays, Inbox, Send, Edit2, FileText, FolderOpen, Globe, HardDrive, Info, Landmark, Loader2, MessageSquare,
  Cast, Eye, FileSignature, Mic, Pause, Play, Plus, RefreshCw, Save, Search, ShieldAlert, ShieldCheck, Table2, Trash2,
  Upload, UserRound,
  Wifi, X, XCircle,
  type LucideIcon,
  KeyRound, ScanLine, Users, SquareTerminal, History,
} from 'lucide-react'
import { PromptsSysteme } from '../components/settings/PromptsSysteme'
import HistoriquePromptPreset from '../components/settings/HistoriquePromptPreset'
import { clsx } from 'clsx'
import { slugDossierParents } from '../utils/dossierParents'
import { foldersApi, dossiersApi, systemApi, statsApi, uploadApi, promptsApi, templatesApi, documentsApi, sourcesApi, type DocumentStats, type ConfigUpdate, type OllamaModel, type ModeleExterne, type ExternesEtat, type Source,
  type AntivirusTableau } from '../api'
import SmbFolderPicker from '../components/ged/SmbFolderPicker'
import AdminLinksEditor from '../components/settings/AdminLinksEditor'
import AcronymesEditor from '../components/settings/AcronymesEditor'
import DiagnosticIA from '../components/settings/DiagnosticIA'
import PertinenceSlider from '../components/settings/PertinenceSlider'
import { useToast } from '../components/common/Toast'
import { OptionsModeles } from '../components/common/OptionsModeles'
import { PlageLotsIA } from '../components/settings/PlageLotsIA'
import { RattrapageNuit } from '../components/settings/RattrapageNuit'
import { DocumentsEnErreur } from '../components/settings/DocumentsEnErreur'
import { CategoriesListeFermee } from '../components/settings/CategoriesListeFermee'
import { ConfirmationSortieInternet } from '../components/common/ConfirmationSortieInternet'
import { ReglageIaGeco, EntreeInternetIaGeco } from '../components/ia/ReglageIaGeco'
import { SelonDestination } from '../components/ia/SelonDestination'
import { grouperModeles, type ModeleListe } from '../utils/modeles'
import LoadingSpinner from '../components/common/LoadingSpinner'
import SourcesManager from '../components/ged/SourcesManager'
import ReglesClassementManager from '../components/settings/ReglesClassementManager'
import ScannersManager from '../components/ged/ScannersManager'
import IndexedSourcesSummary from '../components/ged/IndexedSourcesSummary'
import CollapsibleSection from '../components/common/CollapsibleSection'
import GoogleDriveAccounts from '../components/settings/GoogleDriveAccounts'
import WebDavAccounts from '../components/settings/WebDavAccounts'
import RemarkableAccounts from '../components/settings/RemarkableAccounts'
import PasserelleProjets from '../components/settings/PasserelleProjets'
import TemplateApercuPanel from '../components/reports/TemplateApercuPanel'
import RelirePromptButton from '../components/reports/RelirePromptButton'
import NotificationsSettings from '../components/settings/NotificationsSettings'
import ReglesNommage from '../components/rangement/ReglesNommage'
import UtilisateursAdmin from '../components/settings/UtilisateursAdmin'
import JetonsAdmin from '../components/settings/JetonsAdmin'
import AuthentificationAdmin from '../components/settings/AuthentificationAdmin'
import AgendasEtContacts from '../components/settings/AgendasEtContacts'
import BoitesMail from '../components/settings/BoitesMail'
import MailjetMailing from '../components/settings/MailjetMailing'
import { useAuthStore } from '../stores/authStore'
import { useWikiPrefsStore } from '../stores/wikiPrefsStore'
import type { DossierSurveille, PromptPreset, Template } from '../types'
import { confirmerTexte } from '../components/common/Confirmation'
import SecretEnregistre from '../components/common/SecretEnregistre'
import { apresEnregistrementSecrets, placeholderSecret } from '../utils/secretsConfig'
import { SANS_SOURCE } from '../utils/commandeIndisponible'
import { grouperSections, libelleTheme, type ThemeParametres } from '../utils/themesParametres'

// ── Helpers ──────────────────────────────────────────────────────────────────

function extractApiError(e: unknown): string {
  if (e && typeof e === 'object') {
    const axiosError = e as { response?: { data?: { detail?: string } }; message?: string }
    if (axiosError.response?.data?.detail) return axiosError.response.data.detail
    if (axiosError.message) return axiosError.message
  }
  return 'Erreur inconnue'
}


function formatBytes(octets: number): string {
  if (octets < 1024) return `${octets} o`
  if (octets < 1024 * 1024) return `${(octets / 1024).toFixed(0)} Ko`
  if (octets < 1024 * 1024 * 1024) return `${(octets / (1024 * 1024)).toFixed(1)} Mo`
  return `${(octets / (1024 * 1024 * 1024)).toFixed(2)} Go`
}

const STATUT_LABELS: Record<string, { label: string; color: string }> = {
  enriched: { label: 'Enrichis', color: 'text-green-600 bg-green-50' },
  extracted: { label: 'Extraits', color: 'text-blue-600 bg-blue-50' },
  pending: { label: 'En attente', color: 'text-yellow-600 bg-yellow-50' },
  error: { label: 'Erreurs', color: 'text-red-600 bg-red-50' },
}

// ── Zone drag & drop documents ────────────────────────────────────────────────

const ACCEPTED_MIME = {
  'application/pdf': ['.pdf'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx', '.ppsx'],
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
  'application/zip': ['.zip'],
  'application/x-zip-compressed': ['.zip'],
  'application/vnd.oasis.opendocument.text': ['.odt'],
  'application/vnd.oasis.opendocument.spreadsheet': ['.ods'],
  'application/vnd.oasis.opendocument.presentation': ['.odp'],
}

interface UploadDropZoneProps {
  onDone: (nb: number) => void
}

function UploadDropZone({ onDone }: UploadDropZoneProps) {
  const toast = useToast()
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)

  const onDrop = useCallback(async (files: File[]) => {
    if (files.length === 0) return
    setUploading(true)
    setProgress(0)
    try {
      await uploadApi.uploadFiles(files, pct => setProgress(pct))
      toast.success(`${files.length} fichier(s) soumis à l'indexation`)
      onDone(files.length)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setUploading(false)
      setProgress(0)
    }
  }, [toast, onDone])

  const { getRootProps, getInputProps, isDragActive, isDragReject } = useDropzone({
    onDrop,
    accept: ACCEPTED_MIME,
    multiple: true,
    disabled: uploading,
  })

  return (
    <div
      {...getRootProps()}
      className={[
        'relative flex flex-col items-center justify-center gap-2 p-5 rounded-xl border-2 border-dashed cursor-pointer transition-all select-none',
        isDragActive && !isDragReject ? 'border-blue-400 bg-blue-50 scale-[1.01]' : '',
        isDragReject ? 'border-red-400 bg-red-50' : '',
        !isDragActive && !isDragReject ? 'border-gray-200 hover:border-blue-300 hover:bg-gray-50' : '',
        uploading ? 'opacity-60 cursor-not-allowed' : '',
      ].join(' ')}
    >
      <input {...getInputProps()} />

      <div className={`p-2.5 rounded-full ${isDragActive ? 'bg-blue-100' : 'bg-gray-100'}`}>
        {uploading ? (
          <LoadingSpinner size={20} />
        ) : (
          <Upload size={20} className={isDragActive ? 'text-blue-500' : 'text-gray-400'} />
        )}
      </div>

      <div className="text-center">
        {isDragReject && <p className="text-sm font-medium text-red-600">Format non supporté</p>}
        {isDragActive && !isDragReject && <p className="text-sm font-medium text-blue-600">Relâchez pour importer</p>}
        {!isDragActive && !uploading && (
          <>
            <p className="text-sm font-medium text-gray-700">Glissez vos documents ici</p>
            <p className="text-xs text-gray-400 mt-0.5">ou cliquez pour parcourir</p>
          </>
        )}
        {uploading && <p className="text-sm text-gray-500">Import en cours… {progress}%</p>}
      </div>

      <p className="text-xs text-gray-400">PDF · DOCX · PPTX · XLSX · ZIP · ODT</p>

      {/* Barre de progression */}
      {uploading && (
        <div className="absolute bottom-0 left-0 right-0 h-1 bg-gray-100 rounded-b-xl overflow-hidden">
          <div
            className="h-full bg-blue-400 transition-all duration-200"
            style={{ width: `${progress}%` }}
          />
        </div>
      )}
    </div>
  )
}

// ── Page principale ───────────────────────────────────────────────────────────

// ── Catégories de prompts ─────────────────────────────────────────────────────

const CATEGORIES_PROMPT: Record<string, string> = {
  rapport: 'Rapport',
  classement: 'Classement',
  extraction: 'Extraction',
  analyse: 'Analyse',
  comparatif: 'Tableau comparatif',
  reference: 'Documents de référence (CCTP…)',
}

// ── Formulaire de prompt ──────────────────────────────────────────────────────

interface PromptFormData {
  nom: string
  description: string
  prompt_text: string
  categorie: string
  modele_prefere: string
}

const PROMPT_VIDE: PromptFormData = { nom: '', description: '', prompt_text: '', categorie: '', modele_prefere: '' }

/**
 * Recommande, parmi les modèles INSTALLÉS, le meilleur pour chaque rôle — 100% local
 * (heuristiques nom + taille, aucun réseau). `update === null` = hors registre (import perso).
 */
type ModeleLite = { name: string; size: number; update?: boolean | null }
function recommanderModeles(models: ModeleLite[]) {
  const E = models.map(m => {
    const n = m.name.toLowerCase()
    return {
      name: m.name,
      gb: m.size / 1e9,
      embed: /embed/.test(n),
      vision: /(^|[^a-z])vl([^a-z]|$)|vision|llava|ocr|minicpm-v|moondream|qwen2\.?5vl/.test(n),
      creatif: /abliterat|dolphin|uncensored|uncensured|mythos|roleplay|(^|[^a-z])rp([^a-z]|$)/.test(n) || m.update === null,
    }
  })
  const textes = E.filter(m => !m.embed && !m.vision)
  const parGrand = (a: typeof E[0], b: typeof E[0]) => b.gb - a.gb
  const parPetit = (a: typeof E[0], b: typeof E[0]) => a.gb - b.gb
  const first = <T,>(arr: T[]) => (arr.length ? arr[0] : null)
  return {
    raisonnement: first([...textes].sort(parGrand)),
    rapide: first([...textes.filter(m => m.gb >= 3 && m.gb <= 14 && !m.creatif)].sort(parPetit)) ?? first([...textes].sort(parPetit)),
    embeddings: first([...E.filter(m => m.embed)].sort(parGrand)),
    vision: first([...E.filter(m => m.vision)].sort(parGrand)),
    creatif: first([...E.filter(m => m.creatif && !m.embed && !m.vision)].sort(parGrand)),
  }
}

// ── Sections de la page (accès rapide + recherche) ────────────────────────────
// Le tableau de bord les range par THÈME (`groupe`, cf. utils/themesParametres) : toute nouvelle
// section DOIT porter un thème. Dans un thème, l'ordre de ce tableau est l'ordre des cartes.
// `mots` = mots-clés supplémentaires pour la recherche de section (sujets traités DANS la
// section mais absents de son titre — ex. Drive/Dropbox, repliés sous « Sources & indexation »).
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
  { id: 'set-admin', groupe: 'integrations',       title: 'Administration — liens',           Icon: Landmark,      color: 'text-blue-600' },
  { id: 'set-maison', groupe: 'personnel',      title: 'Maison — diffusion',               Icon: Cast,          color: 'text-sky-600',
    mots: 'home assistant enceinte haut-parleur podcast diffuser cast media_player' },
  { id: 'set-nommage', groupe: 'documents',     title: 'Rangement — règles de nommage',    Icon: FileSignature, color: 'text-blue-600',
    mots: 'nom fichier mal nommé série épisode film année musique piste photo date plex format renommer' },
  { id: 'set-antivirus', groupe: 'securite',   title: 'Antivirus',                        Icon: ShieldCheck,   color: 'text-emerald-600',
    mots: 'clamav virus scan securite non examine infecte jamais scanne' },
  { id: 'set-mails', groupe: 'communication',       title: 'Boîtes mail',                      Icon: Inbox,         color: 'text-teal-600',
    mots: 'mail courriel boîte imap smtp gmail yahoo outlook microsoft 365 exchange icloud orange free ovh synology mailplus connecter' },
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
  { id: 'set-utilisateurs', groupe: 'securite', title: 'Utilisateurs',                  Icon: Users,         color: 'text-indigo-600',
    mots: 'personnes comptes connexion sso nas groupe rôle bloquer déconnecter sessions authentification' },
  { id: 'set-apropos', groupe: 'systeme',     title: 'À propos',                         Icon: FileText,      color: 'text-gray-500' },
]

// ── Composant principal ───────────────────────────────────────────────────────

export default function SettingsPage() {
  // Préférence d'affichage du menu Wiki (persistée localement).
  const shelvesCollapsedDefault = useWikiPrefsStore(s => s.shelvesCollapsedDefault)
  const setShelvesCollapsedDefault = useWikiPrefsStore(s => s.setShelvesCollapsedDefault)
  const [dossiers, setDossiers] = useState<DossierSurveille[]>([])
  const [statuts, setStatuts] = useState<{ tika: boolean | null; ollama: boolean | null; ollama_direct: boolean | null; aiguilleur: boolean | null; clamav: boolean | null; bookstack: boolean | null }>({ tika: null, ollama: null, ollama_direct: null, aiguilleur: null, clamav: null, bookstack: null })
  // La passerelle ne sait pas (injoignable, mesure périmée) : Ollama en GRIS, pas en rouge —
  // ce n'est pas l'IA qui est en panne (règle 4 du contrat `/status` de l'AIGUILLEUR).
  const [ollamaInconnu, setOllamaInconnu] = useState(false)
  const [config, setConfig] = useState<ConfigUpdate>({ tika_url: '', ollama_url: '', default_model: '', bookstack_url: '', bookstack_token_id: '', bookstack_token_secret: '', huggingface_token: '', huggingface_user: '', huggingface_password: '', gdrive_client_id: '', gdrive_client_secret: '', dropbox_app_key: '', dropbox_app_secret: '', transcription_url: '', transcription_model: '', transcription_langue: '', transcription_api_key: '', usage_models: '{}', admin_links: '[]', parents_date_terme: '', ha_url: '', ha_token: '', plex_url: '', plex_token: '' })
  // Quelles cles SECRETES sont deja en base. Le backend ne renvoie jamais leur valeur (il
  // renvoie un masque) : sans ce drapeau, un champ vide se lit « rien n'est enregistre »,
  // et on ressaisit un jeton qui etait deja la. Vecu sur Home Assistant.
  const [secretsDefinis, setSecretsDefinis] = useState<Record<string, boolean>>({})
  const [savingConfig, setSavingConfig] = useState(false)
  const [testing, setTesting] = useState<string | null>(null)
  const [models, setModels] = useState<OllamaModel[]>([])
  const [externes, setExternes] = useState<ModeleExterne[]>([])               // modèles GECO (lecture seule)
  const [externesEtat, setExternesEtat] = useState<ExternesEtat>('non_configure')
  const [loadingModels, setLoadingModels] = useState(false)
  const [verifMaj, setVerifMaj] = useState(false)
  // Garde-fou 100% local : toute action qui contacte Internet demande une confirmation.
  const [netConfirm, setNetConfirm] = useState<null | { titre: string; message: string; action: () => void }>(null)
  const [hfError, setHfError] = useState<string | null>(null)   // dernière erreur du test HuggingFace (persistante, visible)
  // Date de la dernière vérif MAJ (persistée en local, sans réseau).
  const [derniereVerif, setDerniereVerif] = useState<string | null>(() => localStorage.getItem('maj_derniere_verif'))
  // Tableau comparatif : évaluation recalculée depuis les faits (persistée en base, donc
  // partagée entre postes — contrairement à la VRAM, propre à la machine qui héberge Ollama).
  const [evalueeLe, setEvalueeLe] = useState<string | null>(null)
  // Recommandations calculées par le backend depuis les FAITS (capacités réelles, taille, MoE).
  // Tant que le tableau n'a jamais été évalué, elles sont nulles → repli sur l'heuristique de nom.
  const [recos, setRecos] = useState<Record<string, string | null> | null>(null)
  const [reevaluation, setReevaluation] = useState(false)
  const [resumeParIA, setResumeParIA] = useState(false)
  // Même saisie que « Analyse IA de l'installation » : on ne la redemande pas deux fois.
  const vramTableau = (() => {
    try {
      const v = parseFloat(JSON.parse(localStorage.getItem('mtq_diagnostic_materiel') || '{}').vram)
      return Number.isFinite(v) && v > 0 ? v : 16
    } catch { return 16 }
  })()
  const [pulls, setPulls] = useState<Record<string, { status: string; pct: number }>>({})
  const [stats, setStats] = useState<DocumentStats | null>(null)

  // Prompts
  const [prompts, setPrompts] = useState<PromptPreset[]>([])
  const [historiquePrompt, setHistoriquePrompt] = useState<string | null>(null)   // preset dont l'historique est ouvert
  const [promptForm, setPromptForm] = useState<PromptFormData>(PROMPT_VIDE)
  const [editingPromptId, setEditingPromptId] = useState<string | null>(null)
  const [showPromptForm, setShowPromptForm] = useState(false)
  const [savingPrompt, setSavingPrompt] = useState(false)

  // Templates
  const [templates, setTemplates] = useState<Template[]>([])
  const [apercuTemplate, setApercuTemplate] = useState<string | null>(null)
  const [uploadingTemplate, setUploadingTemplate] = useState(false)

  // Maintenance
  const [purgingDoublons, setPurgingDoublons] = useState(false)
  const [testingDoublons, setTestingDoublons] = useState(false)
  const [dryRunDoublons, setDryRunDoublons] = useState<Awaited<ReturnType<typeof documentsApi.purgeDoublons>> | null>(null)
  const [reenrichingLot, setReenrichingLot] = useState(false)
  const [embeddingLot, setEmbeddingLot] = useState(false)
  const [analysingLot, setAnalysingLot] = useState(false)
  const [counts, setCounts] = useState<{ reenrich: number; reenrich_echecs: number; sans_embeddings?: number; sans_texte: number; medias: number; images: number; docs_total: number; enrich_total: number; images_total: number; jobs_enrich: number; jobs_analyze: number } | null>(null)
  const [normalisant, setNormalisant] = useState(false)
  const [showAcronymes, setShowAcronymes] = useState(false)
  // Accordéon des sous-blocs de « Sources & indexation » : chacun porte un formulaire différent,
  // on n'en garde qu'UN ouvert à la fois (lisibilité). '' = tout replié.
  // `?sous=scanners` ouvre directement une sous-section (ex. « Créer ce profil » depuis la page Scans).
  const [sousSource, setSousSource] = useState<string>(
    () => new URLSearchParams(window.location.search).get('sous') || 'sources')
  const [acronymes, setAcronymes] = useState('[]')
  const [backuping, setBackuping] = useState(false)
  const [backupAuto, setBackupAuto] = useState('3')   // heures (0 = off)
  const [backupRet, setBackupRet] = useState('8')      // sauvegardes conservées
  const [concGpu, setConcGpu] = useState('2')          // tâches GPU (Ollama) en parallèle
  const [concIo, setConcIo] = useState('3')            // tâches I/O (réseau/disque) en parallèle
  const [plageLots, setPlageLots] = useState({ debut: '', fin: '' })   // plage des lots IA (vide = toujours)
  const [prewarm, setPrewarm] = useState(true)         // garder le modèle de rapport chaud (prewarm)
  const [backups, setBackups] = useState<Array<{ fichier: string; taille_octets: number; date: string; dossier?: string }>>([])
  const [showBackups, setShowBackups] = useState(false)

  // Tableau de bord : grille de cartes → clic = vue détail d'UNE section (master-détail)
  const [recherche, setRecherche] = useState('')
  // Section ouverte en vue détail. Initialisée depuis `?section=<id>` : sans ça, un lien
  // profond (« saisir la date du terme dans les Paramètres ») déposait l'utilisateur sur le
  // tableau de bord, à lui de retrouver la bonne carte parmi treize. Un identifiant inconnu
  // est ignoré plutôt que d'ouvrir une section vide.
  const [antivirus, setAntivirus] = useState<AntivirusTableau | null>(null)
  const [antivirusErreur, setAntivirusErreur] = useState(false)
  const [active, setActive] = useState<string | null>(() => {
    const demandee = new URLSearchParams(window.location.search).get('section')
    return demandee && SETTINGS_SECTIONS.some(s => s.id === demandee) ? demandee : null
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
  const sousProps = (id: string) => ({
    open: sousSource === id,
    onToggle: (n: boolean) => setSousSource(n ? id : ''),
  })
  const ouvrir = (id: string) => { setActive(id); setOpenMap(m => ({ ...m, [id]: true })) }
  const activeMeta = SETTINGS_SECTIONS.find(s => s.id === active)
  // « Utilisateurs » n'existe que si l'authentification est active (sinon il n'y a personne à gérer).
  const authActive = useAuthStore(s => s.authActive)
  const sectionsVisibles = SETTINGS_SECTIONS.filter(s => sectionMatch(s.id) && (s.id !== 'set-utilisateurs' || authActive))

  const toast = useToast()

  // Dossier « Devenir parent » : lien construit depuis l'API des dossiers (jamais un slug en dur).
  const [slugParents, setSlugParents] = useState<string | null>(null)
  useEffect(() => { dossiersApi.list().then(l => setSlugParents(slugDossierParents(l))).catch(() => {}) }, [])

  // Retour du flux OAuth Google (redirection callback → /settings?connecteur=gdrive&statut=…).
  useEffect(() => {
    const p = new URLSearchParams(window.location.search)
    if (p.get('connecteur') === 'gdrive' && p.get('statut')) {
      const st = p.get('statut')
      if (st === 'ok') toast.success('Compte Google Drive connecté ✓')
      else if (st === 'sans_refresh') toast.error('Google n\'a pas renvoyé de jeton — révoque l\'accès dans ton compte Google puis reconnecte.')
      else if (st === 'refus') toast.info('Connexion Google annulée')
      else toast.error('Échec de la connexion Google — vérifie le Client ID/Secret et l\'URI de redirection.')
      window.history.replaceState({}, '', '/settings')   // nettoie l'URL
    }
  }, [toast])

  useEffect(() => {
    foldersApi.list().then(d => setDossiers(d.dossiers)).catch(() => {})
    // En cas d'échec, on le DIT : l'état `null` affichait « Chargement… » à vie (audit du 28/09).
    systemApi.antivirus().then(setAntivirus).catch(() => setAntivirusErreur(true))
    // `ollama_direct` n'est PAS sondé au chargement : il ne sert qu'au téléchargement de modèles,
    // et une sonde de plus à chaque ouverture de page coûterait plus qu'elle n'apprend. Il reste
    // « non vérifié » jusqu'à un clic sur Tester.
    systemApi.services().then(s => {
      setOllamaInconnu(s.ollama.etat === 'inconnu')
      setStatuts({ tika: s.tika.ok, ollama: s.ollama.etat === 'inconnu' ? null : s.ollama.ok, ollama_direct: null, aiguilleur: null, clamav: s.clamav?.ok ?? false, bookstack: s.bookstack?.ok ?? false })
    })
      .catch(() => setStatuts({ tika: false, ollama: false, ollama_direct: null, aiguilleur: null, clamav: false, bookstack: false }))
    systemApi.getConfig().then(c => {
      setSecretsDefinis(Object.fromEntries(
        Object.entries(c).map(([k, v]: [string, any]) => [k, !!v?.defini]),
      ))
      urlGecoEnregistree.current = (c.modeles_externes_url?.valeur ?? '').trim()
      return setConfig({
      tika_url: c.tika_url.valeur, ollama_url: c.ollama_url.valeur,
      ollama_direct_url: c.ollama_direct_url?.valeur ?? '',
      aiguilleur_url: c.aiguilleur_url?.valeur ?? '',
      modeles_externes_url: c.modeles_externes_url?.valeur ?? '',
      default_model: c.default_model.valeur,
      bookstack_url: c.bookstack_url?.valeur ?? '',
      bookstack_token_id: c.bookstack_token_id?.valeur ?? '',
      // Les secrets sont masqués côté backend ; on laisse le champ vide (placeholder « défini »).
      bookstack_token_secret: '',
      huggingface_user: c.huggingface_user?.valeur ?? '',
      huggingface_token: '',
      huggingface_password: '',
      // Connecteurs cloud : client_id en clair (repris), secrets masqués → champ vide.
      gdrive_client_id: c.gdrive_client_id?.valeur ?? '',
      gdrive_client_secret: '',
      dropbox_app_key: c.dropbox_app_key?.valeur ?? '',
      dropbox_app_secret: '',
      transcription_url: c.transcription_url?.valeur ?? '',
      transcription_model: c.transcription_model?.valeur ?? '',
      transcription_langue: c.transcription_langue?.valeur ?? '',
      transcription_api_key: '',   // secret masqué → champ vide
      usage_models: c.usage_models?.valeur ?? '{}',
      admin_links: c.admin_links?.valeur ?? '[]',
      parents_date_terme: c.parents_date_terme?.valeur ?? '',
      ha_url: c.ha_url?.valeur ?? '',
      ha_token: '',   // secret masqué côté backend → champ vide, l'état « défini » le dit
      plex_url: c.plex_url?.valeur ?? '',
      plex_token: '',   // secret masqué : l'état « défini » le dit
      })
    }).catch(() => {})
    systemApi.getConfig().then(c => {
      setAcronymes(c.acronymes?.valeur ?? '[]')
      setBackupAuto(c.backup_auto_heures?.valeur ?? '3')
      setBackupRet(c.backup_retention?.valeur ?? '8')
      setConcGpu(c.concurrence_gpu?.valeur ?? '2')
      setConcIo(c.concurrence_io?.valeur ?? '3')
      setPlageLots({ debut: c.lots_ia_plage_debut?.valeur ?? '', fin: c.lots_ia_plage_fin?.valeur ?? '' })
      setPrewarm((c.prewarm_enabled?.valeur ?? '1').trim().toLowerCase() !== '0')
    }).catch(() => {})
    systemApi.listBackups().then(setBackups).catch(() => {})
    // Chargement local uniquement (pas d'appel réseau). Le badge « officiel/😈 » se renseigne
    // via le bouton « Vérifier les MAJ » (seul moment où l'on contacte le registre Ollama).
    chargerModeles()
    statsApi.getDocumentStats().then(setStats).catch(() => {})
    documentsApi.maintenanceCounts().then(setCounts).catch(() => {})
    promptsApi.list().then(d => setPrompts(d.prompts ?? [])).catch(() => {})
    templatesApi.list().then(d => setTemplates(d.templates ?? [])).catch(() => {})
  }, [])

  // Rafraîchit les compteurs de maintenance toutes les 15 s TANT QUE des jobs (enrich/analyze)
  // tournent → le « restant » décroît en direct et la file d'attente s'actualise sans recharger.
  useEffect(() => {
    const actifs = (counts?.jobs_enrich ?? 0) + (counts?.jobs_analyze ?? 0)
    if (actifs === 0) return
    const id = setInterval(() => {
      documentsApi.maintenanceCounts().then(setCounts).catch(() => {})
    }, 15000)
    return () => clearInterval(id)
  }, [counts?.jobs_enrich, counts?.jobs_analyze])

  async function chargerModeles(checkUpdates = false) {
    if (checkUpdates) setVerifMaj(true); else setLoadingModels(true)
    try {
      const r = await systemApi.models(checkUpdates, vramTableau)
      setModels(r.models)
      setExternes(r.externes ?? [])
      setExternesEtat(r.externes_etat ?? 'non_configure')
      setEvalueeLe(r.evaluee_le ?? null)
      setRecos(r.recommandations ?? null)
      if (checkUpdates) {
        const now = new Date().toISOString()
        localStorage.setItem('maj_derniere_verif', now)  // local uniquement
        setDerniereVerif(now)
      }
    } catch {
      setModels([])
      setExternes([])
      setExternesEtat('injoignable')   // sinon l'ancien « disponible » resterait affiché, avec 0 modèle
    } finally {
      setLoadingModels(false)
      setVerifMaj(false)
    }
  }

  /** Recalcule le tableau comparatif depuis l'installation réelle, puis recharge la liste. */
  const reevaluerTableau = async () => {
    setReevaluation(true)
    try {
      const r = await systemApi.reevaluerModeles(vramTableau, resumeParIA)
      setRecos(r.recommandations)
      setEvalueeLe(r.evaluee_le)
      // Recharge la liste : descriptifs, badges et sélecteurs « Modèle par usage » repartent
      // tous de la même évaluation — sinon le tableau disait une chose et les 💡 une autre.
      await chargerModeles()
      toast.success(`Tableau et recommandations mis à jour (${Object.keys(r.evaluations).length} modèles).`)
    } catch {
      toast.error('Mise à jour impossible (Ollama injoignable ?).')
    } finally {
      setReevaluation(false)
    }
  }

  const mettreAJourModele = async (name: string) => {
    setPulls(p => ({ ...p, [name]: { status: 'démarrage…', pct: 0 } }))
    try {
      await systemApi.pullModel(name, prog => {
        if (prog.error) throw new Error(prog.error)
        const pct = prog.total ? Math.round(((prog.completed ?? 0) / prog.total) * 100) : 0
        setPulls(p => ({ ...p, [name]: { status: prog.status, pct } }))
      })
      toast.success(`${name} : à jour`)
      await chargerModeles(true)
    } catch {
      toast.error(`Échec mise à jour ${name}`)
    } finally {
      setPulls(p => { const n = { ...p }; delete n[name]; return n })
    }
  }

  // Résultat du DERNIER test par service (persistant) → badge « Testé le … » / « Liaison non vérifiée ».
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; at: number; erreur?: string }>>(() => {
    try { return JSON.parse(localStorage.getItem('mtq_test_results') || '{}') } catch { return {} }
  })
  // La RAISON de l'échec est conservée avec le résultat : un toast disparaît en trois
  // secondes, et « liaison non vérifiée » n'a jamais aidé personne à corriger quoi que ce
  // soit. « Jeton refusé » et « injoignable » n'envoient pas au même endroit.
  const marquerTest = (service: string, ok: boolean, erreur?: string) => setTestResults(prev => {
    const next = { ...prev, [service]: { ok, at: Date.now(), erreur: ok ? undefined : erreur } }
    localStorage.setItem('mtq_test_results', JSON.stringify(next))
    return next
  })
  const badgeTest = (service: string) => {
    const r = testResults[service]
    if (!r) return null
    const d = new Date(r.at).toLocaleString('fr-FR')
    return r.ok
      ? <span className="text-xs text-green-600 flex items-center gap-1 shrink-0" title={`Testé le ${d}`}><CheckCircle size={13} /> Testé le {new Date(r.at).toLocaleDateString('fr-FR')}</span>
      : <span className="text-xs text-red-500 flex items-start gap-1 min-w-0" title={`Échec le ${d}`}>
          <XCircle size={13} className="shrink-0 mt-0.5" />
          <span className="min-w-0">Échec{r.erreur ? ` — ${r.erreur}` : ' — liaison non vérifiée'}</span>
        </span>
  }

  // Test HuggingFace = appel réseau (whoami) → toujours via confirmation (netConfirm).
  // L'erreur est aussi conservée dans `hfError` (affichée à côté du badge) : un toast disparaît
  // trop vite pour lire la vraie cause.
  const testerHF = async () => {
    setTesting('huggingface')
    setHfError(null)
    try {
      const r = await systemApi.testService('huggingface', config)
      marquerTest('huggingface', r.ok)
      if (r.ok) {
        toast.success(`HuggingFace OK — connecté en tant que « ${r.user ?? '?'} »`)
      } else {
        setHfError(r.erreur ?? 'échec')
        toast.error(`HuggingFace : ${r.erreur ?? 'échec'}`)
      }
    } catch (e) {
      marquerTest('huggingface', false)
      const msg = extractApiError(e)
      setHfError(msg)
      toast.error(`Test HuggingFace échoué : ${msg}`)
    } finally {
      setTesting(null)
    }
  }

  const testerService = async (service: 'tika' | 'ollama' | 'ollama_direct' | 'aiguilleur' | 'bookstack' | 'transcription' | 'ha' | 'plex') => {
    // Le nom affiché, pas la clé technique : « ollama_direct » ne dit rien à l'utilisateur.
    const nom = service === 'ollama_direct' ? 'MAJ modèles' : service === 'aiguilleur' ? 'Voyant AIGUILLEUR'
      : service === 'ollama' ? 'IA — inférence' : service
    setTesting(service)
    try {
      const r = await systemApi.testService(service, config)   // teste les valeurs saisies (avant sauvegarde)
      setStatuts(s => ({ ...s, [service]: r.ok }))
      if (service === 'ollama') setOllamaInconnu(false)
      marquerTest(service, r.ok, (r as { erreur?: string }).erreur)
      // Passerelle joignable : on dit AUSSI ce qu'elle voit d'Ollama (sa phrase, telle quelle).
      const vu = (r as { libelle?: string | null }).libelle
      r.ok ? toast.success(`${nom} : connexion OK${vu ? ` — ${vu}` : ''}`)
           : toast.error(`${nom} : ${(r as { erreur?: string }).erreur || `injoignable (${r.url})`}`)
    } catch {
      marquerTest(service, false)
      toast.error(`Test ${nom} échoué`)
    } finally {
      setTesting(null)
    }
  }

  // ── Liste des modèles GECO : enregistrée TOUTE SEULE (sortie du champ, Entrée, test réussi) ──
  // Elle ne dépend plus du bouton « Enregistrer » du bas de page : le 13/11/2026, deux
  // enregistrements réussis sont partis sans elle, et le champ est revenu vide.
  const urlGecoEnregistree = useRef('')
  const envoiGeco = useRef<string | null>(null)
  const rechargeGeco = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(rechargeGeco.current), [])

  const enregistrerUrlGeco = async (saisie: string): Promise<boolean> => {
    const valeur = saisie.trim()
    // Quitter le champ en cliquant « Tester » lance deux appels à la suite : un seul envoi.
    if (valeur === urlGecoEnregistree.current || valeur === envoiGeco.current) return true
    envoiGeco.current = valeur
    try {
      await systemApi.updateConfig({ modeles_externes_url: valeur })
      urlGecoEnregistree.current = valeur
      setConfig(c => ({ ...c, modeles_externes_url: valeur }))
      toast.success(valeur ? 'Adresse des modèles GECO enregistrée' : 'Liste des modèles GECO désactivée')
      // Le backend tourne en plusieurs process, et chacun relit les réglages au plus toutes les
      // 2 s : recharger la liste tout de suite pourrait tomber sur l'ancienne adresse.
      window.clearTimeout(rechargeGeco.current)
      rechargeGeco.current = window.setTimeout(() => chargerModeles(), 2500)
      return true
    } catch (e) {
      toast.error(`Adresse des modèles GECO non enregistrée : ${extractApiError(e)}`)
      return false
    } finally {
      envoiGeco.current = null
    }
  }

  const testerListeGeco = async () => {
    const valeur = (config.modeles_externes_url ?? '').trim()
    setTesting('modeles_externes')
    try {
      const r = await systemApi.testService('modeles_externes', { modeles_externes_url: valeur })
      marquerTest('modeles_externes', r.ok, r.erreur ?? undefined)
      if (!r.ok) {
        toast.error(`Modèles GECO : ${r.erreur || 'liste injoignable'}`)
        return
      }
      const nb = r.nb ?? 0
      toast.success(`Modèles GECO : liste lue — ${nb} modèle${nb > 1 ? 's' : ''}, dont ${r.nb_texte ?? 0} de texte`)
      await enregistrerUrlGeco(valeur)   // une adresse qui répond est enregistrée sans autre geste
    } catch (e) {
      marquerTest('modeles_externes', false)
      toast.error(`Test des modèles GECO échoué : ${extractApiError(e)}`)
    } finally {
      setTesting(null)
    }
  }

  const sauvegarderConfig = async () => {
    setSavingConfig(true)
    try {
      await systemApi.updateConfig(config)
      // Les secrets saisis sont désormais enregistrés : on le dit, et on vide leur champ.
      const apres = apresEnregistrementSecrets(config, secretsDefinis)
      setConfig(apres.config); setSecretsDefinis(apres.definis)
      urlGecoEnregistree.current = (config.modeles_externes_url ?? '').trim()
      toast.success('Configuration enregistrée')
      // Re-vérifie les statuts et recharge les modèles avec les nouvelles URLs
      const s = await systemApi.services()
      setOllamaInconnu(s.ollama.etat === 'inconnu')
      setStatuts(prec => ({ tika: s.tika.ok, ollama: s.ollama.etat === 'inconnu' ? null : s.ollama.ok, ollama_direct: prec.ollama_direct, aiguilleur: prec.aiguilleur, clamav: s.clamav?.ok ?? false, bookstack: s.bookstack?.ok ?? false }))
      chargerModeles()
      // Même précaution que l'enregistrement seul de l'adresse GECO : l'autre process du backend
      // relit les réglages au plus toutes les 2 s, le rechargement immédiat ci-dessus peut tomber
      // sur lui et afficher l'ANCIEN état (liste GECO, voyants). On recharge une seconde fois.
      window.clearTimeout(rechargeGeco.current)
      rechargeGeco.current = window.setTimeout(() => {
        chargerModeles()
        systemApi.services().then(s2 => {
          setOllamaInconnu(s2.ollama.etat === 'inconnu')
          setStatuts(prec => ({ ...prec, tika: s2.tika.ok, ollama: s2.ollama.etat === 'inconnu' ? null : s2.ollama.ok,
            clamav: s2.clamav?.ok ?? false, bookstack: s2.bookstack?.ok ?? false }))
        }).catch(() => { /* les voyants gardent l'état du premier rechargement */ })
      }, 2500)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSavingConfig(false)
    }
  }

  const supprimerDossier = async (id: string) => {
    try {
      await foldersApi.remove(id)
      setDossiers(prev => prev.filter(d => d.id !== id))
      toast.success('Dossier retiré de la surveillance')
    } catch {
      toast.error('Erreur suppression dossier')
    }
  }

  const scannerDossier = async (id: string) => {
    try {
      await foldersApi.scan(id)
      toast.info('Scan lancé en arrière-plan')
    } catch {
      toast.error('Erreur lancement du scan')
    }
  }

  const toggleActif = async (d: DossierSurveille) => {
    try {
      const mis = await foldersApi.update(d.id, { actif: !d.actif })
      setDossiers(prev => prev.map(x => x.id === d.id ? mis : x))
    } catch {
      toast.error('Erreur mise à jour')
    }
  }

  // ── Handlers prompts ────────────────────────────────────────────────────────

  const ouvrirNouveauPrompt = () => {
    setEditingPromptId(null)
    setPromptForm(PROMPT_VIDE)
    setShowPromptForm(true)
  }

  const ouvrirEditionPrompt = (p: PromptPreset) => {
    setEditingPromptId(p.id)
    setPromptForm({
      nom: p.nom,
      description: p.description ?? '',
      prompt_text: p.prompt_text,
      categorie: p.categorie ?? '',
      modele_prefere: p.modele_prefere ?? '',
    })
    setShowPromptForm(true)
  }

  const sauvegarderPrompt = async () => {
    if (!promptForm.nom.trim() || !promptForm.prompt_text.trim()) {
      toast.error('Le nom et le texte du prompt sont requis')
      return
    }
    setSavingPrompt(true)
    const payload = {
      nom: promptForm.nom.trim(),
      description: promptForm.description.trim() || undefined,
      prompt_text: promptForm.prompt_text,
      categorie: (promptForm.categorie || undefined) as PromptPreset['categorie'],
      modele_prefere: promptForm.modele_prefere.trim() || undefined,
    }
    try {
      if (editingPromptId) {
        const mis = await promptsApi.update(editingPromptId, payload)
        setPrompts(prev => prev.map(p => p.id === editingPromptId ? mis : p))
        toast.success('Prompt mis à jour')
      } else {
        const cree = await promptsApi.create(payload)
        setPrompts(prev => [...prev, cree])
        toast.success('Prompt créé')
      }
      setShowPromptForm(false)
      setPromptForm(PROMPT_VIDE)
      setEditingPromptId(null)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSavingPrompt(false)
    }
  }

  const supprimerPrompt = async (id: string) => {
    try {
      await promptsApi.delete(id)
      setPrompts(prev => prev.filter(p => p.id !== id))
      if (editingPromptId === id) { setShowPromptForm(false); setEditingPromptId(null) }
      toast.success('Prompt supprimé')
    } catch {
      toast.error('Erreur suppression prompt')
    }
  }

  // ── Handlers templates ──────────────────────────────────────────────────────

  const uploaderTemplate = async (file: File) => {
    setUploadingTemplate(true)
    try {
      const tpl = await templatesApi.upload(file)
      setTemplates(prev => [...prev, tpl])
      toast.success(`Template "${tpl.nom}" ajouté`)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setUploadingTemplate(false)
    }
  }

  // Dry-run : simule la purge et affiche le récap SANS rien supprimer.
  const testerDoublons = async () => {
    setTestingDoublons(true)
    try {
      const res = await documentsApi.purgeDoublons(true)
      setDryRunDoublons(res)
      toast.info(res.message)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setTestingDoublons(false)
    }
  }

  const purgerDoublons = async () => {
    setPurgingDoublons(true)
    try {
      const res = await documentsApi.purgeDoublons()
      toast.success(res.message)
      setDryRunDoublons(null)
      statsApi.getDocumentStats().then(setStats).catch(() => {})
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setPurgingDoublons(false)
    }
  }

  const rafraichirMaintenance = () => {
    statsApi.getDocumentStats().then(setStats).catch(() => {})
    documentsApi.maintenanceCounts().then(setCounts).catch(() => {})
    systemApi.iaStatus().then(s => { setIaPause(s.pause); setIaEnCours(s.en_cours) }).catch(() => {})
  }

  // Pause / reprise de l'IA (libère Ollama pour un autre usage).
  const [iaPause, setIaPause] = useState(false)
  const [iaEnCours, setIaEnCours] = useState(0)
  const [iaBusy, setIaBusy] = useState(false)

  const basculerIA = async (pause: boolean, annuler = false) => {
    setIaBusy(true)
    try {
      const r = await systemApi.iaPause(pause, annuler)
      setIaPause(r.pause)
      toast.success(pause
        ? `IA en pause — Ollama se libère${r.annulees ? ` (${r.annulees} tâche(s) en cours annulée(s))` : ''}. Le worker applique sous ~10 s.`
        : 'IA reprise — le traitement redémarre.')
      setTimeout(rafraichirMaintenance, 1500)
    } catch (e) { toast.error(extractApiError(e)) } finally { setIaBusy(false) }
  }

  // Normalise casse/accents des tags & catégories (fusionne les variantes ; sigles → MAJ).
  const normaliser = async () => {
    setNormalisant(true)
    try {
      const { resume } = await systemApi.normaliserMetadata()
      const n = Object.entries(resume).map(([k, v]) => `${k}: ${v}`).join(' · ')
      toast.success(`Normalisation faite${n ? ` — ${n}` : ''}`)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setNormalisant(false)
    }
  }

  // Sauvegarde de la base (pg_dump) → fichier dans storage/backups/.
  const sauvegarder = async () => {
    setBackuping(true)
    try {
      const r = await systemApi.backupDb()
      toast.success(`Sauvegarde créée (${(r.taille_octets / 1024 / 1024).toFixed(0)} Mo)`)
      systemApi.listBackups().then(setBackups).catch(() => {})
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setBackuping(false)
    }
  }

  // Relance l'IA (durable) sur les documents extraits AVEC texte mais non enrichis.
  const reenrichLot = async (inclureEchecs = false) => {
    setReenrichingLot(true)
    try {
      const res = await documentsApi.reenrichBatch(inclureEchecs)
      toast.success(res.message)
      rafraichirMaintenance()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setReenrichingLot(false)
    }
  }

  // Remet en file l'indexation sémantique (durable) des documents qui ont du texte mais aucun vecteur.
  const embedLot = async () => {
    setEmbeddingLot(true)
    try {
      const res = await documentsApi.embedBatch()
      toast.success(res.message)
      rafraichirMaintenance()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEmbeddingLot(false)
    }
  }

  // Ré-analyse le CONTENU (durable) des documents SANS texte (Tika/fetch SMB, zéro doublon).
  const analyserLot = async () => {
    setAnalysingLot(true)
    try {
      const res = await documentsApi.analyzeBatch('all')
      toast.success(res.message)
      rafraichirMaintenance()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setAnalysingLot(false)
    }
  }

  // Décrit les IMAGES cataloguées via l'IA vision (qwen2.5vl) → texte + embeddings → cherchables.
  // Ciblé (images seulement) pour NE PAS rapatrier vidéos/audio (risque disque).
  const [analysingImages, setAnalysingImages] = useState(false)
  const LOT_IMAGES = 5000   // taille d'un lot d'images par clic (le worker les traite progressivement)
  // Ciblage par DOSSIER : décrire seulement les images d'un dossier (au lieu de tout le NAS).
  const [imgSources, setImgSources] = useState<Source[]>([])
  const [imgSourceId, setImgSourceId] = useState('')
  const [imgPrefixe, setImgPrefixe] = useState('')
  const [imgPrefixeLabel, setImgPrefixeLabel] = useState('')
  const [imgPicker, setImgPicker] = useState(false)
  const [imgDossierNb, setImgDossierNb] = useState<number | null>(null)
  useEffect(() => { sourcesApi.list().then(setImgSources).catch(() => {}) }, [])
  // Recompte les images du dossier ciblé quand il change.
  useEffect(() => {
    if (!imgPrefixe) { setImgDossierNb(null); return }
    documentsApi.imagesCount(imgPrefixe).then(r => setImgDossierNb(r.images)).catch(() => setImgDossierNb(null))
  }, [imgPrefixe])

  // `cible` = 'dossier' (uniquement le dossier ciblé) | 'tout' (tout le NAS — déconseillé).
  const decrireImages = async (cible: 'dossier' | 'tout') => {
    const prefixe = cible === 'dossier' ? imgPrefixe : ''
    const restant = cible === 'dossier' ? (imgDossierNb ?? 0) : (counts?.images ?? 0)
    const lot = Math.min(restant, LOT_IMAGES)
    if (restant === 0) { toast.info('Aucune image à décrire dans ce périmètre'); return }
    const ou = cible === 'dossier' ? `du dossier « ${imgPrefixeLabel} »` : 'de TOUT le NAS (tous dossiers)'
    if (!await confirmerTexte(`Décrire un lot de ${lot} image(s) ${ou} (sur ${restant} restantes) ?\nTraitement long et gourmand en GPU. Reclique pour enchaîner les lots suivants.`)) return
    setAnalysingImages(true)
    try {
      const res = await documentsApi.analyzeBatch('images', LOT_IMAGES, prefixe || undefined)
      toast.success(res.message)
      rafraichirMaintenance()
      if (imgPrefixe) documentsApi.imagesCount(imgPrefixe).then(r => setImgDossierNb(r.images)).catch(() => {})
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setAnalysingImages(false)
    }
  }

  // Ligne « Total · Traité · Restant · en file » sous une action de maintenance.
  const ligneAvancement = (total: number, restant: number, enFile: number) => {
    const traite = Math.max(0, total - restant)
    const pct = total > 0 ? Math.round((traite / total) * 100) : 0
    return (
      <p className="text-xs mt-1 flex items-center gap-2 flex-wrap">
        <span className="text-gray-500">Total <strong>{total.toLocaleString('fr-FR')}</strong></span>
        <span className="text-green-600">· Traité <strong>{traite.toLocaleString('fr-FR')}</strong> ({pct}%)</span>
        <span className="text-amber-600">· Restant <strong>{restant.toLocaleString('fr-FR')}</strong></span>
        {enFile > 0 && <span className="text-violet-600 flex items-center gap-1"><LoadingSpinner size={10} /> {enFile.toLocaleString('fr-FR')} en file/en cours</span>}
      </p>
    )
  }

  // Compteurs réels (via /documents/maintenance/counts).
  const enEchecRepete = counts?.reenrich_echecs ?? 0   // déjà en échec 3 fois → plus relancés d'office
  const nonAnalyses = Math.max(0, (counts?.reenrich ?? 0) - enEchecRepete)   // relançables par le bouton
  const sansTexte = counts?.sans_texte ?? 0   // extraits/erreur SANS texte → ré-analyse contenu
  const aAnalyser = sansTexte + (counts?.medias ?? 0)   // + médias catalogued (scope 'all')

  const supprimerTemplate = async (id: string) => {
    try {
      await templatesApi.delete(id)
      setTemplates(prev => prev.filter(t => t.id !== id))
      toast.success('Template supprimé')
    } catch {
      toast.error('Erreur suppression template')
    }
  }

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
            className="flex items-center gap-1.5 self-start text-sm text-gray-500 hover:text-gray-800"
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

      <CollapsibleSection {...secProps('set-sources')} id="set-sources" icon={<Database size={16} className="text-blue-600" />} title="Sources & indexation">
       <div className="flex flex-col gap-3 pt-1">

      {/* ── Import direct de documents ────────────────────────── */}
      <CollapsibleSection {...sousProps('import')} icon={<Upload size={15} className="text-blue-600" />} title="Import direct">
        <p className="text-xs text-gray-400 mb-3">
          Glissez-déposez des documents pour les indexer immédiatement, sans passer par un dossier surveillé.
        </p>
        <UploadDropZone onDone={() => statsApi.getDocumentStats().then(setStats).catch(() => {})} />
      </CollapsibleSection>

      {/* ── Sources de fichiers (local / NAS SMB) ─────────────── */}
      <CollapsibleSection {...sousProps('sources')} icon={<Database size={15} className="text-blue-600" />} title="Sources de fichiers">
        <p className="text-xs text-gray-500 mb-3">
          Déclare ton NAS (ou un autre serveur), liste ses partages, et indexe les dossiers
          choisis. Les identifiants sont chiffrés en base.
        </p>
        <SourcesManager />
      </CollapsibleSection>

      {/* ── Règles de classement par emplacement (doc des applications…) ── */}
      <CollapsibleSection {...sousProps('regles-classement')} icon={<Database size={15} className="text-blue-600" />} title="Règles de classement">
        <ReglesClassementManager />
      </CollapsibleSection>

      {/* ── Scanners & profils de scan ──────────────────────────
          Un scanner eSCL (Canon en Wi-Fi, NAPS2 qui partage le Brother…) + des profils
          « bon répertoire, bons tags ». La boîte à scans se consulte dans la page Scans. */}
      <CollapsibleSection {...sousProps('scanners')} icon={<ScanLine size={15} className="text-teal-600" />} title="Scanners & profils de scan">
        <ScannersManager />
      </CollapsibleSection>

      {/* ── Connecteurs cloud (Drive / Dropbox) ───────────────
          Un compte connecteur = une SOURCE côté backend → sa place est ici, avec les autres
          sources, et non dans une section à part. Repliable comme ses voisines : les identifiants
          d'app OAuth sont une config ponctuelle qui n'a pas à rester à l'écran. */}
      <CollapsibleSection {...sousProps('connecteurs')} icon={<Cloud size={15} className="text-sky-600" />} title="Connecteurs cloud (Drive / Dropbox)">
        <p className="text-xs text-gray-500 mb-3">
          Indexer un <strong>Google Drive</strong> ou un <strong>Dropbox</strong> comme n'importe quelle
          autre source. Prérequis à saisir <strong>une seule fois</strong> : les identifiants de ton
          application OAuth (stockés <strong>chiffrés en local</strong>). <strong>Le flux de connexion et
          l'indexation seront branchés ensuite</strong> — rien n'est envoyé pour l'instant.
        </p>
        <div className="space-y-4">
          {/* Google Drive */}
          <div className="space-y-2">
            <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-sky-600" /> Google Drive</div>
            <div className="flex items-center gap-2">
              <label className="text-sm w-24 shrink-0 text-gray-600">Client ID</label>
              <input
                type="text"
                value={config.gdrive_client_id ?? ''}
                onChange={e => setConfig(c => ({ ...c, gdrive_client_id: e.target.value }))}
                placeholder="…apps.googleusercontent.com"
                className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
              />
            </div>
            <div className="flex items-center gap-2">
              <label className="text-sm w-24 shrink-0 text-gray-600">Client secret</label>
              <input
                type="password"
                value={config.gdrive_client_secret ?? ''}
                onChange={e => setConfig(c => ({ ...c, gdrive_client_secret: e.target.value }))}
                placeholder={placeholderSecret(secretsDefinis.gdrive_client_secret, "••• vide = conserver l'existant •••")}
                className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
              />
            </div>
            <SecretEnregistre defini={secretsDefinis.gdrive_client_secret} className="ml-[6.5rem]" />
            {/* Connexion OAuth d'un compte + liste des comptes connectés. */}
            <GoogleDriveAccounts clientConfigured={!!config.gdrive_client_id} />
          </div>
          {/* Dropbox */}
          <div className="space-y-2 border-t border-gray-100 pt-3">
            <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-blue-500" /> Dropbox</div>
            <div className="flex items-center gap-2">
              <label className="text-sm w-24 shrink-0 text-gray-600">App key</label>
              <input
                type="text"
                value={config.dropbox_app_key ?? ''}
                onChange={e => setConfig(c => ({ ...c, dropbox_app_key: e.target.value }))}
                placeholder="Clé publique de l'app Dropbox"
                className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
              />
            </div>
            <div className="flex items-center gap-2">
              <label className="text-sm w-24 shrink-0 text-gray-600">App secret</label>
              <input
                type="password"
                value={config.dropbox_app_secret ?? ''}
                onChange={e => setConfig(c => ({ ...c, dropbox_app_secret: e.target.value }))}
                placeholder={placeholderSecret(secretsDefinis.dropbox_app_secret, "••• vide = conserver l'existant •••")}
                className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
              />
            </div>
            <SecretEnregistre defini={secretsDefinis.dropbox_app_secret} className="ml-[6.5rem]" />
          </div>
          {/* WebDAV — connecteur générique (Nextcloud / kDrive / Synology WebDAV…), auth simple */}
          <div className="space-y-2 border-t border-gray-100 pt-3">
            <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-indigo-500" /> WebDAV (Nextcloud, kDrive, Synology…)</div>
            <p className="text-xs text-gray-500">
              Connecteur <strong>générique</strong> par <strong>URL + identifiants</strong> (pas d'OAuth) —
              couvre Nextcloud/ownCloud, Infomaniak kDrive, Synology WebDAV, serveurs <code>mod_dav</code>…
            </p>
            <WebDavAccounts />
          </div>
          {/* reMarkable (tablette) — appairage par code à usage unique */}
          <div className="space-y-2 border-t border-gray-100 pt-3">
            <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-slate-600" /> reMarkable (tablette)</div>
            <p className="text-xs text-gray-500">
              Indexe les <strong>PDF/EPUB et notes</strong> de ton compte <strong>reMarkable Cloud</strong>.
              Appairage par <strong>code à usage unique</strong>. <em>API cloud non officielle — à valider sur ton compte.</em>
            </p>
            <RemarkableAccounts />
          </div>
          <div className="flex justify-end pt-1">
            <button
              type="button"
              onClick={sauvegarderConfig}
              disabled={savingConfig}
              className="flex items-center gap-2 px-3 py-2 bg-sky-600 text-white text-sm rounded-lg hover:bg-sky-700 disabled:opacity-50"
            >
              <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
            </button>
          </div>
        </div>
      </CollapsibleSection>

      {/* ── Transcription audio (parole → texte) ─────────────── */}
      <CollapsibleSection {...sousProps('transcription')} icon={<Mic size={15} className="text-rose-600" />} title="Transcription audio (parole → texte)">
        <p className="text-xs text-gray-500 mb-3">
          Rend les <strong>fichiers audio</strong> (dictaphone Plaud, mémos, réunions…)
          <strong> recherchables</strong> : ils sont <strong>transcrits en texte</strong> puis indexés/enrichis
          comme un document. Nécessite un <strong>serveur de transcription local</strong> exposant l'API
          compatible OpenAI <code>/v1/audio/transcriptions</code> (faster-whisper-server, LocalAI…).
          <strong> URL vide = désactivé</strong> (l'audio reste catalogué sans texte). 100 % local.
        </p>
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">URL serveur</label>
            <input type="text" value={config.transcription_url ?? ''}
              onChange={e => setConfig(c => ({ ...c, transcription_url: e.target.value }))}
              placeholder="http://localhost:8001 (vide = désactivé)"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-rose-400" />
          </div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Modèle</label>
            <input type="text" value={config.transcription_model ?? ''}
              onChange={e => setConfig(c => ({ ...c, transcription_model: e.target.value }))}
              placeholder="Systran/faster-whisper-large-v3"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-rose-400" />
          </div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Langue</label>
            <input type="text" value={config.transcription_langue ?? ''}
              onChange={e => setConfig(c => ({ ...c, transcription_langue: e.target.value }))}
              placeholder="fr (indice — améliore la précision)"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-rose-400" />
          </div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Clé API</label>
            <input type="password" value={config.transcription_api_key ?? ''}
              onChange={e => setConfig(c => ({ ...c, transcription_api_key: e.target.value }))}
              placeholder={placeholderSecret(secretsDefinis.transcription_api_key, "••• facultatif (souvent inutile en local) •••")}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-rose-400" />
          </div>
          <SecretEnregistre defini={secretsDefinis.transcription_api_key} className="ml-[6.5rem]" />
          <div className="flex items-center justify-end gap-2 pt-1">
            {badgeTest('transcription')}
            <button type="button" onClick={() => testerService('transcription')} disabled={testing === 'transcription'}
              className="flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50">
              {testing === 'transcription' ? <Loader2 size={14} className="animate-spin" /> : <Wifi size={14} />} Tester
            </button>
            <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
              className="flex items-center gap-2 px-3 py-2 bg-rose-600 text-white text-sm rounded-lg hover:bg-rose-700 disabled:opacity-50">
              <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
            </button>
          </div>
        </div>
      </CollapsibleSection>

      {/* ── Dossiers indexés (par source) ────────────────────── */}
      <CollapsibleSection {...sousProps('indexes')} icon={<FolderOpen size={15} className="text-amber-600" />} title="Dossiers indexés">
        <p className="text-xs text-gray-500 mb-3">
          Ce qui est <strong>réellement dans la GED</strong>, par source. Bouton <strong>« Gérer »</strong>
          pour ouvrir l'arbre et <strong>retirer des dossiers de l'index</strong> (les fichiers du NAS
          ne sont pas supprimés). Pour indexer, passe par <strong>« Sources de fichiers »</strong> ci-dessus.
        </p>

        <IndexedSourcesSummary />

        {/* Surveillance automatique — affichée seulement si des dossiers sont surveillés */}
        {dossiers.length > 0 && (
          <div className="mt-5">
            <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
              Surveillance automatique (scan périodique)
            </h3>
            <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
              {dossiers.map((d, i) => (
                <div
                  key={d.id}
                  className={`flex items-center gap-3 px-4 py-3 ${i > 0 ? 'border-t border-gray-100' : ''}`}
                >
                  <button
                    onClick={() => toggleActif(d)}
                    className={`w-2.5 h-2.5 rounded-full shrink-0 transition-colors ${d.actif ? 'bg-green-400' : 'bg-gray-300'}`}
                    title={d.actif ? 'Actif — cliquer pour désactiver' : 'Inactif — cliquer pour activer'}
                  />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-800 truncate">{d.nom_affichage || d.chemin}</p>
                    {d.nom_affichage && (
                      <p className="text-xs text-gray-400 truncate font-mono">{d.chemin}</p>
                    )}
                    {d.dernier_scan && (
                      <p className="text-xs text-gray-400">
                        Dernier scan : {new Date(d.dernier_scan).toLocaleString('fr-FR')}
                      </p>
                    )}
                    {/* Un dossier démonté ne se voyait que dans le journal serveur : « rien de
                        neuf » et « pas regardé depuis des semaines » se ressemblaient. */}
                    {d.dernier_scan_erreur && (
                      <p className="text-xs text-red-600">⚠ {d.dernier_scan_erreur}</p>
                    )}
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      onClick={() => scannerDossier(d.id)}
                      title="Forcer un scan immédiat"
                      className="p-1.5 text-gray-400 hover:text-blue-500 hover:bg-blue-50 rounded-md transition-colors"
                    >
                      <RefreshCw size={14} />
                    </button>
                    <button
                      onClick={() => supprimerDossier(d.id)}
                      title="Retirer de la surveillance"
                      className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-md transition-colors"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
            <p className="text-xs text-gray-400 mt-2">
              ↻ force un scan · ● active/désactive la surveillance.
            </p>
          </div>
        )}
      </CollapsibleSection>

       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-generation')} id="set-generation" icon={<MessageSquare size={16} className="text-amber-600" />} title="Génération — prompts & templates">
       <div className="flex flex-col gap-6 pt-1">

      {/* ── Prompts pré-enregistrés ───────────────────────── */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-semibold text-gray-800">Prompts pré-enregistrés</h2>
          <button
            onClick={ouvrirNouveauPrompt}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
          >
            <Plus size={13} />
            Nouveau prompt
          </button>
        </div>

        {/* Formulaire création/édition */}
        {showPromptForm && (
          <div className="bg-white border border-blue-200 rounded-lg p-4 mb-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-medium text-gray-700">
                {editingPromptId ? 'Modifier le prompt' : 'Nouveau prompt'}
              </h3>
              <button onClick={() => setShowPromptForm(false)} className="text-gray-400 hover:text-gray-600">
                <X size={14} />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-gray-500 mb-1">Nom *</label>
                <input
                  type="text"
                  value={promptForm.nom}
                  onChange={e => setPromptForm(f => ({ ...f, nom: e.target.value }))}
                  placeholder="Ex: Synthèse de contrat"
                  className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400"
                />
              </div>
              <div>
                <label className="block text-xs text-gray-500 mb-1">Catégorie</label>
                <select
                  value={promptForm.categorie}
                  onChange={e => setPromptForm(f => ({ ...f, categorie: e.target.value }))}
                  className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400 bg-white"
                >
                  <option value="">— Aucune —</option>
                  {Object.entries(CATEGORIES_PROMPT).map(([v, l]) => (
                    <option key={v} value={v}>{l}</option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Description</label>
              <input
                type="text"
                value={promptForm.description}
                onChange={e => setPromptForm(f => ({ ...f, description: e.target.value }))}
                placeholder="Description courte (optionnel)"
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Texte du prompt *</label>
              <textarea
                value={promptForm.prompt_text}
                onChange={e => setPromptForm(f => ({ ...f, prompt_text: e.target.value }))}
                rows={5}
                placeholder="Écrivez le prompt ici…"
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400 resize-y font-mono"
              />
              {promptForm.prompt_text.trim() && (
                <div className="mt-2">
                  <RelirePromptButton
                    texte={promptForm.prompt_text}
                    // La catégorie dit l'usage : « Tableau comparatif » impose un prompt de contenu, pas de mise en forme.
                    mode={['comparatif', 'classement', 'reference'].includes(promptForm.categorie) ? promptForm.categorie : 'rapport_libre'}
                    model={promptForm.modele_prefere || undefined}
                    onRemplacer={t => setPromptForm(f => ({ ...f, prompt_text: t }))}
                  />
                </div>
              )}
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Modèle préféré</label>
              {/* Liste des modèles INSTALLÉS (un nom tapé à la main pouvait viser un modèle absent).
                  Un modèle enregistré mais désinstallé reste affiché, signalé, pour ne pas l'effacer en silence. */}
              <select
                value={promptForm.modele_prefere}
                onChange={e => setPromptForm(f => ({ ...f, modele_prefere: e.target.value }))}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-1 focus:ring-blue-400"
              >
                <option value="">Aucun — le modèle choisi dans Créer (« Auto » par défaut)</option>
                {promptForm.modele_prefere && !models.some(m => m.name === promptForm.modele_prefere)
                  && !externes.some(m => m.name === promptForm.modele_prefere) && (
                  <option value={promptForm.modele_prefere}>{promptForm.modele_prefere} (non installé)</option>
                )}
                <OptionsModeles modeles={models} externes={externes}
                  libelle={m => `${m.name}${m.size ? ` — ${(m.size / 1e9).toFixed(1)} Go` : ''}`} />
              </select>
              <p className="text-[11px] text-gray-400 mt-1">
                Appliqué automatiquement quand ce prompt est choisi dans « Prompts pré-enregistrés ».
              </p>
            </div>
            <div className="flex gap-2 pt-1">
              <button
                onClick={sauvegarderPrompt}
                disabled={savingPrompt}
                className="flex items-center gap-1.5 text-xs px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors font-medium"
              >
                <Save size={13} />
                {savingPrompt ? 'Sauvegarde…' : 'Sauvegarder'}
              </button>
              <button
                onClick={() => setShowPromptForm(false)}
                className="text-xs px-3 py-2 text-gray-500 hover:bg-gray-100 rounded-lg"
              >
                Annuler
              </button>
            </div>
          </div>
        )}

        {/* Liste des prompts */}
        {prompts.length === 0 ? (
          <div className="bg-white border border-dashed border-gray-200 rounded-lg p-6 text-center">
            <MessageSquare size={20} className="text-gray-300 mx-auto mb-2" />
            <p className="text-sm text-gray-400">Aucun prompt enregistré</p>
            <p className="text-xs text-gray-300 mt-1">Créez des prompts réutilisables pour vos rapports</p>
          </div>
        ) : (
          <div className="space-y-2">
            {prompts.map(p => (
              <div
                key={p.id}
                className="bg-white border border-gray-200 rounded-lg px-4 py-3 flex items-start gap-3"
              >
                <MessageSquare size={15} className="text-gray-400 shrink-0 mt-0.5" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-medium text-gray-800">{p.nom}</span>
                    {p.categorie && (
                      <span className="text-xs px-1.5 py-0.5 bg-blue-50 text-blue-600 rounded-full">
                        {CATEGORIES_PROMPT[p.categorie] ?? p.categorie}
                      </span>
                    )}
                    {p.modele_prefere && (
                      <span className="text-xs text-gray-400 font-mono">{p.modele_prefere}</span>
                    )}
                  </div>
                  {p.description && (
                    <p className="text-xs text-gray-400 mt-0.5">{p.description}</p>
                  )}
                  <p className="text-xs text-gray-500 mt-1 font-mono truncate">{p.prompt_text}</p>
                  {historiquePrompt === p.id && (
                    <HistoriquePromptPreset presetId={p.id}
                      onRestaure={r => setPrompts(prev => prev.map(x => (x.id === r.id ? { ...x, ...r } : x)))} />
                  )}
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    onClick={() => setHistoriquePrompt(h => (h === p.id ? null : p.id))}
                    className={clsx('p-1.5 rounded-lg transition-colors',
                      historiquePrompt === p.id ? 'text-violet-600 bg-violet-50' : 'text-gray-400 hover:text-violet-600 hover:bg-violet-50')}
                    title="Historique"
                    aria-label={`Historique du prompt ${p.nom}`}
                  >
                    <History size={13} />
                  </button>
                  <button
                    onClick={() => ouvrirEditionPrompt(p)}
                    className="p-1.5 text-gray-400 hover:text-blue-500 hover:bg-blue-50 rounded-lg transition-colors"
                    title="Modifier"
                  >
                    <Edit2 size={13} />
                  </button>
                  <button
                    onClick={() => supprimerPrompt(p.id)}
                    className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors"
                    title="Supprimer"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* ── Templates ─────────────────────────────────────── */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-semibold text-gray-800">Templates</h2>
          <label className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
            uploadingTemplate
              ? 'bg-gray-100 text-gray-400'
              : 'bg-blue-600 text-white hover:bg-blue-700'
          }`}>
            {uploadingTemplate ? <LoadingSpinner size={13} /> : <Upload size={13} />}
            {uploadingTemplate ? 'Upload…' : 'Ajouter un template'}
            <input
              type="file"
              className="hidden"
              accept=".docx,.pdf"
              disabled={uploadingTemplate}
              onChange={e => { if (e.target.files?.[0]) uploaderTemplate(e.target.files[0]); e.target.value = '' }}
            />
          </label>
        </div>
        <p className="text-xs text-gray-400 mb-3">
          Templates DOCX ou PDF avec champs <code className="bg-gray-100 px-1 rounded">{'{{ champ }}'}</code> — remplis automatiquement par l'IA.
        </p>

        {templates.length === 0 ? (
          <div className="bg-white border border-dashed border-gray-200 rounded-lg p-6 text-center">
            <FileText size={20} className="text-gray-300 mx-auto mb-2" />
            <p className="text-sm text-gray-400">Aucun template enregistré</p>
            <p className="text-xs text-gray-300 mt-1">Uploadez un fichier DOCX ou PDF pour commencer</p>
          </div>
        ) : (
          <div className="space-y-2">
            {templates.map(t => (
              <div
                key={t.id}
                className="bg-white border border-gray-200 rounded-lg px-4 py-3 flex items-start gap-3"
              >
                <FileText size={15} className="text-gray-400 shrink-0 mt-0.5" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-gray-800">{t.nom}</span>
                    <span className="text-xs px-1.5 py-0.5 bg-gray-100 text-gray-500 rounded-full uppercase">
                      {t.type}
                    </span>
                    {t.champs && t.champs.length > 0 && (
                      <span className="text-xs text-gray-400">{t.champs.length} champ{t.champs.length > 1 ? 's' : ''}</span>
                    )}
                  </div>
                  {t.description && (
                    <p className="text-xs text-gray-400 mt-0.5">{t.description}</p>
                  )}
                  {t.champs && t.champs.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-1.5">
                      {t.champs.map(c => (
                        <code key={c.nom} className="text-xs px-1.5 py-0.5 bg-blue-50 text-blue-600 rounded">
                          {`{{${c.nom}}}`}
                        </code>
                      ))}
                    </div>
                  )}
                  {apercuTemplate === t.id && (
                    <div className="mt-2"><TemplateApercuPanel templateId={t.id} /></div>
                  )}
                </div>
                {t.type === 'xlsx' && (
                  <button
                    onClick={() => setApercuTemplate(apercuTemplate === t.id ? null : t.id)}
                    className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors shrink-0"
                    title="Aperçu : ce que Matothèque reconnaît dans ce classeur"
                  >
                    <Eye size={13} />
                  </button>
                )}
                <a
                  href={templatesApi.fichierUrl(t.id)}
                  download
                  className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors shrink-0"
                  title="Télécharger le modèle (à ouvrir dans Excel / Word)"
                >
                  <Download size={13} />
                </a>
                <button
                  onClick={() => supprimerTemplate(t.id)}
                  className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors shrink-0"
                  title="Supprimer"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

       </div>
      </CollapsibleSection>

      {/* ── Prompts système (plan prompts A4-A5) : administrateur seul côté serveur ── */}
      <CollapsibleSection {...secProps('set-prompts-systeme')} id="set-prompts-systeme" icon={<SquareTerminal size={16} className="text-amber-600" />} title="Prompts système">
        <PromptsSysteme />
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-stats')} id="set-stats" icon={<Database size={16} className="text-blue-600" />} title="Statistiques">
       <div className="pt-1">

      {/* ── Statistiques ─────────────────────────────────── */}
      <section>
        {stats === null ? (
          <LoadingSpinner label="Chargement des statistiques…" />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="bg-white border border-gray-200 rounded-lg p-4 flex items-center gap-3">
              <Database size={20} className="text-blue-500 shrink-0" />
              <div>
                <p className="text-2xl font-bold text-gray-800">{stats.total_documents.toLocaleString('fr-FR')}</p>
                <p className="text-xs text-gray-500">Documents indexés</p>
              </div>
            </div>

            <div className="bg-white border border-gray-200 rounded-lg p-4 flex items-center gap-3">
              <HardDrive size={20} className="text-purple-500 shrink-0" />
              <div>
                <p className="text-2xl font-bold text-gray-800">{formatBytes(stats.taille_totale_octets)}</p>
                <p className="text-xs text-gray-500">Volume indexé</p>
              </div>
            </div>

            <div className="bg-white border border-gray-200 rounded-lg p-4 flex items-center gap-3">
              <FileText size={20} className="text-green-500 shrink-0" />
              <div>
                <p className="text-2xl font-bold text-gray-800">
                  {(stats.par_statut['enriched'] ?? 0).toLocaleString('fr-FR')}
                </p>
                <p className="text-xs text-gray-500">Enrichis par IA</p>
              </div>
            </div>

            {Object.entries(stats.par_statut).length > 0 && (
              <div className="sm:col-span-3 bg-white border border-gray-200 rounded-lg p-4">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Répartition par statut</p>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(stats.par_statut).map(([statut, nb]) => {
                    const s = STATUT_LABELS[statut] ?? { label: statut, color: 'text-gray-600 bg-gray-50' }
                    return (
                      <span key={statut} className={`text-xs px-2.5 py-1.5 rounded-lg font-medium ${s.color}`}>
                        {s.label} : {nb}
                      </span>
                    )
                  })}
                </div>
              </div>
            )}

            {stats.categories.length > 0 && (
              <div className="sm:col-span-3 bg-white border border-gray-200 rounded-lg p-4">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Catégories principales</p>
                <div className="space-y-1.5">
                  {stats.categories.slice(0, 6).map(c => {
                    const pct = stats.total_documents > 0
                      ? Math.round((c.nb_documents / stats.total_documents) * 100)
                      : 0
                    return (
                      <div key={c.categorie} className="flex items-center gap-2">
                        <span className="text-xs text-gray-600 w-32 shrink-0 truncate">{c.categorie}</span>
                        <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                          <div className="h-full bg-blue-400 rounded-full" style={{ width: `${pct}%` }} />
                        </div>
                        <span className="text-xs text-gray-400 w-8 text-right shrink-0">{c.nb_documents}</span>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-notifications')} id="set-notifications" icon={<Bell size={16} className="text-rose-500" />} title="Notifications">
        <div className="pt-1"><NotificationsSettings /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-maison')} id="set-maison" icon={<Cast size={16} className="text-sky-600" />} title="Maison — diffusion">
       <div className="pt-1">

      {/* ── Home Assistant ─────────────────────────────────
          Matothèque catalogue, elle ne rejoue pas : il n'y a pas de lecteur intégré. Mais
          depuis la fiche d'un podcast, on peut envoyer un épisode sur une enceinte. */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-gray-800 mb-1">Home Assistant</h2>
        <p className="text-xs text-gray-400">
          Permet d'envoyer un épisode de podcast sur une enceinte de la maison, depuis la fiche
          de la ressource. Home Assistant est sur le réseau local, comme Ollama — rien ne sort
          d'ici. L'enceinte, elle, ira chercher l'audio chez l'éditeur du podcast.
        </p>

        <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
          <label className="block">
            <span className="text-sm font-medium text-gray-700">URL de Home Assistant</span>
            <input value={config.ha_url ?? ''} placeholder="http://homeassistant.local:8123"
              onChange={e => setConfig(c => ({ ...c, ha_url: e.target.value }))}
              className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
          </label>

          <label className="block">
            <span className="text-sm font-medium text-gray-700">Jeton de longue durée</span>
            <input type="password" value={config.ha_token ?? ''}
              placeholder={placeholderSecret(secretsDefinis.ha_token, 'Profil › Sécurité › Créer un jeton')}
              onChange={e => setConfig(c => ({ ...c, ha_token: e.target.value }))}
              className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
            {/* Un secret ne revient jamais du backend : sans cette ligne, le champ vide se lit
                « rien n'est enregistré » et on ressaisit un jeton qui était déjà en base. */}
            <SecretEnregistre defini={secretsDefinis.ha_token} className="mt-1" />
          </label>

          {/* Dire la portée réelle plutôt que la laisser deviner : c'est une limite de HA,
              pas un choix de notre part, et l'utilisateur doit la connaître avant de coller. */}
          <p className="flex items-start gap-2 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-2">
            <ShieldAlert size={13} className="mt-0.5 shrink-0" />
            <span>
              Un jeton de longue durée Home Assistant donne accès à <strong>toute son API</strong>,
              pas seulement aux enceintes — c'est une limite de Home Assistant, pas de Matothèque.
              Il est stocké <strong>chiffré</strong> en base, jamais en clair. Si cette portée te
              gêne, crée un utilisateur HA dédié aux droits réduits.
            </span>
          </p>

          <div className="flex items-center gap-2 flex-wrap">
            <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
              className="flex items-center gap-1.5 px-3 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors">
              {savingConfig ? <LoadingSpinner size={14} /> : <Save size={14} />} Enregistrer
            </button>
            {/* Le test part du BACKEND, pas du navigateur : c'est le serveur qui appellera Home
                Assistant au moment de diffuser. « Ça marche depuis mon poste » ne prouve rien. */}
            <button type="button" onClick={() => testerService('ha')} disabled={testing === 'ha'}
              title="Teste depuis le serveur, avec les valeurs saisies ci-dessus"
              className="flex items-center gap-1.5 px-3 py-2 text-sm border border-gray-200 text-gray-600 rounded-lg hover:bg-gray-50 disabled:opacity-40">
              {testing === 'ha' ? <Loader2 size={14} className="animate-spin" /> : <Wifi size={14} />} Tester
            </button>
            {badgeTest('ha')}
          </div>
        </div>
      </section>

      {/* ── Plex ───────────────────────────────────────────
          Le Rangement lui demande le titre des épisodes (lecture seule, réseau local). */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-gray-800 mb-1">Plex</h2>
        <p className="text-xs text-gray-400">
          Le Rangement demande à Plex le titre de chaque épisode pour proposer des noms
          « Série - S01E01 - Titre ». Plex est sur le réseau local : rien ne sort d'ici, et
          Matothèque ne fait que lire.
        </p>
        <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
          <label className="block">
            <span className="text-sm font-medium text-gray-700">URL de Plex</span>
            <input value={config.plex_url ?? ''} placeholder="http://192.168.x.x:32400"
              onChange={e => setConfig(c => ({ ...c, plex_url: e.target.value }))}
              className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
          </label>
          <label className="block">
            <span className="text-sm font-medium text-gray-700">Jeton Plex (X-Plex-Token)</span>
            <input type="password" value={config.plex_token ?? ''}
              placeholder={placeholderSecret(secretsDefinis.plex_token, 'Plex Web › un média › Obtenir des infos › Afficher le XML : X-Plex-Token dans l\'adresse')}
              onChange={e => setConfig(c => ({ ...c, plex_token: e.target.value }))}
              className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
            <SecretEnregistre defini={secretsDefinis.plex_token} className="mt-1" />
          </label>
          <div className="flex items-center gap-2 flex-wrap">
            <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
              className="flex items-center gap-1.5 px-3 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors">
              {savingConfig ? <LoadingSpinner size={14} /> : <Save size={14} />} Enregistrer
            </button>
            <button type="button" onClick={() => testerService('plex')} disabled={testing === 'plex'}
              title="Teste depuis le serveur, avec les valeurs saisies ci-dessus"
              className="flex items-center gap-1.5 px-3 py-2 text-sm border border-gray-200 text-gray-600 rounded-lg hover:bg-gray-50 disabled:opacity-40">
              {testing === 'plex' ? <Loader2 size={14} className="animate-spin" /> : <Wifi size={14} />} Tester
            </button>
            {badgeTest('plex')}
          </div>
        </div>
      </section>

       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-nommage')} id="set-nommage" icon={<FileSignature size={16} className="text-blue-600" />} title="Rangement — règles de nommage">
        <div className="pt-1"><ReglesNommage /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-antivirus')} id="set-antivirus" icon={<ShieldCheck size={16} className="text-emerald-600" />} title="Antivirus">
       <div className="pt-1">

      {/* ── Antivirus ──────────────────────────────────────
          Un tableau de bord antivirus qui n'affiche que « service : OK » ne dit rien d'utile.
          Ce qui compte n'est pas que clamd réponde, c'est COMBIEN de documents sont passés
          sans être regardés — et lesquels. */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-gray-800 mb-1">ClamAV — ce qui a été examiné</h2>

        {!antivirus ? (
          antivirusErreur
            ? <p className="text-sm text-red-600">État de l'antivirus indisponible (serveur injoignable ?) — rechargez la page.</p>
            : <p className="text-sm text-gray-400">Chargement…</p>
        ) : (
          <>
            {/* État du service */}
            <div className="bg-white border border-gray-200 rounded-lg p-4 flex flex-wrap items-center gap-3">
              <span className={clsx('inline-block w-2.5 h-2.5 rounded-full',
                !antivirus.service.actif ? 'bg-gray-300'
                  : antivirus.service.joignable ? 'bg-emerald-500' : 'bg-red-500')} />
              <span className="text-sm text-gray-700">
                {!antivirus.service.actif ? 'Antivirus désactivé dans la configuration'
                  : antivirus.service.joignable ? 'Service joignable' : 'Service INJOIGNABLE'}
              </span>
              {antivirus.service.adresse && (
                <code className="text-xs text-gray-400">{antivirus.service.adresse}</code>
              )}
              <span className="ml-auto text-xs text-gray-500">
                {antivirus.total_documents.toLocaleString('fr-FR')} documents indexés
              </span>
            </div>

            {/* Ce qui n'a PAS été examiné — l'information qui manquait */}
            {antivirus.a_examiner > 0 && (
              <p className="flex items-start gap-2 text-sm px-3 py-2.5 rounded-lg bg-amber-50 text-amber-900 border border-amber-200">
                <ShieldAlert size={15} className="mt-0.5 shrink-0" />
                <span>
                  <strong>{antivirus.a_examiner.toLocaleString('fr-FR')} documents</strong> sur
                  lesquels l'antivirus n'affirme rien. Ils sont indexés et consultables — ce n'est
                  pas une alerte, c'est une <strong>absence d'examen</strong>. Un fichier trop
                  gros pour la limite de ClamAV, ou indexé pendant que le service était muet, ne
                  doit pas être compté comme sain.
                </span>
              </p>
            )}

            {/* Ce que ClamAV ne PEUT PAS scanner — calculé sur la taille, sans rien relire. */}
            <p className="text-sm text-gray-600 px-3 py-2.5 rounded-lg bg-gray-50 border border-gray-200">
              Limite de ClamAV : <strong>{antivirus.limite.mo} Mo</strong> par fichier. Au-delà,
              il <strong>refuse</strong> de scanner —{' '}
              {antivirus.limite.documents_au_dessus === 0 ? (
                <>et aucun de tes documents ne dépasse cette taille.</>
              ) : (
                <><strong>{antivirus.limite.documents_au_dessus.toLocaleString('fr-FR')} documents</strong>{' '}
                dépassent ce seuil et ne peuvent donc pas être examinés en l'état, quelle que soit
                leur ligne ci-dessous.</>
              )}
            </p>

            {/* Répartition */}
            <div className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
              {([
                ['sain', 'Examiné, rien trouvé', 'bg-emerald-500'],
                ['infecte', 'Menace détectée — non indexé', 'bg-red-500'],
                ['non_scanne', 'NON examiné (trop gros, ou service muet)', 'bg-amber-500'],
                ['desactive', 'Antivirus éteint au moment de l’indexation', 'bg-gray-400'],
                ['inconnu', 'Indexé avant que l’état ne soit enregistré (< v1.79.0)', 'bg-gray-300'],
              ] as const).map(([cle, libelle, couleur]) => {
                const v = antivirus.repartition[cle]
                if (!v) return null
                const pct = antivirus.total_documents
                  ? Math.round((v.documents / antivirus.total_documents) * 100) : 0
                const fichiers = antivirus.apercus[cle] ?? []
                return (
                  <div key={cle}>
                    <div className="flex items-center gap-3 px-4 py-2.5">
                      <span className={clsx('inline-block w-2 h-2 rounded-full shrink-0', couleur)} />
                      <span className="text-sm text-gray-700 flex-1 min-w-0">{libelle}</span>
                      <span className="text-sm text-gray-800 tabular-nums">
                        {v.documents.toLocaleString('fr-FR')}
                      </span>
                      <span className="text-xs text-gray-400 w-10 text-right tabular-nums">{pct} %</span>
                    </div>
                    {/* Les fichiers concernés, nommés. Un compteur seul ne permet pas d'agir :
                        « 3 infectés » ne dit pas lesquels, ni où ils sont. */}
                    {fichiers.length > 0 && (
                      <ul className="px-4 pb-2.5 space-y-1">
                        {fichiers.map(f => (
                          <li key={f.id} className="flex items-baseline gap-2 text-xs">
                            <span className="text-gray-700 truncate max-w-md" title={f.chemin}>{f.nom}</span>
                            <span className="text-gray-400 tabular-nums shrink-0">
                              {(f.taille_octets / 1048576).toFixed(1)} Mo
                            </span>
                            {f.detail && cle === 'infecte' && (
                              <span className="text-red-600 truncate" title={f.detail}>{f.detail}</span>
                            )}
                          </li>
                        ))}
                        {v.documents > fichiers.length && (
                          <li className="text-xs text-gray-400">
                            … et {(v.documents - fichiers.length).toLocaleString('fr-FR')} autres
                          </li>
                        )}
                      </ul>
                    )}
                  </div>
                )
              })}
            </div>

            <p className="text-xs text-gray-500 px-3 py-2 rounded-lg bg-gray-50 border border-gray-200">
              <strong>Aucun fichier n'est mis en quarantaine ni déplacé.</strong> Un document
              infecté est simplement <strong>refusé à l'indexation</strong> et marqué en erreur —
              le fichier, lui, reste où il est sur le partage. Et « antivirus éteint » décrit la
              configuration au moment de l'indexation, ce n'est pas un isolement. La seule
              quarantaine de Matothèque est celle des <strong>doublons</strong>, sans rapport.
            </p>
            <p className="text-xs text-gray-400">
              Il n'y a pas encore d'action « re-scanner » : elle demande de récupérer chaque
              fichier (y compris sur le NAS) et de le repasser dans le pipeline. La donnée est
              là, l'action viendra.
            </p>
          </>
        )}
      </section>

       </div>
      </CollapsibleSection>

      {/* ── Vos coordonnées ────────────────────────────────────────────────────────
          Au niveau de l'APPLICATION, pas d'un module : une adresse sert à calculer une
          distance, à pré-remplir un contrat, à poser un point sur une carte. La ranger
          sous « Nounou » obligerait à la ressaisir au premier autre besoin.
          Ces données ne sortent jamais de Matothèque : elles vivent dans la base locale. */}
      <CollapsibleSection {...secProps('set-mails')} id="set-mails" icon={<Inbox size={16} className="text-teal-600" />} title="Boîtes mail">
        <div className="pt-1"><BoitesMail /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-mailjet')} id="set-mailjet" icon={<Send size={16} className="text-teal-600" />} title="Mailing (Mailjet)">
        <div className="pt-1"><MailjetMailing /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-dav')} id="set-dav" icon={<CalendarDays size={16} className="text-emerald-600" />} title="Agendas et contacts">
        <div className="pt-1"><AgendasEtContacts /></div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-profil')} id="set-profil" icon={<UserRound size={16} className="text-violet-600" />} title="Vos coordonnées">
        <div className="pt-1 flex flex-col gap-2">
          <p className="text-xs text-gray-500 leading-relaxed">
            Vos coordonnées, saisies <strong>une fois</strong> pour ne plus les retaper :
            elles servent à <strong>renseigner des documents</strong> — en-tête d'un contrat de
            travail, courrier, formulaire administratif. Elles restent dans la base locale et
            ne sont <strong>envoyées nulle part</strong> : Matothèque ne les transmet à aucun
            service, y compris de cartographie.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {([
              ['profil_nom', 'Nom et prénom', 'text', 'tel qu’il figurera sur un contrat'],
              ['profil_adresse', 'Adresse', 'text', 'Numéro et rue'],
              ['profil_code_postal', 'Code postal', 'text', ''],
              ['profil_ville', 'Ville', 'text', ''],
              ['profil_telephone', 'Téléphone', 'tel', ''],
              ['profil_email', 'Email', 'email', ''],
            ] as const).map(([cle, label, type, aide]) => (
              <label key={cle} className="flex flex-col gap-0.5">
                <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">{label}</span>
                <input type={type} placeholder={aide}
                  value={(config as Record<string, string>)[cle] ?? ''}
                  onChange={e => setConfig(c => ({ ...c, [cle]: e.target.value }))}
                  className="text-sm border border-gray-300 rounded-md px-2 py-1.5" />
              </label>
            ))}
          </div>
          {/* ── Barème emploi à domicile ─────────────────────────────────────────
              RIEN n'est livré en dur : ces montants changent chaque année, et un chiffre
              périmé aurait l'air juste. Sans eux les calculs du contrat fonctionnent —
              seuls les CONTRÔLES de plancher légal sont désactivés, et l'écran le dit. */}
          <div className="border-t border-gray-100 pt-3 mt-1 flex flex-col gap-2">
            <h3 className="text-sm font-semibold text-gray-800">Barème emploi à domicile</h3>
            <p className="text-xs text-gray-500 leading-relaxed">
              Utilisé pour <strong>vérifier</strong> qu'un contrat respecte les minimums légaux
              (salaire horaire, indemnité d'entretien). Matothèque ne livre aucun de ces
              montants : ils changent chaque année, et un chiffre périmé aurait l'air juste.
              Relevez-les sur la source officielle et datez votre saisie — sans eux, les
              calculs fonctionnent, mais <strong>aucun contrôle n'est fait</strong>, et le
              contrat vous le dira.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {([
                ['bareme_smic_horaire', 'SMIC horaire brut (€)', 'text'],
                ['bareme_minimum_garanti', 'Minimum garanti (€)', 'text'],
                ['bareme_verifie_le', 'Vérifié le', 'date'],
              ] as const).map(([cle, label, type]) => (
                <label key={cle} className="flex flex-col gap-0.5">
                  <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">{label}</span>
                  <input type={type}
                    value={(config as Record<string, string>)[cle] ?? ''}
                    onChange={e => setConfig(c => ({ ...c, [cle]: e.target.value }))}
                    className="text-sm border border-gray-300 rounded-md px-2 py-1.5" />
                </label>
              ))}
            </div>
            <a href="https://www.service-public.fr/" target="_blank" rel="noopener noreferrer"
              className="self-start text-xs text-blue-600 hover:underline">
              service-public.fr — relever les montants en vigueur
            </a>
          </div>

          <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
            className="self-start flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
            <Save size={14} /> Enregistrer
          </button>
        </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-dossiers')} id="set-dossiers" icon={<CalendarDays size={16} className="text-emerald-600" />} title="Dossiers — Parents">
       <div className="pt-1">

      {/* ── Dossiers thématiques › Parents ─────────────────── */}
      <section>
        <h2 className="text-base font-semibold text-gray-800 mb-1">Date du terme</h2>
        <p className="text-xs text-gray-400 mb-3">
          Ancre du rétroplanning du dossier{' '}
          {slugParents
            ? <Link to={`/dossiers/${slugParents}`} className="text-blue-600 hover:underline">« Devenir parent »</Link>
            : <span title="Le dossier « Devenir parent » n'est pas installé : installe-le depuis Dossiers pour obtenir le lien.">« Devenir parent » (non installé)</span>}. Toutes les fenêtres de mois — avant la naissance comme
          par âge de l'enfant — se calculent depuis cette date.
        </p>

        <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
          <label className="block">
            <span className="text-sm font-medium text-gray-700">Date présumée d'accouchement</span>
            <input
              type="date"
              value={config.parents_date_terme ?? ''}
              onChange={e => setConfig(c => ({ ...c, parents_date_terme: e.target.value }))}
              className="mt-1 block px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white"
            />
          </label>
          <p className="text-xs text-gray-400">
            Laissée vide, le planning reste consultable : les mois s'affichent par leur rang
            (« 5ᵉ mois de grossesse ») sans dates calendaires. Renseignée, elle date chaque
            échéance — un accouchement réel s'en écarte presque toujours de quelques jours.
          </p>
          <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
            className="flex items-center gap-1.5 px-3 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors">
            {savingConfig ? <LoadingSpinner size={14} /> : <Save size={14} />} Enregistrer
          </button>
        </div>
      </section>

       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-recherche')} id="set-recherche" icon={<Search size={16} className="text-blue-600" />} title="Recherche & pertinence">
       <div className="pt-1">

      {/* ── Recherche & pertinence (curseur souple ↔ stricte) ─ */}
      <section>
        <h2 className="text-base font-semibold text-gray-800 mb-1">Exigence de pertinence</h2>
        <p className="text-xs text-gray-400 mb-3">
          Règle le niveau au-dessous duquel un document est considéré hors-sujet et masqué des résultats.
        </p>
        <PertinenceSlider />
      </section>

       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-maintenance')} id="set-maintenance" icon={<AlertTriangle size={16} className="text-amber-600" />} title="Maintenance">
       <div className="pt-1">

      {/* ── Maintenance ──────────────────────────────────── */}
      <section>
        <div className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
          {/* Pause / reprise de l'IA — libère Ollama pour un autre usage (ex. FOULEE). */}
          <div className={clsx('flex items-center justify-between px-4 py-3 gap-4', iaPause && 'bg-amber-50/60')}>
            <div>
              <p className="text-sm font-medium text-gray-700 flex items-center gap-2">
                {iaPause ? <Pause size={15} className="text-amber-600" /> : <Bot size={15} className="text-emerald-600" />}
                Traitement IA (Ollama)
                <span className={clsx('text-[10px] px-1.5 py-0.5 rounded-full',
                  iaPause ? 'bg-amber-100 text-amber-700' : 'bg-emerald-50 text-emerald-600')}>
                  {iaPause ? 'En pause' : 'Actif'}
                </span>
              </p>
              <p className="text-xs text-gray-400 mt-0.5">
                Met en pause les <strong>tâches de fond</strong> de l'IA (enrichissement, analyse, vision…) pour
                <strong> libérer Ollama</strong> pour un autre usage. Les demandes de <strong>« Créer »</strong> (rapport,
                comparatif, présentation…) passent quand même ; la synchro et la réorganisation (sans IA) continuent.
                {iaEnCours > 0 && !iaPause && <> Actuellement <strong>{iaEnCours}</strong> tâche(s) IA en cours.</>}
                <> Le worker applique le changement sous ~10 s.</>
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {iaPause ? (
                <button type="button" onClick={() => basculerIA(false)} disabled={iaBusy}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm border border-emerald-200 text-emerald-700 rounded-lg hover:bg-emerald-50 disabled:opacity-40 transition-colors">
                  {iaBusy ? <LoadingSpinner size={14} /> : <Play size={14} />} Reprendre l'IA
                </button>
              ) : (
                <>
                  <button type="button" onClick={() => basculerIA(true, false)} disabled={iaBusy}
                    title="Ne prend plus de nouvelles tâches IA ; celles en cours se terminent"
                    className="flex items-center gap-1.5 px-3 py-2 text-sm border border-amber-200 text-amber-700 rounded-lg hover:bg-amber-50 disabled:opacity-40 transition-colors">
                    {iaBusy ? <LoadingSpinner size={14} /> : <Pause size={14} />} Mettre en pause
                  </button>
                  <button type="button" onClick={() => basculerIA(true, true)} disabled={iaBusy}
                    title="Pause + annule les tâches IA en cours (libération immédiate d'Ollama)"
                    className="flex items-center gap-1.5 px-3 py-2 text-sm border border-red-200 text-red-600 rounded-lg hover:bg-red-50 disabled:opacity-40 transition-colors">
                    <XCircle size={14} /> Arrêter
                  </button>
                </>
              )}
            </div>
          </div>
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Relancer l'IA sur les documents non analysés</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Ré-analyse (résumé, catégorie, tags) tous les documents <strong>extraits mais non
                enrichis</strong> — une tâche durable par document, suivie dans « Tâches ».
              </p>
              {counts && ligneAvancement(counts.enrich_total, counts.reenrich, counts.jobs_enrich)}
              {enEchecRepete > 0 && (
                <p className="text-xs text-red-600 mt-1">
                  Dont <strong>{enEchecRepete.toLocaleString('fr-FR')}</strong> en échec répété (3 tentatives) :
                  ignorés par le bouton, la raison est dans « Tâches ».{' '}
                  <button type="button" onClick={() => reenrichLot(true)} disabled={reenrichingLot}
                    className="underline hover:text-red-700 disabled:opacity-40">
                    Réessayer quand même
                  </button>
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => reenrichLot()}
              disabled={reenrichingLot || nonAnalyses === 0}
              className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-violet-200 text-violet-600 rounded-lg hover:bg-violet-50 disabled:opacity-40 transition-colors"
            >
              {reenrichingLot ? <LoadingSpinner size={14} /> : <Bot size={14} />}
              {reenrichingLot ? 'Envoi…' : `Relancer l'IA${nonAnalyses ? ` (${nonAnalyses})` : ''}`}
            </button>
          </div>
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Indexer les documents sans vecteurs</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Recalcule l'<strong>indexation sémantique</strong> des documents qui ont du texte mais
                <strong> aucun vecteur</strong> (étape d'embeddings tombée en échec) : invisibles de la recherche
                sémantique tant qu'ils n'en ont pas. Une tâche durable par document.
              </p>
              {counts && (
                <p className="text-xs text-gray-500 mt-1">
                  <strong>{(counts.sans_embeddings ?? 0).toLocaleString('fr-FR')}</strong> document(s) à indexer
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={embedLot}
              disabled={embeddingLot || (counts?.sans_embeddings ?? 0) === 0}
              className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-violet-200 text-violet-600 rounded-lg hover:bg-violet-50 disabled:opacity-40 transition-colors"
            >
              {embeddingLot ? <LoadingSpinner size={14} /> : <Bot size={14} />}
              {embeddingLot ? 'Envoi…' : `Indexer${counts?.sans_embeddings ? ` (${counts.sans_embeddings})` : ''}`}
            </button>
          </div>
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Ré-analyser les documents sans contenu</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Ré-extrait le <strong>contenu</strong> des documents <strong>au texte vide</strong>
                (PDF scannés) <strong>et des médias catalogués</strong> (images/photos) : récupère le fichier
                (fetch NAS si distant, <strong>temporaire</strong>), relance Tika + IA (OCR/description vision)
                — <strong>sans créer de doublon</strong>. Tâche durable.
              </p>
              {counts && ligneAvancement(counts.docs_total, aAnalyser, counts.jobs_analyze)}
            </div>
            <button
              type="button"
              onClick={analyserLot}
              disabled={analysingLot || aAnalyser === 0}
              className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-blue-200 text-blue-600 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors"
            >
              {analysingLot ? <LoadingSpinner size={14} /> : <RefreshCw size={14} />}
              {analysingLot ? 'Envoi…' : `Ré-analyser${aAnalyser ? ` (${aAnalyser})` : ''}`}
            </button>
          </div>
          {/* Description IA vision des IMAGES cataloguées → les rend cherchables par contenu. */}
          <div className="px-4 py-3 border-t border-gray-100 space-y-3">
            <div>
              <p className="text-sm font-medium text-gray-700">Décrire les images (IA vision)</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Génère une <strong>description / OCR</strong> des <strong>photos cataloguées</strong> via
                le modèle <strong>vision</strong> (qwen2.5vl) → texte + embeddings → <strong>cherchables par
                contenu</strong>. Ciblé <strong>images uniquement</strong> (pas les vidéos/audio).
                <strong> Long et gourmand en GPU</strong> — vise de préférence un <strong>dossier précis</strong>
                (48 000 photos = plusieurs jours).
              </p>
              {counts && ligneAvancement(counts.images_total, counts.images, counts.jobs_analyze)}
            </div>

            {/* Étape 1 : choisir un dossier (source → Explorer → dossier). */}
            <div className="rounded-lg border border-violet-100 bg-violet-50/40 p-2.5 space-y-2">
              <div className="flex items-center gap-2 flex-wrap text-xs">
                <span className="text-gray-600 font-medium">🎯 1. Choisis un dossier :</span>
                {imgSources.length > 0 && (
                  <select value={imgSourceId} onChange={e => setImgSourceId(e.target.value)}
                    className="text-xs border border-gray-200 rounded-md px-2 py-1 bg-white">
                    {imgSources.map(s => <option key={s.id} value={s.id}>{s.libelle}{s.hote ? ` (${s.hote})` : ''}</option>)}
                  </select>
                )}
                <button type="button" onClick={() => setImgPicker(v => !v)} disabled={imgSources.length === 0}
                  title={imgSources.length === 0 ? SANS_SOURCE : undefined}
                  className="flex items-center gap-1 px-2 py-1 rounded-md border border-violet-300 text-violet-700 bg-white hover:bg-violet-50 disabled:opacity-50 disabled:hover:bg-white disabled:cursor-not-allowed">
                  <FolderOpen size={13} /> {imgPicker ? 'Fermer' : 'Explorer…'}
                </button>
                {imgPrefixe && (
                  <span className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-white text-violet-700 border border-violet-200 min-w-0">
                    <span className="truncate font-mono max-w-xs" title={imgPrefixe}>{imgPrefixeLabel}</span>
                    <button type="button" onClick={() => { setImgPrefixe(''); setImgPrefixeLabel('') }} title="Retirer" className="hover:text-violet-900 shrink-0">✕</button>
                  </span>
                )}
              </div>
              {imgPicker && imgSources.length > 0 && (
                <SmbFolderPicker
                  source={imgSources.find(s => s.id === imgSourceId) ?? imgSources[0]}
                  onPick={(p, label) => { setImgPrefixe(p); setImgPrefixeLabel(label); setImgPicker(false) }}
                  onClose={() => setImgPicker(false)}
                />
              )}

              {/* Étape 2 : lancer sur CE dossier (activé seulement si un dossier est choisi). */}
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-xs text-gray-600 font-medium">2. Lance :</span>
                <button
                  type="button"
                  onClick={() => decrireImages('dossier')}
                  disabled={analysingImages || !imgPrefixe || (imgDossierNb ?? 0) === 0}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg bg-violet-600 text-white hover:bg-violet-700 disabled:opacity-40 disabled:bg-gray-300 transition-colors"
                  title={imgPrefixe ? `Décrire les ${imgDossierNb ?? 0} image(s) de ce dossier (+ sous-dossiers)` : 'Choisis d\'abord un dossier ci-dessus'}
                >
                  {analysingImages ? <LoadingSpinner size={14} /> : <RefreshCw size={14} />}
                  {imgPrefixe
                    ? `▶ Décrire CE dossier${imgDossierNb != null ? ` (${imgDossierNb})` : ''}`
                    : '▶ Décrire ce dossier (choisis un dossier)'}
                </button>
              </div>
            </div>

            {/* Option « tout le NAS » — reléguée, déconseillée (des jours de GPU). */}
            <div className="text-xs text-gray-400">
              Ou décrire <strong>toutes</strong> les images du NAS (déconseillé — plusieurs jours) :
              <button
                type="button"
                onClick={() => decrireImages('tout')}
                disabled={analysingImages || (counts?.images ?? 0) === 0}
                className="ml-2 underline text-gray-500 hover:text-gray-700 disabled:opacity-40"
              >
                Décrire tout le NAS{counts?.images ? ` (${counts.images})` : ''}
              </button>
            </div>
          </div>
          <div className="px-4 py-3">
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-sm font-medium text-gray-700">Purger les doublons</p>
                <p className="text-xs text-gray-400 mt-0.5">
                  Supprime les documents indexés plusieurs fois (même contenu ou même chemin).
                  Conserve la version la mieux enrichie. <strong>« Tester »</strong> simule sans rien supprimer.
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={testerDoublons}
                  disabled={testingDoublons || purgingDoublons}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 disabled:opacity-40 transition-colors"
                >
                  {testingDoublons ? <LoadingSpinner size={14} /> : <Search size={14} />}
                  {testingDoublons ? 'Test…' : 'Tester la présence'}
                </button>
                <button
                  type="button"
                  onClick={purgerDoublons}
                  disabled={purgingDoublons || testingDoublons}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm border border-red-200 text-red-600 rounded-lg hover:bg-red-50 disabled:opacity-40 transition-colors"
                >
                  {purgingDoublons ? <LoadingSpinner size={14} /> : <Trash2 size={14} />}
                  {purgingDoublons ? 'Purge…' : 'Purger'}
                </button>
              </div>
            </div>

            {/* Récap du dry-run (« Tester la présence ») */}
            {dryRunDoublons && (
              <div className="mt-3 rounded-lg border border-gray-200 bg-gray-50/60 p-3">
                <div className="flex items-center justify-between mb-1">
                  <p className="text-sm font-medium text-gray-700">
                    {(dryRunDoublons.nb_a_supprimer ?? 0) > 0
                      ? `${dryRunDoublons.nb_a_supprimer} doublon(s) dans ${dryRunDoublons.nb_groupes} groupe(s)`
                      : 'Aucun doublon détecté ✓'}
                    {(dryRunDoublons.octets_recuperables ?? 0) > 0 &&
                      ` · ${((dryRunDoublons.octets_recuperables ?? 0) / 1024 / 1024).toFixed(1)} Mo récupérables`}
                  </p>
                  <button type="button" onClick={() => setDryRunDoublons(null)} className="text-gray-400 hover:text-gray-600"><X size={14} /></button>
                </div>
                {(dryRunDoublons.apercu?.length ?? 0) > 0 && (
                  <ul className="text-xs text-gray-500 space-y-1 max-h-48 overflow-auto mt-1">
                    {dryRunDoublons.apercu!.map((g, i) => (
                      <li key={i} className="flex items-start gap-1.5">
                        <span className="text-[10px] px-1 py-0.5 rounded bg-gray-200 text-gray-600 shrink-0 mt-0.5">{g.type}</span>
                        <span className="min-w-0">
                          <span className="text-green-700">garde</span> <strong>{g.garder.nom}</strong>
                          {' · '}<span className="text-red-500">retire</span> {g.supprimer.map(s => s.nom).join(', ')}
                        </span>
                      </li>
                    ))}
                    {(dryRunDoublons.nb_groupes ?? 0) > (dryRunDoublons.apercu?.length ?? 0) && (
                      <li className="text-gray-400">+{(dryRunDoublons.nb_groupes ?? 0) - (dryRunDoublons.apercu?.length ?? 0)} autre(s) groupe(s)…</li>
                    )}
                  </ul>
                )}
              </div>
            )}
          </div>

          {/* Normalisation tags/catégories */}
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Normaliser les tags & catégories</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Fusionne les variantes d'<strong>accent et de casse</strong> (« présentation »/« presentation »)
                et force les <strong>sigles connus en MAJUSCULES</strong> (iban → IBAN). Réversible
                (sauvegarde côté serveur).{' '}
                <button type="button" onClick={() => setShowAcronymes(v => !v)} className="text-blue-600 hover:underline">
                  {showAcronymes ? 'Masquer' : 'Gérer'} le dictionnaire d'acronymes
                </button>
              </p>
            </div>
            <button
              type="button"
              onClick={normaliser}
              disabled={normalisant}
              className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-blue-200 text-blue-600 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors"
            >
              {normalisant ? <LoadingSpinner size={14} /> : <RefreshCw size={14} />}
              {normalisant ? 'Normalisation…' : 'Normaliser'}
            </button>
          </div>
          {showAcronymes && (
            <div className="px-4 py-3 bg-gray-50/50">
              <AcronymesEditor value={acronymes} onChange={setAcronymes} />
            </div>
          )}

          {/* Liste fermée des catégories (prompts A3) : simulation, regroupement annulable */}
          <CategoriesListeFermee />

          {/* Sauvegarde de la base */}
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Sauvegarder la base de données</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Dump PostgreSQL (documents, métadonnées IA, embeddings, plans, journaux) dans
                <strong> storage/backups/</strong>. Restauration via <code className="text-[11px]">pg_restore</code> (documentée).
                {backups.length > 0 && <> Dernière : <strong>{new Date(backups[0].date).toLocaleString('fr-FR')}</strong> ({(backups[0].taille_octets / 1024 / 1024).toFixed(0)} Mo) · {backups.length} sauvegarde(s).</>}
              </p>
            </div>
            <button
              type="button"
              onClick={sauvegarder}
              disabled={backuping}
              className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-green-200 text-green-700 rounded-lg hover:bg-green-50 disabled:opacity-40 transition-colors"
            >
              {backuping ? <LoadingSpinner size={14} /> : <Save size={14} />}
              {backuping ? 'Sauvegarde…' : 'Sauvegarder'}
            </button>
          </div>

          {/* Sauvegarde AUTOMATIQUE (worker) */}
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <p className="text-sm font-medium text-gray-700">Sauvegarde automatique</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Le worker sauvegarde la base à intervalle régulier et ne garde que les N plus récentes.
                <strong> Écris de préférence sur un disque externe</strong> (variable <code className="text-[11px]">BACKUP_DIR</code>
                = montage NAS/NFS) pour survivre à une perte du conteneur.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <select value={backupAuto}
                onChange={e => { const v = e.target.value; setBackupAuto(v); systemApi.updateConfig({ backup_auto_heures: v }).then(() => toast.success(v === '0' ? 'Sauvegarde auto désactivée' : `Sauvegarde auto : toutes les ${v} h`)).catch(() => toast.error('Échec')) }}
                className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
                <option value="0">Désactivée</option>
                <option value="1">Toutes les 1 h</option>
                <option value="3">Toutes les 3 h</option>
                <option value="6">Toutes les 6 h</option>
                <option value="12">Toutes les 12 h</option>
                <option value="24">Toutes les 24 h</option>
              </select>
              <select value={backupRet} aria-label="Sauvegardes conservées"
                onChange={e => { const v = e.target.value; setBackupRet(v); systemApi.updateConfig({ backup_retention: v }).then(() => toast.success(`Conserve ${v} sauvegardes`)).catch(() => toast.error('Échec')) }}
                className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white" title="Nombre de sauvegardes conservées">
                <option value="4">garder 4</option>
                <option value="8">garder 8</option>
                <option value="16">garder 16</option>
                <option value="24">garder 24</option>
              </select>
            </div>
          </div>

          {/* Concurrence du worker (tâches en parallèle) — réglable à chaud */}
          <div className="flex items-center justify-between px-4 py-3 gap-4 border-t border-gray-100">
            <div>
              <p className="text-sm font-medium text-gray-700">Tâches en parallèle</p>
              <p className="text-xs text-gray-400 mt-0.5">
                <strong>GPU</strong> = tâches qui utilisent l'IA (Analyse, vision, embeddings, transcription) :
                garde un plafond bas, la carte graphique ne gagne rien à en lancer plus (risque de saturation VRAM).
                <strong> I/O</strong> = synchro NAS et réorganisation (réseau/disque) : peuvent tourner
                <em> en plus</em>, à côté du GPU. Effet immédiat (~10 s), sans redémarrage.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <label className="text-xs text-gray-500 flex items-center gap-1">GPU
                <select value={concGpu} aria-label="Tâches GPU en parallèle"
                  onChange={e => { const v = e.target.value; setConcGpu(v); systemApi.updateConfig({ concurrence_gpu: v }).then(() => toast.success(`GPU : ${v} tâche(s) en parallèle`)).catch(() => toast.error('Échec')) }}
                  className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
                  {['1', '2', '3', '4'].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
              </label>
              <label className="text-xs text-gray-500 flex items-center gap-1">I/O
                <select value={concIo} aria-label="Tâches I/O en parallèle"
                  onChange={e => { const v = e.target.value; setConcIo(v); systemApi.updateConfig({ concurrence_io: v }).then(() => toast.success(`I/O : ${v} tâche(s) en parallèle`)).catch(() => toast.error('Échec')) }}
                  className="text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
                  {['1', '2', '3', '4', '5', '6'].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
              </label>
            </div>
          </div>

          {/* Plage horaire des tâches de fond (plan lots IA, étape 4) */}
          <PlageLotsIA debut={plageLots.debut} fin={plageLots.fin}
            onEnregistre={(debut, fin) => setPlageLots({ debut, fin })} />

          {/* Rattrapage de nuit : erreurs, analyse IA et vecteurs manquants (remplace n8n, 18/11/2026) */}
          <RattrapageNuit />

          {/* Documents en erreur : par cause puis par dossier, export CSV, relance (28/11/2026) */}
          <DocumentsEnErreur />

          {/* Prewarm — garder le modèle de rapport chaud (réglable à chaud) */}
          <div className="flex items-center justify-between px-4 py-3 gap-4 border-t border-gray-100">
            <div>
              <p className="text-sm font-medium text-gray-700">Garder le modèle de rapport « chaud »</p>
              <p className="text-xs text-gray-400 mt-0.5">
                Maintient le modèle de <strong>rapport</strong> résident en VRAM pour éviter un rechargement
                à froid au 1ᵉʳ rapport. <strong>Sur un GPU partagé</strong> (assistant vocal, autres projets),
                le <strong>désactiver</strong> rend la VRAM aux autres à la demande — utile si le modèle de
                rapport est petit (recharge en quelques secondes). Effet immédiat, sans redémarrage.
              </p>
            </div>
            <button type="button" role="switch" aria-checked={prewarm}
              onClick={() => { const v = !prewarm; setPrewarm(v); systemApi.updateConfig({ prewarm_enabled: v ? '1' : '0' }).then(() => toast.success(v ? 'Modèle de rapport gardé chaud' : 'Prewarm désactivé — VRAM rendue à la demande')).catch(() => { setPrewarm(!v); toast.error('Échec') }) }}
              className={clsx('relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors',
                prewarm ? 'bg-emerald-500' : 'bg-gray-300')}>
              <span className={clsx('inline-block h-4 w-4 rounded-full bg-white transition-transform', prewarm ? 'translate-x-6' : 'translate-x-1')} />
            </button>
          </div>

          {/* Liste des sauvegardes existantes (tableau nom · taille · localisation) */}
          <div className="px-4 py-3">
            <button type="button" onClick={() => setShowBackups(v => !v)}
              className="flex items-center gap-1.5 text-sm font-medium text-gray-700 hover:text-blue-600">
              {showBackups ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              Sauvegardes existantes <span className="text-xs text-gray-400 font-normal">({backups.length})</span>
            </button>
            {showBackups && (
              backups.length === 0 ? (
                <p className="text-xs text-gray-400 mt-2">Aucune sauvegarde pour l'instant.</p>
              ) : (
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-xs border-collapse">
                    <thead>
                      <tr className="text-left text-gray-500 border-b border-gray-100">
                        <th className="py-1.5 pr-3 font-medium">Nom</th>
                        <th className="py-1.5 pr-3 font-medium text-right">Taille</th>
                        <th className="py-1.5 pr-3 font-medium">Date</th>
                        <th className="py-1.5 pr-3 font-medium">Localisation</th>
                        <th className="py-1.5 font-medium text-right">Télécharger</th>
                      </tr>
                    </thead>
                    <tbody>
                      {backups.map(b => (
                        <tr key={b.fichier} className="border-b border-gray-50 hover:bg-gray-50">
                          <td className="py-1.5 pr-3 font-mono text-gray-700 truncate max-w-[16rem]" title={b.fichier}>{b.fichier}</td>
                          <td className="py-1.5 pr-3 text-right text-gray-600 whitespace-nowrap">{formatBytes(b.taille_octets)}</td>
                          <td className="py-1.5 pr-3 text-gray-500 whitespace-nowrap">{b.date ? new Date(b.date).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—'}</td>
                          <td className="py-1.5 pr-3 font-mono text-gray-400 truncate max-w-[14rem]" title={b.dossier}>{b.dossier ?? '—'}</td>
                          <td className="py-1.5 text-right">
                            <a href={systemApi.backupDownloadUrl(b.fichier)} download
                              title="Télécharger cette sauvegarde"
                              className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-800">
                              <Download size={13} /> <span className="hidden sm:inline">Télécharger</span>
                            </a>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            )}
          </div>
        </div>
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-services')} id="set-services" icon={<HardDrive size={16} className="text-gray-600" />} title="Services & modèles IA">
       <div className="pt-1">

      {/* ── Services & modèles IA (configurable) ───────────── */}
      <section>
        <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-4">

          {/* URLs des services — éditables + test connexion */}
          {([
            { key: 'tika_url' as const, svc: 'tika' as const, label: 'Tika', ok: statuts.tika, sonde: true },
            // `sous` : le nom AIGUILLEUR sous le libellé — la passerelle n'apparaissait nulle part
            // alors que deux réglages la désignent (demande du 27/10/2026).
            { key: 'ollama_url' as const, svc: 'ollama' as const, label: 'IA — inférence', sous: 'AIGUILLEUR', ok: statuts.ollama, sonde: !ollamaInconnu },
            // Adresse d'Ollama EN DIRECT, utilisée par le seul téléchargement de modèles : la
            // passerelle AIGUILLEUR ne relaie pas `/api/pull`. Vide = adresse d'environnement.
            // `sonde: false` : pas de vérification automatique — un point gris jusqu'au test.
            { key: 'ollama_direct_url' as const, svc: 'ollama_direct' as const, label: 'MAJ modèles', ok: statuts.ollama_direct, sonde: false },
            // Passerelle lue par le SEUL voyant d'Ollama (`/status`, ~10 ms). Vide = le voyant
            // sonde Ollama lui-même. Indépendante d'« Ollama » ci-dessus : rebasculer l'inférence
            // en direct ne dégrade pas le voyant.
            { key: 'aiguilleur_url' as const, svc: 'aiguilleur' as const, label: 'Voyant', sous: 'AIGUILLEUR', ok: statuts.aiguilleur, sonde: false },
          ] as { key: 'tika_url' | 'ollama_url' | 'ollama_direct_url' | 'aiguilleur_url'; svc: 'tika' | 'ollama' | 'ollama_direct' | 'aiguilleur'; label: string; sous?: string; ok: boolean | null; sonde: boolean }[]).map(({ key, svc, label, sous, ok, sonde }) => (
            <div key={key} className="flex items-center gap-2 flex-wrap">
              {ok === null
                ? (sonde
                    ? <LoadingSpinner size={16} />
                    : <span className="w-4 h-4 rounded-full bg-gray-300 shrink-0" title="Non vérifié — cliquer sur Tester" />)
                : ok ? <CheckCircle size={16} className="text-green-500 shrink-0" />
                : <XCircle size={16} className="text-red-500 shrink-0" />}
              <label className="text-sm w-24 shrink-0 text-gray-600 leading-tight">
                {label}
                {sous && <span className="block text-[10px] font-semibold tracking-wide text-gray-400">{sous}</span>}
              </label>
              <input
                type="text"
                value={config[key] ?? ''}
                onChange={e => setConfig(c => ({ ...c, [key]: e.target.value }))}
                placeholder={`URL ${sous ? `${label} ${sous}` : label}`}
                className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-blue-400"
              />
              <button
                type="button"
                onClick={() => testerService(svc)}
                disabled={testing === svc}
                className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
              >
                {testing === svc ? 'Test…' : 'Tester'}
              </button>
              {badgeTest(svc)}
            </div>
          ))}

          <p className="text-xs text-gray-500 -mt-1">
            <strong>MAJ modèles</strong> : adresse d'Ollama <strong>en direct</strong>, utilisée
            uniquement pour télécharger ou mettre à jour un modèle. La passerelle ne relaie pas
            cette opération — elle appartient à un updater dédié. Laisser vide pour reprendre
            l'adresse d'origine d'Ollama.
            {' '}<strong>IA — inférence</strong> : où partent les appels IA — normalement la
            passerelle AIGUILLEUR (port <code className="mx-1">21450</code>) ;
            en secours, Ollama en direct sur le PC de l'IA (port <code className="mx-1">11434</code>).
            {/* Pas d'adresse IP écrite ici : la passerelle a changé de machine le 20/11/2026 (.105 → .67)
                et l'aide a continué d'afficher l'ancienne. L'adresse en vigueur est dans le champ. */}
            {' '}<strong>Voyant</strong> : adresse de la passerelle AIGUILLEUR. Renseignée, le voyant
            « Ollama » lit l'état qu'elle mesure — instantané, même quand le PC de l'IA est éteint.
            Vide : le voyant interroge Ollama lui-même.
          </p>

          {/* Liste des modèles GECO (lecture seule) : vide = désactivée, aucun appel sortant. */}
          <div className="flex items-center gap-2 flex-wrap">
            <span className="w-4 h-4 shrink-0" aria-hidden="true" />
            <label htmlFor="modeles-externes-url" className="text-sm w-24 shrink-0 text-gray-600 leading-tight">
              Modèles GECO
              <span className="block text-[10px] font-semibold tracking-wide text-gray-400">AIGUILLEUR</span>
            </label>
            <input
              id="modeles-externes-url"
              type="text"
              value={config.modeles_externes_url ?? ''}
              onChange={e => setConfig(c => ({ ...c, modeles_externes_url: e.target.value }))}
              onBlur={e => { void enregistrerUrlGeco(e.target.value) }}
              onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }}
              title="Enregistrée automatiquement en quittant le champ (ou avec Entrée)"
              placeholder="Liste des modèles GECO (adresse AIGUILLEUR) — vide = désactivée"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-blue-400"
            />
            <button
              type="button"
              onClick={testerListeGeco}
              disabled={testing === 'modeles_externes'}
              className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
            >
              {testing === 'modeles_externes' ? 'Test…' : 'Tester'}
            </button>
            {badgeTest('modeles_externes')}
            <span className="text-xs text-gray-500 shrink-0" title="État de la liste, lu au dernier chargement des modèles">
              {externesEtat === 'disponible' ? `disponible (${externes.length} modèle${externes.length > 1 ? 's' : ''})`
                : externesEtat === 'injoignable' ? 'injoignable' : 'non configurée'}
            </span>
          </div>

          {/* Modèle GECO utilisé + bouton IA LOCAL / IA GECO (même bouton, même confirmation que l'en-tête). */}
          <ReglageIaGeco externes={externes} externesEtat={externesEtat} />

          {/* Antivirus (lecture seule — service interne) */}
          <div className="flex items-center gap-2">
            {statuts.clamav === null ? <LoadingSpinner size={16} />
              : statuts.clamav ? <CheckCircle size={16} className="text-green-500 shrink-0" />
              : <XCircle size={16} className="text-gray-300 shrink-0" />}
            <label className="text-sm w-24 shrink-0 text-gray-600">Antivirus</label>
            <span className="flex-1 text-sm text-gray-500">
              ClamAV — scan des fichiers à l'indexation {statuts.clamav ? '(actif)' : '(inactif)'}
            </span>
          </div>

          {/* Modèle par défaut + rafraîchir la liste */}
          <div className="flex items-center gap-2 pt-1 border-t border-gray-100">
            <label className="text-sm w-24 shrink-0 text-gray-600">Modèle</label>
            <select
              value={config.default_model ?? ''}
              onChange={e => setConfig(c => ({ ...c, default_model: e.target.value }))}
              title="Modèle IA par défaut"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white focus:outline-none focus:ring-1 focus:ring-blue-400"
            >
              {config.default_model && !models.some(m => m.name === config.default_model) && (
                <option value={config.default_model}>{config.default_model}</option>
              )}
              {/* Pas d'`externes` : le modèle par défaut ne sort jamais vers GECO. */}
              <OptionsModeles modeles={models}
                libelle={m => `${m.name}${m.classe === 'uncensored' ? ' 😈' : ''} (${(m.size / 1e9).toFixed(1)} GB)`} />
            </select>
            <button
              type="button"
              onClick={() => chargerModeles()}
              disabled={loadingModels}
              title="Rafraîchir les modèles IA installés"
              className="flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
            >
              <RefreshCw size={13} className={loadingModels ? 'animate-spin' : ''} />
              {models.length > 0 ? `${models.length} modèles` : 'Rafraîchir'}
            </button>
          </div>

          {/* Avertissement : le modèle par défaut configuré n'est PLUS installé côté Ollama. */}
          {config.default_model && models.length > 0 && !models.some(m => m.name === config.default_model) && (
            <div className="flex items-start gap-2 mt-1 px-3 py-2 text-xs bg-amber-50 border border-amber-200 rounded-md text-amber-700">
              <AlertTriangle size={14} className="shrink-0 mt-0.5" />
              <span>
                Le modèle par défaut <strong>« {config.default_model} »</strong> n'est plus installé.
                L'IA bascule automatiquement sur un modèle présent, mais choisis-en un installé
                ci-dessus (puis <strong>Enregistrer</strong>) pour éviter tout ralentissement.
              </span>
            </div>
          )}

          {/* 💡 Modèle par usage — reco locale + choix éditable (routage dynamique côté backend) */}
          {models.length > 0 && (() => {
            // Faits d'abord (recommandations du backend), heuristique de nom en secours.
            const h = recommanderModeles(models)
            const r = {
              raisonnement: { name: recos?.rapport ?? h.raisonnement?.name ?? '' },
              rapide: { name: recos?.chat ?? h.rapide?.name ?? '' },
              embeddings: { name: recos?.embeddings ?? h.embeddings?.name ?? '' },
              vision: { name: recos?.vision ?? h.vision?.name ?? '' },
            }
            let map: Record<string, string> = {}
            try { map = JSON.parse(config.usage_models || '{}') } catch { map = {} }
            const setUsage = (k: string, v: string) => {
              const next = { ...map }
              if (v) next[k] = v; else delete next[k]
              setConfig(c => ({ ...c, usage_models: JSON.stringify(next) }))
            }
            const USAGES = [
              { key: 'rapport', label: 'Rapports / raisonnement', reco: r.raisonnement?.name },
              { key: 'chat', label: 'Dialogue avec l\'IA (chat)', reco: r.rapide?.name },
              { key: 'enrichissement', label: 'Enrichissement (indexation)', reco: r.rapide?.name },
              { key: 'embeddings', label: 'Recherche sémantique (embeddings)', reco: r.embeddings?.name },
              { key: 'vision', label: 'Vision / OCR de secours', reco: r.vision?.name },
              { key: 'resume_modele', label: 'Résumé de modèle (catalogue HF)', reco: r.rapide?.name },
            ]
            return (
              <div className="border-t border-gray-100 pt-3 mt-1">
                <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
                  💡 Modèle par usage <span className="normal-case text-gray-400 font-normal">— routage dynamique (« Auto » = défaut)</span>
                </p>
                <div className="space-y-1.5">
                  {USAGES.map(u => (
                    <div key={u.key} className="flex items-center gap-2 text-xs">
                      <span className="text-gray-600 w-40 sm:w-56 shrink-0">{u.label}</span>
                      <select value={map[u.key] ?? ''} onChange={e => setUsage(u.key, e.target.value)}
                        title="Modèle pour cet usage" aria-label={`Modèle pour ${u.label}`}
                        className="flex-1 text-xs border border-gray-200 rounded-md px-2 py-1 bg-white min-w-0">
                        <option value="">Auto (défaut)</option>
                        {/* Pas d'`externes` : le routage par usage ne sort jamais vers GECO. */}
                        <OptionsModeles modeles={models} />
                      </select>
                      {u.reco && <span className="text-gray-400 shrink-0" title="Recommandé (heuristique locale)">💡 {u.reco}</span>}
                    </div>
                  ))}
                </div>
                <p className="text-[10px] text-gray-400 mt-1.5">
                  <strong>Enregistre</strong> pour appliquer. « Auto » = modèle par défaut. Le backend route chaque tâche
                  vers le modèle choisi ici (tâches de fond : toujours locales). Tes demandes interactives en « Auto »
                  (discussion, rapports, comparatifs) suivent le bouton IA LOCAL / IA GECO.
                </p>
              </div>
            )
          })()}

          {/* Liste des modèles installés + mises à jour */}
          <div className="border-t border-gray-100 pt-2">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-gray-500 uppercase tracking-wide">Modèles installés</span>
              <span className="text-[10px] text-gray-400 italic">liste locale · MAJ → section « Demandes Mise à jour internet »</span>
            </div>
            {/* Bandeau de chargement pendant la vérification des versions (appel réseau au registre). */}
            {verifMaj && (
              <div className="flex items-center gap-2 mb-2 px-3 py-2 text-xs bg-blue-50 border border-blue-100 rounded-md text-blue-700">
                <Loader2 size={13} className="animate-spin shrink-0" />
                Vérification des versions auprès du registre Ollama…
              </div>
            )}
            <ul className="divide-y divide-gray-100 max-h-64 overflow-auto">
              {/* Groupes GECO puis MATO, triés ; les modèles GECO : nom + « internet », AUCUNE action. */}
              {grouperModeles<ModeleListe>(models, externes).flatMap(g => [
                <li key={`groupe-${g.groupe}`} className="py-1 text-[10px] font-semibold tracking-wide text-gray-500 uppercase bg-gray-50 px-1">{g.groupe}</li>,
                ...g.modeles.map(ext => {
                const m = models.find(x => x === ext)
                if (!m) {
                  return (
                    <li key={`externe-${ext.name}`} className="flex items-center gap-2 py-1.5 text-sm">
                      <span className="flex-1 truncate">{ext.name}</span>
                      <span className="text-[10px] px-1 py-0.5 rounded bg-violet-50 text-violet-600 shrink-0">internet</span>
                    </li>
                  )
                }
                const pull = pulls[m.name]
                return (
                  <li key={m.name} className="flex items-center gap-2 py-1.5 text-sm">
                    {/* Info « i » : que fait ce modèle ? (résumé + rôle + verdict au survol) */}
                    {m.info && (
                      <span className="shrink-0 text-gray-400 hover:text-blue-500 cursor-help"
                        title={`${m.info.role} — ${m.info.resume}\n\nVerdict : ${m.info.verdict}`}>
                        <Info size={14} />
                      </span>
                    )}
                    <span className="flex-1 truncate">
                      {m.name}
                      {/* Badge depuis la classe PERSISTÉE en base (renvoyée par l'API) — pas de
                          re-devinette côté client. Affinée par « Vérifier les MAJ ». */}
                      {m.classe === 'uncensored' ? (
                        <span title="Hors registre / import perso — potentiellement sans censure"
                          className="ml-1.5 align-middle"> 😈</span>
                      ) : (
                        <span title="Modèle standard / officiel (registre Ollama)"
                          className="ml-1.5 text-[10px] px-1 py-0.5 rounded bg-blue-50 text-blue-600 align-middle">officiel</span>
                      )}
                    </span>
                    <span className="text-xs text-gray-400 shrink-0">{(m.size / 1e9).toFixed(1)} GB</span>
                    {/* État de vérification de version (clair, plus de « ? » ambigu) */}
                    {m.update_statut === 'maj_dispo' && (
                      <span className="flex items-center gap-1 text-xs text-amber-600 shrink-0" title="Mise à jour disponible dans le registre Ollama">
                        <AlertTriangle size={13} /> MAJ
                      </span>
                    )}
                    {m.update_statut === 'a_jour' && <CheckCircle size={14} className="text-green-500 shrink-0" aria-label="À jour" />}
                    {m.update_statut === 'absent' && (
                      <span className="text-[10px] px-1 py-0.5 rounded bg-gray-100 text-gray-500 shrink-0"
                        title="Hors registre Ollama (import perso / hf.co…) — pas de version de référence à comparer">local / importé</span>
                    )}
                    {m.update_statut === 'injoignable' && (
                      <span className="text-[10px] px-1 py-0.5 rounded bg-gray-100 text-gray-400 shrink-0"
                        title="Registre Ollama non joignable — version non vérifiée">non vérifié</span>
                    )}
                    {/* Progression d'un téléchargement lancé depuis « Demandes Mise à jour internet ». */}
                    {pull && (
                      <span className="text-xs text-blue-600 shrink-0 w-28 text-right truncate" title={pull.status}>
                        {pull.status}{pull.pct ? ` ${pull.pct}%` : ''}
                      </span>
                    )}
                  </li>
                )
                }),
              ])}
              {models.length === 0 && <li className="py-2 text-xs text-gray-400">Aucun modèle (Ollama injoignable ?)</li>}
            </ul>

            {/* Tableau comparatif DYNAMIQUE : construit depuis les modèles installés → les nouveaux
                apparaissent seuls, les supprimés disparaissent. Évaluations pour la RTX 4080 (16 Go). */}
            {/* Recalcul depuis les faits mesurés (taille, quantisation, MoE, capacités, part
                réelle en VRAM), persisté en base. HORS du <details> : rangé à l'intérieur, le
                bouton ne se voyait pas — donc n'existait pas. 100 % local. */}
            {models.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button type="button" onClick={reevaluerTableau} disabled={reevaluation}
                  className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs border border-blue-200 text-blue-600 rounded-md hover:bg-blue-50 disabled:opacity-40">
                  <RefreshCw size={13} className={reevaluation ? 'animate-spin' : ''} />
                  {reevaluation ? 'Mise à jour…' : 'Mettre à jour le tableau'}
                </button>
                <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer">
                  <input type="checkbox" checked={resumeParIA} onChange={e => setResumeParIA(e.target.checked)} />
                  faire résumer les modèles inconnus par l'IA locale
                </label>
                <span className="text-[10px] text-gray-400">
                  {evalueeLe
                    ? `Évalué le ${new Date(evalueeLe).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}`
                    : 'Jamais évalué — descriptifs du catalogue interne'}
                  {' · VRAM : '}{vramTableau} Go · 100 % local
                </span>
              </div>
            )}

            {models.length > 0 && (
              <details className="mt-2">
                <summary className="flex items-center gap-1.5 text-xs font-medium text-gray-600 cursor-pointer hover:text-blue-600 select-none">
                  <Table2 size={13} /> Tableau comparatif des modèles (rôle · perfs · verdict)
                </summary>
                <div className="mt-2 overflow-x-auto -mx-1">
                  <table className="w-full min-w-[1000px] text-xs border-collapse">
                    <colgroup>
                      <col className="w-[150px]" /><col className="w-[110px]" /><col className="w-[170px]" />
                      <col className="w-[130px]" /><col className="w-[200px]" /><col />
                    </colgroup>
                    <thead>
                      <tr className="text-left text-gray-500 border-b border-gray-200">
                        {['Modèle', 'Rôle', 'Écriture FR', 'Vitesse', 'VRAM (16 Go)', 'Verdict'].map(h => (
                          <th key={h} className="py-1.5 px-2 font-medium align-bottom">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    {/* Modèles installés seulement (les modèles GECO n'ont pas d'évaluation), triés, un intertitre par groupe. */}
                    {grouperModeles(models).map(g => (
                      <tbody key={g.groupe}>
                        <tr className="bg-gray-50 border-b border-gray-100">
                          <th colSpan={6} className="py-1 px-2 text-left text-[10px] font-semibold tracking-wide text-gray-500 uppercase">{g.groupe}</th>
                        </tr>
                        {g.modeles.map(m => (
                        <tr key={m.name} className="border-b border-gray-50 align-top">
                          <td className="py-2 px-2 font-medium text-gray-700 break-words">
                            {m.name}{m.info && !m.info.connu && (
                              <span className="ml-1 text-amber-400"
                                title={m.info.source === 'ia'
                                  ? 'Modèle non répertorié — résumé rédigé par l’IA locale'
                                  : 'Modèle non répertorié — évaluation dérivée des faits'}>
                                {m.info.source === 'ia' ? '✨' : '•'}
                              </span>
                            )}
                          </td>
                          <td className="py-2 px-2 text-gray-600">{m.info?.role ?? '—'}</td>
                          <td className="py-2 px-2 text-gray-600">{m.info?.ecriture_fr ?? '—'}</td>
                          <td className="py-2 px-2 text-gray-600">{m.info?.vitesse ?? '—'}</td>
                          <td className="py-2 px-2 text-gray-600">{m.info?.vram ?? '—'}</td>
                          <td className="py-2 px-2 text-gray-700 font-medium min-w-[260px]">{m.info?.verdict ?? '—'}</td>
                        </tr>
                        ))}
                      </tbody>
                    ))}
                  </table>
                  <p className="text-[10px] text-gray-400 mt-1.5">
                    Évaluations pour <strong>{vramTableau} Go de VRAM</strong> (réglable dans « Analyse IA de
                    l'installation »). « Mettre à jour le tableau » les recalcule depuis les modèles réellement
                    installés — taille, quantisation, MoE, capacités et part mesurée en VRAM — et rafraîchit les
                    recommandations 💡 par usage. « • » = non répertorié (dérivé des faits) · « ✨ » = résumé par l'IA locale.
                  </p>
                </div>
              </details>
            )}
          </div>

          {/* Enregistrer */}
          <div className="flex justify-end pt-1">
            <button
              type="button"
              onClick={sauvegarderConfig}
              disabled={savingConfig}
              className="flex items-center gap-2 px-3 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
            </button>
          </div>
        </div>
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-internet')} id="set-internet" icon={<Globe size={16} className="text-blue-600" />} title="Demandes Mise à jour internet">
       <div className="pt-1">

      {/* ── Actions réseau centralisées (100% local ailleurs) ── */}
      <section>
        <div className="bg-blue-50 border border-blue-100 rounded-lg p-3 text-xs text-blue-800 mb-3">
          <strong>Matothèque travaille en local.</strong> Les actions ci-dessous sont les <strong>seules</strong> qui
          sortent sur Internet, et chacune demande <strong>ta confirmation</strong>. Aucune n'envoie de document
          — sauf l'<strong>IA GECO</strong>, quand tu l'actives : tes demandes interactives partent alors chez GECO.
          L'analyse de l'installation, elle, reste locale : elle prépare un prompt que <strong>tu</strong> copies.
        </div>
        <div className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">

          {/* Analyse de l'installation IA — locale ; fournit le prompt à copier pour une IA web. */}
          <DiagnosticIA />

          {/* IA GECO : seule entrée qui envoie des demandes (et documents joints) par internet — via le bouton, confirmé. */}
          <EntreeInternetIaGeco externesEtat={externesEtat} />

          {/* Vérifier les MAJ des modèles */}
          <div className="flex items-center justify-between px-4 py-3 gap-4">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <p className="text-sm font-medium text-gray-700">Vérifier les mises à jour des modèles IA</p>
                <span className={`text-[10px] px-1.5 py-0.5 rounded-full ${derniereVerif ? 'bg-green-50 text-green-600' : 'bg-gray-100 text-gray-400'}`}
                  title={derniereVerif ? 'Date de la dernière vérification (locale)' : 'Aucune vérification effectuée'}>
                  {derniereVerif
                    ? `Vérifié le ${new Date(derniereVerif).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}`
                    : 'Jamais vérifié'}
                </span>
              </div>
              <p className="text-xs text-gray-400 mt-0.5">
                Compare tes modèles au registre Ollama. <strong>Envoie uniquement le nom</strong> des
                modèles → <code>registry.ollama.ai</code>.
              </p>
            </div>
            <button type="button" disabled={verifMaj}
              onClick={() => setNetConfirm({
                titre: 'Vérifier les mises à jour',
                message: 'Contacte registry.ollama.ai pour comparer les versions. Seuls les NOMS des modèles sont envoyés — aucun document, tag, résumé ni nom de fichier.',
                action: () => chargerModeles(true),
              })}
              className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-blue-200 text-blue-600 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors">
              <RefreshCw size={14} className={verifMaj ? 'animate-spin' : ''} />
              {verifMaj ? 'Vérification…' : 'Vérifier'}
            </button>
          </div>

          {/* Modèles à mettre à jour (après vérif) */}
          <div className="px-4 py-3">
            <p className="text-sm font-medium text-gray-700 mb-0.5">Mettre à jour un modèle</p>
            {models.some(m => m.update === true) ? (
              <ul className="space-y-1.5 mt-2">
                {models.filter(m => m.update === true).map(m => {
                  const pull = pulls[m.name]
                  return (
                    <li key={m.name} className="flex items-center gap-2 text-sm">
                      <span className="flex-1 truncate">{m.name}</span>
                      {pull ? (
                        <span className="text-xs text-blue-600 shrink-0">{pull.status}{pull.pct ? ` ${pull.pct}%` : ''}</span>
                      ) : (
                        <button type="button"
                          onClick={() => setNetConfirm({
                            titre: 'Mettre à jour le modèle',
                            message: `Télécharge « ${m.name} » depuis Internet (ollama.com / Hugging Face). Téléchargement entrant — aucun document envoyé.`,
                            action: () => mettreAJourModele(m.name),
                          })}
                          className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-amber-300 text-amber-600 hover:bg-amber-50 shrink-0">
                          <Download size={13} /> Mettre à jour
                        </button>
                      )}
                    </li>
                  )
                })}
              </ul>
            ) : (
              <p className="text-xs text-gray-400 mt-0.5">
                Lance d'abord « Vérifier » ci-dessus — les modèles avec une MAJ disponible apparaîtront ici.
              </p>
            )}
          </div>

          {/* Vérification des liens Administration (déclenchée depuis l'éditeur de liens) */}
          <div className="px-4 py-3">
            <p className="text-sm font-medium text-gray-700">Vérifier les liens Administration</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Bouton <strong>« Vérifier les liens »</strong> dans <em>Administration — liens</em> ci-dessus :
              sonde chaque site pour repérer les <strong>redirections</strong> (service déplacé) et les
              adresses <strong>injoignables</strong>. <strong>Seules les URLs</strong> sont envoyées.
            </p>
          </div>

          {/* ClamAV info (auto, hors UI) */}
          <div className="px-4 py-3">
            <p className="text-sm font-medium text-gray-700">Antivirus (ClamAV) — base virale</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Se met à jour <strong>automatiquement</strong> dans son conteneur (définitions antivirus,
              entrant). Aucune action manuelle, aucun document envoyé.
            </p>
          </div>

          {/* Veille RSS (déclenchée depuis la page Dossiers) */}
          <div className="px-4 py-3">
            <p className="text-sm font-medium text-gray-700">Veille RSS (page Dossiers)</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Bouton <strong>« Rafraîchir la veille »</strong> dans un dossier : télécharge le contenu des
              <strong> flux RSS que tu as ajoutés</strong>, sur <strong>confirmation</strong>. Seules les
              <strong> URLs de ces flux</strong> sont contactées (téléchargement <strong>entrant</strong>) ;
              aucun document, tag, résumé, chemin ni nom de fichier n'est envoyé. Jamais de récupération automatique.
            </p>
          </div>

          {/* Règles des congés de naissance (déclenchée depuis le panneau Congés du planning) */}
          <div className="px-4 py-3">
            <p className="text-sm font-medium text-gray-700">Règles des congés de naissance</p>
            <p className="text-xs text-gray-400 mt-0.5">
              Bouton <strong>« Vérifier en ligne »</strong> dans <em>Devenir parent › Planning › Congés
              de naissance</em> : lit <strong>5 pages publiques</strong> de service-public.gouv.fr et
              ameli.fr, sur <strong>confirmation</strong>, et y cherche seul les durées utilisées par le
              calcul (et les jours fériés de l'année). Téléchargement <strong>entrant</strong> : ni vos dates, ni vos réglages, ni aucun
              document ne sont envoyés. Il signale un écart, il ne corrige jamais une règle.
            </p>
          </div>
        </div>
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-wiki')} id="set-wiki" icon={<BookOpen size={16} className="text-purple-600" />} title="Wiki BookStack">
       <div className="pt-1">

      {/* ── Wiki BookStack (publication de tutos) ──────────── */}
      <section>
        <p className="text-xs text-gray-400 mb-3">
          Publier des documents ou rapports comme pages (tutos) sur le wiki. Le jeton est chiffré en base.
          Créez-le dans BookStack : <em>Profil → Jetons d'API</em> (avec une date d'expiration future).
        </p>
        <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
          {/* URL + statut + test */}
          <div className="flex items-center gap-2">
            {statuts.bookstack === null ? <LoadingSpinner size={16} />
              : statuts.bookstack ? <CheckCircle size={16} className="text-green-500 shrink-0" />
              : <XCircle size={16} className="text-gray-300 shrink-0" />}
            <label className="text-sm w-20 shrink-0 text-gray-600">URL</label>
            <input
              type="text"
              value={config.bookstack_url ?? ''}
              onChange={e => setConfig(c => ({ ...c, bookstack_url: e.target.value }))}
              placeholder="https://wiki.agesti.fr"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-purple-400"
            />
            <button
              type="button"
              onClick={() => testerService('bookstack')}
              disabled={testing === 'bookstack'}
              className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
            >
              {testing === 'bookstack' ? 'Test…' : 'Tester'}
            </button>
            {badgeTest('bookstack')}
          </div>

          {/* Token ID */}
          <div className="flex items-center gap-2">
            <span className="w-4 shrink-0" />
            <label className="text-sm w-20 shrink-0 text-gray-600">Token ID</label>
            <input
              type="text"
              value={config.bookstack_token_id ?? ''}
              onChange={e => setConfig(c => ({ ...c, bookstack_token_id: e.target.value }))}
              placeholder="Identifiant du jeton"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-purple-400"
            />
          </div>

          {/* Token Secret */}
          <div className="flex items-center gap-2">
            <span className="w-4 shrink-0" />
            <label className="text-sm w-20 shrink-0 text-gray-600">Secret</label>
            <input
              type="password"
              value={config.bookstack_token_secret ?? ''}
              onChange={e => setConfig(c => ({ ...c, bookstack_token_secret: e.target.value }))}
              placeholder={placeholderSecret(secretsDefinis.bookstack_token_secret, "••• laisser vide pour conserver le secret existant •••")}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-purple-400"
            />
          </div>
          <SecretEnregistre defini={secretsDefinis.bookstack_token_secret} className="ml-28" />

          <div className="flex justify-end pt-1">
            <button
              type="button"
              onClick={sauvegarderConfig}
              disabled={savingConfig}
              className="flex items-center gap-2 px-3 py-2 bg-purple-600 text-white text-sm rounded-lg hover:bg-purple-700 disabled:opacity-50"
            >
              <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
            </button>
          </div>
        </div>
      </section>

      {/* ── Passerelle de publication (projets & jetons entrants) ── */}
      <PasserelleProjets />

      {/* ── Affichage du menu Wiki (préférence locale, sans réseau) ── */}
      <section className="mt-4">
        <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Affichage du menu Wiki</h3>
        <div className="bg-white border border-gray-200 rounded-lg p-4">
          <label className="flex items-center justify-between gap-4 cursor-pointer">
            <span className="flex flex-col">
              <span className="text-sm text-gray-700">Replier les étagères par défaut</span>
              <span className="text-xs text-gray-400">
                À l'ouverture de « Wiki → Liste des livres », les sections d'étagères démarrent repliées
                (chevron ▸). Vous pouvez toujours en déplier une à la main.
              </span>
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={shelvesCollapsedDefault}
              onClick={() => setShelvesCollapsedDefault(!shelvesCollapsedDefault)}
              className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
                shelvesCollapsedDefault ? 'bg-purple-600' : 'bg-gray-300'
              }`}
            >
              <span className={`inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform ${
                shelvesCollapsedDefault ? 'translate-x-5' : 'translate-x-0.5'
              }`} />
            </button>
          </label>
        </div>
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-hf')} id="set-hf" icon={<Bot size={16} className="text-yellow-500" />} title="HuggingFace 🤗">
       <div className="pt-1">
      {/* ── Identifiants HuggingFace (chiffrés, stockage local) ── */}
      <section>
        <p className="text-xs text-gray-400 mb-3">
          Identifiants HuggingFace (stockés <strong>chiffrés en local</strong>) pour de futurs usages :
          récupération de modèles gated/privés, recherche HF. <strong>Aucune requête réseau ici</strong> —
          toute connexion HF passera par « Demandes Mise à jour internet » avec confirmation.
        </p>
        <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
          {/* Token API (recommandé) */}
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Token API</label>
            <input
              type="password"
              value={config.huggingface_token ?? ''}
              onChange={e => setConfig(c => ({ ...c, huggingface_token: e.target.value }))}
              placeholder={placeholderSecret(secretsDefinis.huggingface_token, "hf_… (recommandé) — vide = conserver l'existant")}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-yellow-400"
            />
          </div>
          <SecretEnregistre defini={secretsDefinis.huggingface_token} className="ml-[6.5rem]" />
          {/* Identifiant (optionnel, legacy) */}
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Identifiant</label>
            <input
              type="text"
              value={config.huggingface_user ?? ''}
              onChange={e => setConfig(c => ({ ...c, huggingface_user: e.target.value }))}
              placeholder="Nom d'utilisateur HF (optionnel)"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-yellow-400"
            />
          </div>
          {/* Mot de passe (optionnel, legacy) */}
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Mot de passe</label>
            <input
              type="password"
              value={config.huggingface_password ?? ''}
              onChange={e => setConfig(c => ({ ...c, huggingface_password: e.target.value }))}
              placeholder={placeholderSecret(secretsDefinis.huggingface_password, "••• optionnel — vide = conserver l'existant •••")}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-yellow-400"
            />
          </div>
          <SecretEnregistre defini={secretsDefinis.huggingface_password} className="ml-[6.5rem]" />
          <div className="flex justify-between items-center pt-1">
            <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={testing === 'huggingface'}
              onClick={() => setNetConfirm({
                titre: 'Tester la connexion HuggingFace',
                message: 'Contacte huggingface.co (endpoint whoami) pour vérifier le token. Seul le TOKEN est envoyé — aucun document, aucune donnée personnelle.',
                action: testerHF,
              })}
              title="Vérifie le token (appel réseau HuggingFace, sur confirmation)"
              className="flex items-center gap-1.5 text-sm px-3 py-2 rounded-lg border border-yellow-300 text-yellow-700 hover:bg-yellow-50 disabled:opacity-50"
            >
              <Globe size={14} /> {testing === 'huggingface' ? 'Test…' : 'Tester 🌐'}
            </button>
            {badgeTest('huggingface')}
            {hfError && (
              <span className="text-xs text-red-600 break-all" title="Erreur du dernier test HuggingFace">
                — {hfError}
              </span>
            )}
            </div>
            <button
              type="button"
              onClick={sauvegarderConfig}
              disabled={savingConfig}
              className="flex items-center gap-2 px-3 py-2 bg-yellow-500 text-white text-sm rounded-lg hover:bg-yellow-600 disabled:opacity-50"
            >
              <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
            </button>
          </div>
        </div>
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-admin')} id="set-admin" icon={<Landmark size={16} className="text-blue-600" />} title="Administration — liens">
       <div className="pt-1">
      <section>
        <p className="text-xs text-gray-400 mb-3">
          Liens affichés dans la page <strong>Administration</strong> (regroupés par section, pliable).
          Modifie une ligne avec le <strong>crayon</strong>, ajoute/retire des liens —
          <strong> enregistrement automatique</strong> (brouillon conservé en cas d'oubli).
        </p>
        <AdminLinksEditor value={config.admin_links || '[]'} onChange={v => setConfig(c => ({ ...c, admin_links: v }))}
          onConfirmReseau={setNetConfirm} />
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-logs')} id="set-logs" icon={<FileText size={16} className="text-gray-600" />} title="Logs & historique">
       <div className="pt-1">
      <section>
        <p className="text-xs text-gray-400 mb-3">
          Historique des tâches (<strong>qui fait quoi</strong> / <strong>que s'est-il passé</strong>)
          + journal technique (<strong>debug</strong>), et <strong>purge</strong> de l'historique
          (fenêtre de confirmation, jamais les tâches en cours).
        </p>
        <Link to="/logs" className="inline-flex items-center gap-2 px-3 py-2 bg-gray-800 text-white text-sm rounded-lg hover:bg-gray-900">
          <FileText size={15} /> Ouvrir les logs
        </Link>
      </section>
       </div>
      </CollapsibleSection>

      <CollapsibleSection {...secProps('set-authentification')} id="set-authentification" icon={<KeyRound size={16} className="text-indigo-600" />} title="Authentification (SSO)">
        {active === 'set-authentification' && <AuthentificationAdmin />}
      </CollapsibleSection>

      {authActive && (
        <CollapsibleSection {...secProps('set-utilisateurs')} id="set-utilisateurs" icon={<Users size={16} className="text-indigo-600" />} title="Utilisateurs">
          {active === 'set-utilisateurs' && <><UtilisateursAdmin /><JetonsAdmin /></>}
        </CollapsibleSection>
      )}

      <CollapsibleSection {...secProps('set-apropos')} id="set-apropos" icon={<FileText size={16} className="text-gray-500" />} title="À propos">
       <div className="pt-1">

      {/* ── À propos ──────────────────────────────────────── */}
      <section>
        <div className="bg-white border border-gray-200 rounded-lg p-4 text-sm text-gray-600 space-y-1">
          <p><strong>Matothèque</strong> — Plateforme locale de gestion documentaire intelligente (version affichée dans la barre latérale)</p>
          <p className="text-gray-400">
            <SelonDestination
              local="100% local · Aucune donnée envoyée vers le cloud"
              geco="IA GECO activée : tes demandes interactives partent par internet chez GECO. L'indexation reste locale."
              inconnu="Destination de l'IA (locale ou GECO) en cours de vérification…" />
          </p>
          <div className="flex flex-wrap gap-2 pt-2">
            {['Ollama', 'Apache Tika', 'PostgreSQL + pgvector', 'FastAPI', 'React 18'].map(tech => (
              <span key={tech} className="text-xs px-2 py-0.5 bg-gray-100 text-gray-500 rounded-full">{tech}</span>
            ))}
          </div>
        </div>
      </section>

       </div>
      </CollapsibleSection>

      {/* Garde-fou 100% local : confirmation avant toute action qui contacte Internet. */}
      {netConfirm && (
        <ConfirmationSortieInternet titre={netConfirm.titre} message={netConfirm.message}
          onAnnuler={() => setNetConfirm(null)}
          onConfirmer={() => { const a = netConfirm.action; setNetConfirm(null); a() }} />
      )}

    </div>
  )
}
