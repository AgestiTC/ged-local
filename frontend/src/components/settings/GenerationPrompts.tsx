/**
 * Paramètres › Génération — prompts & templates
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { useState } from 'react'
import { Download, Edit2, FileText, MessageSquare, Eye, Plus, Save, Trash2, Upload, X, History } from 'lucide-react'
import HistoriquePromptPreset from './HistoriquePromptPreset'
import { clsx } from 'clsx'
import { promptsApi, templatesApi } from '../../api'
import { useToast } from '../common/Toast'
import { OptionsModeles } from '../common/OptionsModeles'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import TemplateApercuPanel from '../reports/TemplateApercuPanel'
import RelirePromptButton from '../reports/RelirePromptButton'
import { type PromptPreset } from '../../types'
import { extractApiError, CATEGORIES_PROMPT, PROMPT_VIDE, type PromptFormData } from './parametresUtils'
import type { ParametresCtx, ParametresNav } from './useParametres'
import { formatOctets } from '../../utils/format'

export default function GenerationPrompts({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { models, externes, prompts, setPrompts, templates, setTemplates } = ctx
  const { secProps } = nav
  const toast = useToast()
  const [historiquePrompt, setHistoriquePrompt] = useState<string | null>(null)   // preset dont l'historique est ouvert
  const [promptForm, setPromptForm] = useState<PromptFormData>(PROMPT_VIDE)
  const [editingPromptId, setEditingPromptId] = useState<string | null>(null)
  const [showPromptForm, setShowPromptForm] = useState(false)
  const [savingPrompt, setSavingPrompt] = useState(false)

  // Templates
  const [apercuTemplate, setApercuTemplate] = useState<string | null>(null)
  const [uploadingTemplate, setUploadingTemplate] = useState(false)

  // Maintenance

  const ouvrirNouveauPrompt = () => {
    setEditingPromptId(null)
    setPromptForm(PROMPT_VIDE)
    setShowPromptForm(true)
  }

  const ouvrirEditionPrompt = (p: PromptPreset) => {
    setEditingPromptId(p.id)
    setPromptForm({
      nom: p.nom,
      description: p.description ?? '',
      prompt_text: p.prompt_text,
      categorie: p.categorie ?? '',
      modele_prefere: p.modele_prefere ?? '',
    })
    setShowPromptForm(true)
  }

  const sauvegarderPrompt = async () => {
    if (!promptForm.nom.trim() || !promptForm.prompt_text.trim()) {
      toast.error('Le nom et le texte du prompt sont requis')
      return
    }
    setSavingPrompt(true)
    const payload = {
      nom: promptForm.nom.trim(),
      description: promptForm.description.trim() || undefined,
      prompt_text: promptForm.prompt_text,
      categorie: (promptForm.categorie || undefined) as PromptPreset['categorie'],
      modele_prefere: promptForm.modele_prefere.trim() || undefined,
    }
    try {
      if (editingPromptId) {
        const mis = await promptsApi.update(editingPromptId, payload)
        setPrompts(prev => prev.map(p => p.id === editingPromptId ? mis : p))
        toast.success('Prompt mis à jour')
      } else {
        const cree = await promptsApi.create(payload)
        setPrompts(prev => [...prev, cree])
        toast.success('Prompt créé')
      }
      setShowPromptForm(false)
      setPromptForm(PROMPT_VIDE)
      setEditingPromptId(null)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSavingPrompt(false)
    }
  }

  const supprimerPrompt = async (id: string) => {
    try {
      await promptsApi.delete(id)
      setPrompts(prev => prev.filter(p => p.id !== id))
      if (editingPromptId === id) { setShowPromptForm(false); setEditingPromptId(null) }
      toast.success('Prompt supprimé')
    } catch {
      toast.error('Erreur suppression prompt')
    }
  }

  // ── Handlers templates ──────────────────────────────────────────────────────

  const uploaderTemplate = async (file: File) => {
    setUploadingTemplate(true)
    try {
      const tpl = await templatesApi.upload(file)
      setTemplates(prev => [...prev, tpl])
      toast.success(`Template "${tpl.nom}" ajouté`)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setUploadingTemplate(false)
    }
  }

  // Dry-run : simule la purge et affiche le récap SANS rien supprimer.

  const supprimerTemplate = async (id: string) => {
    try {
      await templatesApi.delete(id)
      setTemplates(prev => prev.filter(t => t.id !== id))
      toast.success('Template supprimé')
    } catch {
      toast.error('Erreur suppression template')
    }
  }
  return (
    <CollapsibleSection {...secProps('set-generation')} id="set-generation" icon={<MessageSquare size={16} className="text-amber-600" />} title="Génération — prompts & templates">
     <div className="flex flex-col gap-6 pt-1">

    {/* ── Prompts pré-enregistrés ───────────────────────── */}
    <section>
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-base font-semibold text-gray-800">Prompts pré-enregistrés</h2>
        <button
          onClick={ouvrirNouveauPrompt}
          className="flex items-center gap-1.5 text-xs px-3 py-1.5 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
        >
          <Plus size={13} />
          Nouveau prompt
        </button>
      </div>

      {/* Formulaire création/édition */}
      {showPromptForm && (
        <div className="bg-white border border-blue-200 rounded-lg p-4 mb-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-gray-700">
              {editingPromptId ? 'Modifier le prompt' : 'Nouveau prompt'}
            </h3>
            <button onClick={() => setShowPromptForm(false)} className="text-gray-400 hover:text-gray-600">
              <X size={14} />
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-gray-500 mb-1">Nom *</label>
              <input
                type="text"
                value={promptForm.nom}
                onChange={e => setPromptForm(f => ({ ...f, nom: e.target.value }))}
                placeholder="Ex: Synthèse de contrat"
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500 mb-1">Catégorie</label>
              <select
                value={promptForm.categorie}
                onChange={e => setPromptForm(f => ({ ...f, categorie: e.target.value }))}
                className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400 bg-white"
              >
                <option value="">— Aucune —</option>
                {Object.entries(CATEGORIES_PROMPT).map(([v, l]) => (
                  <option key={v} value={v}>{l}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Description</label>
            <input
              type="text"
              value={promptForm.description}
              onChange={e => setPromptForm(f => ({ ...f, description: e.target.value }))}
              placeholder="Description courte (optionnel)"
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Texte du prompt *</label>
            <textarea
              value={promptForm.prompt_text}
              onChange={e => setPromptForm(f => ({ ...f, prompt_text: e.target.value }))}
              rows={5}
              placeholder="Écrivez le prompt ici…"
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-400 resize-y font-mono"
            />
            {promptForm.prompt_text.trim() && (
              <div className="mt-2">
                <RelirePromptButton
                  texte={promptForm.prompt_text}
                  // La catégorie dit l'usage : « Tableau comparatif » impose un prompt de contenu, pas de mise en forme.
                  mode={['comparatif', 'classement', 'reference'].includes(promptForm.categorie) ? promptForm.categorie : 'rapport_libre'}
                  model={promptForm.modele_prefere || undefined}
                  onRemplacer={t => setPromptForm(f => ({ ...f, prompt_text: t }))}
                />
              </div>
            )}
          </div>
          <div>
            <label className="block text-xs text-gray-500 mb-1">Modèle préféré</label>
            {/* Liste des modèles INSTALLÉS (un nom tapé à la main pouvait viser un modèle absent).
                Un modèle enregistré mais désinstallé reste affiché, signalé, pour ne pas l'effacer en silence. */}
            <select
              value={promptForm.modele_prefere}
              onChange={e => setPromptForm(f => ({ ...f, modele_prefere: e.target.value }))}
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-1 focus:ring-blue-400"
            >
              <option value="">Aucun — le modèle choisi dans Créer (« Auto » par défaut)</option>
              {promptForm.modele_prefere && !models.some(m => m.name === promptForm.modele_prefere)
                && !externes.some(m => m.name === promptForm.modele_prefere) && (
                <option value={promptForm.modele_prefere}>{promptForm.modele_prefere} (non installé)</option>
              )}
              <OptionsModeles modeles={models} externes={externes}
                libelle={m => `${m.name}${m.size ? ` — ${formatOctets(m.size, { base: 1000 })}` : ''}`} />
            </select>
            <p className="text-[11px] text-gray-400 mt-1">
              Appliqué automatiquement quand ce prompt est choisi dans « Prompts pré-enregistrés ».
            </p>
          </div>
          <div className="flex gap-2 pt-1">
            <button
              onClick={sauvegarderPrompt}
              disabled={savingPrompt}
              className="flex items-center gap-1.5 text-xs px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-40 transition-colors font-medium"
            >
              <Save size={13} />
              {savingPrompt ? 'Sauvegarde…' : 'Sauvegarder'}
            </button>
            <button
              onClick={() => setShowPromptForm(false)}
              className="text-xs px-3 py-2 text-gray-500 hover:bg-gray-100 rounded-lg"
            >
              Annuler
            </button>
          </div>
        </div>
      )}

      {/* Liste des prompts */}
      {prompts.length === 0 ? (
        <div className="bg-white border border-dashed border-gray-200 rounded-lg p-6 text-center">
          <MessageSquare size={20} className="text-gray-300 mx-auto mb-2" />
          <p className="text-sm text-gray-400">Aucun prompt enregistré</p>
          <p className="text-xs text-gray-300 mt-1">Créez des prompts réutilisables pour vos rapports</p>
        </div>
      ) : (
        <div className="space-y-2">
          {prompts.map(p => (
            <div
              key={p.id}
              className="bg-white border border-gray-200 rounded-lg px-4 py-3 flex items-start gap-3"
            >
              <MessageSquare size={15} className="text-gray-400 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-medium text-gray-800">{p.nom}</span>
                  {p.categorie && (
                    <span className="text-xs px-1.5 py-0.5 bg-blue-50 text-blue-600 rounded-full">
                      {CATEGORIES_PROMPT[p.categorie] ?? p.categorie}
                    </span>
                  )}
                  {p.modele_prefere && (
                    <span className="text-xs text-gray-400 font-mono">{p.modele_prefere}</span>
                  )}
                </div>
                {p.description && (
                  <p className="text-xs text-gray-400 mt-0.5">{p.description}</p>
                )}
                <p className="text-xs text-gray-500 mt-1 font-mono truncate">{p.prompt_text}</p>
                {historiquePrompt === p.id && (
                  <HistoriquePromptPreset presetId={p.id}
                    onRestaure={r => setPrompts(prev => prev.map(x => (x.id === r.id ? { ...x, ...r } : x)))} />
                )}
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button
                  onClick={() => setHistoriquePrompt(h => (h === p.id ? null : p.id))}
                  className={clsx('p-1.5 rounded-lg transition-colors',
                    historiquePrompt === p.id ? 'text-violet-600 bg-violet-50' : 'text-gray-400 hover:text-violet-600 hover:bg-violet-50')}
                  title="Historique"
                  aria-label={`Historique du prompt ${p.nom}`}
                >
                  <History size={13} />
                </button>
                <button
                  onClick={() => ouvrirEditionPrompt(p)}
                  className="p-1.5 text-gray-400 hover:text-blue-500 hover:bg-blue-50 rounded-lg transition-colors"
                  title="Modifier"
                >
                  <Edit2 size={13} />
                </button>
                <button
                  onClick={() => supprimerPrompt(p.id)}
                  className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors"
                  title="Supprimer"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>

    {/* ── Templates ─────────────────────────────────────── */}
    <section>
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-base font-semibold text-gray-800">Templates</h2>
        <label className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
          uploadingTemplate
            ? 'bg-gray-100 text-gray-400'
            : 'bg-blue-600 text-white hover:bg-blue-700'
        }`}>
          {uploadingTemplate ? <LoadingSpinner size={13} /> : <Upload size={13} />}
          {uploadingTemplate ? 'Upload…' : 'Ajouter un template'}
          <input
            type="file"
            className="hidden"
            accept=".docx,.pdf"
            disabled={uploadingTemplate}
            onChange={e => { if (e.target.files?.[0]) uploaderTemplate(e.target.files[0]); e.target.value = '' }}
          />
        </label>
      </div>
      <p className="text-xs text-gray-400 mb-3">
        Templates DOCX ou PDF avec champs <code className="bg-gray-100 px-1 rounded">{'{{ champ }}'}</code> — remplis automatiquement par l'IA.
      </p>

      {templates.length === 0 ? (
        <div className="bg-white border border-dashed border-gray-200 rounded-lg p-6 text-center">
          <FileText size={20} className="text-gray-300 mx-auto mb-2" />
          <p className="text-sm text-gray-400">Aucun template enregistré</p>
          <p className="text-xs text-gray-300 mt-1">Uploadez un fichier DOCX ou PDF pour commencer</p>
        </div>
      ) : (
        <div className="space-y-2">
          {templates.map(t => (
            <div
              key={t.id}
              className="bg-white border border-gray-200 rounded-lg px-4 py-3 flex items-start gap-3"
            >
              <FileText size={15} className="text-gray-400 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-gray-800">{t.nom}</span>
                  <span className="text-xs px-1.5 py-0.5 bg-gray-100 text-gray-500 rounded-full uppercase">
                    {t.type}
                  </span>
                  {t.champs && t.champs.length > 0 && (
                    <span className="text-xs text-gray-400">{t.champs.length} champ{t.champs.length > 1 ? 's' : ''}</span>
                  )}
                </div>
                {t.description && (
                  <p className="text-xs text-gray-400 mt-0.5">{t.description}</p>
                )}
                {t.champs && t.champs.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-1.5">
                    {t.champs.map(c => (
                      <code key={c.nom} className="text-xs px-1.5 py-0.5 bg-blue-50 text-blue-600 rounded">
                        {`{{${c.nom}}}`}
                      </code>
                    ))}
                  </div>
                )}
                {apercuTemplate === t.id && (
                  <div className="mt-2"><TemplateApercuPanel templateId={t.id} /></div>
                )}
              </div>
              {t.type === 'xlsx' && (
                <button
                  onClick={() => setApercuTemplate(apercuTemplate === t.id ? null : t.id)}
                  className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors shrink-0"
                  title="Aperçu : ce que Matothèque reconnaît dans ce classeur"
                >
                  <Eye size={13} />
                </button>
              )}
              <a
                href={templatesApi.fichierUrl(t.id)}
                download
                className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors shrink-0"
                title="Télécharger le modèle (à ouvrir dans Excel / Word)"
              >
                <Download size={13} />
              </a>
              <button
                onClick={() => supprimerTemplate(t.id)}
                className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors shrink-0"
                title="Supprimer"
              >
                <Trash2 size={13} />
              </button>
            </div>
          ))}
        </div>
      )}
    </section>

     </div>
    </CollapsibleSection>
  )
}
