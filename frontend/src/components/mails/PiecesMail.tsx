/**
 * Pièces jointes à ranger (plan mails-tri-pj, M5)
 * ===============================================
 * Pour chaque PJ utile d'un mail, l'IA LOCALE propose un dossier (liste fermée des profils de rangement de la
 * personne), un nom et des tags — le contrat des scans. Rien n'est écrit sans un clic :
 * - « Ranger » : la pièce est relue sur la boîte, examinée par l'antivirus, écrite dans le dossier, indexée ;
 * - « Autre dossier… » : choisir un profil, un de ses dossiers et le nom (la correction sert d'exemple à l'IA) ;
 * - « Lier à la fiche » : même contenu déjà dans la GED, rien n'est réécrit ;
 * - « Valider les PJ sûres (N) » : les propositions au-dessus du seuil des scans, sans document presque identique.
 *
 * `PiecesARanger` = le panneau de la tuile « PJ à ranger » ; `PiecesDuMail` = les cartes dans le volet de lecture.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { clsx } from 'clsx'
import {
  AlertTriangle, ArrowLeft, Ban, CheckCheck, Clock, FileCheck2, FolderInput, Link2, Loader2, Paperclip, RotateCcw,
  ShieldAlert, Sparkles, Undo2,
} from 'lucide-react'
import { extractApiError, mailApi, type MailPiece, type MailPieceProfil } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import { dateCourte, tailleLisible } from '../../utils/mails'

// Les dossiers proposables lisent le NAS : chargés une fois, au premier « Autre dossier… ».
let profilsEnCache: Promise<MailPieceProfil[]> | null = null
function chargerProfils(): Promise<MailPieceProfil[]> {
  profilsEnCache ??= mailApi.destinationsPieces().catch(e => { profilsEnCache = null; throw e })
  return profilsEnCache
}

/** Ce qu'il reste à attendre (proposition de l'IA, rangement) : la liste se relit d'elle-même. */
export function enAttente(pieces: MailPiece[]): boolean {
  return pieces.some(p => p.statut === 'a_proposer' || p.statut === 'en_cours')
}

interface CarteProps {
  piece: MailPiece
  /** Dans le panneau : on rappelle de quel mail vient la pièce ; dans le volet de lecture, c'est inutile. */
  avecMail?: boolean
  onChange: () => void
}

