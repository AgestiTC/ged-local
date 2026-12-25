/**
 * Page Agenda — l'agenda unique (plan mails/agenda, D5, 26/11/2026)
 * ================================================================
 * Tous les agendas réglés dans Paramètres › Agendas et contacts (Synology Calendar, abonnements iCal
 * comme un agenda Gmail) dans une seule vue mois / semaine / jour, une couleur par agenda, filtrables d'un
 * clic. « Nouveau rendez-vous » écrit dans l'agenda Matothèque (Synology) : il apparaît sur le
 * téléphone (DAVx⁵ → Business Calendar) ; ses RDV s'y modifient et s'y suppriment aussi. Les autres
 * agendas sont en lecture seule ici, et les jalons des dossiers se modifient dans leur dossier.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { clsx } from 'clsx'
import {
  AlertTriangle, CalendarDays, Cake, ChevronLeft, ChevronRight, Clock, Loader2, MapPin, Pencil, Plus, RefreshCw, Repeat,
  Settings, Trash2, Users,
  Volume2,
} from 'lucide-react'
import {
  agendaApi, extractApiError, type AgendaEvenement, type AgendaSource,
} from '../api'
import { useToast } from '../components/common/Toast'
import { confirmerTexte } from '../components/common/Confirmation'
import RappelsVocaux from '../components/agenda/RappelsVocaux'
import VueJour from '../components/agenda/VueJour'
import ChoixAgenda from '../components/agenda/ChoixAgenda'
import Fenetre from '../components/common/Fenetre'
import LienVersMail from '../components/mails/LienVersMail'
import {
  agendasOuverts, changerJour, cleJour, decaler, duJour, envoiRdv, etatParticipant, grilleMois, jourDepuisUrl, joursSemaine,
  libellePeriode, lienParticipant, nomParticipant, periode, plage, trierParticipants, valeursRdv, type ValeursRdv,
  type Vue,
} from '../utils/agenda'

/** Source calculée par le serveur (contacts), pas un agenda : elle n'apparaît pas dans Paramètres. */
const ANNIVERSAIRES = 'anniversaires'
const NOMS_JOURS = ['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.']

