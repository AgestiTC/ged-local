/**
 * GED › vue « Dossiers » (plan explorateur, étape 3, 29/11/2026) — la GED parcourue dossier par dossier,
 * avec l'explorateur commun (maquette A). La part se mesure en NOMBRE DE DOCUMENTS (décision D2 : la GED le
 * connaît sans scan disque). Colonnes Documents · Sans texte · État (pastille ET texte, jamais la couleur
 * seule). Un clic sur un fichier ouvre sa fiche. Le dossier courant vit dans l'URL (`?vue=dossiers&chemin=`)
 * pour le retour arrière et le partage d'un lien.
 */
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BookOpen, Cloud, Folder, HardDrive, Loader2 } from 'lucide-react'
import { clsx } from 'clsx'
import { documentsApi, extractApiError, type EmplacementGED, type NiveauGED } from '../../api'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import type { CarteEmplacement, Colonne, LigneDossier } from '../explorateur/types'
import { nombre } from '../../utils/formatInventaire'

type LigneGED = LigneDossier & {
  documents: number; sans_texte: number; en_cours: number; erreurs: number
  id?: string; statut?: string; exploitable?: boolean
}

type Etat = { ton: 'vert' | 'orange' | 'rouge' | 'gris'; texte: string }

const TONS: Record<Etat['ton'], string> = {
  vert: 'bg-green-500', orange: 'bg-amber-500', rouge: 'bg-red-500', gris: 'bg-gray-400',
}

/** État d'une ligne, en mots : un dossier résume ses documents, un fichier dit le sien. PURE. */
export function etatLigne(l: Pick<LigneGED, 'est_dossier' | 'erreurs' | 'en_cours' | 'sans_texte' | 'documents' | 'statut' | 'exploitable'>): Etat {
  if (l.est_dossier) {
    if (l.erreurs > 0) return { ton: 'rouge', texte: `${nombre(l.erreurs)} en erreur` }
    if (l.en_cours > 0) return { ton: 'orange', texte: `${nombre(l.en_cours)} en cours` }
    if (l.sans_texte === l.documents && l.documents > 0) return { ton: 'gris', texte: 'sans texte' }
    return { ton: 'vert', texte: 'indexé' }
  }
  if (l.statut === 'error') return { ton: 'rouge', texte: 'erreur' }
  if (l.statut === 'pending') return { ton: 'orange', texte: 'en attente' }
  if (l.statut === 'extracted') return { ton: 'orange', texte: 'analyse en cours' }
  if (!l.exploitable) return { ton: 'gris', texte: 'sans texte' }
  return { ton: 'vert', texte: 'indexé' }
}

/** Lignes de l'explorateur depuis un niveau de la GED : la part = documents / total du niveau. PURE. */
export function lignesNiveau(n: NiveauGED): LigneGED[] {
  const total = n.totaux.documents || 1
  const part = (x: number) => Math.round((x * 100) / total)
  return [
    ...n.dossiers.map(d => ({ ...d, est_dossier: true, poids: d.documents, pourcent: part(d.documents) })),
    ...n.fichiers.map(f => ({
      chemin: f.chemin, nom: f.nom, est_dossier: false, poids: 1, pourcent: part(1), id: f.id, statut: f.statut,
      exploitable: f.exploitable, documents: 1, sans_texte: f.exploitable ? 0 : 1,
      en_cours: f.statut === 'pending' || f.statut === 'extracted' ? 1 : 0, erreurs: f.statut === 'error' ? 1 : 0,
    })),
  ]
}

function iconeDe(chemin: string) {
  if (chemin === 'wiki://') return BookOpen
  if (chemin.startsWith('smb://')) return HardDrive
  if (chemin.includes('://')) return Cloud
  return Folder
}

/** L'emplacement qui contient `chemin` (le plus long préfixe). PURE. */
export function emplacementDe(chemin: string, emplacements: Pick<EmplacementGED, 'chemin'>[]): string | null {
  const contient = emplacements.filter(e => chemin === e.chemin || chemin.startsWith(e.chemin.endsWith('/') ? e.chemin : `${e.chemin}/`))
  contient.sort((a, b) => b.chemin.length - a.chemin.length)
  return contient[0]?.chemin ?? null
}

