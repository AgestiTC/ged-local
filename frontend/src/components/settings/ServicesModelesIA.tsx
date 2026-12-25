/**
 * Paramètres › Services & modèles IA
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { useRef, useState } from 'react'
import { AlertTriangle, CheckCircle, HardDrive, Info, Loader2, RefreshCw, Save, Table2, XCircle } from 'lucide-react'
import { systemApi } from '../../api'
import { useToast } from '../common/Toast'
import { OptionsModeles } from '../common/OptionsModeles'
import { ReglageIaGeco } from '../ia/ReglageIaGeco'
import { grouperModeles, referencesModele, type ModeleListe } from '../../utils/modeles'
import { BoutonModeleLibre, BoutonSupprimerModele } from './ActionsModele'
import LoadingSpinner from '../common/LoadingSpinner'
import CollapsibleSection from '../common/CollapsibleSection'
import { extractApiError, recommanderModeles } from './parametresUtils'
import type { ParametresCtx, ParametresNav } from './useParametres'
import { formatOctets } from '../../utils/format'
import { USAGES_NOMMES, aliasIntention, estIntention, intentionDe } from '../../utils/intentions'

export default function ServicesModelesIA({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { statuts, ollamaInconnu, config, setConfig, savingConfig, testing, setTesting, models, externes, externesEtat, loadingModels, verifMaj, evalueeLe, setEvalueeLe, recos, setRecos, intentions, vramTableau, pulls, chargerModeles, marquerTest, badgeTest, testerService, urlGecoEnregistree, rechargeGeco, sauvegarderConfig } = ctx
  const { secProps } = nav
  const toast = useToast()
  const [reevaluation, setReevaluation] = useState(false)
  const [resumeParIA, setResumeParIA] = useState(false)
  // Même saisie que « Analyse IA de l'installation » : on ne la redemande pas deux fois.

  /** Recalcule le tableau comparatif depuis l'installation réelle, puis recharge la liste. */
  const reevaluerTableau = async () => {
    setReevaluation(true)
    try {
      const r = await systemApi.reevaluerModeles(vramTableau, resumeParIA)
      setRecos(r.recommandations)
      setEvalueeLe(r.evaluee_le)
      // Recharge la liste : descriptifs, badges et sélecteurs « Modèle par usage » repartent
      // tous de la même évaluation — sinon le tableau disait une chose et les 💡 une autre.
      await chargerModeles()
      toast.success(`Tableau et recommandations mis à jour (${Object.keys(r.evaluations).length} modèles).`)
    } catch {
      toast.error('Mise à jour impossible (Ollama injoignable ?).')
    } finally {
      setReevaluation(false)
    }
  }
  const envoiGeco = useRef<string | null>(null)

  const enregistrerUrlGeco = async (saisie: string): Promise<boolean> => {
    const valeur = saisie.trim()
    // Quitter le champ en cliquant « Tester » lance deux appels à la suite : un seul envoi.
    if (valeur === urlGecoEnregistree.current || valeur === envoiGeco.current) return true
    envoiGeco.current = valeur
    try {
      await systemApi.updateConfig({ modeles_externes_url: valeur })
      urlGecoEnregistree.current = valeur
      setConfig(c => ({ ...c, modeles_externes_url: valeur }))
      toast.success(valeur ? 'Adresse des modèles GECO enregistrée' : 'Liste des modèles GECO désactivée')
      // Le backend tourne en plusieurs process, et chacun relit les réglages au plus toutes les
      // 2 s : recharger la liste tout de suite pourrait tomber sur l'ancienne adresse.
      window.clearTimeout(rechargeGeco.current)
      rechargeGeco.current = window.setTimeout(() => chargerModeles(), 2500)
      return true
    } catch (e) {
      toast.error(`Adresse des modèles GECO non enregistrée : ${extractApiError(e)}`)
      return false
    } finally {
      envoiGeco.current = null
    }
  }

  const testerListeGeco = async () => {
    const valeur = (config.modeles_externes_url ?? '').trim()
    setTesting('modeles_externes')
    try {
      const r = await systemApi.testService('modeles_externes', { modeles_externes_url: valeur })
      marquerTest('modeles_externes', r.ok, r.erreur ?? undefined)
      if (!r.ok) {
        toast.error(`Modèles GECO : ${r.erreur || 'liste injoignable'}`)
        return
      }
      const nb = r.nb ?? 0
      toast.success(`Modèles GECO : liste lue — ${nb} modèle${nb > 1 ? 's' : ''}, dont ${r.nb_texte ?? 0} de texte`)
      await enregistrerUrlGeco(valeur)   // une adresse qui répond est enregistrée sans autre geste
    } catch (e) {
      marquerTest('modeles_externes', false)
      toast.error(`Test des modèles GECO échoué : ${extractApiError(e)}`)
    } finally {
      setTesting(null)
    }
  }
  return (
    <CollapsibleSection {...secProps('set-services')} id="set-services" icon={<HardDrive size={16} className="text-gray-600" />} title="Services & modèles IA">
     <div className="pt-1">

    {/* ── Services & modèles IA (configurable) ───────────── */}
    <section>
      <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-4">

        {/* URLs des services — éditables + test connexion */}
        {([
          { key: 'tika_url' as const, svc: 'tika' as const, label: 'Tika', ok: statuts.tika, sonde: true },
          // `sous` : le nom AIGUILLEUR sous le libellé — la passerelle n'apparaissait nulle part
          // alors que deux réglages la désignent (demande du 27/10/2026).
          { key: 'ollama_url' as const, svc: 'ollama' as const, label: 'IA — inférence', sous: 'AIGUILLEUR', ok: statuts.ollama, sonde: !ollamaInconnu },
          // Adresse d'Ollama EN DIRECT, utilisée par le seul téléchargement de modèles : la
          // passerelle AIGUILLEUR ne relaie pas `/api/pull`. Vide = adresse d'environnement.
          // `sonde: false` : pas de vérification automatique — un point gris jusqu'au test.
          { key: 'ollama_direct_url' as const, svc: 'ollama_direct' as const, label: 'MAJ modèles', ok: statuts.ollama_direct, sonde: false },
          // Passerelle lue par le SEUL voyant d'Ollama (`/status`, ~10 ms). Vide = le voyant
          // sonde Ollama lui-même. Indépendante d'« Ollama » ci-dessus : rebasculer l'inférence
          // en direct ne dégrade pas le voyant.
          { key: 'aiguilleur_url' as const, svc: 'aiguilleur' as const, label: 'Voyant', sous: 'AIGUILLEUR', ok: statuts.aiguilleur, sonde: false },
        ] as { key: 'tika_url' | 'ollama_url' | 'ollama_direct_url' | 'aiguilleur_url'; svc: 'tika' | 'ollama' | 'ollama_direct' | 'aiguilleur'; label: string; sous?: string; ok: boolean | null; sonde: boolean }[]).map(({ key, svc, label, sous, ok, sonde }) => (
          <div key={key} className="flex items-center gap-2 flex-wrap">
            {ok === null
              ? (sonde
                  ? <LoadingSpinner size={16} />
                  : <span className="w-4 h-4 rounded-full bg-gray-300 shrink-0" title="Non vérifié — cliquer sur Tester" />)
              : ok ? <CheckCircle size={16} className="text-green-500 shrink-0" />
              : <XCircle size={16} className="text-red-500 shrink-0" />}
            <label className="text-sm w-24 shrink-0 text-gray-600 leading-tight">
              {label}
              {sous && <span className="block text-[10px] font-semibold tracking-wide text-gray-400">{sous}</span>}
            </label>
            <input
              type="text"
              value={config[key] ?? ''}
              onChange={e => setConfig(c => ({ ...c, [key]: e.target.value }))}
              placeholder={`URL ${sous ? `${label} ${sous}` : label}`}
              className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-blue-400"
            />
            <button
              type="button"
              onClick={() => testerService(svc)}
              disabled={testing === svc}
              className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
            >
              {testing === svc ? 'Test…' : 'Tester'}
            </button>
            {badgeTest(svc)}
          </div>
        ))}

        <p className="text-xs text-gray-500 -mt-1">
          <strong>MAJ modèles</strong> : adresse d'Ollama <strong>en direct</strong>, utilisée
          uniquement pour télécharger ou mettre à jour un modèle. La passerelle ne relaie pas
          cette opération — elle appartient à un updater dédié. Laisser vide pour reprendre
          l'adresse d'origine d'Ollama.
          {' '}<strong>IA — inférence</strong> : où partent les appels IA — normalement la
          passerelle AIGUILLEUR (port <code className="mx-1">21450</code>) ;
          en secours, Ollama en direct sur le PC de l'IA (port <code className="mx-1">11434</code>).
          {/* Pas d'adresse IP écrite ici : la passerelle a changé de machine le 20/11/2026 (.105 → .67)
              et l'aide a continué d'afficher l'ancienne. L'adresse en vigueur est dans le champ. */}
          {' '}<strong>Voyant</strong> : adresse de la passerelle AIGUILLEUR. Renseignée, le voyant
          « Ollama » lit l'état qu'elle mesure — instantané, même quand le PC de l'IA est éteint.
          Vide : le voyant interroge Ollama lui-même.
        </p>

        {/* Liste des modèles GECO (lecture seule) : vide = désactivée, aucun appel sortant. */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="w-4 h-4 shrink-0" aria-hidden="true" />
          <label htmlFor="modeles-externes-url" className="text-sm w-24 shrink-0 text-gray-600 leading-tight">
            Modèles GECO
            <span className="block text-[10px] font-semibold tracking-wide text-gray-400">AIGUILLEUR</span>
          </label>
          <input
            id="modeles-externes-url"
            type="text"
            value={config.modeles_externes_url ?? ''}
            onChange={e => setConfig(c => ({ ...c, modeles_externes_url: e.target.value }))}
            onBlur={e => { void enregistrerUrlGeco(e.target.value) }}
            onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }}
            title="Enregistrée automatiquement en quittant le champ (ou avec Entrée)"
            placeholder="Liste des modèles GECO (adresse AIGUILLEUR) — vide = désactivée"
            className="flex-1 text-sm border border-gray-200 rounded-md px-2 py-1.5 font-mono focus:outline-none focus:ring-1 focus:ring-blue-400"
          />
          <button
            type="button"
            onClick={testerListeGeco}
            disabled={testing === 'modeles_externes'}
            className="text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
          >
            {testing === 'modeles_externes' ? 'Test…' : 'Tester'}
          </button>
          {badgeTest('modeles_externes')}
          <span className="text-xs text-gray-500 shrink-0" title="État de la liste, lu au dernier chargement des modèles">
            {externesEtat === 'disponible' ? `disponible (${externes.length} modèle${externes.length > 1 ? 's' : ''})`
              : externesEtat === 'injoignable' ? 'injoignable' : 'non configurée'}
          </span>
        </div>

        {/* Modèle GECO utilisé + bouton IA LOCAL / IA GECO (même bouton, même confirmation que l'en-tête). */}
        <ReglageIaGeco externes={externes} externesEtat={externesEtat} />

        {/* Antivirus (lecture seule — service interne) */}
        <div className="flex items-center gap-2">
          {statuts.clamav === null ? <LoadingSpinner size={16} />
            : statuts.clamav ? <CheckCircle size={16} className="text-green-500 shrink-0" />
            : <XCircle size={16} className="text-gray-300 shrink-0" />}
          <label className="text-sm w-24 shrink-0 text-gray-600">Antivirus</label>
          <span className="flex-1 text-sm text-gray-500">
            ClamAV — scan des fichiers à l'indexation {statuts.clamav ? '(actif)' : '(inactif)'}
          </span>
        </div>

        {/* Modèle par défaut + rafraîchir la liste */}
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-gray-100">
          <label className="text-sm w-24 shrink-0 text-gray-600">Modèle</label>
          <select
            value={config.default_model ?? ''}
            onChange={e => setConfig(c => ({ ...c, default_model: e.target.value }))}
            title="Modèle IA par défaut"
            className="flex-1 min-w-[9rem] text-sm border border-gray-200 rounded-md px-2 py-1.5 bg-white focus:outline-none focus:ring-1 focus:ring-blue-400"
          >
            {config.default_model && !models.some(m => m.name === config.default_model) && (
              <option value={config.default_model}>{config.default_model}</option>
            )}
            {/* Pas d'`externes` : le modèle par défaut ne sort jamais vers GECO. */}
            <OptionsModeles modeles={models}
              libelle={m => `${m.name}${m.classe === 'uncensored' ? ' 😈' : ''} (${formatOctets(m.size, { base: 1000 })})`} />
          </select>
          <BoutonModeleLibre pour="le modèle par défaut" onChoix={v => setConfig(c => ({ ...c, default_model: v }))} />
          <button
            type="button"
            onClick={() => chargerModeles()}
            disabled={loadingModels}
            title="Rafraîchir les modèles IA installés"
            className="flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50 shrink-0"
          >
            <RefreshCw size={13} className={loadingModels ? 'animate-spin' : ''} />
            {models.length > 0 ? `${models.length} modèles` : 'Rafraîchir'}
          </button>
        </div>

        {/* Avertissement : le modèle par défaut configuré n'est PLUS installé côté Ollama. */}
        {config.default_model && models.length > 0 && !models.some(m => m.name === config.default_model) && (
          <div className="flex items-start gap-2 mt-1 px-3 py-2 text-xs bg-amber-50 border border-amber-200 rounded-md text-amber-700">
            <AlertTriangle size={14} className="shrink-0 mt-0.5" />
            <span>
              Le modèle par défaut <strong>« {config.default_model} »</strong> n'est plus installé.
              L'IA bascule automatiquement sur un modèle présent, mais choisis-en un installé
              ci-dessus (puis <strong>Enregistrer</strong>) pour éviter tout ralentissement.
            </span>
          </div>
        )}

        {/* 💡 Modèle par usage — reco locale + choix éditable (routage dynamique côté backend) */}
        {models.length > 0 && (() => {
          // Faits d'abord (recommandations du backend), heuristique de nom en secours.
          const h = recommanderModeles(models)
          const r = {
            raisonnement: { name: recos?.rapport ?? h.raisonnement?.name ?? '' },
            rapide: { name: recos?.chat ?? h.rapide?.name ?? '' },
            embeddings: { name: recos?.embeddings ?? h.embeddings?.name ?? '' },
            vision: { name: recos?.vision ?? h.vision?.name ?? '' },
          }
          let map: Record<string, string> = {}
          try { map = JSON.parse(config.usage_models || '{}') } catch { map = {} }
          const setUsage = (k: string, v: string) => {
            const next = { ...map }
            if (v) next[k] = v; else delete next[k]
            setConfig(c => ({ ...c, usage_models: JSON.stringify(next) }))
          }
          const USAGES = [
            { key: 'rapport', label: 'Rapports / raisonnement', reco: r.raisonnement?.name },
            { key: 'chat', label: 'Dialogue avec l\'IA (chat)', reco: r.rapide?.name },
            { key: 'enrichissement', label: 'Enrichissement (indexation)', reco: r.rapide?.name },
            { key: 'classement_plan', label: 'Plan de classement (Rangement, scans)', reco: r.rapide?.name },
            { key: 'embeddings', label: 'Recherche sémantique (embeddings)', reco: r.embeddings?.name },
            { key: 'vision', label: 'Vision / OCR de secours', reco: r.vision?.name },
            { key: 'resume_modele', label: 'Résumé de modèle (catalogue HF)', reco: r.rapide?.name },
            { key: 'rag_applis', label: 'Questions des autres applis (RAG, local seulement)', reco: r.rapide?.name },
          ]
          return (
            <div className="border-t border-gray-100 pt-3 mt-1">
              <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
                💡 Modèle par usage <span className="normal-case text-gray-400 font-normal">— routage dynamique (« Auto » = défaut)</span>
              </p>
              <div className="space-y-1.5">
                {USAGES.map(u => (
                  <div key={u.key} className="flex items-center gap-2 text-xs">
                    <span className="text-gray-600 w-40 sm:w-56 shrink-0">{u.label}</span>
                    <select value={map[u.key] ?? ''} onChange={e => setUsage(u.key, e.target.value)}
                      title="Modèle pour cet usage" aria-label={`Modèle pour ${u.label}`}
                      className="flex-1 text-xs border border-gray-200 rounded-md px-2 py-1 bg-white min-w-0">
                      <option value="">Auto (défaut)</option>
                      {/* Nom saisi à la main (« Autre… ») et pas installé : gardé visible plutôt que perdu. */}
                      {map[u.key] && !estIntention(map[u.key]) && !models.some(m => m.name === map[u.key]) && (
                        <option value={map[u.key]}>{map[u.key]} (non installé)</option>
                      )}
                      {/* Usage confié à la passerelle : elle choisit le modèle, aucun nom n'est écrit ici. */}
                      {(intentions.includes(intentionDe(u.key)) || estIntention(map[u.key])) && !USAGES_NOMMES.includes(u.key) && (
                        <option value={estIntention(map[u.key]) ? map[u.key] : aliasIntention(u.key)}>
                          Choisi par l'AIGUILLEUR
                        </option>
                      )}
                      {/* Pas d'`externes` : le routage par usage ne sort jamais vers GECO. */}
                      <OptionsModeles modeles={models} />
                    </select>
                    <BoutonModeleLibre pour={u.label} onChoix={v => setUsage(u.key, v)} />
                    {u.reco && <span className="text-gray-400 shrink-0" title="Recommandé (heuristique locale)">💡 {u.reco}</span>}
                  </div>
                ))}
              </div>
              <p className="text-[10px] text-gray-400 mt-1.5">
                <strong>Enregistre</strong> pour appliquer. « Auto » = modèle par défaut. « Choisi par l'AIGUILLEUR » =
                aucun nom de modèle n'est envoyé : la passerelle prend celui de sa propre table. Le backend route chaque tâche
                vers le modèle choisi ici (tâches de fond : toujours locales). Tes demandes interactives en « Auto »
                (discussion, rapports, comparatifs) suivent le bouton IA LOCAL / IA GECO.
              </p>
            </div>
          )
        })()}

        {/* Liste des modèles installés + mises à jour */}
        <div className="border-t border-gray-100 pt-2">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-gray-500 uppercase tracking-wide">Modèles installés</span>
            <span className="text-[10px] text-gray-400 italic">liste locale · MAJ → section « Demandes Mise à jour internet »</span>
          </div>
          {/* Bandeau de chargement pendant la vérification des versions (appel réseau au registre). */}
          {verifMaj && (
            <div className="flex items-center gap-2 mb-2 px-3 py-2 text-xs bg-blue-50 border border-blue-100 rounded-md text-blue-700">
              <Loader2 size={13} className="animate-spin shrink-0" />
              Vérification des versions auprès du registre Ollama…
            </div>
          )}
          <ul className="divide-y divide-gray-100 max-h-64 overflow-auto">
            {/* Groupes GECO puis MATO, triés ; les modèles GECO : nom + « internet », AUCUNE action. */}
            {grouperModeles<ModeleListe>(models, externes).flatMap(g => [
              <li key={`groupe-${g.groupe}`} className="py-1 text-[10px] font-semibold tracking-wide text-gray-500 uppercase bg-gray-50 px-1">{g.groupe}</li>,
              ...g.modeles.map(ext => {
              const m = models.find(x => x === ext)
              if (!m) {
                return (
                  <li key={`externe-${ext.name}`} className="flex items-center gap-2 py-1.5 text-sm">
                    <span className="flex-1 truncate">{ext.name}</span>
                    <span className="text-[10px] px-1 py-0.5 rounded bg-violet-50 text-violet-600 shrink-0">internet</span>
                  </li>
                )
              }
              const pull = pulls[m.name]
              return (
                <li key={m.name} className="flex items-center gap-2 py-1.5 text-sm">
                  {/* Info « i » : que fait ce modèle ? (résumé + rôle + verdict au survol) */}
                  {m.info && (
                    <span className="shrink-0 text-gray-400 hover:text-blue-500 cursor-help"
                      title={`${m.info.role} — ${m.info.resume}\n\nVerdict : ${m.info.verdict}`}>
                      <Info size={14} />
                    </span>
                  )}
                  <span className="flex-1 truncate">
                    {m.name}
                    {/* Badge depuis la classe PERSISTÉE en base (renvoyée par l'API) — pas de
                        re-devinette côté client. Affinée par « Vérifier les MAJ ». */}
                    {m.classe === 'uncensored' ? (
                      <span title="Hors registre / import perso — potentiellement sans censure"
                        className="ml-1.5 align-middle"> 😈</span>
                    ) : (
                      <span title="Modèle standard / officiel (registre Ollama)"
                        className="ml-1.5 text-[10px] px-1 py-0.5 rounded bg-blue-50 text-blue-600 align-middle">officiel</span>
                    )}
                  </span>
                  <span className="text-xs text-gray-400 shrink-0">{formatOctets(m.size, { base: 1000 })}</span>
                  {/* État de vérification de version (clair, plus de « ? » ambigu) */}
                  {m.update_statut === 'maj_dispo' && (
                    <span className="flex items-center gap-1 text-xs text-amber-600 shrink-0" title="Mise à jour disponible dans le registre Ollama">
                      <AlertTriangle size={13} /> MAJ
                    </span>
                  )}
                  {m.update_statut === 'a_jour' && <CheckCircle size={14} className="text-green-500 shrink-0" aria-label="À jour" />}
                  {m.update_statut === 'absent' && (
                    <span className="text-[10px] px-1 py-0.5 rounded bg-gray-100 text-gray-500 shrink-0"
                      title="Hors registre Ollama (import perso / hf.co…) — pas de version de référence à comparer">local / importé</span>
                  )}
                  {m.update_statut === 'injoignable' && (
                    <span className="text-[10px] px-1 py-0.5 rounded bg-gray-100 text-gray-400 shrink-0"
                      title="Registre Ollama non joignable — version non vérifiée">non vérifié</span>
                  )}
                  {/* Progression d'un téléchargement lancé depuis « Demandes Mise à jour internet ». */}
                  {pull && (
                    <span className="text-xs text-blue-600 shrink-0 w-28 text-right truncate" title={pull.status}>
                      {pull.status}{pull.pct ? ` ${pull.pct}%` : ''}
                    </span>
                  )}
                  <BoutonSupprimerModele nom={m.name} references={referencesModele(m.name, config)} onSupprime={() => chargerModeles()} />
                </li>
              )
              }),
            ])}
            {models.length === 0 && <li className="py-2 text-xs text-gray-400">Aucun modèle (Ollama injoignable ?)</li>}
          </ul>

          {/* Tableau comparatif DYNAMIQUE : construit depuis les modèles installés → les nouveaux
              apparaissent seuls, les supprimés disparaissent. Évaluations pour la RTX 4080 (16 Go). */}
          {/* Recalcul depuis les faits mesurés (taille, quantisation, MoE, capacités, part
              réelle en VRAM), persisté en base. HORS du <details> : rangé à l'intérieur, le
              bouton ne se voyait pas — donc n'existait pas. 100 % local. */}
          {models.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button type="button" onClick={reevaluerTableau} disabled={reevaluation}
                className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs border border-blue-200 text-blue-600 rounded-md hover:bg-blue-50 disabled:opacity-40">
                <RefreshCw size={13} className={reevaluation ? 'animate-spin' : ''} />
                {reevaluation ? 'Mise à jour…' : 'Mettre à jour le tableau'}
              </button>
              <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer">
                <input type="checkbox" checked={resumeParIA} onChange={e => setResumeParIA(e.target.checked)} />
                faire résumer les modèles inconnus par l'IA locale
              </label>
              <span className="text-[10px] text-gray-400">
                {evalueeLe
                  ? `Évalué le ${new Date(evalueeLe).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}`
                  : 'Jamais évalué — descriptifs du catalogue interne'}
                {' · VRAM : '}{vramTableau} Go · 100 % local
              </span>
            </div>
          )}

          {models.length > 0 && (
            <details className="mt-2">
              <summary className="flex items-center gap-1.5 text-xs font-medium text-gray-600 cursor-pointer hover:text-blue-600 select-none">
                <Table2 size={13} /> Tableau comparatif des modèles (rôle · perfs · verdict)
              </summary>
              <div className="mt-2 overflow-x-auto -mx-1">
                <table className="w-full min-w-[1000px] text-xs border-collapse">
                  <colgroup>
                    <col className="w-[150px]" /><col className="w-[110px]" /><col className="w-[170px]" />
                    <col className="w-[130px]" /><col className="w-[200px]" /><col />
                  </colgroup>
                  <thead>
                    <tr className="text-left text-gray-500 border-b border-gray-200">
                      {['Modèle', 'Rôle', 'Écriture FR', 'Vitesse', 'VRAM (16 Go)', 'Verdict'].map(h => (
                        <th key={h} className="py-1.5 px-2 font-medium align-bottom">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  {/* Modèles installés seulement (les modèles GECO n'ont pas d'évaluation), triés, un intertitre par groupe. */}
                  {grouperModeles(models).map(g => (
                    <tbody key={g.groupe}>
                      <tr className="bg-gray-50 border-b border-gray-100">
                        <th colSpan={6} className="py-1 px-2 text-left text-[10px] font-semibold tracking-wide text-gray-500 uppercase">{g.groupe}</th>
                      </tr>
                      {g.modeles.map(m => (
                      <tr key={m.name} className="border-b border-gray-50 align-top">
                        <td className="py-2 px-2 font-medium text-gray-700 break-words">
                          {m.name}{m.info && !m.info.connu && (
                            <span className="ml-1 text-amber-400"
                              title={m.info.source === 'ia'
                                ? 'Modèle non répertorié — résumé rédigé par l’IA locale'
                                : 'Modèle non répertorié — évaluation dérivée des faits'}>
                              {m.info.source === 'ia' ? '✨' : '•'}
                            </span>
                          )}
                        </td>
                        <td className="py-2 px-2 text-gray-600">{m.info?.role ?? '—'}</td>
                        <td className="py-2 px-2 text-gray-600">{m.info?.ecriture_fr ?? '—'}</td>
                        <td className="py-2 px-2 text-gray-600">{m.info?.vitesse ?? '—'}</td>
                        <td className="py-2 px-2 text-gray-600">{m.info?.vram ?? '—'}</td>
                        <td className="py-2 px-2 text-gray-700 font-medium min-w-[260px]">{m.info?.verdict ?? '—'}</td>
                      </tr>
                      ))}
                    </tbody>
                  ))}
                </table>
                <p className="text-[10px] text-gray-400 mt-1.5">
                  Évaluations pour <strong>{vramTableau} Go de VRAM</strong> (réglable dans « Analyse IA de
                  l'installation »). « Mettre à jour le tableau » les recalcule depuis les modèles réellement
                  installés — taille, quantisation, MoE, capacités et part mesurée en VRAM — et rafraîchit les
                  recommandations 💡 par usage. « • » = non répertorié (dérivé des faits) · « ✨ » = résumé par l'IA locale.
                </p>
              </div>
            </details>
          )}
        </div>

        {/* Enregistrer */}
        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={sauvegarderConfig}
            disabled={savingConfig}
            className="flex items-center gap-2 px-3 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 disabled:opacity-50"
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
