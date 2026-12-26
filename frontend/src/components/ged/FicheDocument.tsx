/**
 * FicheDocument — Fiche complète d'un document dans la GED
 * Affiche métadonnées, résumé éditable, tags, entités, versions.
 * Onglets : Métadonnées | Texte extrait
 */
import { useEffect, useRef, useState } from 'react'
import {
  X, FileText, FolderOpen, Clock, Hash, HardDrive, CalendarPlus, PenLine,
  RefreshCw, ExternalLink, CalendarDays, MapPin, PartyPopper, Globe, Shield, AlignLeft, Copy, Check, Bot, Loader2, Link2, Mail, Share2,
  BookOpen,
} from 'lucide-react'
import { bookstackApi, documentsApi, dossiersApi, extractApiError, suivreJob } from '../../api'
import type { Document, MetadonneeIA } from '../../types'
import { copierTexte as copyToClipboard } from '../../utils/clipboard'
import { chaineSansContenu, enrichissementTermine, statutDocument, suivreChaine } from '../../utils/chaineJobs'
import TagManager from './TagManager'
import CategorieFiche from './CategorieFiche'
import MarqueCorrection from './MarqueCorrection'
import VersionHistory from './VersionHistory'
import { Link } from 'react-router-dom'
import DocumentLinks from './DocumentLinks'
import LoadingSpinner from '../common/LoadingSpinner'
import { useToast } from '../common/Toast'
import { useDocumentStore } from '../../stores/documentStore'
import { formatOctets } from '../../utils/format'
import { infosLisibles } from '../../utils/filtresInfos'
import Modale from '../common/Modale'
import { useAuthStore } from '../../stores/authStore'
import PartagerAvec from './PartagerAvec'
import PlaceSynologyPhotos from './PlaceSynologyPhotos'
import EnvoyerTablette from '../remarkable/EnvoyerTablette'
import PropositionsDossiers from '../dossiers/PropositionsDossiers'
import PublishBookStackModal from '../common/PublishBookStackModal'
import { estEnfant } from '../../utils/acces'
import { useModuleOuvert } from '../../hooks/useModuleOuvert'
import { nomSansExtension, peutPublierAuWiki } from '../../utils/wikiTitre'

interface Props {
  documentId: string
  onClose: () => void
  onUseInReport?: (id: string) => void
  onOpenDocument?: (id: string) => void  // ouvrir la fiche d'un document lié
}

type Tab = 'meta' | 'texte'

/** Formate une date ISO en jj/mm/aaaa (renvoie la chaîne brute si non parsable, null si vide). */
function formatDate(s?: string): string | null {
  if (!s) return null
  const d = new Date(s)
  return isNaN(d.getTime()) ? s : d.toLocaleDateString('fr-FR')
}

