/**
 * Paramètres › Utilisateurs › Jetons › « Périmètre GED » d'un jeton — plan RAG ouvert aux applis, étape 2 (D2).
 * ==============================================================================================================
 * Ce qu'une autre appli (NetSight MATO…) peut LIRE de la GED par /api/rag avec ce jeton : des lieux (une source
 * entière ou un partage d'une source SMB), puis des catégories facultatives qui restreignent ces lieux. Rien de
 * coché = le jeton ne voit rien (refus par défaut). Les partages personnels (homes) sont signalés.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Save, ShieldAlert } from 'lucide-react'
import { authApi, type ChoixPerimetre, type PerimetreEntree, type PerimetreJeton as Perimetre } from '../../api'
import { useToast } from '../common/Toast'
import LoadingSpinner from '../common/LoadingSpinner'

function messageErreur(e: unknown): string {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : "L'enregistrement a échoué."
}

const cle = (e: PerimetreEntree) => `${e.type}:${e.valeur}`

/** Résumé lisible : « 2 partages, 1 catégorie » ou « rien d'ouvert ». */
export function resumePerimetre(p: Pick<Perimetre, 'resume' | 'vide'>): string {
  if (p.vide) return "rien d'ouvert"
  const parts: string[] = []
  const n = p.resume
  if (n.source) parts.push(`${n.source} source${n.source > 1 ? 's' : ''}`)
  if (n.partage) parts.push(`${n.partage} partage${n.partage > 1 ? 's' : ''}`)
  if (n.categorie) parts.push(`${n.categorie} catégorie${n.categorie > 1 ? 's' : ''}`)
  return parts.join(', ')
}

