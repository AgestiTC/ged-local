/**
 * Rangement › Plan de classement — encart « Livres audio » (plan docs/plan-livres-audio.md, 09/12/2026).
 * Les livres lus d'après le nom de leurs dossiers (l'IA locale relit la nuit les cas douteux), regroupés par auteur,
 * et les copies identiques. « Accepter » les envoie dans « Ranger ce qui est validé », dessous ; rien ne bouge avant
 * un lot, rien n'est effacé : une copie va dans « _Copies musique ». Les recueils (radio, conférences) et les
 * archives restent où ils sont.
 */
import { useEffect, useMemo, useState } from 'react'
import { BookAudio, Check, ChevronDown, ChevronRight, EyeOff, ListOrdered, Loader2, Pencil, RefreshCw, RotateCw, Undo2, X } from 'lucide-react'
import { extractApiError } from '../../api'
import { livresApi, type CorrectionLivre, type EtatLivres, type LigneLivre } from '../../api/inventaire'
import { tailleLisible } from '../../utils/formatInventaire'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'

const GROUPES_PAR_PAGE = 30

export interface GroupeAuteur { auteur: string; livres: LigneLivre[]; pistes: number }

const comparer = (a: string, b: string) => a.localeCompare(b, 'fr', { sensitivity: 'base', numeric: true })

/** Les livres, par auteur, puis par cycle, tome et titre ; filtrés (texte, cas douteux seulement). PURE. */
export function parAuteur(lignes: LigneLivre[], filtre = '', douteuxSeuls = false): GroupeAuteur[] {
  const f = filtre.trim().toLocaleLowerCase('fr')
  const m = new Map<string, LigneLivre[]>()
  for (const l of lignes) {
    if (douteuxSeuls && !l.douteux) continue
    if (f && !`${l.auteur} ${l.titre} ${l.cycle} ${l.chemin}`.toLocaleLowerCase('fr').includes(f)) continue
    m.set(l.auteur, [...(m.get(l.auteur) ?? []), l])
  }
  return [...m.entries()]
    .sort(([a], [b]) => comparer(a, b))
    .map(([auteur, livres]) => ({
      auteur,
      livres: [...livres].sort((a, b) => comparer(a.cycle, b.cycle) || (a.numero ?? 0) - (b.numero ?? 0) || comparer(a.titre, b.titre)),
      pistes: livres.reduce((s, l) => s + l.nb_pistes, 0),
    }))
}

/** « Le Seigneur des anneaux, tome 2 — Les Deux Tours » : le titre tel qu'il sera rangé. PURE. */
export function intitule(l: Pick<LigneLivre, 'titre' | 'cycle' | 'numero'>): string {
  if (!l.cycle) return l.titre
  return `${l.cycle}${l.numero ? `, tome ${l.numero}` : ''} — ${l.titre}`
}

/** Ce que disent les dernières recherches ; null s'il n'y a rien à dire. PURE. */
export function bandeauLivres({ plan_livres: r, plan_livres_ia: ia, plan_livres_numeros: n }: EtatLivres['derniers']): string | null {
  if (r?.statut === 'pending' || r?.statut === 'running') return 'Recherche en cours… Actualise dans un instant.'
  if (r?.statut === 'failed') return 'La dernière recherche a échoué : voir « Tâches ».'
  const morceaux: string[] = []
  if (r?.resultat.message) morceaux.push(`${r.resultat.message}.`)
  if (r?.resultat.en_place) morceaux.push(`${r.resultat.en_place} livre(s) déjà à leur place.`)
  if (r?.resultat.recueils) morceaux.push(`${r.resultat.recueils} piste(s) de recueils (radio, conférences…) restent où elles sont.`)
  if (r?.resultat.vrac) morceaux.push(`${r.resultat.vrac} piste(s) sans livre reconnaissable restent où elles sont.`)
  if (ia?.statut === 'pending') morceaux.push('L’IA relira cette nuit les cas douteux et l’orthographe des auteurs.')
  else if (ia?.statut === 'running') morceaux.push('L’IA relit les cas douteux…')
  else if (ia?.resultat.message) morceaux.push(`IA : ${ia.resultat.message}.`)
  if (n?.statut === 'pending' || n?.statut === 'running') morceaux.push('Numérotation des pistes en cours…')
  else if (n?.resultat.message) morceaux.push(`Numérotation : ${n.resultat.message}${n.resultat.ambigus ? ` (${n.resultat.ambigus} dossier(s) à l’ordre incertain laissés tels quels)` : ''}.`)
  return morceaux.length ? morceaux.join(' ') : null
}

