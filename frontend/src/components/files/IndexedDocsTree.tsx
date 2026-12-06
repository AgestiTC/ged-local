/**
 * IndexedDocsTree — picker « Parcourir » de la page Créer.
 * Rendu de l'explorateur de dossiers commun (`components/explorateur/`) : on descend dossier par dossier
 * (fil d'Ariane + tableau), les FEUILLES sont les fichiers cochables → sélection du rapport (`documentStore`).
 * Chargement PARESSEUX par niveau (`/documents/tree`), via `useNiveaux`.
 * Le filtre bascule sur une recherche PLATE transverse (comportement de l'ancien picker).
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { formatOctets } from '../../utils/format'
import { FileText, Loader2, RefreshCw, Search } from 'lucide-react'
import { clsx } from 'clsx'
import { documentsApi, sourcesApi, suivreJob, extractApiError, type TreeFile, type FichierPlat } from '../../api'
import { useDocumentStore } from '../../stores/documentStore'
import { useToast } from '../common/Toast'
import { RepereSurveille, useDossiersSurveilles } from '../../hooks/useDossiersSurveilles'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import { useNiveaux } from '../explorateur/useNiveaux'
import type { Colonne, LigneDossier, SourceExplorateur } from '../explorateur/types'
import type { Document } from '../../types'


/** Une ligne : un dossier (poids = nombre de documents) ou un fichier (`fichier` renseigné). */
type LigneDocs = LigneDossier & { nb: number; fichier?: TreeFile }

// Plafond serveur de la liste récursive (`FICHIERS_PLAT_MAX`) : sert au message d'avertissement.
const LIMITE_PLAT = 20000

// Menu d'un dossier (icône de la colonne Actions).
type MenuDossier = { x: number; y: number; chemin: string; nom: string }

// Un dossier se traite seul s'il est SOUS une source réseau (partage ou plus bas) ou locale.
// La racine d'une source (`smb://hôte`) vaut « tout le NAS » : c'est ce que ce menu évite.
const dossierLancable = (chemin: string) => /^smb:\/\/[^/]+\/.+/.test(chemin) || chemin.startsWith('/')

interface Props {
  /**
   * Appelé quand on COCHE un dossier (pas quand on le décoche). Renvoie `true` s'il a pris en
   * charge ses documents (ex. Tableau comparatif : un candidat par sous-dossier) — ils ne sont
   * alors pas cochés ; `false` = cochage ordinaire.
   */
  onDossierCoche?: (chemin: string, nom: string) => Promise<boolean>
}

