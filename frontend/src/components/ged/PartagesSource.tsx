/**
 * Les partages d'une source SMB, un par ligne (plan partages NAS, étape 6 — 04/12/2026).
 *
 * Une source couvrait « tout le NAS » ; depuis l'étape 4, chaque partage est suivi ou non, a sa fréquence,
 * sa dernière synchro et son état. Ici on les voit d'un coup d'œil — un partage en panne saute aux yeux — et
 * on règle chacun : suivre / ne plus suivre (sans retirer ses fiches), fréquence, synchroniser maintenant.
 */
import { useEffect, useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw } from 'lucide-react'
import {
  sourcesApi, extractApiError, type PartageSource, type ProfilPartage, type Source, type TableauPartages,
} from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import { tailleLisible } from '../../utils/formatInventaire'
import { INTERVALLES, depuis } from './sourcesFormat'

const nombre = (n: number) => n.toLocaleString('fr-FR')

/** Les profils de traitement (étape 7) : ce que la synchro fait d'un fichier qui arrive dans le partage. */
export const PROFILS: { valeur: ProfilPartage; label: string; aide: string }[] = [
  { valeur: 'complet', label: 'Tout traiter', aide: 'Texte, fiche IA (catégorie, résumé, tags) et recherche par le sens.' },
  { valeur: 'sans_ia', label: 'Texte sans IA',
    aide: 'Texte et étiquettes lus (recherche par les mots), aucune IA : ni fiche, ni transcription, ni vecteurs.' },
  { valeur: 'catalogue', label: 'Catalogue seul', aide: "Nom, taille et date seulement : le fichier n'est même pas lu." },
]

/** Le bilan de la dernière synchro d'un partage, en une ligne ; les échecs d'abord. */
export function bilanPartage(p: PartageSource): string | null {
  const r = p.recap
  if (!r) return null
  const morceaux: string[] = []
  if (r.echecs) morceaux.push(`⚠ ${r.echecs} en échec`)
  if (r.nb_dossiers_illisibles) morceaux.push(`⚠ ${r.nb_dossiers_illisibles} dossier(s) illisible(s)`)
  if (r.nouveaux) morceaux.push(`+${r.nouveaux}`)
  if (r.modifies) morceaux.push(`${r.modifies} modifié(s)`)
  if (r.deplaces) morceaux.push(`${r.deplaces} déplacé(s)`)
  if (r.absents) morceaux.push(`${r.absents} disparu(s)`)
  return morceaux.length ? morceaux.join(' · ') : 'aucun changement'
}

/** Le résumé replié : combien de partages suivis, et ceux qui sont en panne. */
export function resumePartages(t: TableauPartages): { texte: string; panne: boolean } {
  const suivis = t.partages.filter(p => p.suivi)
  const pannes = suivis.filter(p => p.etat === 'injoignable')
  const texte = `${suivis.length} partage(s) suivi(s) sur ${t.partages.length}`
    + (pannes.length ? ` · ${pannes.length} en panne : ${pannes.map(p => p.partage).join(', ')}` : '')
    + (t.nas_joignable ? '' : ' · NAS injoignable')
  return { texte, panne: pannes.length > 0 || !t.nas_joignable }
}

