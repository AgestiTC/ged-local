/**
 * DepuisMail — « 📅 Rendez-vous » et « ✓ Tâche » depuis un mail (plan mails/agenda, D5c / D6c).
 *
 * À l'ouverture, l'IA LOCALE lit le mail et pré-remplit (titre, date, heures, lieu / échéance, priorité,
 * note) ; la personne corrige, puis enregistre dans son agenda Matothèque ou sa liste de tâches par
 * défaut (donc sur le téléphone). Rien n'est créé sans ce clic. IA muette ou indisponible : la fenêtre
 * s'ouvre quand même, avec l'objet du mail en titre, et dit pourquoi. Le lien vers le mail est gardé.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, Sparkles } from 'lucide-react'
import Fenetre from '../common/Fenetre'
import { useToast } from '../common/Toast'
import { agendaApi, extractApiError, mailApi, tachesApi, type AgendaSource, type MailResume } from '../../api'
import { agendasOuverts, changerJour, cleJour, envoiRdv, valeursDepuisMail, type ValeursRdv } from '../../utils/agenda'
import ChoixAgenda from '../agenda/ChoixAgenda'

export type QuoiDepuisMail = 'rdv' | 'tache'

const CLS = 'w-full border border-gray-200 rounded-md px-2 py-1.5 text-sm'
const PRIORITES: { valeur: number; libelle: string }[] = [
  { valeur: 0, libelle: 'Aucune' }, { valeur: 1, libelle: 'Haute' }, { valeur: 5, libelle: 'Moyenne' }, { valeur: 9, libelle: 'Basse' },
]

interface ValeursTache { titre: string; echeance: string; priorite: number; note: string }

export default function DepuisMail({ quoi, mail, onFermer, onCree }: {
  quoi: QuoiDepuisMail; mail: MailResume; onFermer: () => void; onCree: () => void
}) {
  const toast = useToast()
  const [rdv, setRdv] = useState<ValeursRdv | null>(null)
  const [tache, setTache] = useState<ValeursTache | null>(null)
  const [motif, setMotif] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState(false)
  // Agendas où poser le RDV ; liste illisible = l'agenda Matothèque, comme avant.
  const [agendas, setAgendas] = useState<AgendaSource[]>([])
  const [sourceId, setSourceId] = useState<string | null>(null)

  useEffect(() => {
    if (quoi !== 'rdv') return
    let actif = true
    Promise.resolve().then(() => agendaApi.sources())
      .then(r => { if (actif) setAgendas(agendasOuverts(r.sources)) })
      .catch(() => { /* le choix par défaut reste l'agenda Matothèque */ })
    return () => { actif = false }
  }, [quoi])

  useEffect(() => {
    let actif = true
    const lire = quoi === 'rdv'
      ? mailApi.proposerRdv(mail.id).then(r => { if (actif) { setRdv(valeursDepuisMail(r.proposition, cleJour(new Date()))); setMotif(r.motif) } })
      : mailApi.proposerTache(mail.id).then(r => {
        if (!actif) return
        const p = r.proposition
        setTache({ titre: p.titre, echeance: p.echeance ?? '', priorite: p.priorite, note: p.note ?? '' })
        setMotif(r.motif)
      })
    lire.catch(e => { if (actif) setErreur(extractApiError(e)) })
    return () => { actif = false }
  }, [quoi, mail.id])

  const enregistrer = async () => {
    setEnvoi(true)
    try {
      if (rdv) {
        const ou = agendas.length > 1 ? (sourceId ?? agendas[0].id) : null
        await agendaApi.creer(ou ? { ...envoiRdv(rdv), mail_id: mail.id, source_id: ou } : { ...envoiRdv(rdv), mail_id: mail.id })
        toast.success('Rendez-vous ajouté à votre agenda')
      } else if (tache) {
        await tachesApi.creer({ titre: tache.titre.trim(), echeance: tache.echeance || null, priorite: tache.priorite,
          description: tache.note.trim() || null, mail_id: mail.id })
        toast.success('Tâche ajoutée à votre liste')
      }
      onCree()
      onFermer()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnvoi(false)
    }
  }

  const titre = quoi === 'rdv' ? 'Rendez-vous depuis ce mail' : 'Tâche depuis ce mail'
  const pret = rdv !== null || tache !== null
  const titreSaisi = (rdv?.titre ?? tache?.titre ?? '').trim()

  return (
    <Fenetre titre={titre} onFermer={onFermer}>
      <p className="text-xs text-gray-500 mb-3 break-words">
        Mail : <span className="text-gray-700">{mail.objet || '(sans objet)'}</span>
        {mail.expediteur_nom || mail.expediteur ? ` — ${mail.expediteur_nom || mail.expediteur}` : ''}
      </p>
      {!pret && !erreur && (
        <p className="flex items-center gap-2 text-sm text-gray-500 py-6 justify-center">
          <Loader2 size={16} className="animate-spin" /> L’IA locale lit le mail…
        </p>
      )}
      {erreur && (
        <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md p-3">{erreur}</p>
      )}
      {pret && (
        <form className="flex flex-col gap-3" onSubmit={e => { e.preventDefault(); if (titreSaisi) enregistrer() }}>
          <p className={motif ? 'text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-md p-2'
            : 'flex items-center gap-1.5 text-xs text-sky-800'}>
            {motif ?? <><Sparkles size={12} /> Proposé par l’IA locale : relisez avant d’enregistrer.</>}
          </p>
          {rdv && <ChampsRdv v={rdv} setV={setRdv} />}
          {rdv && <ChoixAgenda agendas={agendas} valeur={sourceId} onChange={setSourceId} />}
          {tache && <ChampsTache v={tache} setV={setTache} />}
          <p className="text-[11px] text-gray-400">
            {rdv ? (agendas.length > 1 ? 'Enregistré dans l’agenda choisi : il apparaîtra aussi sur votre téléphone. '
              : 'Enregistré dans votre agenda Matothèque : il apparaîtra aussi sur votre téléphone. ')
              : 'Ajoutée à votre liste de tâches par défaut (téléphone, Home Assistant). '}
            Le lien vers ce mail est gardé.
          </p>
          <div className="flex gap-2">
            <button type="submit" disabled={envoi || !titreSaisi}
              className="flex items-center gap-1.5 text-sm px-4 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
              {envoi && <Loader2 size={13} className="animate-spin" />} Enregistrer
            </button>
            <button type="button" onClick={onFermer} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">Annuler</button>
            <Link to={rdv ? '/agenda' : '/taches'} className="ml-auto self-center text-xs text-blue-700 hover:underline">
              {rdv ? 'Voir l’agenda' : 'Voir les tâches'}
            </Link>
          </div>
        </form>
      )}
    </Fenetre>
  )
}

