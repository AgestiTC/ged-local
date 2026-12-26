/**
 * Paramètres › Demandes Mise à jour internet › Veille RSS (plan-veille-thematique, étape 2).
 *
 * Le relevé automatique est une sortie internet SANS CLIC : une autorisation permanente, coupée par défaut.
 * Ici : l'interrupteur général (allumer demande confirmation), l'intervalle, et ce qui sort, vers où —
 * chaque dossier autorisé avec l'adresse de ses flux, leur dernier relevé et leur état.
 */
import { useEffect, useState } from 'react'
import { dossiersApi, extractApiError, type VeilleAutoEtat } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'

const INTERVALLES = [1, 3, 6, 12, 24]

function date(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : 'jamais'
}

export default function VeilleAutoReglage() {
  const toast = useToast()
  const [etat, setEtat] = useState<VeilleAutoEtat | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    dossiersApi.lireVeilleAuto().then(setEtat).catch(e => setErreur(extractApiError(e)))
  }, [])

  const regler = async (data: { active?: boolean; heures?: number }) => {
    try {
      setEtat(await dossiersApi.reglerVeilleAuto(data))
    } catch (e) {
      toast.error(`Réglage impossible : ${extractApiError(e)}`)
    }
  }

  const basculer = async (active: boolean) => {
    if (active && !await confirmerTexte(
      'Autoriser le relevé automatique de la veille ? Matothèque contactera, sans demander, les adresses des flux ' +
      'des dossiers cochés (liste ci-dessous). Téléchargement entrant : aucun document n\'est envoyé.')) return
    await regler({ active })
  }

  return (
    <div className="px-4 py-3">
      <p className="text-sm font-medium text-gray-700">Veille RSS (page Dossiers)</p>
      <p className="text-xs text-gray-400 mt-0.5">
        Bouton <strong>« Rafraîchir la veille »</strong> dans un dossier : télécharge le contenu des
        <strong> flux RSS que tu as ajoutés</strong>, sur <strong>confirmation</strong>. Seules les
        <strong> URLs de ces flux</strong> sont contactées (téléchargement <strong>entrant</strong>) ;
        aucun document, tag, résumé, chemin ni nom de fichier n'est envoyé.
      </p>

      {erreur && <p className="text-xs text-red-500 mt-2">Relevé automatique : {erreur}</p>}
      {etat && (
        <div className="mt-2 space-y-2">
          <div className="flex items-center gap-3 flex-wrap">
            <label className="inline-flex items-center gap-2 text-xs text-gray-700">
              <input type="checkbox" role="switch" aria-label="Relevé automatique de la veille"
                checked={etat.active} onChange={e => basculer(e.target.checked)} className="rounded border-gray-300" />
              <strong>Relevé automatique</strong> {etat.active ? 'allumé' : 'coupé'}
            </label>
            <label className="inline-flex items-center gap-1.5 text-xs text-gray-500">
              toutes les
              <select value={etat.heures} onChange={e => regler({ heures: Number(e.target.value) })}
                aria-label="Intervalle du relevé automatique"
                className="border border-gray-200 rounded px-1 py-0.5 text-xs">
                {[...new Set([...INTERVALLES, etat.heures])].sort((a, b) => a - b).map(h => (
                  <option key={h} value={h}>{h} h</option>
                ))}
              </select>
            </label>
          </div>
          {etat.dossiers.length === 0 ? (
            <p className="text-xs text-gray-400">
              Aucun dossier autorisé : un administrateur coche « Relever automatiquement » dans la veille d'un dossier.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {etat.dossiers.map(d => (
                <li key={d.id} className="text-xs">
                  <span className="font-medium text-gray-700">{d.titre}</span>
                  <span className="text-gray-400"> · dernier relevé automatique : {date(d.veille_auto_le)}</span>
                  <ul className="ml-3 mt-0.5 space-y-0.5">
                    {d.flux.map(f => (
                      <li key={f.id} className="text-gray-500 break-all">
                        <code>{f.url}</code>
                        <span className="text-gray-400"> · {date(f.dernier_fetch)}</span>
                        {f.dernier_etat && f.dernier_etat !== 'ok' && <span className="text-red-500"> · {f.dernier_etat}</span>}
                        {f.en_pause && <span className="text-amber-700"> · en pause (10 erreurs de suite)</span>}
                        {!f.actif && <span className="text-gray-400"> · désactivé</span>}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
