/**
 * Page Dossier thématique — la page dynamique d'un sujet de veille.
 * Ressources groupées dans l'ordre du dossier (le groupe porte une progression, pas
 * un classement), filtrables par type / langue / favoris / recherche plein texte.
 * Le filtrage est CLIENT : un dossier tient dans la centaine d'entrées, inutile de
 * faire un aller-retour réseau par clic. Backend : /api/dossiers/{slug}.
 */
import { useEffect, useMemo, useRef, useState, type DragEvent as RDragEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft, Baby, BookOpen, CalendarDays, Cast, Check, CheckCircle2, ChevronDown, Clapperboard, Copy,
  Download,
  ExternalLink,
  Film, FlaskConical, FolderInput, FolderTree, GripVertical, Library, Link as LinkIcon, Newspaper,
  Pencil, Plus, Podcast, Radio, ScrollText, Search, Sparkles, Star, Trash2, Tv, Upload, Users, X,
  Video, Youtube,
} from 'lucide-react'
import { clsx } from 'clsx'
import { dossiersApi, type CibleDeplacement, type DossierDetail, type Ressource, type RessourceInput } from '../api'
import { useToast } from '../components/common/Toast'
import LoadingSpinner from '../components/common/LoadingSpinner'
import DiffuserPodcast from '../components/dossiers/DiffuserPodcast'
import PlanningMensuel from '../components/dossiers/PlanningMensuel'
import EmploiDomicile from '../components/dossiers/EmploiDomicile'
import VeillePanel from '../components/dossiers/VeillePanel'
import { copierTexte } from '../utils/clipboard'
import { signalerDossiersMaj } from '../utils/evenements'
import { confirmerTexte, saisirTexte } from '../components/common/Confirmation'
import { refusEnvoiIa } from '../utils/gardeEnvoiIa'
import { useIaDestinationStore } from '../stores/iaDestinationStore'
import { useAuthStore } from '../stores/authStore'
import { estAdmin } from '../utils/acces'
import { detailServeur } from '../utils/iaDestination'
import {
  estGlisseSection, libelleAnalyse, lireDestination, memoriserDestination, messageImport,
  questionDeplacerSection, titreARenommer, TITRE_MAX, TYPE_GLISSE_SECTION,
} from '../utils/dossierSections'

/** Valeur de la liste « Ranger dans » qui ouvre la création d'un sous-dossier. */
const NOUVEAU_SOUS_DOSSIER = '__nouveau__'

/** Libellé + icône par type. Un type inconnu (ajouté côté backend) retombe sur « lien ». */
const TYPE_META: Record<string, { label: string; Icon: typeof Podcast }> = {
  podcast: { label: 'Podcast', Icon: Podcast },
  chaine: { label: 'Chaîne', Icon: Youtube },
  video: { label: 'Vidéo', Icon: Video },
  documentaire: { label: 'Documentaire', Icon: Clapperboard },
  emission: { label: 'Émission', Icon: Tv },
  film: { label: 'Film', Icon: Film },
  serie: { label: 'Série', Icon: Tv },
  livre: { label: 'Livre', Icon: BookOpen },
  bd: { label: 'BD', Icon: BookOpen },
  article: { label: 'Article', Icon: Newspaper },
  etude: { label: 'Étude', Icon: FlaskConical },
  rapport: { label: 'Rapport', Icon: ScrollText },
  association: { label: 'Association', Icon: Users },
  prompt: { label: 'Prompt IA', Icon: Sparkles },
}
const meta = (type: string) => TYPE_META[type] ?? { label: type, Icon: LinkIcon }

/**
 * Destination cliquable d'une ressource : son URL si elle existe, sinon une recherche CIBLÉE selon
 * le type — Babelio pour un livre (description/résumé), Allociné pour un film (synopsis), YouTube
 * pour une chaîne, Google Scholar pour une étude… AUCUNE URL inventée : c'est une recherche.
 */
function lienSource(r: { url?: string | null; titre: string; auteur?: string | null; type: string }): string {
  if (r.url) return r.url
  const q = encodeURIComponent(`${r.titre} ${r.auteur ?? ''}`.trim())
  switch (r.type) {
    case 'livre': case 'bd': return `https://www.babelio.com/resultats.php?Recherche=${q}`
    case 'film': case 'documentaire': case 'emission': case 'serie': return `https://www.allocine.fr/rechercher/?q=${q}`
    case 'chaine': case 'video': return `https://www.youtube.com/results?search_query=${q}`
    // Un podcast tombait sur une recherche Google — la destination la moins utile possible :
    // on cherche à ÉCOUTER, pas à lire des pages. Deezer ouvre directement sur des émissions
    // jouables. Le vrai correctif reste de stocker l'URL réelle : 17 des 25 podcasts du dossier
    // n'en ont pas, et tant qu'elle manque, ce lien reste une recherche, pas « le site ».
    case 'podcast': return `https://www.deezer.com/search/${q}`
    case 'etude': case 'rapport': return `https://scholar.google.com/scholar?q=${q}`
    default: return `https://duckduckgo.com/?q=${q}`
  }
}

const RESSOURCE_VIDE: RessourceInput = {
  titre: '', auteur: '', type: 'article', url: '', langue: 'fr', groupe: '', note: '', contenu: '',
}

const CSV_COLS = ['titre', 'auteur', 'type', 'url', 'note', 'groupe', 'tags'] as const

/** Sérialise des ressources en CSV (guillemets doublés, tags séparés par « | »). */
function toCSV(rows: RessourceInput[]): string {
  const esc = (v: string) => `"${(v ?? '').replace(/"/g, '""')}"`
  const ligne = (r: RessourceInput) => [
    r.titre, r.auteur ?? '', r.type ?? 'article', r.url ?? '', r.note ?? '', r.groupe ?? '', (r.tags ?? []).join('|'),
  ].map(v => esc(String(v))).join(',')
  return [CSV_COLS.join(','), ...rows.map(ligne)].join('\r\n')
}

/** Parse un CSV (guillemets, virgules et retours dans les champs). 1re ligne = en-têtes. */
function parseCSV(texte: string): RessourceInput[] {
  const rows: string[][] = []
  let cur: string[] = [], champ = '', dansGuil = false
  const s = texte.replace(/\r\n/g, '\n')
  for (let i = 0; i < s.length; i++) {
    const c = s[i]
    if (dansGuil) {
      if (c === '"') { if (s[i + 1] === '"') { champ += '"'; i++ } else dansGuil = false }
      else champ += c
    } else if (c === '"') dansGuil = true
    else if (c === ',') { cur.push(champ); champ = '' }
    else if (c === '\n') { cur.push(champ); rows.push(cur); cur = []; champ = '' }
    else champ += c
  }
  if (champ !== '' || cur.length) { cur.push(champ); rows.push(cur) }
  if (rows.length < 2) return []
  const head = rows[0].map(h => h.trim().toLowerCase())
  const at = (r: string[], n: string) => (head.includes(n) ? (r[head.indexOf(n)] ?? '') : '').trim()
  const out: RessourceInput[] = []
  for (const r of rows.slice(1)) {
    const titre = at(r, 'titre')
    if (!titre) continue
    out.push({
      titre, auteur: at(r, 'auteur') || undefined, type: at(r, 'type') || 'article',
      url: at(r, 'url') || undefined, note: at(r, 'note') || undefined, groupe: at(r, 'groupe') || undefined,
      tags: at(r, 'tags').split('|').map(t => t.trim()).filter(Boolean), langue: 'fr',
    })
  }
  return out
}

/**
 * Texte long d'une ressource (prompt à copier, extrait, mode d'emploi).
 * Replié par défaut : sinon un seul prompt de 40 lignes noie la liste. La copie passe
 * par `copierTexte` — `navigator.clipboard` est ABSENT quand l'app est servie en HTTP.
 */
