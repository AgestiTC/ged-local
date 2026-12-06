/**
 * Rangement › Plan de classement — encart « Musique » (plan docs/plan-rangement-musique.md, 06/12/2026).
 * Les albums reconnus par Plex ou leurs étiquettes (ou leur nom de dossier, ou l'IA locale la nuit), regroupés par
 * artiste, et les copies identiques. « Accepter » les envoie dans « Ranger ce qui est validé », dessous ;
 * rien ne bouge avant un lot, et rien n'est effacé : une copie va dans « _Copies musique ».
 */
import { useEffect, useMemo, useState } from 'react'
import { Check, ChevronDown, ChevronRight, EyeOff, Loader2, Music, Pencil, RefreshCw, RotateCw, Undo2, X } from 'lucide-react'
import { extractApiError } from '../../api'
import { musiqueApi, planApi, type EtatMusique, type LigneMusique } from '../../api/inventaire'
import { tailleLisible } from '../../utils/formatInventaire'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'

export const COMPILATIONS = 'Compilations'
const GROUPES_PAR_PAGE = 30

export interface GroupeArtiste { artiste: string; albums: LigneMusique[]; pistes: number }

/** Les albums, par artiste (compilations à la fin), filtrés. PURE. */
export function parArtiste(lignes: LigneMusique[], filtre = ''): GroupeArtiste[] {
  const f = filtre.trim().toLocaleLowerCase('fr')
  const m = new Map<string, LigneMusique[]>()
  for (const l of lignes) {
    if (f && !`${l.artiste} ${l.album} ${l.chemin}`.toLocaleLowerCase('fr').includes(f)) continue
    const a = l.compilation ? COMPILATIONS : l.artiste
    m.set(a, [...(m.get(a) ?? []), l])
  }
  return [...m.entries()]
    .sort(([a], [b]) => Number(a === COMPILATIONS) - Number(b === COMPILATIONS) || a.localeCompare(b, 'fr', { sensitivity: 'base', numeric: true }))
    .map(([artiste, albums]) => ({ artiste, albums, pistes: albums.reduce((s, l) => s + l.nb_pistes, 0) }))
}

/** Ce que disent les dernières recherches ; null s'il n'y a rien à dire. PURE. */
export function bandeauMusique({ plan_musique: r, plan_musique_ia: ia }: EtatMusique['derniers']): string | null {
  if (r?.statut === 'pending' || r?.statut === 'running') return 'Recherche en cours… Actualise dans un instant.'
  if (r?.statut === 'failed') return 'La dernière recherche a échoué : voir « Tâches ».'
  const morceaux: string[] = []
  if (r?.resultat.message) morceaux.push(`${r.resultat.message}.`)
  if (r?.resultat.vrac) morceaux.push(`${r.resultat.vrac} piste(s) isolée(s) restent où elles sont.`)
  if (r?.resultat.personnelles) morceaux.push(`${r.resultat.personnelles} piste(s) de tes dossiers personnels ne sont pas touchées.`)
  if (ia?.statut === 'pending') morceaux.push('L’IA cherchera cette nuit les dossiers sans étiquettes.')
  else if (ia?.statut === 'running') morceaux.push('L’IA cherche les dossiers sans étiquettes…')
  else if (ia?.resultat.message) morceaux.push(`IA : ${ia.resultat.message}.`)
  return morceaux.length ? morceaux.join(' ') : null
}

const pluriel = (n: number, mot: string) => `${n.toLocaleString('fr-FR')} ${mot}${n > 1 ? 's' : ''}`
const bouton = 'flex items-center gap-1 text-xs px-2 py-1 rounded disabled:opacity-50'
const neutre = `${bouton} border border-gray-300 hover:bg-gray-50`
const vert = `${bouton} bg-green-600 text-white hover:bg-green-700`

