/**
 * Paramètres › Dossiers — Parents
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarDays, Save } from 'lucide-react'
import { slugDossierParents } from '../../utils/dossierParents'
import { dossiersApi } from '../../api'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function DossiersParents({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { config, setConfig, savingConfig, sauvegarderConfig } = ctx
  const { secProps } = nav
  const [slugParents, setSlugParents] = useState<string | null>(null)
  useEffect(() => { dossiersApi.list().then(l => setSlugParents(slugDossierParents(l))).catch(() => {}) }, [])

  // Retour du flux OAuth Google (redirection callback → /settings?connecteur=gdrive&statut=…).
  return (
    <CollapsibleSection {...secProps('set-dossiers')} id="set-dossiers" icon={<CalendarDays size={16} className="text-emerald-600" />} title="Dossiers — Parents">
     <div className="pt-1">

    {/* ── Dossiers thématiques › Parents ─────────────────── */}
    <section>
      <h2 className="text-base font-semibold text-gray-800 mb-1">Date du terme</h2>
      <p className="text-xs text-gray-400 mb-3">
        Ancre du rétroplanning du dossier{' '}
        {slugParents
          ? <Link to={`/dossiers/${slugParents}`} className="text-blue-600 hover:underline">« Devenir parent »</Link>
          : <span title="Le dossier « Devenir parent » n'est pas installé : installe-le depuis Dossiers pour obtenir le lien.">« Devenir parent » (non installé)</span>}. Toutes les fenêtres de mois — avant la naissance comme
        par âge de l'enfant — se calculent depuis cette date.
      </p>

      <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
        <label className="block">
          <span className="text-sm font-medium text-gray-700">Date présumée d'accouchement</span>
          <input
            type="date"
            value={config.parents_date_terme ?? ''}
            onChange={e => setConfig(c => ({ ...c, parents_date_terme: e.target.value }))}
            className="mt-1 block px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white"
          />
        </label>
        <p className="text-xs text-gray-400">
          Laissée vide, le planning reste consultable : les mois s'affichent par leur rang
          (« 5ᵉ mois de grossesse ») sans dates calendaires. Renseignée, elle date chaque
          échéance — un accouchement réel s'en écarte presque toujours de quelques jours.
        </p>
        <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
          className="flex items-center gap-1.5 px-3 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors">
          {savingConfig ? <LoadingSpinner size={14} /> : <Save size={14} />} Enregistrer
        </button>
      </div>
    </section>

     </div>
    </CollapsibleSection>
  )
}
