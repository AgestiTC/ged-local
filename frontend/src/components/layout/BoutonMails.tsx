/**
 * BoutonMails — ✉ dans l'en-tête, à côté de la cloche : ouvre « Mes mails » (toutes mes boîtes).
 *
 * D9 (plan mails/agenda) : pastille ROUGE = mails prioritaires non traités, et le lien ouvre « Mes mails »
 * filtré sur « Prioritaire » ; sans prioritaire en attente, pastille bleue des non-lus, comme avant.
 *
 * Les compteurs arrivent avec la cloche (`/notifications`, relue chaque minute) : le ✉ n'interroge
 * rien lui-même. Il demande une relecture à chaque changement de page — en quittant « Mes mails », la
 * pastille reflète aussitôt ce qui vient d'être lu ou traité — et au retour sur l'onglet.
 * Invisible sans boîte connectée ou sans session.
 */
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Mail } from 'lucide-react'
import { clsx } from 'clsx'
import { useMailsEnteteStore } from '../../stores/mailsEnteteStore'
import { libellePastille } from '../../utils/mails'
import { boutonIntegre, useEntete } from './enteteIntegre'

export default function BoutonMails() {
  const { pathname } = useLocation()
  const { integre } = useEntete()
  const compteurs = useMailsEnteteStore(s => s.compteurs)
  const relire = useMailsEnteteStore(s => s.relire)

  useEffect(() => { relire() }, [relire, pathname])
  useEffect(() => {
    const auRetour = () => { if (document.visibilityState === 'visible') relire() }
    document.addEventListener('visibilitychange', auRetour)
    return () => document.removeEventListener('visibilitychange', auRetour)
  }, [relire])

  if (!compteurs || compteurs.boites === 0) return null
  const { prioritaires, non_lus: nonLus } = compteurs
  const urgent = prioritaires > 0
  const pastille = libellePastille(urgent ? prioritaires : nonLus)
  const morceaux = [
    urgent ? `${prioritaires} prioritaire${prioritaires > 1 ? 's' : ''} non traité${prioritaires > 1 ? 's' : ''}` : '',
    nonLus > 0 ? `${nonLus} non lu${nonLus > 1 ? 's' : ''}` : '',
  ].filter(Boolean)
  const titre = morceaux.length ? `Mes mails — ${morceaux.join(' · ')}` : 'Mes mails'

  return (
    <Link to={urgent ? '/mails?categorie=prioritaire' : '/mails'} title={titre} aria-label={titre}
      className={clsx('relative flex items-center justify-center min-w-[2.125rem] lg:min-w-0 p-1.5 rounded-md text-gray-500 hover:text-blue-600 hover:bg-gray-100 dark:hover:bg-gray-800', boutonIntegre(integre))}>
      <Mail size={16} />
      {pastille && (
        <span className={clsx(
          'absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full text-white text-[10px] leading-4 font-semibold text-center',
          urgent ? 'bg-red-600' : 'bg-blue-600')}>
          {pastille}
        </span>
      )}
    </Link>
  )
}