export default function PartagesSource({ source }: { source: Source }) {
  const toast = useToast()
  const [tableau, setTableau] = useState<TableauPartages | null>(null)
  const [ouvert, setOuvert] = useState(false)
  const [occupe, setOccupe] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  const charger = () => sourcesApi.partages(source.id)
    .then(t => { setTableau(t); setErreur(null) })
    .catch(e => setErreur(extractApiError(e)))

  useEffect(() => { charger() }, [source.id])  // eslint-disable-line react-hooks/exhaustive-deps

  const regler = async (p: PartageSource,
                        reglage: { suivi?: boolean; intervalle_minutes?: number | null; profil?: ProfilPartage }) => {
    if (reglage.suivi === false && !await confirmerTexte(
      `Ne plus suivre « ${p.partage} » ?\nSes synchros s'arrêtent. Ses ${nombre(p.fiches)} fiche(s) restent dans l'index : `
      + 'rien n\'est retiré, aucun fichier n\'est touché.', 'Ne plus suivre')) return
    setOccupe(p.partage)
    try {
      await sourcesApi.reglerPartage(source.id, p.partage, reglage)
      if (reglage.profil) {
        toast.success(`« ${p.partage} » : ${PROFILS.find(x => x.valeur === reglage.profil)?.label}. Vaut pour les `
          + "fichiers qui arrivent : rien de déjà indexé n'est retraité.")
      }
      await charger()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally { setOccupe(null) }
  }

  const synchroniser = async (p: PartageSource) => {
    setOccupe(p.partage)
    try {
      const r = await sourcesApi.syncPartage(source.id, p.partage)
      toast.success(r.message)
      await charger()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally { setOccupe(null) }
  }

  if (erreur) return <p className="text-xs text-red-600 mt-1 pl-6">Partages illisibles : {erreur}</p>
  if (!tableau) return <p className="text-xs text-gray-400 mt-1 pl-6">Partages…</p>
  const resume = resumePartages(tableau)
  const defaut = INTERVALLES.find(i => i.min === (tableau.intervalle_source || 0))?.label.toLowerCase() ?? 'désactivée'

  return (
    <div className="mt-1.5 pl-6">
      <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert}
        className={`text-xs flex items-center gap-1 ${resume.panne ? 'text-red-600' : 'text-gray-600'} hover:underline`}>
        {ouvert ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        {resume.panne && <AlertTriangle size={12} />}
        {resume.texte}
      </button>
      {ouvert && (
        <div className="mt-1.5 overflow-x-auto">
          {!tableau.nas_joignable && (
            <p className="text-xs text-amber-700 mb-1">{tableau.erreur_nas} La liste vient des réglages et de l'index.</p>
          )}
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-gray-400">
                <th className="font-normal py-1 pr-2">Partage</th>
                <th className="font-normal py-1 pr-2">Suivi</th>
                <th className="font-normal py-1 pr-2 text-right">Fiches</th>
                <th className="font-normal py-1 pr-2 text-right">Volume</th>
                <th className="font-normal py-1 pr-2">Dernière synchro</th>
                <th className="font-normal py-1 pr-2">Fréquence</th>
                <th className="font-normal py-1 pr-2">Traitement</th>
                <th className="font-normal py-1" />
              </tr>
            </thead>
            <tbody>
              {tableau.partages.map(p => {
                const bilan = bilanPartage(p)
                const enPanne = p.suivi && p.etat === 'injoignable'
                return (
                  <tr key={p.partage} className={`border-t border-gray-100 ${enPanne ? 'bg-red-50' : ''}`}>
                    <td className="py-1 pr-2">
                      <span className={p.suivi ? 'font-medium text-gray-800' : 'text-gray-500'}>{p.partage}</span>
                      {enPanne && (
                        <span title={p.erreur ?? undefined} className="ml-1.5 text-red-600">
                          en panne{p.erreur_depuis ? ` ${depuis(p.erreur_depuis)}` : ''}
                        </span>
                      )}
                      {p.sur_nas === false && !enPanne && <span className="ml-1.5 text-gray-400">absent du NAS</span>}
                      {p.absentes > 0 && <span className="ml-1.5 text-amber-700">{nombre(p.absentes)} disparue(s)</span>}
                    </td>
                    <td className="py-1 pr-2">
                      {p.suivi_par ? (
                        <span className="text-gray-400" title="Un partage n'est lu que par une source.">par {p.suivi_par}</span>
                      ) : (
                        <input type="checkbox" checked={p.suivi} disabled={occupe === p.partage}
                          aria-label={`Suivre ${p.partage}`}
                          onChange={e => regler(p, { suivi: e.target.checked })} />
                      )}
                    </td>
                    <td className="py-1 pr-2 text-right tabular-nums">{nombre(p.fiches)}</td>
                    <td className="py-1 pr-2 text-right tabular-nums">{p.fiches ? tailleLisible(p.volume) : '—'}</td>
                    <td className="py-1 pr-2">
                      {p.suivi ? (
                        <>
                          <span className="text-gray-500">{depuis(p.dernier_sync)}</span>
                          {bilan && <span className={`ml-1.5 ${bilan.startsWith('⚠') ? 'text-red-600' : 'text-gray-400'}`}>{bilan}</span>}
                          {p.en_cours > 0 && <span className="ml-1.5 text-blue-600">{p.en_cours} en cours</span>}
                        </>
                      ) : <span className="text-gray-300">—</span>}
                    </td>
                    <td className="py-1 pr-2">
                      {p.suivi && (
                        <select value={p.intervalle_minutes ?? ''} disabled={occupe === p.partage}
                          aria-label={`Fréquence de ${p.partage}`}
                          onChange={e => regler(p, { intervalle_minutes: e.target.value === '' ? null : Number(e.target.value) })}
                          className="text-xs border border-gray-200 rounded px-1 py-0.5 bg-white text-gray-700">
                          <option value="">Comme la source ({defaut})</option>
                          {INTERVALLES.map(i => <option key={i.min} value={i.min}>{i.label}</option>)}
                        </select>
                      )}
                    </td>
                    <td className="py-1 pr-2">
                      {p.suivi && (
                        <select value={p.profil} disabled={occupe === p.partage}
                          aria-label={`Traitement de ${p.partage}`}
                          title={PROFILS.find(x => x.valeur === p.profil)?.aide}
                          onChange={e => regler(p, { profil: e.target.value as ProfilPartage })}
                          className={`text-xs border border-gray-200 rounded px-1 py-0.5 bg-white ${
                            p.profil === 'complet' ? 'text-gray-700' : 'text-amber-700'}`}>
                          {PROFILS.map(x => <option key={x.valeur} value={x.valeur} title={x.aide}>{x.label}</option>)}
                        </select>
                      )}
                    </td>
                    <td className="py-1 text-right">
                      {p.suivi && (
                        <button type="button" onClick={() => synchroniser(p)} disabled={occupe === p.partage}
                          aria-label={`Synchroniser ${p.partage}`}
                          title={`Comparer « ${p.partage} » à l'index et ne traiter que les écarts.`}
                          className="p-1 text-blue-600 hover:bg-blue-50 rounded disabled:opacity-50">
                          <RefreshCw size={12} className={occupe === p.partage ? 'animate-spin' : ''} />
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
