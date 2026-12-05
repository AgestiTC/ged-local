/**
 * Paramètres › Sources & indexation
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { useState } from 'react'
import { Cloud, Database, FolderOpen, Loader2, Mic, RefreshCw, Save, Trash2, Upload, Wifi, ScanLine } from 'lucide-react'
import { foldersApi, statsApi } from '../../api'
import { useToast } from '../common/Toast'
import SourcesManager from '../ged/SourcesManager'
import ReglesClassementManager from './ReglesClassementManager'
import ScannersManager from '../ged/ScannersManager'
import IndexedSourcesSummary from '../ged/IndexedSourcesSummary'
import CollapsibleSection from '../common/CollapsibleSection'
import GoogleDriveAccounts from './GoogleDriveAccounts'
import WebDavAccounts from './WebDavAccounts'
import RemarkableAccounts from './RemarkableAccounts'
import { type DossierSurveille } from '../../types'
import SecretEnregistre from '../common/SecretEnregistre'
import { placeholderSecret } from '../../utils/secretsConfig'
import UploadDropZone from './UploadDropZone'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function SourcesIndexation({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { dossiers, setDossiers, config, setConfig, secretsDefinis, savingConfig, testing, setStats, badgeTest, testerService, sauvegarderConfig } = ctx
  const { secProps } = nav
  const toast = useToast()
  const [sousSource, setSousSource] = useState<string>(
    () => new URLSearchParams(window.location.search).get('sous') || 'sources')
  const sousProps = (id: string) => ({
    open: sousSource === id,
    onToggle: (n: boolean) => setSousSource(n ? id : ''),
  })

  const supprimerDossier = async (id: string) => {
    try {
      await foldersApi.remove(id)
      setDossiers(prev => prev.filter(d => d.id !== id))
      toast.success('Dossier retiré de la surveillance')
    } catch {
      toast.error('Erreur suppression dossier')
    }
  }

  const scannerDossier = async (id: string) => {
    try {
      await foldersApi.scan(id)
      toast.info('Scan lancé en arrière-plan')
    } catch {
      toast.error('Erreur lancement du scan')
    }
  }

  const toggleActif = async (d: DossierSurveille) => {
    try {
      const mis = await foldersApi.update(d.id, { actif: !d.actif })
      setDossiers(prev => prev.map(x => x.id === d.id ? mis : x))
    } catch {
      toast.error('Erreur mise à jour')
    }
  }

  // ── Handlers prompts ────────────────────────────────────────────────────────
  return (
    <CollapsibleSection {...secProps('set-sources')} id="set-sources" icon={<Database size={16} className="text-blue-600" />} title="Sources & indexation">
     <div className="flex flex-col gap-3 pt-1">

    {/* ── Import direct de documents ────────────────────────── */}
    <CollapsibleSection {...sousProps('import')} icon={<Upload size={15} className="text-blue-600" />} title="Import direct">
      <p className="text-xs text-gray-400 mb-3">
        Glissez-déposez des documents pour les indexer immédiatement, sans passer par un dossier surveillé.
      </p>
      <UploadDropZone onDone={() => statsApi.getDocumentStats().then(setStats).catch(() => {})} />
    </CollapsibleSection>

    {/* ── Sources de fichiers (local / NAS SMB) ─────────────── */}
    <CollapsibleSection {...sousProps('sources')} icon={<Database size={15} className="text-blue-600" />} title="Sources de fichiers">
      <p className="text-xs text-gray-500 mb-3">
        Déclare ton NAS (ou un autre serveur), liste ses partages, et indexe les dossiers
        choisis. Les identifiants sont chiffrés en base.
      </p>
      <SourcesManager />
    </CollapsibleSection>

    {/* ── Règles de classement par emplacement (doc des applications…) ── */}
    <CollapsibleSection {...sousProps('regles-classement')} icon={<Database size={15} className="text-blue-600" />} title="Règles de classement">
      <ReglesClassementManager />
    </CollapsibleSection>

    {/* ── Scanners & profils de scan ──────────────────────────
        Un scanner eSCL (Canon en Wi-Fi, NAPS2 qui partage le Brother…) + des profils
        « bon répertoire, bons tags ». La boîte à scans se consulte dans la page Scans. */}
    <CollapsibleSection {...sousProps('scanners')} icon={<ScanLine size={15} className="text-teal-600" />} title="Scanners & profils de scan">
      <ScannersManager />
    </CollapsibleSection>

    {/* ── Connecteurs cloud (Drive / Dropbox) ───────────────
        Un compte connecteur = une SOURCE côté backend → sa place est ici, avec les autres
        sources, et non dans une section à part. Repliable comme ses voisines : les identifiants
        d'app OAuth sont une config ponctuelle qui n'a pas à rester à l'écran. */}
    <CollapsibleSection {...sousProps('connecteurs')} icon={<Cloud size={15} className="text-sky-600" />} title="Connecteurs cloud (Drive / Dropbox)">
      <p className="text-xs text-gray-500 mb-3">
        Indexer un <strong>Google Drive</strong> ou un <strong>Dropbox</strong> comme n'importe quelle
        autre source. Prérequis à saisir <strong>une seule fois</strong> : les identifiants de ton
        application OAuth (stockés <strong>chiffrés en local</strong>). <strong>Le flux de connexion et
        l'indexation seront branchés ensuite</strong> — rien n'est envoyé pour l'instant.
      </p>
      <div className="space-y-4">
        {/* Google Drive */}
        <div className="space-y-2">
          <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-sky-600" /> Google Drive</div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Client ID</label>
            <input
              type="text"
              value={config.gdrive_client_id ?? ''}
              onChange={e => setConfig(c => ({ ...c, gdrive_client_id: e.target.value }))}
              placeholder="…apps.googleusercontent.com"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
            />
          </div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">Client secret</label>
            <input
              type="password"
              value={config.gdrive_client_secret ?? ''}
              onChange={e => setConfig(c => ({ ...c, gdrive_client_secret: e.target.value }))}
              placeholder={placeholderSecret(secretsDefinis.gdrive_client_secret, "••• vide = conserver l'existant •••")}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
            />
          </div>
          <SecretEnregistre defini={secretsDefinis.gdrive_client_secret} className="ml-[6.5rem]" />
          {/* Connexion OAuth d'un compte + liste des comptes connectés. */}
          <GoogleDriveAccounts clientConfigured={!!config.gdrive_client_id} />
        </div>
        {/* Dropbox */}
        <div className="space-y-2 border-t border-gray-100 pt-3">
          <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-blue-500" /> Dropbox</div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">App key</label>
            <input
              type="text"
              value={config.dropbox_app_key ?? ''}
              onChange={e => setConfig(c => ({ ...c, dropbox_app_key: e.target.value }))}
              placeholder="Clé publique de l'app Dropbox"
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
            />
          </div>
          <div className="flex items-center gap-2">
            <label className="text-sm w-24 shrink-0 text-gray-600">App secret</label>
            <input
              type="password"
              value={config.dropbox_app_secret ?? ''}
              onChange={e => setConfig(c => ({ ...c, dropbox_app_secret: e.target.value }))}
              placeholder={placeholderSecret(secretsDefinis.dropbox_app_secret, "••• vide = conserver l'existant •••")}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-sky-400"
            />
          </div>
          <SecretEnregistre defini={secretsDefinis.dropbox_app_secret} className="ml-[6.5rem]" />
        </div>
        {/* WebDAV — connecteur générique (Nextcloud / kDrive / Synology WebDAV…), auth simple */}
        <div className="space-y-2 border-t border-gray-100 pt-3">
          <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-indigo-500" /> WebDAV (Nextcloud, kDrive, Synology…)</div>
          <p className="text-xs text-gray-500">
            Connecteur <strong>générique</strong> par <strong>URL + identifiants</strong> (pas d'OAuth) —
            couvre Nextcloud/ownCloud, Infomaniak kDrive, Synology WebDAV, serveurs <code>mod_dav</code>…
          </p>
          <WebDavAccounts />
        </div>
        {/* reMarkable (tablette) — appairage par code à usage unique */}
        <div className="space-y-2 border-t border-gray-100 pt-3">
          <div className="text-sm font-medium text-gray-700 flex items-center gap-1.5"><Cloud size={14} className="text-slate-600" /> reMarkable (tablette)</div>
          <p className="text-xs text-gray-500">
            Indexe les <strong>PDF/EPUB et notes</strong> de ton compte <strong>reMarkable Cloud</strong>.
            Appairage par <strong>code à usage unique</strong>. <em>API cloud non officielle — à valider sur ton compte.</em>
          </p>
          <RemarkableAccounts />
        </div>
        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={sauvegarderConfig}
            disabled={savingConfig}
            className="flex items-center gap-2 px-3 py-2 bg-sky-600 text-white text-sm rounded-lg hover:bg-sky-700 disabled:opacity-50"
          >
            <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </div>
    </CollapsibleSection>

    {/* ── Transcription audio (parole → texte) ─────────────── */}
    <CollapsibleSection {...sousProps('transcription')} icon={<Mic size={15} className="text-rose-600" />} title="Transcription audio (parole → texte)">
      <p className="text-xs text-gray-500 mb-3">
        Rend les <strong>fichiers audio</strong> (dictaphone Plaud, mémos, réunions…)
        <strong> recherchables</strong> : ils sont <strong>transcrits en texte</strong> puis indexés/enrichis
        comme un document. Nécessite un <strong>serveur de transcription local</strong> exposant l'API
        compatible OpenAI <code>/v1/audio/transcriptions</code> (faster-whisper-server, LocalAI…).
        <strong> URL vide = désactivé</strong> (l'audio reste catalogué sans texte). 100 % local.
      </p>
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">URL serveur</label>
          <input type="text" value={config.transcription_url ?? ''}
            onChange={e => setConfig(c => ({ ...c, transcription_url: e.target.value }))}
            placeholder="http://localhost:8001 (vide = désactivé)"
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-rose-400" />
        </div>
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">Modèle</label>
          <input type="text" value={config.transcription_model ?? ''}
            onChange={e => setConfig(c => ({ ...c, transcription_model: e.target.value }))}
            placeholder="Systran/faster-whisper-large-v3"
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-rose-400" />
        </div>
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">Langue</label>
          <input type="text" value={config.transcription_langue ?? ''}
            onChange={e => setConfig(c => ({ ...c, transcription_langue: e.target.value }))}
            placeholder="fr (indice — améliore la précision)"
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-rose-400" />
        </div>
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">Clé API</label>
          <input type="password" value={config.transcription_api_key ?? ''}
            onChange={e => setConfig(c => ({ ...c, transcription_api_key: e.target.value }))}
            placeholder={placeholderSecret(secretsDefinis.transcription_api_key, "••• facultatif (souvent inutile en local) •••")}
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-rose-400" />
        </div>
        <SecretEnregistre defini={secretsDefinis.transcription_api_key} className="ml-[6.5rem]" />
        <div className="flex items-center justify-end gap-2 pt-1">
          {badgeTest('transcription')}
          <button type="button" onClick={() => testerService('transcription')} disabled={testing === 'transcription'}
            className="flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50">
            {testing === 'transcription' ? <Loader2 size={14} className="animate-spin" /> : <Wifi size={14} />} Tester
          </button>
          <button type="button" onClick={sauvegarderConfig} disabled={savingConfig}
            className="flex items-center gap-2 px-3 py-2 bg-rose-600 text-white text-sm rounded-lg hover:bg-rose-700 disabled:opacity-50">
            <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </div>
    </CollapsibleSection>

    {/* ── Dossiers indexés (par source) ────────────────────── */}
    <CollapsibleSection {...sousProps('indexes')} icon={<FolderOpen size={15} className="text-amber-600" />} title="Dossiers indexés">
      <p className="text-xs text-gray-500 mb-3">
        Ce qui est <strong>réellement dans la GED</strong>, par source. Bouton <strong>« Gérer »</strong>
        pour ouvrir l'arbre et <strong>retirer des dossiers de l'index</strong> (les fichiers du NAS
        ne sont pas supprimés). Pour indexer, passe par <strong>« Sources de fichiers »</strong> ci-dessus.
      </p>

      <IndexedSourcesSummary />

      {/* Surveillance automatique — affichée seulement si des dossiers sont surveillés */}
      {dossiers.length > 0 && (
        <div className="mt-5">
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
            Surveillance automatique (scan périodique)
          </h3>
          <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
            {dossiers.map((d, i) => (
              <div
                key={d.id}
                className={`flex items-center gap-3 px-4 py-3 ${i > 0 ? 'border-t border-gray-100' : ''}`}
              >
                <button
                  onClick={() => toggleActif(d)}
                  className={`w-2.5 h-2.5 rounded-full shrink-0 transition-colors ${d.actif ? 'bg-green-400' : 'bg-gray-300'}`}
                  title={d.actif ? 'Actif — cliquer pour désactiver' : 'Inactif — cliquer pour activer'}
                />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">{d.nom_affichage || d.chemin}</p>
                  {d.nom_affichage && (
                    <p className="text-xs text-gray-400 truncate font-mono">{d.chemin}</p>
                  )}
                  {d.dernier_scan && (
                    <p className="text-xs text-gray-400">
                      Dernier scan : {new Date(d.dernier_scan).toLocaleString('fr-FR')}
                    </p>
                  )}
                  {/* Un dossier démonté ne se voyait que dans le journal serveur : « rien de
                      neuf » et « pas regardé depuis des semaines » se ressemblaient. */}
                  {d.dernier_scan_erreur && (
                    <p className="text-xs text-red-600">⚠ {d.dernier_scan_erreur}</p>
                  )}
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    onClick={() => scannerDossier(d.id)}
                    title="Forcer un scan immédiat"
                    className="p-1.5 text-gray-400 hover:text-blue-500 hover:bg-blue-50 rounded-md transition-colors"
                  >
                    <RefreshCw size={14} />
                  </button>
                  <button
                    onClick={() => supprimerDossier(d.id)}
                    title="Retirer de la surveillance"
                    className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-md transition-colors"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
          <p className="text-xs text-gray-400 mt-2">
            ↻ force un scan · ● active/désactive la surveillance.
          </p>
        </div>
      )}
    </CollapsibleSection>

     </div>
    </CollapsibleSection>
  )
}
