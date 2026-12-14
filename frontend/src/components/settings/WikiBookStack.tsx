/**
 * Paramètres › Wiki BookStack
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { BookOpen, CheckCircle, Save, XCircle } from 'lucide-react'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import PasserelleProjets from './PasserelleProjets'
import { useWikiPrefsStore } from '../../stores/wikiPrefsStore'
import SecretEnregistre from '../common/SecretEnregistre'
import { placeholderSecret } from '../../utils/secretsConfig'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function WikiBookStack({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { statuts, config, setConfig, secretsDefinis, savingConfig, testing, badgeTest, testerService, sauvegarderConfig } = ctx
  const { secProps } = nav
  // Préférence d'affichage du menu Wiki (persistée localement).
  const shelvesCollapsedDefault = useWikiPrefsStore(s => s.shelvesCollapsedDefault)
  const setShelvesCollapsedDefault = useWikiPrefsStore(s => s.setShelvesCollapsedDefault)
  return (
    <CollapsibleSection {...secProps('set-wiki')} id="set-wiki" icon={<BookOpen size={16} className="text-purple-600" />} title="Wiki BookStack">
     <div className="pt-1">

    {/* ── Wiki BookStack (publication de tutos) ──────────── */}
    <section>
      <p className="text-xs text-gray-400 mb-3">
        Publier des documents ou rapports comme pages (tutos) sur le wiki. Le jeton est chiffré en base.
        Créez-le dans BookStack : <em>Profil → Jetons d'API</em> (avec une date d'expiration future).
      </p>
      <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
        {/* URL + statut + test */}
        <div className="flex flex-wrap items-center gap-2">
          {statuts.bookstack === null ? <LoadingSpinner size={16} />
            : statuts.bookstack ? <CheckCircle size={16} className="text-green-500 shrink-0" />
            : <XCircle size={16} className="text-gray-300 shrink-0" />}
          <label className="text-sm w-20 shrink-0 text-gray-600">URL</label>
          <input
            type="text"
            value={config.bookstack_url ?? ''}
            onChange={e => setConfig(c => ({ ...c, bookstack_url: e.target.value }))}
            placeholder="https://wiki.agesti.fr"
            className="flex-1 min-w-[9rem] text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-purple-400"
          />
          <button
            type="button"
            onClick={() => testerService('bookstack')}
            disabled={testing === 'bookstack'}
            className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
          >
            {testing === 'bookstack' ? 'Test…' : 'Tester'}
          </button>
          {badgeTest('bookstack')}
        </div>

        {/* Token ID */}
        <div className="flex items-center gap-2">
          <span className="w-4 shrink-0" />
          <label className="text-sm w-20 shrink-0 text-gray-600">Token ID</label>
          <input
            type="text"
            value={config.bookstack_token_id ?? ''}
            onChange={e => setConfig(c => ({ ...c, bookstack_token_id: e.target.value }))}
            placeholder="Identifiant du jeton"
            className="flex-1 min-w-0 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-purple-400"
          />
        </div>

        {/* Token Secret */}
        <div className="flex items-center gap-2">
          <span className="w-4 shrink-0" />
          <label className="text-sm w-20 shrink-0 text-gray-600">Secret</label>
          <input
            type="password"
            value={config.bookstack_token_secret ?? ''}
            onChange={e => setConfig(c => ({ ...c, bookstack_token_secret: e.target.value }))}
            placeholder={placeholderSecret(secretsDefinis.bookstack_token_secret, "••• laisser vide pour conserver le secret existant •••")}
            className="flex-1 min-w-0 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-purple-400"
          />
        </div>
        <SecretEnregistre defini={secretsDefinis.bookstack_token_secret} className="ml-28" />

        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={sauvegarderConfig}
            disabled={savingConfig}
            className="flex items-center gap-2 px-3 py-2 bg-purple-600 text-white text-sm rounded-lg hover:bg-purple-700 disabled:opacity-50"
          >
            <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </div>
    </section>

    {/* ── Passerelle de publication (projets & jetons entrants) ── */}
    <PasserelleProjets />

    {/* ── Affichage du menu Wiki (préférence locale, sans réseau) ── */}
    <section className="mt-4">
      <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Affichage du menu Wiki</h3>
      <div className="bg-white border border-gray-200 rounded-lg p-4">
        <label className="flex items-center justify-between gap-4 cursor-pointer">
          <span className="flex flex-col">
            <span className="text-sm text-gray-700">Replier les étagères par défaut</span>
            <span className="text-xs text-gray-400">
              À l'ouverture de « Wiki → Liste des livres », les sections d'étagères démarrent repliées
              (chevron ▸). Vous pouvez toujours en déplier une à la main.
            </span>
          </span>
          <button
            type="button"
            role="switch"
            aria-checked={shelvesCollapsedDefault}
            onClick={() => setShelvesCollapsedDefault(!shelvesCollapsedDefault)}
            className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
              shelvesCollapsedDefault ? 'bg-purple-600' : 'bg-gray-300'
            }`}
          >
            <span className={`inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform ${
              shelvesCollapsedDefault ? 'translate-x-5' : 'translate-x-0.5'
            }`} />
          </button>
        </label>
      </div>
    </section>
     </div>
    </CollapsibleSection>
  )
}
