/**
 * Une note, page par page : le manuscrit à gauche, la transcription à droite.
 */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { ArrowLeft, ChevronLeft, ChevronRight, Eye, FolderInput, Loader2, RefreshCw, Trash2 } from 'lucide-react'
import { extractApiError } from '../../api'
import { remarkableApi, type NoteDetail, type PageRemarkable } from '../../api/remarkable'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import TexteDePage from './TexteDePage'

const bouton = 'flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-300 hover:bg-gray-50 disabled:opacity-50'

function suffixe(p: PageRemarkable): string {
  if (p.texte_precedent !== null) return ' — à revoir'
  if (p.doute) return ' — à vérifier'
  if (p.corrigee) return ' — corrigée'
  if (p.vide) return ' — vide'
  return p.lue ? '' : ' — pas lue'
}

export default function FicheNote({ noteId, version, onFermer, onChange }: {
  noteId: string
  /** Change quand la liste a vu la note évoluer : on relit. */
  version: string
  onFermer: () => void; onChange: () => void
}) {
  const toast = useToast()
  const aller = useNavigate()
  const [note, setNote] = useState<NoteDetail | null>(null)
  const [numero, setNumero] = useState(1)
  const [occupe, setOccupe] = useState(false)

  const charger = useCallback(async () => {
    try { setNote(await remarkableApi.detail(noteId)) } catch (e) { toast.error(extractApiError(e, 'Note introuvable')) }
  }, [noteId, toast])
  useEffect(() => { void charger() }, [charger, version])

  if (!note) return <div className="py-16 text-center text-gray-400"><Loader2 className="animate-spin mx-auto" /></div>
  const page = note.pages.find(p => p.numero === numero) ?? note.pages[0]
  const majPage = (n: number) => (c: Partial<PageRemarkable>) => {
    setNote(x => x && { ...x, pages: x.pages.map(p => (p.numero === n ? { ...p, ...c } : p)) })
    onChange()
  }
  const agir = async (f: () => Promise<unknown>) => {
    setOccupe(true)
    try { await f(); await charger(); onChange() } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const lire = (tout: boolean) => agir(async () => {
    if (tout && !await confirmerTexte("Relire toute la note avec l'IA ?\nTes corrections seront mises de côté, page par page : tu pourras les reprendre.", 'Relire')) return
    toast.info((await remarkableApi.lire(note.id, tout)).message)
  })
  const ranger = async () => {
    setOccupe(true)
    try {
      await remarkableApi.ranger(note.id)
      toast.success("Note mise dans la boîte à scans : l'IA propose où la ranger.")
      aller('/scans')
    } catch (e) { toast.error(extractApiError(e)); setOccupe(false) }
  }
  const retirer = async () => {
    if (!await confirmerTexte('Retirer cette note de la liste ?\nSa copie dans Matothèque est effacée.', 'Retirer')) return
    try { await remarkableApi.retirer(note.id); onChange(); onFermer() } catch (e) { toast.error(extractApiError(e)) }
  }
  const suivre = (v: boolean) => void agir(() => remarkableApi.suivre(note.id, v))

  return (
    <div className="flex flex-col gap-3 min-w-0">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={onFermer} className={`${bouton} lg:hidden`}><ArrowLeft size={13} /> Notes</button>
        <div className="flex-1 min-w-[10rem]">
          <h2 className="font-semibold truncate" title={note.nom}>{note.nom}</h2>
          <p className="text-xs text-gray-500 truncate">
            {note.dossier || 'Sans dossier'} · {note.nb_pages} page(s){!note.presente && note.origine === 'tablette' ? " · n'est plus sur la tablette" : ''}
          </p>
        </div>
        {note.document_id && <Link to={`/ged?doc=${note.document_id}`} className={bouton}><Eye size={13} /> Voir dans la GED</Link>}
        {note.statut === 'transcrite' && note.pages.some(p => p.modele) && (
          <button type="button" className={bouton} disabled={occupe} onClick={() => void lire(true)}><RefreshCw size={13} /> Relire</button>
        )}
        {note.statut === 'transcrite' && note.rangement === 'boite' && (
          <Link to="/scans" className={bouton}><FolderInput size={13} /> À valider dans Scans</Link>
        )}
        {note.statut === 'transcrite' && note.rangement !== 'boite' && (
          <button type="button" disabled={occupe} onClick={() => void ranger()}
            className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-50"
            title="L'IA propose un nom, un dossier et des étiquettes ; rien ne bouge sans ta validation">
            <FolderInput size={13} /> {note.rangement === 'range' ? 'Ranger ailleurs' : 'Ranger'}
          </button>
        )}
      </div>

      {note.erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-2">{note.erreur}</p>}
      {note.statut === 'nouvelle' && (
        <div className="text-sm text-gray-600 border border-gray-200 rounded-lg p-4 space-y-2 bg-white">
          <p>{note.suivie ? 'Cette note sera copiée à la prochaine synchronisation, tablette réveillée.'
            : "Cette note n'est pas suivie : elle n'est ni copiée ni lue."}</p>
          {!note.suivie && <button type="button" className={bouton} disabled={occupe} onClick={() => suivre(true)}>Copier et lire cette note</button>}
        </div>
      )}
      {note.statut === 'rendue' && (
        <div className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-2 flex flex-wrap items-center gap-2">
          <span className="flex-1">Lecture par l'IA en attente ou en cours : {note.pages_lues} page(s) sur {note.nb_pages}.</span>
          <button type="button" className={bouton} disabled={occupe} onClick={() => void lire(false)}>Lire maintenant</button>
        </div>
      )}

      {page && (
        <>
          <nav className="flex items-center gap-2 text-sm" aria-label="Pages de la note">
            <button type="button" className={bouton} disabled={page.numero <= 1} onClick={() => setNumero(page.numero - 1)} aria-label="Page précédente"><ChevronLeft size={14} /></button>
            <select value={page.numero} onChange={e => setNumero(Number(e.target.value))} aria-label="Page"
              className="border border-gray-300 rounded-md px-2 py-1 text-sm bg-white">
              {note.pages.map(p => <option key={p.numero} value={p.numero}>{`Page ${p.numero} / ${note.pages.length}${suffixe(p)}`}</option>)}
            </select>
            <button type="button" className={bouton} disabled={page.numero >= note.pages.length} onClick={() => setNumero(page.numero + 1)} aria-label="Page suivante"><ChevronRight size={14} /></button>
          </nav>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-start">
            <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
              <img src={remarkableApi.urlImage(note.id, page)} alt={`Page ${page.numero} manuscrite`} className="w-full h-auto" />
            </div>
            <TexteDePage key={`${page.numero}-${page.empreinte}-${page.lue}`} noteId={note.id} page={page} onChange={majPage(page.numero)} />
          </div>
        </>
      )}

      <div className="flex flex-wrap gap-3 text-xs">
        {note.suivie && note.origine === 'tablette' && note.presente && (
          <button type="button" className="text-gray-500 underline" disabled={occupe} onClick={() => suivre(false)}>Ne plus suivre cette note</button>
        )}
        {!note.suivie && note.statut !== 'nouvelle' && (
          <button type="button" className="text-gray-500 underline" disabled={occupe} onClick={() => suivre(true)}>Suivre à nouveau cette note</button>
        )}
        {!note.document_id && (note.origine === 'depot' || !note.presente) && (
          <button type="button" className="text-red-700 underline flex items-center gap-1" disabled={occupe}
            onClick={() => void retirer()}><Trash2 size={12} /> Retirer de la liste</button>
        )}
      </div>
    </div>
  )
}
