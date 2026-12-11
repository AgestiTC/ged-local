/**
 * Paramètres › À propos
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { FileText } from 'lucide-react'
import { SelonDestination } from '../ia/SelonDestination'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresNav } from './useParametres'

export default function AProposSection({ nav }: { nav: ParametresNav }) {
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-apropos')} id="set-apropos" icon={<FileText size={16} className="text-gray-500" />} title="À propos">
     <div className="pt-1">

    {/* ── À propos ──────────────────────────────────────── */}
    <section>
      <div className="bg-white border border-gray-200 rounded-lg p-4 text-sm text-gray-600 space-y-1">
        <p><strong>Matothèque</strong> — Plateforme locale de gestion documentaire intelligente (version affichée dans la barre latérale)</p>
        <p className="text-gray-400">
          <SelonDestination
            local="100% local · Aucune donnée envoyée vers le cloud"
            geco="IA GECO activée : tes demandes interactives sont traitées par GECO, service externe de confiance. L'indexation reste locale."
            inconnu="Destination de l'IA (locale ou GECO) en cours de vérification…" />
        </p>
        <div className="flex flex-wrap gap-2 pt-2">
          {['Ollama', 'Apache Tika', 'PostgreSQL + pgvector', 'FastAPI', 'React 18'].map(tech => (
            <span key={tech} className="text-xs px-2 py-0.5 bg-gray-100 text-gray-500 rounded-full">{tech}</span>
          ))}
        </div>
      </div>
    </section>

     </div>
    </CollapsibleSection>
  )
}
