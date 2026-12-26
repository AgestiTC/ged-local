/**
 * Page « Mes mails » — plan mails, étape 15 + D2 (25/11/2026)
 * ===========================================================
 * Toutes les boîtes de l'utilisateur dans UNE liste (filtre par boîte), des tuiles de compteurs
 * cliquables, un statut par mail (à traiter / à répondre / traité — et PAR QUI), et un volet de
 * lecture SÉCURISÉ : le corps est relu sur la boîte à l'ouverture, affiché dans une iframe
 * `sandbox` sans scripts, sous une politique qui bloque toute image distante (pixels de suivi).
 *
 * Répondre, Répondre à tous, Transférer et « Nouveau mail » ouvrent la fenêtre de rédaction de Matothèque
 * (étape 16) : brouillon dans la boîte ou envoi par son SMTP, journalisé. Tri (plan mails-tri-pj, M4) : chaque mail a une catégorie et, s'il
 * demande une action, un statut PROPOSÉ (règle ou IA locale) affiché « à confirmer » tant que la personne
 * n'a rien posé ; tuile « Proposés ». Vue remplie (M6) : tuile « Prioritaires », puces de catégories avec
 * compteurs (filtre, combinable avec une tuile), lettres d'info masquables, nombre de pièces jointes. Pièces jointes
 * rangées (M5) : tuile « PJ à ranger » (panneau), et les cartes de rangement dans le volet de lecture.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { usePolling } from '../hooks/usePolling'
import { Link, useSearchParams } from 'react-router-dom'
import { clsx } from 'clsx'
import BarreRetour from '../components/common/BarreRetour'
import { VOLET_PLEIN_ECRAN } from '../utils/voletPleinEcran'
import { useRetourFerme } from '../hooks/useRetourFerme'
import {
  AlertTriangle, Archive, CalendarPlus, CheckCheck, FileText, Folder, FolderInput, Forward, Inbox, ListPlus, Loader2, Mail, MailOpen, Newspaper, Paperclip,
  PenSquare, RefreshCw, Reply, ReplyAll, Search, Settings, ShieldCheck,
} from 'lucide-react'
import AbonnementsMails from '../components/mails/AbonnementsMails'
import { libelleDroit } from '../components/settings/PartageBoite'
import MesModelesMail from '../components/mails/MesModelesMail'
import BandeauIndesirable from '../components/mails/BandeauIndesirable'
import FenetreRepondre from '../components/mails/FenetreRepondre'
import DepuisMail, { type QuoiDepuisMail } from '../components/mails/DepuisMail'
import DossiersMails, { CLE_DOSSIERS_OUVERT } from '../components/mails/DossiersMails'
import ArchiverMail, { ArchiveDuMail } from '../components/mails/ArchiverMail'
import DeplacerMail from '../components/mails/DeplacerMail'
import { BoutonSupprimer, BoutonsCorbeille, ViderCorbeille, estDansLaCorbeille } from '../components/mails/CorbeilleMails'
import ExpediteurContact from '../components/mails/ExpediteurContact'
import { useModuleOuvert } from '../hooks/useModuleOuvert'
import PiecesARanger, { PiecesDuMail } from '../components/mails/PiecesMail'
import PucesCategories from '../components/mails/PucesCategories'
import TriMail from '../components/mails/TriMail'
import SuitePrevue from '../components/mails/SuitePrevue'
import {
  extractApiError, mailApi, type MailBrouillonPrepare, type MailDossier, type MailFiltres, type MailLecture, type MailResume, type MailStatut,
  type MailSuiteAction, type MailTableau,
} from '../api'
import { useToast } from '../components/common/Toast'
import SeparateurVolets, { useLargeurVolet } from '../components/common/SeparateurVolets'
import {
  STATUTS_MAIL, dateCourte, lettresMasquees, libelleCategorie, libelleStatut, masquerLettres,
  origineTri, pouvoirsBoite, statutAffiche, type PouvoirsBoite,
} from '../utils/mails'
import type { BornesVolet } from '../utils/volets'
import { lienAideWiki } from '../utils/aideWiki'
import { useAuthStore } from '../stores/authStore'
import { useMailsEnteteStore } from '../stores/mailsEnteteStore'
import { formatOctets } from '../utils/format'

// Page d'aide du wiki (livre Matothèque › Utilisation), trouvée par son titre exact (M7).
// Texte source : docs/aide/mails-tri-pj.md.
export const PAGE_AIDE_MAILS = 'Comment Matothèque trie vos mails et range leurs pièces jointes'

// Largeur de la liste (boîte de réception) face au volet de lecture, en % ; réglable par le séparateur,
// mémorisée dans le navigateur. 40 % = l'ancien partage 2/5 – 3/5.
const VOLET_LISTE: BornesVolet = { min: 25, max: 70, defaut: 40 }
const CLE_VOLET_LISTE = 'mats.mails.largeurListe'

const PAGE = 100

type Filtre = 'tous' | 'non_lus' | 'indesirables' | 'proposes' | 'a_decider' | MailStatut
/** Les vues qu'un lien externe (cloche) peut demander par `?vue=`. */
const VUES_PAR_LIEN: Filtre[] = ['tous', 'non_lus', 'proposes', 'a_decider']

// `categorie` : la tuile pose un filtre de catégorie au lieu d'un statut (« Prioritaires », M6) ; `panneau` : elle
// ouvre un panneau à la place des volets (« PJ à ranger », M5).
const TUILES: { cle: Filtre; label: string; compteur: keyof MailTableau['compteurs']; categorie?: string; panneau?: 'pieces' }[] = [
  { cle: 'non_lus', label: 'Non lus', compteur: 'non_lus' },
  { cle: 'tous', label: 'Prioritaires', compteur: 'prioritaires', categorie: 'prioritaire' },
  { cle: 'a_traiter', label: 'À traiter', compteur: 'a_traiter' },
  { cle: 'a_repondre', label: 'À répondre', compteur: 'a_repondre' },
  // Tri (M4) : statuts proposés par une règle ou l'IA locale, pas encore confirmés (déjà comptés ci-dessus).
  { cle: 'proposes', label: 'Proposés', compteur: 'proposes' },
  // Pièces jointes (M5) : l'IA locale propose où les ranger, la personne range.
  { cle: 'tous', label: 'PJ à ranger', compteur: 'pj_a_ranger', panneau: 'pieces' },
  // Traitement automatique (étape 1) : une suite prévue attend la décision de la personne.
  { cle: 'a_decider', label: 'À décider', compteur: 'a_decider' },
  { cle: 'traite', label: 'Traités', compteur: 'traites' },
  // Indésirables (M2) : hors de la vue principale, revus ici.
  { cle: 'indesirables', label: 'Indésirables', compteur: 'indesirables' },
  { cle: 'tous', label: 'Total', compteur: 'total' },
]

