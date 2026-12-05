/**
 * Paramètres › Recherche & pertinence
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Search } from 'lucide-react'
import PertinenceSlider from './PertinenceSlider'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresNav } from './useParametres'

export default function RecherchePertinence({ nav }: { nav: ParametresNav }) {
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-recherche')} id="set-recherche" icon={<Search size={16} className="text-blue-600" />} title="Recherche & pertinence">
     <div className="pt-1">

    {/* ── Recherche & pertinence (curseur souple ↔ stricte) ─ */}
    <section>
      <h2 className="text-base font-semibold text-gray-800 mb-1">Exigence de pertinence</h2>
      <p className="text-xs text-gray-400 mb-3">
        Règle le niveau au-dessous duquel un document est considéré hors-sujet et masqué des résultats.
      </p>
      <PertinenceSlider />
    </section>

     </div>
    </CollapsibleSection>
  )
}