export default function AgendaPage() {
  const toast = useToast()
  const [params] = useSearchParams()
  // « /agenda?jour=AAAA-MM-JJ » (depuis la fiche d'un contact) : la semaine de ce jour.
  const [vue, setVue] = useState<Vue>(() => (jourDepuisUrl(params.get('jour')) ? 'semaine' : 'mois'))
  const [ref, setRef] = useState(() => jourDepuisUrl(params.get('jour')) ?? new Date())
  const [sources, setSources] = useState<AgendaSource[] | null>(null)
  const [evenements, setEvenements] = useState<AgendaEvenement[]>([])
  const [avecAnniversaires, setAvecAnniversaires] = useState(false)
  const [masques, setMasques] = useState<Set<string>>(new Set())
  const [chargement, setChargement] = useState(false)
  const [synchro, setSynchro] = useState(false)
  const [rappels, setRappels] = useState(false)
  const [detail, setDetail] = useState<AgendaEvenement | null>(null)
  const [nouveau, setNouveau] = useState<{ jour: string; heure?: string } | null>(null)     // « AAAA-MM-JJ », « HH:MM »
  const [enModif, setEnModif] = useState<AgendaEvenement | null>(null)

  const dernierChargement = useRef(0)
  const { debut, fin } = useMemo(() => periode(vue, ref), [vue, ref])

  const chargerSources = useCallback(() =>
    agendaApi.sources().then(r => setSources(r.sources)).catch(e => toast.error(extractApiError(e))), [toast])

  const chargerEvenements = useCallback(async () => {
    const numero = ++dernierChargement.current
    setChargement(true)
    try {
      const r = await agendaApi.evenements(debut, fin)
      if (numero !== dernierChargement.current) return     // ‹ › cliqués vite : seule la dernière période compte
      setEvenements(r.evenements)
      setAvecAnniversaires(r.anniversaires)
    } catch (e) {
      if (numero === dernierChargement.current) toast.error(extractApiError(e))
    } finally {
      if (numero === dernierChargement.current) setChargement(false)
    }
  }, [debut, fin, toast])

  useEffect(() => { chargerSources() }, [chargerSources])
  useEffect(() => { chargerEvenements() }, [chargerEvenements])

  const visibles = useMemo(() => evenements.filter(e => !masques.has(e.source_id)), [evenements, masques])
  const actives = (sources ?? []).filter(s => s.actif)
  // Agendas où poser un RDV : l'agenda Matothèque d'abord (choix par défaut), puis ceux ouverts dans Paramètres.
  const ouverts = agendasOuverts(actives)
  const ecriture = ouverts[0] ?? null
  const aujourdhui = cleJour(new Date())

  const basculer = (id: string) => setMasques(m => {
    const n = new Set(m)
    if (n.has(id)) n.delete(id)
    else n.add(id)
    return n
  })

  const synchroniser = async () => {
    setSynchro(true)
    try {
      const r = await agendaApi.synchroniser()
      const erreurs = r.filter(x => x.erreur)
      erreurs.forEach(x => toast.error(`${x.source} : ${x.erreur}`))
      if (!erreurs.length) toast.success('Agendas synchronisés')
      await chargerSources()
      await chargerEvenements()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSynchro(false)
    }
  }

  const supprimer = async (e: AgendaEvenement) => {
    if (!await confirmerTexte(`Supprimer « ${e.titre} » ? Il disparaît aussi du téléphone.`, 'Supprimer')) return
    try {
      await agendaApi.supprimer(e.id)
      setDetail(null)
      toast.success('Rendez-vous supprimé')
      await chargerEvenements()
    } catch (err) {
      toast.error(extractApiError(err))
    }
  }

  if (sources && sources.length === 0) {
    return (
      <div className="max-w-xl mx-auto mt-16 text-center flex flex-col items-center gap-3">
        <CalendarDays size={40} className="text-gray-300" />
        <h1 className="text-lg font-semibold text-gray-800">Aucun agenda affiché</h1>
        <p className="text-sm text-gray-500">
          Ajoutez vos agendas (Synology Calendar, ou un agenda Gmail par son adresse iCal) : ils s'afficheront ici,
          tous ensemble, chacun dans sa couleur.
        </p>
        <Link to="/settings?section=set-dav" className="mt-2 px-4 py-2 rounded-md bg-blue-600 text-white text-sm hover:bg-blue-700">
          Paramètres › Agendas et contacts
        </Link>
      </div>
    )
  }

  const jours = vue === 'mois' ? grilleMois(ref) : joursSemaine(ref)
  const entetes = vue === 'mois' ? NOMS_JOURS : jours.map(j => j.toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric' }))

  return (
    <div className="flex flex-col gap-3 p-3 lg:p-4 h-full lg:h-[calc(100vh-5rem)] min-h-[520px]">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mr-2"><CalendarDays size={20} /> Agenda</h1>
        <div className="flex items-center gap-1">
          <button type="button" onClick={() => setRef(r => decaler(vue, r, -1))} aria-label="Période précédente"
            className="p-1.5 rounded-md border border-gray-200 hover:bg-gray-50"><ChevronLeft size={14} /></button>
          <button type="button" onClick={() => setRef(new Date())}
            className="text-xs px-2.5 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">Aujourd'hui</button>
          <button type="button" onClick={() => setRef(r => decaler(vue, r, 1))} aria-label="Période suivante"
            className="p-1.5 rounded-md border border-gray-200 hover:bg-gray-50"><ChevronRight size={14} /></button>
        </div>
        <span className="text-sm font-medium text-gray-700 capitalize min-w-[150px]">{libellePeriode(vue, ref)}</span>
        {chargement && <Loader2 size={14} className="animate-spin text-gray-400" />}
        <div className="flex rounded-md border border-gray-200 overflow-hidden text-xs">
          {(['mois', 'semaine', 'jour'] as Vue[]).map(v => (
            <button key={v} type="button" onClick={() => setVue(v)} aria-pressed={vue === v}
              className={clsx('px-3 py-1.5 capitalize', vue === v ? 'bg-blue-600 text-white' : 'hover:bg-gray-50')}>{v}</button>
          ))}
        </div>
        {/* Sous `sm` : icônes seules, sauf « Nouveau rendez-vous ». */}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          <button type="button" onClick={synchroniser} disabled={synchro}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-60">
            <RefreshCw size={13} className={clsx(synchro && 'animate-spin')} /> <span className="max-sm:sr-only">Synchroniser</span>
          </button>
          <button type="button" onClick={() => setRappels(x => !x)} aria-expanded={rappels}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
            <Volume2 size={13} /> <span className="max-sm:sr-only">Rappels vocaux</span>
          </button>
          <Link to="/settings?section=set-dav" className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
            <Settings size={13} /> <span className="max-sm:sr-only">Mes agendas</span>
          </Link>
          <button type="button" onClick={() => setNouveau({ jour: cleJour(vue === 'jour' ? ref : new Date()) })} disabled={!ecriture}
            title={ecriture ? (ouverts.length > 1 ? 'Dans l’agenda de votre choix' : `Dans « ${ecriture.libelle} »`)
              : "Choisissez d'abord l'agenda Matothèque dans Paramètres"}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
            <Plus size={13} /> Nouveau rendez-vous
          </button>
        </div>
      </div>

      {rappels && <RappelsVocaux fermer={() => setRappels(false)} />}

      {/* Agendas : un clic masque / affiche, la couleur est celle du rendez-vous */}
      <div className="flex flex-wrap items-center gap-1.5">
        {actives.map(s => (
          <button key={s.id} type="button" onClick={() => basculer(s.id)} aria-pressed={!masques.has(s.id)}
            title={s.erreur ? `Dernière synchro en échec : ${s.erreur}` : undefined}
            className={clsx('flex items-center gap-1.5 text-xs px-2 py-1 rounded-full border',
              masques.has(s.id) ? 'border-gray-200 text-gray-400' : 'border-gray-300 text-gray-700 bg-white')}>
            <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: masques.has(s.id) ? '#d1d5db' : s.couleur }} />
            {s.libelle}
            {s.ecriture && <span className="text-[10px] text-blue-600">· Matothèque</span>}
            {!s.ecriture && s.inscriptible && s.type === 'caldav' && <span className="text-[10px] text-blue-600">· RDV possibles</span>}
            {s.erreur && <AlertTriangle size={11} className="text-red-500" />}
          </button>
        ))}
        {avecAnniversaires && (
          <button type="button" onClick={() => basculer(ANNIVERSAIRES)} aria-pressed={!masques.has(ANNIVERSAIRES)}
            title="Les anniversaires de vos contacts"
            className={clsx('flex items-center gap-1.5 text-xs px-2 py-1 rounded-full border',
              masques.has(ANNIVERSAIRES) ? 'border-gray-200 text-gray-400' : 'border-gray-300 text-gray-700 bg-white')}>
            <Cake size={11} style={{ color: masques.has(ANNIVERSAIRES) ? '#d1d5db' : '#db2777' }} />
            Anniversaires
          </button>
        )}
      </div>

      <div className="flex-1 min-h-0 border border-gray-200 rounded-lg bg-white overflow-hidden flex flex-col">
        {vue === 'jour' ? (
          <VueJour jour={ref} evenements={visibles} onOuvrir={setDetail}
            onNouveau={ecriture ? heure => setNouveau({ jour: cleJour(ref), heure }) : undefined} />
        ) : (
          <>
            <div className={clsx('grid grid-cols-7 border-b border-gray-100 text-[11px] text-gray-500 uppercase', vue === 'semaine' && 'max-sm:hidden')}>
              {entetes.map(n => <div key={n} className="px-2 py-1.5 max-sm:px-0 max-sm:text-center">{n}</div>)}
            </div>
            {/* Téléphone : une colonne fait 48 px, aucun titre n'y tient. Le mois montre des points (toucher un
                jour l'ouvre) ; la semaine devient une liste, jour après jour. */}
            <div className={clsx('flex-1 min-h-0 grid', vue === 'mois' ? 'grid-cols-7 grid-rows-6'
              : 'grid-cols-1 auto-rows-min overflow-y-auto sm:grid-cols-7 sm:auto-rows-auto sm:grid-rows-1 sm:overflow-visible')}>
              {jours.map(j => {
                const cle = cleJour(j)
                const evs = duJour(visibles, j)
                const max = vue === 'mois' ? 3 : 50
                const horsMois = vue === 'mois' && j.getMonth() !== ref.getMonth()
                return (
                  <div key={cle} className={clsx('group relative border-r border-b border-gray-100 min-h-0 flex flex-col p-1 gap-0.5',
                    horsMois && 'bg-gray-50/60', vue === 'semaine' ? 'overflow-y-auto' : 'overflow-hidden')}>
                    {vue === 'mois' && (
                      <button type="button" onClick={() => { setRef(j); setVue('jour') }} className="absolute inset-0 z-10 sm:hidden"
                        aria-label={`${j.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })} : ${evs.length} rendez-vous`} />
                    )}
                    <div className="flex items-center justify-between">
                      {vue === 'semaine' && (
                        <span className={clsx('sm:hidden text-xs font-medium capitalize px-1', cle === aujourdhui ? 'text-blue-600' : 'text-gray-700')}>
                          {j.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })}
                        </span>
                      )}
                      {vue === 'mois' && (
                        <span className={clsx('text-xs w-6 h-6 flex items-center justify-center rounded-full',
                          cle === aujourdhui ? 'bg-blue-600 text-white' : horsMois ? 'text-gray-400' : 'text-gray-700')}>
                          {j.getDate()}
                        </span>
                      )}
                      {ecriture && (
                        <button type="button" onClick={() => setNouveau({ jour: cle })} aria-label={`Nouveau rendez-vous le ${cle}`}
                          className={clsx('ml-auto opacity-0 group-hover:opacity-100 focus:opacity-100 text-gray-400 hover:text-blue-600 p-0.5',
                            vue === 'mois' ? 'max-sm:hidden' : 'max-sm:opacity-100 max-sm:p-2')}>
                          <Plus size={12} />
                        </button>
                      )}
                    </div>
                    {vue === 'mois' && evs.length > 0 && (
                      <span className="sm:hidden flex flex-wrap gap-0.5 px-1" aria-hidden>
                        {evs.slice(0, 6).map(e => <span key={e.id} className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: e.couleur }} />)}
                      </span>
                    )}
                    {evs.slice(0, max).map(e => (
                      <button key={e.id} type="button" onClick={() => setDetail(e)}
                        className={clsx('text-left text-[11px] leading-tight rounded px-1 py-0.5 truncate shrink-0',
                          vue === 'mois' ? 'max-sm:hidden' : 'max-sm:text-sm max-sm:py-1.5',
                          e.journee ? 'text-white' : 'text-gray-800 hover:bg-gray-100')}
                        style={e.journee ? { backgroundColor: e.couleur } : undefined} title={`${plage(e)} · ${e.titre}`}>
                        {!e.journee && <span className="inline-block w-1.5 h-1.5 rounded-full mr-1 align-middle" style={{ backgroundColor: e.couleur }} />}
                        {!e.journee && <span className="text-gray-500 mr-1">{plage(e).split(' – ')[0]}</span>}
                        {e.titre}
                      </button>
                    ))}
                    {evs.length > max && (
                      <button type="button" onClick={() => { setVue('semaine'); setRef(j) }}
                        className="max-sm:hidden text-[10px] text-blue-600 hover:underline text-left px-1">
                        +{evs.length - max} autre{evs.length - max > 1 ? 's' : ''}
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          </>
        )}
      </div>

      {detail && <DetailEvenement e={detail} onFermer={() => setDetail(null)} onSupprimer={() => supprimer(detail)}
        onModifier={() => { setEnModif(detail); setDetail(null) }} />}
      {nouveau && ecriture && (
        <FormulaireRendezVous jour={nouveau.jour} heure={nouveau.heure} agenda={ecriture.libelle} agendas={ouverts}
          onFermer={() => setNouveau(null)}
          onFini={async () => { setNouveau(null); await chargerEvenements() }} />
      )}
      {enModif && (
        <FormulaireRendezVous jour={enModif.debut.slice(0, 10)} existant={enModif} agenda={enModif.source}
          onFermer={() => setEnModif(null)} onFini={async () => { setEnModif(null); await chargerEvenements() }} />
      )}
    </div>
  )
}

function DetailEvenement({ e, onFermer, onSupprimer, onModifier }: {
  e: AgendaEvenement; onFermer: () => void; onSupprimer: () => void; onModifier: () => void
}) {
  const jour = new Date(e.journee ? `${e.debut.slice(0, 10)}T12:00:00` : e.debut)
  return (
    <Fenetre titre={e.titre} onFermer={onFermer}>
      <div className="flex flex-col gap-2 text-sm text-gray-700">
        <p className="flex items-center gap-2"><Clock size={14} className="text-gray-400" />
          {jour.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })} · {plage(e)}</p>
        {e.recurrent && <p className="flex items-center gap-2 text-xs text-gray-500"><Repeat size={13} /> Rendez-vous répété</p>}
        {e.lieu && <p className="flex items-center gap-2"><MapPin size={14} className="text-gray-400" /> {e.lieu}</p>}
        <p className="flex items-center gap-2 text-xs text-gray-500">
          <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: e.couleur }} /> {e.source}
        </p>
        {e.description && <p className="whitespace-pre-wrap text-gray-600 border-t border-gray-100 pt-2">{e.description}</p>}
        {e.mail && <LienVersMail lien={e.mail} />}
        {(e.participants?.length ?? 0) > 0 && <Participants e={e} />}
        {e.modifiable || e.supprimable ? (
          <div className="flex gap-2 mt-2">
            {e.modifiable && (
              <button type="button" onClick={onModifier}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 text-blue-700 hover:bg-blue-50">
                <Pencil size={12} /> Modifier
              </button>
            )}
            <button type="button" onClick={onSupprimer}
              className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 text-red-600 hover:bg-red-50">
              <Trash2 size={12} /> Supprimer
            </button>
          </div>
        ) : (
          <p className="text-[11px] text-gray-400 mt-1">
            {e.jalon ? 'Jalon d’un dossier : modifiez-le dans le planning du dossier, il sera mis à jour ici et sur le téléphone.'
              : e.recurrent ? 'Rendez-vous répété : modifiez-le depuis votre téléphone ou le Synology.'
                : 'Agenda en lecture seule ici : modifiez ce rendez-vous chez son fournisseur.'}
          </p>
        )}
      </div>
    </Fenetre>
  )
}

