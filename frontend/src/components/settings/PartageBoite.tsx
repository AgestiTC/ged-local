/**
 * PartageBoite — ouvrir sa boîte mail à d'autres personnes du foyer (plan-boite-commune, étape 1)
 * ================================================================================================
 * Replié par défaut : la liste des membres n'est lue qu'à l'ouverture. Le propriétaire choisit une
 * personne et un droit (lecture < traitement < envoi) ; il peut changer ce droit ou retirer l'accès.
 */
import { useState } from 'react'
import { ChevronDown, ChevronRight, Loader2, UserPlus, Users, X } from 'lucide-react'
import { extractApiError, mailApi, type DroitBoite, type MembresBoite } from '../../api'
import { useToast } from '../common/Toast'
import { useAuthStore } from '../../stores/authStore'
import { lienAideWiki } from '../../utils/aideWiki'

/** Titre exact de la page d'aide du wiki (docs/aide/mails-boite-commune.md). */
export const PAGE_AIDE_BOITE_COMMUNE = 'Comment partager une boîte mail avec quelqu’un du foyer'

export const DROITS_BOITE: { valeur: DroitBoite; libelle: string; aide: string }[] = [
  { valeur: 'lecture', libelle: 'Lecture', aide: 'voir la boîte et lire les mails' },
  { valeur: 'traitement', libelle: 'Traitement', aide: 'lire, marquer traité, classer, déplacer' },
  { valeur: 'envoi', libelle: 'Envoi', aide: 'tout cela, et répondre depuis cette boîte' },
]

export function libelleDroit(droit: string | null | undefined): string {
  return DROITS_BOITE.find(d => d.valeur === droit)?.libelle.toLowerCase() ?? ''
}

export default function PartageBoite({ compteId, libelle }: { compteId: string; libelle: string }) {
  const toast = useToast()
  const [ouvert, setOuvert] = useState(false)
  const [etat, setEtat] = useState<MembresBoite | null>(null)
  const [occupe, setOccupe] = useState(false)
  const [qui, setQui] = useState('')
  const [droit, setDroit] = useState<DroitBoite>('lecture')
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_BOITE_COMMUNE)

  const agir = async (action: () => Promise<MembresBoite>, message?: string) => {
    setOccupe(true)
    try {
      setEtat(await action())
      if (message) toast.success(message)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(false)
    }
  }

  const basculer = () => {
    if (!ouvert && etat === null) agir(() => mailApi.membres(compteId))
    setOuvert(o => !o)
  }

  const cls = 'text-xs border border-gray-200 rounded-md px-2 py-1 bg-white'
  return (
    <div className="border-t border-gray-100 pt-1.5">
      <button type="button" onClick={basculer} aria-expanded={ouvert}
        className="flex items-center gap-1.5 text-xs text-gray-600 hover:text-teal-700">
        {ouvert ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
        <Users size={13} /> Partager cette boîte
        {etat && etat.membres.length > 0 && <span className="text-gray-400">({etat.membres.length})</span>}
      </button>
      {ouvert && (
        <div className="mt-2 flex flex-col gap-2">
          {etat === null ? (
            <p className="flex items-center gap-1.5 text-xs text-gray-400"><Loader2 size={12} className="animate-spin" /> Chargement…</p>
          ) : (
            <>
              <p className="text-[11px] text-gray-500 leading-relaxed">
                Les personnes ci-dessous voient « {libelle} » dans leurs mails. Vous seul réglez la boîte et rangez
                ses pièces jointes ; le tri automatique reste le vôtre.
                {aide && (
                  <> <a href={aide} target="_blank" rel="noopener noreferrer" className="text-teal-700 underline underline-offset-2 hover:text-teal-900"
                    title="Ouvre l'aide du wiki : les trois droits, ce que voit un membre, ce qui reste au propriétaire">Aide</a></>
                )}
              </p>
              {etat.membres.length === 0 && <p className="text-xs text-gray-400">Cette boîte n’est partagée avec personne.</p>}
              {etat.membres.map(m => (
                <div key={m.utilisateur_id} className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm text-gray-800 min-w-[8rem]">{m.nom}</span>
                  <select value={m.droit} disabled={occupe} aria-label={`Droit de ${m.nom}`} className={cls}
                    onChange={e => agir(() => mailApi.definirMembre(compteId, m.utilisateur_id, e.target.value as DroitBoite),
                      `Droit de ${m.nom} modifié`)}>
                    {DROITS_BOITE.map(d => <option key={d.valeur} value={d.valeur}>{d.libelle} — {d.aide}</option>)}
                  </select>
                  <button type="button" disabled={occupe} aria-label={`Retirer l’accès de ${m.nom}`}
                    onClick={() => agir(() => mailApi.retirerMembre(compteId, m.utilisateur_id), `${m.nom} n’a plus accès à la boîte`)}
                    className="text-gray-400 hover:text-rose-600 disabled:opacity-50"><X size={14} /></button>
                </div>
              ))}
              {etat.candidats.length > 0 ? (
                <div className="flex items-center gap-2 flex-wrap">
                  <select value={qui} onChange={e => setQui(e.target.value)} aria-label="Personne à ajouter" className={cls}>
                    <option value="">Ajouter une personne…</option>
                    {etat.candidats.map(c => <option key={c.id} value={c.id}>{c.nom}</option>)}
                  </select>
                  <select value={droit} onChange={e => setDroit(e.target.value as DroitBoite)} aria-label="Droit accordé" className={cls}>
                    {DROITS_BOITE.map(d => <option key={d.valeur} value={d.valeur}>{d.libelle} — {d.aide}</option>)}
                  </select>
                  <button type="button" disabled={occupe || !qui}
                    onClick={async () => {
                      const nom = etat.candidats.find(c => c.id === qui)?.nom ?? ''
                      await agir(() => mailApi.definirMembre(compteId, qui, droit), `${nom} a maintenant accès à la boîte`)
                      setQui('')
                    }}
                    className="flex items-center gap-1 text-xs px-2 py-1 rounded-md bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-50">
                    <UserPlus size={12} /> Ajouter
                  </button>
                </div>
              ) : etat.membres.length > 0 ? (
                <p className="text-[11px] text-gray-400">Tous les adultes du foyer ont déjà accès à cette boîte.</p>
              ) : (
                <p className="text-[11px] text-gray-400">Aucune autre personne du foyer à qui ouvrir cette boîte.</p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