function Badge({ children, color = 'gray' }: { children: React.ReactNode; color?: string }) {
  const styles: Record<string, string> = {
    gray: 'bg-gray-100 text-gray-600',
    blue: 'bg-blue-50 text-blue-700',
    green: 'bg-green-50 text-green-700',
    yellow: 'bg-yellow-50 text-yellow-700',
    red: 'bg-red-50 text-red-600',
  }
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full ${styles[color] ?? styles.gray}`}>
      {children}
    </span>
  )
}

/** Date, lieu et évènement ; une proposition est dite « à valider » (Rangement › Plan). */
function InfosDuFichier({ infos }: { infos: Document['infos_detail'] }) {
  if (!infos) return null
  const { date, lieu, evenement, position } = infos
  const lignes = [
    date && { icone: CalendarDays, titre: 'Date', texte: infosLisibles({ date: date.valeur, precision: date.precision }), connue: date.connue },
    lieu && { icone: MapPin, titre: 'Lieu', texte: infosLisibles({ lieu: lieu.valeur, pays: lieu.pays }), connue: lieu.connue },
    evenement && { icone: PartyPopper, titre: 'Évènement', texte: evenement.valeur, connue: evenement.connue },
  ].filter(l => !!l)
  return (
    <>
      {lignes.map(({ icone: Icone, titre, texte, connue }) => (
        <div key={titre} className="flex items-start gap-2">
          <Icone size={11} className="text-gray-400 shrink-0 mt-0.5" />
          <span className="min-w-0 break-words">{titre} : <strong className="font-medium text-gray-800">{texte}</strong>
            {!connue && <span className="ml-1.5 text-amber-700">à valider</span>}</span>
        </div>
      ))}
      {position && (
        <div className="flex items-center gap-2" title="Écrite par l'appareil photo">
          <MapPin size={11} className="text-gray-400 shrink-0" />
          <span>Position : {position.map(x => x.toFixed(5)).join(', ')}</span>
        </div>
      )}
    </>
  )
}

const STATUT: Record<string, { label: string; color: string }> = {
  enriched: { label: 'Enrichi par IA', color: 'green' },
  extracted: { label: '⏳ En cours d\'analyse', color: 'yellow' },
  pending: { label: '⏳ En cours d\'analyse', color: 'yellow' },
  catalogued: { label: 'Média (catalogué)', color: 'blue' },
  error: { label: 'Erreur', color: 'red' },
}

export default function FicheDocument({ documentId, onClose, onUseInReport, onOpenDocument }: Props) {
  const [doc, setDoc] = useState<Document | null>(null)
  const [meta, setMeta] = useState<MetadonneeIA | null>(null)
  const [loading, setLoading] = useState(true)
  const [activeTab, setActiveTab] = useState<Tab>('meta')
  const [texte, setTexte] = useState<string | null>(null)
  const [texteLoading, setTexteLoading] = useState(false)
  const [copied, setCopied] = useState(false)
  const [editingResume, setEditingResume] = useState(false)
  const [resumeEdit, setResumeEdit] = useState('')
  const [savingResume, setSavingResume] = useState(false)
  // Partager exige une session d'administrateur (le serveur inscrit qui ouvre quoi à qui).
  const peutPartager = useAuthStore(s => s.authActive && s.utilisateur?.role === 'admin')
  // Publier le texte extrait dans le wiki (ouvert à tous sauf aux enfants, comme /api/bookstack côté serveur).
  // Menus fermés à la personne (plan menus par personne) : les blocs du wiki, des dossiers et des liens disparaissent.
  const wikiOuvert = useModuleOuvert('wiki')
  const dossiersOuverts = useModuleOuvert('dossiers')
  const liensOuverts = useModuleOuvert('liens')
  // Pas de wiki pour l'enfant (comme /api/bookstack côté serveur), ni pour qui l'a fermé.
  const sansWiki = useAuthStore(estEnfant) || !wikiOuvert
  const [publier, setPublier] = useState(false)
  // La page du wiki déjà publiée pour ce document (lien « publié dans le wiki »).
  const [pageWiki, setPageWiki] = useState<string | null>(null)
  useEffect(() => {
    setPageWiki(null)
    if (!doc?.id || sansWiki) return
    let actuel = true
    bookstackApi.publication(doc.id).then(p => { if (actuel) setPageWiki(p?.page_url ?? null) }).catch(() => {})
    return () => { actuel = false }
  }, [doc?.id, sansWiki])
  const [partage, setPartage] = useState(false)
  const toast = useToast()
  const { relaunchExtraction, selectDocument } = useDocumentStore()

  useEffect(() => {
    setLoading(true)
    setActiveTab('meta')
    setTexte(null)
    Promise.all([
      documentsApi.get(documentId),
      documentsApi.getMetadata(documentId).catch(() => null),
    ]).then(([d, m]) => {
      setDoc(d)
      setMeta(m)
    }).catch(() => { setDoc(null); setMeta(null) })   // dit dans le corps de la fiche
      .finally(() => setLoading(false))
  }, [documentId])

  // Chargement paresseux du texte extrait (seulement à l'activation de l'onglet)
  useEffect(() => {
    if (activeTab !== 'texte' || texte !== null || texteLoading) return
    setTexteLoading(true)
    documentsApi.getText(documentId)
      // Tika renvoie souvent plusieurs sauts de ligne en tête → on retire l'espace initial.
      .then(r => setTexte((r.texte || '').replace(/^\s+/, '')))
      .catch(() => setTexte(''))
      .finally(() => setTexteLoading(false))
  }, [activeTab, documentId, texte, texteLoading])

  const sauvegarderResume = async () => {
    if (!doc) return
    setSavingResume(true)
    try {
      const updated = await documentsApi.patchMetadata(doc.id, { resume: resumeEdit })
      setMeta(updated)
      setEditingResume(false)
      toast.success('Résumé mis à jour')
    } catch {
      toast.error('Erreur mise à jour résumé')
    } finally {
      setSavingResume(false)
    }
  }

  // Métadonnées « vides » de base — pour annoter un fichier qui n'en a AUCUNE (photo cataloguée) :
  // le PATCH backend crée alors la ligne, et on met l'état local à jour sans le perdre.
  const baseMeta = (): MetadonneeIA => ({
    id: '', document_id: doc?.id ?? documentId, niveau_confidentialite: 'normal',
    entites: { personnes: [], organisations: [], lieux: [], dates: [] },
  })

  // Met à jour UNE catégorie d'entités (personnes/organisations/lieux/dates) en fusionnant dans le
  // JSONB `entites`, puis PATCH. Le trigger metadonnees_ia.tsv rend l'ajout aussitôt cherchable.
  const majEntites = async (cat: 'personnes' | 'organisations' | 'lieux' | 'dates', valeurs: string[]) => {
    if (!doc) return
    const base = meta?.entites ?? { personnes: [], organisations: [], lieux: [], dates: [] }
    const nouvelles = { ...base, [cat]: valeurs }
    setMeta(await documentsApi.patchMetadata(doc.id, { entites: nouvelles }))   // porte la marque B7
  }

  // Relancer l'extraction d'un document en erreur : l'échec est dit (toast d'erreur), jamais avalé.
  const relancerExtraction = async () => {
    if (!doc) return
    try {
      await relaunchExtraction(doc.id)
      toast.info('Extraction relancée')
    } catch (e) {
      toast.error(extractApiError(e, "Relance de l'extraction impossible"))
    }
  }

  const handleUseInReport = () => {
    selectDocument(documentId)
    onUseInReport?.(documentId)
    onClose()
    toast.info(`"${doc?.nom}" ajouté à la sélection`)
  }

  const copierTexte = () => {
    if (!texte) return
    copyToClipboard(texte).then(ok => {
      if (ok) { setCopied(true); setTimeout(() => setCopied(false), 2000) }
    })
  }

  const statut = STATUT[doc?.statut ?? 'pending']

  // Relancer l'enrichissement IA (résumé, catégorie, tags) sur le texte déjà extrait
  const [enriching, setEnriching] = useState(false)
  const [dejaLance, setDejaLance] = useState(false)   // popup « déjà lancé » (anti-doublon)

  // Fiche montée ? Le suivi des tâches s'arrête quand on la quitte (même motif que IndexedDocsTree).
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])
  const suivre = (id: string) => suivreJob(id, () => { if (!monte.current) throw new Error('démonté') })

  // Suit la CHAÎNE de jobs d'un document (contenu → enrichissement → embeddings). La fiche IA est
  // annoncée dès que l'ENRICHISSEMENT est terminé : l'indexation sémantique qui suit continue en
  // fond, et son échec éventuel ne se fait pas passer pour un échec de la fiche.
  const suivreFicheIA = async (jobId: string, o: { recharger: boolean; ok: string; vide: string; echec: string }) => {
    let annonce = false
    const annoncer = async (jobs: Parameters<typeof chaineSansContenu>[0]) => {
      annonce = true
      const [d, m] = await Promise.all([
        o.recharger ? documentsApi.get(documentId).catch(() => null) : Promise.resolve(null),
        documentsApi.getMetadata(documentId).catch(() => null),
      ])
      if (!monte.current) return
      if (d) setDoc(d)
      setMeta(m)
      const statut = statutDocument(jobs)
      if (statut) setDoc(x => (x ? { ...x, statut: statut as Document['statut'] } : x))
      toast.success(chaineSansContenu(jobs) ? o.vide : o.ok)
      setEnriching(false)
    }
    const { final, jobs } = await suivreChaine(jobId, suivre, {
      onJob: async (j, tous) => { if (enrichissementTermine(j)) await annoncer(tous) },
    })
    if (!monte.current) return
    if (final.statut === 'failed') {
      if (annonce) toast.error(`Fiche IA à jour, mais l'indexation sémantique a échoué : ${final.erreur ?? 'modèle d’embedding indisponible ?'}`)
      else {
        if (o.recharger) documentsApi.get(documentId).then(d => { if (monte.current) setDoc(d) }).catch(() => {})
        toast.error(`${o.echec} : ${final.erreur ?? 'aucun modèle disponible ?'}`)
      }
    } else if (final.statut === 'completed' && !annonce) {
      await annoncer(jobs)    // chaîne sans enrichissement (photo ou vidéo sans texte)
    }
  }

  const relancerIA = async () => {
    setEnriching(true)
    try {
      // Tâche durable : on met en file puis on suit les jobs (survit au changement de page).
      // Le backend aiguille automatiquement : texte → enrich ; média/scan sans texte → analyse OCR.
      const { job_id, deja, route } = await documentsApi.enrich(documentId)
      if (deja) { setDejaLance(true); setEnriching(false); return }
      await suivreFicheIA(job_id, {
        // Si on a basculé en analyse (OCR), le texte extrait a changé → recharger le doc entier.
        recharger: route === 'analyze',
        ok: 'Fiche IA régénérée 🤖', vide: 'IA relancée — peu de contenu exploitable',
        echec: 'Relance IA échouée',
      })
    } catch (e) {
      if (!monte.current) return
      // Message honnête : on affiche le vrai motif backend (ex. 422 « aucun contenu exploitable »)
      // au lieu de blâmer Ollama systématiquement.
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      toast.error(detail ? `Relance IA impossible : ${detail}` : 'Relance IA impossible (service IA injoignable ?)')
    } finally { if (monte.current) setEnriching(false) }
  }

  // Forcer l'analyse du CONTENU (média catalogué ou doc au texte vide), local ou SMB.
  // Tâche durable : fetch temporaire si distant, mise à jour du doc existant (zéro doublon).
  const forceAnalyse = async () => {
    setEnriching(true)
    try {
      const { job_id, deja } = await documentsApi.analyze(documentId)
      if (deja) { setDejaLance(true); setEnriching(false); return }
      await suivreFicheIA(job_id, {
        recharger: true,
        ok: 'Contenu analysé 🤖', vide: 'Analysé — aucun texte exploitable (photo, vidéo sans parole…)',
        echec: 'Analyse échouée',
      })
    } catch {
      if (monte.current) toast.error('Analyse impossible (source SMB introuvable ?)')
    } finally { if (monte.current) setEnriching(false) }
  }

  const isMedia = doc?.statut === 'catalogued'

  return (
    <div className="flex flex-col h-full bg-white border-l border-gray-200">
      {doc && <PublishBookStackModal isOpen={publier} onClose={() => setPublier(false)}
        defaultTitle={nomSansExtension(doc.nom)} documentId={doc.id}
        onPublished={url => setPageWiki(url)} />}
      {partage && doc && <PartagerAvec documentId={doc.id} nom={doc.nom} onFermer={() => setPartage(false)} />}
      {/* En-tête */}
      <div className="flex items-start gap-3 p-4 border-b border-gray-200 shrink-0">
        <FileText size={18} className="text-gray-400 mt-0.5 shrink-0" />
        <div className="flex-1 min-w-0">
          {loading ? <LoadingSpinner /> : (
            <>
              <h2 className="font-semibold text-gray-800 text-sm truncate" title={doc?.nom}>{doc?.nom}</h2>
              <div className="flex items-center gap-2 mt-1 flex-wrap">
                {doc && statut && <Badge color={statut.color}>{statut.label}</Badge>}
                <span className="text-xs text-gray-400">{doc?.extension?.toUpperCase()}</span>
                <span className="text-xs text-gray-400">{formatOctets(doc?.taille_octets)}</span>
              </div>
            </>
          )}
        </div>
        {doc && (
          <button type="button" onClick={isMedia ? forceAnalyse : relancerIA} disabled={enriching}
            title={isMedia
              ? 'Forcer l\'analyse complète (extraction Tika + IA) de ce média'
              : 'Relancer l\'analyse IA (résumé, catégorie, tags)'}
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md text-violet-600 hover:bg-violet-50 shrink-0 disabled:opacity-50">
            {enriching ? <Loader2 size={13} className="animate-spin" /> : <Bot size={13} />}
            {enriching ? 'IA…' : isMedia ? 'Forcer l\'analyse' : 'Relancer l\'IA'}
          </button>
        )}
        {doc && !sansWiki && pageWiki && (
          <a href={pageWiki} target="_blank" rel="noreferrer" title="Ce document est publié dans le wiki : ouvrir sa page"
            className="flex items-center gap-1 text-xs px-1.5 py-1 rounded-md text-purple-700 hover:bg-purple-50 shrink-0">
            <ExternalLink size={12} /> Publié
          </a>
        )}
        {doc && !sansWiki && peutPublierAuWiki(doc.statut) && (
          <button type="button" onClick={() => setPublier(true)}
            title="Publier le texte extrait de ce document comme page du wiki (BookStack)"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md text-purple-600 hover:bg-purple-50 shrink-0">
            <BookOpen size={13} /> Wiki
          </button>
        )}
        <button onClick={onClose} className="text-gray-400 hover:text-gray-600 shrink-0 p-0.5">
          <X size={15} />
        </button>
      </div>

      {/* Onglets */}
      <div className="flex border-b border-gray-200 shrink-0 px-1">
        <button
          onClick={() => setActiveTab('meta')}
          className={`flex items-center gap-1.5 text-xs px-3 py-2.5 border-b-2 transition-colors ${
            activeTab === 'meta'
              ? 'border-blue-500 text-blue-600 font-medium'
              : 'border-transparent text-gray-500 hover:text-gray-700'
          }`}
        >
          <FolderOpen size={12} />
          Métadonnées
        </button>
        <button
          onClick={() => setActiveTab('texte')}
          className={`flex items-center gap-1.5 text-xs px-3 py-2.5 border-b-2 transition-colors ${
            activeTab === 'texte'
              ? 'border-blue-500 text-blue-600 font-medium'
              : 'border-transparent text-gray-500 hover:text-gray-700'
          }`}
        >
          <AlignLeft size={12} />
          Texte extrait
        </button>
      </div>

      {/* Corps */}
      <div className="flex-1 overflow-y-auto text-sm">

        {/* ── Onglet Texte extrait ────────────────────────── */}
        {activeTab === 'texte' && (
          <div className="h-full flex flex-col">
            {texteLoading && (
              <div className="flex justify-center py-12">
                <LoadingSpinner label="Chargement du texte…" />
              </div>
            )}
            {!texteLoading && texte !== null && (
              <>
                <div className="flex items-center justify-between px-4 py-2 border-b border-gray-100 shrink-0">
                  <span className="text-xs text-gray-400">
                    {texte.length.toLocaleString('fr-FR')} caractères
                  </span>
                  {texte && (
                    <button
                      onClick={copierTexte}
                      className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-700 transition-colors"
                    >
                      {copied ? <Check size={12} className="text-green-500" /> : <Copy size={12} />}
                      {copied ? 'Copié !' : 'Copier'}
                    </button>
                  )}
                </div>
                <div className="flex-1 overflow-y-auto p-4">
                  {texte ? (
                    <pre className="text-xs text-gray-700 whitespace-pre-wrap leading-relaxed font-mono">
                      {texte}
                    </pre>
                  ) : (
                    <p className="text-xs text-gray-400 italic text-center py-8">
                      Aucun texte extrait pour ce document.
                    </p>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {/* ── Onglet Métadonnées ──────────────────────────── */}
        {activeTab === 'meta' && (
          <div className="p-4 space-y-5">
            {loading && <LoadingSpinner label="Chargement…" className="justify-center py-8" />}

            {!loading && !doc && (
              <p role="status" className="text-sm text-gray-500 text-center py-8">Document introuvable, ou qui ne vous est pas ouvert.</p>
            )}

            {!loading && doc && (
              <>
                {/* Contenu de l'archive (ZIP/RAR…) */}
                {(doc.contenu_archive?.length ?? 0) > 0 && (
                  <details className="border border-gray-200 rounded-lg" open>
                    <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-gray-700 select-none">
                      📦 Contenu de l'archive{' '}
                      <span className="text-gray-400 font-normal">({doc.contenu_archive!.length})</span>
                    </summary>
                    <ul className="max-h-56 overflow-y-auto px-3 pb-2 text-xs text-gray-600 font-mono space-y-0.5">
                      {doc.contenu_archive!.map((f, i) => (
                        <li key={i} className="truncate" title={f}>{f}</li>
                      ))}
                    </ul>
                  </details>
                )}

                {/* Actions */}
                <div className="flex flex-wrap gap-2">
                  {onUseInReport && (
                    <button
                      onClick={handleUseInReport}
                      className="flex-1 flex items-center justify-center gap-1.5 text-xs py-2 px-3 whitespace-nowrap bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors font-medium"
                    >
                      <ExternalLink size={12} />
                      Utiliser dans un rapport
                    </button>
                  )}
                  {peutPartager && (
                    <button type="button" onClick={() => setPartage(true)} title="Ouvrir ce document à une personne"
                      className="flex items-center gap-1.5 text-xs py-2 px-3 border border-gray-300 text-gray-700 hover:bg-gray-50 rounded-lg">
                      <Share2 size={12} />
                      Partager avec…
                    </button>
                  )}
                  <EnvoyerTablette key={doc.id} documentId={doc.id} nom={doc.nom} extension={doc.extension} />
                  {doc.statut === 'error' && (
                    <button
                      onClick={() => void relancerExtraction()}
                      className="flex items-center gap-1.5 text-xs py-2 px-3 border border-orange-200 text-orange-600 hover:bg-orange-50 rounded-lg"
                    >
                      <RefreshCw size={12} />
                      Relancer
                    </button>
                  )}
                </div>

                {/* Erreur d'extraction */}
                {doc.erreur && (
                  <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-xs text-red-600">
                    {doc.erreur}
                  </div>
                )}

                {/* Infos techniques */}
                <div>
                  <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Informations</h3>
                  <div className="space-y-1.5 text-xs text-gray-600">
                    <InfosDuFichier infos={doc.infos_detail} />
                    <PlaceSynologyPhotos chemin={doc.chemin} />
                    {formatDate(doc.date_creation) && (
                      <div className="flex items-center gap-2">
                        <CalendarPlus size={11} className="text-gray-400 shrink-0" />
                        <span>Créé le {formatDate(doc.date_creation)}</span>
                      </div>
                    )}
                    {formatDate(doc.date_modification_fichier) && (
                      <div className="flex items-center gap-2">
                        <PenLine size={11} className="text-gray-400 shrink-0" />
                        <span>Modifié le {formatDate(doc.date_modification_fichier)}</span>
                      </div>
                    )}
                    <div className="flex items-center gap-2">
                      <Clock size={11} className="text-gray-400 shrink-0" />
                      <span>Importé le {formatDate(doc.date_import) ?? '—'}</span>
                    </div>
                    <div className="flex items-start gap-2">
                      <HardDrive size={11} className="text-gray-400 shrink-0 mt-0.5" />
                      <span className="break-all text-gray-400 font-mono text-xs">{doc.chemin}</span>
                    </div>
                    {doc.doublon_de && (
                      <div className="flex items-start gap-2"
                        title="Même contenu qu'un document déjà indexé : cette fiche reprend son texte et son analyse, sans repasser par l'IA.">
                        <Copy size={11} className="text-amber-500 shrink-0 mt-0.5" />
                        <span className="text-amber-700">
                          Copie de{' '}
                          <span className="break-all font-mono">{doc.original?.chemin ?? 'un document déjà indexé'}</span>
                        </span>
                      </div>
                    )}
                    {/* Pièce jointe rangée depuis « Mes mails » (M5), ou mail archivé (.eml) : d'où il vient. */}
                    {doc.mails?.map((m, i) => (
                      <div key={i} className="flex items-start gap-2" title={m.piece ? `Pièce jointe « ${m.piece} »` : 'Mail archivé dans la GED'}>
                        <Mail size={11} className="text-sky-500 shrink-0 mt-0.5" />
                        <span className="text-sky-800">
                          {m.piece ? 'Reçu par mail' : 'Mail archivé'}{m.expediteur ? ` de ${m.expediteur}` : ''}{m.date ? ` le ${formatDate(m.date) ?? ''}` : ''}
                          {m.objet ? <> — « {m.objet} »</> : null}
                          {m.mail_id && <> · <Link to={`/mails?mail=${m.mail_id}`} className="underline hover:text-sky-950">voir le mail</Link></>}
                        </span>
                      </div>
                    ))}
                    <div className="flex items-center gap-2">
                      <Hash size={11} className="text-gray-400 shrink-0" />
                      <span className="font-mono text-gray-400">{doc.hash_sha256.slice(0, 16)}…</span>
                    </div>
                  </div>
                </div>

                {/* Pas encore d'analyse IA : message clair plutôt qu'une fiche vide */}
                {!meta && (doc.statut === 'pending' || doc.statut === 'extracted') && (
                  <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-3 text-xs text-yellow-800 flex items-center gap-2">
                    <Clock size={14} className="shrink-0" />
                    <span><strong>⏳ Analyse IA en cours</strong> — résumé, catégorie et tags pas encore
                    disponibles. Relance possible via « Relancer l'IA ».</span>
                  </div>
                )}
                {!meta && doc.statut === 'catalogued' && (
                  <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-xs text-blue-800">
                    <strong>Média catalogué</strong> — pas d'analyse IA du contenu, mais tu peux
                    l'annoter ci-dessous (tags, entités, résumé) : c'est aussitôt cherchable.
                  </div>
                )}

                {/* Fiche UNIFORME (même modèle pour tous les fichiers) : éditable dès qu'il y a des
                    métadonnées OU pour un média catalogué (photo…) → on peut toujours annoter. */}
                {(meta || doc.statut === 'catalogued') && (
                  <>
                    {/* Catégorie — corrigeable à la main ; corrigée, l'IA ne la remplace plus (B7) */}
                    <CategorieFiche documentId={doc.id} meta={meta} onMeta={setMeta} />

                    {/* Tags */}
                    <div>
                      <h3 className="flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                        Tags
                        <MarqueCorrection documentId={doc.id} meta={meta} champs={['tags']} onMeta={setMeta} />
                      </h3>
                      <TagManager
                        documentId={doc.id}
                        tags={meta?.tags ?? []}
                        onUpdate={tags => setMeta(m => ({ ...(m ?? baseMeta()), tags }))}
                        onMeta={setMeta}
                      />
                    </div>

                    {/* Résumé */}
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <h3 className="flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500 uppercase tracking-wide">
                          Résumé
                          <MarqueCorrection documentId={doc.id} meta={meta} champs={['resume']} onMeta={setMeta} />
                        </h3>
                        {!editingResume && (
                          <button
                            onClick={() => { setEditingResume(true); setResumeEdit(meta?.resume ?? '') }}
                            className="text-xs text-gray-400 hover:text-blue-500"
                          >
                            Modifier
                          </button>
                        )}
                      </div>
                      {editingResume ? (
                        <div className="space-y-2">
                          <textarea
                            value={resumeEdit}
                            onChange={e => setResumeEdit(e.target.value)}
                            rows={4}
                            className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400 resize-none"
                            autoFocus
                          />
                          <div className="flex gap-2">
                            <button
                              onClick={sauvegarderResume}
                              disabled={savingResume}
                              className="text-xs px-3 py-1.5 bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:opacity-40"
                            >
                              {savingResume ? 'Sauvegarde…' : 'Sauvegarder'}
                            </button>
                            <button
                              onClick={() => setEditingResume(false)}
                              className="text-xs px-3 py-1.5 text-gray-500 hover:bg-gray-100 rounded-md"
                            >
                              Annuler
                            </button>
                          </div>
                        </div>
                      ) : (
                        <p className="text-sm text-gray-700 leading-relaxed">
                          {meta?.resume || <span className="text-gray-400 italic">Aucun résumé</span>}
                        </p>
                      )}
                    </div>

                    {/* Entités — ÉDITABLES, toujours visibles (fiche uniforme : on peut annoter
                        n'importe quel fichier, photo comprise). Chaque catégorie a son « +Modifier ». */}
                    <div>
                      <h3 className="flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                        Entités
                        <MarqueCorrection documentId={doc.id} meta={meta} champs={['entites']} onMeta={setMeta} />
                      </h3>
                      <div className="space-y-2 text-xs">
                        {([
                          ['personnes', 'Personnes'], ['organisations', 'Organisations'],
                          ['lieux', 'Lieux'], ['dates', 'Dates'],
                        ] as const).map(([cat, label]) => (
                          <div key={cat} className="flex items-start gap-2">
                            <span className="text-gray-400 w-24 shrink-0 pt-1">{label}</span>
                            <div className="flex-1 min-w-0">
                              <TagManager
                                documentId={doc.id}
                                labelSingulier={label.toLowerCase().replace(/s$/, '')}
                                tags={meta?.entites?.[cat] ?? []}
                                onSave={valeurs => majEntites(cat, valeurs)}
                                onUpdate={valeurs => setMeta(m => {
                                  const b = m ?? baseMeta()
                                  return { ...b, entites: { ...(b.entites ?? { personnes: [], organisations: [], lieux: [], dates: [] }), [cat]: valeurs } }
                                })}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Mots-clés (éditables, comme les tags) */}
                    <div>
                      <h3 className="flex flex-wrap items-center gap-2 text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                        Mots-clés
                        <MarqueCorrection documentId={doc.id} meta={meta} champs={['mots_cles']} onMeta={setMeta} />
                      </h3>
                      <TagManager
                        documentId={doc.id}
                        field="mots_cles"
                        tags={meta?.mots_cles ?? []}
                        onUpdate={mc => setMeta(m => ({ ...(m ?? baseMeta()), mots_cles: mc }))}
                        onMeta={setMeta}
                      />
                    </div>

                    {/* Langue + Confidentialité */}
                    <div className="flex items-center gap-3 text-xs text-gray-400">
                      {meta?.langue && <span className="flex items-center gap-1"><Globe size={11} />{meta.langue.toUpperCase()}</span>}
                      {meta?.niveau_confidentialite && meta.niveau_confidentialite !== 'normal' && (
                        <span className="flex items-center gap-1"><Shield size={11} />{meta.niveau_confidentialite}</span>
                      )}
                      {meta?.modele_utilise && <span>via {meta.modele_utilise}</span>}
                    </div>
                  </>
                )}

                {/* Plan GED-dossiers, lot 3 : ressources et épisodes des Dossiers sur le même sujet.
                    Sur clic seulement ; `key` repart de zéro quand on passe à un autre document. */}
                {dossiersOuverts && (
                <div>
                  <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Sur le même sujet</h3>
                  <PropositionsDossiers key={doc.id} libelle="Proposer des ressources de mes dossiers"
                    charger={() => dossiersApi.propositionsDocument(doc.id)} />
                </div>
                )}

                {/* Documents liés (BC ↔ facture…) */}
                {liensOuverts && <div>
                  <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2 flex items-center gap-1.5">
                    <Link2 size={12} /> Documents liés
                  </h3>
                  <DocumentLinks documentId={doc.id} onOpen={onOpenDocument} />
                </div>}

                {/* Versions */}
                <div>
                  <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Versions</h3>
                  <VersionHistory documentId={doc.id} />
                </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Popup « déjà lancé » — une analyse est déjà en attente/cours pour ce document. */}
      {dejaLance && (
        <Modale titre="Analyse déjà lancée" onFermer={() => setDejaLance(false)} largeur="sm" z={50}
          icone={<Loader2 size={16} className="animate-spin text-violet-500" />}
          actions={<button type="button" onClick={() => setDejaLance(false)}
            className="px-4 py-2 bg-violet-600 text-white text-sm rounded-lg hover:bg-violet-700">Compris</button>}>
          <p className="text-sm text-gray-600">
            Une analyse est <strong>déjà en cours</strong> pour ce document — inutile de la relancer.
            Le résultat s'affichera automatiquement (suis-la dans « Tâches »).
          </p>
        </Modale>
      )}
    </div>
  )
}
