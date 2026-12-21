/**
 * Rangement › Plan — cartouche « Métadonnées » (21/12/2026, docs/plan-metadonnees-en-masse.md, étapes 3 et 4) :
 * ce que la GED sait de la date, du lieu et de l'évènement des photos et des documents du dossier affiché, la
 * validation en masse de ce qu'elle propose, et la saisie en masse (`RemplirEnMasse`). Rien n'est écrit dans les fichiers ; chaque décision s'annule d'un clic.
 */
import { useEffect, useRef, useState } from 'react'
import { CalendarDays, Check, Eye, Loader2, PenLine, RefreshCw, Undo2, X } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError } from '../../api'
import { infosApi, type ChampInfos, type EtatInfos, type EtatOuvert, type GroupeInfos, type GroupeVise } from '../../api/infosFichiers'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import { dateLisible, LIBELLES, nombre as n } from './infosTexte'
import RemplirEnMasse from './RemplirEnMasse'
import { useAuthStore } from '../../stores/authStore'
import { lienAideWiki } from '../../utils/aideWiki'
import { placeDuDossier } from '../../utils/synologyPhotos'
import LienSynologyPhotos from '../common/LienSynologyPhotos'

// Titre EXACT de la page d'aide du wiki (texte source : docs/aide/photos-dates-lieux.md).
const PAGE_AIDE = 'Retrouver ses photos par date et par lieu'

const CHAMPS: ChampInfos[] = ['date', 'lieu', 'evenement']
const SOURCES: Record<string, string> = {
  exif: "l'appareil photo", nom: 'le nom du fichier', dossier: 'le nom du dossier', texte: 'le texte du document',
  gps: 'la position GPS', voisines: 'les photos prises dans les 2 heures',
}
const VERS = { posee: 'validée(s)', refusee: 'refusée(s)', remplie: 'saisie(s)' }

/** Ce qu'un groupe propose : une date, un intervalle, une commune ou un évènement. PURE. */
export function valeurGroupe(champ: ChampInfos, g: GroupeInfos): string {
  if (champ !== 'date') return g.de
  const de = dateLisible(g.de, g.precision), a = dateLisible(g.a, g.precision)
  return de === a ? de : `du ${de} au ${a}`
}

/** Les nombres d'un champ, photos et documents réunis. Un document sans lieu ni évènement n'a rien d'inconnu : la
 *  plupart n'en ont pas. PURE. */
export function totaux(etat: EtatInfos, champ: ChampInfos) {
  const s = (e: 'posee' | EtatOuvert | 'refusee' | 'inconnue') =>
    etat.photos[champ][e] + (champ === 'date' || e !== 'inconnue' ? etat.documents[champ][e] : 0)
  return { posee: s('posee'), proposee: s('proposee'), a_verifier: s('a_verifier'), inconnue: s('inconnue') + s('refusee') }
}

const bouton = 'flex items-center gap-1 text-xs px-2 py-1 border border-gray-300 bg-white rounded hover:bg-gray-50 disabled:opacity-50'
const vert = 'flex items-center gap-1 text-xs px-2 py-1 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50'