function filtresDe(filtre: Filtre, compteId: string, recherche: string, categorie = '',
  sansLettres = false, dossier: string | null = null): MailFiltres {
  const f: MailFiltres = { limite: PAGE }
  if (compteId) f.compte_id = compteId
  // Un dossier du serveur choisi dans l'arbre (étape 1) : la liste montre ce dossier-là ; les autres filtres se combinent.
  if (dossier) f.dossier = dossier
  if (filtre === 'non_lus') f.non_lus = true
  else if (filtre === 'indesirables') f.indesirables = true
  else if (filtre === 'a_decider') f.a_decider = true
  else if (filtre !== 'tous') f.statut = filtre
  if (recherche.trim()) f.q = recherche.trim()
  if (categorie && filtre !== 'indesirables') f.categorie = categorie
  if (sansLettres) f.sans_lettres = true
  return f
}

export default function MailsPage() {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_MAILS)
  const zoneVolets = useRef<HTMLDivElement>(null)
  const [largeurListe, setLargeurListe] = useLargeurVolet(CLE_VOLET_LISTE, VOLET_LISTE)
  const [tableau, setTableau] = useState<MailTableau | null>(null)
  const [compteId, setCompteId] = useState('')
  const [filtre, setFiltre] = useState<Filtre>('tous')
  const [categorie, setCategorie] = useState('')
  const [sansLettres, setSansLettres] = useState(lettresMasquees)
  const [abonnementsOuvert, setAbonnementsOuvert] = useState(false)
  const [nouveauMail, setNouveauMail] = useState(false)
  const [modelesOuvert, setModelesOuvert] = useState(false)
  const [piecesOuvert, setPiecesOuvert] = useState(false)
  const [recherche, setRecherche] = useState('')
  // Dossiers du serveur (plan mails-ecrire-boite, étape 1) : volet gauche, dossier choisi = filtre de la liste.
  // Volet Dossiers : ouvert par défaut sur ordinateur (une colonne à gauche), fermé sur téléphone, où il
  // s'empile au-dessus de la liste et la repoussait sous le pli (contrôle du 24/12/2026). Le choix fait est gardé.
  const [dossiersOuvert, setDossiersOuvert] = useState(() => {
    const garde = window.localStorage.getItem(CLE_DOSSIERS_OUVERT)
    if (garde !== null) return garde !== '0'
    return typeof window.matchMedia === 'function' ? window.matchMedia('(min-width: 1024px)').matches : true
  })
  const [dossierChoisi, setDossierChoisi] = useState<MailDossier | null>(null)
  const [cleDossiers, setCleDossiers] = useState(0)
  // Étape 3 (écrire-boîte) : sélection de plusieurs mails pour « Déplacer vers… » ; vidée à chaque filtre.
  const [selection, setSelection] = useState<Set<string>>(() => new Set())
  const [deplacerSelection, setDeplacerSelection] = useState(false)
  const [messages, setMessages] = useState<MailResume[]>([])
  const [total, setTotal] = useState(0)
  const [chargement, setChargement] = useState(true)
  const [ouvert, setOuvert] = useState<string | null>(null)
  useRetourFerme(ouvert !== null, () => { setOuvert(null); setLecture(null) })
  const [lecture, setLecture] = useState<MailLecture | null>(null)
  const [lectureErreur, setLectureErreur] = useState<string | null>(null)
  const [lectureEnCours, setLectureEnCours] = useState(false)
  const [releve, setReleve] = useState(false)
  const minuteurs = useRef<number[]>([])
  const nbAffiches = useRef(0)
  nbAffiches.current = messages.length

  // Après chaque changement (lu, traité, trié…), le ✉ de l'en-tête est relu aussi : son compteur suit (D9).
  const relireEntete = useMailsEnteteStore(s => s.relire)
  const chargerTableau = useCallback(() => {
    relireEntete()
    setCleDossiers(n => n + 1)      // l'arbre des dossiers (compteurs) se relit avec les tuiles
    return mailApi.tableau(compteId || undefined, sansLettres).then(setTableau).catch(() => {})
  }, [compteId, sansLettres, relireEntete])

  // Le ✉ de l'en-tête ouvre « Mes mails » filtré (`?categorie=prioritaire`, D9) ; le paramètre est retiré
  // une fois appliqué, pour qu'un nouveau clic sur ✉ s'applique encore si l'on a changé de filtre depuis.
  const [parametres, setParametres] = useSearchParams()
  const categorieDemandee = parametres.get('categorie')
  useEffect(() => {
    if (!categorieDemandee) return
    setFiltre('tous')
    setCategorie(categorieDemandee)
    setParametres({}, { replace: true })
  }, [categorieDemandee, setParametres])
  // Le résumé du matin dans la cloche ouvre la file « À décider » (`/mails?vue=a_decider`, étape 5).
  const vueDemandee = parametres.get('vue')
  useEffect(() => {
    if (!vueDemandee || !VUES_PAR_LIEN.includes(vueDemandee as Filtre)) return
    setFiltre(vueDemandee as Filtre)
    setCategorie('')
    setParametres({}, { replace: true })
  }, [vueDemandee, setParametres])

  const chargerListe = useCallback(async (ajouter = false) => {
    const f = filtresDe(filtre, compteId, recherche, categorie, sansLettres, dossierChoisi?.id ?? null)
    if (ajouter) f.decalage = nbAffiches.current
    try {
      const r = await mailApi.messages(f)
      setMessages(m => ajouter ? [...m, ...r.messages] : r.messages)
      setTotal(r.total)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setChargement(false)
    }
  }, [filtre, compteId, recherche, categorie, sansLettres, dossierChoisi, toast])

  const tout = useCallback(async () => { await Promise.all([chargerTableau(), chargerListe()]) }, [chargerTableau, chargerListe])

  // Recherche : petite attente pour ne pas interroger à chaque touche.
  useEffect(() => {
    const t = window.setTimeout(tout, recherche ? 300 : 0)
    return () => window.clearTimeout(t)
  }, [tout, recherche])

  // La relève du worker tourne toutes les 5 min : on rafraîchit la liste toutes les minutes.
  usePolling(tout, { intervalle: 60_000, immediat: false })

  useEffect(() => () => minuteurs.current.forEach(window.clearTimeout), [])

  const boites = useMemo(() => tableau?.boites ?? [], [tableau])
  const courant = messages.find(x => x.id === ouvert) ?? null
  const selectionnes = useMemo(() => messages.filter(m => selection.has(m.id)), [messages, selection])
  const basculerSelection = (id: string) => setSelection(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  // Après un déplacement, une mise à la corbeille, une restauration ou une suppression (étapes 3 et 4) : les mails ont
  // quitté la vue (ou changé de dossier) ; la liste, les tuiles et l'arbre des dossiers sont relus.
  const apresDeplacement = (ids: string[]) => {
    setSelection(new Set())
    if (ouvert && ids.includes(ouvert)) { setOuvert(null); setLecture(null) }
    setCleDossiers(n => n + 1)
    void tout()
  }
  // Étape 4 : la vue courante est la corbeille du serveur → « Restaurer » et « Supprimer définitivement » à la place de « Supprimer ».
  const enCorbeille = estDansLaCorbeille(dossierChoisi)
  const libelleBoite = useMemo(() => Object.fromEntries(boites.map(b => [b.id, b.libelle])), [boites])
  // Écrire un nouveau mail : depuis mes boîtes, et depuis les boîtes communes où j'ai le droit d'envoi.
  // Boîte commune, étape 4 : ce que mon droit permet, boîte par boîte (les boutons hors droit sont masqués).
  const pouvoirs = useMemo(() => Object.fromEntries(boites.map(b => [b.id, pouvoirsBoite(b)])), [boites])
  const selectionTraitable = selectionnes.every(m => pouvoirs[m.compte_id]?.traiter)
  // « Marquer la liste… » n'agit que sur les mails des boîtes où j'ai au moins le traitement.
  const listeTraitable = messages.length === 0 || messages.some(m => pouvoirs[m.compte_id]?.traiter)
  const boitesEnvoi = useMemo(() => boites.filter(b => !b.proprietaire || b.droit === 'envoi'), [boites])

  const ouvrir = async (m: MailResume) => {
    setOuvert(m.id)
    setLecture(null)
    setLectureErreur(null)
    setLectureEnCours(true)
    try {
      const l = await mailApi.lire(m.id)
      setLecture(l)
      if (!m.lu) {
        setMessages(ms => ms.map(x => x.id === m.id ? { ...x, lu: true } : x))
        chargerTableau()
      }
    } catch (e) {
      setLectureErreur(extractApiError(e))
    } finally {
      setLectureEnCours(false)
    }
  }

  // `?mail=<id>` : ouvert depuis un RDV ou une tâche créé à partir de ce mail (D5c / D6c). Le mail doit être
  // dans la liste chargée (les plus récents) ; sinon on le dit, plutôt que d'ouvrir autre chose.
  const mailDemande = parametres.get('mail')
  useEffect(() => {
    if (!mailDemande || chargement) return
    const m = messages.find(x => x.id === mailDemande)
    if (m) void ouvrir(m)
    else toast.info('Ce mail n’est pas dans la liste affichée : cherchez-le par son objet.')
    setParametres({}, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- une fois, quand la liste est là
  }, [mailDemande, chargement])

  const poserStatut = async (id: string, statut: MailStatut | null) => {
    try {
      const r = await mailApi.poserStatut(id, statut)
      setMessages(ms => ms.map(x => x.id === id ? { ...x, ...r } : x))
      setLecture(l => l && l.id === id ? { ...l, ...r } : l)
      chargerTableau()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  // Traitement automatique (étape 5) : « Faire quand même » une suite à décider — le clic vaut validation.
  const faireSuite = async (s: MailSuiteAction) => {
    try {
      const r = await mailApi.faireSuite(s.id)
      toast.success(r.etat === 'faite' ? 'Suite faite à votre demande.' : 'Suite lancée à votre demande : le résultat arrive dans la suite prévue.')
      await tout()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  // Traitement automatique (étape 2) : défaire une suite faite par Matothèque, puis tout recharger (statut, PJ, compteurs).
  const annulerSuite = async (s: MailSuiteAction) => {
    try {
      await mailApi.annulerSuite(s.id)
      toast.success(s.etat !== 'faite' ? 'Ne rien faire : la suite est annulée, rien n’a été fait pour ce mail.'
        : s.action === 'ranger_piece'
        ? 'Pièce remise « à ranger » : le fichier est en quarantaine (DOUBLON-MATOTEQUE).'
        : s.action === 'preparer_reponse'
          ? 'Brouillon oublié : rien n’avait été écrit dans la boîte ni envoyé.'
        : s.action === 'creer_tache' || s.action === 'proposer_rdv'
          ? `${s.action === 'creer_tache' ? 'Tâche' : 'Rendez-vous'} refusé : supprimé de l’agenda et du téléphone, le refus est gardé.`
          : 'Suite annulée : le statut proposé d’avant est revenu.')
      await tout()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  // Catégorie corrigée (M4) : la ligne et le volet suivent, les compteurs aussi.
  const surTri = (r: MailResume) => {
    setMessages(ms => ms.map(x => x.id === r.id ? { ...x, ...r } : x))
    setLecture(l => l && l.id === r.id ? { ...l, ...r } : l)
    chargerTableau()
  }

  const releverMaintenant = async () => {
    setReleve(true)
    try {
      const r = await mailApi.releverTout()
      toast.success(r.lancees > 0 ? 'Relève lancée — la liste se met à jour dans quelques instants' : 'Une relève est déjà en cours')
      // La relève se fait dans le worker : on repasse deux fois pour voir arriver les nouveaux mails.
      minuteurs.current.push(window.setTimeout(tout, 5_000), window.setTimeout(tout, 15_000))
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      window.setTimeout(() => setReleve(false), 2_500)
    }
  }

  const marquerListeLue = async () => {
    const ids = messages.filter(m => !m.lu && pouvoirs[m.compte_id]?.traiter).map(m => m.id)
    if (!ids.length) return
    try {
      const r = await mailApi.marquerLus(ids)
      r.erreurs.forEach(e => toast.error(e))
      if (r.marques) toast.success(`${r.marques} mail${r.marques > 1 ? 's' : ''} marqué${r.marques > 1 ? 's' : ''} lu${r.marques > 1 ? 's' : ''}`)
      tout()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  const marquerListeTraitee = async () => {
    const ids = messages.filter(m => m.statut !== 'traite' && pouvoirs[m.compte_id]?.traiter).map(m => m.id)
    if (!ids.length) return
    try {
      await mailApi.statutLot(ids, 'traite')
      tout()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  if (!chargement && tableau && boites.length === 0) {
    return (
      <div className="max-w-xl mx-auto mt-16 text-center flex flex-col items-center gap-3">
        <Inbox size={40} className="text-gray-300" />
        <h1 className="text-lg font-semibold text-gray-800">Aucune boîte connectée</h1>
        <p className="text-sm text-gray-500">
          Connectez vos boîtes (Gmail, Microsoft 365, Yahoo, IMAP…) : leurs mails arriveront ici, dans une seule liste.
        </p>
        <Link to="/mails/boites" className="mt-2 px-4 py-2 rounded-md bg-blue-600 text-white text-sm hover:bg-blue-700">
          Connecter ma boîte
        </Link>
      </div>
    )
  }

  return (
    // Sous `lg`, c'est la PAGE qui défile : une hauteur fixe ne laissait à la liste que la place d'un mail.
    <div className="flex flex-col gap-3 p-3 lg:p-4 lg:h-[calc(100vh-5rem)] lg:min-h-[480px]">
      {/* En-tête : titre, filtre par boîte, recherche, actions */}
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mr-2"><Mail size={20} /> Mes mails</h1>
        <select value={compteId} onChange={e => { setCompteId(e.target.value); setDossierChoisi(null); setOuvert(null); setLecture(null) }}
          aria-label="Boîte" className="max-w-full text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white">
          <option value="">Toutes les boîtes ({boites.length})</option>
          {boites.map(b => (
            <option key={b.id} value={b.id}>
              {b.libelle} — {b.adresse}{b.proprietaire ? ` (boîte de ${b.proprietaire}, ${libelleDroit(b.droit)})` : ''}
            </option>
          ))}
        </select>
        <label className="relative flex-1 min-w-[180px] max-w-sm">
          <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={recherche} onChange={e => setRecherche(e.target.value)} placeholder="Objet ou expéditeur…"
            className="w-full text-sm border border-gray-200 rounded-md pl-7 pr-2 py-1.5" />
        </label>
        {/* Sous `sm`, les actions secondaires se réduisent à leur icône : une seule rangée au lieu de trois. */}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2 max-sm:w-full max-sm:justify-start">
          <button type="button" onClick={() => setNouveauMail(true)}
            title="Écrire un mail depuis une de vos boîtes"
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-teal-600 text-white hover:bg-teal-700">
            <PenSquare size={13} /> Nouveau mail
          </button>
          {nouveauMail && (
            <FenetreRepondre cible={{ mode: 'nouveau', comptes: boitesEnvoi,
              compteId: boitesEnvoi.some(b => b.id === compteId) ? compteId : undefined }}
              onFermer={() => setNouveauMail(false)} />
          )}
          <button type="button" onClick={() => setModelesOuvert(true)}
            title="Vos modèles de mail : les retoucher, en créer, revenir au texte par défaut"
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
            <FileText size={13} /> <span className="max-sm:sr-only">Modèles</span>
          </button>
          {modelesOuvert && <MesModelesMail onFermer={() => setModelesOuvert(false)} />}
          <button type="button" onClick={() => { setPiecesOuvert(false); setAbonnementsOuvert(o => !o) }} aria-pressed={abonnementsOuvert}
            title="Les lettres d'info, un expéditeur par ligne : tout marquer lu, se désinscrire"
            className={clsx('flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border hover:bg-gray-50',
              abonnementsOuvert ? 'border-blue-400 bg-blue-50' : 'border-gray-200')}>
            <Newspaper size={13} /> <span className="max-sm:sr-only">Abonnements</span>{tableau?.compteurs.lettres_info ? ` (${tableau.compteurs.lettres_info})` : ''}
          </button>
          <button type="button" onClick={releverMaintenant} disabled={releve}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-60">
            <RefreshCw size={13} className={clsx(releve && 'animate-spin')} /> <span className="max-sm:sr-only">Relever maintenant</span>
          </button>
          <Link to="/mails/boites"
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
            <Settings size={13} /> <span className="max-sm:sr-only">Mes boîtes</span>
          </Link>
          {aide && (
            <a href={aide} target="_blank" rel="noopener noreferrer" className="text-xs text-blue-600 underline">
              Comment ça marche ?
            </a>
          )}
        </div>
      </div>

      {/* Boîtes en erreur : dites tout de suite, pas découvertes par un compteur figé */}
      {boites.filter(b => b.erreur).map(b => (
        <p key={b.id} className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-1.5 flex items-center gap-2">
          <AlertTriangle size={13} /> <strong>{b.libelle}</strong> : {b.erreur}
        </p>
      ))}

      {/* Tuiles de compteurs (cliquables = filtre) */}
      <div className="flex overflow-x-auto pb-1 sm:pb-0 sm:grid sm:grid-cols-5 lg:grid-cols-10 gap-2">
        {TUILES.map(t => {
          // « Total » = ni statut ni catégorie ; « Prioritaires » = la catégorie ; une tuile de statut se
          // combine avec la catégorie choisie dans les puces ; « PJ à ranger » ouvre son panneau.
          const actif = t.panneau ? piecesOuvert
            : t.categorie ? categorie === t.categorie && filtre === 'tous'
              : t.cle === 'tous' ? filtre === 'tous' && !categorie && !piecesOuvert : filtre === t.cle
          const cliquer = () => {
            if (t.panneau) { setAbonnementsOuvert(false); setPiecesOuvert(o => !o); return }
            setPiecesOuvert(false)
            if (t.categorie) { setFiltre('tous'); setCategorie(actif ? '' : t.categorie) }
            else if (t.cle === 'tous') { setFiltre('tous'); setCategorie('') }
            else {
              setFiltre(actif ? 'tous' : t.cle)
              if (t.cle === 'indesirables') setCategorie('')
            }
          }
          return (
            <button key={t.label} type="button" onClick={cliquer} aria-pressed={actif}
              className={clsx('rounded-lg border px-3 py-2 text-left transition-colors max-sm:shrink-0',
                actif ? 'border-blue-400 bg-blue-50' : 'border-gray-200 bg-white hover:bg-gray-50')}>
              <div className="text-xl font-semibold text-gray-800">{tableau?.compteurs[t.compteur] ?? '—'}</div>
              <div className="text-xs text-gray-500">
                {t.label}{t.cle === 'tous' && !t.categorie && !t.panneau && tableau ? ` (${tableau.fenetre_jours} j)` : ''}
              </div>
            </button>
          )
        })}
      </div>

      {/* Puces de catégories (M6) : filtre par catégorie, combinable avec une tuile de statut. */}
      <PucesCategories compte={tableau?.categories} choisie={categorie} sansLettres={sansLettres}
        inactif={filtre === 'indesirables'}
        onChoisir={c => setCategorie(x => (x === c ? '' : c))}
        onSansLettres={oui => { masquerLettres(oui); setSansLettres(oui) }} />

      {/* Mes abonnements (M3) : à la place des volets tant qu'il est ouvert. */}
      {abonnementsOuvert && (
        <AbonnementsMails compteId={compteId} onFermer={() => setAbonnementsOuvert(false)}
          onChange={() => { void chargerTableau(); void chargerListe() }} />
      )}

      {/* Pièces jointes à ranger (M5) : à la place des volets tant qu'il est ouvert. */}
      {piecesOuvert && (
        <PiecesARanger compteId={compteId} onFermer={() => setPiecesOuvert(false)} onChange={chargerTableau} />
      )}

      {/* Liste | séparateur réglable | lecture. Sous `lg`, la liste prend toute la page et le mail ouvert couvre l'écran. */}
      <div ref={zoneVolets} style={{ '--mails-liste': `${largeurListe}%` } as CSSProperties}
        className={clsx('lg:flex-1 lg:min-h-0 grid grid-cols-1 gap-3 lg:gap-0',
          dossiersOuvert ? 'lg:grid-cols-[auto_minmax(280px,var(--mails-liste))_14px_minmax(0,1fr)]' : 'lg:grid-cols-[minmax(280px,var(--mails-liste))_14px_minmax(0,1fr)]',
          (abonnementsOuvert || piecesOuvert) && 'hidden')}>
        {/* Dossiers du serveur (étape 1) : l'arbre, un clic = filtre ; masquable (réglage gardé). */}
        {dossiersOuvert && (
          <div className="lg:mr-3 min-h-0 flex">
            <DossiersMails compteId={compteId} boites={boites} choisi={dossierChoisi} cle={cleDossiers}
              onChoisir={d => { setDossierChoisi(d); setOuvert(null); setLecture(null) }} onChange={tout}
              onFermer={() => { setDossiersOuvert(false); window.localStorage.setItem(CLE_DOSSIERS_OUVERT, '0') }} />
          </div>
        )}
        {/* Liste */}
        <section className="min-h-0 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-gray-100 text-xs text-gray-500">
            {!dossiersOuvert && (
              <button type="button" onClick={() => { setDossiersOuvert(true); window.localStorage.setItem(CLE_DOSSIERS_OUVERT, '1') }}
                className="flex items-center gap-1 hover:text-blue-700" title="Afficher les dossiers du serveur">
                <Folder size={12} /> Dossiers
              </button>
            )}
            {dossierChoisi && (
              <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 text-blue-800 px-2 py-0.5">
                <Folder size={11} /> {dossierChoisi.chemin}
                <button type="button" onClick={() => setDossierChoisi(null)} aria-label="Revenir à la vue principale" className="hover:text-blue-950">×</button>
              </span>
            )}
            <span>{total} mail{total > 1 ? 's' : ''}</span>
            {selectionnes.length > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 text-amber-900 px-2 py-0.5" role="status">
                {selectionnes.length} sélectionné{selectionnes.length > 1 ? 's' : ''}
                {selectionTraitable ? (
                  <>
                    <button type="button" onClick={() => setDeplacerSelection(true)} className="inline-flex items-center gap-1 underline underline-offset-2 hover:text-amber-950"
                      title="Déplacer les mails cochés dans un dossier du serveur">
                      <FolderInput size={11} /> Déplacer vers…
                    </button>
                    {enCorbeille
                      ? <BoutonsCorbeille mails={selectionnes} variante="lien" definitif={selectionnes.every(m => pouvoirs[m.compte_id]?.aMoi)} onFait={() => apresDeplacement(selectionnes.map(m => m.id))} />
                      : <BoutonSupprimer mails={selectionnes} variante="lien" onFait={() => apresDeplacement(selectionnes.map(m => m.id))} />}
                  </>
                ) : (
                  <span title="Au moins un mail coché est dans une boîte partagée en lecture seule">lecture seule</span>
                )}
                <button type="button" onClick={() => setSelection(new Set())} aria-label="Vider la sélection" className="hover:text-amber-950">×</button>
              </span>
            )}
            {(tableau?.compteurs.a_trier ?? 0) > 0 && (
              <span title="L'IA locale les classe en tâche de fond, dans la plage horaire des lots">
                · {tableau?.compteurs.a_trier} en attente du tri
              </span>
            )}
            {enCorbeille && dossierChoisi && pouvoirs[dossierChoisi.compte_id]?.aMoi && <ViderCorbeille dossier={dossierChoisi} onFait={() => apresDeplacement(messages.map(m => m.id))} />}
            {listeTraitable && (<>
              <button type="button" onClick={marquerListeLue} className="ml-auto flex items-center gap-1 hover:text-blue-700">
                <MailOpen size={12} /> Marquer la liste lue
              </button>
              <button type="button" onClick={marquerListeTraitee} className="flex items-center gap-1 hover:text-emerald-700">
                <CheckCheck size={12} /> Marquer la liste traitée
              </button>
            </>)}
          </div>
          <ul className="lg:flex-1 lg:overflow-y-auto divide-y divide-gray-100">
            {chargement && <li className="p-4 text-sm text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Chargement…</li>}
            {!chargement && messages.length === 0 && (
              <li className="p-6 text-sm text-gray-400 text-center">
                {dossierChoisi && !dossierChoisi.suivi
                  ? <>Dossier non suivi : cochez sa case dans l’arbre pour relever ses mails.</>
                  : <>Aucun mail{filtre !== 'tous' || recherche || categorie || dossierChoisi ? ' pour ce filtre' : ''}.</>}
              </li>
            )}
            {messages.map(m => (
              <li key={m.id} className={clsx('flex items-stretch', selection.has(m.id) && 'bg-amber-50/60')}>
                <label className="flex items-start pl-2 pt-3 cursor-pointer" title="Sélectionner ce mail (déplacer plusieurs mails à la fois)">
                  <input type="checkbox" checked={selection.has(m.id)} onChange={() => basculerSelection(m.id)}
                    aria-label={`Sélectionner « ${m.objet || '(sans objet)'} »`} className="h-3.5 w-3.5 accent-amber-600" />
                </label>
                <button type="button" onClick={() => ouvrir(m)}
                  className={clsx('flex-1 min-w-0 text-left px-2 py-2 flex flex-col gap-0.5 hover:bg-gray-50',
                    ouvert === m.id && 'bg-blue-50 hover:bg-blue-50')}>
                  <div className="flex items-center gap-2 text-sm">
                    {!m.lu && <span className="w-2 h-2 rounded-full bg-blue-500 shrink-0" aria-label="non lu" />}
                    <span className={clsx('truncate', m.lu ? 'text-gray-600' : 'font-semibold text-gray-900')}>
                      {m.expediteur_nom || m.expediteur || '(expéditeur inconnu)'}
                    </span>
                    {(m.nb_pj ?? (m.a_pj ? 1 : 0)) > 0 && (
                      <span className="flex items-center gap-0.5 text-[11px] text-gray-400 shrink-0"
                        aria-label={m.nb_pj ? `${m.nb_pj} pièce${m.nb_pj > 1 ? 's' : ''} jointe${m.nb_pj > 1 ? 's' : ''}` : 'pièce jointe'}>
                        <Paperclip size={12} />{m.nb_pj && m.nb_pj > 1 ? m.nb_pj : ''}
                      </span>
                    )}
                    <span className="ml-auto text-xs text-gray-400 shrink-0">{dateCourte(m.date)}</span>
                  </div>
                  <div className={clsx('text-sm truncate', m.lu ? 'text-gray-500' : 'text-gray-800')}>{m.objet || '(sans objet)'}</div>
                  <div className="flex items-center gap-2 text-[11px]">
                    {boites.length > 1 && <span className="text-gray-400 truncate">{libelleBoite[m.compte_id]}</span>}
                    {m.indesirable && (
                      <span className="px-1.5 py-0.5 rounded bg-red-50 text-red-700" title={m.indesirable_raison ?? undefined}>
                        Indésirable
                      </span>
                    )}
                    {m.indesirable_par === 'douteux' && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700" title={m.indesirable_raison ?? undefined}>
                        À vérifier
                      </span>
                    )}
                    {m.categorie && (
                      <span className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-600"
                        title={[m.categorie_par && `par ${origineTri(m.categorie_par)}`, m.tri_raison].filter(Boolean).join(' — ') || undefined}>
                        {libelleCategorie(m.categorie)}
                      </span>
                    )}
                    {m.liens?.includes('rdv') && (
                      <span className="text-sky-700" title="Un rendez-vous a été créé depuis ce mail"><CalendarPlus size={12} /></span>
                    )}
                    {m.liens?.includes('tache') && (
                      <span className="text-emerald-700" title="Une tâche a été créée depuis ce mail"><ListPlus size={12} /></span>
                    )}
                    {m.archive?.statut === 'archive' && (
                      <span className="text-sky-700" title="Archivé dans la GED"><Archive size={12} /></span>
                    )}
                    <StatutLigne m={m} />
                  </div>
                </button>
              </li>
            ))}
            {messages.length < total && (
              <li className="p-2 text-center">
                <button type="button" onClick={() => chargerListe(true)} className="text-xs text-blue-600 hover:underline">
                  Afficher plus ({total - messages.length} restant{total - messages.length > 1 ? 's' : ''})
                </button>
              </li>
            )}
          </ul>
        </section>

        <SeparateurVolets zone={zoneVolets} valeur={largeurListe} bornes={VOLET_LISTE} onChange={setLargeurListe}
          libelle="Largeur de la boîte de réception" className="hidden lg:flex" />

        {/* Volet de lecture */}
        <section className={clsx('min-h-0 flex-col lg:flex lg:static lg:z-auto border-gray-200 lg:border lg:rounded-lg bg-white lg:overflow-hidden',
          ouvert ? `flex overflow-y-auto ${VOLET_PLEIN_ECRAN}` : 'hidden')}>
          {ouvert && (
            <BarreRetour libelle="Mes mails" onRetour={() => { setOuvert(null); setLecture(null) }} className="sticky top-0 z-10 lg:hidden" />
          )}
          {!ouvert && (
            <div className="flex-1 flex flex-col items-center justify-center text-sm text-gray-400 gap-2">
              <MailOpen size={28} className="text-gray-300" /> Choisissez un mail pour le lire.
            </div>
          )}
          {courant && (
            <VoletLecture m={courant} l={lecture && lecture.id === ouvert ? lecture : null}
              boite={libelleBoite[courant.compte_id] ?? ''} pouvoirs={pouvoirsBoite(boites.find(b => b.id === courant.compte_id))} enCours={lectureEnCours} erreur={lectureErreur}
              onStatut={poserStatut} onJugement={tout} onTri={surTri} modeAuto={tableau?.traitement_auto?.mode}
              onAnnulerSuite={annulerSuite} onFaireSuite={faireSuite} onDeplace={() => apresDeplacement([courant.id])} enCorbeille={enCorbeille}
              onOuvrirAbonnements={() => { setPiecesOuvert(false); setAbonnementsOuvert(true) }} />
          )}
        </section>
      </div>
      {deplacerSelection && selectionnes.length > 0 && (
        <DeplacerMail mails={selectionnes} onFermer={() => setDeplacerSelection(false)}
          onDeplace={() => apresDeplacement(selectionnes.map(m => m.id))} />
      )}
    </div>
  )
}

/** Volet de lecture : l'en-tête et le statut viennent de la LISTE (toujours là, même si la boîte est
 *  injoignable) ; seul le corps dépend de la lecture sur la boîte. */
function VoletLecture({ m, l, boite, pouvoirs, enCours, erreur, onStatut, onJugement, onTri, modeAuto, onAnnulerSuite, onFaireSuite, onDeplace, enCorbeille,
  onOuvrirAbonnements }: {
  m: MailResume; l: MailLecture | null; boite: string; enCours: boolean; erreur: string | null
  /** Boîte commune, étape 4 : ce que mon droit permet sur la boîte de ce mail. */
  pouvoirs: PouvoirsBoite
  /** Écrire-boîte, étape 6 : ouvrir « Mes abonnements » depuis une suite « se désinscrire » (sortie Internet, à confirmer là). */
  onOuvrirAbonnements?: () => void
  /** Écrire-boîte, étapes 3 et 4 : le mail vient d'être déplacé, mis à la corbeille, restauré ou supprimé (il a quitté la vue). */
  onDeplace: () => void
  /** Étape 4 : le mail est lu depuis la corbeille du serveur (Restaurer / Supprimer définitivement). */
  enCorbeille?: boolean
  /** Mode du traitement automatique (étape 1), pour dire « à blanc » sur la suite prévue. */
  modeAuto?: 'eteint' | 'a_blanc' | 'actif'
  /** Étape 2 : défaire une suite faite par Matothèque ; étape 5 : « Ne rien faire ». */
  onAnnulerSuite: (s: MailSuiteAction) => void
  /** Étape 5 : « Faire quand même » une suite à décider. */
  onFaireSuite: (s: MailSuiteAction) => void
  onStatut: (id: string, s: MailStatut | null) => void
  onJugement: () => void
  onTri: (r: MailResume) => void
}) {
  const c = l?.contenu ?? null
  const toast = useToast()
  // Fenêtre « Répondre » (étapes 16/18) : rédaction par l'IA locale, brouillon dans la boîte, envoi.
  const [rediger, setRediger] = useState<'repondre' | 'tous' | 'transferer' | null>(null)
  // Traitement automatique, étape 4 : le brouillon préparé par Matothèque, ouvert dans la même fenêtre.
  const [brouillon, setBrouillon] = useState<MailBrouillonPrepare | null>(null)
  const ouvrirBrouillon = async (s: MailSuiteAction) => {
    try {
      setBrouillon(await mailApi.brouillonSuite(s.id))
      setRediger('repondre')
    } catch (e) {
      toast.error(extractApiError(e, 'Brouillon introuvable'))
    }
  }
  const fermerRedaction = () => { setRediger(null); setBrouillon(null) }
  // D5c / D6c : RDV ou tâche depuis ce mail (pré-rempli par l'IA locale, enregistré sur clic).
  const [depuis, setDepuis] = useState<QuoiDepuisMail | null>(null)
  // « Rendez-vous » et « Tâche » écrivent dans l'agenda et les tâches : cachés si ces menus sont fermés.
  const agendaOuvert = useModuleOuvert('agenda')
  const tachesOuvertes = useModuleOuvert('taches')
  // Plan mails-ecrire-boite, étape 2 : archiver le mail (.eml) dans la GED.
  const [archiver, setArchiver] = useState(false)
  // Écrire-boîte, étape 3 : « Déplacer vers… » un dossier du serveur.
  const [deplacer, setDeplacer] = useState(false)
  const de = c?.de || (m.expediteur_nom ? `${m.expediteur_nom} <${m.expediteur ?? ''}>` : m.expediteur ?? '')
  const objet = c?.objet ?? m.objet
  return (
    <div className="flex-1 lg:min-h-0 flex flex-col">
      <div className="px-4 py-3 border-b border-gray-100 flex flex-col gap-1">
        <h2 className="text-base font-semibold text-gray-900 break-words">{objet || '(sans objet)'}</h2>
        <div className="text-xs text-gray-600 break-words"><span className="text-gray-400">De :</span> {de}
          <ExpediteurContact email={m.expediteur} nom={m.expediteur_nom} /></div>
        {c?.a && <div className="text-xs text-gray-600 break-words"><span className="text-gray-400">À :</span> {c.a}</div>}
        {c?.cc && <div className="text-xs text-gray-600 break-words"><span className="text-gray-400">Cc :</span> {c.cc}</div>}
        <div className="text-xs text-gray-400">
          {c?.date || (m.date ? new Date(m.date).toLocaleString('fr-FR') : '')}{boite ? ` · ${boite}` : ''}
        </div>
        {!pouvoirs.aMoi && pouvoirs.proprietaire && (
          <div className="text-[11px] text-amber-800 bg-amber-50 border border-amber-100 rounded px-2 py-1 self-start" role="note">
            Boîte de {pouvoirs.proprietaire}, partagée avec vous en {libelleDroit(pouvoirs.droit) || 'lecture'}
            {!pouvoirs.traiter ? ' : vous pouvez lire, pas modifier.' : !pouvoirs.envoyer ? ' : vous pouvez traiter et classer, pas répondre.' : '.'}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-1.5 mt-1">
          {(Object.keys(STATUTS_MAIL) as MailStatut[]).map(s => (
            <button key={s} type="button" disabled={!pouvoirs.traiter} onClick={() => onStatut(m.id, m.statut === s ? null : s)}
              aria-pressed={m.statut === s}
              title={!m.statut && m.statut_propose === s ? 'Proposé — cliquer pour confirmer' : undefined}
              className={clsx('text-xs px-2 py-1 rounded-md border',
                m.statut === s ? `${STATUTS_MAIL[s].cls} border-transparent`
                  : !m.statut && m.statut_propose === s ? 'border-dashed border-sky-400 text-sky-800 bg-sky-50'
                    : 'border-gray-200 text-gray-600 hover:bg-gray-50',
                !pouvoirs.traiter && 'opacity-60 cursor-not-allowed')}>
              {STATUTS_MAIL[s].label}
            </button>
          ))}
          {m.statut && m.statut_par && <span className="text-[11px] text-gray-400">par {m.statut_par}</span>}
          <span className="ml-auto" />
          {pouvoirs.envoyer && (<>
          <button type="button" onClick={() => setRediger('repondre')}
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <Reply size={12} /> Répondre
          </button>
          <button type="button" onClick={() => setRediger('tous')}
            title="Répondre à l'expéditeur et aux autres destinataires (en copie)"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <ReplyAll size={12} /> Répondre à tous
          </button>
          <button type="button" onClick={() => setRediger('transferer')}
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <Forward size={12} /> Transférer
          </button>
          </>)}
          {agendaOuvert && (
          <button type="button" onClick={() => setDepuis('rdv')}
            title="Ajouter à l'agenda le rendez-vous dont parle ce mail (proposé par l'IA locale, à relire)"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <CalendarPlus size={12} /> Rendez-vous
          </button>
          )}
          {tachesOuvertes && (
          <button type="button" onClick={() => setDepuis('tache')}
            title="Ajouter une tâche d'après ce mail (proposée par l'IA locale, à relire)"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <ListPlus size={12} /> Tâche
          </button>
          )}
          {pouvoirs.aMoi && (
          <button type="button" onClick={() => setArchiver(true)}
            title="Garder ce mail dans la GED : le fichier d'origine (.eml) est écrit sur le NAS et indexé, la boîte n'est pas modifiée"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <Archive size={12} /> Archiver dans la GED
          </button>
          )}
          {pouvoirs.traiter && (<>
          <button type="button" onClick={() => setDeplacer(true)}
            title="Déplacer ce mail dans un dossier du serveur (annulable depuis sa suite)"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-700 hover:bg-gray-50">
            <FolderInput size={12} /> Déplacer vers…
          </button>
          {enCorbeille
            ? <BoutonsCorbeille mails={[m]} variante="bouton" definitif={pouvoirs.aMoi} onFait={onDeplace} />
            : <BoutonSupprimer mails={[m]} variante="bouton" onFait={onDeplace} />}
          </>)}
        </div>
      </div>
      {rediger && (
        <FenetreRepondre cible={{ mode: rediger, mail: m, brouillon: rediger === 'repondre' ? brouillon : null }}
          onFermer={fermerRedaction} onEnvoye={onTri} />
      )}
      {depuis && <DepuisMail quoi={depuis} mail={m} onFermer={() => setDepuis(null)} onCree={onJugement} />}
      {archiver && <ArchiverMail mail={m} onFermer={() => setArchiver(false)} onDemande={onJugement} />}
      {deplacer && <DeplacerMail mails={[m]} onFermer={() => setDeplacer(false)} onDeplace={onDeplace} />}
      {pouvoirs.traiter && <BandeauIndesirable m={m} onChange={onJugement} />}
      {pouvoirs.traiter && <TriMail m={m} onStatut={onStatut} onChange={onTri} />}
      {/* Les suites automatiques, l'archive et le rangement des pièces sont des réglages du propriétaire. */}
      <SuitePrevue m={m} mode={modeAuto} onAnnuler={pouvoirs.aMoi ? onAnnulerSuite : undefined}
        onOuvrirBrouillon={pouvoirs.aMoi ? ouvrirBrouillon : undefined} onFaire={pouvoirs.aMoi ? onFaireSuite : undefined}
        onOuvrirAbonnements={pouvoirs.aMoi ? onOuvrirAbonnements : undefined} />
      {pouvoirs.aMoi && <ArchiveDuMail archive={m.archive} onChange={onJugement} />}
      {pouvoirs.aMoi && (m.nb_pj ?? (m.a_pj ? 1 : 0)) > 0 && <PiecesDuMail key={m.id} mailId={m.id} onChange={onJugement} />}
      {enCours && (
        <div className="flex-1 flex items-center justify-center text-sm text-gray-400 gap-2">
          <Loader2 size={16} className="animate-spin" /> Lecture sur la boîte…
        </div>
      )}
      {erreur && !enCours && (
        <p className="m-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md p-3">{erreur}</p>
      )}
      {c && <CorpsMail c={c} />}
    </div>
  )
}

/** Étiquette de statut d'une ligne : le statut posé (« Traité · Camille »), sinon le PROPOSÉ, en pointillés. */
function StatutLigne({ m }: { m: MailResume }) {
  const a = statutAffiche(m)
  if (!a) return null
  return a.propose ? (
    <span className={clsx('px-1.5 py-0.5 rounded border border-dashed border-current', STATUTS_MAIL[a.statut].cls)}
      title={`Proposé par ${origineTri(m.categorie_par) || 'le tri'} — à confirmer`}>
      {STATUTS_MAIL[a.statut].label} ?
    </span>
  ) : (
    <span className={clsx('px-1.5 py-0.5 rounded', STATUTS_MAIL[a.statut].cls)}>{libelleStatut(a.statut, m.statut_par)}</span>
  )
}

function CorpsMail({ c }: { c: MailLecture['contenu'] }) {
  return (
    <>
      <p className="px-4 py-1 text-[11px] text-gray-400 flex items-center gap-1 border-b border-gray-50">
        <ShieldCheck size={11} className="text-emerald-500" /> Affichage protégé : aucun script, aucune image distante
        {c.images_bloquees > 0 && ` (${c.images_bloquees} image${c.images_bloquees > 1 ? 's' : ''} bloquée${c.images_bloquees > 1 ? 's' : ''})`}.
      </p>
      {c.html ? (
        // sandbox SANS allow-scripts ni allow-same-origin : le mail ne peut rien exécuter ni lire la page.
        <iframe title="Contenu du mail" srcDoc={c.html} sandbox="allow-popups allow-popups-to-escape-sandbox"
          referrerPolicy="no-referrer" className="flex-1 min-h-[70vh] lg:min-h-[240px] w-full border-0" />
      ) : (
        <p className="p-4 text-sm text-gray-400">Ce mail n'a pas de contenu lisible.</p>
      )}
      {c.pieces.length > 0 && (
        <div className="px-4 py-2 border-t border-gray-100 flex flex-wrap gap-2">
          {c.pieces.map((p, i) => (
            <span key={`${p.nom}-${i}`} className="flex items-center gap-1 text-xs px-2 py-1 rounded-md bg-gray-50 border border-gray-200 text-gray-600">
              <Paperclip size={11} /> {p.nom} <span className="text-gray-400">{formatOctets(p.taille, { absent: '' })}</span>
            </span>
          ))}
        </div>
      )}
    </>
  )
}