function BlocContenu({ texte }: { texte: string }) {
  const [ouvert, setOuvert] = useState(false)
  const [copie, setCopie] = useState(false)

  const copier = async () => {
    const ok = await copierTexte(texte)
    if (!ok) return
    setCopie(true)
    setTimeout(() => setCopie(false), 1800)
  }

  const lignes = texte.split('\n').length

  return (
    <div className="mt-2 border border-gray-200 rounded-md overflow-hidden">
      <div className="flex items-center gap-2 px-2.5 py-1.5 bg-gray-50">
        <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert}
          className="flex items-center gap-1.5 text-xs text-gray-600 hover:text-gray-800">
          <ChevronDown size={13} className={clsx('transition-transform', !ouvert && '-rotate-90')} />
          {ouvert ? 'Masquer le texte' : `Voir le texte complet (${lignes} lignes)`}
        </button>
        <button type="button" onClick={copier} title="Copier le texte intégral"
          className="ml-auto flex items-center gap-1 px-2 py-0.5 text-xs text-blue-600 border border-blue-200 rounded hover:bg-blue-50">
          {copie ? <Check size={12} /> : <Copy size={12} />} {copie ? 'Copié' : 'Copier'}
        </button>
      </div>
      {ouvert && (
        <pre className="px-3 py-2.5 text-xs leading-relaxed text-gray-700 whitespace-pre-wrap break-words max-h-96 overflow-y-auto bg-white font-mono">
          {texte}
        </pre>
      )}
    </div>
  )
}

/** Édition en ligne d'un nom de dossier : Entrée valide, Échap annule. Le slug ne change jamais. */
function ChampRenommer({ valeur, onChange, onValider, onAnnuler, grand = false }: {
  valeur: string; onChange: (t: string) => void; onValider: () => void; onAnnuler: () => void; grand?: boolean
}) {
  return (
    <form onSubmit={e => { e.preventDefault(); onValider() }} className="flex items-center gap-1.5">
      <input autoFocus value={valeur} maxLength={TITRE_MAX} onChange={e => onChange(e.target.value)}
        onKeyDown={e => { if (e.key === 'Escape') { e.preventDefault(); onAnnuler() } }}
        aria-label="Nouveau nom du dossier"
        className={clsx('flex-1 min-w-0 border border-blue-300 rounded-md px-2 py-1 focus:outline-none focus:ring-2 focus:ring-blue-200',
          grand ? 'text-xl font-semibold text-gray-900' : 'text-sm')} />
      <button type="submit" title="Enregistrer le nom" aria-label="Enregistrer le nom"
        className="p-1.5 rounded-md text-white bg-blue-600 hover:bg-blue-700"><Check size={14} /></button>
      <button type="button" onClick={onAnnuler} title="Annuler" aria-label="Annuler"
        className="p-1.5 rounded-md text-gray-500 hover:bg-gray-100"><X size={14} /></button>
    </form>
  )
}

const ONGLET_EMPLOI: Record<string, string> = {
  assmat: 'Nounou',
  garde_domicile: 'Garde à domicile',
  aide_domicile: 'Aide à domicile',
  autre_sap: 'Service à la personne',
}