export default function PerimetreJeton({ jetonId, nom }: { jetonId: string; nom: string }) {
  const toast = useToast()
  const [choix, setChoix] = useState<ChoixPerimetre | null>(null)
  const [perimetre, setPerimetre] = useState<Perimetre | null>(null)
  const [coches, setCoches] = useState<Set<string>>(new Set())
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)

  const charger = useCallback(async () => {
    try {
      const [c, p] = await Promise.all([authApi.choixPerimetre(), authApi.perimetreJeton(jetonId)])
      setChoix(c)
      setPerimetre(p)
      setCoches(new Set(p.entrees.map(cle)))
      setErreur(null)
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [jetonId])

  useEffect(() => { void charger() }, [charger])

  const entrees = useMemo<PerimetreEntree[]>(() => Array.from(coches).map(k => {
    const i = k.indexOf(':')
    return { type: k.slice(0, i) as PerimetreEntree['type'], valeur: k.slice(i + 1) }
  }), [coches])
  const aucunLieu = !entrees.some(e => e.type !== 'categorie')
  const modifie = perimetre !== null && (coches.size !== perimetre.entrees.length || perimetre.entrees.some(e => !coches.has(cle(e))))

  const basculer = (e: PerimetreEntree) => {
    const k = cle(e)
    setCoches(prev => { const s = new Set(prev); if (s.has(k)) s.delete(k); else s.add(k); return s })
  }

  const enregistrer = async () => {
    setEnCours(true)
    try {
      const p = await authApi.remplacerPerimetreJeton(jetonId, entrees)
      setPerimetre(p)
      setCoches(new Set(p.entrees.map(cle)))
      toast.success(p.vide ? `Périmètre de « ${nom} » enregistré : rien d'ouvert.` : `Périmètre de « ${nom} » enregistré (${resumePerimetre(p)}).`)
    } catch (err) {
      toast.error(messageErreur(err))
    } finally {
      setEnCours(false)
    }
  }

  if (erreur) return <p role="alert" className="text-sm text-red-700">{erreur}</p>
  if (!choix || !perimetre) return <LoadingSpinner label="Chargement du périmètre…" />

  const sourcesSmb = choix.sources.filter(s => s.type === 'smb')
  return (
    <div className="rounded-lg border border-indigo-100 bg-indigo-50/40 p-3 space-y-3 text-sm" aria-label={`Périmètre GED du jeton ${nom}`}>
      <p className="text-xs text-gray-600">
        Ce que ce jeton peut <strong>lire de la GED</strong> par <code>/api/rag</code> : d'abord des <strong>lieux</strong>
        (une source entière, ou un partage), puis, si vous en cochez, des <strong>catégories</strong> qui restreignent ces
        lieux. <strong>Rien de coché = rien de visible.</strong> Les papiers personnels restent fermés : ne cochez pas
        les partages marqués « personnel ».
      </p>

      <fieldset className="space-y-1">
        <legend className="text-xs font-semibold text-gray-700">Lieux — sources entières</legend>
        {choix.sources.length === 0 && <p className="text-xs text-gray-500">Aucune source de la GED.</p>}
        {choix.sources.map(s => (
          <label key={s.id} className="flex items-center gap-2 text-xs">
            <input type="checkbox" checked={coches.has(`source:${s.id}`)} onChange={() => basculer({ type: 'source', valeur: s.id })} />
            <span>{s.libelle}</span>
            <span className="text-gray-400">{s.type === 'smb' ? `smb://${s.hote ?? '?'}${s.chemin_base ? '/' + s.chemin_base : ''}` : s.chemin_base}</span>
            {!s.actif && <span className="text-gray-400">(inactive)</span>}
          </label>
        ))}
      </fieldset>

      {sourcesSmb.map(s => {
        const partages = choix.partages.filter(p => p.source_id === s.id)
        if (partages.length === 0) return null
        return (
          <fieldset key={s.id} className="space-y-1">
            <legend className="text-xs font-semibold text-gray-700">Lieux — partages de {s.libelle}</legend>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-x-4 gap-y-1">
              {partages.map(p => (
                <label key={p.partage} className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={coches.has(`partage:${s.id}:${p.partage}`)}
                    onChange={() => basculer({ type: 'partage', valeur: `${s.id}:${p.partage}` })} />
                  <span className={p.personnel ? 'text-amber-800' : ''}>{p.partage}</span>
                  {p.personnel && <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 rounded-full bg-amber-100 text-amber-800"><ShieldAlert size={10} /> personnel</span>}
                  {!p.suivi && <span className="text-gray-400">(non suivi)</span>}
                </label>
              ))}
            </div>
          </fieldset>
        )
      })}

      <fieldset className="space-y-1">
        <legend className="text-xs font-semibold text-gray-700">Catégories (facultatif : vide = toutes, dans les lieux cochés)</legend>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-x-4 gap-y-1">
          {choix.categories.map(c => (
            <label key={c.categorie} className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={coches.has(`categorie:${c.categorie}`)}
                onChange={() => basculer({ type: 'categorie', valeur: c.categorie })} />
              <span>{c.categorie}</span>
              <span className="text-gray-400">{c.nb_documents}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="flex flex-wrap items-center gap-3">
        <button type="button" disabled={enCours || !modifie} onClick={() => void enregistrer()}
          className="inline-flex items-center gap-1 px-3 py-1.5 text-sm text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-50">
          <Save size={14} /> Enregistrer le périmètre
        </button>
        <span className="text-xs text-gray-600" role="status">
          {perimetre.vide
            ? <><strong>Rien d'ouvert</strong> : ce jeton ne voit rien de la GED.</>
            : <>Enregistré : {resumePerimetre(perimetre)}{perimetre.nb_documents !== null && <> · <strong>{perimetre.nb_documents}</strong> document{perimetre.nb_documents > 1 ? 's' : ''} visible{perimetre.nb_documents > 1 ? 's' : ''}</>}</>}
          {modifie && aucunLieu && <> — <span className="text-amber-800">aucun lieu coché : enregistrer fermera tout.</span></>}
        </span>
      </div>
    </div>
  )
}
