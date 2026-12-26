/**
 * Page GED — Recherche hybride + panneau latéral fiche document
 * Barre de recherche + filtres + grille de résultats + panneau détail
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { Search, X, FolderOpen, FolderTree, List, Trash2, FolderMinus, Loader2, MonitorPlay, ChevronDown, Sparkles, Layers, SlidersHorizontal } from 'lucide-react'
import { clsx } from 'clsx'
import { VOLET_PLEIN_ECRAN } from '../utils/voletPleinEcran'
import { useRetourFerme } from '../hooks/useRetourFerme'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useGEDStore } from '../stores/gedStore'
import { useDocumentStore } from '../stores/documentStore'
import { useGedSelection } from '../stores/gedSelectionStore'
import FicheDocument from '../components/ged/FicheDocument'
import DocumentPreview from '../components/ged/DocumentPreview'
import AllDocumentsView, { type QuickFilter, type Mode } from '../components/ged/AllDocumentsView'
import DossiersGED from '../components/ged/DossiersGED'
import LoadingSpinner from '../components/common/LoadingSpinner'
import FileIA from '../components/common/FileIA'
import { refusEnvoiIa } from '../utils/gardeEnvoiIa'
import { documentsApi, corbeilleApi, presentationsApi, suivreJob, assistantApi, regroupementsApi, type PieceProposee, type QAReponse, type QADocument } from '../api'
import AnswerCard from '../components/ged/AnswerCard'
import { useToast } from '../components/common/Toast'
import { copierTexte } from '../utils/clipboard'
import type { SearchType, Document } from '../types'
import Modale from '../components/common/Modale'
import CarteDocument from '../components/ged/CarteDocument'
import FiltresInfos, { PucesInfos } from '../components/ged/FiltresInfos'
import LienSynologyPhotos from '../components/common/LienSynologyPhotos'
import { placeDeLaPhoto } from '../utils/synologyPhotos'
import type { ChoixInfos } from '../utils/filtresInfos'
import RessourcesTrouvees from '../components/ged/RessourcesTrouvees'
import EpisodesTrouves from '../components/ged/EpisodesTrouves'
import { useModuleOuvert } from '../hooks/useModuleOuvert'

const SEARCH_TYPES: { value: SearchType; label: string }[] = [
  { value: 'hybrid', label: 'Hybride' },
  { value: 'text', label: 'Texte' },
  { value: 'semantic', label: 'Sémantique' },
]

export default function GEDPage() {
  const {
    query, searchType, filters,
    results, total, nbPertinents, nbMasques, hasMore, loadingMore, loading, error,
    semantiqueIndisponible, repliTexte, ressources, episodes,
    categories, tags,
    setQuery, setSearchType, setFilters,
    search, loadMore, clearResults,
    loadTags, loadCategories,
  } = useGEDStore()

  const { selectDocument } = useDocumentStore()
  const navigate = useNavigate()
  const toast = useToast()
  const inputRef = useRef<HTMLInputElement>(null)
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null)
  useRetourFerme(selectedDocId !== null, () => setSelectedDocId(null), 767)
  const [preview, setPreview] = useState<Document | null>(null)  // aperçu fichier (résultats de recherche)

  const telecharger = (id: string, nom: string) => {
    const a = document.createElement('a'); a.href = documentsApi.fileUrl(id, true); a.download = nom; a.click()
  }
  const copierChemin = async (chemin?: string) => {
    if (!chemin) { toast.error('Chemin indisponible'); return }
    if (await copierTexte(chemin)) toast.success('Chemin copié'); else toast.error('Copie impossible')
  }

  // ── Sélection multiple + actions de masse ──
  const selection = useGedSelection()
  const [bulkAction, setBulkAction] = useState<'corbeille' | 'desindexer' | null>(null)
  const [bulkBusy, setBulkBusy] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)  // remonte AllDocumentsView après une action de masse
  const [creatingPres, setCreatingPres] = useState(false)
  const [presJobId, setPresJobId] = useState<string | null>(null)
  const [regroupNom, setRegroupNom] = useState<string | null>(null)  // null = modale fermée
  // Regroupements fermés à la personne (plan menus par personne) : le bouton de la sélection disparaît.
  const regroupementsOuverts = useModuleOuvert('regroupements')
  const [creatingRegroup, setCreatingRegroup] = useState(false)

  const creerRegroupement = async () => {
    const nom = (regroupNom ?? '').trim()
    const ids = [...selection.ids]
    if (!nom || ids.length === 0) return
    setCreatingRegroup(true)
    try {
      await regroupementsApi.create({ nom, document_ids: ids })
      toast.success(`Regroupement « ${nom} » créé (${ids.length} doc${ids.length > 1 ? 's' : ''})`)
      setRegroupNom(null)
      selection.clear()
      navigate('/regroupements')
    } catch {
      toast.error('Création du regroupement impossible')
    } finally { setCreatingRegroup(false) }
  }

  const creerPresentation = async () => {
    const ids = [...selection.ids]
    if (ids.length < 2) return
    const refusIa = await refusEnvoiIa()   // destination de l'IA relue juste avant l'envoi
    if (refusIa) { toast.error(refusIa); return }
    setCreatingPres(true)
    try {
      // Tâche durable : on met en file puis on suit le job (survit au changement de page).
      const { job_id } = await presentationsApi.creer(ids)
      setPresJobId(job_id)
      const job = await suivreJob(job_id)
      if (job.statut === 'completed') {
        const r = job.resultat as { presentation_id?: string; titre?: string; nb_slides?: number } | null
        if (r?.presentation_id) {
          window.open(`/presentation/${r.presentation_id}`, '_blank', 'noopener')
          toast.success(`Présentation « ${r.titre ?? ''} » créée (${r.nb_slides ?? 0} diapos)`)
          selection.clear()
        }
      } else if (job.statut === 'failed') {
        toast.error(`Génération impossible : ${job.erreur ?? 'Ollama ?'}`)
      } else if (job.statut === 'cancelled') {
        toast.info('Présentation annulée')
      }
    } catch {
      toast.error('Génération de la présentation impossible (Ollama ?)')
    } finally { setCreatingPres(false); setPresJobId(null) }
  }

  const confirmerBulk = async () => {
    const ids = [...selection.ids]
    if (ids.length === 0) { setBulkAction(null); return }
    setBulkBusy(true)
    let ok = 0, ko = 0
    for (const id of ids) {
      try {
        if (bulkAction === 'corbeille') await corbeilleApi.envoyer(id)
        else await documentsApi.delete(id)
        ok++
      } catch { ko++ }
    }
    setBulkBusy(false)
    setBulkAction(null)
    selection.clear()
    setRefreshKey(k => k + 1)        // rafraîchit la liste « Tout afficher »
    if (!showAll && query) search()  // rafraîchit les résultats de recherche
    const verbe = bulkAction === 'corbeille' ? 'déplacé(s) vers la corbeille' : 'retiré(s) de l\'index'
    ok && toast.success(`${ok} fichier(s) ${verbe}`)
    ko && toast.error(`${ko} échec(s)`)
  }

  // GED « parcourable par défaut » : on ouvre sur la liste (Tout afficher), pas sur une recherche vide.
  const [showAll, setShowAll] = useState(true)
  // Vue « Dossiers » (explorateur, 29/11/2026) : portée par l'URL (?vue=dossiers&chemin=…), ce qui donne le
  // retour arrière et le lien partageable sans état en double.
  const [params, setParams] = useSearchParams()
  const vueDossiers = params.get('vue') === 'dossiers'
  // Lien direct vers une fiche (`/ged?doc=…` : cloche, scans, mails…) : elle s'ouvre, et l'adresse est nettoyée
  // (sinon la fermer puis recharger la page la rouvrirait).
  const docDemande = params.get('doc')
  useEffect(() => {
    if (!docDemande) return
    setSelectedDocId(docDemande)
    setParams(p => { const n = new URLSearchParams(p); n.delete('doc'); return n }, { replace: true })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docDemande])
  const quitterDossiers = () => { if (params.has('vue') || params.has('chemin')) setParams({}, { replace: true }) }
  const ouvrirDossiers = () => {
    setShowAll(false); setQuickFilter(null); setSelectedDocId(null); clearResults(); setAssistantPieces(null)
    setAfficherProposes(false); setParams({ vue: 'dossiers' })
  }
  // Filtre rapide piloté par le rail (catégorie/tag), appliqué à la liste sans requête.
  const [quickFilter, setQuickFilter] = useState<QuickFilter | null>(null)
  // Mode de regroupement (remonté d'AllDocumentsView) — sert à masquer le rail Catégories/Tags
  // quand on regroupe déjà (évite le doublon).
  const [groupBy, setGroupBy] = useState<Mode>('none')
  const [tagSearch, setTagSearch] = useState('')   // filtre de la liste de tags (sidebar)
  const [filtresOpen, setFiltresOpen] = useState(false)  // tiroir de filtres sur mobile (< md)
  const toutAfficher = () => { quitterDossiers(); setShowAll(true); setQuickFilter(null); setFilters({}); setSelectedDocId(null); clearResults(); setAssistantPieces(null); setAfficherProposes(false) }

  useEffect(() => {
    loadTags()
    loadCategories()
  }, [])

  // Lancer une recherche → bascule en mode résultats (quitte le mode parcourir)
  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    if (assistantMode) { assistantSub === 'question' ? lancerQuestion() : lancerAssistant(); return }
    setShowAll(false); setQuickFilter(null); setAfficherProposes(false)
    search()
  }

  // Année et lieu : ils se combinent avec la catégorie, les tags ET la recherche (qui les lit dans le store).
  const { annee, lieu } = filters
  const filtreListe = useMemo<QuickFilter | null>(
    () => (quickFilter || annee != null || lieu ? { ...quickFilter, annee, lieu } : null), [quickFilter, annee, lieu])
  const choisirInfos = (c: ChoixInfos) => {
    setFilters({ ...filters, annee: c.annee, lieu: c.lieu }); setFiltresOpen(false)
    if (!showAll && !vueDossiers && !assistantMode && query.trim()) { setAfficherProposes(false); search(); return }
    quitterDossiers(); setShowAll(true)
  }

  // Rail : filtrer la liste par catégorie/tag (mode parcourir), sans recherche
  const filtrerCategorie = (categorie: string) => {
    quitterDossiers(); setQuery(''); clearResults(); setSelectedDocId(null)
    setShowAll(true); setQuickFilter({ categorie })
  }
  // Sélection MULTIPLE de tags : chaque clic ajoute/retire le tag (filtre ET). Vide → plus de filtre.
  const filtrerTag = (tag: string) => {
    quitterDossiers(); setQuery(''); clearResults(); setSelectedDocId(null); setShowAll(true)
    setQuickFilter(prev => {
      const cur = prev?.tags ?? []
      const next = cur.includes(tag) ? cur.filter(t => t !== tag) : [...cur, tag]
      return next.length ? { tags: next } : null
    })
  }

  const handleUseInReport = (id: string) => {
    selectDocument(id)
    navigate('/')
  }

  // Liste de tags filtrée par la zone de recherche puis triée A→Z (ordre FR, accents gérés).
  const tagsFiltres = tags
    .filter(t => t.tag.toLowerCase().includes(tagSearch.trim().toLowerCase()))
    .sort((a, b) => a.tag.localeCompare(b.tag, 'fr', { sensitivity: 'base' }))
  const TAGS_MAX = 60   // plafond d'affichage pour éviter une liste gigantesque

  // ── Recherche « Assistant IA » (même moteur que « Créer ») ──────────────────
  // Au lieu d'une liste plate, l'IA déduit les PIÈCES attendues et regroupe les
  // fichiers connus par pièce. Réutilise assistantApi.pieces (page Créer).
  const [assistantMode, setAssistantMode] = useState(false)
  // Sous-mode d'Assistant IA : 📁 constituer un dossier (pièces) | ❓ poser une question (réponse ancrée, E8)
  const [assistantSub, setAssistantSub] = useState<'dossier' | 'question'>('dossier')
  const [assistantPieces, setAssistantPieces] = useState<PieceProposee[] | null>(null)
  const [assistantLoading, setAssistantLoading] = useState(false)
  const lancerAssistant = async () => {
    const besoin = query.trim()
    if (besoin.length < 3) { toast.error('Décris ton besoin (au moins 3 caractères)'); return }
    const refusIa = await refusEnvoiIa()   // destination de l'IA relue juste avant l'envoi
    if (refusIa) { toast.error(refusIa); return }
    setShowAll(false); setQuickFilter(null); setSelectedDocId(null)
    setAssistantLoading(true); setAssistantPieces(null)
    try {
      const r = await assistantApi.pieces(besoin)
      setAssistantPieces(r.pieces)
    } catch {
      toast.error('Assistant indisponible (Ollama ?)')
      setAssistantPieces([])
    } finally { setAssistantLoading(false) }
  }

  // ── Sous-mode « Poser une question » (E8) : réponse textuelle ancrée + documents ──
  const [answer, setAnswer] = useState<QAReponse | null>(null)
  const [answerLoading, setAnswerLoading] = useState(false)
  const lancerQuestion = async () => {
    const q = query.trim()
    if (q.length < 3) { toast.error('Pose une question (au moins 3 caractères)'); return }
    const refusIa = await refusEnvoiIa()   // destination de l'IA relue juste avant l'envoi
    if (refusIa) { toast.error(refusIa); return }
    setShowAll(false); setQuickFilter(null); setSelectedDocId(null)
    setAnswerLoading(true); setAnswer(null)
    try {
      setAnswer(await assistantApi.question(q))
    } catch {
      toast.error('Assistant indisponible (Ollama ?)')
    } finally { setAnswerLoading(false) }
  }
  // Aperçu d'un fichier depuis une carte (les cartes d'assistant n'ont pas de chemin : l'API le retrouve par l'id).
  const apercuDe = (d: { id: string; nom: string; extension: string }, chemin_copie = '') =>
    () => setPreview({ id: d.id, nom: d.nom, extension: d.extension, chemin: '', chemin_copie } as Document)
  const basculerFiche = (id: string) => setSelectedDocId(id === selectedDocId ? null : id)

  // Carte allégée pour une pièce proposée (le shape assistant n'a pas résumé/tags/chemin).
  const carteProposition = (d: PieceProposee['documents'][number]) => (
    <CarteDocument key={d.id} variante="resultat" document={d}
      sousTitre={`${(d.extension || '').toUpperCase()}${d.categorie ? ` · ${d.categorie}` : ''}`}
      score={{ pct: Math.round(d.score * 100), etiquette: d.etiquette }}
      actif={d.id === selectedDocId} onOuvrir={basculerFiche}
      selectionne={selection.has(d.id)} onBasculerSelection={selection.toggle}
      actions={{ apercu: apercuDe(d), fiche: () => setSelectedDocId(d.id), telecharger: () => telecharger(d.id, d.nom) }} />
  )

  // Carte d'un document JUSTIFICATIF de réponse Q&R : mêmes pictogrammes (Aperçu / Fiche /
  // Télécharger) que les autres cartes, mais affiche l'employeur + la période extraits (pas un %).
  const carteJustificatif = (d: QADocument) => (
    <CarteDocument key={d.id} variante="resultat" accent="violet" document={d}
      sousTitre={`${(d.extension || '').toUpperCase()}${d.categorie ? ` · ${d.categorie}` : ''}`}
      badge={(
        <div className="flex items-center gap-1.5 shrink-0 text-xs">
          {d.employeur && <span className="text-gray-500">{d.employeur}</span>}
          {d.periode && <span className="px-1.5 py-0.5 rounded bg-violet-50 text-violet-600">{d.periode}</span>}
          {typeof d.pertinence === 'number' && !d.employeur && (
            <span className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-500">{d.pertinence} %</span>
          )}
        </div>
      )}
      actif={d.id === selectedDocId} onOuvrir={basculerFiche}
      actions={{ apercu: apercuDe(d), fiche: () => setSelectedDocId(d.id), telecharger: () => telecharger(d.id, d.nom) }} />
  )

  // ── Gate de pertinence (backend) ────────────────────────────────────────────
  // Par défaut on n'affiche QUE les résultats pertinents : le % de score est relatif au lot
  // (le meilleur vaut toujours ~100 %, même hors-sujet), donc une liste pleine ne veut rien
  // dire. Quand rien n'est pertinent, on le dit — et « Afficher quand même » révèle les
  // proposés déjà en mémoire (aucun second appel réseau).
  const [afficherProposes, setAfficherProposes] = useState(false)
  // Une recherche (ou une réponse de l'assistant) referme la vue « Dossiers » : ses résultats s'affichent.
  useEffect(() => {
    if (vueDossiers && (results.length > 0 || answer || assistantPieces)) quitterDossiers()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [results, answer, assistantPieces])
  const pertinents = results.filter(r => r.pertinent !== false)
  const visibles = afficherProposes ? results : pertinents
  // Testé sur ce que l'on a CHARGÉ, pas sur le compteur global : si une page ne contenait que
  // des non-pertinents, se fier à `nbPertinents > 0` afficherait un écran vide.
  const aucunPertinent = results.length > 0 && pertinents.length === 0

  // ③ Résultats de recherche groupés par PERTINENCE (tranches repliables + Livres épinglés).
  const [groupMode, setGroupMode] = useState<'none' | 'pertinence' | 'type'>('none')
  const [pliees, setPliees] = useState<Set<string>>(new Set())
  const basculerGroupe = (k: string) =>
    setPliees(s => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n })
  const estLivre = (r: (typeof results)[number]) => (r.metadonnees_ia?.categorie || '').toLowerCase() === 'livre'
  const pct = (r: (typeof results)[number]) => r.pertinence ?? Math.round((r.score ?? 0) * 100)
  const groupesPertinence = (rs: typeof results) => [
    { key: 'livres', label: '📚 Livres (wiki)', items: rs.filter(estLivre) },
    { key: 'b80', label: '🟢 Très pertinent · 100–80 %', items: rs.filter(r => !estLivre(r) && pct(r) >= 80) },
    { key: 'b50', label: '🟡 Pertinent · 80–50 %', items: rs.filter(r => !estLivre(r) && pct(r) >= 50 && pct(r) < 80) },
    { key: 'b30', label: '🟠 Moyen · 50–30 %', items: rs.filter(r => !estLivre(r) && pct(r) >= 30 && pct(r) < 50) },
    { key: 'b0', label: '🔴 Faible · 30–0 %', items: rs.filter(r => !estLivre(r) && pct(r) < 30) },
  ].filter(g => g.items.length > 0)

  // Regroupement par TYPE de fichier (PDF / Document / Image / Audio…), dérivé de type_groupe.
  const groupesType = (rs: typeof results) => {
    const icones: Record<string, string> = {
      PDF: '📕', Document: '📄', Tableur: '📊', 'Présentation': '📑', Image: '🖼️',
      Audio: '🎵', 'Vidéo': '🎬', Archive: '🗜️', Autre: '📎',
    }
    const ordre = ['PDF', 'Document', 'Tableur', 'Présentation', 'Image', 'Audio', 'Vidéo', 'Archive', 'Autre']
    return ordre.map(t => ({
      key: `type-${t}`,
      label: `${icones[t] ?? '📎'} ${t}`,
      items: rs.filter(r => (r.type_groupe ?? 'Autre') === t),
    })).filter(g => g.items.length > 0)
  }

  const carteResultat = (r: (typeof results)[number]) => (
    <CarteDocument key={r.id} variante="resultat" document={r}
      score={{ pct: pct(r), etiquette: r.etiquette }}
      actif={r.id === selectedDocId} onOuvrir={basculerFiche}
      selectionne={selection.has(r.id)} onBasculerSelection={selection.toggle}
      actions={{
        apercu: apercuDe(r, r.chemin_copie),
        fiche: () => setSelectedDocId(r.id),
        telecharger: () => telecharger(r.id, r.nom),
        copier: () => copierChemin(r.chemin_copie),
      }} />
  )

  // Contenu des filtres (catégories + tags) — partagé entre l'aside bureau et le tiroir mobile.
  const filtresContenu = (
    <>
      {groupBy === 'none' && <FiltresInfos choisis={filters} onChange={choisirInfos} />}

      {/* Catégories */}
      {groupBy === 'none' && categories.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Catégories</h3>
          <div className="flex flex-col gap-0.5">
            {quickFilter?.categorie && (
              <button
                onClick={() => setQuickFilter(null)}
                className="text-left text-xs px-2.5 py-1.5 rounded-md text-blue-600 bg-blue-50 flex items-center justify-between"
              >
                <span className="truncate">{quickFilter.categorie}</span>
                <X size={10} />
              </button>
            )}
            {categories.slice(0, 12).filter(c => c.categorie !== quickFilter?.categorie).map(c => (
              <button
                key={c.categorie}
                onClick={() => { filtrerCategorie(c.categorie); setFiltresOpen(false) }}
                className="text-left text-xs px-2.5 py-1.5 rounded-md text-gray-600 hover:bg-gray-50 flex items-center justify-between"
              >
                <span className="truncate">{c.categorie}</span>
                <span className="text-gray-400 shrink-0">{c.nb_documents}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Tags */}
      {groupBy === 'none' && tags.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
            Tags <span className="text-gray-400 font-normal normal-case">({tags.length})</span>
          </h3>
          <input
            type="search"
            value={tagSearch}
            onChange={e => setTagSearch(e.target.value)}
            placeholder="Rechercher un tag…"
            className="w-full mb-2 px-2 py-1 text-xs border border-gray-200 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-400"
          />
          <div className="flex flex-wrap gap-1">
            {tagsFiltres.slice(0, TAGS_MAX).map(t => (
              <button
                key={t.tag}
                onClick={() => { filtrerTag(t.tag); setFiltresOpen(false) }}
                className={clsx(
                  'text-xs px-2 py-0.5 rounded-full transition-colors',
                  quickFilter?.tags?.includes(t.tag)
                    ? 'bg-blue-100 text-blue-700 font-medium'
                    : 'bg-gray-100 hover:bg-blue-50 hover:text-blue-700 text-gray-600',
                )}
              >
                {t.tag}
              </button>
            ))}
          </div>
          {tagsFiltres.length === 0 && (
            <p className="text-xs text-gray-400 mt-1">Aucun tag ne correspond à « {tagSearch} ».</p>
          )}
          {tagsFiltres.length > TAGS_MAX && (
            <p className="text-xs text-gray-400 mt-1">+{tagsFiltres.length - TAGS_MAX} autres — affine la recherche.</p>
          )}
        </div>
      )}

      {groupBy !== 'none' && (
        <p className="text-xs text-gray-400 leading-relaxed">
          Vue groupée par <strong>{groupBy}</strong> active. Repasse « Grouper par&nbsp;: Aucun »
          pour filtrer par catégorie ou tag ici.
        </p>
      )}
    </>
  )

  // Bouton « Filtres » sur mobile. Des photos sans catégorie ni tag ont quand même une année et un lieu.
  const filtresDisponibles = groupBy === 'none'

  return (
    <div className="flex h-full overflow-hidden">

      {/* ── Filtres latéraux — fixes sur bureau (≥ md), accessibles via un tiroir sur mobile. ── */}
      <aside className="hidden md:flex w-48 shrink-0 bg-white border-r border-gray-200 p-3 overflow-y-auto flex-col gap-4">
        {filtresContenu}
      </aside>

      {/* Tiroir de filtres sur mobile (< md) : ouvert par le bouton « Filtres » de la barre de recherche. */}
      {filtresOpen && (
        <Modale titre="Filtres" etiquette="Filtres" onFermer={() => setFiltresOpen(false)}
          disposition="tiroir-gauche" z={40} classeFond="md:hidden" classePanneau="w-64 max-w-[80%]"
          icone={<SlidersHorizontal size={15} className="text-gray-600" />}>
          <div className="flex flex-col gap-4">{filtresContenu}</div>
        </Modale>
      )}

      {/* ── Zone principale ──────────────────────────────── */}
      <div className="flex-1 flex flex-col overflow-hidden min-w-0">

        {/* Barre de recherche */}
        <div className="bg-white border-b border-gray-200 p-3">
          {/* Sous `sm`, le champ prend toute la première ligne et les boutons passent dessous. */}
          <form onSubmit={handleSearch} className="flex flex-wrap sm:flex-nowrap gap-2">
            <div className="w-full sm:w-auto sm:flex-1 relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                ref={inputRef}
                type="search"
                value={query}
                onChange={e => setQuery(e.target.value)}
                placeholder={assistantMode
                  ? (assistantSub === 'question'
                      ? 'Pose une question — ex. « Où travaillait Thomas en juillet 2018 ? »…'
                      : 'Décris ton besoin — ex. « trouve les factures EDF »…')
                  : 'Rechercher dans vos documents…'}
                className={clsx('w-full pl-9 pr-4 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2',
                  assistantMode ? 'border-violet-300 focus:ring-violet-400' : 'border-gray-200 focus:ring-blue-400')}
                autoFocus
              />
            </div>
            <button
              type="submit"
              disabled={!query.trim() || loading || assistantLoading || answerLoading}
              className={clsx('flex items-center gap-1.5 px-3 sm:px-4 py-2 text-white text-sm font-medium rounded-lg disabled:opacity-40 transition-colors',
                assistantMode ? 'bg-violet-600 hover:bg-violet-700' : 'bg-blue-600 hover:bg-blue-700')}
            >
              {assistantMode
                ? (assistantSub === 'question' ? <><Sparkles size={14} /> Répondre</> : <><Sparkles size={14} /> Proposer</>)
                : 'Rechercher'}
            </button>
            <button
              type="button"
              onClick={toutAfficher}
              className={clsx(
                'flex items-center gap-1.5 px-2.5 sm:px-3 py-2 text-sm font-medium rounded-lg border transition-colors',
                showAll ? 'bg-blue-50 text-blue-700 border-blue-300' : 'text-gray-600 border-gray-200 hover:bg-gray-50',
              )}
              title="Voir tous les documents indexés"
            >
              <List size={14} /> Tout afficher
            </button>
            <button
              type="button"
              onClick={ouvrirDossiers}
              aria-pressed={vueDossiers}
              className={clsx(
                'flex items-center gap-1.5 px-2.5 sm:px-3 py-2 text-sm font-medium rounded-lg border transition-colors',
                vueDossiers ? 'bg-blue-50 text-blue-700 border-blue-300' : 'text-gray-600 border-gray-200 hover:bg-gray-50',
              )}
              title="Parcourir les documents dossier par dossier"
            >
              <FolderTree size={14} /> Dossiers
            </button>
            {(results.length > 0 || query || assistantPieces || answer) && (
              <button
                type="button"
                onClick={() => { setQuery(''); clearResults(); setSelectedDocId(null); setShowAll(true); setAssistantPieces(null); setAnswer(null); setAfficherProposes(false) }}
                className="px-3 py-2 text-gray-400 hover:text-gray-700 border border-gray-200 rounded-lg"
                title="Effacer et revenir à la liste"
              >
                <X size={14} />
              </button>
            )}
          </form>

          {/* Mode de recherche + bascule Assistant IA */}
          <div className="flex items-center gap-1.5 mt-2 text-xs text-gray-500 flex-wrap">
            {/* Filtres (mobile uniquement) — le tiroir latéral remplace l'aside masqué < md */}
            {filtresDisponibles && (
              <button type="button" onClick={() => setFiltresOpen(true)}
                className="md:hidden flex items-center gap-1 px-2 py-0.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50">
                <SlidersHorizontal size={12} /> Filtres
              </button>
            )}
            {/* Simple ⇄ Assistant IA */}
            <div className="flex rounded-md border border-gray-200 overflow-hidden">
              <button type="button" onClick={() => setAssistantMode(false)}
                className={clsx('px-2 py-0.5 transition-colors', !assistantMode ? 'bg-blue-50 text-blue-700 font-medium' : 'text-gray-500 hover:bg-gray-50')}>
                Simple
              </button>
              <button type="button" onClick={() => setAssistantMode(true)}
                title="L'IA déduit les pièces attendues et regroupe les fichiers connus"
                className={clsx('flex items-center gap-1 px-2 py-0.5 transition-colors', assistantMode ? 'bg-violet-50 text-violet-700 font-medium' : 'text-gray-500 hover:bg-gray-50')}>
                <Sparkles size={11} /> Assistant IA
              </button>
            </div>
            {assistantMode ? (
              <>
                {/* Sous-mode : 📁 constituer un dossier | ❓ poser une question (E8) */}
                <div className="flex rounded-md border border-violet-200 overflow-hidden">
                  <button type="button" onClick={() => setAssistantSub('dossier')}
                    title="L'IA déduit les pièces attendues et regroupe les fichiers connus"
                    className={clsx('px-2 py-0.5 transition-colors', assistantSub === 'dossier' ? 'bg-violet-100 text-violet-700 font-medium' : 'text-gray-500 hover:bg-gray-50')}>
                    📁 Constituer un dossier
                  </button>
                  <button type="button" onClick={() => setAssistantSub('question')}
                    title="Pose une question ; l'IA compose une réponse ancrée dans tes documents"
                    className={clsx('px-2 py-0.5 transition-colors', assistantSub === 'question' ? 'bg-violet-100 text-violet-700 font-medium' : 'text-gray-500 hover:bg-gray-50')}>
                    ❓ Poser une question
                  </button>
                </div>
                <span className="text-gray-400">
                  {assistantSub === 'question'
                    ? <>Réponse <strong>ancrée</strong> dans tes documents (n'invente rien).</>
                    : <>L'IA propose les documents pertinents, <strong>groupés par pièce</strong>.</>}
                </span>
              </>
            ) : (
              <>
                <span className="ml-1">Recherche :</span>
                {SEARCH_TYPES.map(t => (
                  <button
                    key={t.value}
                    type="button"
                    onClick={() => {
                      if (t.value === searchType) return
                      setSearchType(t.value)
                      // Relance auto si une requête est saisie et qu'on est en mode résultats.
                      if (query.trim() && !showAll) { setShowAll(false); setAfficherProposes(false); search() }
                    }}
                    className={clsx(
                      'px-2 py-0.5 rounded-md transition-colors',
                      searchType === t.value ? 'bg-blue-50 text-blue-700 font-medium' : 'text-gray-500 hover:bg-gray-50',
                    )}
                  >
                    {t.label}
                  </button>
                ))}
              </>
            )}
          </div>
        </div>

        {/* Résultats */}
        <div className="flex-1 overflow-y-auto p-3">

          {/* Barre d'actions de masse — collée en haut de la liste (reste visible au défilement) */}
          {selection.ids.size > 0 && (
            <div className="sticky top-0 z-30 -mx-3 -mt-3 mb-3 px-4 py-2.5 bg-gray-900/95 backdrop-blur text-white shadow-lg flex items-center gap-3 flex-wrap justify-center">
              <span className="text-sm font-medium">{selection.ids.size} sélectionné{selection.ids.size > 1 ? 's' : ''}</span>
              <button type="button" onClick={() => selection.clear()} className="text-xs text-gray-300 hover:text-white">Tout désélectionner</button>
              <span className="w-px h-5 bg-gray-700" />
              {selection.ids.size >= 2 && (
                <button type="button" onClick={creerPresentation} disabled={creatingPres}
                  className="flex items-center gap-1.5 text-sm px-2.5 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-700 disabled:opacity-60"
                  title="Générer une présentation (diaporama IA) à partir des fichiers sélectionnés">
                  {creatingPres ? <Loader2 size={15} className="animate-spin" /> : <MonitorPlay size={15} />}
                  {creatingPres ? 'Génération…' : 'Créer une présentation'}
                </button>
              )}
              {regroupementsOuverts && (
              <button type="button" onClick={() => setRegroupNom('')}
                className="flex items-center gap-1.5 text-sm px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700"
                title="Regrouper ces documents pour une analyse IA réutilisable">
                <Layers size={15} /> Regroupement
              </button>
              )}
              <button type="button" onClick={() => setBulkAction('desindexer')}
                className="flex items-center gap-1.5 text-sm px-2.5 py-1.5 rounded-lg hover:bg-gray-800">
                <FolderMinus size={15} /> Désindexer
              </button>
              <button type="button" onClick={() => setBulkAction('corbeille')}
                className="flex items-center gap-1.5 text-sm px-2.5 py-1.5 rounded-lg bg-red-600 hover:bg-red-700">
                <Trash2 size={15} /> Corbeille
              </button>
            </div>
          )}

          {/* Présentation en attente : hors de la barre de sélection, qui disparaît si l'on désélectionne. */}
          {presJobId && <div className="mb-3"><FileIA jobId={presJobId} /></div>}

          {vueDossiers && <DossiersGED onOuvrirDocument={setSelectedDocId} />}

          {!vueDossiers && <>
          {(showAll || !assistantMode) && <PucesInfos choisis={filters} onChange={choisirInfos} />}

          {/* ── Mode parcourir (liste + vue groupée + filtre rapide) ── */}
          {showAll && (
            <AllDocumentsView
              key={refreshKey}
              filter={filtreListe}
              onClearFilter={() => setQuickFilter(null)}
              groupBy={groupBy}
              onGroupByChange={setGroupBy}
            />
          )}

          {/* ── Assistant IA · sous-mode « Poser une question » (E8) : réponse ancrée ── */}
          {!showAll && assistantMode && assistantSub === 'question' && (
            <AnswerCard answer={answer} loading={answerLoading} query={query}
              onOpen={id => setSelectedDocId(id)} carteDoc={carteJustificatif} />
          )}

          {/* ── Résultats « Assistant IA » · sous-mode « Constituer un dossier » (pièces regroupées) ── */}
          {!showAll && assistantMode && assistantSub === 'dossier' && assistantLoading && (
            <div className="flex flex-col items-center justify-center py-16 text-gray-400 gap-2 text-center">
              <Loader2 size={22} className="animate-spin text-violet-500" />
              <p className="text-sm text-gray-600">L'IA déduit les pièces attendues et cherche les fichiers…</p>
            </div>
          )}

          {!showAll && assistantMode && assistantSub === 'dossier' && !assistantLoading && assistantPieces && (() => {
            const totalProp = assistantPieces.reduce((n, p) => n + p.documents.length, 0)
            if (totalProp === 0) return (
              <p className="text-sm text-gray-400 py-12 text-center">Aucun fichier proposé pour « {query} ».</p>
            )
            return (
              <div className="space-y-4">
                <p className="text-xs text-gray-500">
                  Pour « <strong>{query}</strong> » — {totalProp} fichier{totalProp > 1 ? 's' : ''} proposé{totalProp > 1 ? 's' : ''},
                  regroupé{totalProp > 1 ? 's' : ''} par pièce attendue.
                </p>
                {assistantPieces.map((p, i) => (
                  <div key={i}>
                    <div className="flex items-center gap-1.5 mb-2 text-sm font-medium text-gray-700">
                      <FolderOpen size={14} className="text-amber-500" /> {p.libelle}
                      <span className="text-xs text-gray-400 font-normal">· {p.documents.length} proposé{p.documents.length > 1 ? 's' : ''}</span>
                    </div>
                    {p.documents.length === 0 ? (
                      <p className="text-xs text-gray-400 pl-5">Aucun fichier connu pour cette pièce.</p>
                    ) : (
                      <div className={clsx('grid gap-2',
                        selectedDocId ? 'grid-cols-1' : 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3')}>
                        {p.documents.map(carteProposition)}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )
          })()}

          {!showAll && assistantMode && assistantSub === 'dossier' && !assistantLoading && !assistantPieces && (
            <div className="flex flex-col items-center justify-center py-16 text-gray-300 gap-3">
              <Sparkles size={44} strokeWidth={1} className="text-violet-300" />
              <p className="text-sm">Assistant IA — décris ton besoin en langage naturel</p>
              <p className="text-xs">Ex. « trouve les factures EDF », « contrats signés en 2023 »…</p>
            </div>
          )}

          {!showAll && !assistantMode && loading && (
            <div className="flex justify-center py-12">
              <LoadingSpinner label="Recherche en cours…" />
            </div>
          )}

          {!showAll && !assistantMode && error && <p className="text-sm text-red-500 py-4 text-center">{error}</p>}

          {/* La recherche par le sens n'a pas eu lieu : le dire, sinon « 0 résultat » ou des
              résultats purement textuels se lisent comme une recherche complète. */}
          {!showAll && !assistantMode && !loading && query && semantiqueIndisponible && (
            <div role="status"
              className="mb-3 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-center gap-2">
              <span className="shrink-0">⚠️</span>
              <span className="flex-1">
                <strong>Recherche par le sens indisponible</strong> — le serveur IA ne répond pas
                (occupé ou arrêté).{' '}
                {repliTexte
                  ? 'Résultats affichés d’après le texte seul.'
                  : 'Ces résultats ne viennent que du texte : un document formulé autrement peut manquer.'}
              </span>
              <button type="button" onClick={() => search()}
                className="shrink-0 underline hover:no-underline">Réessayer</button>
            </div>
          )}

          {/* Ressources des Dossiers (plan GED-dossiers, lot 1) : à part, au-dessus des fichiers. */}
          {!showAll && !assistantMode && !loading && query && <RessourcesTrouvees ressources={ressources} />}
          {!showAll && !assistantMode && !loading && query && <EpisodesTrouves episodes={episodes} />}

          {!showAll && !assistantMode && !loading && results.length === 0 && query && (
            <p className="text-sm text-gray-400 py-12 text-center">
              {ressources.length + episodes.length > 0 ? 'Aucun fichier' : 'Aucun résultat'} pour « {query} »
            </p>
          )}

          {/* Des candidats existent, mais aucun ne passe le gate → on le dit, au lieu de faire
              passer des faux positifs pour des résultats. */}
          {!showAll && !assistantMode && !loading && aucunPertinent && !afficherProposes && (
            <div className="flex flex-col items-center justify-center py-16 gap-3 text-center">
              <Search size={40} strokeWidth={1} className="text-gray-300" />
              <div>
                <p className="text-sm font-medium text-gray-700">Aucun document pertinent pour « {query} »</p>
                <p className="text-xs text-gray-400 mt-1">
                  La recherche n'a rien trouvé qui corresponde vraiment à votre demande.
                </p>
              </div>
              <button type="button" onClick={() => setAfficherProposes(true)}
                className="text-xs px-3 py-1.5 rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50 transition-colors">
                Afficher quand même les {nbMasques} fichier{nbMasques > 1 ? 's' : ''} proposé{nbMasques > 1 ? 's' : ''}
              </button>
            </div>
          )}

          {!showAll && !assistantMode && !loading && results.length === 0 && !query && (
            <div className="flex flex-col items-center justify-center py-16 text-gray-300 gap-3">
              <Search size={44} strokeWidth={1} />
              <p className="text-sm">Recherche hybride full-text + sémantique</p>
              <p className="text-xs">Importez des documents puis lancez une recherche</p>
            </div>
          )}

          {!showAll && !assistantMode && visibles.length > 0 && (
            <>
              {afficherProposes && nbMasques > 0 && (
                <div className="mb-3 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 flex items-center gap-2">
                  <span className="shrink-0">⚠️</span>
                  <span className="flex-1">
                    Résultats peu pertinents — affichés à votre demande.
                    {nbPertinents > 0 && <> Les {nbPertinents} premiers restent les plus fiables.</>}
                  </span>
                  <button type="button" onClick={() => setAfficherProposes(false)}
                    className="shrink-0 underline hover:no-underline">Masquer</button>
                </div>
              )}
              <div className="flex items-center justify-between mb-3 gap-2 flex-wrap">
                <p className="text-xs text-gray-500">
                  {afficherProposes
                    ? <>{total} fichier{total > 1 ? 's' : ''} proposé{total > 1 ? 's' : ''} — mode {searchType}</>
                    : <>{nbPertinents} résultat{nbPertinents > 1 ? 's' : ''} pertinent{nbPertinents > 1 ? 's' : ''} — mode {searchType}</>}
                  {!afficherProposes && nbMasques > 0 && (
                    <button type="button" onClick={() => setAfficherProposes(true)}
                      className="ml-2 text-gray-400 underline hover:text-gray-600"
                      title="Afficher aussi les fichiers écartés par le filtre de pertinence">
                      +{nbMasques} moins pertinent{nbMasques > 1 ? 's' : ''}
                    </button>
                  )}
                </p>
                {visibles.some(r => placeDeLaPhoto(r.chemin_copie)) && <LienSynologyPhotos />}
                <div className="flex items-center gap-1.5">
                  <span className="text-xs text-gray-400">Grouper :</span>
                  <div className="flex rounded-md border border-gray-200 overflow-hidden text-xs">
                    {([['none', 'Aucun'], ['pertinence', 'Pertinence'], ['type', 'Type']] as const).map(([k, label]) => (
                      <button key={k} type="button" onClick={() => setGroupMode(k)}
                        title={k === 'type' ? 'Regrouper par type de fichier (PDF, Document, Image…)' : k === 'pertinence' ? 'Regrouper par tranches de pertinence' : 'Liste simple'}
                        className={clsx('px-2.5 py-1 transition-colors',
                          groupMode === k ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-50')}>
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              {groupMode !== 'none' ? (
                (groupMode === 'pertinence' ? groupesPertinence(visibles) : groupesType(visibles)).map(g => {
                  const ouvert = !pliees.has(g.key)
                  return (
                    <div key={g.key} className="mb-3">
                      <button type="button" onClick={() => basculerGroupe(g.key)}
                        className="w-full flex items-center gap-2 px-2 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50 rounded">
                        <ChevronDown size={15} className={clsx('text-gray-400 transition-transform shrink-0', !ouvert && '-rotate-90')} />
                        <span className="flex-1 text-left">{g.label}</span>
                        <span className="text-xs text-gray-400">({g.items.length})</span>
                      </button>
                      {ouvert && (
                        <div className={clsx('grid gap-2 mt-1',
                          selectedDocId ? 'grid-cols-1' : 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3')}>
                          {g.items.map(carteResultat)}
                        </div>
                      )}
                    </div>
                  )
                })
              ) : (
                <div className={clsx('grid gap-2',
                  selectedDocId ? 'grid-cols-1' : 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3')}>
                  {visibles.map(carteResultat)}
                </div>
              )}

              {/* Charger plus */}
              {hasMore && (
                <div className="flex justify-center mt-4">
                  <button
                    onClick={loadMore}
                    disabled={loadingMore}
                    className="flex items-center gap-2 px-5 py-2 text-sm text-blue-600 border border-blue-200 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors"
                  >
                    {loadingMore ? (
                      <LoadingSpinner size={14} />
                    ) : null}
                    {loadingMore ? 'Chargement…' : 'Charger plus de résultats'}
                  </button>
                </div>
              )}

              {!hasMore && visibles.length > 20 && (
                <p className="text-xs text-gray-400 text-center mt-4">
                  Tous les {visibles.length} résultats sont affichés
                </p>
              )}
            </>
          )}
          </>}
        </div>
      </div>

      {/* ── Panneau latéral fiche document ───────────────── */}
      {selectedDocId && (
        // Sous `md`, la fiche couvre l'écran : à côté, il ne restait à la liste qu'une bande de 40 px.
        <div className={clsx(VOLET_PLEIN_ECRAN, 'bg-white md:static md:z-auto md:w-80 md:shrink-0 overflow-hidden md:border-l border-gray-200')}>
          <FicheDocument
            documentId={selectedDocId}
            onClose={() => setSelectedDocId(null)}
            onUseInReport={handleUseInReport}
            onOpenDocument={setSelectedDocId}
          />
        </div>
      )}

      {/* Aperçu fichier (depuis un résultat de recherche) */}
      {preview && <DocumentPreview doc={preview} onClose={() => setPreview(null)} />}

      {/* Création d'un regroupement depuis la sélection */}
      {regroupNom !== null && (
        <Modale titre="Nouveau regroupement" onFermer={() => setRegroupNom(null)} occupe={creatingRegroup}
          icone={<Layers size={18} className="text-blue-600" />}
          actions={<>
            <button type="button" onClick={() => setRegroupNom(null)} disabled={creatingRegroup}
              className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-50">Annuler</button>
            <button type="button" onClick={creerRegroupement} disabled={creatingRegroup || !regroupNom.trim()}
              className="flex items-center gap-2 px-4 py-2 text-white text-sm rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50">
              {creatingRegroup ? <Loader2 size={16} className="animate-spin" /> : <Layers size={16} />} Créer
            </button>
          </>}>
          <p className="text-sm text-gray-600 mb-3">
            <strong>{selection.ids.size}</strong> document(s) seront regroupés pour une <strong>analyse IA réutilisable</strong>
            (consigne + modèle propres au groupe, rendu exportable).
          </p>
          <input type="text" autoFocus value={regroupNom} onChange={e => setRegroupNom(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') creerRegroupement() }}
            placeholder="Nom du regroupement (ex. Devis chantier 2026)"
            className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-400" />
        </Modale>
      )}

      {/* Confirmation action de masse */}
      {bulkAction && (
        <Modale titre={bulkAction === 'corbeille' ? 'Déplacer vers la corbeille' : 'Retirer de l\'index'}
          onFermer={() => setBulkAction(null)} occupe={bulkBusy}
          icone={bulkAction === 'corbeille' ? <Trash2 size={18} className="text-red-600" /> : <FolderMinus size={18} className="text-gray-600" />}
          actions={<>
            <button type="button" onClick={() => setBulkAction(null)} disabled={bulkBusy}
              className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-50">Annuler</button>
            <button type="button" onClick={confirmerBulk} disabled={bulkBusy}
              className={clsx('flex items-center gap-2 px-4 py-2 text-white text-sm rounded-lg disabled:opacity-50',
                bulkAction === 'corbeille' ? 'bg-red-600 hover:bg-red-700' : 'bg-gray-800 hover:bg-gray-900')}>
              {bulkBusy ? <Loader2 size={16} className="animate-spin" /> : null} Confirmer
            </button>
          </>}>
          <p className="text-sm text-gray-600">
            <strong>{selection.ids.size}</strong> fichier(s) vont être {bulkAction === 'corbeille'
              ? <>déplacés vers <strong>A-SUPPRIMER-MATOTEQUE</strong> (les fichiers ne sont <strong>pas supprimés</strong>, restaurables)</>
              : <>retirés de l'index (les <strong>fichiers du NAS ne sont pas touchés</strong>)</>}.
          </p>
        </Modale>
      )}
    </div>
  )
}