export default function DossierDetailPage() {
  const { slug = '' } = useParams()
  const toast = useToast()
  const [dossier, setDossier] = useState<DossierDetail | null>(null)
  const [loading, setLoading] = useState(true)
  // Ressources (ce qu'on lit) et planning (ce qu'on fait) répondent à deux questions
  // différentes : deux onglets plutôt qu'une page qui empile les deux.
  // `?onglet=planning` : le lien d'une alerte d'échéance (cloche) ouvre directement le planning.
  const [params] = useSearchParams()
  const [onglet, setOnglet] = useState<'ressources' | 'planning' | 'emploi'>(
    () => (params.get('onglet') === 'planning' ? 'planning' : 'ressources'))
  // Déjà sur la page quand on clique l'alerte : l'état initial ne rejoue pas, l'adresse si.
  useEffect(() => { if (params.get('onglet') === 'planning') setOnglet('planning') }, [params])

  // Filtres (client)
  const [recherche, setRecherche] = useState('')
  const [typeFiltre, setTypeFiltre] = useState<string | null>(null)
  const [langueFiltre, setLangueFiltre] = useState<string | null>(null)
  const [favorisSeuls, setFavorisSeuls] = useState(false)
  const [voirArchivees, setVoirArchivees] = useState(false)

  // Édition
  const [ajout, setAjout] = useState(false)
  const [form, setForm] = useState<RessourceInput>(RESSOURCE_VIDE)
  const [editionId, setEditionId] = useState<string | null>(null)

  // Sous-dossiers (hiérarchie)
  const [ajoutSous, setAjoutSous] = useState(false)
  const [sousTitre, setSousTitre] = useState('')

  // Import IA / CSV
  const [importOuvert, setImportOuvert] = useState(false)
  const [importTexte, setImportTexte] = useState('')
  const [apercu, setApercu] = useState<RessourceInput[] | null>(null)
  const [sel, setSel] = useState<Set<number>>(new Set())
  const [importBusy, setImportBusy] = useState(false)
  // Analyse : suit le bouton IA LOCAL / IA GECO (le serveur décide ; seul l'admin part chez GECO).
  const iaDestination = useIaDestinationStore(s => s.destination)
  const admin = useAuthStore(s => estAdmin(s))
  const analyse = libelleAnalyse(iaDestination, admin)

  // Où ranger les NOUVELLES entrées (import + « Ajouter une ressource ») : ce dossier ou un autre de la
  // famille, typiquement un sous-dossier thématique. Mémorisé par dossier.
  const [destination, setDestination] = useState<string>(slug)

  // Renommer (le dossier ouvert, ou un sous-dossier depuis sa carte) : slug du dossier en cours d'édition.
  const [renomme, setRenomme] = useState<{ slug: string; titre: string } | null>(null)

  // Déplacer une SECTION entière : menu ouvert pour cette section, ou section en cours de glissé.
  const [deplaceGroupe, setDeplaceGroupe] = useState<string | null>(null)
  const [dragGroupe, setDragGroupe] = useState<string | null>(null)

  // Sections pliables — repliées par défaut à l'ouverture d'un dossier.
  const [replie, setReplie] = useState<Set<string>>(new Set())
  const initReplie = useRef<string | null>(null)
  const basculerSection = (g: string) => setReplie(s => { const n = new Set(s); n.has(g) ? n.delete(g) : n.add(g); return n })

  // ── Résumé IA : persisté en base, éditable, enregistré tout seul ───────────
  // Les propositions vivaient uniquement en mémoire du navigateur : un rechargement les
  // effaçait, et il fallait refaire tourner le modèle pour retrouver un texte déjà lu.
  // Elles sont maintenant dans `ressource.resume_ia`, et l'édition s'enregistre seule.
  const [diffuseId, setDiffuseId] = useState<string | null>(null)
  const [resumeEnCours, setResumeEnCours] = useState<string | null>(null)
  const [resumes, setResumes] = useState<Record<string, string>>({})
  const [etatResume, setEtatResume] = useState<Record<string, 'saisie' | 'enregistre' | 'echec'>>({})
  const minuteries = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // Les résumés déjà en base repeuplent l'affichage à chaque chargement du dossier.
  useEffect(() => {
    if (!dossier) return
    const depuisBase: Record<string, string> = {}
    for (const r of dossier.ressources) if (r.resume_ia) depuisBase[r.id] = r.resume_ia
    setResumes(rs => ({ ...depuisBase, ...rs }))
  }, [dossier])

  const fermerResume = async (id: string) => {
    setResumes(rs => { const n = { ...rs }; delete n[id]; return n })
    setEtatResume(e => { const n = { ...e }; delete n[id]; return n })
    // Supprimer la proposition la retire AUSSI de la base : sinon elle reviendrait au
    // rechargement suivant, et « ignorer » ne voudrait plus rien dire.
    try { await dossiersApi.updateRessource(id, { resume_ia: null }) } catch { /* sans gravité */ }
  }

  const genererResume = async (r: Ressource) => {
    setResumeEnCours(r.id)
    try {
      const { resume } = await dossiersApi.resumerRessource(r.id)
      setResumes(rs => ({ ...rs, [r.id]: resume }))
      setEtatResume(e => ({ ...e, [r.id]: 'enregistre' }))   // le backend l'a déjà persisté
    } catch { toast.error('Résumé impossible (IA locale injoignable ?).') } finally { setResumeEnCours(null) }
  }

  /** Saisie : on affiche immédiatement, on enregistre 800 ms après la dernière frappe. */
  const majResume = (id: string, texte: string) => {
    setResumes(rs => ({ ...rs, [id]: texte }))
    setEtatResume(e => ({ ...e, [id]: 'saisie' }))
    clearTimeout(minuteries.current[id])
    minuteries.current[id] = setTimeout(async () => {
      try {
        await dossiersApi.updateRessource(id, { resume_ia: texte })
        setEtatResume(e => ({ ...e, [id]: 'enregistre' }))
      } catch {
        setEtatResume(e => ({ ...e, [id]: 'echec' }))
      }
    }, 800)
  }

  // Une frappe en cours ne doit pas être perdue si l'on quitte la page.
  useEffect(() => () => { Object.values(minuteries.current).forEach(clearTimeout) }, [])

  const enregistrerResume = async (r: Ressource) => {
    const texte = resumes[r.id]
    if (!texte) return
    try {
      // Promouvoir en note ET retirer la proposition : elle a joué son rôle.
      await dossiersApi.updateRessource(r.id, { note: texte, resume_ia: null })
      setResumes(rs => { const n = { ...rs }; delete n[r.id]; return n })
      toast.success('Résumé enregistré dans la note.')
      charger()
    } catch { toast.error('Enregistrement impossible.') }
  }

  // Déplacement d'une ressource (ou d'une section) vers un autre dossier de la famille.
  const [cibles, setCibles] = useState<CibleDeplacement[]>([])
  const [deplaceId, setDeplaceId] = useState<string | null>(null)
  const chargerCibles = () => {
    if (slug) dossiersApi.ciblesDeplacement(slug).then(setCibles).catch(() => setCibles([]))
  }
  useEffect(() => { chargerCibles() }, [slug])
  // Destination des nouvelles entrées : relue à chaque dossier ouvert, tant qu'elle existe encore.
  useEffect(() => { setDestination(lireDestination(slug, cibles.map(c => c.slug))) }, [slug, cibles])
  const titreDe = (s: string) => (s === slug ? dossier?.titre : cibles.find(c => c.slug === s)?.titre) ?? s

  // Glisser-déposer : la carte (ou la section) en cours de drag + le dossier survolé (cible).
  const [dragRid, setDragRid] = useState<string | null>(null)
  const [dropCible, setDropCible] = useState<string | null>(null)
  const glisseEnCours = Boolean(dragRid || dragGroupe)

  const moveTo = async (rid: string, cibleSlug: string) => {
    setDeplaceId(null); setDropCible(null); setDragRid(null)
    try {
      await dossiersApi.moveRessource(rid, cibleSlug)
      const cible = cibles.find(c => c.slug === cibleSlug)
      toast.success(`Déplacé vers « ${cible?.titre ?? 'destination'} »`)
      charger()
    } catch { toast.error('Déplacement impossible.') }
  }

  // Déplace TOUTE une section (archivées comprises), après confirmation.
  const deplacerSection = async (groupe: string, cibleSlug: string) => {
    setDeplaceGroupe(null); setDropCible(null); setDragGroupe(null)
    if (!dossier || !cibleSlug) return
    const nb = dossier.ressources.filter(r => (r.groupe?.trim() || 'Sans groupe') === groupe).length
    if (!await confirmerTexte(questionDeplacerSection(groupe, nb, titreDe(cibleSlug)), 'Déplacer')) return
    try {
      const r = await dossiersApi.moveGroupe(dossier.slug, groupe, cibleSlug)
      toast.success(`Section « ${r.groupe} » déplacée vers « ${r.destination.titre} » (${r.deplacees} ressource${r.deplacees > 1 ? 's' : ''})`)
      charger()
      signalerDossiersMaj()
    } catch { toast.error('Déplacement de la section impossible.') }
  }

  // Handlers de dépôt réutilisables (sous-dossiers + parent du fil d'Ariane) : une ressource OU une section.
  const dropProps = (cibleSlug: string) => ({
    onDragOver: (e: RDragEvent) => {
      if (dragRid || dragGroupe || estGlisseSection(e.dataTransfer.types)) { e.preventDefault(); setDropCible(cibleSlug) }
    },
    onDragLeave: () => setDropCible(c => (c === cibleSlug ? null : c)),
    onDrop: (e: RDragEvent) => {
      e.preventDefault()
      const groupe = e.dataTransfer.getData(TYPE_GLISSE_SECTION) || dragGroupe
      if (groupe) { deplacerSection(groupe, cibleSlug); return }
      const rid = e.dataTransfer.getData('text/plain') || dragRid
      if (rid) moveTo(rid, cibleSlug)
    },
  })

  const charger = () => {
    setLoading(true)
    dossiersApi.get(slug)
      .then(setDossier)
      .catch(() => toast.error('Dossier introuvable'))
      .finally(() => setLoading(false))
  }
  useEffect(() => { charger() }, [slug])

  const poserApercu = (rs: RessourceInput[]) => { setApercu(rs); setSel(new Set(rs.map((_, i) => i))) }

  const analyserIA = async () => {
    if (!importTexte.trim()) return
    // Relit la destination de l'IA juste avant : rien ne part chez GECO sans que l'écran l'ait annoncé.
    const refus = await refusEnvoiIa()
    if (refus) { toast.error(refus); return }
    setImportBusy(true)
    try {
      const r = await dossiersApi.parseImport(importTexte)
      poserApercu(r.ressources)
      if (r.ressources.length === 0) toast.error('Aucune ressource détectée dans le texte collé.')
    } catch (e) {
      toast.error(detailServeur(e) ?? `Analyse impossible (${analyse.internet ? 'IA GECO' : 'IA locale'} injoignable ?).`)
    } finally { setImportBusy(false) }
  }

  const importerCSV = async (file: File) => {
    try {
      const rs = parseCSV(await file.text())
      if (rs.length === 0) { toast.error('CSV vide ou en-têtes manquantes (titre, type, url…).'); return }
      poserApercu(rs)
    } catch { toast.error('Lecture du CSV impossible.') }
  }

  const exporterCSV = () => {
    if (!dossier) return
    const rows: RessourceInput[] = dossier.ressources.map(r => ({
      titre: r.titre, auteur: r.auteur, type: r.type, url: r.url, note: r.note, groupe: r.groupe, tags: r.tags,
    }))
    const blob = new Blob(['﻿' + toCSV(rows)], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = `${dossier.slug}.csv`; a.click()
    URL.revokeObjectURL(url)
  }

  const ajouterSelection = async () => {
    if (!apercu || !dossier) return
    const choisies = apercu.filter((_, i) => sel.has(i))
    if (choisies.length === 0) { toast.error('Coche au moins une ressource.'); return }
    setImportBusy(true)
    try {
      const vers = destination !== dossier.slug ? destination : undefined
      const r = await dossiersApi.importRessources(dossier.slug, choisies, vers)
      toast.success(messageImport(r, r.destination))
      setImportOuvert(false); setImportTexte(''); setApercu(null); setSel(new Set())
      charger()
      if (vers) signalerDossiersMaj()   // les compteurs du sous-dossier changent dans la barre latérale
    } catch { toast.error('Ajout impossible.') } finally { setImportBusy(false) }
  }

  // Choix « Ranger dans » : un dossier de la famille, ou la création d'un sous-dossier à la volée.
  const choisirDestination = async (valeur: string) => {
    if (valeur !== NOUVEAU_SOUS_DOSSIER) { setDestination(valeur); memoriserDestination(slug, valeur); return }
    if (!dossier) return
    const titre = (await saisirTexte('Nom du nouveau sous-dossier (ex. « Langue des signes ») :'))?.trim()
    if (!titre) return
    try {
      const cree = await dossiersApi.create({ titre, parent: dossier.slug })
      setCibles(cs => [...cs, { id: cree.id, titre: cree.titre, slug: cree.slug, profondeur: 1 }])
      setDestination(cree.slug); memoriserDestination(slug, cree.slug)
      toast.success(`Sous-dossier « ${cree.titre} » créé : les nouvelles entrées y iront.`)
      charger(); chargerCibles()
      signalerDossiersMaj()
    } catch { toast.error('Création impossible (un dossier utilise peut-être déjà ce nom).') }
  }

  const creerSousDossier = async () => {
    const t = sousTitre.trim()
    if (!t || !dossier) return
    try {
      await dossiersApi.create({ titre: t, parent: dossier.slug })
      setSousTitre(''); setAjoutSous(false)
      toast.success('Sous-dossier créé')
      charger(); chargerCibles()
      signalerDossiersMaj()   // la barre latérale affiche la même arborescence
    } catch { toast.error('Création impossible (un dossier utilise peut-être déjà ce nom).') }
  }

  // Renommer un dossier (le titre seulement : le slug, donc l'adresse et les liens, ne change pas).
  const validerRenommage = async () => {
    if (!renomme) return
    const actuel = renomme.slug === slug ? dossier?.titre
      : dossier?.sous_dossiers.find(s => s.slug === renomme.slug)?.titre
    const titre = titreARenommer(renomme.titre, actuel ?? '')
    if (titre === null) {
      if (!renomme.titre.trim()) { toast.error('Le nom ne peut pas être vide.'); return }
      setRenomme(null); return   // inchangé
    }
    try {
      await dossiersApi.update(renomme.slug, { titre })
      setRenomme(null)
      toast.success(`Renommé en « ${titre} »`)
      charger(); chargerCibles()
      signalerDossiersMaj()
    } catch { toast.error('Renommage impossible.') }
  }

  // Compteurs par type, calculés sur les ressources visibles hors filtre de type :
  // les chiffres des puces restent cohérents avec la recherche en cours.
  const base = useMemo(() => {
    if (!dossier) return []
    const q = recherche.trim().toLowerCase()
    return dossier.ressources.filter(r => {
      if (!voirArchivees && !r.active) return false
      if (favorisSeuls && !r.favori) return false
      if (langueFiltre && r.langue !== langueFiltre) return false
      if (!q) return true
      return [r.titre, r.auteur, r.note, r.contenu, r.groupe, ...(r.tags || [])]
        .filter(Boolean).join(' ').toLowerCase().includes(q)
    })
  }, [dossier, recherche, langueFiltre, favorisSeuls, voirArchivees])

  const comptesParType = useMemo(() => {
    const c: Record<string, number> = {}
    for (const r of base) c[r.type] = (c[r.type] ?? 0) + 1
    return c
  }, [base])

  const visibles = useMemo(
    () => (typeFiltre ? base.filter(r => r.type === typeFiltre) : base),
    [base, typeFiltre],
  )

  // Groupes dans l'ordre du dossier, vides retirés (un filtre ne doit pas laisser de titre orphelin).
  const sections = useMemo(() => {
    if (!dossier) return []
    return dossier.groupes
      .map(g => ({ groupe: g, items: visibles.filter(r => (r.groupe || 'Sans groupe') === g) }))
      .filter(s => s.items.length > 0)
  }, [dossier, visibles])

  // Un filtre actif force l'ouverture (sinon un clic sur tag « ouvrirait » une section restée pliée).
  const filtreActif = !!(recherche.trim() || typeFiltre || langueFiltre || favorisSeuls)
  const estOuvert = (g: string) => filtreActif || !replie.has(g)

  // À l'ouverture d'un dossier : toutes les sections repliées par défaut.
  useEffect(() => {
    if (dossier && initReplie.current !== dossier.id) {
      initReplie.current = dossier.id
      setReplie(new Set(dossier.groupes))
    }
  }, [dossier])

  // Ressources sans lien : c'est ce que le bouton « Compléter » va faire chercher. Les
  // ressources purement textuelles (prompts IA) n'ont pas vocation à en avoir une.
  const sansUrl = useMemo(
    () => (dossier?.ressources ?? []).filter(r => !r.url && r.active && r.type !== 'prompt'),
    [dossier],
  )

  const langues = useMemo(
    () => Array.from(new Set((dossier?.ressources ?? []).map(r => r.langue))).sort(),
    [dossier],
  )

  const filtresActifs = Boolean(recherche || typeFiltre || langueFiltre || favorisSeuls)
  const reinitialiser = () => {
    setRecherche(''); setTypeFiltre(null); setLangueFiltre(null); setFavorisSeuls(false)
  }

  // ── Actions ────────────────────────────────────────────────────────────────
  const enregistrer = async () => {
    if (!form.titre?.trim()) return
    const payload: RessourceInput = {
      ...form,
      titre: form.titre.trim(),
      auteur: form.auteur?.trim() || null,
      url: form.url?.trim() || null,
      groupe: form.groupe?.trim() || null,
      note: form.note?.trim() || null,
      contenu: form.contenu?.trim() || null,
      flux_url: form.flux_url?.trim() || null,
    }
    try {
      if (editionId) {
        await dossiersApi.updateRessource(editionId, payload)
        toast.success('Ressource modifiée')
      } else {
        // Nouvelle ressource : dans le dossier choisi par « Ranger dans » (ce dossier par défaut).
        await dossiersApi.addRessource(destination, payload)
        toast.success(destination === slug ? 'Ressource ajoutée' : `Ressource ajoutée dans « ${titreDe(destination)} »`)
      }
      setAjout(false); setEditionId(null); setForm(RESSOURCE_VIDE)
      charger()
    } catch { toast.error('Enregistrement impossible') }
  }

  const editer = (r: Ressource) => {
    setEditionId(r.id)
    setForm({
      titre: r.titre, auteur: r.auteur ?? '', type: r.type, url: r.url ?? '',
      langue: r.langue, groupe: r.groupe ?? '', note: r.note ?? '', contenu: r.contenu ?? '',
      flux_url: r.flux_url ?? '',
      tags: r.tags, favori: r.favori, active: r.active,
    })
    setAjout(true)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const basculerFavori = async (r: Ressource) => {
    try {
      await dossiersApi.updateRessource(r.id, { favori: !r.favori })
      setDossier(d => d && {
        ...d, ressources: d.ressources.map(x => x.id === r.id ? { ...x, favori: !r.favori } : x),
      })
    } catch { toast.error('Modification impossible') }
  }

  const supprimer = async (r: Ressource) => {
    if (!await confirmerTexte(`Retirer « ${r.titre} » du dossier ?`)) return
    try {
      await dossiersApi.removeRessource(r.id)
      toast.success('Ressource retirée')
      charger()
    } catch { toast.error('Suppression échouée') }
  }

  if (loading) return <LoadingSpinner label="Chargement du dossier…" className="py-16 justify-center" />
  if (!dossier) {
    return (
      <div className="h-full flex flex-col items-center justify-center gap-3 text-gray-300">
        <Library size={48} strokeWidth={1} />
        <p className="text-sm">Ce dossier n'existe pas.</p>
        <Link to="/dossiers" className="text-sm text-blue-600">Retour aux dossiers</Link>
      </div>
    )
  }

  // Capacité « emploi à domicile » déclarée par CE dossier, s'il en a une.
  const emploi = dossier.modules?.['emploi-domicile']

  // « Ranger dans » : où vont les NOUVELLES entrées (import et ajout). Choix mémorisé pour ce dossier.
  const selecteurDestination = (
    <div className="flex items-center gap-2 flex-wrap text-xs">
      <label htmlFor="ranger-dans" className="flex items-center gap-1.5 font-medium text-gray-600">
        <FolderInput size={13} className="text-emerald-600" /> Ranger les nouvelles entrées dans :
      </label>
      <select id="ranger-dans" value={destination} onChange={e => choisirDestination(e.target.value)}
        className={clsx('border rounded-md px-2 py-1 bg-white max-w-full',
          destination !== dossier.slug ? 'border-emerald-300 text-emerald-800' : 'border-gray-200 text-gray-700')}>
        <option value={dossier.slug}>Ce dossier — {dossier.titre}</option>
        {cibles.map(c => (
          <option key={c.id} value={c.slug}>
            {' '.repeat(c.profondeur * 2)}{c.profondeur > 0 ? '└ ' : ''}{c.titre}
          </option>
        ))}
        <option value={NOUVEAU_SOUS_DOSSIER}>+ Nouveau sous-dossier…</option>
      </select>
    </div>
  )

  return (
    <div className="h-full overflow-y-auto bg-gray-50">
      {/* Large comme les Paramètres (max-w-7xl) : la page porte des GRILLES (ressources,
          sous-dossiers, jalons), pas un texte suivi. En 4xl, un écran 1080p laissait
          500 px de vide de chaque côté et empilait tout en hauteur. La description, elle,
          garde sa largeur de lecture (max-w-3xl plus bas) — une ligne de 1200 px se lit mal. */}
      <div className="max-w-7xl mx-auto p-4 md:p-6 space-y-5">

        {/* En-tête + fil d'Ariane (remonte au parent si sous-dossier) */}
        <header className="space-y-2">
          <div className="flex items-center gap-1.5 text-xs text-gray-500">
            <Link to="/dossiers" className="inline-flex items-center gap-1.5 hover:text-gray-700">
              <ArrowLeft size={13} /> Dossiers thématiques
            </Link>
            {dossier.parent && (
              <>
                <span className="text-gray-300">/</span>
                <Link to={`/dossiers/${dossier.parent.slug}`} {...dropProps(dossier.parent.slug)}
                  className={clsx('hover:text-gray-700 rounded px-1',
                    dropCible === dossier.parent.slug ? 'ring-2 ring-emerald-300 bg-emerald-50 text-emerald-700'
                      : glisseEnCours ? 'bg-emerald-50/40' : '')}>
                  {glisseEnCours ? `↰ ${dossier.parent.titre}` : dossier.parent.titre}</Link>
              </>
            )}
          </div>
          {renomme?.slug === dossier.slug ? (
            <ChampRenommer valeur={renomme.titre} grand
              onChange={t => setRenomme({ slug: dossier.slug, titre: t })}
              onValider={validerRenommage} onAnnuler={() => setRenomme(null)} />
          ) : (
            <div className="flex items-center gap-2 group/titre">
              <h1 className="text-xl font-semibold text-gray-900">{dossier.titre}</h1>
              <button type="button" onClick={() => setRenomme({ slug: dossier.slug, titre: dossier.titre })}
                title="Renommer ce dossier (son adresse ne change pas)" aria-label="Renommer ce dossier"
                className="p-1 rounded text-gray-300 hover:text-blue-600 hover:bg-gray-100 md:opacity-0 md:group-hover/titre:opacity-100 focus:opacity-100">
                <Pencil size={15} />
              </button>
            </div>
          )}
          {dossier.description && (
            <p className="text-sm text-gray-500 max-w-3xl leading-relaxed">{dossier.description}</p>
          )}
          <p className="text-xs text-gray-400">
            {dossier.nb_ressources} ressource{dossier.nb_ressources > 1 ? 's' : ''} ·{' '}
            {dossier.groupes.length} section{dossier.groupes.length > 1 ? 's' : ''}
            {dossier.sous_dossiers.length > 0 && <> · {dossier.sous_dossiers.length} sous-dossier{dossier.sous_dossiers.length > 1 ? 's' : ''}</>}
          </p>
        </header>

        {/* Onglets. Le troisième n'existe que si le dossier DÉCLARE la capacité
            `emploi-domicile` (colonne `modules`) — pas s'il s'appelle « devenir-parent ».
            C'est ce qui permettra à « Employer chez soi » de l'afficher avec le profil
            aide ménagère sans toucher une ligne ici. */}
        <nav className="flex items-center gap-1 border-b border-gray-200">
          {([
            { cle: 'ressources', label: 'Ressources', Icon: Library },
            { cle: 'planning', label: 'Planning', Icon: CalendarDays },
            ...(emploi ? [{ cle: 'emploi' as const, label: ONGLET_EMPLOI[emploi.profil] ?? 'Emploi à domicile', Icon: Baby }] : []),
          ] as const).map(({ cle, label, Icon }) => (
            <button key={cle} type="button" onClick={() => setOnglet(cle)}
              aria-current={onglet === cle ? 'page' : undefined}
              className={clsx('flex items-center gap-1.5 px-3 py-2 text-sm border-b-2 -mb-px transition-colors',
                onglet === cle
                  ? 'border-blue-500 text-blue-700'
                  : 'border-transparent text-gray-500 hover:text-gray-700')}>
              <Icon size={14} /> {label}
            </button>
          ))}
        </nav>

        {onglet === 'emploi' && emploi ? <EmploiDomicile slug={slug} profil={emploi.profil} /> :
         onglet === 'planning' ? <PlanningMensuel slug={slug} conges={Boolean(dossier.modules?.conges)} /> : <>
        {/* Sous-dossiers (hiérarchie) — cartes navigables + création */}
        <section className="bg-white border border-gray-200 rounded-lg p-3 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5">
              <FolderTree size={13} className="text-blue-500" /> Sous-dossiers
            </h2>
            <button type="button" onClick={() => setAjoutSous(v => !v)}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50">
              <Plus size={13} /> Nouveau sous-dossier
            </button>
          </div>
          {ajoutSous && (
            <form onSubmit={e => { e.preventDefault(); creerSousDossier() }} className="flex items-center gap-2">
              <input autoFocus value={sousTitre} onChange={e => setSousTitre(e.target.value)}
                placeholder="Nom du sous-dossier (ex. « 0-1 an »)"
                className="flex-1 text-sm border border-gray-300 rounded-md px-2.5 py-1.5" />
              <button type="submit" className="text-sm px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700">Créer</button>
              <button type="button" onClick={() => { setAjoutSous(false); setSousTitre('') }} className="text-sm px-2 py-1.5 text-gray-500 hover:text-gray-700">Annuler</button>
            </form>
          )}
          {dossier.sous_dossiers.length === 0 ? (
            !ajoutSous && <p className="text-xs text-gray-400">Aucun sous-dossier. Utile pour découper par thème ou par tranche d'âge.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {dossier.sous_dossiers.map(s => renomme?.slug === s.slug ? (
                <div key={s.id} className="border border-blue-300 rounded-md p-2">
                  <ChampRenommer valeur={renomme.titre}
                    onChange={t => setRenomme({ slug: s.slug, titre: t })}
                    onValider={validerRenommage} onAnnuler={() => setRenomme(null)} />
                </div>
              ) : (
                <Link key={s.id} to={`/dossiers/${s.slug}`} {...dropProps(s.slug)}
                  className={clsx('group/carte relative border rounded-md p-2.5 transition-colors',
                    dropCible === s.slug ? 'border-emerald-400 ring-2 ring-emerald-300 bg-emerald-50'
                      : glisseEnCours ? 'border-dashed border-emerald-300 bg-emerald-50/30'
                      : 'border-gray-200 hover:border-blue-300 hover:bg-blue-50/40')}>
                  <div className="text-sm font-medium text-gray-800 truncate pr-6">{s.titre}</div>
                  <div className="text-[11px] text-gray-400">
                    {glisseEnCours ? (dragGroupe ? `Déposer la section « ${dragGroupe} » ici` : 'Déposer ici') : (<>
                      {s.nb_ressources} ressource{s.nb_ressources > 1 ? 's' : ''}
                      {s.nb_sous_dossiers > 0 && <> · {s.nb_sous_dossiers} sous-dossier{s.nb_sous_dossiers > 1 ? 's' : ''}</>}
                    </>)}
                  </div>
                  {/* Renommer depuis la carte : le clic ne doit pas ouvrir le sous-dossier. */}
                  <button type="button"
                    onClick={e => { e.preventDefault(); e.stopPropagation(); setRenomme({ slug: s.slug, titre: s.titre }) }}
                    title="Renommer ce sous-dossier" aria-label={`Renommer « ${s.titre} »`}
                    className="absolute top-2 right-2 p-1 rounded text-gray-300 hover:text-blue-600 hover:bg-white md:opacity-0 md:group-hover/carte:opacity-100 focus:opacity-100">
                    <Pencil size={13} />
                  </button>
                </Link>
              ))}
            </div>
          )}
        </section>

        {/* Filtres */}
        <section className="bg-white border border-gray-200 rounded-lg p-3 space-y-3">
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400" />
              <input value={recherche} onChange={e => setRecherche(e.target.value)}
                placeholder="Rechercher un titre, un auteur, une note, un tag…"
                className="w-full pl-8 pr-3 py-2 text-sm border border-gray-300 rounded-md bg-white" />
            </div>
            <button type="button" onClick={() => setFavorisSeuls(f => !f)}
              title="N'afficher que les incontournables"
              className={clsx('flex items-center gap-1.5 px-2.5 py-2 text-xs rounded-md border transition-colors',
                favorisSeuls ? 'border-amber-200 bg-amber-50 text-amber-800' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
              <Star size={13} className={favorisSeuls ? 'fill-current' : ''} /> Essentiels
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button type="button" onClick={() => setTypeFiltre(null)}
              className={clsx('px-2.5 py-1 text-xs rounded-full border transition-colors',
                !typeFiltre ? 'border-blue-200 bg-blue-50 text-blue-800' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
              Tout ({base.length})
            </button>
            {Object.entries(comptesParType)
              .sort((a, b) => b[1] - a[1])
              .map(([type, n]) => {
                const { label, Icon } = meta(type)
                return (
                  <button key={type} type="button" onClick={() => setTypeFiltre(t => t === type ? null : type)}
                    className={clsx('flex items-center gap-1 px-2.5 py-1 text-xs rounded-full border transition-colors',
                      typeFiltre === type ? 'border-blue-200 bg-blue-50 text-blue-800' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
                    <Icon size={12} /> {label} ({n})
                  </button>
                )
              })}

            {langues.length > 1 && (
              <span className="flex items-center gap-1.5 ml-1 pl-2 border-l border-gray-200">
                {langues.map(l => (
                  <button key={l} type="button" onClick={() => setLangueFiltre(x => x === l ? null : l)}
                    className={clsx('px-2 py-1 text-xs rounded-full border uppercase transition-colors',
                      langueFiltre === l ? 'border-blue-200 bg-blue-50 text-blue-800' : 'border-gray-200 text-gray-500 hover:bg-gray-50')}>
                    {l}
                  </button>
                ))}
              </span>
            )}

            {filtresActifs && (
              <button type="button" onClick={reinitialiser} className="ml-auto text-xs text-gray-400 hover:text-gray-600">
                Réinitialiser
              </button>
            )}
          </div>
        </section>

        {/* Import IA / CSV + Export */}
        <section className="bg-white border border-gray-200 rounded-lg p-3 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <button type="button" onClick={() => setImportOuvert(o => !o)}
              className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800">
              <Upload size={15} /> Importer (IA / CSV)
            </button>
            <div className="flex items-center gap-2 flex-wrap">
              {/* Compléter les liens manquants — le geste que Matothèque ne savait pas faire.
                  Aucun appel réseau ici : on part vers l'IA internet avec la liste des titres
                  déjà écrite, l'IA LOCALE en fait un prompt, et le retour passe par Import IA,
                  qui sait désormais RENSEIGNER une ressource au lieu de l'ignorer. */}
              {sansUrl.length > 0 && (
                <Link
                  to={`/dossiers/ia-internet?dossier=${encodeURIComponent(slug)}&besoin=${encodeURIComponent(
                    `Pour chacune des ressources ci-dessous, trouve son URL OFFICIELLE (site de l'émission, ` +
                    `page de l'éditeur, chaîne officielle). N'invente aucune URL : si tu n'es pas sûr, écris ` +
                    `« à vérifier ». Rends un tableau markdown avec exactement les colonnes ` +
                    `Titre | Auteur | Type | URL | Description, en reprenant les titres À L'IDENTIQUE ` +
                    `pour qu'ils soient reconnus au retour.\n\n` +
                    sansUrl.slice(0, 25).map(r => `- ${r.titre}${r.auteur ? ` — ${r.auteur}` : ''} (${r.type})`).join('\n') +
                    (sansUrl.length > 25 ? `\n\n(${sansUrl.length - 25} autres suivront dans un second lot.)` : ''),
                  )}`}
                  title={`${sansUrl.length} ressource(s) sans lien — l'IA locale prépare la demande, tu l'envoies où tu veux`}
                  className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-md border border-blue-200 text-blue-600 hover:bg-blue-50">
                  <Sparkles size={13} /> Compléter {sansUrl.length} lien{sansUrl.length > 1 ? 's' : ''} manquant{sansUrl.length > 1 ? 's' : ''}
                </Link>
              )}
              <button type="button" onClick={exporterCSV} disabled={!dossier.ressources.length}
                title="Télécharger les ressources de ce dossier en CSV"
                className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-40">
                <Download size={13} /> Exporter en CSV
              </button>
            </div>
          </div>

          {importOuvert && (
            <div className="space-y-3 border-t border-gray-100 pt-3">
              {selecteurDestination}

              {/* Méthode 1 — coller une réponse d'IA web */}
              <div>
                <label className="block text-xs font-medium text-gray-600 mb-1 flex items-center gap-1.5">
                  <Sparkles size={13} className="text-blue-500" /> Coller une réponse d'IA (Claude, ChatGPT, Perplexity…)
                </label>
                <textarea value={importTexte} onChange={e => setImportTexte(e.target.value)}
                  placeholder="Colle ici le tableau de sources produit par l'IA web…"
                  className="w-full h-28 text-xs border border-gray-300 rounded-md p-2 font-mono resize-y" />
                <button type="button" onClick={analyserIA} disabled={importBusy || !importTexte.trim()}
                  className="mt-1.5 flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40">
                  {importBusy ? <LoadingSpinner size={14} /> : <Sparkles size={14} />} {analyse.bouton}
                </button>
                <p className={clsx('text-[11px] mt-1', analyse.internet ? 'text-amber-700' : 'text-gray-400')}>{analyse.mention}</p>
              </div>

              {/* Méthode 2 — fichier CSV */}
              <div className="border-t border-gray-100 pt-3">
                <label className="text-xs font-medium text-gray-600 flex items-center gap-1.5 cursor-pointer w-max">
                  <Upload size={13} className="text-gray-500" /> …ou importer un fichier CSV
                  <input type="file" accept=".csv,text/csv" className="hidden"
                    onChange={e => { const f = e.target.files?.[0]; if (f) importerCSV(f); e.target.value = '' }} />
                </label>
                <p className="text-[11px] text-gray-400 mt-1">Colonnes attendues : <code>titre, auteur, type, url, note, groupe, tags</code> (tags séparés par « | »).</p>
              </div>

              {/* Aperçu à valider */}
              {apercu && (
                <div className="border-t border-gray-100 pt-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-semibold text-gray-600">{apercu.length} ressource(s) détectée(s) — coche celles à ajouter :</p>
                    <div className="flex gap-2 text-[11px]">
                      <button type="button" onClick={() => setSel(new Set(apercu.map((_, i) => i)))} className="text-blue-600 hover:underline">Tout</button>
                      <button type="button" onClick={() => setSel(new Set())} className="text-gray-500 hover:underline">Aucune</button>
                    </div>
                  </div>
                  <ul className="max-h-72 overflow-auto divide-y divide-gray-100 border border-gray-100 rounded-md">
                    {apercu.map((r, i) => (
                      <li key={i} className="flex items-start gap-2 p-2 text-xs">
                        <input type="checkbox" checked={sel.has(i)} className="mt-0.5 shrink-0"
                          onChange={() => setSel(s => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n })} />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <span className="font-medium text-gray-800 truncate">{r.titre}</span>
                            {r.auteur && <span className="text-gray-400 shrink-0">— {r.auteur}</span>}
                            <span className="text-[10px] uppercase text-gray-400 border border-gray-200 rounded px-1 shrink-0">{r.type}</span>
                          </div>
                          {r.note && <p className="text-gray-500 line-clamp-1">{r.note}</p>}
                          {r.url && <p className="text-blue-500 truncate">{r.url}</p>}
                        </div>
                      </li>
                    ))}
                  </ul>
                  <button type="button" onClick={ajouterSelection} disabled={importBusy || sel.size === 0}
                    className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md bg-green-600 text-white hover:bg-green-700 disabled:opacity-40">
                    {importBusy ? <LoadingSpinner size={14} /> : <Plus size={14} />} Ajouter les {sel.size} sélectionnée(s)
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Ajout / édition */}
        <section className="bg-white border border-gray-200 rounded-lg">
          {!ajout ? (
            <button type="button" onClick={() => { setForm(RESSOURCE_VIDE); setEditionId(null); setAjout(true) }}
              className="w-full flex items-center gap-2 px-4 py-3 text-sm text-blue-600 hover:bg-gray-50 rounded-lg transition-colors">
              <Plus size={15} /> Ajouter une ressource
            </button>
          ) : (
            <div className="p-4 space-y-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                {editionId ? 'Modifier la ressource' : 'Nouvelle ressource'}
              </p>
              {!editionId && selecteurDestination}
              <div className="grid gap-3 sm:grid-cols-2">
                <input autoFocus value={form.titre} onChange={e => setForm(f => ({ ...f, titre: e.target.value }))}
                  placeholder="Titre *" className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white sm:col-span-2" />
                <input value={form.auteur ?? ''} onChange={e => setForm(f => ({ ...f, auteur: e.target.value }))}
                  placeholder="Auteur, producteur, éditeur" className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white" />
                <input value={form.url ?? ''} onChange={e => setForm(f => ({ ...f, url: e.target.value }))}
                  placeholder="https://…" className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white" />
                {form.type === 'podcast' && (
                  <input value={form.flux_url ?? ''} onChange={e => setForm(f => ({ ...f, flux_url: e.target.value }))}
                    placeholder="URL du FLUX RSS (pas la page) — donne les épisodes et permet de les diffuser"
                    title="Le flux, pas le site : c'est lui qui porte les épisodes et leur audio."
                    className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white sm:col-span-2" />
                )}
                <select value={form.type} onChange={e => setForm(f => ({ ...f, type: e.target.value }))}
                  className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white">
                  {Object.entries(TYPE_META).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                </select>
                <select value={form.langue} onChange={e => setForm(f => ({ ...f, langue: e.target.value }))}
                  className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white">
                  <option value="fr">Français</option>
                  <option value="en">Anglais</option>
                </select>
                <input value={form.groupe ?? ''} onChange={e => setForm(f => ({ ...f, groupe: e.target.value }))}
                  placeholder="Section (ex. Podcasts — paternité)" list="groupes-existants"
                  className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white sm:col-span-2" />
                <datalist id="groupes-existants">
                  {dossier.groupes.map(g => <option key={g} value={g} />)}
                </datalist>
                <textarea value={form.note ?? ''} onChange={e => setForm(f => ({ ...f, note: e.target.value }))}
                  placeholder="Ce que cette ressource apporte de spécifique — c'est elle qui fait la valeur du dossier."
                  rows={2} className="px-3 py-2 text-sm border border-gray-300 rounded-md bg-white sm:col-span-2" />
                <textarea value={form.contenu ?? ''} onChange={e => setForm(f => ({ ...f, contenu: e.target.value }))}
                  placeholder="Texte intégral, si la ressource EST le contenu : prompt à copier, extrait, citation, mode d'emploi. Facultatif."
                  rows={4} className="px-3 py-2 text-xs font-mono border border-gray-300 rounded-md bg-white sm:col-span-2" />
              </div>
              <div className="flex items-center gap-2">
                <button type="button" onClick={enregistrer} disabled={!form.titre?.trim()}
                  className="px-3 py-1.5 text-sm bg-blue-600 text-white rounded-md disabled:opacity-40">
                  {editionId ? 'Enregistrer' : 'Ajouter'}
                </button>
                <button type="button" onClick={() => { setAjout(false); setEditionId(null); setForm(RESSOURCE_VIDE) }}
                  className="px-3 py-1.5 text-sm text-gray-500 hover:text-gray-700">
                  Annuler
                </button>
                <label className="ml-auto flex items-center gap-1.5 text-xs text-gray-500">
                  <input type="checkbox" checked={form.favori ?? false}
                    onChange={e => setForm(f => ({ ...f, favori: e.target.checked }))} />
                  Essentiel
                </label>
              </div>
            </div>
          )}
        </section>

        {/* Veille RSS — abonner des flux, récupérer les nouveautés, promouvoir en ressources. */}
        <VeillePanel slug={slug} titreDossier={dossier.titre} onPromu={charger} />

        {/* Ressources */}
        {sections.length === 0 && (
          <p className="text-sm text-gray-400 text-center py-10">
            {filtresActifs ? 'Aucune ressource ne correspond à ces filtres.' : 'Ce dossier est vide.'}
          </p>
        )}

        {sections.map(({ groupe, items }) => {
          const ouvert = estOuvert(groupe)
          return (
          <section key={groupe} className={clsx(dragGroupe === groupe && 'opacity-40')}>
            <div className="group/section flex items-center gap-1 mb-2">
              {/* Poignée : glisser TOUTE la section sur un sous-dossier ou le parent du fil d'Ariane. */}
              {cibles.length > 0 && (
                <span draggable
                  onDragStart={e => {
                    e.dataTransfer.setData(TYPE_GLISSE_SECTION, groupe); e.dataTransfer.effectAllowed = 'move'
                    setDragGroupe(groupe)
                  }}
                  onDragEnd={() => { setDragGroupe(null); setDropCible(null) }}
                  title="Glisser toute la section vers un sous-dossier"
                  className="shrink-0 cursor-grab active:cursor-grabbing text-gray-300 hover:text-gray-500 md:opacity-0 md:group-hover/section:opacity-100">
                  <GripVertical size={13} />
                </span>
              )}
              <button type="button" onClick={() => basculerSection(groupe)}
                className="flex-1 min-w-0 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-gray-400 hover:text-gray-600 text-left"
                title={ouvert ? 'Replier' : 'Déplier'}>
                <ChevronDown size={13} className={clsx('shrink-0 transition-transform', !ouvert && '-rotate-90')} />
                <span>{groupe}</span>
                <span className="text-gray-300 normal-case">· {items.length}</span>
              </button>
              {cibles.length > 0 && (
                <button type="button" onClick={() => setDeplaceGroupe(g => g === groupe ? null : groupe)}
                  title="Déplacer toute la section vers un autre dossier"
                  aria-label={`Déplacer la section « ${groupe} »`}
                  className={clsx('shrink-0 flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded hover:text-emerald-700 hover:bg-emerald-50',
                    deplaceGroupe === groupe ? 'text-emerald-700' : 'text-gray-300 md:opacity-0 md:group-hover/section:opacity-100 focus:opacity-100')}>
                  <FolderInput size={13} /> Déplacer la section
                </button>
              )}
            </div>
            {deplaceGroupe === groupe && (
              <div className="mb-2 flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 p-2">
                <FolderInput size={13} className="text-emerald-600 shrink-0" />
                <span className="text-xs text-gray-600 shrink-0">Déplacer « {groupe} » vers :</span>
                <select autoFocus defaultValue=""
                  onChange={e => { if (e.target.value) deplacerSection(groupe, e.target.value) }}
                  className="flex-1 text-xs border border-gray-200 rounded px-2 py-1 bg-white">
                  <option value="" disabled>— choisir un dossier —</option>
                  {cibles.map(c => (
                    <option key={c.id} value={c.slug}>
                      {' '.repeat(c.profondeur * 2)}{c.profondeur > 0 ? '└ ' : ''}{c.titre}
                    </option>
                  ))}
                </select>
                <button type="button" onClick={() => setDeplaceGroupe(null)}
                  className="text-xs text-gray-400 hover:text-gray-600 shrink-0">Annuler</button>
              </div>
            )}
            {ouvert && (
            <ul className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
              {items.map(r => {
                const { label, Icon } = meta(r.type)
                return (
                  <li key={r.id} className={clsx('px-4 py-3 group', !r.active && 'opacity-50', dragRid === r.id && 'opacity-40')}>
                    <div className="flex items-start gap-2">
                      {/* Poignée de glisser-déposer → déposer la carte sur un sous-dossier ou le parent. */}
                      <span draggable
                        onDragStart={e => { e.dataTransfer.setData('text/plain', r.id); e.dataTransfer.effectAllowed = 'move'; setDragRid(r.id) }}
                        onDragEnd={() => { setDragRid(null); setDropCible(null) }}
                        title="Glisser vers un dossier"
                        className="mt-0.5 shrink-0 cursor-grab active:cursor-grabbing text-gray-300 hover:text-gray-500">
                        <GripVertical size={14} />
                      </span>
                      <Icon size={15} className="text-gray-400 mt-0.5 shrink-0" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-baseline gap-2 flex-wrap">
                          <a href={lienSource(r)} target="_blank" rel="noopener noreferrer"
                            title={r.url ? 'Ouvrir la source' : 'Chercher la source (aucun lien direct enregistré)'}
                            className="text-sm font-medium text-gray-800 hover:text-blue-600 inline-flex items-center gap-1">
                            {r.titre}
                            {r.url
                              ? <ExternalLink size={11} className="text-gray-400 shrink-0" />
                              : <Search size={11} className="text-gray-300 shrink-0" />}
                          </a>
                          {r.auteur && <span className="text-xs text-gray-400">— {r.auteur}</span>}
                          {r.favori && <Star size={11} className="text-amber-500 fill-current shrink-0" />}
                          {!r.active && <span className="text-[10px] uppercase text-gray-400">archivée</span>}
                        </div>
                        {r.note && <p className="text-xs text-gray-500 mt-1 leading-relaxed">{r.note}</p>}
                        {r.contenu && <BlocContenu texte={r.contenu} />}
                        <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                          <span className="text-[10px] uppercase tracking-wide text-gray-400 border border-gray-200 rounded px-1.5 py-0.5">
                            {label}
                          </span>
                          {r.langue !== 'fr' && (
                            <span className="text-[10px] uppercase tracking-wide text-gray-400 border border-gray-200 rounded px-1.5 py-0.5">
                              {r.langue}
                            </span>
                          )}
                          {(r.tags || []).map(t => (
                            <button key={t} type="button" onClick={() => setRecherche(t)}
                              title={`Filtrer sur « ${t} »`}
                              className="text-[10px] text-gray-400 hover:text-blue-600">#{t}</button>
                          ))}
                        </div>
                        {/* Résumé IA — PERSISTÉ en base et éditable. Il survit au rechargement,
                            et toute correction est enregistrée seule (pastille verte à droite).
                            Il reste distinct de la note : la note est ce qu'on assume, le résumé
                            est une proposition qu'on garde, corrige, ou promeut d'un clic. */}
                        {resumes[r.id] !== undefined && (
                          <div className="mt-2 rounded-md border border-purple-200 bg-purple-50 p-2.5">
                            <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-purple-600 mb-1">
                              <Sparkles size={11} /> Résumé IA — proposition (à vérifier)
                              <span className="ml-auto flex items-center gap-1 normal-case tracking-normal font-normal">
                                {etatResume[r.id] === 'enregistre' && (
                                  <span className="flex items-center gap-1 text-emerald-600">
                                    <CheckCircle2 size={11} /> enregistré
                                  </span>
                                )}
                                {etatResume[r.id] === 'saisie' && (
                                  <span className="text-gray-400">modification en cours…</span>
                                )}
                                {etatResume[r.id] === 'echec' && (
                                  <span className="text-red-500">enregistrement impossible</span>
                                )}
                              </span>
                            </div>
                            <textarea
                              value={resumes[r.id]}
                              onChange={e => majResume(r.id, e.target.value)}
                              rows={Math.min(8, Math.max(2, resumes[r.id].split('\n').length + 1))}
                              className="w-full resize-y bg-white/70 text-xs text-gray-700 leading-relaxed rounded border border-purple-200 px-2 py-1.5 focus:outline-none focus:ring-2 focus:ring-purple-300" />
                            <div className="flex items-center gap-2 mt-2">
                              <button type="button" onClick={() => enregistrerResume(r)}
                                className="inline-flex items-center gap-1 text-xs font-medium bg-purple-600 text-white rounded px-2 py-1 hover:bg-purple-700">
                                <Check size={12} /> {r.note ? 'Remplacer la note' : 'Enregistrer dans la note'}
                              </button>
                              <button type="button" onClick={() => copierTexte(resumes[r.id]).then(() => toast.success('Copié'))}
                                className="text-xs text-gray-500 hover:text-gray-700">Copier</button>
                              <button type="button" onClick={() => fermerResume(r.id)}
                                title="Supprimer cette proposition (la note n'est pas touchée)"
                                className="text-xs text-gray-400 hover:text-gray-600 ml-auto">Supprimer</button>
                            </div>
                          </div>
                        )}
                        {diffuseId === r.id && (
                          <DiffuserPodcast ressource={r} onFerme={() => setDiffuseId(null)} onMaj={charger} />
                        )}
                        {/* Déplacer vers un autre dossier de la famille */}
                        {deplaceId === r.id && (
                          <div className="mt-2 flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 p-2">
                            <FolderInput size={13} className="text-emerald-600 shrink-0" />
                            <span className="text-xs text-gray-600 shrink-0">Déplacer vers :</span>
                            <select autoFocus defaultValue=""
                              onChange={e => { if (e.target.value) moveTo(r.id, e.target.value) }}
                              className="flex-1 text-xs border border-gray-200 rounded px-2 py-1 bg-white">
                              <option value="" disabled>— choisir un dossier —</option>
                              {cibles.map(c => (
                                <option key={c.id} value={c.slug}>
                                  {' '.repeat(c.profondeur * 2)}{c.profondeur > 0 ? '└ ' : ''}{c.titre}
                                </option>
                              ))}
                            </select>
                            <button type="button" onClick={() => setDeplaceId(null)}
                              className="text-xs text-gray-400 hover:text-gray-600 shrink-0">Annuler</button>
                          </div>
                        )}
                      </div>
                      {/* Actions — visibles au survol sur pointeur fin, toujours au tactile. */}
                      <div className="flex items-center gap-0.5 shrink-0 opacity-100 md:opacity-0 md:group-hover:opacity-100 transition-opacity">
                        <button type="button" onClick={() => basculerFavori(r)} title="Marquer comme essentiel"
                          className="p-1.5 text-gray-300 hover:text-amber-500"><Star size={13} /></button>
                        {/* Le bouton s'affiche pour TOUT podcast, flux renseigné ou non : masqué,
                            il ne s'expliquait pas — on cherchait un bouton absent sans savoir
                            qu'il manquait une URL de flux. Le panneau, lui, sait la demander. */}
                        {r.type === 'podcast' && (
                          <button type="button" onClick={() => setDiffuseId(id => id === r.id ? null : r.id)}
                            title={r.flux_url
                              ? 'Diffuser un épisode sur une enceinte de la maison'
                              : 'Diffuser — il manque l’URL du flux RSS de ce podcast'}
                            className={clsx('p-1.5 hover:text-sky-600',
                              r.flux_url ? 'text-gray-300' : 'text-gray-200')}><Cast size={13} /></button>
                        )}
                        <button type="button" onClick={() => genererResume(r)} disabled={resumeEnCours === r.id}
                          title="Résumé IA (proposition, IA locale)"
                          className="p-1.5 text-gray-300 hover:text-purple-600 disabled:opacity-50">
                          <Sparkles size={13} className={clsx(resumeEnCours === r.id && 'animate-pulse')} /></button>
                        {cibles.length > 0 && (
                          <button type="button" onClick={() => setDeplaceId(id => id === r.id ? null : r.id)}
                            title="Déplacer vers un autre dossier"
                            className={clsx('p-1.5 hover:text-emerald-600', deplaceId === r.id ? 'text-emerald-600' : 'text-gray-300')}>
                            <FolderInput size={13} /></button>
                        )}
                        <button type="button" onClick={() => editer(r)} title="Modifier"
                          className="p-1.5 text-gray-300 hover:text-blue-600"><Pencil size={13} /></button>
                        <button type="button" onClick={() => supprimer(r)} title="Retirer du dossier"
                          className="p-1.5 text-gray-300 hover:text-red-500"><Trash2 size={13} /></button>
                      </div>
                    </div>
                  </li>
                )
              })}
            </ul>
            )}
          </section>
          )
        })}

        <div className="flex items-center justify-between pt-2 pb-6 text-xs text-gray-400">
          <span>
            <Radio size={11} className="inline mr-1" />
            Les disponibilités (replay, éditions) évoluent — vérifie avant usage.
          </span>
          <button type="button" onClick={() => setVoirArchivees(v => !v)} className="hover:text-gray-600">
            {voirArchivees ? 'Masquer les archivées' : 'Afficher les archivées'}
          </button>
        </div>

        </>}
      </div>
    </div>
  )
}
