/** Choix de l'appareil qui lit les réponses (assistant vocal ou enceinte) et de sa voix — retenu pour son compte. */
import { useEffect, useState } from 'react'
import { AlertTriangle, Loader2, Volume2 } from 'lucide-react'
import { extractApiError } from '../../api'
import { lectureVoixApi, type AppareilsLecture, type ChoixRetenu } from '../../api/lectureVoix'
import { useLectureVoixStore } from '../../stores/lectureVoixStore'
import Modale from '../common/Modale'

const eteint = (etat: string | null) => (etat === 'unavailable' ? ' (hors ligne)' : '')
const CHAMP = 'w-full text-sm border border-gray-200 rounded-lg px-2 py-1.5 bg-white'

export default function ChoixAppareilVoix({ actuel, puisLire, onFermer, onChoisi }: {
  actuel: ChoixRetenu | null; puisLire: boolean; onFermer: () => void; onChoisi: () => void
}) {
  const poser = useLectureVoixStore(s => s.poser)
  const [appareils, setAppareils] = useState<AppareilsLecture | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [cible, setCible] = useState(actuel?.cible ?? '')
  const [tts, setTts] = useState(actuel?.tts ?? '')
  const [locale, setLocale] = useState(actuel?.voix_locale ?? false)
  const [occupe, setOccupe] = useState(false)

  useEffect(() => {
    lectureVoixApi.appareils().then(a => {
      setAppareils(a)
      // La voix installée à la maison d'abord : rien ne sort.
      setTts(t => t || (a.voix.find(v => v.locale) ?? a.voix[0])?.entity_id || '')
    }).catch(e => setErreur(extractApiError(e)))
  }, [])

  const enceinte = cible.startsWith('media_player.')
  const reconnue = enceinte && !!appareils?.voix.find(v => v.entity_id === tts)?.locale
  const nom = [...(appareils?.assistants ?? []), ...(appareils?.enceintes ?? [])].find(a => a.entity_id === cible)?.nom
  const aucun = appareils && !appareils.assistants.length && !appareils.enceintes.length

  const enregistrer = async () => {
    setOccupe(true); setErreur(null)
    try {
      poser(await lectureVoixApi.choisir({
        cible, nom: nom ?? cible, tts: enceinte ? tts : null, voix_locale: !reconnue && locale }))
      onChoisi()
    } catch (e) {
      setErreur(extractApiError(e))
      setOccupe(false)
    }
  }

  return (
    <Modale titre="Lire à voix haute" icone={<Volume2 size={16} className="text-blue-600" />} occupe={occupe} onFermer={onFermer}
      actions={<>
        <button type="button" onClick={onFermer} disabled={occupe}
          className="px-3 py-2 text-sm rounded-lg border border-gray-300 hover:bg-gray-50">Annuler</button>
        <button type="button" onClick={enregistrer} disabled={occupe || !nom || (enceinte && !tts)}
          className="px-4 py-2 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-40">
          {puisLire ? 'Choisir et lire' : 'Enregistrer'}
        </button>
      </>}>
      <div className="flex flex-col gap-3 text-sm text-gray-700 whitespace-normal">
        {!appareils && !erreur && (
          <p className="text-gray-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Lecture de Home Assistant…</p>
        )}
        {erreur && <p role="alert" className="text-red-600 flex items-center gap-1.5"><AlertTriangle size={14} className="shrink-0" /> {erreur}</p>}
        {aucun && <p className="text-amber-700">Home Assistant ne connaît aucun assistant vocal ni aucune enceinte.</p>}
        {appareils && !aucun && (
          <label className="flex flex-col gap-1">
            Appareil
            <select value={cible} onChange={e => { setCible(e.target.value); setLocale(false) }} className={CHAMP}>
              <option value="">— choisir —</option>
              {appareils.assistants.length > 0 && (
                <optgroup label="Assistants vocaux">
                  {appareils.assistants.map(a => <option key={a.entity_id} value={a.entity_id}>{a.nom}{eteint(a.etat)}</option>)}
                </optgroup>
              )}
              {appareils.enceintes.length > 0 && (
                <optgroup label="Enceintes">
                  {appareils.enceintes.map(a => <option key={a.entity_id} value={a.entity_id}>{a.nom}{eteint(a.etat)}</option>)}
                </optgroup>
              )}
            </select>
          </label>
        )}
        {appareils && enceinte && (appareils.voix.length ? (
          <label className="flex flex-col gap-1">
            Voix
            <select value={tts} onChange={e => { setTts(e.target.value); setLocale(false) }} className={CHAMP}>
              {appareils.voix.map(v => (
                <option key={v.entity_id} value={v.entity_id}>{v.nom}{v.locale ? ' — installée chez vous' : ''}</option>
              ))}
            </select>
          </label>
        ) : <p className="text-amber-700">Home Assistant n'a aucune voix de synthèse : ajoutez-y Piper, qui fonctionne sans Internet.</p>)}
        {cible && !reconnue && (!enceinte || tts) && (
          <label className="flex items-start gap-2 text-xs text-gray-600">
            <input type="checkbox" checked={locale} onChange={e => setLocale(e.target.checked)} className="mt-0.5" />
            <span>
              {enceinte ? 'Cette voix' : "La voix de cet assistant, réglée dans Home Assistant,"} est installée chez moi : rien ne
              sort sur Internet. Sans cette coche, chaque lecture demandera une confirmation.
            </span>
          </label>
        )}
      </div>
    </Modale>
  )
}
