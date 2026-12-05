/**
 * Paramètres › Maison — diffusion
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Loader2, Cast, Save, ShieldAlert, Wifi } from 'lucide-react'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import SecretEnregistre from '../common/SecretEnregistre'
import { placeholderSecret } from '../../utils/secretsConfig'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function MaisonDiffusion({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { config, setConfig, secretsDefinis, savingConfig, testing, badgeTest, testerService, sauvegarderConfig } = ctx
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-maison')} id="set-maison" icon={<Cast size={16} className="text-sky-600" />} title="Maison — diffusion">
     <div className="pt-1">

    {/* ── Home Assistant ─────────────────────────────────
        Matothèque catalogue, elle ne rejoue pas : il n'y a pas de lecteur intégré. Mais
        depuis la fiche d'un podcast, on peut envoyer un épisode sur une enceinte. */}
    <section className="space-y-3">
      <h2 className="text-base font-semibold text-gray-800 mb-1">Home Assistant</h2>
      <p className="text-xs text-gray-400">
        Permet d'envoyer un épisode de podcast sur une enceinte de la maison, depuis la fiche
        de la ressource. Home Assistant est sur le réseau local, comme Ollama — rien ne sort
        d'ici. L'enceinte, elle, ira chercher l'audio chez l'éditeur du podcast.
      </p>

      <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
        <label className="block">
          <span className="text-sm font-medium text-gray-700">URL de Home Assistant</span>
          <input value={config.ha_url ?? ''} placeholder="http://homeassistant.local:8123"
            onChange={e => setConfig(c => ({ ...c, ha_url: e.target.value }))}
            className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
        </label>

        <label className="block">
          <span className="text-sm font-medium text-gray-700">Jeton de longue durée</span>
          <input type="password" value={config.ha_token ?? ''}
            placeholder={placeholderSecret(secretsDefinis.ha_token, 'Profil › Sécurité › Créer un jeton')}
            onChange={e => setConfig(c => ({ ...c, ha_token: e.target.value }))}
            className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
          {/* Un secret ne revient jamais du backend : sans cette ligne, le champ vide se lit
              « rien n'est enregistré » et on ressaisit un jeton qui était déjà en base. */}
          <SecretEnregistre defini={secretsDefinis.ha_token} className="mt-1" />
        </label>

        {/* Dire la portée réelle plutôt que la laisser deviner : c'est une limite de HA,
            pas un choix de notre part, et l'utilisateur doit la connaître avant de coller. */}
        <p className="flex items-start gap-2 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-2">
          <ShieldAlert size={13} className="mt-0.5 shrink-0" />
          <span>
            Un jeton de longue durée Home Assistant donne accès à <strong>toute son API</strong>,
            pas seulement aux enceintes — c'est une limite de Home Assistant, pas de Matothèque.
            Il est stocké <strong>chiffré</strong> en base, jamais en clair. Si cette portée te
            gêne, crée un utilisateur HA dédié aux droits réduits.
          </span>
        </p>

        <div className="flex items-center gap-2 flex-wrap">
          <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
            className="flex items-center gap-1.5 px-3 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors">
            {savingConfig ? <LoadingSpinner size={14} /> : <Save size={14} />} Enregistrer
          </button>
          {/* Le test part du BACKEND, pas du navigateur : c'est le serveur qui appellera Home
              Assistant au moment de diffuser. « Ça marche depuis mon poste » ne prouve rien. */}
          <button type="button" onClick={() => testerService('ha')} disabled={testing === 'ha'}
            title="Teste depuis le serveur, avec les valeurs saisies ci-dessus"
            className="flex items-center gap-1.5 px-3 py-2 text-sm border border-gray-200 text-gray-600 rounded-lg hover:bg-gray-50 disabled:opacity-40">
            {testing === 'ha' ? <Loader2 size={14} className="animate-spin" /> : <Wifi size={14} />} Tester
          </button>
          {badgeTest('ha')}
        </div>
      </div>
    </section>

    {/* ── Plex ───────────────────────────────────────────
        Le Rangement lui demande le titre des épisodes (lecture seule, réseau local). */}
    <section className="space-y-3">
      <h2 className="text-base font-semibold text-gray-800 mb-1">Plex</h2>
      <p className="text-xs text-gray-400">
        Le Rangement demande à Plex le titre de chaque épisode pour proposer des noms
        « Série - S01E01 - Titre ». Plex est sur le réseau local : rien ne sort d'ici, et
        Matothèque ne fait que lire.
      </p>
      <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
        <label className="block">
          <span className="text-sm font-medium text-gray-700">URL de Plex</span>
          <input value={config.plex_url ?? ''} placeholder="http://192.168.x.x:32400"
            onChange={e => setConfig(c => ({ ...c, plex_url: e.target.value }))}
            className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
        </label>
        <label className="block">
          <span className="text-sm font-medium text-gray-700">Jeton Plex (X-Plex-Token)</span>
          <input type="password" value={config.plex_token ?? ''}
            placeholder={placeholderSecret(secretsDefinis.plex_token, 'Plex Web › un média › Obtenir des infos › Afficher le XML : X-Plex-Token dans l\'adresse')}
            onChange={e => setConfig(c => ({ ...c, plex_token: e.target.value }))}
            className="mt-1 w-full max-w-md px-3 py-2 text-sm border border-gray-300 rounded-lg bg-white" />
          <SecretEnregistre defini={secretsDefinis.plex_token} className="mt-1" />
        </label>
        <div className="flex items-center gap-2 flex-wrap">
          <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
            className="flex items-center gap-1.5 px-3 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors">
            {savingConfig ? <LoadingSpinner size={14} /> : <Save size={14} />} Enregistrer
          </button>
          <button type="button" onClick={() => testerService('plex')} disabled={testing === 'plex'}
            title="Teste depuis le serveur, avec les valeurs saisies ci-dessus"
            className="flex items-center gap-1.5 px-3 py-2 text-sm border border-gray-200 text-gray-600 rounded-lg hover:bg-gray-50 disabled:opacity-40">
            {testing === 'plex' ? <Loader2 size={14} className="animate-spin" /> : <Wifi size={14} />} Tester
          </button>
          {badgeTest('plex')}
        </div>
      </div>
    </section>

     </div>
    </CollapsibleSection>
  )
}
