/**
 * Paramètres › Utilisateurs › fenêtre de la personne › onglet « Menus et outils »
 * (plan docs/plan-menus-par-personne.md, étape 3 — décisions D1 à D7).
 *
 * Une case par menu ouvert aux non-administrateurs, groupée par thème. Décocher FERME le menu : il disparaît
 * de son menu, la page ne s'ouvre plus et le serveur refuse ses routes (403). On n'enregistre que ce qui est
 * fermé : une personne sans réglage garde tout ce que son rôle permet (D2). Les cases hors rôle sont grisées,
 * avec leur raison (D3). Chaque clic s'enregistre tout de suite et s'inscrit au journal d'activité.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { clsx } from 'clsx'
import { authApi, extractApiError, type ModulePersonne, type ModulesPersonne } from '../../api'
import LoadingSpinner from '../common/LoadingSpinner'
import { useToast } from '../common/Toast'
import { useAuthStore } from '../../stores/authStore'
import { lienAideWiki } from '../../utils/aideWiki'

// Page d'aide du wiki, trouvée par son titre exact. Texte source : docs/aide/acces-et-partage.md.
export const PAGE_AIDE = 'Qui voit quoi : accès et partage'

/** Modules groupés par thème, dans l'ordre du catalogue du serveur (celui du menu). PURE. */
export function parTheme(modules: readonly ModulePersonne[]): { theme: string; modules: ModulePersonne[] }[] {
  const groupes: { theme: string; modules: ModulePersonne[] }[] = []
  for (const m of modules) {
    const g = groupes.find(x => x.theme === m.theme)
    if (g) g.modules.push(m)
    else groupes.push({ theme: m.theme, modules: [m] })
  }
  return groupes
}

/** Liste des fermés après un clic sur la case `id` (cochée = ouvert). PURE. */
export function basculer(fermes: readonly string[], id: string, ouvrir: boolean): string[] {
  const s = new Set(fermes)
  if (ouvrir) s.delete(id)
  else s.add(id)
  return [...s].sort()
}

export default function MenusEtOutils({ personneId, nom, onModifie }: {
  personneId: string
  nom: string
  /** Appelé après chaque enregistrement réussi (la liste des personnes recompte « N menus fermés »). */
  onModifie?: () => void
}) {
  const toast = useToast()
  const [etat, setEtat] = useState<ModulesPersonne | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState(false)
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE)

  const charger = useCallback(async () => {
    try {
      setEtat(await authApi.modules(personneId))
      setErreur(null)
    } catch (e) {
      setErreur(extractApiError(e, 'Lecture des menus impossible'))
    }
  }, [personneId])
  useEffect(() => { void charger() }, [charger])

  const groupes = useMemo(() => parTheme(etat?.modules ?? []), [etat])

  const changer = async (m: ModulePersonne, ouvrir: boolean) => {
    if (!etat) return
    setOccupe(true)
    try {
      setEtat(await authApi.reglerModules(personneId, basculer(etat.fermes, m.id, ouvrir)))
      onModifie?.()
    } catch (e) {
      toast.error(extractApiError(e, "L'enregistrement a échoué"))
      await charger()      // l'écran montre toujours l'état du serveur
    }
    setOccupe(false)
  }

  if (erreur) return <p role="alert" className="text-sm text-red-700">{erreur}</p>
  if (!etat) return <LoadingSpinner label="Chargement…" />
  if (!etat.modifiable) return <p className="text-sm text-gray-600">Administrateur : a toujours tous les menus.</p>

  const nbFermes = etat.fermes.length
  return (
    <div className="space-y-4">
      <p role="status" className="text-sm text-gray-700">
        {nbFermes === 0
          ? <>Tous les menus que son rôle permet sont ouverts à {nom}.</>
          : <><strong>{nbFermes} menu{nbFermes > 1 ? 's' : ''} fermé{nbFermes > 1 ? 's' : ''}</strong> pour {nom}.</>}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        {groupes.map(g => (
          <fieldset key={g.theme} className="border border-gray-200 rounded-lg px-3 py-2">
            <legend className="text-xs font-semibold text-gray-500 uppercase tracking-wide px-1">{g.theme}</legend>
            <ul className="space-y-1.5">
              {g.modules.map(m => {
                const grise = m.raison !== null
                return (
                  <li key={m.id}>
                    <label className={clsx('flex items-start gap-2 text-sm', grise ? 'text-gray-400' : 'text-gray-800 cursor-pointer')}
                      title={m.raison ?? undefined}>
                      <input type="checkbox" className="mt-0.5" checked={!grise && !m.ferme}
                        disabled={grise || occupe} onChange={e => void changer(m, e.target.checked)} />
                      <span>
                        {m.libelle}
                        {grise && <span className="block text-xs">{m.raison}</span>}
                      </span>
                    </label>
                  </li>
                )
              })}
            </ul>
          </fieldset>
        ))}
      </div>
      <p className="text-xs text-gray-500">
        Décocher un menu le retire du menu de la personne et ferme ses pages : le serveur refuse ses demandes.
        <strong> Fermer un menu ne cache aucun document</strong> (Créer peut toujours en citer) : pour cacher des
        documents, c'est l'onglet Documents. Le changement s'applique tout de suite ; son écran se met à jour à
        son prochain chargement de page.
        {aide && <> <a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Aide : fermer des menus</a></>}
      </p>
    </div>
  )
}
