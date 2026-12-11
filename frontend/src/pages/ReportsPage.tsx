/**
 * Page Rapports — Parcours guidé (stepper)
 * ========================================
 * Colonne gauche : étapes numérotées (1 Quoi produire · 2 Documents · 3 Instructions · 4 Générer).
 * Seules les étapes pertinentes pour le mode choisi sont affichées.
 * Colonne droite  : résultat (ou progression du comparatif), en grand.
 */
import { useEffect, useRef, useState } from 'react'
import { useDocumentStore } from '../stores/documentStore'
import { useReportStore } from '../stores/reportStore'
import { useModeles } from '../hooks/useModeles'
import IndexedDocsTree from '../components/files/IndexedDocsTree'
import PromptEditor from '../components/reports/PromptEditor'
import MusiquePanel from '../components/reports/MusiquePanel'
import VideoPanel from '../components/reports/VideoPanel'
import ProjetBar from '../components/reports/ProjetBar'
import { useProjetPart, useProjetStore } from '../stores/projetStore'
import ModelSelector from '../components/reports/ModelSelector'
import OutputMode from '../components/reports/OutputMode'
import TemplateUpload from '../components/reports/TemplateUpload'
import GenerateButton from '../components/reports/GenerateButton'
import GenerationEstimate from '../components/reports/GenerationEstimate'
import AssistantInput from '../components/reports/AssistantInput'
import Step from '../components/reports/Step'
import GroupBuilder from '../components/reports/GroupBuilder'
import DocumentsMarche from '../components/reports/DocumentsMarche'
import SelectionCandidat from '../components/reports/SelectionCandidat'
import CritereBuilder from '../components/reports/CritereBuilder'
import ResultPanel from '../components/reports/ResultPanel'
import CourrierForm from '../components/reports/CourrierForm'
import ChatPanel from '../components/reports/ChatPanel'
import { FolderSearch, Sparkles, Settings2, ChevronDown, Loader2, FileType2, FileText, MessageSquare } from 'lucide-react'
import { clsx } from 'clsx'
import { compareApi, consignesApi, documentsApi, generateApi, templatesApi, type GrilleCorrection, type JobInfo } from '../api'
import { candidatsDepuisSousDossiers, groupesParDossier, repartirDossierConsultation, type DocChemin, type SousDossier } from '../utils/groupesParDossier'
import { dossierCommun, nomCandidat } from '../utils/dossierCommun'
import { correspondAuMotif, estGrilleARemplir, resoudreConsigne } from '../utils/consigneVariables'
import { uuid } from '../utils/uuid'
import { libelleAuto } from '../utils/iaDestination'
import { refusEnvoiIa } from '../utils/gardeEnvoiIa'
import { useToast } from '../components/common/Toast'
import { useConfirmation } from '../components/common/Confirmation'
import type { CritereSource, GroupeComparatif } from '../types'

