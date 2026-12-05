/**
 * Paramètres › Statistiques
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Database, FileText, HardDrive } from 'lucide-react'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import { STATUT_LABELS } from './parametresUtils'
import { formatOctets } from '../../utils/format'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function StatistiquesSection({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { stats } = ctx
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-stats')} id="set-stats" icon={<Database size={16} className="text-blue-600" />} title="Statistiques">
     <div className="pt-1">

    {/* ── Statistiques ─────────────────────────────────── */}
    <section>
      {stats === null ? (
        <LoadingSpinner label="Chargement des statistiques…" />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="bg-white border border-gray-200 rounded-lg p-4 flex items-center gap-3">
            <Database size={20} className="text-blue-500 shrink-0" />
            <div>
              <p className="text-2xl font-bold text-gray-800">{stats.total_documents.toLocaleString('fr-FR')}</p>
              <p className="text-xs text-gray-500">Documents indexés</p>
            </div>
          </div>

          <div className="bg-white border border-gray-200 rounded-lg p-4 flex items-center gap-3">
            <HardDrive size={20} className="text-purple-500 shrink-0" />
            <div>
              <p className="text-2xl font-bold text-gray-800">{formatOctets(stats.taille_totale_octets)}</p>
              <p className="text-xs text-gray-500">Volume indexé</p>
            </div>
          </div>

          <div className="bg-white border border-gray-200 rounded-lg p-4 flex items-center gap-3">
            <FileText size={20} className="text-green-500 shrink-0" />
            <div>
              <p className="text-2xl font-bold text-gray-800">
                {(stats.par_statut['enriched'] ?? 0).toLocaleString('fr-FR')}
              </p>
              <p className="text-xs text-gray-500">Enrichis par IA</p>
            </div>
          </div>

          {Object.entries(stats.par_statut).length > 0 && (
            <div className="sm:col-span-3 bg-white border border-gray-200 rounded-lg p-4">
              <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Répartition par statut</p>
              <div className="flex flex-wrap gap-2">
                {Object.entries(stats.par_statut).map(([statut, nb]) => {
                  const s = STATUT_LABELS[statut] ?? { label: statut, color: 'text-gray-600 bg-gray-50' }
                  return (
                    <span key={statut} className={`text-xs px-2.5 py-1.5 rounded-lg font-medium ${s.color}`}>
                      {s.label} : {nb}
                    </span>
                  )
                })}
              </div>
            </div>
          )}

          {stats.categories.length > 0 && (
            <div className="sm:col-span-3 bg-white border border-gray-200 rounded-lg p-4">
              <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Catégories principales</p>
              <div className="space-y-1.5">
                {stats.categories.slice(0, 6).map(c => {
                  const pct = stats.total_documents > 0
                    ? Math.round((c.nb_documents / stats.total_documents) * 100)
                    : 0
                  return (
                    <div key={c.categorie} className="flex items-center gap-2">
                      <span className="text-xs text-gray-600 w-32 shrink-0 truncate">{c.categorie}</span>
                      <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                        <div className="h-full bg-blue-400 rounded-full" style={{ width: `${pct}%` }} />
                      </div>
                      <span className="text-xs text-gray-400 w-8 text-right shrink-0">{c.nb_documents}</span>
                    </div>
                  )
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
     </div>
    </CollapsibleSection>
  )
}
