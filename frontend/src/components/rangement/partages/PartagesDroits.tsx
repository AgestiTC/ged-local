/**
 * Rangement › Partages & droits (docs/plan-rangement-partages-droits.md, étape 5) — l'ACTUEL (relevé NetSight) face à la
 * CIBLE (gabarit du 13/11, règles, IA locale, corrections), en quatre volets : Arborescence, Droits (matrice groupe ×
 * partage, membres), Lecteurs réseau, Écarts. Thomas valide, refuse ou corrige ligne par ligne. Rien n'est appliqué au
 * NAS : les sorties (feuille de route DSM, référence NetSight, scripts `net use`) viennent à l'étape 6.
 * « Proposer » enfile une tâche du worker (règles, puis l'IA locale — jamais GECO) : on la suit ici par relevé périodique.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, ExternalLink, ListChecks, Loader2, RefreshCw, Sparkles, Wand2 } from 'lucide-react'
import { clsx } from 'clsx'
import { authApi, extractApiError } from '../../../api'
import { netsightApi } from '../../../api/netsight'
import { partagesApi, type CiblePartages, type ReleveDonnees, type TachePartages, type Volet } from '../../../api/partages'
import { usePolling } from '../../../hooks/usePolling'
import { useAuthStore } from '../../../stores/authStore'
import { lienAideWiki } from '../../../utils/aideWiki'
import { confirmerTexte } from '../../common/Confirmation'
import { useToast } from '../../common/Toast'
import Arborescence from './Arborescence'
import Ecarts from './Ecarts'
import Lecteurs from './Lecteurs'
import MatriceDroits from './MatriceDroits'
import Sorties from './Sorties'
import { quand, type ActionsCible } from './commun'

// Titre EXACT de la page d'aide du wiki (texte source : docs/aide/rangement-partages.md, étape 7).
export const PAGE_AIDE_PARTAGES = 'Rangement › Partages & droits'

type VoletEcran = 'arborescence' | 'droits' | 'lecteurs' | 'ecarts' | 'sorties'
const VOLETS: [VoletEcran, string][] = [['arborescence', 'Arborescence'], ['droits', 'Droits'], ['lecteurs', 'Lecteurs réseau'], ['ecarts', 'Écarts'], ['sorties', 'Sorties']]
/** Les volets de la cible que « Tout valider ce volet » couvre, écran par écran. */
export const VOLETS_CIBLE: Record<VoletEcran, Volet[]> = { arborescence: ['partages', 'dossiers'], droits: ['groupes', 'droits'], lecteurs: ['lecteurs'], ecarts: [], sorties: [] }

/** Message après « Proposer » : lancé, ou déjà en file (rien n'est relancé en double). PURE. */
export function messageProposition(statut: string, ia: boolean): string {
  if (statut === 'deja_en_file') {
    return ia ? "Une proposition (règles + IA locale) attend déjà : c'est elle qui fera le travail, rien n'est relancé en double."
      : 'Un passage des règles attend déjà : rien n\'est relancé en double.'
  }
  return ia ? "Proposition lancée : les règles d'abord, puis l'IA locale. Les lignes apparaissent ici au fur et à mesure."
    : 'Règles lancées — sans IA, le résultat arrive tout de suite.'
}

/** Une phrase sur la dernière tâche terminée. PURE. */
export function resumeTache(t: TachePartages): string {
  const quoi = t.ia ? 'règles + IA locale' : 'règles seules'
  if (t.statut === 'failed') return `Dernière proposition (${quoi}, ${quand(t.completed_at)}) : échec — ${t.erreur ?? 'sans détail'}.`
  const r = t.resultat
  if (!r) return `Dernière proposition (${quoi}, ${quand(t.completed_at)}) : terminée.`
  const somme = (b: Record<string, { ajoutes: number; mis_a_jour: number; retires?: number }> | undefined, cle: 'ajoutes' | 'mis_a_jour' | 'retires') =>
    Object.values(b ?? {}).reduce((n, v) => n + (v[cle] ?? 0), 0)
  const regles = r.regles ? `règles : ${somme(r.regles, 'ajoutes')} ajoutée(s), ${somme(r.regles, 'mis_a_jour')} mise(s) à jour, ${somme(r.regles, 'retires')} retirée(s)` : ''
  const ia = r.ia ? ` ; IA : ${r.ia.retenues} retenue(s), ${r.ia.rejets.length} rejetée(s)` : ''
  const etat = r.statut === 'echec' ? 'échec' : r.statut === 'partiel' ? 'partielle' : 'terminée'
  return `Dernière proposition (${quoi}, ${quand(t.completed_at)}) : ${etat} — ${regles}${ia}${r.message ? `. ${r.message}` : '.'}`
}

