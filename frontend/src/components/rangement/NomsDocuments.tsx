/**
 * Rangement › Plan — noms des documents (13/12/2026, docs/plan-noms-documents.md) : `SCAN_0001.pdf` →
 * `2026-11-12_EDF_facture-electricite.pdf`. L'IA locale lit, on valide par dossier ou un par un, on corrige
 * au besoin ; rien n'est renommé avant « Ranger ce lot ».
 */
import { Check, FileText, Pencil } from 'lucide-react'

import { planApi, type PlanProposition } from '../../api/inventaire'
import { saisirTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'

type Action = (fn: () => Promise<unknown>, ok?: string) => Promise<void>

export function messageDemande(statut: string, dossier: string): string {
  const ou = dossier ? ` pour « ${dossier} »` : ''
  return statut === 'deja_en_file' ? `Une lecture attend déjà${ou} : rien n'est relancé en double.`
    : `Lecture demandée${ou} — elle se suit dans « Tâches » (la nuit, si les lots IA ont une plage horaire). Actualise ensuite.`
}

export function BoutonNomsDocuments({ emplacementId, dossier, occupe, action }: {
  emplacementId: number; dossier: string; occupe: boolean; action: Action
}) {
  const toast = useToast()
  return (
    <button type="button" disabled={occupe}
      title="L'IA locale lit les documents au nom qui ne dit rien (« SCAN_0001.pdf ») et propose date, émetteur et objet. 200 à la fois."
      onClick={() => void action(async () => {
        const r = await planApi.nomsDocuments(emplacementId, dossier)
        toast.success(messageDemande(r.statut, dossier))
      })}
      className="flex items-center gap-1 text-sm px-3 py-1.5 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">
      <FileText size={15} /> Noms des documents (IA)</button>
  )
}

export function NomsDocumentsADecider({ emplacementId, parDossier, occupe, action }: {
  emplacementId: number; parDossier: [string, number][]; occupe: boolean; action: Action
}) {
  const toast = useToast()
  const total = parDossier.reduce((s, [, n]) => s + n, 0)
  return (
    <div className="border border-emerald-200 bg-emerald-50/50 rounded-lg p-3 space-y-2 text-sm">
      <p className="font-medium text-gray-700">Noms de documents à décider : {total}</p>
      <p className="text-xs text-gray-500">Relis les noms ci-dessous avant de valider un dossier : l'IA peut se tromper d'objet. « Corriger le nom » valide le tien.</p>
      <ul className="flex flex-wrap gap-1.5">
        {parDossier.map(([dossier, n]) => (
          <li key={dossier} className="max-w-full">
            <button type="button" disabled={occupe}
              title={`Valider les ${n} nom(s) de « ${dossier || 'la racine'} »`}
              onClick={() => void action(async () => {
                const v = await planApi.validerNomsDocuments(emplacementId, dossier)
                toast.success(`${v.validees} nom(s) validé(s) — ils se rangent ci-dessous, dans « Ranger ce qui est validé ».`)
              })}
              className="flex items-center gap-1 max-w-full text-xs px-2 py-0.5 border border-gray-300 bg-white rounded hover:bg-green-50 disabled:opacity-50">
              <Check size={12} className="text-green-700 shrink-0" /> <span className="truncate">{dossier || '(racine)'}</span> ({n})</button>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function BoutonNommer({ proposition: p, occupe, action }: { proposition: PlanProposition; occupe: boolean; action: Action }) {
  const actuel = p.nouveau_nom ?? p.chemin.split('/').pop() ?? ''
  return (
    <button type="button" disabled={occupe}
      onClick={() => void (async () => {
        const nom = await saisirTexte('Nom du document (son extension est gardée) :', actuel)
        if (nom?.trim()) await action(() => planApi.nommerDocument(p.id, nom), 'Nom corrigé et validé.')
      })()}
      className="flex items-center gap-1 text-xs px-2 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">
      <Pencil size={13} /> {p.nouveau_nom ? 'Corriger le nom' : 'Donner un nom'}</button>
  )
}
