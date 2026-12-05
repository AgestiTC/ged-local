/**
 * Paramètres › HuggingFace 🤗
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Bot, Globe, Save } from 'lucide-react'
import { systemApi } from '../../api'
import { useToast } from '../common/Toast'
import CollapsibleSection from '../common/CollapsibleSection'
import SecretEnregistre from '../common/SecretEnregistre'
import { placeholderSecret } from '../../utils/secretsConfig'
import { extractApiError } from './parametresUtils'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function HuggingFaceSection({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { config, setConfig, secretsDefinis, savingConfig, testing, setTesting, setNetConfirm, hfError, setHfError, marquerTest, badgeTest, sauvegarderConfig } = ctx
  const { secProps } = nav
  const toast = useToast()
  const testerHF = async () => {
    setTesting('huggingface')
    setHfError(null)
    try {
      const r = await systemApi.testService('huggingface', config)
      marquerTest('huggingface', r.ok)
      if (r.ok) {
        toast.success(`HuggingFace OK — connecté en tant que « ${r.user ?? '?'} »`)
      } else {
        setHfError(r.erreur ?? 'échec')
        toast.error(`HuggingFace : ${r.erreur ?? 'échec'}`)
      }
    } catch (e) {
      marquerTest('huggingface', false)
      const msg = extractApiError(e)
      setHfError(msg)
      toast.error(`Test HuggingFace échoué : ${msg}`)
    } finally {
      setTesting(null)
    }
  }
  return (
    <CollapsibleSection {...secProps('set-hf')} id="set-hf" icon={<Bot size={16} className="text-yellow-500" />} title="HuggingFace 🤗">
     <div className="pt-1">
    {/* ── Identifiants HuggingFace (chiffrés, stockage local) ── */}
    <section>
      <p className="text-xs text-gray-400 mb-3">
        Identifiants HuggingFace (stockés <strong>chiffrés en local</strong>) pour de futurs usages :
        récupération de modèles gated/privés, recherche HF. <strong>Aucune requête réseau ici</strong> —
        toute connexion HF passera par « Demandes Mise à jour internet » avec confirmation.
      </p>
      <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-3">
        {/* Token API (recommandé) */}
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">Token API</label>
          <input
            type="password"
            value={config.huggingface_token ?? ''}
            onChange={e => setConfig(c => ({ ...c, huggingface_token: e.target.value }))}
            placeholder={placeholderSecret(secretsDefinis.huggingface_token, "hf_… (recommandé) — vide = conserver l'existant")}
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-yellow-400"
          />
        </div>
        <SecretEnregistre defini={secretsDefinis.huggingface_token} className="ml-[6.5rem]" />
        {/* Identifiant (optionnel, legacy) */}
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">Identifiant</label>
          <input
            type="text"
            value={config.huggingface_user ?? ''}
            onChange={e => setConfig(c => ({ ...c, huggingface_user: e.target.value }))}
            placeholder="Nom d'utilisateur HF (optionnel)"
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-yellow-400"
          />
        </div>
        {/* Mot de passe (optionnel, legacy) */}
        <div className="flex items-center gap-2">
          <label className="text-sm w-24 shrink-0 text-gray-600">Mot de passe</label>
          <input
            type="password"
            value={config.huggingface_password ?? ''}
            onChange={e => setConfig(c => ({ ...c, huggingface_password: e.target.value }))}
            placeholder={placeholderSecret(secretsDefinis.huggingface_password, "••• optionnel — vide = conserver l'existant •••")}
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-yellow-400"
          />
        </div>
        <SecretEnregistre defini={secretsDefinis.huggingface_password} className="ml-[6.5rem]" />
        <div className="flex justify-between items-center pt-1">
          <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={testing === 'huggingface'}
            onClick={() => setNetConfirm({
              titre: 'Tester la connexion HuggingFace',
              message: 'Contacte huggingface.co (endpoint whoami) pour vérifier le token. Seul le TOKEN est envoyé — aucun document, aucune donnée personnelle.',
              action: testerHF,
            })}
            title="Vérifie le token (appel réseau HuggingFace, sur confirmation)"
            className="flex items-center gap-1.5 text-sm px-3 py-2 rounded-lg border border-yellow-300 text-yellow-700 hover:bg-yellow-50 disabled:opacity-50"
          >
            <Globe size={14} /> {testing === 'huggingface' ? 'Test…' : 'Tester 🌐'}
          </button>
          {badgeTest('huggingface')}
          {hfError && (
            <span className="text-xs text-red-600 break-all" title="Erreur du dernier test HuggingFace">
              — {hfError}
            </span>
          )}
          </div>
          <button
            type="button"
            onClick={sauvegarderConfig}
            disabled={savingConfig}
            className="flex items-center gap-2 px-3 py-2 bg-yellow-500 text-white text-sm rounded-lg hover:bg-yellow-600 disabled:opacity-50"
          >
            <Save size={15} /> {savingConfig ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </div>
    </section>
     </div>
    </CollapsibleSection>
  )
}
