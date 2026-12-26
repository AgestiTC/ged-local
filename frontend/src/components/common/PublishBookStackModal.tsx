/**
 * PublishBookStackModal — Publier un contenu en page (tuto) sur le wiki BookStack
 * ==============================================================================
 * Réutilisable : on lui passe soit un `markdown` direct, soit un `documentId`
 * (le backend publiera alors le texte extrait du document).
 *
 * Lot 1a : la cible peut être un livre/chapitre **existant** OU **créé à la volée**
 * (+ bouton « Proposer » qui pré-remplit titre et emplacement via le LLM).
 */
import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, BookOpen, ExternalLink, Send, Sparkles } from 'lucide-react'
import { bookstackApi, type BookStackTargets, type PublicationWiki } from '../../api'
import { useToast } from './Toast'
import LoadingSpinner from './LoadingSpinner'
import Modale from './Modale'
import { alerteTitre, CLE_DERNIERE_CIBLE, cibleParDefaut, sansSaPage, type VerificationTitre } from '../../utils/wikiTitre'

interface PublishBookStackModalProps {
  isOpen: boolean
  onClose: () => void
  defaultTitle?: string
  /** Contenu Markdown à publier (prioritaire sur documentId) */
  markdown?: string
  /** Alternative : publier le texte extrait d'un document indexé */
  documentId?: string
  onPublished?: (pageUrl: string) => void
}

// Valeurs spéciales du sélecteur de cible (au-delà de "book:id" / "chapter:id").
const NEW_BOOK = '__new_book__'
const NEW_CHAPTER = '__new_chapter__'
const NEW_SHELF = '__new_shelf__'   // étagère à créer (au-delà de "shelf:id")

function extractApiError(e: unknown): string {
  if (e && typeof e === 'object') {
    const ax = e as { response?: { data?: { detail?: string } }; message?: string }
    if (ax.response?.data?.detail) return ax.response.data.detail
    if (ax.message) return ax.message
  }
  return 'Erreur inconnue'
}