export default function ReportsPage() {
  const { selectedIds, selectMany, deselectAll } = useDocumentStore()
  const { outputMode, model, prompt, setOutputMode, setPrompt, setModel, rapportFinal, loadRapport, jobId } = useReportStore()
  // Chargé au montage de la PAGE (et non du sélecteur, replié par défaut) : résout le modèle
  // « Auto » à afficher et répare une sélection devenue invalide. Cf. bug « mixtral ».
  const infoModeles = useModeles()
  // Modèle réellement appliqué : la sélection, ou le défaut backend quand on est en « Auto ».
  const modelEffectif = model || infoModeles.defaut
  const tailleModele = infoModeles.modeles.find(m => m.name === modelEffectif)?.size
  const toast = useToast()
  const confirmer = useConfirmation()
  const [isFilling, setIsFilling] = useState(false)
  // Remplissage suivi dans le panneau Résultat (attente, avancement, lien du .docx).
  const [fillJobId, setFillJobId] = useState<string | null>(null)
  // Le panneau se remonte si l'on quitte puis retrouve ce mode : une fin ne se signale (et ne se
  // télécharge) qu'une fois par tâche.
  const fillSignale = useRef<string | null>(null)

  const [selectedTemplateId, setSelectedTemplateId] = useState<string | undefined>()
  const [docTab, setDocTab] = useState<'parcourir' | 'assistant'>('parcourir')
  const [showModele, setShowModele] = useState(false)
  // Mode de la page : produire un rapport (parcours guidé) OU dialoguer librement avec l'IA (chat).
  const [pageMode, setPageMode] = useState<'rapport' | 'chat'>('rapport')

  // État mode comparatif
  const [groupes, setGroupes] = useState<GroupeComparatif[]>([])
  const [documentsMarche, setDocumentsMarche] = useState<string[]>([])
  // Dossier de l'appel d'offres coché dans l'arbre : remplace [DOSSIER PARENT] dans les instructions.
  const [dossierConsultation, setDossierConsultation] = useState<{ chemin: string; nom: string } | null>(null)
  // Instructions du comparatif mises de côté le temps du rapport sur les documents du marché
  // (le champ Instructions est commun à tous les modes) ; rendues au retour en Tableau comparatif.
  const [promptComparatif, setPromptComparatif] = useState<string | null>(null)
  // Instructions complémentaires pour l'analyse / la version corrigée des documents du marché.
  const [consignesReference, setConsignesReference] = useState('')
  // Critères = colonnes du tableau. 'ia' par défaut : rien à fournir pour démarrer.
  const [critereSource, setCritereSource] = useState<CritereSource>('ia')
  const [criteres, setCriteres] = useState<string[]>([])
  // Grille d'analyse corrigée avant lancement (critères, points, barème) ; null = telle que lue.
  const [grilleCorrection, setGrilleCorrection] = useState<GrilleCorrection | null>(null)
  const [compareJobId, setCompareJobId] = useState<string | null>(null)
  const [isComparing, setIsComparing] = useState(false)

  // ── Projet ouvert : chaque morceau de l'état s'y inscrit (sauvegarde auto + reprise) ──
  const rattacher = useProjetStore(s => s.rattacher)
  const setModeCourant = useProjetStore(s => s.setModeCourant)
  useEffect(() => { setModeCourant(outputMode) }, [outputMode, setModeCourant])
  useProjetPart('creer', { mode: outputMode, prompt, model, rapport: rapportFinal }, v => {
    if (v.mode) setOutputMode(v.mode)
    setPrompt(v.prompt ?? '')
    setModel(v.model ?? '')
    if (v.rapport) loadRapport(v.rapport)
  })
  useProjetPart('documents', [...selectedIds], ids => { deselectAll(); if (ids?.length) selectMany(ids) })
  useProjetPart('comparatif', { groupes, critereSource, criteres, selectedTemplateId: selectedTemplateId ?? null,
    documentsMarche, consignesReference, compareJobId }, v => {
    setGroupes(v.groupes ?? [])
    setDocumentsMarche(v.documentsMarche ?? [])   // projets d'avant le 11/10/2026 : aucun
    setConsignesReference(v.consignesReference ?? '')
    // Dernière comparaison du projet : réaffichée (résultat, exports, « Réparer ») — 12/10/2026.
    setCompareJobId(v.compareJobId ?? null)
    setCritereSource(v.critereSource ?? 'ia')
    setCriteres(v.criteres ?? [])
    setSelectedTemplateId(v.selectedTemplateId ?? undefined)
  })
  // Un rapport terminé dans un projet ouvert s'y rattache (le texte est aussi dans l'état).
  useEffect(() => { if (rapportFinal && jobId) rattacher('job', jobId, 'Rapport') }, [rapportFinal, jobId, rattacher])

  // Remplir un modèle DOCX (tâche durable) → le panneau Résultat suit le job (RemplissageProgress),
  // puis le fichier se télécharge ; le lien reste affiché dans le panneau.
  const remplirTemplate = async () => {
    if (!selectedTemplateId) { toast.error('Sélectionnez un modèle Word (.docx)'); return }
    if (selectedIds.size === 0) { toast.error('Sélectionnez au moins un document'); return }
    // Relecture de la destination de l'IA juste avant l'envoi (jamais sur un état périmé).
    const refusIa = await refusEnvoiIa()
    if (refusIa) { toast.error(refusIa); return }
    setIsFilling(true)
    try {
      const { job_id } = await generateApi.fillTemplate({
        document_ids: [...selectedIds],
        template_id: selectedTemplateId,
        instructions: prompt.trim() || undefined,
        model,
      })
      setFillJobId(job_id)   // la suite (fin, échec) arrive par remplissageTermine / remplissageEchoue
    } catch {
      toast.error('Remplissage impossible (Ollama ?)')
      setIsFilling(false)
    }
  }

  const remplissageTermine = (job: JobInfo) => {
    setIsFilling(false)
    if (fillSignale.current === job.id) return
    fillSignale.current = job.id
    rattacher('job', job.id, 'Modèle rempli')
    const a = document.createElement('a')
    a.href = generateApi.fillTemplateDownloadUrl(job.id)
    a.click()
    toast.success('Modèle rempli — téléchargement du .docx (le lien reste dans « Résultat »)')
  }

  const remplissageEchoue = (message: string) => {
    setIsFilling(false)
    if (fillSignale.current === fillJobId) return
    fillSignale.current = fillJobId
    toast.error(message)
  }

  const lancerComparaison = async () => {
    if (groupes.length < 2) { toast.error('Ajoutez au moins 2 candidats / sociétés'); return }
    const invalides = groupes.filter(g => !g.nom.trim() || g.document_ids.length === 0)
    if (invalides.length > 0) { toast.error('Chaque groupe doit avoir un nom et au moins un document'); return }
    // Les critères sont FACULTATIFS : seul le mode « template » exige un fichier, parce que
    // ce sont ses en-têtes qui font les colonnes. Sinon : saisie libre, ou déduction par l'IA.
    if (critereSource === 'template' && !selectedTemplateId) {
      toast.error('Cochez la grille Excel dans la liste (case bleue) — les icônes 👁 et ⬇ ne la sélectionnent pas. '
        + 'Ou choisissez un autre mode de critères.')
      return
    }
    const colonnes = criteres.map(c => c.trim()).filter(Boolean)

    // Variables des instructions : [DOSSIER PARENT] et [… *NOM_DE_FICHIER* …].
    let instructions = prompt.trim()
    let marche = documentsMarche
    if (instructions) {
      const dossier = dossierConsultation ?? await dossierDesCandidats()
      const r = resoudreConsigne(instructions, dossier?.nom ?? null)
      if (r.dossierManquant) {
        toast.error("[DOSSIER PARENT] : cochez dans « Quels documents ? » le dossier de l'appel d'offres")
        return
      }
      if (r.motifs.length) {
        // Racine du dossier SEULEMENT : une pièce de même nom dans une offre n'est pas la référence.
        const fichiers = dossier
          ? await documentsApi.tree(dossier.chemin, false).then(n => n.fichiers).catch(() => []) : []
        const introuvables: string[] = []
        const trouves: string[] = []
        for (const motif of r.motifs) {
          const f = fichiers.filter(x => correspondAuMotif(x.nom, motif))
          if (f.length) trouves.push(...f.map(x => x.id))
          else introuvables.push(motif)
        }
        if (introuvables.length) {
          toast.error(`Instructions : aucun fichier « ${introuvables.join(' », « ')} » dans `
            + `${dossier ? `« ${dossier.nom} »` : "le dossier de l'appel d'offres"}. Corrigez le nom ou ajoutez-le aux documents du marché.`)
          return
        }
        marche = [...new Set([...documentsMarche, ...trouves])]
        setDocumentsMarche(marche)
      }
      instructions = r.texte
    }

    // Relecture de la destination de l'IA juste avant l'envoi (jamais sur un état périmé).
    const refusIa = await refusEnvoiIa()
    if (refusIa) { toast.error(refusIa); return }
    setIsComparing(true)
    setCompareJobId(null)
    try {
      const res = await compareApi.start({
        groupes: groupes.map(g => ({ nom: g.nom, document_ids: g.document_ids })),
        documents_marche: marche.length ? marche : undefined,
        template_id: critereSource === 'template' ? selectedTemplateId : undefined,
        grille_correction: critereSource === 'template' && grilleCorrection ? grilleCorrection : undefined,
        colonnes: critereSource === 'template' || colonnes.length === 0 ? undefined : colonnes,
        model,
        instructions: instructions || undefined,
      })
      setCompareJobId(res.job_id)
    } catch (e) {
      // La cause renvoyée par l'API (grille non reconnue, trop de candidats pour la grille…) :
      // le 11/10/2026, six refus de suite ne disaient que « Erreur lancement comparaison ».
      const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      toast.error(typeof detail === 'string' ? detail : 'Erreur lancement comparaison (serveur injoignable ?)')
      setIsComparing(false)
    }
  }

  // Grille d'analyse choisie en mode « Remplir un modèle » : on bascule en Tableau comparatif avec
  // la grille comme source des critères, un groupe par dossier de candidat (d'après les documents
  // cochés) et les instructions déjà saisies. Avant (01/10/2026) : bouton grisé, sans explication.
  const repartirSelection = async () => {
    const ids = [...selectedIds]
    const docs = (await Promise.all(ids.map(id =>
      documentsApi.get(id).then(d => ({ id, chemin: d.chemin })).catch(() => null),
    ))).filter((d): d is DocChemin => d !== null)
    const { groupes: trouves, ecartes } = groupesParDossier(docs)
    setGroupes(trouves.map(g => ({ id: uuid(), ...g })))
    if (trouves.length >= 2) {
      toast.success(`${trouves.length} candidats : ${trouves.map(g => g.nom).join(', ')}`
        + (ecartes ? ` — ${ecartes} fichier(s) hors dossier de candidat écarté(s)` : ''))
    } else {
      toast.error('Impossible de répartir les documents par candidat : composez les groupes à la main')
    }
  }

  // Projet rouvert, ou candidats composés à la main : le dossier de l'appel d'offres est le dossier
  // commun aux documents des candidats (« …/MA26050/OFFRE_CES/x.pdf » et « …/MA26050/OFFRE_OTV/y.pdf »).
  const dossierDesCandidats = async (): Promise<{ chemin: string; nom: string } | null> => {
    const ids = groupes.map(g => g.document_ids[0]).filter(Boolean)
    if (ids.length < 2) return null
    const chemins = (await Promise.all(ids.map(id => documentsApi.get(id).then(d => d.chemin).catch(() => null))))
      .filter((c): c is string => !!c)
    const chemin = dossierCommun(chemins)
    const nom = chemin?.split('/').filter(Boolean).pop()
    return chemin && nom ? { chemin, nom } : null
  }

  // Tableau comparatif : cocher UN dossier crée un candidat par sous-dossier (04/11/2026). Avant,
  // il fallait cocher, puis « Répartir » — qui relisait chaque document un par un. Un dossier sans
  // sous-dossier devient un candidat à lui seul. Seul le CCTP / règlement posé À LA RACINE va dans
  // « Documents du marché » ; un sous-dossier « DCE » est écarté. Renvoie `false` pour un cochage ordinaire.
  const candidatsDepuisDossier = async (chemin: string, nom: string): Promise<boolean> => {
    let sous: SousDossier[]
    let ignores = 0
    let marche: string[] = []
    let ecartes: string[] = []
    let grille: { id: string; nom: string } | null = null
    let nomsMarche: string[] = []
    try {
      const niveau = await documentsApi.tree(chemin, false)
      if (niveau.dossiers.length === 0) {
        sous = [{ nom: nomCandidat(chemin) || nom, document_ids: (await documentsApi.treeFlat(chemin)).map(f => f.id) }]
      } else {
        const tous = await Promise.all(niveau.dossiers.map(async d =>
          ({ nom: d.nom, document_ids: (await documentsApi.treeFlat(d.chemin)).map(f => f.id) })))
        const r = repartirDossierConsultation(tous, niveau.fichiers)
        setDossierConsultation({ chemin, nom })
        sous = r.candidats
        ignores = r.ignores
        ecartes = r.dossiersEcartes
        marche = r.marche.filter(id => !documentsMarche.includes(id))
        nomsMarche = niveau.fichiers.filter(f => marche.includes(f.id)).map(f => f.nom)
        // Grille « *RAO*A*REMPLIR* » de la racine → template des critères (déjà reprise : on la garde).
        const g = niveau.fichiers.find(f => estGrilleARemplir(f.nom))
        if (g) {
          ignores -= 1
          if (!(grilleReprise.current?.docId === g.id && grilleReprise.current.templateId === selectedTemplateId)) {
            grille = { id: g.id, nom: g.nom }
          }
        }
      }
    } catch {
      toast.error('Lecture du dossier impossible : documents cochés sans créer de candidat')
      return false
    }
    const { nouveaux, completes, vides } = candidatsDepuisSousDossiers(sous, groupes)
    if (!nouveaux.length && !completes.size && !marche.length && !grille) {
      if (vides.length === sous.length) return false     // rien d'utilisable : cochage ordinaire
      toast.info(`« ${nom} » : candidats déjà à jour`)
      return true
    }
    if (sous.length > 1 || marche.length || grille) {
      const nomDe = (id: string) => groupes.find(g => g.id === id)?.nom ?? '?'
      const pluriel = (n: number) => `${n} document${n > 1 ? 's' : ''}`
      const avertissements = [
        vides.length && `Sans document utilisable, écarté(s) : ${vides.join(', ')}`,
        ignores && `${ignores} fichier(s) posé(s) directement dans « ${nom} » : ignoré(s)`,
        ecartes.length && `Ni candidat ni marché : ${ecartes.join(', ')} (seul le CCTP du dossier parent compte)`,
      ].filter((x): x is string => !!x)
      const ok = await confirmer({
        titre: `Créer les candidats depuis « ${nom} » ?`,
        confirmer: 'Créer',
        annuler: 'Cocher simplement',
        contenu: (
          <div className="space-y-3">
            {(nouveaux.length > 0 || completes.size > 0) && (
              <section>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-1">Candidats</p>
                <ul className="space-y-0.5">
                  {nouveaux.map(g => (
                    <li key={g.nom} className="flex justify-between gap-3">
                      <span className="truncate font-medium">{g.nom}</span>
                      <span className="shrink-0 text-gray-400">{pluriel(g.document_ids.length)}</span>
                    </li>
                  ))}
                  {[...completes].map(([id, ids]) => (
                    <li key={id} className="flex justify-between gap-3">
                      <span className="truncate font-medium">{nomDe(id)}</span>
                      <span className="shrink-0 text-gray-400">+{pluriel(ids.length)} (existant)</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {nomsMarche.length > 0 && (
              <section>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-1">Documents du marché</p>
                <ul className="space-y-0.5">{nomsMarche.map(n => <li key={n} className="truncate">📋 {n}</li>)}</ul>
              </section>
            )}
            {grille && (
              <section>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-1">Grille des critères (Template Excel)</p>
                <p className="truncate">📊 {grille.nom}</p>
              </section>
            )}
            {avertissements.length > 0 && (
              <ul className="space-y-0.5 text-xs text-amber-800 bg-amber-50 border border-amber-100 rounded-lg px-3 py-2">
                {avertissements.map(a => <li key={a}>⚠️ {a}</li>)}
              </ul>
            )}
          </div>
        ),
      })
      if (!ok) return false
    }
    // Recalcul sur l'état COURANT : les candidats ont pu changer pendant les requêtes.
    setGroupes(prev => {
      const r = candidatsDepuisSousDossiers(sous, prev)
      return [
        ...prev.map(g => r.completes.has(g.id) ? { ...g, document_ids: [...g.document_ids, ...r.completes.get(g.id)!] } : g),
        ...r.nouveaux.map(g => ({ id: uuid(), ...g })),
      ]
    })
    if (marche.length) setDocumentsMarche(prev => [...new Set([...prev, ...marche])])
    const grilleOk = grille ? await reprendreGrille(grille) : false
    toast.success([
      nouveaux.length && `${nouveaux.length} candidat(s) créé(s) : ${nouveaux.map(g => g.nom).join(', ')}`,
      completes.size && `${completes.size} complété(s)`,
      marche.length && `${marche.length} document(s) du marché`,
      grilleOk && 'grille des critères chargée',
    ].filter(Boolean).join(' · '))
    return true
  }

  // Le classeur indexé devient un template (comme un dépôt dans « Template Excel ») et il est coché.
  // Un nouveau template à chaque reprise, et non une réutilisation par le nom : deux appels d'offres
  // peuvent avoir chacun leur « RAO_A_REMPLIR.xlsx », au contenu différent.
  const grilleReprise = useRef<{ docId: string; templateId: string } | null>(null)
  const reprendreGrille = async (g: { id: string; nom: string }): Promise<boolean> => {
    try {
      const blob = await documentsApi.fichier(g.id)
      const t = await templatesApi.upload(new File([blob], g.nom, { type: blob.type }))
      grilleReprise.current = { docId: g.id, templateId: t.id }
      setCritereSource('template')
      setSelectedTemplateId(t.id)
      return true
    } catch {
      toast.error(`Grille « ${g.nom} » : reprise impossible, déposez-la dans « Critères de comparaison › Template Excel »`)
      return false
    }
  }

  // « Analyser ces documents » (CCTP, règlement) : un rapport libre, constructif et visuel, sur les
  // documents du marché — confrontés aux critères de notation s'ils sont connus (11/10/2026).
  const analyserReference = async (type: 'analyse' | 'corrigee' = 'analyse') => {
    let noms = criteres.map(c => c.trim()).filter(Boolean)
    if (critereSource === 'template' && selectedTemplateId) {
      try {
        noms = (await templatesApi.apercu(selectedTemplateId)).criteres.map(c => c.nom)
      } catch { /* sans critères : le rapport se fait quand même */ }
    }
    // Prompt final assemblé par le serveur (A6) : consigne de BASE active (modifiable et versionnée,
    // l'origine si jamais modifiée) + critères de notation + instructions complémentaires. Lu AVANT
    // de toucher à la sélection : un échec laisse la page telle quelle.
    let rendu: string
    try {
      rendu = (await consignesApi.rendu(type === 'corrigee' ? 'reference_corrigee' : 'reference_analyse',
        { criteres: noms, instructions: consignesReference })).texte
    } catch {
      toast.error('Consigne de base illisible (serveur injoignable ?) — réessayez dans un instant')
      return
    }
    if (prompt.trim()) setPromptComparatif(prompt)
    deselectAll()
    selectMany(documentsMarche)
    setPrompt(rendu)
    setOutputMode('rapport_libre')
    toast.success(`${type === 'corrigee' ? 'Version corrigée' : 'Analyse'} préparée sur les documents du marché : `
      + 'cliquez « Générer », puis exportez en PDF / Word. Vos candidats et vos instructions du comparatif sont conservés.')
  }

  useEffect(() => {
    if (outputMode === 'comparatif' && promptComparatif !== null) {
      setPrompt(promptComparatif)
      setPromptComparatif(null)
    }
  }, [outputMode, promptComparatif, setPrompt])

  const passerEnComparatif = async () => {
    setCritereSource('template')
    setOutputMode('comparatif')      // les instructions suivent : même champ dans tous les modes
    await repartirSelection()
  }

  const isComparatif = outputMode === 'comparatif'
  const isTemplate = outputMode === 'remplir_template'
  const isWiki = outputMode === 'wiki'
  const isCourrier = outputMode === 'courrier'
  const genreCourrier = useReportStore(s => s.courrier.genre)
  const quoiCourrier = genreCourrier === 'mail' ? 'le mail' : 'le courrier'
  const docsOptionnels = isWiki || isCourrier

  // Étapes « Documents » et « Sujet / Instructions » extraites en sous-rendus pour pouvoir les
  // RÉORDONNER : en mode wiki, le sujet du tuto passe AVANT les documents (optionnels).
  // (Plus de numérotation : le repère d'étape est neutre, le titre porte le nom — cf. Step.tsx.)
  const renderDocsStep = () => (
    <Step
      title={isWiki ? 'Documents sources (optionnel)' : isCourrier ? 'Documents utiles (optionnel)' : 'Quels documents ?'}
      hint={docsOptionnels
        ? (selectedIds.size > 0
            ? `${selectedIds.size} document${selectedIds.size > 1 ? 's' : ''} comme appui.`
            : isCourrier
              ? `Facultatif — un certificat, une facture… dont ${quoiCourrier} doit tenir compte.`
              : 'Facultatif — appuie-toi sur des documents indexés, ou rédige le tuto from scratch.')
        : (selectedIds.size > 0
            ? `${selectedIds.size} document${selectedIds.size > 1 ? 's' : ''} sélectionné${selectedIds.size > 1 ? 's' : ''}.`
            : 'Coche des fichiers — ou laisse l\'Assistant les proposer.')}
    >
      {/* Onglets de choix */}
      <div className="flex rounded-lg border border-gray-200 p-0.5 mb-3 bg-gray-50 text-xs">
        {([
          { key: 'parcourir', label: 'Parcourir', Icon: FolderSearch },
          { key: 'assistant', label: 'Assistant IA', Icon: Sparkles },
        ] as const).map(({ key, label, Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => setDocTab(key)}
            className={clsx(
              'flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-md font-medium transition-colors',
              docTab === key ? 'bg-white text-blue-700 shadow-sm' : 'text-gray-500 hover:text-gray-700',
            )}
          >
            <Icon size={13} /> {label}
          </button>
        ))}
      </div>

      {docTab === 'parcourir'
        ? <div className="h-[340px]"><IndexedDocsTree onDossierCoche={isComparatif ? candidatsDepuisDossier : undefined} /></div>
        : <AssistantInput />}
    </Step>
  )

  const renderPromptStep = () => (
    <Step
      title={isWiki ? 'Sujet / consignes du tuto' : isCourrier ? `Ce que ${quoiCourrier} doit dire` : 'Instructions'}
      hint={isWiki
        ? 'Décris le tuto à rédiger — l\'IA produit le Markdown (publiable sur le wiki).'
        : isCourrier
          ? 'La demande, les faits, les dates — en quelques phrases : l\'IA met en forme.'
        : isComparatif
          ? 'Décris comment comparer : ce qui compte, ce qu\'il faut faire ressortir, comment trancher.'
          : outputMode === 'classement'
            ? 'Décris les critères de classement ou de tri à appliquer aux documents.'
            : 'Décris ce que l\'IA doit produire à partir des documents.'}
    >
      {/* Même bloc partout (presets, sauvegarde, modèle). En comparatif, c'est ICI que se donnent
          les consignes de la comparaison : avant, une zone de 2 lignes « optionnel », sans
          prompts enregistrés ni choix du modèle. */}
      <PromptEditor placeholder={isComparatif
        ? 'Décrivez la comparaison à mener…\n\nExemples :\n• Compare les offres sur le prix, les délais et les garanties\n• Mets en valeur les points différenciants, avec des chiffres précis\n• Signale ce qui manque dans chaque dossier'
        : outputMode === 'classement'
          ? 'Décrivez le classement à produire…\n\nExemples :\n• Classe les candidats par années d\'expérience\n• Trie les offres de la moins chère à la plus chère\n• Note chaque dossier sur 10 et justifie'
          : isCourrier
          ? 'Ex. : Demander à mon employeur une heure de pause par jour pendant ma grossesse, à partir du [date], comme le prévoit ma convention collective.'
          : undefined} />

      {/* Modèle — réglage avancé replié par défaut */}
      <button
        type="button"
        onClick={() => setShowModele(v => !v)}
        className="mt-3 flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-700"
      >
        <Settings2 size={13} />
        Modèle IA{' '}
        <span className="text-gray-400">
          {/* « Auto » = aucun modèle imposé → on affiche celui que le backend appliquera.
              Ne jamais afficher une valeur figée côté front : c'était le bug « mixtral ». */}
          ({model ? model.split(':')[0]
            // Courrier : « Auto » reste sur l'IA LOCALE, même en mode IA GECO (données personnelles).
            : isCourrier ? 'Auto : IA locale'
            : libelleAuto({ nom: infoModeles.defaut, internet: infoModeles.autoInternet }, { sep: ' : ', court: n => n.split(':')[0] })})
        </span>
        <ChevronDown size={13} className={clsx('transition-transform', showModele && 'rotate-180')} />
      </button>
      {showModele && <div className="mt-2"><ModelSelector {...infoModeles} /></div>}
      {isCourrier && model.startsWith('geco/') && (
        <p role="alert" className="mt-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md px-2.5 py-1.5">
          Modèle GECO choisi : ce courrier sera traité par l'IA GECO. Revenez sur « Auto » pour le garder en local.
        </p>
      )}
    </Step>
  )

  return (
    // Sur mobile : hauteur naturelle, la page défile. Sur lg+ : hauteur fixe, colonnes à
    // défilement interne (mise en page bureau conservée).
    <div className="flex flex-col gap-3 p-2 sm:p-3 lg:h-full lg:overflow-hidden">

      {/* Bascule : produire un rapport (guidé) ⇆ dialoguer librement avec l'IA */}
      <div className="flex rounded-lg border border-gray-200 p-0.5 bg-gray-50 text-sm self-start">
        {([
          { key: 'rapport', label: 'Rapport / document', Icon: FileText },
          { key: 'chat', label: 'Discuter avec l\'IA', Icon: MessageSquare },
        ] as const).map(({ key, label, Icon }) => (
          <button key={key} type="button" onClick={() => setPageMode(key)}
            className={clsx('flex items-center gap-1.5 px-3 py-1.5 rounded-md font-medium transition-colors',
              pageMode === key ? 'bg-white text-violet-700 shadow-sm' : 'text-gray-500 hover:text-gray-700')}>
            <Icon size={14} /> {label}
          </button>
        ))}
      </div>

      {pageMode === 'chat' ? (
        <div className="flex-1 min-h-0"><ChatPanel /></div>
      ) : (
      <>
      {/* Projet : commencer, reprendre, archiver — quelle que soit la tuile */}
      <ProjetBar onOuvert={mode => setOutputMode(mode as typeof outputMode)} />

      {/* ① Que veux-tu produire ? — barre pleine largeur */}
      <Step title="Que veux-tu produire ?" hint="Choisis la destination — la suite s'adapte." last>
        <OutputMode />
      </Step>

      {/* Corps : configuration + résultat — EMPILÉS sous lg, côte à côte au-delà. */}
      {outputMode === 'musique' ? <MusiquePanel /> : outputMode === 'video' ? <VideoPanel /> : (
      <div className="flex flex-col lg:flex-row gap-4 flex-1 min-h-0 lg:overflow-hidden">

        {/* ── Colonne config : parcours guidé ─────────────────── */}
        <section className="w-full lg:w-[460px] shrink-0 flex flex-col gap-3 lg:overflow-y-auto pr-1 pb-2">

        {isComparatif ? (
          <>
            {/* Même arborescence qu'ailleurs : on y coche les dossiers des candidats, puis on les
                répartit en groupes (avant, seule une recherche par nom sur 500 documents). */}
            {renderDocsStep()}

            {/* Documents cochés → créer un candidat (nommé d'après son dossier) ou en compléter un. */}
            <SelectionCandidat selectionIds={[...selectedIds]} groupes={groupes} onGroupes={setGroupes}
                               onRange={deselectAll} />

            {/* Documents du marché (CCTP, règlement) — ce que le marché EXIGE, avant ce que chacun OFFRE. */}
            <Step title="Documents du marché (facultatif)"
                  hint="CCTP, règlement de consultation… : Matothèque vérifie si chaque offre répond à leurs exigences.">
              <DocumentsMarche ids={documentsMarche} onChange={setDocumentsMarche} selectionIds={[...selectedIds]}
                               onAnalyser={analyserReference}
                               consignes={consignesReference} onConsignesChange={setConsignesReference} />
            </Step>

            {/* ② Candidats / Sociétés — AVANT les critères : l'IA en a besoin pour les proposer. */}
            <Step title="Candidats / Sociétés" hint="Un groupe de documents par élément à comparer (1 contrat = 1 groupe).">
              <GroupBuilder
                groupes={groupes}
                onChange={setGroupes}
                selectionIds={[...selectedIds]}
                onRepartir={repartirSelection}
              />
            </Step>

            {/* ③ Instructions — AVANT les critères : elles orientent ceux que l'IA propose, puis
                l'extraction, l'évaluation de chaque critère et la synthèse. */}
            {renderPromptStep()}

            {/* ④ Critères de comparaison — FACULTATIFS (IA, saisie ou template Excel) */}
            <Step title="Critères de comparaison" hint="Les colonnes du tableau. Rien à fournir : l'IA les déduit.">
              <CritereBuilder
                source={critereSource}
                onSourceChange={setCritereSource}
                colonnes={criteres}
                onColonnesChange={setCriteres}
                templateId={selectedTemplateId}
                onTemplateChange={setSelectedTemplateId}
                documentIds={groupes.flatMap(g => g.document_ids.slice(0, 2))}
                instructions={prompt}
                model={model}
                onGrilleCorrectionChange={setGrilleCorrection}
              />
            </Step>
          </>
        ) : (
          <>
            {/* Bandeau d'aide en mode « Tuto wiki » */}
            {isWiki && (
              <div className="rounded-lg bg-purple-50 border border-purple-100 p-3 text-xs text-purple-800 leading-relaxed">
                <strong>📖 Tuto wiki</strong> — décris ton tuto dans <strong>« Sujet / consignes »</strong>{' '}
                (les documents sont optionnels), puis <strong>Générer</strong>. Le résultat est éditable, et
                la <strong>publication sur le wiki reste manuelle</strong> (bouton « Publier sur le wiki »).
              </div>
            )}

            {/* Template DOCX (mode « remplir un template » uniquement) */}
            {isTemplate && (
              <Step title="Modèle à remplir" hint="Un fichier Word (.docx) à trous {{champ}} — ou une grille d'analyse Excel.">
                <TemplateUpload
                  selectedTemplateId={selectedTemplateId}
                  onSelect={setSelectedTemplateId}
                  onUtiliserGrille={passerEnComparatif}
                />
              </Step>
            )}

            {/* Courrier / mail : destinataire, objet, ton — puis ce qu'il doit dire, puis les documents. */}
            {isCourrier && (
              <Step title={genreCourrier === 'mail' ? 'Le mail' : 'Le courrier'}
                    hint="Rédigé par l'IA locale — rien n'est envoyé : vous relisez, puis copiez, exportez ou ouvrez votre messagerie.">
                <CourrierForm />
              </Step>
            )}

            {/* En wiki et en courrier : Sujet AVANT Documents. Sinon : Documents puis Instructions. */}
            {docsOptionnels ? (
              <>
                {renderPromptStep()}
                {renderDocsStep()}
              </>
            ) : (
              <>
                {renderDocsStep()}
                {renderPromptStep()}
              </>
            )}
          </>
        )}

        {/* Étape finale — Générer */}
        <Step title="Générer" accent last>
          {isComparatif ? (
            <button
              type="button"
              onClick={lancerComparaison}
              disabled={isComparing}
              className="w-full py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white font-semibold rounded-xl text-sm transition-colors"
            >
              {isComparing ? 'Analyse en cours…' : 'Générer le tableau comparatif'}
            </button>
          ) : isTemplate ? (
            <button
              type="button"
              onClick={remplirTemplate}
              disabled={isFilling || !selectedTemplateId || selectedIds.size === 0}
              className="w-full flex items-center justify-center gap-2 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-100 disabled:text-gray-400 text-white font-semibold rounded-xl text-sm transition-colors"
            >
              {isFilling ? <Loader2 size={15} className="animate-spin" /> : <FileType2 size={15} />}
              {isFilling ? 'Remplissage…'
                : !selectedTemplateId ? 'Choisissez un modèle .docx'
                : selectedIds.size === 0 ? 'Sélectionnez des documents'
                : `Remplir et télécharger (${selectedIds.size} doc${selectedIds.size > 1 ? 's' : ''})`}
            </button>
          ) : (
            <div className="flex flex-col gap-2">
              <GenerationEstimate modelEffectif={modelEffectif} tailleOctets={tailleModele} />
              <GenerateButton />
            </div>
          )}
        </Step>
        </section>

        {/* ── Colonne droite : panneau « Résultat » — hauteur minimale sur mobile (empilé). ── */}
        <div className="flex-1 min-w-0 flex min-h-[60vh] lg:min-h-0">
          <ResultPanel
            isComparatif={isComparatif}
            compareJobId={compareJobId}
            remplissageJobId={isTemplate ? fillJobId : null}
            onRemplissageTermine={remplissageTermine}
            onRemplissageEchec={remplissageEchoue}
            groupeNoms={groupes.map(g => g.nom)}
            onComparatifComplete={() => {
              if (compareJobId) rattacher('job', compareJobId, 'Tableau comparatif')
              setIsComparing(false)
              toast.success('Tableau comparatif prêt — choisissez le format à télécharger')
            }}
            onComparatifError={(msg) => {
              setIsComparing(false)
              setCompareJobId(null)
              toast.error(msg)
            }}
          />
        </div>

      </div>
      )}
      </>
      )}
    </div>
  )
}