export default function DossiersGED({ onOuvrirDocument }: { onOuvrirDocument: (id: string) => void }) {
  const [params, setParams] = useSearchParams()
  const chemin = params.get('chemin') ?? ''
  const [emplacements, setEmplacements] = useState<EmplacementGED[] | null>(null)
  const [niveau, setNiveau] = useState<NiveauGED | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [chargement, setChargement] = useState(false)

  const aller = (c: string, remplacer = false) => {
    const p = new URLSearchParams(params)
    p.set('vue', 'dossiers')
    if (c) p.set('chemin', c)
    else p.delete('chemin')
    setParams(p, { replace: remplacer })
  }

  useEffect(() => {
    documentsApi.emplacementsGed()
      .then(r => setEmplacements(r.emplacements))
      .catch(e => setErreur(extractApiError(e, 'Lecture des dossiers impossible')))
  }, [])

  // Sans dossier dans l'URL : on ouvre le premier emplacement (le plus fourni).
  useEffect(() => {
    if (!chemin && emplacements?.length) aller(emplacements[0].chemin, true)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chemin, emplacements])

  useEffect(() => {
    if (!chemin) { setNiveau(null); return }
    let annule = false
    setChargement(true)
    documentsApi.dossierGed(chemin)
      .then(n => { if (!annule) { setNiveau(n); setErreur(null) } })
      .catch(e => { if (!annule) { setNiveau(null); setErreur(extractApiError(e, 'Dossier illisible')) } })
      .finally(() => { if (!annule) setChargement(false) })
    return () => { annule = true }
  }, [chemin])

  const total = useMemo(() => (emplacements ?? []).reduce((s, e) => s + e.documents, 0), [emplacements])
  const cartes: CarteEmplacement[] = (emplacements ?? []).map(e => ({
    id: e.chemin, libelle: e.libelle, adresse: e.chemin, Icone: iconeDe(e.chemin),
    valeur: `${nombre(e.documents)} document${e.documents > 1 ? 's' : ''}`,
    pourcent: total ? Math.round((e.documents * 100) / total) : null,
    libellePart: 'part des documents indexés',
    etat: `${nombre(e.sans_texte)} sans texte · ${nombre(e.erreurs)} en erreur`,
  }))
  const lignes = useMemo(() => (niveau ? lignesNiveau(niveau) : []), [niveau])

  const colonnes: Colonne<LigneGED>[] = [
    { cle: 'documents', titre: 'Documents', rendu: l => (l.est_dossier ? nombre(l.documents) : '') },
    { cle: 'sans_texte', titre: 'Sans texte', masquer: 'sm', info: 'Documents dont aucun texte n\'a été extrait : introuvables par la recherche',
      rendu: l => (l.est_dossier ? nombre(l.sans_texte) : '') },
    { cle: 'etat', titre: 'État', alignement: 'gauche', rendu: l => {
      const e = etatLigne(l)
      return <span className="inline-flex items-center gap-1.5 text-xs text-gray-700 whitespace-nowrap">
        <span className={clsx('w-2 h-2 rounded-full shrink-0', TONS[e.ton])} aria-hidden="true" />{e.texte}
      </span>
    } },
  ]

  if (emplacements === null && !erreur) {
    return <div className="text-center text-gray-500 py-16"><Loader2 size={24} className="animate-spin mx-auto" /></div>
  }
  if (emplacements?.length === 0) {
    return <p className="text-sm text-gray-500 py-12 text-center">Aucun document indexé pour l'instant.</p>
  }

  return (
    <ExplorateurDossiers<LigneGED>
      cartes={cartes}
      choisi={chemin ? emplacementDe(chemin, emplacements ?? []) : null}
      onChoisir={id => aller(String(id))}
      teteGauche={<h2 className="text-sm font-semibold text-gray-700">Emplacements</h2>}
      piedGauche={total > 0 && <p className="text-xs text-gray-500">Total indexé : <strong>{nombre(total)} documents</strong></p>}
      fil={niveau?.fil ?? null}
      onAller={c => aller(c)}
      avantTableau={<>
        {erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2">{erreur}</p>}
        {chargement && !niveau && <div className="text-center py-12"><Loader2 size={24} className="animate-spin mx-auto text-gray-400" /></div>}
      </>}
      totaux={niveau && <>
        <span><strong>{nombre(niveau.totaux.documents)}</strong> documents</span>
        <span>{nombre(niveau.totaux.dossiers)} dossiers</span>
        <span>{nombre(niveau.totaux.fichiers)} fichiers ici</span>
        <span>{nombre(niveau.totaux.sans_texte)} sans texte</span>
        {niveau.totaux.erreurs > 0 && <span className="text-red-700">{nombre(niveau.totaux.erreurs)} en erreur</span>}
      </>}
      tableau={niveau ? {
        lignes, colonnes, dossiersDabord: true, reste: niveau.reste_fichiers, titrePart: 'Part des documents',
        onFichier: l => { if (l.id) onOuvrirDocument(l.id) },
      } : null}
    />
  )
}