export default function IndexedDocsTree({ onDossierCoche }: Props = {}) {
  const toast = useToast()
  const { selectedIds, selectMany, deselectMany, toggleSelect, isSelected, deselectAll, memoriserMeta } = useDocumentStore()

  // Fichiers sous un dossier (récursif) — mémorisés pour cocher/décocher en cascade sans re-fetch.
  // Un niveau dont les fichiers dépassent le plafond serveur (2 000) : on le dit sous le tableau.
  const [niveauTronque, setNiveauTronque] = useState(false)
  // Dossiers dont la case est en cours de traitement (liste récursive en route) : un 2ᵉ clic impatient est ignoré.
  const enCours = useRef<Set<string>>(new Set())
  // Numéro de génération du cache : une liste récursive arrivée APRÈS une invalidation est périmée, on ne la garde pas.
  const generationCache = useRef(0)
  const [flatCache, setFlatCache] = useState<Record<string, FichierPlat[]>>({})

  const [filter, setFilter] = useState('')
  const [flatDocs, setFlatDocs] = useState<Document[]>([])
  const [flatLoading, setFlatLoading] = useState(false)
  // Afficher TOUT l'indexé (défaut) ou seulement ce qui porte du texte. Auparavant le filtre
  // « texte » était appliqué EN SILENCE : cet arbre montrait 94 documents là où « Paramètres →
  // Dossiers indexés » en annonçait 1067, et des dossiers entiers (01-bebe, FPA…) semblaient
  // avoir disparu. On montre désormais le même périmètre, en signalant l'inutilisable.
  const [masquerSansTexte, setMasquerSansTexte] = useState(false)

  // Même repère que dans Paramètres › Dossiers indexés : on voit ici ce que Matothèque surveille seule.
  const { surveillance } = useDossiersSurveilles()

  // Adaptateur de l'explorateur : un niveau de l'arbre des documents. Mémorisé sur le seul filtre « texte » :
  // en changer renvoie à la racine (nouvelle source) et relit tout, compteurs compris.
  const source = useMemo<SourceExplorateur<LigneDocs>>(() => ({
    racine: { libelle: 'Dossiers indexés', chemin: '' },
    enfants: async (prefixe: string) => {
      const d = await documentsApi.tree(prefixe, masquerSansTexte)
      setNiveauTronque(!!d.tronque)
      // Les fichiers cochés ici ne transitent pas par `fetchDocuments` : on mémorise leur
      // taille pour que l'estimation du contexte ne les compte pas comme inexistants.
      memoriserMeta(d.fichiers.map(f => ({ id: f.id, nom: f.nom, taille_octets: f.taille_octets, texte_longueur: f.texte_longueur })))
      return [
        ...d.dossiers.map(n => ({ chemin: n.chemin, nom: n.nom, est_dossier: true, poids: n.nb, nb: n.nb })),
        // Clé d'un fichier = son id (UUID) : unique, et c'est ce que le store de sélection attend.
        ...d.fichiers.map(f => ({ chemin: f.id, nom: f.nom, est_dossier: false, poids: 0, nb: 0, fichier: f })),
      ]
    },
  }), [masquerSansTexte]) // eslint-disable-line react-hooks/exhaustive-deps -- memoriserMeta (Zustand) et toast sont stables
  const { courant, fil, lignes, chargement, erreur, ouvrir, aller, recharger } = useNiveaux(source, {
    onErreur: () => toast.error('Chargement de l\'arborescence impossible'),
  })

  // Le filtre « texte » change les compteurs : les listes récursives mémorisées ne valent plus.
  useEffect(() => { generationCache.current++; setFlatCache({}) }, [masquerSansTexte])

  const [menu, setMenu] = useState<MenuDossier | null>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  // Dossiers dont une synchro / réindexation lancée d'ici est en cours (icône qui tourne).
  const [enSync, setEnSync] = useState<Set<string>>(new Set())
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  const ouvrirMenu = (x: number, y: number, chemin: string, nom: string) =>
    setMenu({ x: Math.min(x, window.innerWidth - 250), y: Math.min(y, window.innerHeight - 120), chemin, nom })

  // Fermeture : clic ailleurs, Échap, défilement ou redimensionnement (la position n'aurait plus de sens).
  useEffect(() => {
    if (!menu) return
    const fermer = () => setMenu(null)
    const surPression = (e: MouseEvent) => { if (!menuRef.current?.contains(e.target as Node)) fermer() }
    const surTouche = (e: KeyboardEvent) => { if (e.key === 'Escape') fermer() }
    window.addEventListener('mousedown', surPression)
    window.addEventListener('keydown', surTouche)
    window.addEventListener('scroll', fermer, true)
    window.addEventListener('resize', fermer)
    return () => {
      window.removeEventListener('mousedown', surPression)
      window.removeEventListener('keydown', surTouche)
      window.removeEventListener('scroll', fermer, true)
      window.removeEventListener('resize', fermer)
    }
  }, [menu])

  const lancer = async (action: 'sync' | 'index') => {
    if (!menu) return
    const { chemin, nom } = menu
    setMenu(null)
    try {
      const r = await sourcesApi.lancerDossier(chemin, action)
      if (r.deja_en_cours) toast.info(`« ${nom} » : ${r.message}`)
      else toast.success(`« ${nom} » : ${r.message}`)
      void suivreFin(r.job_id, chemin, nom, action)
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      toast.error(typeof detail === 'string' ? detail : 'Lancement impossible pour ce dossier')
    }
  }

  // Avant (04/11/2026), l'arbre gardait son cache : un dossier tout juste synchronisé
  // n'apparaissait qu'après un F5. On suit la tâche, et on relit le niveau courant à sa fin.
  const suivreFin = async (jobId: string, chemin: string, nom: string, action: 'sync' | 'index') => {
    setEnSync(s => new Set(s).add(chemin))
    try {
      // Lever une exception dans le rappel arrête le suivi si l'écran a été quitté.
      const job = await suivreJob(jobId, () => { if (!monte.current) throw new Error('démonté') }, 3000)
      if (!monte.current) return
      rafraichirEnPlaceRef.current()
      const libelle = action === 'sync' ? 'Synchronisation' : 'Réindexation'
      if (job.statut === 'completed') toast.success(`« ${nom} » : ${libelle} terminée, arborescence à jour`)
      else if (job.statut === 'failed') toast.error(`« ${nom} » : ${libelle} en échec${job.erreur ? ` (${job.erreur})` : ''}`)
    } catch { /* écran quitté, ou serveur injoignable : rien à relire */ } finally {
      if (monte.current) setEnSync(s => { const n = new Set(s); n.delete(chemin); return n })
    }
  }

  // Relecture SANS quitter le dossier où l'on est. Passe par une réf pour agir sur le niveau courant
  // quand la tâche se termine, pas sur celui du lancement.
  const rafraichirEnPlace = () => { generationCache.current++; setFlatCache({}); recharger() }
  const rafraichirEnPlaceRef = useRef(rafraichirEnPlace)
  rafraichirEnPlaceRef.current = rafraichirEnPlace

  // Filtre → recherche PLATE transverse (sur TOUS les indexés porteurs de texte). Débounce.
  useEffect(() => {
    if (!filter.trim()) { setFlatDocs([]); setFlatLoading(false); return }
    let annule = false   // une réponse tardive d'une frappe précédente ne doit pas écraser la dernière
    const t = setTimeout(async () => {
      setFlatLoading(true)
      try {
        const r = await documentsApi.list({ texte: true, q: filter.trim(), page: 1, page_size: 100 })
        if (!annule) setFlatDocs(r.documents)
      } catch { /* silencieux */ } finally { if (!annule) setFlatLoading(false) }
    }, 300)
    return () => { annule = true; clearTimeout(t) }
  }, [filter])

  // Récupère (et mémorise) les ids de tous les fichiers sous un dossier (récursif).
  const fichiersSousDossier = async (chemin: string): Promise<FichierPlat[]> => {
    if (flatCache[chemin]) return flatCache[chemin]
    const generation = generationCache.current
    const { fichiers, tronque } = await documentsApi.treeFlatComplet(chemin)
    if (tronque) {
      toast.info(`Dossier trop gros : seuls les ${LIMITE_PLAT.toLocaleString('fr-FR')} premiers documents ont été cochés`)
    }
    if (generation === generationCache.current) setFlatCache(c => ({ ...c, [chemin]: fichiers }))
    return fichiers
  }

  // Recherche plate : le document coché arrive sans passer par l'arbre — on enregistre sa taille au passage.
  const cocherPlat = (d: Document) => {
    if (!isSelected(d.id)) memoriserMeta([{ id: d.id, nom: d.nom, taille_octets: d.taille_octets }])
    toggleSelect(d.id)
  }

  // Case du dossier = CASCADE : coche tout son contenu ; re-cliquer décoche tout.
  const toggleDossier = async (chemin: string, nom: string) => {
    if (enCours.current.has(chemin)) return
    enCours.current.add(chemin)
    try {
      const fichiers = await fichiersSousDossier(chemin)
      const ids = fichiers.map(f => f.id)
      // Ce n'est pas une erreur : le dossier ne contient que des médias/scans sans texte
      // extrait. On l'explique (et la case se désactive ensuite, cf. `etatDossier`).
      if (ids.length === 0) {
        toast.info("Rien à cocher ici : ce dossier ne contient que des documents sans texte extrait (images, scans non océrisés). Un rapport a besoin de texte.")
        return
      }
      if (ids.every(id => isSelected(id))) { deselectMany(ids); toast.success(`${ids.length} fichier(s) décoché(s)`) }
      else if (!(await onDossierCoche?.(chemin, nom))) {
        // Registre des documents cochés : on garde taille et longueur de texte de CHAQUE fichier du dossier, pour que
        // l'estimation du contexte reste juste quel que soit le niveau affiché ensuite.
        memoriserMeta(fichiers)
        selectMany(ids); toast.success(`${ids.length} fichier(s) coché(s)`)
      }
    } catch { toast.error('Sélection du dossier impossible') } finally { enCours.current.delete(chemin) }
  }

  // État visuel de la case d'un dossier. 'inconnu' = pas encore calculé (liste récursive paresseuse) → non coché.
  // 'inutilisable' = on SAIT qu'il n'y a rien de sélectionnable dessous (que des documents sans
  // texte) → case désactivée, pour ne pas proposer une action qui ne peut rien faire.
  const etatDossier = (chemin: string): 'plein' | 'partiel' | 'vide' | 'inconnu' | 'inutilisable' => {
    const ids = flatCache[chemin]?.map(f => f.id)
    if (!ids) return 'inconnu'
    if (ids.length === 0) return 'inutilisable'
    const n = ids.filter(id => isSelected(id)).length
    return n === 0 ? 'vide' : n === ids.length ? 'plein' : 'partiel'
  }

  // Cases : les fichiers cochés du store + les dossiers entièrement cochés ; les dossiers à moitié cochés
  // sont « indéterminés ». Dépendances : tout ce que lit `etatDossier` (flatCache, selection) y figure.
  const { choisis, partiels } = useMemo(() => {
    const pleins = new Set<string>(selectedIds)
    const demi = new Set<string>()
    for (const l of lignes) {
      if (!l.est_dossier) continue
      const e = etatDossier(l.chemin)
      if (e === 'plein') pleins.add(l.chemin)
      else if (e === 'partiel') demi.add(l.chemin)
    }
    return { choisis: pleins, partiels: demi }
  }, [lignes, selectedIds, flatCache]) // eslint-disable-line react-hooks/exhaustive-deps -- etatDossier ne lit que flatCache et selectedIds, déjà listés

  // Une case change : on répartit par écart (fichier → sélection du store, dossier → cascade).
  const surChangement = (suivant: Set<string>) => {
    const parChemin = new Map(lignes.map(l => [l.chemin, l]))
    const agir = (chemin: string) => {
      const l = parChemin.get(chemin)
      if (!l) return
      if (l.fichier) toggleSelect(l.chemin)
      else void toggleDossier(l.chemin, l.nom)
    }
    for (const c of suivant) if (!choisis.has(c)) agir(c)
    for (const c of choisis) if (!suivant.has(c)) agir(c)
  }

  const colonnes: Colonne<LigneDocs>[] = [
    { cle: 'documents', titre: 'Documents', rendu: l => (l.est_dossier ? l.nb : null) },
    { cle: 'type', titre: 'Type · taille', alignement: 'gauche', rendu: l => (l.fichier
      ? `${l.fichier.extension.toUpperCase()} · ${formatOctets(l.fichier.taille_octets, { absent: '' })}` : null) },
    { cle: 'actions', titre: 'Actions', rendu: l => (l.est_dossier ? (
      // Même menu que l'ancien clic droit, mais VISIBLE : un clic droit ne se devine pas (ni ne se fait sur tablette).
      <button type="button" title="Synchroniser ou réindexer ce dossier"
        aria-label={`Synchroniser ou réindexer le dossier ${l.nom}`} aria-haspopup="menu"
        onClick={e => { const r = e.currentTarget.getBoundingClientRect(); ouvrirMenu(r.left, r.bottom + 2, l.chemin, l.nom) }}
        className="text-gray-400 hover:text-blue-600 focus:text-blue-600 focus:outline-none">
        <RefreshCw size={12} className={clsx(enSync.has(l.chemin) && 'animate-spin text-blue-600')} />
      </button>
    ) : null) },
  ]

  const sousNom = (l: LigneDocs) => {
    if (l.est_dossier) {
      const surv = surveillance(l.chemin)
      return surv ? <span className="flex items-center gap-1.5 mt-0.5"><RepereSurveille minutes={surv.minutes} direct={surv.direct} /></span> : null
    }
    const f = l.fichier
    if (!f || (f.exploitable !== false && !f.copie)) return null
    return (
      <span className="block text-[11px] text-amber-600">
        {f.exploitable === false && 'sans texte'}
        {f.exploitable === false && f.copie && ' · '}
        {f.copie && <span title="Même contenu qu'un document déjà indexé ailleurs">copie</span>}
      </span>
    )
  }

  const racineVide = !chargement && !erreur && lignes.length === 0 && fil.length === 1

  return (
    <div className="flex flex-col h-full gap-2">
      {/* En-tête */}
      <div className="flex items-center justify-between">
        <span className="text-xs text-gray-500 font-medium">
          {selectedIds.size > 0 ? `${selectedIds.size} sélectionné(s)` : 'Parcourir les dossiers indexés'}
        </span>
        <div className="flex items-center gap-2">
          {selectedIds.size > 0 && (
            <button type="button" onClick={deselectAll} className="text-xs text-gray-500 hover:text-gray-700">Tout désélectionner</button>
          )}
          <button type="button" onClick={rafraichirEnPlace}
            className="text-gray-400 hover:text-gray-600" title="Actualiser"><RefreshCw size={13} /></button>
        </div>
      </div>

      {/* Périmètre affiché — aligné par défaut sur « Paramètres → Dossiers indexés ». */}
      <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer"
        title="Par défaut, l'arbre montre exactement ce qui est indexé (comme Paramètres → Dossiers indexés). Coche pour ne garder que les documents utilisables dans un rapport.">
        <input type="checkbox" checked={masquerSansTexte} onChange={e => setMasquerSansTexte(e.target.checked)}
          className="w-3.5 h-3.5 accent-blue-600" />
        Masquer les documents sans texte
      </label>

      {/* Filtre (bascule en recherche plate) */}
      <div className="relative">
        <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-gray-400" />
        <input type="search" placeholder="Filtrer par nom (cherche dans tous)…" value={filter}
          onChange={e => setFilter(e.target.value)}
          className="w-full pl-7 pr-2 py-1.5 text-xs border border-gray-200 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-400" />
      </div>

      {/* Corps */}
      <div className="flex-1 overflow-y-auto min-h-0 -mr-1 pr-1">
        {filter.trim() ? (
          // Mode recherche plate
          <>
            {flatLoading && <p className="text-xs text-gray-400 py-3 flex items-center gap-1"><Loader2 size={12} className="animate-spin" /> Recherche…</p>}
            {!flatLoading && flatDocs.length === 0 && <p className="text-xs text-gray-400 py-3 text-center">Aucun document pour « {filter} ».</p>}
            {flatDocs.map(d => (
              <div key={d.id} onClick={() => cocherPlat(d)}
                className={clsx('flex items-start gap-2 py-1 px-1 rounded cursor-pointer text-xs',
                  isSelected(d.id) ? 'bg-blue-50' : 'hover:bg-gray-50')}>
                <input type="checkbox" checked={isSelected(d.id)} onChange={() => cocherPlat(d)} onClick={e => e.stopPropagation()}
                  className="w-3.5 h-3.5 accent-blue-600 mt-0.5 shrink-0" aria-label={`Sélectionner ${d.nom}`} />
                <FileText size={12} className="text-gray-400 mt-0.5 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="truncate font-medium text-gray-700">{d.nom}</p>
                  <p className="text-gray-400">{d.extension.toUpperCase()} · {formatOctets(d.taille_octets, { absent: '' })}</p>
                </div>
              </div>
            ))}
          </>
        ) : racineVide ? (
          <p className="text-xs text-gray-400 py-3 text-center">Aucun document indexé.</p>
        ) : (
          <ExplorateurDossiers<LigneDocs>
            fil={fil} onAller={aller}
            avantTableau={chargement && (
              <p className="text-xs text-gray-400 flex items-center gap-1"><Loader2 size={12} className="animate-spin" /> Chargement…</p>
            )}
            tableau={chargement && lignes.length === 0 ? null : {
              lignes, colonnes, sousNom,
              compact: true, titrePart: 'Part des documents', caseEnTete: false, dossiersDabord: true,
              onOuvrir: ouvrir,
              onFichier: l => toggleSelect(l.chemin),
              fichierCliquable: l => l.fichier?.exploitable !== false,
              mode: 'multiple', selection: { choisis, partiels, onChanger: surChangement },
              // `exploitable === false` : document indexé mais SANS texte extrait (média catalogué,
              // scan non océrisé…). On l'affiche — sinon l'arbre mentirait par omission — mais il
              // n'est pas cochable : il n'apporterait aucune matière à un rapport.
              selectionnable: l => (l.fichier ? l.fichier.exploitable !== false : etatDossier(l.chemin) !== 'inutilisable'),
              texteVide: erreur ? extractApiError(erreur, "Chargement de l'arborescence impossible")
                : courant ? 'Dossier vide.' : 'Aucun document indexé.',
            }} />
        )}
        {!filter.trim() && !racineVide && niveauTronque && (
          <p className="text-xs text-gray-400 py-1.5 px-1">… et d'autres fichiers (affichage limité à 2 000)</p>
        )}
      </div>

      {menu && (
        <div ref={menuRef} role="menu" aria-label={`Actions sur le dossier ${menu.nom}`}
          className="fixed z-50 w-60 rounded-md border border-gray-200 bg-white shadow-lg py-1 text-xs"
          style={{ left: menu.x, top: menu.y }}>
          <p className="px-3 py-1 text-gray-400 truncate" title={menu.chemin}>{menu.nom}</p>
          {dossierLancable(menu.chemin) ? (
            <>
              <button type="button" role="menuitem" autoFocus onClick={() => lancer('sync')}
                className="w-full flex items-start gap-2 px-3 py-1.5 text-left hover:bg-gray-50 focus:bg-gray-50 focus:outline-none">
                <RefreshCw size={13} className="mt-0.5 shrink-0 text-blue-600" />
                <span><span className="block font-medium text-gray-700">Synchroniser ce dossier</span>
                  <span className="block text-gray-400">Ne traite que les nouveautés et les changements</span></span>
              </button>
              <button type="button" role="menuitem" onClick={() => lancer('index')}
                className="w-full flex items-start gap-2 px-3 py-1.5 text-left hover:bg-gray-50 focus:bg-gray-50 focus:outline-none">
                <Search size={13} className="mt-0.5 shrink-0 text-blue-600" />
                <span><span className="block font-medium text-gray-700">Réindexer ce dossier</span>
                  <span className="block text-gray-400">Reparcourt tous ses fichiers (plus long)</span></span>
              </button>
            </>
          ) : (
            <p className="px-3 py-1.5 text-gray-500">
              {menu.chemin.startsWith('smb://')
                ? "Ici, c'est toute la source. Déplie-la et choisis un partage ou un dossier."
                : 'Cette source ne se synchronise pas dossier par dossier.'}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