export default function PartagesDroits() {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_PARTAGES)
  const [cible, setCible] = useState<CiblePartages | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [actuel, setActuel] = useState<ReleveDonnees | null>(null)
  const [personnes, setPersonnes] = useState<ReadonlyMap<string, string>>(new Map())
  // Lien direct : « /rangement?onglet=partages&volet=droits » ouvre le bon volet (lu une fois, au montage).
  const [params] = useSearchParams()
  const [volet, setVolet] = useState<VoletEcran>(() => {
    const v = params.get('volet')
    return VOLETS.some(([k]) => k === v) ? (v as VoletEcran) : 'arborescence'
  })
  const [occupe, setOccupe] = useState(false)
  const [reveil, setReveil] = useState(0)

  const charger = useCallback(async () => {
    try { setCible(await partagesApi.lire()); setErreur(null) }
    catch (err) { setErreur(extractApiError(err, 'Lecture de la cible impossible')) }
  }, [])
  const enCours = cible?.proposition.en_cours ?? null
  // 3 s pendant qu'une proposition tourne, 1 min au repos ; un clic sur « Proposer » réveille tout de suite.
  usePolling(charger, { intervalle: 3000, intervalleAuRepos: 60_000, actif: !!enCours, reveil })

  const releveId = cible?.releve?.id ?? null
  useEffect(() => {
    if (!releveId) { setActuel(null); return }
    let vivant = true
    partagesApi.releve(releveId).then(d => { if (vivant) setActuel(d) }).catch(() => { if (vivant) setActuel(null) })
    return () => { vivant = false }
  }, [releveId])
  useEffect(() => {
    // Les personnes connues de Matothèque, pour afficher « Tom — Thomas » en face d'un compte DSM. Facultatif.
    authApi.utilisateurs()
      .then(us => setPersonnes(new Map(us.filter(u => u.identifiant && u.nom).map(u => [u.identifiant as string, u.nom as string]))))
      .catch(() => undefined)
  }, [])

  const action = async (fn: () => Promise<unknown>, ok?: string) => {
    setOccupe(true)
    try { await fn(); if (ok) toast.success(ok); await charger() }
    catch (err) { toast.error(extractApiError(err, 'Action impossible')) }
    finally { setOccupe(false) }
  }
  const actions: ActionsCible = useMemo(() => ({
    occupe,
    decider: (v, id, s) => action(() => partagesApi.decider(v, id, s)),
    corriger: (v, id, champs) => action(() => partagesApi.corriger(v, id, champs), 'Corrigé et validé.'),
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [occupe])

  const proposer = (ia: boolean) => action(async () => {
    const r = await partagesApi.proposer(ia)
    toast.success(messageProposition(r.statut, ia))
    setReveil(n => n + 1)
  })
  const relever = () => action(async () => {
    const r = await netsightApi.relever()
    toast.success(r.nouveau ? 'Relevé NetSight enregistré.' : "Rien de nouveau : le NAS n'a pas changé depuis le dernier relevé.")
  })
  const gabarit = () => action(async () => {
    const r = await partagesApi.gabarit()
    const n = Object.values(r.bilan).reduce((s, b) => s + b.ajoutes, 0)
    toast.success(n ? `Gabarit du 13/11 chargé : ${n} proposition(s) ajoutée(s).` : 'Gabarit déjà en place : rien d\'ajouté, tes décisions sont intactes.')
  })
  const aValider = useMemo(() => {
    if (!cible) return 0
    const lignes: { statut: string }[] = VOLETS_CIBLE[volet].flatMap((v): { statut: string }[] => (v === 'dossiers' ? cible.partages.flatMap(p => p.dossiers) : cible[v]))
    return lignes.filter(l => l.statut === 'proposee').length
  }, [cible, volet])
  const validerTout = async () => {
    if (!cible || aValider === 0) return
    if (!await confirmerTexte(`Valider les ${aValider} propositions de ce volet ? Rien n'est appliqué au NAS : la cible validée servira aux sorties (feuille de route, référence NetSight, scripts).`, 'Tout valider')) return
    await action(async () => {
      let n = 0
      for (const v of VOLETS_CIBLE[volet]) n += (await partagesApi.validerTout(v)).validees
      toast.success(`${n} proposition(s) validée(s).`)
    })
  }
  const effacer = async () => {
    if (!cible) return
    const volets = VOLETS_CIBLE[volet]
    if (!await confirmerTexte(`Effacer les propositions encore ouvertes de ce volet (${volets.join(', ')}) ? Les lignes validées, refusées ou corrigées restent. « Proposer » ou le gabarit les remettront.`, 'Effacer')) return
    await action(async () => {
      let n = 0
      for (const v of volets) n += (await partagesApi.remiseAZero(v)).effacees
      toast.success(`${n} proposition(s) effacée(s).`)
    })
  }

  if (!cible) {
    return erreur
      ? <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-3">{erreur}{' '}
          <button type="button" onClick={() => void charger()} className="underline">Réessayer</button></div>
      : <div className="text-center text-gray-500 py-16"><Loader2 size={28} className="animate-spin mx-auto" /></div>
  }
  const r = cible.releve
  const vide = cible.partages.length + cible.groupes.length + cible.droits.length + cible.lecteurs.length === 0
  const derniere = cible.proposition.derniere
  const second = 'flex items-center gap-1 text-sm px-3 py-1.5 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50'

  return (
    <div className="space-y-4">
      <div className="text-sm text-gray-600 space-y-1">
        <p>
          L'<strong>actuel</strong> vient de NetSight (comptes, groupes, droits des partages) ; la <strong>cible</strong> part du plan du 13/11,
          puis des règles et de l'IA locale. Tu valides, refuses ou corriges ligne par ligne. Rien n'est appliqué au NAS d'ici : le
          volet <strong>Sorties</strong> donne la feuille de route DSM, la référence NetSight et les scripts des lecteurs, à appliquer soi-même.
          {aide && <> <a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Comment ça marche ?</a></>}
          {cible.netsight && <>
            {' '}<a href={cible.netsight.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-blue-600 underline"
              title={`Dans NetSight : ${cible.netsight.chemin}`}>
              Conseils d'autorisations des dossiers dans NetSight <ExternalLink size={12} aria-hidden="true" /></a>
          </>}
        </p>
        {r ? (
          <p className="text-xs">
            Relevé NetSight : {r.site_nom ?? 'site'}{r.hostname ? ` (${r.hostname})` : ''}, {r.source === 'import' ? 'fichier déposé' : 'lu dans NetSight'} le {quand(r.recu_le)}
            {r.actif ? <> · {r.nb_comptes ?? '?'} comptes · {r.nb_groupes ?? '?'} groupes · {r.nb_partages} partages
              {r.nb_alertes !== null && <> · <span className={r.nb_alertes ? 'text-amber-700' : 'text-emerald-700'}>{r.nb_alertes} alerte{r.nb_alertes > 1 ? 's' : ''} au diagnostic NetSight</span></>}</>
              : <span className="text-amber-700"> · {r.raison ?? 'le module « comptes et droits » n\'est pas actif sur le proxy'}</span>}
          </p>
        ) : (
          <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
            Aucun relevé NetSight : « Proposer » n'a rien à lire. Règle la connexion dans Paramètres › Intégrations › NetSight (MATO),
            puis « Relever (NetSight) » ici — ou dépose un relevé JSON là-bas. Le gabarit du 13/11 se charge sans relevé.
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => void relever()} disabled={occupe} className={second} title="Lit NetSight maintenant et garde le relevé (rien n'est écrit dans NetSight ni dans DSM)">
          <Download size={15} /> Relever (NetSight)</button>
        <button type="button" onClick={() => void proposer(true)} disabled={occupe || !r || !!enCours}
          title={r ? "Les règles R1–R7 sur le relevé, puis l'IA locale (jamais GECO)" : "Il faut d'abord un relevé NetSight"}
          className="flex items-center gap-1 text-sm px-3 py-1.5 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50">
          <Sparkles size={15} /> Proposer (règles + IA locale)</button>
        <button type="button" onClick={() => void proposer(false)} disabled={occupe || !r || !!enCours} className={second}
          title="Les règles seules, sans carte graphique : tout de suite">Règles seules</button>
        <button type="button" onClick={() => void gabarit()} disabled={occupe}
          className={clsx(vide ? 'flex items-center gap-1 text-sm px-3 py-1.5 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50' : second)}
          title="Le plan du 13/11 (groupes, matrice, correspondance des partages, lecteurs) comme point de départ ; rejouable, tes décisions restent">
          <Wand2 size={15} /> {vide ? 'Charger le gabarit du 13/11' : 'Recharger le gabarit'}</button>
        <button type="button" onClick={() => void charger()} aria-label="Actualiser" className="px-2 py-1.5 border border-gray-300 rounded hover:bg-gray-50"><RefreshCw size={15} /></button>
      </div>

      {enCours && (
        <div className="border border-blue-200 bg-blue-50/50 rounded-lg p-3 text-sm space-y-1" role="status">
          <div className="flex items-center gap-2"><Loader2 size={14} className="animate-spin text-blue-600" />
            <span>Proposition en cours ({enCours.ia ? 'règles + IA locale' : 'règles seules'}){enCours.message ? ` — ${enCours.message}` : enCours.statut === 'pending' ? ' — en attente du worker' : ''}</span></div>
          {enCours.progress !== null && <div className="h-1.5 bg-blue-100 rounded overflow-hidden"><div className="h-full bg-blue-600" style={{ width: `${Math.round(enCours.progress)}%` }} /></div>}
        </div>
      )}
      {!enCours && derniere && <p className={clsx('text-xs', derniere.statut === 'failed' || derniere.resultat?.statut === 'echec' ? 'text-red-700' : derniere.resultat?.statut === 'partiel' ? 'text-amber-700' : 'text-gray-500')}>{resumeTache(derniere)}</p>}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-600">
        <span><span className="inline-block w-2.5 h-2.5 rounded-sm border-2 border-dashed border-blue-400 align-middle mr-1" />À décider : <strong>{cible.compte.proposee}</strong></span>
        <span><span className="inline-block w-2.5 h-2.5 rounded-sm bg-green-600 align-middle mr-1" />Validées : <strong>{cible.compte.validee}</strong></span>
        <span><span className="inline-block w-2.5 h-2.5 rounded-sm bg-gray-300 align-middle mr-1" />Refusées : <strong>{cible.compte.refusee}</strong></span>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-gray-200">
        <div className="flex flex-wrap gap-1" role="tablist" aria-label="Volets">
          {VOLETS.map(([k, libelle]) => (
            <button key={k} type="button" role="tab" aria-selected={volet === k} onClick={() => setVolet(k)}
              className={clsx('px-3 py-1.5 text-sm border-b-2 -mb-px', volet === k ? 'border-blue-600 text-blue-700 font-medium' : 'border-transparent text-gray-500 hover:text-gray-700')}>
              {libelle}
            </button>
          ))}
        </div>
        {VOLETS_CIBLE[volet].length > 0 && (
          <div className="flex items-center gap-2 pb-1">
            <button type="button" disabled={occupe || aValider === 0} onClick={() => void validerTout()}
              className="flex items-center gap-1 text-xs px-2.5 py-1 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50">
              <ListChecks size={13} /> Tout valider ce volet ({aValider})</button>
            <button type="button" disabled={occupe || aValider === 0} onClick={() => void effacer()}
              className="text-xs text-gray-500 hover:underline disabled:opacity-50">Effacer les propositions</button>
          </div>
        )}
      </div>

      {volet === 'arborescence' && <Arborescence partages={cible.partages} actuel={actuel} personnes={personnes} actions={actions} />}
      {volet === 'droits' && <MatriceDroits partages={cible.partages} groupes={cible.groupes} droits={cible.droits} personnes={personnes} actions={actions} />}
      {volet === 'lecteurs' && <Lecteurs lecteurs={cible.lecteurs} personnes={personnes} actions={actions} />}
      {volet === 'ecarts' && <Ecarts cible={cible} actuel={actuel} />}
      {volet === 'sorties' && <Sorties cible={cible} personnes={personnes} />}
    </div>
  )
}