const pluriel = (n: number, mot: string) => `${n.toLocaleString('fr-FR')} ${mot}${n > 1 ? 's' : ''}`
const bouton = 'flex items-center gap-1 text-xs px-2 py-1 rounded disabled:opacity-50'
const neutre = `${bouton} border border-gray-300 hover:bg-gray-50`
const vert = `${bouton} bg-green-600 text-white hover:bg-green-700`

function Correction({ ligne, annuler, enregistrer }: {
  ligne: LigneLivre; annuler: () => void; enregistrer: (c: CorrectionLivre) => void
}) {
  const [auteur, setAuteur] = useState(ligne.auteur)
  const [titre, setTitre] = useState(ligne.titre)
  const [cycle, setCycle] = useState(ligne.cycle)
  const [tome, setTome] = useState(ligne.numero?.toString() ?? '')
  const champ = 'border border-gray-300 rounded px-1.5 py-1 text-xs disabled:bg-gray-100'
  const valide = auteur.trim() !== '' && titre.trim() !== '' && (tome === '' || /^[1-9]\d?$/.test(tome))
  return (
    <form className="flex flex-wrap items-center gap-2 pt-1"
      onSubmit={e => {
        e.preventDefault()
        if (valide) enregistrer({ auteur: auteur.trim(), titre: titre.trim(), cycle: cycle.trim(), numero: cycle.trim() && tome ? Number(tome) : null })
      }}>
      <input aria-label="Auteur" placeholder="Auteur" value={auteur} onChange={e => setAuteur(e.target.value)} className={champ} />
      <input aria-label="Titre" placeholder="Titre" value={titre} onChange={e => setTitre(e.target.value)} className={champ} />
      <input aria-label="Cycle" placeholder="Cycle (facultatif)" value={cycle} onChange={e => setCycle(e.target.value)} className={champ} />
      <input aria-label="Tome" placeholder="Tome" inputMode="numeric" value={tome} disabled={!cycle.trim()} onChange={e => setTome(e.target.value)} className={`${champ} w-14`} />
      <button type="submit" disabled={!valide} className={vert}><Check size={13} /> Enregistrer</button>
      <button type="button" onClick={annuler} className={neutre}><X size={13} /> Annuler</button>
    </form>
  )
}