export default function MetadonneesCartouche({ emplacementId, dossier, racine }: {
  emplacementId: number; dossier: string
  /** Racine de l'emplacement : dit si le dossier est dans Synology Photos. */
  racine?: string
}) {
  const toast = useToast()
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE)
  const [etat, setEtat] = useState<EtatInfos | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState(false)
  const [vue, setVue] = useState<{ champ: ChampInfos; etat: EtatOuvert } | null>(null)
  const [liste, setListe] = useState<{ total: number; nb_groupes: number; groupes: GroupeInfos[] } | null>(null)
  /** La fenêtre de saisie : pour le dossier affiché, ou une ligne de « Voir ». */
  const [saisie, setSaisie] = useState<{ groupe?: GroupeVise } | null>(null)
  // Le dossier a pu changer pendant une réponse : seule la dernière demande compte.
  const demande = useRef(0)

  const charger = async (voir = vue) => {
    const moi = ++demande.current
    try {
      const [e, l] = await Promise.all([infosApi.lire(emplacementId, dossier),
        voir ? infosApi.groupes(emplacementId, dossier, voir.champ, voir.etat) : null])
      if (moi !== demande.current) return
      setEtat(e); setListe(l); setErreur(null)
    } catch (err) {
      if (moi === demande.current) setErreur(extractApiError(err, 'Lecture des métadonnées impossible'))
    }
  }
  useEffect(() => {
    setEtat(null); setListe(null); setVue(null); setSaisie(null)
    void charger(null)
    return () => { demande.current++ }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [emplacementId, dossier])

  const action = async (fn: () => Promise<string>) => {
    setOccupe(true)
    try { toast.success(await fn()); await charger() }
    catch (err) { toast.error(extractApiError(err, 'Action impossible')) }
    finally { setOccupe(false) }
  }

  const ouvrir = (champ: ChampInfos, e: EtatOuvert) => {
    const nouvelle = vue?.champ === champ && vue.etat === e ? null : { champ, etat: e }
    setVue(nouvelle); setListe(null)
    if (nouvelle) void charger(nouvelle)
  }

  const validerTout = async (champ: ChampInfos, nb: number) => {
    const ou = dossier ? ` de « ${dossier} »` : " de tout l'emplacement"
    if (!await confirmerTexte(`Valider les ${n(nb)} propositions « ${LIBELLES[champ]} »${ou} ? Les fichiers ne sont pas touchés, et le lot s'annule d'un clic.`, 'Tout valider')) return
    await action(async () => {
      const r = await infosApi.decider(emplacementId, dossier, { champ, etat: 'proposee', decision: 'posee' })
      return `${n(r.nb)} valeur(s) validée(s).`
    })
  }

  const decider = (g: GroupeInfos, decision: 'posee' | 'refusee') => {
    if (!vue) return
    void action(async () => {
      const r = await infosApi.decider(emplacementId, dossier, { ...vue, decision, groupe: {
        dossier: g.dossier, source: g.source, valeur: vue.champ !== 'date' ? g.de : undefined } })
      return `${n(r.nb)} valeur(s) ${decision === 'posee' ? 'validée(s)' : 'refusée(s)'}.`
    })
  }

  if (erreur && !etat) return <p role="alert" className="text-sm text-amber-700">{erreur}</p>
  if (!etat) return <p className="text-sm text-gray-500 flex items-center gap-1"><Loader2 size={14} className="animate-spin" /> Métadonnées…</p>
  const total = etat.photos.total + etat.documents.total
  if (total === 0) return null
  const aLire = etat.photos.a_lire + etat.documents.a_lire
  const lot = etat.lots[0]

  return (
    <section aria-label="Métadonnées" className="border border-gray-200 rounded-lg p-3 space-y-3 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2 min-w-0">
          <CalendarDays size={16} className="shrink-0" /> Métadonnées{dossier && <span className="font-normal text-gray-500 truncate">« {dossier} »</span>}</h2>
        <span className="text-xs text-gray-500">{n(etat.photos.total)} photo(s) · {n(etat.documents.total)} document(s)</span>
      </div>
      <p className="text-xs text-gray-500">La date de l'appareil photo et la commune de sa position GPS sont retenues d'office ; ce qui vient d'un nom,
        d'un texte ou des photos voisines se valide. Tes fichiers ne sont pas modifiés.
        {aide && <>{' '}<a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Comment ça marche ?</a></>}
        {etat.photos.total > 0 && placeDuDossier(racine && `${racine.replace(/\/+$/, '')}/${dossier}`) && <>{' '}<LienSynologyPhotos /></>}</p>

      {/* Écran étroit : cinq colonnes égales, les boutons passent dessous (sinon ils sortent de l'écran). */}
      <div className="overflow-x-auto">
        <table className="text-sm w-full block sm:table">
          <thead className="block sm:table-header-group"><tr className="text-xs text-gray-500 text-right grid grid-cols-5 items-end sm:table-row">
            <th className="text-left font-normal py-1"><span className="sr-only">Champ</span></th>
            <th className="font-normal sm:px-2">connues</th><th className="font-normal sm:px-2">proposées</th>
            <th className="font-normal sm:px-2">à vérifier</th><th className="font-normal sm:px-2">inconnues</th><th className="hidden sm:table-cell"><span className="sr-only">Actions</span></th>
          </tr></thead>
          <tbody className="block sm:table-row-group">
            {CHAMPS.map(champ => {
              const t = totaux(etat, champ)
              return (
                <tr key={champ} className="border-t border-gray-100 text-right tabular-nums grid grid-cols-5 items-center sm:table-row">
                  <th scope="row" className="text-left font-medium text-gray-700 py-1.5">{LIBELLES[champ]}</th>
                  <td className="sm:px-2">{n(t.posee)}</td><td className="sm:px-2">{n(t.proposee)}</td>
                  <td className="sm:px-2">{champ === 'date' ? n(t.a_verifier) : '—'}</td><td className="sm:px-2 text-gray-500">{n(t.inconnue)}</td>
                  <td className="col-span-5 pb-2 sm:py-1.5 sm:pl-2"><span className="flex flex-wrap justify-end gap-1.5">
                    {t.proposee > 0 && <>
                      <button type="button" disabled={occupe} onClick={() => void validerTout(champ, t.proposee)} className={vert}>
                        <Check size={13} /> Valider les {n(t.proposee)}</button>
                      <button type="button" disabled={occupe} onClick={() => ouvrir(champ, 'proposee')} className={bouton}
                        aria-expanded={vue?.champ === champ && vue.etat === 'proposee'} aria-label={`Voir les propositions : ${LIBELLES[champ]}`}>
                        <Eye size={13} /> Voir</button></>}
                    {t.a_verifier > 0 && <button type="button" disabled={occupe} onClick={() => ouvrir(champ, 'a_verifier')} className={bouton}
                      aria-expanded={vue?.champ === champ && vue.etat === 'a_verifier'}>À vérifier</button>}
                  </span></td>
                </tr>)
            })}
          </tbody>
        </table>
      </div>

      {vue && (
        <div className={clsx('border rounded-lg p-2 space-y-2', vue.etat === 'proposee' ? 'border-blue-200 bg-blue-50/50' : 'border-amber-200 bg-amber-50/50')}>
          {liste === null ? <p className="text-xs text-gray-500 flex items-center gap-1"><Loader2 size={13} className="animate-spin" /> Chargement…</p> : <>
            <p className="text-xs text-gray-600">{LIBELLES[vue.champ]}, {vue.etat === 'proposee' ? 'propositions' : 'à vérifier'} : {n(liste.total)} fichier(s), dossier par dossier.
              {liste.nb_groupes > liste.groupes.length && ` Les ${n(liste.groupes.length)} plus gros sur ${n(liste.nb_groupes)} : limite à un dossier pour voir les autres.`}</p>
            <ul className="space-y-1 max-h-96 overflow-auto">
              {liste.groupes.map(g => {
                const nom = g.dossier || '(racine)'
                return (
                  <li key={`${g.dossier}|${g.source}|${vue.champ !== 'date' ? g.de : ''}`}
                    className="flex flex-wrap items-center gap-x-3 gap-y-1 bg-white border border-gray-100 rounded px-2 py-1 text-xs min-w-0">
                    <span className="font-mono truncate min-w-0 max-w-full flex-1 basis-60" title={`${nom} — par exemple ${g.exemple}`}>{nom}</span>
                    <span className="font-semibold text-blue-700">{valeurGroupe(vue.champ, g)}</span>
                    <span className="text-gray-500">{n(g.nb)} fichier(s) · {g.note ?? `d'après ${SOURCES[g.source ?? ''] ?? 'une source inconnue'}`}</span>
                    <span className="flex gap-1.5 ml-auto">
                      <button type="button" disabled={occupe} onClick={() => decider(g, 'posee')} className={bouton} aria-label={`Valider ${nom}`}>
                        <Check size={12} className="text-green-700" /> Valider</button>
                      <button type="button" disabled={occupe} onClick={() => decider(g, 'refusee')} className={bouton} aria-label={`Refuser ${nom}`}>
                        <X size={12} className="text-red-600" /> Refuser</button>
                      <button type="button" disabled={occupe} className={bouton} aria-label={`Corriger ${nom}`} onClick={() => setSaisie({ groupe: {
                        ...vue, dossier: g.dossier, source: g.source, valeur: vue.champ !== 'date' ? g.de : undefined } })}>
                        <PenLine size={12} /> Corriger…</button>
                    </span>
                  </li>)
              })}
            </ul></>}
        </div>
      )}

      {saisie && <RemplirEnMasse emplacementId={emplacementId} dossier={dossier} groupe={saisie.groupe}
        photos={etat.photos.total} documents={etat.documents.total} onFermer={() => setSaisie(null)}
        onFait={message => { setSaisie(null); toast.success(message); void charger() }} />}

      <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
        <button type="button" disabled={occupe} className={bouton} onClick={() => setSaisie({})}><PenLine size={13} /> Remplir en masse…</button>
        {etat.lecture ? <span className="flex items-center gap-1"><Loader2 size={13} className="animate-spin" />
          {etat.lecture.statut === 'running' ? `Lecture en cours${etat.lecture.message ? ` : ${etat.lecture.message}` : ''}.` : 'Une lecture attend son tour.'}</span>
          : aLire > 0 ? <>
            <span>{n(aLire)} fichier(s) encore à lire : la GED s'en charge la nuit.</span>
            <button type="button" disabled={occupe} className={bouton} onClick={() => void action(async () => {
              const r = await infosApi.lancerLecture(emplacementId, dossier)
              return r.statut === 'deja_en_file' ? 'Une lecture est déjà en cours ou en attente.' : 'Lecture lancée : elle se suit dans « Tâches ».'
            })}>Lire maintenant</button></>
          : <span>Tout est lu.</span>}
        <button type="button" onClick={() => void charger()} className={bouton} aria-label="Actualiser les métadonnées"><RefreshCw size={13} /></button>
        {lot && (
          <span className="flex flex-wrap items-center gap-1.5 ml-auto">
            Dernier lot : {lot.champs.map(c => LIBELLES[c]).join(', ')}, {n(lot.nb)} valeur(s) {VERS[lot.vers]}{lot.dossier ? ` dans « ${lot.dossier} »` : ''}
            <button type="button" disabled={occupe} className={bouton} onClick={() => void action(async () => {
              const r = await infosApi.annuler(lot.id)
              return `Lot annulé : ${n(r.remis)} valeur(s) remise(s).${r.gardes ? ` ${n(r.gardes)} changée(s) depuis, gardée(s).` : ''}`
            })}><Undo2 size={13} /> Annuler</button>
          </span>)}
      </div>
    </section>
  )
}