export function CartePiece({ piece: p, avecMail = false, onChange }: CarteProps) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [edition, setEdition] = useState(false)
  const [profils, setProfils] = useState<MailPieceProfil[] | null>(null)
  const prop = p.proposition
  const [profilId, setProfilId] = useState(prop?.profil_id ?? '')
  const [dossier, setDossier] = useState(prop?.destination ?? '')
  const [nom, setNom] = useState(prop?.nom ?? '')

  const ouvrirEdition = async () => {
    setEdition(true)
    try {
      const liste = await chargerProfils()
      setProfils(liste)
      if (!liste.some(x => x.id === profilId) && liste[0]) {
        setProfilId(liste[0].id)
        setDossier(liste[0].dossiers[0] ?? '')
      }
    } catch (e) {
      toast.error(extractApiError(e, 'Dossiers illisibles'))
      setEdition(false)
    }
  }

  const geste = async (action: () => Promise<unknown>, succes?: string) => {
    setBusy(true)
    try {
      await action()
      if (succes) toast.success(succes)
      onChange()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setBusy(false)
    }
  }

  const rangerIci = () => geste(async () => {
    await mailApi.rangerPiece(p.id, { profil_id: profilId, dossier, nom: nom.trim() || undefined })
    setEdition(false)
  }, 'Rangement lancé')
  const profilChoisi = profils?.find(x => x.id === profilId)
  const aRanger = p.statut === 'a_ranger' || p.statut === 'a_proposer'

  return (
    <div className={clsx('rounded-md border px-3 py-2 flex flex-col gap-1.5 text-xs',
      p.statut === 'refuse' ? 'border-red-200 bg-red-50/40' : p.statut === 'range' ? 'border-emerald-200 bg-emerald-50/40'
        : 'border-gray-200 bg-white')}>
      <div className="flex items-center gap-2 min-w-0">
        <Paperclip size={12} className="text-gray-400 shrink-0" />
        <span className="font-medium text-gray-800 truncate" title={p.nom}>{p.nom}</span>
        {p.taille != null && <span className="text-gray-400 shrink-0">{tailleLisible(p.taille)}</span>}
        {p.sure && <span className="ml-auto shrink-0 px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">sûre</span>}
      </div>
      {avecMail && (
        <div className="text-gray-500 truncate">
          {p.expediteur || '(expéditeur inconnu)'}{p.objet ? ` — « ${p.objet} »` : ''}{p.date_mail ? ` · ${dateCourte(p.date_mail)}` : ''}
        </div>
      )}

      {p.statut === 'a_proposer' && (
        <p className="text-gray-500 flex items-center gap-1">
          <Clock size={11} /> L'IA locale va proposer un dossier (tâche de fond, dans la plage horaire des lots).
        </p>
      )}
      {p.statut === 'en_cours' && (
        <p className="text-sky-700 flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> Rangement en cours…</p>
      )}
      {p.statut === 'refuse' && (
        <p className="text-red-700 flex items-center gap-1">
          <ShieldAlert size={11} /> {p.erreur ?? "Refusée par l'antivirus"} — elle ne sera pas rangée.
        </p>
      )}
      {p.statut === 'range' && (
        <p className="text-emerald-800 flex items-center gap-1 flex-wrap">
          <FileCheck2 size={11} /> Rangée dans <span className="font-mono break-all">{p.chemin}</span>
          {p.document_id && <Link to={`/ged?doc=${p.document_id}`} className="underline">ouvrir la fiche</Link>}
        </p>
      )}
      {p.statut === 'range' && p.erreur && (
        <p className="text-amber-800 flex items-center gap-1"><AlertTriangle size={11} /> {p.erreur}</p>
      )}
      {p.statut === 'ignore' && <p className="text-gray-500">Ignorée : elle n'apparaît plus dans « PJ à ranger ».</p>}

      {p.statut === 'a_ranger' && prop?.deja && (
        <p className="text-amber-800 flex items-center gap-1 flex-wrap">
          <Link2 size={11} /> Déjà dans la GED :
          <span className="font-mono break-all">{prop.deja.chemin}</span>
          <Link to={`/ged?doc=${prop.deja.document_id}`} className="underline">voir</Link>
        </p>
      )}
      {p.statut === 'a_ranger' && !prop?.deja && prop?.destination && !edition && (
        <div className="flex flex-col gap-1">
          <p className="text-gray-700 flex items-center gap-1 flex-wrap">
            <Sparkles size={11} className="text-violet-500" />
            <span className="font-mono break-all">{prop.destination}</span>
            {prop.nom && <>· <span className="font-mono break-all">{prop.nom}</span></>}
            {typeof prop.confiance === 'number' && <span className="text-gray-400">({Math.round(prop.confiance * 100)} %)</span>}
          </p>
          {(prop.tags?.length ?? 0) > 0 && (
            <div className="flex flex-wrap gap-1">
              {(prop.tags ?? []).map(t => <span key={t} className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-600">{t}</span>)}
            </div>
          )}
          {prop.raison && <p className="text-gray-500 italic">{prop.raison}</p>}
        </div>
      )}
      {p.statut === 'a_ranger' && prop?.proche && (
        <p className="text-amber-800 flex items-center gap-1 flex-wrap">
          <AlertTriangle size={11} /> Ressemble à un document déjà rangé ({Math.round(prop.proche.similarite * 100)} %) :
          <span className="font-mono break-all">{prop.proche.chemin}</span>
          <Link to={`/ged?doc=${prop.proche.document_id}`} className="underline">voir</Link>
        </p>
      )}
      {p.statut === 'a_ranger' && p.erreur && (
        <p className="text-amber-800 flex items-center gap-1"><AlertTriangle size={11} /> {p.erreur}</p>
      )}

      {edition && (
        <div className="flex flex-col gap-1.5 border-t border-gray-100 pt-1.5">
          {!profils && <p className="text-gray-400 flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> Lecture des dossiers…</p>}
          {profils?.length === 0 && <p className="text-amber-800">Aucun profil de rangement : créez-en un (Paramètres › Scans).</p>}
          {profils && profils.length > 0 && (
            <>
              <label className="flex items-center gap-2">
                <span className="w-14 text-gray-500">Profil</span>
                <select value={profilId} aria-label="Profil de rangement"
                  onChange={e => { setProfilId(e.target.value); setDossier(profils.find(x => x.id === e.target.value)?.dossiers[0] ?? '') }}
                  className="flex-1 border border-gray-200 rounded px-1.5 py-1 bg-white">
                  {profils.map(x => <option key={x.id} value={x.id}>{x.nom}</option>)}
                </select>
              </label>
              <label className="flex items-center gap-2">
                <span className="w-14 text-gray-500">Dossier</span>
                <select value={dossier} onChange={e => setDossier(e.target.value)} aria-label="Dossier"
                  className="flex-1 min-w-0 border border-gray-200 rounded px-1.5 py-1 bg-white font-mono">
                  {(profilChoisi?.dossiers ?? []).map(d => <option key={d} value={d}>{d}</option>)}
                </select>
              </label>
              <label className="flex items-center gap-2">
                <span className="w-14 text-gray-500">Nom</span>
                <input value={nom} onChange={e => setNom(e.target.value)} placeholder={p.nom} aria-label="Nom du fichier"
                  className="flex-1 min-w-0 border border-gray-200 rounded px-1.5 py-1 font-mono" />
              </label>
            </>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5">
        {p.statut === 'a_ranger' && prop?.deja && (
          <button type="button" disabled={busy} onClick={() => void geste(() => mailApi.rangerPiece(p.id), 'Pièce liée à la fiche')}
            className="flex items-center gap-1 px-2 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
            <Link2 size={11} /> Lier à la fiche
          </button>
        )}
        {aRanger && !prop?.deja && !edition && (
          <>
            {prop?.destination && (
              <button type="button" disabled={busy} onClick={() => void geste(() => mailApi.rangerPiece(p.id), 'Rangement lancé')}
                className="flex items-center gap-1 px-2 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
                {busy ? <Loader2 size={11} className="animate-spin" /> : <FolderInput size={11} />} Ranger
              </button>
            )}
            <button type="button" disabled={busy} onClick={() => void ouvrirEdition()}
              className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-60">
              <FolderInput size={11} /> {prop?.destination ? 'Autre dossier…' : 'Choisir le dossier…'}
            </button>
          </>
        )}
        {edition && (
          <>
            <button type="button" disabled={busy || !profilId || !dossier} onClick={() => void rangerIci()}
              className="flex items-center gap-1 px-2 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
              {busy ? <Loader2 size={11} className="animate-spin" /> : <FolderInput size={11} />} Ranger ici
            </button>
            <button type="button" onClick={() => setEdition(false)} className="px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50">
              Annuler
            </button>
          </>
        )}
        {p.statut === 'a_ranger' && !edition && (
          <button type="button" disabled={busy} title="L'IA locale relit la pièce et propose de nouveau"
            onClick={() => void geste(() => mailApi.reproposerPiece(p.id), 'Nouvelle proposition demandée')}
            className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-60">
            <RotateCcw size={11} /> Reproposer
          </button>
        )}
        {(aRanger || p.statut === 'refuse') && !edition && (
          <button type="button" disabled={busy} onClick={() => void geste(() => mailApi.ignorerPiece(p.id))}
            className="ml-auto flex items-center gap-1 px-2 py-1 rounded-md text-gray-500 hover:bg-gray-50 disabled:opacity-60">
            <Ban size={11} /> Ignorer
          </button>
        )}
        {p.statut === 'ignore' && (
          <button type="button" disabled={busy} onClick={() => void geste(() => mailApi.ignorerPiece(p.id, false))}
            className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-60">
            <Undo2 size={11} /> Reprendre
          </button>
        )}
      </div>
    </div>
  )
}

type Etat = 'a_ranger' | 'range' | 'ignore'
const ETATS: { cle: Etat; label: string }[] = [
  { cle: 'a_ranger', label: 'À ranger' }, { cle: 'range', label: 'Rangées' }, { cle: 'ignore', label: 'Ignorées' },
]

interface PanneauProps {
  compteId?: string
  onChange: () => void
  onFermer: () => void
}

/** Le panneau de la tuile « PJ à ranger ». */
export default function PiecesARanger({ compteId, onChange, onFermer }: PanneauProps) {
  const toast = useToast()
  const [etat, setEtat] = useState<Etat>('a_ranger')
  const [liste, setListe] = useState<MailPiece[] | null>(null)
  const [sures, setSures] = useState(0)
  const [busy, setBusy] = useState(false)

  const charger = useCallback(() => {
    mailApi.pieces({ compte_id: compteId || undefined, etat })
      .then(r => { setListe(r.pieces); setSures(r.sures) })
      .catch(e => { setListe([]); toast.error(extractApiError(e, 'Pièces jointes illisibles')) })
  }, [compteId, etat, toast])
  useEffect(() => { charger() }, [charger])

  // Une proposition ou un rangement en route : on repasse toutes les 10 s, sans recharger la page.
  const attendre = liste ? enAttente(liste) : false
  useEffect(() => {
    if (!attendre) return
    const t = window.setInterval(() => { charger(); onChange() }, 10_000)
    return () => window.clearInterval(t)
  }, [attendre, charger, onChange])

  const apres = () => { charger(); onChange() }

  const validerSures = async () => {
    const ids = (liste ?? []).filter(p => p.sure).map(p => p.id)
    if (!ids.length) return
    const n = ids.length
    if (!await confirmerTexte(`Ranger ${n} pièce${n > 1 ? 's' : ''} jointe${n > 1 ? 's' : ''} ?\n`
      + 'Chacune part dans le dossier proposé, sous le nom proposé ; une copie exacte est seulement liée à sa fiche.',
    'Ranger')) return
    setBusy(true)
    try {
      const r = await mailApi.rangerPiecesSures(ids)
      toast.success(`${r.jobs.length} rangement${r.jobs.length > 1 ? 's' : ''} lancé${r.jobs.length > 1 ? 's' : ''}`
        + (r.ignorees ? ` — ${r.ignorees} laissée${r.ignorees > 1 ? 's' : ''}` : ''))
      apres()
    } catch (e) { toast.error(extractApiError(e)) } finally { setBusy(false) }
  }

  return (
    <section className="min-h-0 flex-1 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden" aria-label="Pièces jointes à ranger">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-gray-100 text-sm">
        <Paperclip size={15} className="text-gray-500" />
        <strong className="text-gray-800">Pièces jointes</strong>
        <div className="flex gap-1">
          {ETATS.map(e => (
            <button key={e.cle} type="button" onClick={() => setEtat(e.cle)} aria-pressed={etat === e.cle}
              className={clsx('text-xs px-2 py-0.5 rounded-full border',
                etat === e.cle ? 'border-blue-400 bg-blue-50 text-blue-800' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
              {e.label}
            </button>
          ))}
        </div>
        <span className="text-xs text-gray-500">l'IA locale propose, vous rangez — rien n'est écrit sans un clic</span>
        <div className="ml-auto flex items-center gap-2">
          {etat === 'a_ranger' && (
            <button type="button" onClick={() => void validerSures()} disabled={busy || sures === 0}
              title="Les propositions au-dessus du seuil des scans, sans document presque identique ; les copies exactes sont liées"
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50">
              {busy ? <Loader2 size={12} className="animate-spin" /> : <CheckCheck size={12} />} Valider les PJ sûres ({sures})
            </button>
          )}
          <button type="button" onClick={onFermer} className="flex items-center gap-1 text-xs text-gray-600 hover:text-blue-700">
            <ArrowLeft size={12} /> Retour aux mails
          </button>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-3 grid gap-2 md:grid-cols-2 content-start">
        {liste === null && <p className="text-sm text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Chargement…</p>}
        {liste?.length === 0 && (
          <p className="text-sm text-gray-400 md:col-span-2 text-center py-6">
            {etat === 'a_ranger' ? 'Aucune pièce jointe à ranger dans la fenêtre relevée.'
              : etat === 'range' ? 'Aucune pièce jointe rangée.' : 'Aucune pièce jointe ignorée.'}
          </p>
        )}
        {liste?.map(p => <CartePiece key={p.id} piece={p} avecMail onChange={apres} />)}
      </div>
    </section>
  )
}

/** Les PJ d'un mail, dans le volet de lecture : mêmes cartes, mêmes gestes. */
export function PiecesDuMail({ mailId, onChange }: { mailId: string; onChange: () => void }) {
  const [liste, setListe] = useState<MailPiece[]>([])
  const charger = useCallback(() => {
    mailApi.pieces({ mail_id: mailId }).then(r => setListe(r.pieces)).catch(() => setListe([]))
  }, [mailId])
  useEffect(() => { charger() }, [charger])
  const attendre = enAttente(liste)
  useEffect(() => {
    if (!attendre) return
    const t = window.setInterval(charger, 10_000)
    return () => window.clearInterval(t)
  }, [attendre, charger])
  if (!liste.length) return null
  return (
    <div className="px-4 py-2 border-b border-gray-100 flex flex-col gap-1.5 bg-gray-50/60">
      <p className="text-[11px] text-gray-500 flex items-center gap-1">
        <FolderInput size={11} /> Pièce{liste.length > 1 ? 's' : ''} jointe{liste.length > 1 ? 's' : ''} à ranger dans la GED
      </p>
      {liste.map(p => <CartePiece key={p.id} piece={p} onChange={() => { charger(); onChange() }} />)}
    </div>
  )
}
