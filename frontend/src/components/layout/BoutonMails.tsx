/**
 * BoutonMails — ✉ dans l'en-tête, à côté de la cloche : ouvre « Mes mails », avec une pastille du
 * nombre de mails NON LUS (toutes mes boîtes).
 *
 * Le compteur vient de `/mail/tableau` (une agrégation SQL sur mes boîtes, légère) : relu toutes les
 * minutes, au retour sur l'onglet et à chaque changement de page — en quittant « Mes mails », la
 * pastille reflète aussitôt ce qui vient d'être lu. Invisible sans boîte connectée ou sans session.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Mail } from 'lucide-react'
import { mailApi } from '../../api'
import { lettresMasquees, libellePastille } from '../../utils/mails'

const RELECTURE_MS = 60_000

export default function BoutonMails() {
  const { pathname } = useLocation()
  const [boites, setBoites] = useState(0)
  const [nonLus, setNonLus] = useState(0)

  const relire = useCallback(() => {
    // Mêmes non-lus que la page : hors indésirables, et hors lettres d'info si elles sont masquées (M6).
    mailApi.tableau(undefined, lettresMasquees())
      .then(t => { setBoites(t.boites.length); setNonLus(t.compteurs.non_lus) })
      .catch(() => { setBoites(0); setNonLus(0) })
  }, [])

  useEffect(() => { relire() }, [relire, pathname])
  useEffect(() => {
    const t = setInterval(relire, RELECTURE_MS)
    const auRetour = () => { if (document.visibilityState === 'visible') relire() }
    document.addEventListener('visibilitychange', auRetour)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', auRetour) }
  }, [relire])

  if (boites === 0) return null
  const pastille = libellePastille(nonLus)
  const titre = nonLus > 0 ? `Mes mails — ${nonLus} non lu${nonLus > 1 ? 's' : ''}` : 'Mes mails'

  return (
    <Link to="/mails" title={titre} aria-label={titre}
      className="relative p-1.5 rounded-md text-gray-500 hover:text-blue-600 hover:bg-gray-100 dark:hover:bg-gray-800">
      <Mail size={16} />
      {pastille && (
        <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-blue-600 text-white text-[10px] leading-4 font-semibold text-center">
          {pastille}
        </span>
      )}
    </Link>
  )
}
