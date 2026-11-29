/**
 * DocumentsEnErreur — « Documents en erreur » (Paramètres › Maintenance, 28/11/2026).
 * ===========================================================================================
 * Le message d'erreur d'un document n'était visible que sur SA fiche : les 352 fichiers du NAS
 * remplis de zéros ne pouvaient pas être listés depuis l'appli. Ici : les erreurs regroupées par
 * cause (avec quoi faire), puis par dossier ; la liste d'un groupe, son export CSV, et « Relancer »
 * une fois la cause traitée (fichiers restaurés, service revenu).
 */
import { useCallback, useEffect, useState } from 'react'
import { AlertOctagon, ChevronDown, ChevronRight, Download, RefreshCw, RotateCcw } from 'lucide-react'
import { extractApiError } from '../../api'
import {
  documentsErreursApi, type DocumentEnErreur, type FiltreErreurs, type GroupeCause, type ResumeErreurs,
} from '../../api/documentsErreurs'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'

const PAGE = 100

function taille(o: number | null): string {
  if (o == null) return ''
  if (o < 1e6) return `${Math.max(1, Math.round(o / 1e3))} Ko`
  return `${(o / 1e6).toFixed(1).replace('.', ',')} Mo`
}

/** Chemin lisible : on retire le schéma et l'hôte du NAS, qui n'apprennent rien. */
export function cheminLisible(chemin: string): string {
  return chemin.replace(/^smb:\/\/[^/]+\//, '').replace(/^(\w+):\/\//, '$1:/')
}

function ListeGroupe({ filtre }: { filtre: FiltreErreurs }) {
  const [items, setItems] = useState<DocumentEnErreur[]>([])
  const [total, setTotal] = useState(0)
  const [charge, setCharge] = useState(false)
  const { cause, dossier } = filtre

  const lire = useCallback((offset: number) => {
    setCharge(true)
    documentsErreursApi.lister({ cause, dossier }, offset, PAGE)
      .then(r => { setTotal(r.total); setItems(prev => (offset === 0 ? r.items : [...prev, ...r.items])) })
      .catch(() => { /* l'échec se voit : liste vide */ })
      .finally(() => setCharge(false))
  }, [cause, dossier])
  useEffect(() => { lire(0) }, [lire])

  if (!items.length && charge) return <p className="text-xs text-gray-400 px-2 py-1">Chargement…</p>
  return (
    <div className="mt-2 border border-gray-100 rounded-md overflow-hidden">
      <ul className="max-h-80 overflow-y-auto divide-y divide-gray-50 text-xs">
        {items.map(d => (
          <li key={d.id} className="px-2 py-1.5 flex items-baseline gap-2" title={d.erreur ?? ''}>
            <span className="font-medium text-gray-700 shrink-0 max-w-[40%] truncate">{d.nom}</span>
            <span className="text-gray-400 truncate flex-1">{cheminLisible(d.chemin)}</span>
            <span className="text-gray-400 shrink-0">{taille(d.taille_octets)}</span>
          </li>
        ))}
      </ul>
      {items.length < total && (
        <button type="button" disabled={charge} onClick={() => lire(items.length)}
          className="w-full text-xs py-1.5 text-blue-600 hover:bg-blue-50 border-t border-gray-100 disabled:opacity-40">
          Voir les suivants ({items.length} sur {total})
        </button>
      )}
    </div>
  )
}

function CarteCause({ g, onRelance }: { g: GroupeCause; onRelance: () => void }) {
  const toast = useToast()
  const [ouvert, setOuvert] = useState(false)
  const [dossier, setDossier] = useState<string | undefined>(undefined)
  const [occupe, setOccupe] = useState(false)
  const filtre: FiltreErreurs = { cause: g.cle, ...(dossier ? { dossier } : {}) }
  const nombre = dossier ? (g.dossiers.find(d => d.dossier === dossier)?.nombre ?? 0) : g.nombre
  const portee = dossier ? `les ${nombre} document(s) de « ${dossier} »` : `les ${g.nombre} document(s)`

  const relancer = async () => {
    if (!await confirmerTexte(`Relancer l'analyse ?\nPour ${portee} — ${g.libelle.toLowerCase()}. `
      + 'Chaque fichier est relu sur sa source puis réanalysé.', 'Relancer')) return
    setOccupe(true)
    try {
      const r = await documentsErreursApi.relancer(filtre)
      toast.success(r.relances
        ? `${r.relances} document(s) remis en analyse${r.deja_en_file ? ` (${r.deja_en_file} déjà en file)` : ''}`
        : 'Tout est déjà en file d\'analyse')
      onRelance()
    } catch (e) {
      toast.error(extractApiError(e, 'Relance impossible'))
    } finally {
      setOccupe(false)
    }
  }
  const exporter = () => documentsErreursApi.exporterCsv(filtre)
    .catch(e => toast.error(extractApiError(e, 'Export impossible')))

  const puce = (actif: boolean) => `text-xs px-2 py-0.5 rounded-full border ${actif
    ? 'bg-blue-600 border-blue-600 text-white' : 'bg-white border-gray-200 text-gray-600 hover:border-blue-300'}`
  return (
    <div className="border border-gray-200 rounded-lg px-3 py-2">
      <div className="flex items-start gap-2 flex-wrap">
        <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert}
          className="flex items-center gap-1 text-sm font-medium text-gray-700 hover:text-blue-700">
          {ouvert ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          {g.libelle}
          <span className="ml-1 text-xs font-semibold text-red-600 bg-red-50 rounded-full px-2">{g.nombre}</span>
        </button>
        <div className="ml-auto flex items-center gap-2">
          <button type="button" onClick={exporter} title={`Exporter ${portee} en CSV`}
            className="text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 flex items-center gap-1">
            <Download size={12} /> CSV
          </button>
          <button type="button" onClick={relancer} disabled={occupe} title={`Relancer l'analyse pour ${portee}`}
            className="text-xs px-2 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40 flex items-center gap-1">
            <RotateCcw size={12} /> Relancer
          </button>
        </div>
      </div>
      <p className="text-xs text-gray-500 mt-1">{g.conseil}</p>
      {ouvert && (
        <>
          <div className="flex flex-wrap gap-1.5 mt-2" role="group" aria-label={`Dossiers — ${g.libelle}`}>
            <button type="button" className={puce(!dossier)} onClick={() => setDossier(undefined)}>
              Tous ({g.nombre})
            </button>
            {g.dossiers.map(d => (
              <button key={d.dossier} type="button" className={puce(dossier === d.dossier)}
                onClick={() => setDossier(d.dossier)}>
                {d.dossier} ({d.nombre})
              </button>
            ))}
          </div>
          <ListeGroupe filtre={filtre} />
        </>
      )}
    </div>
  )
}

export function DocumentsEnErreur() {
  const toast = useToast()
  const [resume, setResume] = useState<ResumeErreurs | null>(null)
  const [echec, setEchec] = useState(false)

  const lire = useCallback(() => {
    documentsErreursApi.resume().then(r => { setResume(r); setEchec(false) }).catch(() => setEchec(true))
  }, [])
  useEffect(() => { lire() }, [lire])

  return (
    <div className="px-4 py-3 border-t border-gray-100">
      <div className="flex items-start gap-4 flex-wrap">
        <div className="min-w-[16rem] flex-1">
          <p className="text-sm font-medium text-gray-700 flex items-center gap-1.5">
            <AlertOctagon size={14} className="text-red-500" /> Documents en erreur
            {resume && <span className="text-xs text-gray-400 font-normal">— {resume.total} document(s)</span>}
          </p>
          <p className="text-xs text-gray-400 mt-0.5">
            Les documents dont l'analyse a échoué, regroupés par cause puis par dossier. Après avoir traité la
            cause (fichiers restaurés, service revenu), <strong>Relancer</strong> remet le groupe en analyse.
            Le rattrapage de nuit les reprend aussi, par paquets.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button type="button" onClick={lire} title="Actualiser"
            className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 flex items-center gap-1">
            <RefreshCw size={12} /> Actualiser
          </button>
          {!!resume?.total && (
            <button type="button" onClick={() => documentsErreursApi.exporterCsv({})
              .catch(e => toast.error(extractApiError(e, 'Export impossible')))}
              className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 flex items-center gap-1">
              <Download size={12} /> Tout exporter
            </button>
          )}
        </div>
      </div>
      {echec && <p className="text-xs text-red-600 mt-2">Relevé des erreurs impossible pour l'instant.</p>}
      {resume && resume.total === 0 && (
        <p className="text-xs text-emerald-700 mt-2">Aucun document en erreur.</p>
      )}
      {!!resume?.causes.length && (
        <div className="flex flex-col gap-2 mt-3">
          {resume.causes.map(g => <CarteCause key={g.cle} g={g} onRelance={lire} />)}
        </div>
      )}
    </div>
  )
}
