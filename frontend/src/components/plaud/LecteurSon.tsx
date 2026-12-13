/** Lecteur d'un enregistrement, avec « Voix plus claire » pour les réunions lointaines ou étouffées. */
import { useEffect, useRef, useState } from 'react'
import { AudioLines } from 'lucide-react'
import { renforcer, type Renfort } from '../../utils/voixClaire'

const CLE = 'plaud-voix-claire'
const lireChoix = () => { try { return localStorage.getItem(CLE) === '1' } catch { return false } }

export default function LecteurSon({ src, titre, onAbsent }: { src: string; titre: string; onAbsent: () => void }) {
  const lecteur = useRef<HTMLAudioElement>(null)
  const renfort = useRef<Renfort | null>(null)
  const [clair, setClair] = useState(lireChoix)
  const possible = typeof AudioContext !== 'undefined'

  useEffect(() => () => { renfort.current?.fermer(); renfort.current = null }, [])

  const appliquer = (oui: boolean) => {
    // Jamais demandé : on ne touche pas au son du lecteur.
    if (!lecteur.current || (!oui && !renfort.current)) return
    renfort.current ??= renforcer(lecteur.current)
    renfort.current.activer(oui)
  }
  const basculer = () => {
    const oui = !clair
    setClair(oui)
    try { localStorage.setItem(CLE, oui ? '1' : '0') } catch { /* navigation privée : le choix vaut pour cette page */ }
    appliquer(oui)
  }

  return (
    <div className="space-y-1.5">
      <audio ref={lecteur} controls preload="none" className="w-full" src={src} aria-label={`Écouter ${titre}`}
        onPlay={() => { if (possible) appliquer(clair) }} onError={onAbsent} />
      {possible && (
        <button type="button" aria-pressed={clair} onClick={basculer}
          title="Remonte les voix faibles ou étouffées à l'écoute. L'enregistrement n'est pas modifié."
          className={`flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border ${clair ? 'bg-teal-700 border-teal-700 text-white' : 'border-gray-300 hover:bg-gray-50'}`}>
          <AudioLines size={13} /> Voix plus claire
        </button>
      )}
    </div>
  )
}