/** Organisateur et invités : un contact connu ouvre sa fiche, un inconnu propose d'en créer une. */
function Participants({ e }: { e: AgendaEvenement }) {
  const ps = trierParticipants(e.participants ?? [])
  return (
    <div className="border-t border-gray-100 pt-2">
      <p className="flex items-center gap-2 text-xs text-gray-500 mb-1"><Users size={13} /> Participants ({ps.length})</p>
      <ul className="flex flex-col gap-1">
        {ps.map((p, i) => {
          const lien = lienParticipant(p)
          const etat = etatParticipant(p)
          return (
            <li key={`${p.email ?? p.nom}-${i}`} className="flex items-center gap-2 text-sm min-w-0">
              <span className="truncate" title={p.email ?? undefined}>
                {p.contact_id && lien
                  ? <Link to={lien} className="text-blue-700 hover:underline">{nomParticipant(p)}</Link>
                  : nomParticipant(p)}
                {p.moi && <span className="text-gray-400"> (vous)</span>}
              </span>
              {etat && <span className="text-[11px] text-gray-400 shrink-0">· {etat}</span>}
              {!p.contact_id && lien && (
                <Link to={lien} className="ml-auto shrink-0 text-[11px] text-blue-700 hover:underline">Créer le contact</Link>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function FormulaireRendezVous({ jour, heure, existant, agenda, agendas = [], onFermer, onFini }: {
  jour: string; heure?: string; existant?: AgendaEvenement; agenda: string; agendas?: AgendaSource[]
  onFermer: () => void; onFini: () => void
}) {
  const toast = useToast()
  // Création seulement : un RDV existant reste dans son agenda.
  const [sourceId, setSourceId] = useState<string | null>(agendas[0]?.id ?? null)
  const choisi = agendas.find(a => a.id === sourceId)?.libelle ?? agenda
  const [v, setV] = useState<ValeursRdv>(() => valeursRdv(jour, existant, heure))
  const [envoi, setEnvoi] = useState(false)
  const maj = (cle: keyof ValeursRdv) => (e: { target: { value: string } }) => setV(x => ({ ...x, [cle]: e.target.value }))
  const majJour = (e: { target: { value: string } }) => setV(x => changerJour(x, e.target.value))
  const surDeuxJours = !v.journee && v.jourFin !== v.jour

  const enregistrer = async () => {
    setEnvoi(true)
    try {
      if (existant) {
        await agendaApi.modifierEvenement(existant.id, envoiRdv(v))
        toast.success('Rendez-vous modifié')
      } else {
        await agendaApi.creer(sourceId ? { ...envoiRdv(v), source_id: sourceId } : envoiRdv(v))
        toast.success('Rendez-vous créé')
      }
      onFini()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnvoi(false)
    }
  }

  const cls = 'w-full border border-gray-200 rounded-md px-2 py-1.5 text-sm'
  return (
    <Fenetre titre={existant ? 'Modifier le rendez-vous' : 'Nouveau rendez-vous'} onFermer={onFermer}>
      <form className="flex flex-col gap-3" onSubmit={e => { e.preventDefault(); if (v.titre.trim()) enregistrer() }}>
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Titre
          <input autoFocus value={v.titre} onChange={maj('titre')} className={cls} required /></label>
        {!existant && <ChoixAgenda agendas={agendas} valeur={sourceId} onChange={setSourceId} className={cls + ' bg-white'} />}
        <label className="flex items-center gap-2 text-xs text-gray-600">
          <input type="checkbox" checked={v.journee} onChange={e => setV(x => ({ ...x, journee: e.target.checked }))} /> Journée entière
        </label>
        {v.journee ? (
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-gray-500 flex flex-col gap-0.5">Du<input type="date" value={v.jour} onChange={majJour} className={cls} /></label>
            <label className="text-xs text-gray-500 flex flex-col gap-0.5">Au<input type="date" value={v.jourFin} onChange={maj('jourFin')} className={cls} /></label>
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            <label className="col-span-2 sm:col-span-1 text-xs text-gray-500 flex flex-col gap-0.5">Le<input type="date" value={v.jour} onChange={majJour} className={cls} /></label>
            <label className="text-xs text-gray-500 flex flex-col gap-0.5">De<input type="time" value={v.heure} onChange={maj('heure')} className={cls} /></label>
            <label className="text-xs text-gray-500 flex flex-col gap-0.5">À<input type="time" value={v.heureFin} onChange={maj('heureFin')} className={cls} /></label>
            {surDeuxJours && (
              <label className="col-span-2 sm:col-span-3 text-xs text-gray-500 flex flex-col gap-0.5">Se termine le
                <input type="date" value={v.jourFin} min={v.jour} onChange={maj('jourFin')} className={cls} /></label>
            )}
          </div>
        )}
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Lieu<input value={v.lieu} onChange={maj('lieu')} className={cls} /></label>
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Note
          <textarea rows={3} value={v.description} onChange={maj('description')} className={cls} /></label>
        <p className="text-[11px] text-gray-400">
          {existant ? `Modifié dans « ${agenda} » : le téléphone le verra à sa prochaine synchronisation. `
            + 'Les rappels et participants réglés ailleurs sont gardés.'
            : `Enregistré dans « ${choisi} » : il apparaîtra aussi sur votre téléphone.`}
        </p>
        <div className="flex gap-2">
          <button type="submit" disabled={envoi || !v.titre.trim()}
            className="flex items-center gap-1.5 text-sm px-4 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
            {envoi && <Loader2 size={13} className="animate-spin" />} Enregistrer
          </button>
          <button type="button" onClick={onFermer} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">Annuler</button>
        </div>
      </form>
    </Fenetre>
  )
}
