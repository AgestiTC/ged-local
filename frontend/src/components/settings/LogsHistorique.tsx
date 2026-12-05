/**
 * Paramètres › Logs & historique
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Link } from 'react-router-dom'
import { FileText } from 'lucide-react'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresNav } from './useParametres'

export default function LogsHistorique({ nav }: { nav: ParametresNav }) {
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-logs')} id="set-logs" icon={<FileText size={16} className="text-gray-600" />} title="Logs & historique">
     <div className="pt-1">
    <section>
      <p className="text-xs text-gray-400 mb-3">
        Historique des tâches (<strong>qui fait quoi</strong> / <strong>que s'est-il passé</strong>)
        + journal technique (<strong>debug</strong>), et <strong>purge</strong> de l'historique
        (fenêtre de confirmation, jamais les tâches en cours).
      </p>
      <Link to="/logs" className="inline-flex items-center gap-2 px-3 py-2 bg-gray-800 text-white text-sm rounded-lg hover:bg-gray-900">
        <FileText size={15} /> Ouvrir les logs
      </Link>
    </section>
     </div>
    </CollapsibleSection>
  )
}