function ChampsRdv({ v, setV }: { v: ValeursRdv; setV: (f: (x: ValeursRdv | null) => ValeursRdv | null) => void }) {
  const maj = (cle: keyof ValeursRdv) => (e: { target: { value: string } }) => setV(x => x && ({ ...x, [cle]: e.target.value }))
  return (
    <>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Titre
        <input autoFocus value={v.titre} onChange={maj('titre')} className={CLS} required /></label>
      <label className="flex items-center gap-2 text-xs text-gray-600">
        <input type="checkbox" checked={v.journee} onChange={e => setV(x => x && ({ ...x, journee: e.target.checked }))} /> Journée entière
      </label>
      {v.journee ? (
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-gray-500 flex flex-col gap-0.5">Du
            <input type="date" value={v.jour} onChange={e => setV(x => x && changerJour(x, e.target.value))} className={CLS} /></label>
          <label className="text-xs text-gray-500 flex flex-col gap-0.5">Au
            <input type="date" value={v.jourFin} onChange={maj('jourFin')} className={CLS} /></label>
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-2">
          <label className="text-xs text-gray-500 flex flex-col gap-0.5">Le
            <input type="date" value={v.jour} onChange={e => setV(x => x && changerJour(x, e.target.value))} className={CLS} /></label>
          <label className="text-xs text-gray-500 flex flex-col gap-0.5">De
            <input type="time" value={v.heure} onChange={maj('heure')} className={CLS} /></label>
          <label className="text-xs text-gray-500 flex flex-col gap-0.5">À
            <input type="time" value={v.heureFin} onChange={maj('heureFin')} className={CLS} /></label>
        </div>
      )}
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Lieu
        <input value={v.lieu} onChange={maj('lieu')} className={CLS} /></label>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Note
        <textarea rows={4} value={v.description} onChange={maj('description')} className={CLS} /></label>
    </>
  )
}

function ChampsTache({ v, setV }: { v: ValeursTache; setV: (f: (x: ValeursTache | null) => ValeursTache | null) => void }) {
  return (
    <>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Titre
        <input autoFocus value={v.titre} onChange={e => setV(x => x && ({ ...x, titre: e.target.value }))} className={CLS} required /></label>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Échéance
          <input type="date" value={v.echeance} onChange={e => setV(x => x && ({ ...x, echeance: e.target.value }))} className={CLS} /></label>
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Priorité
          <select value={v.priorite} onChange={e => setV(x => x && ({ ...x, priorite: Number(e.target.value) }))} className={CLS}>
            {PRIORITES.map(p => <option key={p.valeur} value={p.valeur}>{p.libelle}</option>)}
          </select></label>
      </div>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Note
        <textarea rows={4} value={v.note} onChange={e => setV(x => x && ({ ...x, note: e.target.value }))} className={CLS} /></label>
    </>
  )
}
