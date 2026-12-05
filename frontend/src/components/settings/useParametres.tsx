/**
 * État commun de la page Paramètres : configuration, services, modèles IA, chargements au montage
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { useEffect, useRef, useState } from 'react'
import { CheckCircle, XCircle } from 'lucide-react'
import { foldersApi, systemApi, statsApi, promptsApi, templatesApi, documentsApi, type DocumentStats, type ConfigUpdate, type OllamaModel, type ModeleExterne, type ExternesEtat, type AntivirusTableau } from '../../api'
import { useToast } from '../common/Toast'
import { type DossierSurveille, type PromptPreset, type Template } from '../../types'
import { apresEnregistrementSecrets } from '../../utils/secretsConfig'
import { extractApiError } from './parametresUtils'

// Les appels d'administration au montage (services, config, antivirus…) sont sûrs : /settings est réservé
// aux administrateurs (`cheminReserveAdmin`, utils/acces.ts) — un rôle utilisateur n'ouvre jamais cette page.
export function useParametres() {

  const toast = useToast()

  // Dossier « Devenir parent » : lien construit depuis l'API des dossiers (jamais un slug en dur).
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
  const [templates, setTemplates] = useState<Template[]>([])
  const [counts, setCounts] = useState<{ reenrich: number; reenrich_echecs: number; sans_embeddings?: number; sans_texte: number; medias: number; images: number; docs_total: number; enrich_total: number; images_total: number; jobs_enrich: number; jobs_analyze: number } | null>(null)
  const [acronymes, setAcronymes] = useState('[]')
  const [backupAuto, setBackupAuto] = useState('3')   // heures (0 = off)
  const [backupRet, setBackupRet] = useState('8')      // sauvegardes conservées
  const [concGpu, setConcGpu] = useState('2')          // tâches GPU (Ollama) en parallèle
  const [concIo, setConcIo] = useState('3')            // tâches I/O (réseau/disque) en parallèle
  const [plageLots, setPlageLots] = useState({ debut: '', fin: '' })   // plage des lots IA (vide = toujours)
  const [prewarm, setPrewarm] = useState(true)         // garder le modèle de rapport chaud (prewarm)
  const [backups, setBackups] = useState<Array<{ fichier: string; taille_octets: number; date: string; dossier?: string }>>([])
  const [antivirus, setAntivirus] = useState<AntivirusTableau | null>(null)
  const [antivirusErreur, setAntivirusErreur] = useState(false)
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

  // Compteurs de maintenance : relus toutes les 60 s TANT QUE des jobs (enrich/analyze) tournent (le
  // « restant » décroît, la file s'actualise) — et tout de suite quand le dernier job de ce genre se
  // termine, vu dans l'état des jobs (store alimenté par l'en-tête) plutôt que par une boucle serrée.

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
  const rechargeGeco = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(rechargeGeco.current), [])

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

  return {
    dossiers,
    setDossiers,
    statuts,
    setStatuts,
    ollamaInconnu,
    setOllamaInconnu,
    config,
    setConfig,
    secretsDefinis,
    setSecretsDefinis,
    savingConfig,
    setSavingConfig,
    testing,
    setTesting,
    models,
    setModels,
    externes,
    setExternes,
    externesEtat,
    setExternesEtat,
    loadingModels,
    setLoadingModels,
    verifMaj,
    setVerifMaj,
    netConfirm,
    setNetConfirm,
    hfError,
    setHfError,
    derniereVerif,
    setDerniereVerif,
    evalueeLe,
    setEvalueeLe,
    recos,
    setRecos,
    vramTableau,
    pulls,
    setPulls,
    stats,
    setStats,
    prompts,
    setPrompts,
    templates,
    setTemplates,
    counts,
    setCounts,
    acronymes,
    setAcronymes,
    backupAuto,
    setBackupAuto,
    backupRet,
    setBackupRet,
    concGpu,
    setConcGpu,
    concIo,
    setConcIo,
    plageLots,
    setPlageLots,
    prewarm,
    setPrewarm,
    backups,
    setBackups,
    antivirus,
    setAntivirus,
    antivirusErreur,
    setAntivirusErreur,
    chargerModeles,
    testResults,
    setTestResults,
    marquerTest,
    badgeTest,
    testerService,
    urlGecoEnregistree,
    rechargeGeco,
    sauvegarderConfig,
  }
}

/** Tout l'état partagé de la page Paramètres (chargé une fois, lu par les sections). */
export type ParametresCtx = ReturnType<typeof useParametres>
/** Ce que la page fournit aux sections : propriétés d'ouverture, recherche, section active, navigation. */
export interface ParametresNav {
  secProps: (id: string) => { open: boolean; onToggle: (n: boolean) => void; hidden: boolean }
  recherche: string
  active: string | null
  ouvrir: (id: string) => void
}