export default function PublishBookStackModal({
  isOpen, onClose, defaultTitle = '', markdown, documentId, onPublished,
}: PublishBookStackModalProps) {
  const toast = useToast()
  const [titre, setTitre] = useState(defaultTitle)
  const [targets, setTargets] = useState<BookStackTargets | null>(null)
  const [loadingTargets, setLoadingTargets] = useState(false)
  const [cible, setCible] = useState('')          // "book:118" | "chapter:42" | NEW_BOOK | NEW_CHAPTER
  const [newBookName, setNewBookName] = useState('')
  const [newChapterName, setNewChapterName] = useState('')
  const [parentBook, setParentBook] = useState('') // pour NEW_CHAPTER : "book:118" | NEW_BOOK
  const [etagere, setEtagere] = useState('')       // '' (aucune) | "shelf:12" | NEW_SHELF
  const [newShelfName, setNewShelfName] = useState('')
  const [publishing, setPublishing] = useState(false)
  const [suggesting, setSuggesting] = useState(false)
  const [resultUrl, setResultUrl] = useState<string | null>(null)
  // Doublon de titre : vérifié 0,6 s après la dernière frappe ; une réponse tardive d'un ancien titre est ignorée.
  const [verif, setVerif] = useState<VerificationTitre | null>(null)
  // Document déjà publié : sa page, et le choix « mettre à jour » (par défaut) ou « nouvelle page ».
  const [publication, setPublication] = useState<PublicationWiki | null>(null)
  const [nouvellePage, setNouvellePage] = useState(false)
  const [miseAJour, setMiseAJour] = useState(false)
  // « Modèle de tuto » du wiki : coché pour un contenu rédigé (rapport, tuto), pas pour le texte
  // brut d'un document, qui n'est presque jamais une procédure.
  const [gabaritTuto, setGabaritTuto] = useState(Boolean(markdown))

  useEffect(() => { setTitre(defaultTitle) }, [defaultTitle])
  useEffect(() => { if (isOpen) setGabaritTuto(Boolean(markdown)) }, [isOpen, markdown])

  useEffect(() => {
    if (!isOpen) return
    setResultUrl(null)
    setLoadingTargets(true)
    setPublication(null)
    setNouvellePage(false)
    if (documentId && !markdown) bookstackApi.publication(documentId).then(setPublication).catch(() => {})
    bookstackApi.targets()
      .then(t => setTargets(t))
      .catch(e => toast.error(extractApiError(e)))
      .finally(() => setLoadingTargets(false))
  }, [isOpen, toast, documentId, markdown])

  useEffect(() => {
    setVerif(null)
    const t = titre.trim()
    if (!isOpen || !t) return
    let actuel = true
    const minuteur = window.setTimeout(() => {
      bookstackApi.titreExiste(t).then(v => { if (actuel) setVerif(v) }).catch(() => {})
    }, 600)
    return () => { actuel = false; window.clearTimeout(minuteur) }
  }, [titre, isOpen])
  const majPrevue = Boolean(publication) && !nouvellePage
  const alerte = alerteTitre(majPrevue ? sansSaPage(verif, publication?.page_id) : verif)

  // Options existantes : chapitres rattachés à leur livre.
  const options = useMemo(() => {
    if (!targets) return []
    const opts: Array<{ value: string; label: string }> = []
    for (const b of targets.books) {
      opts.push({ value: `book:${b.id}`, label: `📘 ${b.name}` })
      for (const c of targets.chapters.filter(ch => ch.book_id === b.id)) {
        opts.push({ value: `chapter:${c.id}`, label: `   └ 📑 ${c.name}` })
      }
    }
    return opts
  }, [targets])

  // Livre par défaut : le dernier emplacement utilisé dans ce navigateur, s'il existe encore.
  useEffect(() => {
    if (!isOpen || cible || options.length === 0) return
    const d = cibleParDefaut(window.localStorage.getItem(CLE_DERNIERE_CIBLE), options)
    if (d) setCible(d)
  }, [isOpen, options, cible])

  if (!isOpen) return null

  const hasContent = Boolean(markdown || documentId)

  const handleSuggest = async () => {
    setSuggesting(true)
    try {
      const s = await bookstackApi.suggest({
        markdown,
        document_id: markdown ? undefined : documentId,
      })
      if (s.titre) setTitre(s.titre)
      if (s.chapitre) {
        // Suggestion d'un chapitre → mode "nouveau chapitre".
        setCible(NEW_CHAPTER)
        setNewChapterName(s.chapitre)
        if (s.book_id) setParentBook(`book:${s.book_id}`)
        else if (s.nouveau_livre) { setParentBook(NEW_BOOK); setNewBookName(s.nouveau_livre) }
      } else if (s.book_id) {
        setCible(`book:${s.book_id}`)
      } else if (s.nouveau_livre) {
        setCible(NEW_BOOK)
        setNewBookName(s.nouveau_livre)
      }
      toast.success(s.raison ? `Proposition : ${s.raison}` : 'Proposition appliquée')
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSuggesting(false)
    }
  }

  // Construit la cible du payload de publication ; renvoie null si invalide.
  const buildTarget = (): Partial<{ book_id: number; chapter_id: number; new_book: string; new_chapter: string }> | null => {
    if (cible.startsWith('book:')) return { book_id: Number(cible.slice(5)) }
    if (cible.startsWith('chapter:')) return { chapter_id: Number(cible.slice(8)) }
    if (cible === NEW_BOOK) {
      if (!newBookName.trim()) return null
      return { new_book: newBookName.trim() }
    }
    if (cible === NEW_CHAPTER) {
      if (!newChapterName.trim()) return null
      const t: Record<string, string | number> = { new_chapter: newChapterName.trim() }
      if (parentBook.startsWith('book:')) t.book_id = Number(parentBook.slice(5))
      else if (parentBook === NEW_BOOK && newBookName.trim()) t.new_book = newBookName.trim()
      else return null  // chapitre sans livre parent
      return t
    }
    return null
  }

  const handlePublish = async () => {
    if (!titre.trim()) { toast.error('Indiquez un titre.'); return }
    const target = majPrevue ? {} : buildTarget()
    if (!target) { toast.error('Précisez un emplacement valide (livre/chapitre).'); return }
    // Étagère (optionnelle) : shelf_id existant, ou new_shelf à créer.
    const shelf: Partial<{ shelf_id: number; new_shelf: string }> = {}
    if (etagere.startsWith('shelf:')) shelf.shelf_id = Number(etagere.slice(6))
    else if (etagere === NEW_SHELF && newShelfName.trim()) shelf.new_shelf = newShelfName.trim()
    setPublishing(true)
    try {
      const res = await bookstackApi.publish({
        titre: titre.trim(),
        markdown,
        document_id: markdown ? undefined : documentId,
        ...target,
        ...(majPrevue ? {} : shelf),
        ...(publication && nouvellePage ? { nouvelle_page: true } : {}),
        ...(gabaritTuto ? { gabarit_tuto: true } : {}),
      })
      if (cible.startsWith('book:') || cible.startsWith('chapter:')) window.localStorage.setItem(CLE_DERNIERE_CIBLE, cible)
      setMiseAJour(res.mode === 'mise_a_jour')
      setResultUrl(res.page_url)
      toast.success(res.mode === 'mise_a_jour' ? 'Page du wiki mise à jour' : 'Tuto publié sur le wiki')
      onPublished?.(res.page_url)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setPublishing(false)
    }
  }

  const inputCls = 'w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-purple-400'
  const selectCls = inputCls + ' bg-white'

  return (
    <Modale titre="Publier sur le wiki" onFermer={onClose} largeur="md" classeFond="bg-black/50"
      icone={<BookOpen size={18} className="text-purple-600" />}>
        {resultUrl ? (
          <div className="space-y-4">
            <p className="text-sm text-gray-600">{miseAJour ? 'La page a été mise à jour dans le wiki (une révision est gardée).' : 'La page a été créée dans le wiki.'}</p>
            <a
              href={resultUrl} target="_blank" rel="noreferrer"
              className="flex items-center gap-2 text-sm text-purple-700 hover:underline break-all"
            >
              <ExternalLink size={14} className="shrink-0" /> {resultUrl}
            </a>
            <div className="flex justify-end">
              <button onClick={onClose} className="px-4 py-2 text-sm bg-gray-100 rounded-lg hover:bg-gray-200">Fermer</button>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {publication && (
              <div className="text-xs text-purple-900 bg-purple-50 border border-purple-100 rounded-md px-2 py-1.5 space-y-1" role="note">
                <p>
                  Déjà publié dans le wiki :{' '}
                  <a href={publication.page_url} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-purple-950">
                    {publication.titre}
                  </a>
                  {publication.publie_le ? ` (le ${new Date(publication.publie_le).toLocaleDateString('fr-FR')})` : ''}.
                </p>
                <label className="flex items-center gap-1.5">
                  <input type="radio" name="republier" checked={!nouvellePage} onChange={() => setNouvellePage(false)} />
                  Mettre à jour cette page (elle reste où elle est)
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="radio" name="republier" checked={nouvellePage} onChange={() => setNouvellePage(true)} />
                  Créer une nouvelle page
                </label>
              </div>
            )}
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs text-gray-500">Titre de la page *</label>
                <button
                  type="button"
                  onClick={handleSuggest}
                  disabled={suggesting || !hasContent}
                  title="Proposer un titre et un emplacement (IA)"
                  className="flex items-center gap-1 text-xs text-purple-600 hover:text-purple-800 disabled:opacity-40"
                >
                  {suggesting ? <LoadingSpinner size={12} /> : <Sparkles size={12} />} Proposer
                </button>
              </div>
              <input
                type="text" value={titre} onChange={e => setTitre(e.target.value)}
                placeholder="Ex : Installation de Vaultwarden"
                className={inputCls}
              />
              {alerte?.niveau === 'doublon' && verif && (
                <div className="mt-1.5 text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-md px-2 py-1.5" role="alert">
                  <p className="flex items-center gap-1"><AlertTriangle size={12} className="shrink-0" /> {alerte.texte}</p>
                  <ul className="mt-1 space-y-0.5">
                    {verif.pages.map(p => (
                      <li key={p.id}>
                        <a href={p.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline underline-offset-2 hover:text-amber-950">
                          <ExternalLink size={11} /> {p.titre}{p.livre ? ` — ${p.livre}` : ''}
                        </a>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1 text-amber-800">Changez le titre, ou publiez quand même : une seconde page sera créée.</p>
                </div>
              )}
              {alerte?.niveau === 'inconnu' && <p className="mt-1 text-[11px] text-gray-400">{alerte.texte}</p>}
            </div>

            {!majPrevue && (<>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Emplacement (livre ou chapitre) *</label>
              {loadingTargets ? (
                <div className="py-2"><LoadingSpinner size={16} label="Chargement des livres…" /></div>
              ) : (
                <select aria-label="Emplacement de publication" value={cible} onChange={e => setCible(e.target.value)} className={selectCls}>
                  <option value="">— Choisir une cible —</option>
                  <option value={NEW_BOOK}>➕ Nouveau livre…</option>
                  <option value={NEW_CHAPTER}>➕ Nouveau chapitre…</option>
                  {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              )}
            </div>

            {cible === NEW_BOOK && (
              <div>
                <label className="block text-xs text-gray-500 mb-1">Nom du nouveau livre *</label>
                <input
                  type="text" value={newBookName} onChange={e => setNewBookName(e.target.value)}
                  placeholder="Ex : Infrastructure réseau" className={inputCls}
                />
              </div>
            )}

            {cible === NEW_CHAPTER && (
              <div className="space-y-3">
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Nom du nouveau chapitre *</label>
                  <input
                    type="text" value={newChapterName} onChange={e => setNewChapterName(e.target.value)}
                    placeholder="Ex : Sauvegardes" className={inputCls}
                  />
                </div>
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Dans le livre *</label>
                  <select aria-label="Livre parent du nouveau chapitre" value={parentBook} onChange={e => setParentBook(e.target.value)} className={selectCls}>
                    <option value="">— Choisir un livre —</option>
                    <option value={NEW_BOOK}>➕ Nouveau livre…</option>
                    {targets?.books.map(b => (
                      <option key={b.id} value={`book:${b.id}`}>📘 {b.name}</option>
                    ))}
                  </select>
                </div>
                {parentBook === NEW_BOOK && (
                  <div>
                    <label className="block text-xs text-gray-500 mb-1">Nom du nouveau livre *</label>
                    <input
                      type="text" value={newBookName} onChange={e => setNewBookName(e.target.value)}
                      placeholder="Ex : Infrastructure réseau" className={inputCls}
                    />
                  </div>
                )}
              </div>
            )}

            <div>
              <label className="block text-xs text-gray-500 mb-1">Étagère (optionnel)</label>
              <select aria-label="Étagère où ranger le livre" value={etagere} onChange={e => setEtagere(e.target.value)} className={selectCls}>
                <option value="">— Aucune —</option>
                <option value={NEW_SHELF}>➕ Nouvelle étagère…</option>
                {targets?.shelves?.map(s => (
                  <option key={s.id} value={`shelf:${s.id}`}>🗄️ {s.name}</option>
                ))}
              </select>
              <p className="text-[11px] text-gray-400 mt-1">Regroupe le livre de cette page dans une étagère du wiki.</p>
            </div>

            {etagere === NEW_SHELF && (
              <div>
                <label className="block text-xs text-gray-500 mb-1">Nom de la nouvelle étagère *</label>
                <input
                  type="text" value={newShelfName} onChange={e => setNewShelfName(e.target.value)}
                  placeholder="Ex : Projets AgestiTC" className={inputCls}
                />
              </div>
            )}

            </>)}

            <label className="flex items-start gap-2 text-sm text-gray-700">
              <input type="checkbox" className="mt-0.5" checked={gabaritTuto} onChange={e => setGabaritTuto(e.target.checked)} />
              <span>
                Mettre en forme selon le « Modèle de tuto » du wiki
                <span className="block text-[11px] text-gray-400">
                  Titre en tête, encart Prérequis, sections numérotées « 1. », « 2. » séparées par un trait,
                  encarts 💡 ⚠️ 🔒 ℹ️, langue sur chaque bloc de code. Rien n&apos;est réécrit.
                </span>
              </span>
            </label>

            <p className="text-xs text-gray-400">
              {markdown
                ? gabaritTuto ? 'Le contenu généré sera publié mis en forme.' : 'Le contenu généré sera publié tel quel (Markdown).'
                : 'Le texte extrait du document sera publié comme contenu de la page.'}
            </p>

            <div className="flex gap-2 justify-end pt-1">
              <button onClick={onClose} disabled={publishing} className="px-4 py-2 text-sm text-gray-600 hover:bg-gray-100 rounded-lg">
                Annuler
              </button>
              <button
                onClick={handlePublish} disabled={publishing || loadingTargets}
                className="flex items-center gap-1.5 px-4 py-2 text-sm bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
              >
                {publishing ? <LoadingSpinner size={14} /> : <Send size={14} />}
                {publishing ? 'Publication…' : majPrevue ? 'Mettre à jour' : alerte?.niveau === 'doublon' ? 'Publier quand même' : 'Publier'}
              </button>
            </div>
          </div>
        )}
    </Modale>
  )
}
