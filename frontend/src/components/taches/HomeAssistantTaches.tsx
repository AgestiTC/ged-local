/**
 * Tâches ↔ Home Assistant (plan mails/agenda, D6b, 27/11/2026)
 * ===========================================================
 * Décision D-5 : les tâches vivent dans le Synology ; Home Assistant s'y branche par son intégration
 * CalDAV. Deux gestes, une fois :
 * - **Reprendre** la liste qui existait dans HA (liste de courses) : HA est seulement LU, les
 *   éléments sont recopiés dans une liste du Synology, sans doublon ;
 * - **Brancher** HA sur la liste du Synology : c'est un réglage À FAIRE DANS HA (guide pas à pas,
 *   adresse à copier — `copierTexte`, l'appli tourne aussi en HTTP).
 */
import { useState } from 'react'
import { Copy, Download, Home, Loader2 } from 'lucide-react'
import { extractApiError, tachesApi, type TacheListe } from '../../api'
import { useToast } from '../common/Toast'
import { copierTexte } from '../../utils/clipboard'

type ListeHA = { entity_id: string; nom: string; a_faire: number | null }

export function RepriseHomeAssistant({ listes, apres }: { listes: TacheListe[]; apres: () => Promise<void> }) {
  const toast = useToast()
  const [etat, setEtat] = useState<{ configure: boolean; listes: ListeHA[] } | null>(null)
  const [source, setSource] = useState('')
  const [cible, setCible] = useState(() => (listes.find(l => l.defaut) ?? listes[0])?.id ?? '')
  const [avecFaites, setAvecFaites] = useState(false)
  const [occupe, setOccupe] = useState(false)

  const charger = async () => {
    setOccupe(true)
    try {
      const r = await tachesApi.homeAssistant()
      setEtat(r)
      setSource(r.listes.find(l => l.entity_id === 'todo.shopping_list')?.entity_id ?? r.listes[0]?.entity_id ?? '')
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(false)
    }
  }

  const reprendre = async () => {
    setOccupe(true)
    try {
      const r = await tachesApi.reprendre(cible, source, avecFaites)
      const morceaux = [`${r.repris} élément${r.repris > 1 ? 's' : ''} repris`]
      if (r.doublons) morceaux.push(`${r.doublons} déjà présent${r.doublons > 1 ? 's' : ''}`)
      if (r.faites_ignorees) morceaux.push(`${r.faites_ignorees} coché${r.faites_ignorees > 1 ? 's' : ''} laissé${r.faites_ignorees > 1 ? 's' : ''}`)
      toast.success(morceaux.join(', '))
      r.echecs.forEach(x => toast.error(x))
      await apres()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(false)
    }
  }

  return (
    <div className="flex flex-col gap-2 bg-white border border-gray-100 rounded-md p-2">
      <p className="text-xs font-medium text-gray-700 flex items-center gap-1"><Download size={12} /> Reprendre une liste de Home Assistant</p>
      <p className="text-[11px] text-gray-500 leading-relaxed">
        Recopie, une fois, les éléments d'une liste de Home Assistant (votre liste de courses) dans une liste du Synology.
        Home Assistant est seulement lu : rien n'y est modifié. Un élément déjà présent n'est pas recopié.
      </p>
      {etat === null ? (
        <button type="button" onClick={charger} disabled={occupe}
          className="self-start flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
          {occupe && <Loader2 size={12} className="animate-spin" />} Voir les listes de Home Assistant
        </button>
      ) : !etat.configure ? (
        <p className="text-xs text-amber-700">
          Home Assistant n'est pas encore relié à Matothèque : un administrateur renseigne son adresse et un jeton dans
          Paramètres › Maison — diffusion.
        </p>
      ) : etat.listes.length === 0 ? (
        <p className="text-xs text-gray-500">Home Assistant n'a aucune liste de tâches.</p>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <select value={source} onChange={e => setSource(e.target.value)} aria-label="Liste de Home Assistant"
            className="text-xs border border-gray-200 rounded px-1.5 py-1">
            {etat.listes.map(l => (
              <option key={l.entity_id} value={l.entity_id}>
                {l.nom}{l.a_faire !== null ? ` (${l.a_faire} à faire)` : ' (indisponible)'}
              </option>
            ))}
          </select>
          <span className="text-xs text-gray-500">→</span>
          <select value={cible} onChange={e => setCible(e.target.value)} aria-label="Liste du Synology"
            className="text-xs border border-gray-200 rounded px-1.5 py-1">
            {listes.map(l => <option key={l.id} value={l.id}>{l.libelle}</option>)}
          </select>
          <label className="flex items-center gap-1 text-xs text-gray-600">
            <input type="checkbox" checked={avecFaites} onChange={e => setAvecFaites(e.target.checked)} />
            reprendre aussi les éléments déjà cochés
          </label>
          <button type="button" onClick={reprendre} disabled={occupe || !source || !cible}
            className="flex items-center gap-1 text-xs px-3 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
            {occupe && <Loader2 size={12} className="animate-spin" />} Reprendre
          </button>
        </div>
      )}
    </div>
  )
}

export function GuideBranchementHA({ listes }: { listes: TacheListe[] }) {
  const toast = useToast()
  const comptes = Array.from(new Map(listes.filter(l => l.url_caldav).map(l => [l.dav_compte_id, l])).values())
  const copier = async (texte: string) => {
    if (await copierTexte(texte)) toast.success('Adresse copiée')
    else toast.error("Copie impossible : sélectionnez l'adresse à la main.")
  }

  return (
    <details className="bg-white border border-gray-100 rounded-md p-2 text-xs text-gray-600">
      <summary className="cursor-pointer font-medium text-gray-700 flex items-center gap-1">
        <Home size={12} /> Brancher Home Assistant sur ces listes
      </summary>
      <ol className="list-decimal pl-5 mt-2 flex flex-col gap-1.5 leading-relaxed">
        <li>Dans Home Assistant : <strong>Paramètres › Appareils et services › Ajouter une intégration</strong>, puis « <strong>CalDAV</strong> ».</li>
        <li>
          Remplissez :
          {comptes.length === 0 ? <span> l'adresse CalDAV de votre Synology,</span> : comptes.map(l => (
            <span key={l.dav_compte_id} className="flex flex-wrap items-center gap-1.5 mt-1">
              URL <code className="bg-gray-50 border border-gray-200 rounded px-1 break-all">{l.url_caldav}</code>
              <button type="button" onClick={() => copier(l.url_caldav!)} aria-label="Copier l'adresse CalDAV"
                className="p-0.5 text-gray-500 hover:text-blue-600"><Copy size={12} /></button>
              {l.identifiant && <>· utilisateur <code className="bg-gray-50 border border-gray-200 rounded px-1">{l.identifiant}</code></>}
            </span>
          ))}
          {' '}le mot de passe de ce compte, et laissez « Vérifier le certificat SSL » coché (sauf certificat auto-signé).
        </li>
        <li>Home Assistant crée une liste par liste de tâches du Synology (par exemple <code>todo.maison</code>) : ajoutez-la
          à votre tableau de bord (carte « Liste de tâches »). Ajouter et cocher depuis Home Assistant écrit sur le Synology.</li>
        <li>Après la reprise ci-dessus, retirez l'ancienne liste de courses de votre tableau de bord.</li>
      </ol>
    </details>
  )
}