export default function LivresAudio({ emplacementId, apresChangement }: { emplacementId: number; apresChangement: () => void }) {
  const toast = useToast()
  const [etat, setEtat] = useState<EtatLivres | null>(null)
  const [occupe, setOccupe] = useState(false)
  const [ouverts, setOuverts] = useState<Set<string>>(new Set())
  const [filtre, setFiltre] = useState('')
  const [douteuxSeuls, setDouteuxSeuls] = useState(false)
  const [visibles, setVisibles] = useState(GROUPES_PAR_PAGE)
  const [corrige, setCorrige] = useState<number | null>(null)
  const [voirDecides, setVoirDecides] = useState(false)

  const charger = async () => {
    try { setEtat(await livresApi.lister(emplacementId)) }
    catch (err) { toast.error(extractApiError(err, 'Lecture des livres audio impossible')) }
  }
  useEffect(() => {
    let actuel = true   // changer d'emplacement ne doit pas afficher la réponse du précédent
    setEtat(null); setCorrige(null); setOuverts(new Set()); setFiltre(''); setDouteuxSeuls(false)
    livresApi.lister(emplacementId).then(e => { if (actuel) setEtat(e) })
      .catch(err => { if (actuel) toast.error(extractApiError(err, 'Lecture des livres audio impossible')) })
    return () => { actuel = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [emplacementId])
  useEffect(() => setVisibles(GROUPES_PAR_PAGE), [filtre, douteuxSeuls, emplacementId])

  const lignes = useMemo(() => etat?.lignes ?? [], [etat])
  const livres = useMemo(() => lignes.filter(l => l.type === 'livre' && l.statut === 'proposee'), [lignes])
  const copies = useMemo(() => lignes.filter(l => l.type === 'livre_copie' && l.statut === 'proposee'), [lignes])
  const decides = useMemo(() => lignes.filter(l => l.statut !== 'proposee'), [lignes])
  const groupes = useMemo(() => parAuteur(livres, filtre, douteuxSeuls), [livres, filtre, douteuxSeuls])
  const nbDouteux = useMemo(() => livres.filter(l => l.douteux).length, [livres])

  if (!etat?.concerne) return null

  const faire = async (fn: () => Promise<string | void>) => {
    setOccupe(true)
    try { const m = await fn(); if (m) toast.success(m); await charger(); apresChangement() }
    catch (err) { toast.error(extractApiError(err, 'Action impossible')) }
    finally { setOccupe(false) }
  }

  const accepter = async (choix: LigneLivre[], quoi: string) => {
    if (choix.length > 1 && !await confirmerTexte(
      `Accepter ${quoi} ? Rien ne bouge encore : l'aperçu et le rangement se font dans « Ranger ce qui est validé », et un lot s'annule d'un clic.`,
      'Accepter')) return
    await faire(async () => {
      const r = await livresApi.accepter(emplacementId, choix.map(l => l.id))
      return `${pluriel(r.acceptees, 'proposition')} à ranger, dans « Ranger ce qui est validé » ci-dessous.`
        + (r.introuvables ? ` ${r.introuvables} introuvable(s) depuis le dernier scan.` : '')
        + (r.deja_decides ? ` ${r.deja_decides} déjà décidée(s) ailleurs.` : '')
    })
  }
  const ignorer = (choix: LigneLivre[]) => void faire(async () => {
    await livresApi.ignorer(emplacementId, choix.map(l => l.id))
    return 'Ce ne sera plus proposé.'
  })
  const basculer = (a: string) => setOuverts(o => { const n = new Set(o); if (n.has(a)) n.delete(a); else n.add(a); return n })

  const bandeau = bandeauLivres(etat.derniers)
  const trouves = groupes.flatMap(g => g.livres)
  const pistesDe = (ls: LigneLivre[]) => ls.reduce((s, l) => s + l.nb_pistes, 0)

  return (
    <section className="border border-gray-200 rounded-lg p-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><BookAudio size={16} /> Livres audio</h2>
        <div className="flex flex-wrap gap-1.5">
          <button type="button" disabled={occupe} onClick={() => { void charger(); apresChangement() }} className={neutre}><RotateCw size={13} /> Actualiser</button>
          <button type="button" disabled={occupe} className={neutre} onClick={() => void faire(async () => {
            const r = await livresApi.chercher(emplacementId)
            return r.statut === 'deja_en_file' ? 'Une recherche est déjà en file.' : 'Recherche lancée.'
          })}>{occupe ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} Chercher</button>
          <button type="button" disabled={occupe} className={neutre}
            title="Une fois des livres rangés : propose de renommer leurs pistes 001, 002… dans l’ordre d’écoute"
            onClick={() => void faire(async () => {
              const r = await livresApi.numeroter(emplacementId)
              return r.statut === 'deja_en_file' ? 'Une numérotation est déjà en file.'
                : 'Numérotation demandée. Actualise dans un instant : les renommages s’affichent au-dessus.'
            })}><ListOrdered size={13} /> Numéroter les pistes</button>
        </div>
      </div>
      <p className="text-xs text-gray-500">
        Ranger chaque livre dans « Livres Audio / Auteur / Titre », ses CD dans « CD 1 », « CD 2 »…, d’après le nom de
        ses dossiers. Les recueils et les archives restent où ils sont. Rien ne bouge avant un lot, rien n’est effacé.</p>
      {bandeau && <p className="text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded px-2 py-1">{bandeau}</p>}
      {lignes.length === 0 && !bandeau && <p className="text-xs text-gray-500">Rien pour l’instant : lance une recherche.</p>}

      {copies.length > 0 && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">Copies identiques</span>
            <span className="text-xs text-gray-600">{pluriel(pistesDe(copies), 'piste')}, {tailleLisible(copies.reduce((s, l) => s + l.taille, 0))}</span>
            <button type="button" disabled={occupe} className={`${vert} ml-auto`}
              onClick={() => void accepter(copies, `la mise de côté de ${pluriel(pistesDe(copies), 'piste')} en double`)}><Check size={13} /> Tout mettre de côté</button>
          </div>
          <ul className="divide-y divide-gray-100 border border-gray-100 rounded">
            {copies.map(l => (
              <li key={l.id} className="flex flex-wrap items-center gap-2 px-2 py-1 text-xs min-w-0">
                <span className="font-mono truncate min-w-0 flex-1" title={l.chemin}>{l.chemin}</span>
                <span className="text-gray-500">{pluriel(l.nb_pistes, 'piste')}{l.fichiers ? ' du dossier' : ', dossier entier'} · {tailleLisible(l.taille)}</span>
                <button type="button" disabled={occupe} onClick={() => void accepter([l], '')} className={vert}><Check size={13} /> Mettre de côté</button>
                <button type="button" disabled={occupe} onClick={() => ignorer([l])} className={neutre}><EyeOff size={13} /> Ignorer</button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {livres.length > 0 && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">Livres</span>
            <span className="text-xs text-gray-600">{pluriel(trouves.length, 'livre')}, {pluriel(groupes.length, 'auteur')}, {pluriel(pistesDe(trouves), 'piste')}</span>
            <input type="search" value={filtre} onChange={e => setFiltre(e.target.value)} placeholder="Auteur, titre, dossier…" aria-label="Filtrer les livres"
              className="border border-gray-300 rounded px-2 py-1 text-xs w-52 max-w-full" />
            {nbDouteux > 0 && <label className="flex items-center gap-1 text-xs">
              <input type="checkbox" checked={douteuxSeuls} onChange={e => setDouteuxSeuls(e.target.checked)} /> Seulement les {nbDouteux} à vérifier</label>}
            <button type="button" disabled={occupe || trouves.length === 0} className={`${vert} ml-auto`}
              onClick={() => void accepter(trouves, pluriel(trouves.length, 'livre'))}><Check size={13} /> Tout accepter{filtre.trim() || douteuxSeuls ? ' (filtre)' : ''}</button>
          </div>
          {groupes.length === 0 && <p className="text-xs text-gray-500">Aucun livre ne correspond.</p>}
          <ul className="divide-y divide-gray-100 border border-gray-100 rounded">
            {groupes.slice(0, visibles).map(g => {
              const ouvert = ouverts.has(g.auteur)
              return (
                <li key={g.auteur} className="px-2 py-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button" onClick={() => basculer(g.auteur)} aria-expanded={ouvert} className="flex items-center gap-1 text-sm text-left hover:underline">
                      {ouvert ? <ChevronDown size={15} /> : <ChevronRight size={15} />}{g.auteur}</button>
                    <span className="text-xs text-gray-500">{pluriel(g.livres.length, 'livre')} · {pluriel(g.pistes, 'piste')}</span>
                    <button type="button" disabled={occupe} aria-label={`Accepter ${g.auteur}`} className={`${vert} ml-auto`}
                      onClick={() => void accepter(g.livres, `${pluriel(g.livres.length, 'livre')} de « ${g.auteur} »`)}><Check size={13} /> Accepter</button>
                  </div>
                  {ouvert && (
                    <ul className="pl-5 py-1 space-y-2">
                      {g.livres.map(l => (
                        <li key={l.id} className="text-xs min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium">{intitule(l)}</span>
                            <span className="text-gray-500">{pluriel(l.nb_pistes, 'piste')}{l.disques.length > 1 ? ` · ${l.disques.length} CD` : ''}</span>
                            {l.douteux && !l.corrige && <span title={l.raison ?? undefined} className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800">à vérifier</span>}
                            {l.source === 'ia' && !l.corrige && <span title={l.raison ?? undefined} className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700">
                              IA{l.confiance != null ? ` · ${Math.round(l.confiance * 100)} %` : ''}</span>}
                            <span className="ml-auto flex gap-1.5">
                              <button type="button" disabled={occupe} onClick={() => setCorrige(c => c === l.id ? null : l.id)} className={neutre}><Pencil size={13} /> Corriger</button>
                              <button type="button" disabled={occupe} onClick={() => ignorer([l])} className={neutre}><EyeOff size={13} /> Ignorer</button>
                              <button type="button" disabled={occupe} aria-label={`Accepter le livre ${l.titre}`} onClick={() => void accepter([l], '')} className={vert}><Check size={13} /> Accepter</button>
                            </span>
                          </div>
                          {l.disques.map(d => (
                            <p key={d.chemin} className="font-mono text-gray-500 break-all">
                              {d.chemin}{d.fichiers ? ` (${pluriel(d.fichiers.length, 'fichier')})` : ''}{d.disque ? ` → ${d.disque}` : ''}</p>
                          ))}
                          <p className="font-mono text-green-800 break-all">→ {l.destination}</p>
                          {corrige === l.id && <Correction ligne={l} annuler={() => setCorrige(null)} enregistrer={c => void faire(async () => {
                            await livresApi.corriger(emplacementId, l.id, c); setCorrige(null); return 'Corrigé.'
                          })} />}
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              )
            })}
          </ul>
          {groupes.length > visibles && <button type="button" onClick={() => setVisibles(v => v + GROUPES_PAR_PAGE)} className={neutre}>
            Voir plus ({groupes.length - visibles} auteurs)</button>}
        </div>
      )}

      {decides.length > 0 && (
        <div className="text-xs text-gray-500">
          <button type="button" onClick={() => setVoirDecides(v => !v)} aria-expanded={voirDecides} className="hover:underline">
            {voirDecides ? 'Masquer' : 'Voir'} les {decides.filter(l => l.statut === 'acceptee').length} accepté(s) et {decides.filter(l => l.statut === 'ignoree').length} ignoré(s)</button>
          {voirDecides && (
            <ul className="mt-1 space-y-1 max-h-72 overflow-auto">
              {decides.map(l => (
                <li key={l.id} className="flex items-center gap-2 min-w-0">
                  <span>{l.statut === 'acceptee' ? 'accepté' : 'ignoré'}</span>
                  <span className="font-mono truncate min-w-0" title={l.chemin}>{l.type === 'livre' ? l.destination : l.chemin}</span>
                  <button type="button" disabled={occupe} className={neutre} onClick={() => void faire(async () => {
                    const r = await livresApi.reprendre(emplacementId, [l.id])
                    return r.reprises ? 'De nouveau à décider.' : 'Déjà rangé : annule plutôt le lot, ci-dessous.'
                  })}><Undo2 size={12} /> Reprendre</button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