function Correction({ ligne, annuler, enregistrer }: {
  ligne: LigneMusique; annuler: () => void
  enregistrer: (c: { artiste: string; album: string; annee: number | null; compilation: boolean }) => void
}) {
  const [artiste, setArtiste] = useState(ligne.artiste)
  const [album, setAlbum] = useState(ligne.album)
  const [annee, setAnnee] = useState(ligne.annee?.toString() ?? '')
  const [compilation, setCompilation] = useState(ligne.compilation)
  const champ = 'border border-gray-300 rounded px-1.5 py-1 text-xs disabled:bg-gray-100'
  const valide = album.trim() !== '' && (compilation || artiste.trim() !== '') && (annee === '' || /^(19|20)\d{2}$/.test(annee))
  return (
    <form className="flex flex-wrap items-center gap-2 pt-1"
      onSubmit={e => { e.preventDefault(); if (valide) enregistrer({ artiste: artiste.trim(), album: album.trim(), annee: annee ? Number(annee) : null, compilation }) }}>
      <input aria-label="Artiste" placeholder="Artiste" value={artiste} disabled={compilation} onChange={e => setArtiste(e.target.value)} className={champ} />
      <input aria-label="Album" placeholder="Album" value={album} onChange={e => setAlbum(e.target.value)} className={champ} />
      <input aria-label="Année" placeholder="Année" inputMode="numeric" value={annee} onChange={e => setAnnee(e.target.value)} className={`${champ} w-16`} />
      <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={compilation} onChange={e => setCompilation(e.target.checked)} /> Compilation</label>
      <button type="submit" disabled={!valide} className={vert}><Check size={13} /> Enregistrer</button>
      <button type="button" onClick={annuler} className={neutre}><X size={13} /> Annuler</button>
    </form>
  )
}

