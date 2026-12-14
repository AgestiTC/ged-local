/**
 * LireVoix — 🔊 « Lire à voix haute » une réponse de l'IA, sur un appareil relié à Home Assistant
 * ===============================================================================================
 * Chat, mode Question de la GED, rendu d'un rapport. Premier clic : on choisit l'appareil (retenu pour son
 * compte) ; ensuite un clic lit, la flèche change d'appareil. Absent si Home Assistant n'est pas relié.
 * Une voix qui n'est pas connue comme locale demande confirmation à CHAQUE lecture (le serveur l'exige aussi).
 */
import { useEffect, useId, useState } from 'react'
import { ChevronDown, Loader2, Square, Volume2 } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError } from '../../api'
import { lectureVoixApi } from '../../api/lectureVoix'
import { useAuthStore } from '../../stores/authStore'
import { useLectureVoixStore } from '../../stores/lectureVoixStore'
import { estEnfant } from '../../utils/acces'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import { useToast } from '../common/Toast'
import ChoixAppareilVoix from './ChoixAppareilVoix'

export default function LireVoix({ texte, disabled = false, className }: {
  texte: string; disabled?: boolean; className?: string
}) {
  const id = useId()
  const toast = useToast()
  const { etat, enLecture, charger, debuter, finir } = useLectureVoixStore()
  const [occupe, setOccupe] = useState(false)
  // « lire » : le choix fait, la lecture demandée par le premier clic suit.
  const [choisir, setChoisir] = useState<'lire' | 'changer' | null>(null)
  const [confirmer, setConfirmer] = useState(false)
  const enfant = useAuthStore(estEnfant)          // fermé aux comptes enfant : ne pas demander, un refus s'afficherait
  useEffect(() => { if (!enfant) charger() }, [charger, enfant])

  if (enfant || !etat?.configure) return null
  const choix = etat.choix
  const lu = enLecture === id

  const lire = async (confirme: boolean) => {
    setOccupe(true)
    try {
      const r = await lectureVoixApi.lire(texte, confirme)
      debuter(id, r.secondes)
      toast.success(`Lecture sur ${r.nom}${r.coupe ? ' (début seulement : le texte est long)' : ''}`)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(false)
      setConfirmer(false)
    }
  }
  const demander = () => {
    const retenu = useLectureVoixStore.getState().etat?.choix
    if (!retenu) setChoisir('lire')
    else if (retenu.locale) void lire(false)
    else setConfirmer(true)
  }
  const arreter = async () => {
    try { await lectureVoixApi.arreter(); finir() } catch (e) { toast.error(extractApiError(e)) }
  }

  const bouton = 'p-1.5 rounded-md hover:bg-gray-100 disabled:opacity-40'
  return (
    <span className={clsx('inline-flex items-center', className)}>
      {lu && choix?.arretable ? (
        <button type="button" onClick={arreter} aria-label="Arrêter la lecture" title={`Arrêter la lecture sur ${choix.nom}`}
          className={clsx(bouton, 'text-blue-600')}>
          <Square size={13} />
        </button>
      ) : (
        <button type="button" onClick={demander} disabled={disabled || occupe || !texte.trim()} aria-busy={occupe}
          aria-label="Lire à voix haute" title={choix ? `Lire à voix haute sur ${choix.nom}` : 'Lire à voix haute…'}
          className={clsx(bouton, 'text-gray-400 hover:text-gray-700')}>
          {occupe ? <Loader2 size={13} className="animate-spin" /> : <Volume2 size={13} />}
        </button>
      )}
      {choix && (
        <button type="button" onClick={() => setChoisir('changer')} aria-label="Changer d'appareil de lecture"
          title={`Lecture sur ${choix.nom} — changer d'appareil`}
          className="py-1.5 pr-1 text-gray-300 hover:text-gray-600">
          <ChevronDown size={11} />
        </button>
      )}
      {choisir && (
        <ChoixAppareilVoix actuel={choix} puisLire={choisir === 'lire'} onFermer={() => setChoisir(null)}
          onChoisi={() => { const suite = choisir === 'lire'; setChoisir(null); finir(); if (suite) demander() }} />
      )}
      {confirmer && (
        <ConfirmationSortieInternet titre="Lire avec cette voix ?" occupe={occupe}
          message={<>Pour le lire sur <strong>{choix?.nom}</strong>, le texte de cette réponse est confié à une voix qui
            n'est pas connue comme installée chez vous : il peut être envoyé sur Internet (Google, Nabu Casa…).</>}
          pied="Si cette voix est bien chez vous, cochez-le dans le choix de l'appareil : la question ne reviendra plus."
          onAnnuler={() => setConfirmer(false)} onConfirmer={() => void lire(true)} />
      )}
    </span>
  )
}
