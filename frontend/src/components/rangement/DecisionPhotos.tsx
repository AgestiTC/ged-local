/**
 * Rangement › Photos (docs/plan-photos-synology.md, étape 3) : à qui sont les photos du dossier affiché. La décision vaut
 * pour ses sous-dossiers qui n'ont pas la leur. Elle ne déplace rien : « Préparer », plus bas, en tire le lot.
 */
import { useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { extractApiError } from '../../api'
import { photosApi, type ChoixPhotos, type DecisionPhotos as Decision, type ModePhotos } from '../../api/photosARanger'
import { useToast } from '../common/Toast'
import { CHOIX_PHOTOS, decisionDe, libelleEndroit } from './niveauxPhotos'

const ORDRE: ChoixPhotos[] = ['thomas', 'marie_laure', 'commun', 'laisser']

export function texteAttente(d: Decision): string | null {
  if (d.choix === 'laisser') return 'Ces photos restent où elles sont.'
  if (d.attente === 'emplacement') {
    return 'Ce dossier n\'est dans aucun emplacement du Rangement : déclare son compte ou son partage (Rangement › Carte), '
      + 'avec le droit d\'écriture pour svc-rangement, puis reviens ici. La décision est gardée.'
  }
  if (d.attente === 'arrivee') {
    return d.choix === 'commun'
      ? 'Le partage « photo » n\'est pas un emplacement du Rangement : déclare-le (Rangement › Carte), avec le droit '
        + 'd\'écriture pour svc-rangement. La décision est gardée.'
      : 'Le compte de destination n\'est pas un emplacement du Rangement : déclare-le (Rangement › Carte), avec le droit '
        + 'd\'écriture pour svc-rangement. La décision est gardée.'
  }
  return null
}

export default function DecisionPhotos({ chemin, endroit, decisions, apresChangement }: {
  chemin: string
  endroit: string
  decisions: readonly Decision[]
  apresChangement: () => void
}) {
  const toast = useToast()
  const valable = decisionDe(chemin, decisions)
  const propre = valable && valable.chemin.toLowerCase() === chemin.toLowerCase() ? valable : null
  const racine = chemin.toLowerCase() === endroit.toLowerCase()
  const [mode, setMode] = useState<ModePhotos>('dossier')
  const [occupe, setOccupe] = useState(false)
  // Un autre dossier affiché : le mode repart de sa décision (à la racine du compte, toujours « par mois »).
  useEffect(() => { setMode(racine ? 'mois' : propre?.mode ?? 'dossier') }, [chemin, racine, propre?.mode])

  const nom = racine ? libelleEndroit(endroit) : chemin.split('/').pop() ?? chemin
  const decider = async (choix: ChoixPhotos | null, m: ModePhotos = mode) => {
    setOccupe(true)
    try {
      const r = await photosApi.decider([chemin], choix, m)
      const fait = choix ? `« ${nom} » : ${CHOIX_PHOTOS[choix]}.` : `Décision retirée pour « ${nom} ».`
      toast.success(fait + (r.propositions_retirees ? ` ${r.propositions_retirees} photos ne sont plus préparées.` : ''))
      apresChangement()
    } catch (err) { toast.error(extractApiError(err, 'Décision impossible')) }
    finally { setOccupe(false) }
  }
  const changerMode = (m: ModePhotos) => {
    setMode(m)
    if (propre && propre.choix !== 'laisser') void decider(propre.choix, m)
  }

  return (
    <section className="border border-gray-200 rounded p-3 space-y-2" aria-label="À qui sont ces photos">
      <h2 className="text-sm font-semibold text-gray-700">À qui sont les photos de « {nom} » ?</h2>
      <p className="text-xs text-gray-500">La décision vaut aussi pour ses sous-dossiers, sauf ceux qui ont la leur. Rien ne bouge
        avant le lot, plus bas. Seules les photos partent : les documents, logos et scans du dossier restent où ils sont.</p>
      {valable && !propre && (
        <p className="text-xs text-gray-600">Décidé plus haut, sur « {valable.chemin.split('/').pop()} » :{' '}
          <strong>{CHOIX_PHOTOS[valable.choix]}</strong>. Un choix ici le remplace pour ce dossier.</p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {ORDRE.map(c => (
          <button key={c} type="button" disabled={occupe} aria-pressed={propre?.choix === c} onClick={() => void decider(c)}
            className={`text-sm px-3 py-1.5 border rounded disabled:opacity-50 ${propre?.choix === c
              ? 'bg-green-600 border-green-600 text-white' : 'border-gray-300 hover:bg-gray-50'}`}>
            {CHOIX_PHOTOS[c]}
          </button>
        ))}
        <label className="text-sm text-gray-600 flex items-center gap-1">
          Rangées
          <select value={mode} disabled={occupe || racine} onChange={e => changerMode(e.target.value as ModePhotos)}
            className="border border-gray-300 rounded px-2 py-1 text-sm disabled:opacity-60">
            <option value="dossier">dans un dossier « {nom} »</option>
            <option value="mois">par mois (AAAA/AAAA-MM)</option>
          </select>
        </label>
        {propre && (
          <button type="button" disabled={occupe} onClick={() => void decider(null)}
            className="text-sm text-gray-600 underline disabled:opacity-50">Retirer la décision</button>
        )}
        {occupe && <Loader2 size={15} className="animate-spin text-gray-500" />}
      </div>
      {racine && <p className="text-xs text-gray-500">À la racine du compte, les photos sont rangées par mois.</p>}
      {valable && texteAttente(valable) && <p className="text-xs text-amber-800">{texteAttente(valable)}</p>}
    </section>
  )
}