export default function MusiqueAlbums({ emplacementId, apresChangement }: { emplacementId: number; apresChangement: () => void }) {
  const toast = useToast()
  const [etat, setEtat] = useState<EtatMusique | null>(null)
  const [occupe, setOccupe] = useState(false)
  const [ouverts, setOuverts] = useState<Set<string>>(new Set())
  const [filtre, setFiltre] = useState('')
  const [visibles, setVisibles] = useState(GROUPES_PAR_PAGE)
  const [corrige, setCorrige] = useState<number | null>(null)
  const [voirDecides, setVoirDecides] = useState(false)

  const charger = async () => {
    try { setEtat(await musiqueApi.lister(emplacementId)) }
    catch (err) { toast.error(extractApiError(err, 'Lecture de la musique impossible')) }
  }
  useEffect(() => {
    let actuel = true   // changer d'emplacement ne doit pas afficher la réponse du précédent
    setEtat(null); setCorrige(null); setOuverts(new Set()); setFiltre('')
    musiqueApi.lister(emplacementId).then(e => { if (actuel) setEtat(e) })
      .catch(err => { if (actuel) toast.error(extractApiError(err, 'Lecture de la musique impossible')) })
    return () => { actuel = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [emplacementId])
  useEffect(() => setVisibles(GROUPES_PAR_PAGE), [filtre, emplacementId])

  const lignes = useMemo(() => etat?.lignes ?? [], [etat])
  const albums = useMemo(() => lignes.filter(l => l.type === 'album' && l.statut === 'proposee'), [lignes])
  const copies = useMemo(() => lignes.filter(l => l.type === 'copie' && l.statut === 'proposee'), [lignes])
  const decides = useMemo(() => lignes.filter(l => l.statut !== 'proposee'), [lignes])
  const groupes = useMemo(() => parArtiste(albums, filtre), [albums, filtre])

  if (!etat?.concerne) return null

  const faire = async (fn: () => Promise<string | void>) => {
    setOccupe(true)
    try { const m = await fn(); if (m) toast.success(m); await charger(); apresChangement() }
    catch (err) { toast.error(extractApiError(err, 'Action impossible')) }
    finally { setOccupe(false) }
  }

  const accepter = async (choix: LigneMusique[], quoi: string) => {
    if (choix.length > 1 && !await confirmerTexte(
      `Accepter ${quoi} ? Rien ne bouge encore : l'aperçu et le rangement se font dans « Ranger ce qui est validé », et un lot s'annule d'un clic.`,
      'Accepter')) return
    await faire(async () => {
      const r = await musiqueApi.accepter(emplacementId, choix.map(l => l.id))
      return `${pluriel(r.acceptees, 'proposition')} à ranger, dans « Ranger ce qui est validé » ci-dessous.`
        + (r.introuvables ? ` ${r.introuvables} introuvable(s) depuis le dernier scan.` : '')
        + (r.deja_decides ? ` ${r.deja_decides} déjà décidée(s) ailleurs.` : '')
    })
  }
  const ignorer = (choix: LigneMusique[]) => void faire(async () => {
    await musiqueApi.ignorer(emplacementId, choix.map(l => l.id))
    return 'Ce ne sera plus proposé.'
  })
  const basculer = (a: string) => setOuverts(o => { const n = new Set(o); if (n.has(a)) n.delete(a); else n.add(a); return n })

  const bandeau = bandeauMusique(etat.derniers)
  const trouves = groupes.flatMap(g => g.albums)
  const pistesDe = (ls: LigneMusique[]) => ls.reduce((s, l) => s + l.nb_pistes, 0)

  return (
    <section className="border border-gray-200 rounded-lg p-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2"><Music size={16} /> Musique</h2>
        <div className="flex gap-1.5">
          <button type="button" disabled={occupe} onClick={() => { void charger(); apresChangement() }} className={neutre}><RotateCw size={13} /> Actualiser</button>
          <button type="button" disabled={occupe} className={neutre} onClick={() => void faire(async () => {
            const r = await musiqueApi.chercher(emplacementId)
            return r.statut === 'deja_en_file' ? 'Une recherche est déjà en file.' : 'Recherche lancée.'
          })}>{occupe ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} Chercher</button>
          {etat.musique && <button type="button" disabled={occupe} className={neutre}
            title="Une fois des albums rangés : propose de renommer leurs morceaux en « 01 - Titre », d’après Plex"
            onClick={() => void faire(async () => {
              await planApi.titres(emplacementId)
              return 'Titres des morceaux demandés à Plex. Actualise dans un instant : les renommages s’affichent au-dessus.'
            })}><Pencil size={13} /> Titres des morceaux (Plex)</button>}
        </div>
      </div>
      <p className="text-xs text-gray-500">
        {etat.musique ? 'Ranger chaque album dans « Artiste / Album (Année) », d’après Plex, sinon les étiquettes des pistes. ' : 'Mettre de côté la musique déjà présente dans « Musiques ». '}
        Rien ne bouge avant un lot, rien n’est effacé.</p>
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
                <span className="font-mono truncate min-w-0 flex-1" title={l.chemin}>{l.chemin || 'Racine du partage'}</span>
                <span className="text-gray-500">{pluriel(l.nb_pistes, 'piste')}{l.fichiers ? ' du dossier' : ', dossier entier'} · {tailleLisible(l.taille)}</span>
                <button type="button" disabled={occupe} onClick={() => void accepter([l], '')} className={vert}><Check size={13} /> Mettre de côté</button>
                <button type="button" disabled={occupe} onClick={() => ignorer([l])} className={neutre}><EyeOff size={13} /> Ignorer</button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {albums.length > 0 && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">Albums</span>
            <span className="text-xs text-gray-600">{pluriel(trouves.length, 'album')}, {pluriel(groupes.length, 'artiste')}, {pluriel(pistesDe(trouves), 'piste')}</span>
            <input type="search" value={filtre} onChange={e => setFiltre(e.target.value)} placeholder="Artiste, album, dossier…" aria-label="Filtrer les albums"
              className="border border-gray-300 rounded px-2 py-1 text-xs w-52 max-w-full" />
            <button type="button" disabled={occupe || trouves.length === 0} className={`${vert} ml-auto`}
              onClick={() => void accepter(trouves, pluriel(trouves.length, 'album'))}><Check size={13} /> Tout accepter{filtre.trim() ? ' (filtre)' : ''}</button>
          </div>
          {groupes.length === 0 && <p className="text-xs text-gray-500">Aucun album ne correspond.</p>}
          <ul className="divide-y divide-gray-100 border border-gray-100 rounded">
            {groupes.slice(0, visibles).map(g => {
              const ouvert = ouverts.has(g.artiste)
              return (
                <li key={g.artiste} className="px-2 py-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button" onClick={() => basculer(g.artiste)} aria-expanded={ouvert} className="flex items-center gap-1 text-sm text-left hover:underline">
                      {ouvert ? <ChevronDown size={15} /> : <ChevronRight size={15} />}{g.artiste}</button>
                    <span className="text-xs text-gray-500">{pluriel(g.albums.length, 'album')} · {pluriel(g.pistes, 'piste')}</span>
                    <button type="button" disabled={occupe} aria-label={`Accepter ${g.artiste}`} className={`${vert} ml-auto`}
                      onClick={() => void accepter(g.albums, `${pluriel(g.albums.length, 'album')} de « ${g.artiste} »`)}><Check size={13} /> Accepter</button>
                  </div>
                  {ouvert && (
                    <ul className="pl-5 py-1 space-y-2">
                      {g.albums.map(l => (
                        <li key={l.id} className="text-xs min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium">{l.album}{l.annee ? ` (${l.annee})` : ''}</span>
                            <span className="text-gray-500">{pluriel(l.nb_pistes, 'piste')}</span>
                            {l.source === 'plex' && !l.corrige && <span title={l.raison ?? undefined} className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700">Plex</span>}
                            {(l.source === 'noms' || l.source === 'ia') && !l.corrige && <span title={l.raison ?? undefined} className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800">
                              {l.source === 'ia' ? `IA${l.confiance != null ? ` · ${Math.round(l.confiance * 100)} %` : ''}` : 'd’après le nom du dossier'}</span>}
                            <span className="ml-auto flex gap-1.5">
                              <button type="button" disabled={occupe} onClick={() => setCorrige(c => c === l.id ? null : l.id)} className={neutre}><Pencil size={13} /> Corriger</button>
                              <button type="button" disabled={occupe} onClick={() => ignorer([l])} className={neutre}><EyeOff size={13} /> Ignorer</button>
                              <button type="button" disabled={occupe} aria-label={`Accepter l'album ${l.album}`} onClick={() => void accepter([l], '')} className={vert}><Check size={13} /> Accepter</button>
                            </span>
                          </div>
                          <p className="font-mono text-gray-500 break-all">{l.chemin}{l.fichiers ? ` (${pluriel(l.fichiers.length, 'fichier')})` : ''}</p>
                          <p className="font-mono text-green-800 break-all">→ {l.destination}</p>
                          {corrige === l.id && <Correction ligne={l} annuler={() => setCorrige(null)} enregistrer={c => void faire(async () => {
                            await musiqueApi.corriger(emplacementId, l.id, c); setCorrige(null); return 'Corrigé.'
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
            Voir plus ({groupes.length - visibles} artistes)</button>}
        </div>
      )}

      {decides.length > 0 && (
        <div className="text-xs text-gray-500">
          <button type="button" onClick={() => setVoirDecides(v => !v)} aria-expanded={voirDecides} className="hover:underline">
            {voirDecides ? 'Masquer' : 'Voir'} les {decides.filter(l => l.statut === 'acceptee').length} acceptée(s) et {decides.filter(l => l.statut === 'ignoree').length} ignorée(s)</button>
          {voirDecides && (
            <ul className="mt-1 space-y-1 max-h-72 overflow-auto">
              {decides.map(l => (
                <li key={l.id} className="flex items-center gap-2 min-w-0">
                  <span>{l.statut === 'acceptee' ? 'acceptée' : 'ignorée'}</span>
                  <span className="font-mono truncate min-w-0" title={l.chemin}>{l.type === 'album' ? l.destination : l.chemin || 'Racine du partage'}</span>
                  <button type="button" disabled={occupe} className={neutre} onClick={() => void faire(async () => {
                    const r = await musiqueApi.reprendre(emplacementId, [l.id])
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
