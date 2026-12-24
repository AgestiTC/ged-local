/**
 * ArchiverMail — « Archiver dans la GED » un mail (plan mails-ecrire-boite, étape 2).
 *
 * Le mail d'origine (`.eml`) est relu sur la boîte, examiné par l'antivirus, écrit sur le NAS puis indexé comme
 * un document — rien n'est écrit ni effacé dans la boîte. Dossier proposé (B7) : à côté des pièces jointes déjà
 * rangées de ce mail, sinon `<racine d'archivage>/Mails/<Catégorie>/<AAAA>` (racine réglée dans Paramètres ›
 * Communication) ; sinon la personne choisit un dossier de ses profils de rangement. Le nom est modifiable.
 * `ArchiveDuMail` : l'état sous le mail (en cours, archivé → fiche GED, erreur) et « Annuler » (quarantaine).
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Archive, FolderInput, Loader2, Undo2 } from 'lucide-react'
import Fenetre from '../common/Fenetre'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'
import { extractApiError, mailApi, type MailArchivage, type MailArchive, type MailPieceProfil, type MailResume } from '../../api'

const ORIGINES: Record<string, string> = {
  pieces: 'à côté des pièces jointes déjà rangées de ce mail',
  racine: 'sous la racine d’archivage (Paramètres › Communication)',
}

export default function ArchiverMail({ mail, onFermer, onDemande }: {
  mail: MailResume; onFermer: () => void; onDemande: () => void
}) {
  const toast = useToast()
  const [info, setInfo] = useState<MailArchivage | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [nom, setNom] = useState('')
  const [autre, setAutre] = useState(false)
  const [profils, setProfils] = useState<MailPieceProfil[] | null>(null)
  const [profilId, setProfilId] = useState('')
  const [dossier, setDossier] = useState('')
  const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    let actif = true
    mailApi.archivage(mail.id)
      .then(r => { if (actif) { setInfo(r); setNom(r.nom_propose); if (!r.dossier_propose) setAutre(true) } })
      .catch(e => { if (actif) setErreur(extractApiError(e)) })
    return () => { actif = false }
  }, [mail.id])

  useEffect(() => {
    if (!autre || profils) return
    let actif = true
    mailApi.destinationsPieces().then(liste => {
      if (!actif) return
      setProfils(liste)
      if (liste[0]) { setProfilId(liste[0].id); setDossier(liste[0].dossiers[0] ?? '') }
    }).catch(e => { if (actif) setErreur(extractApiError(e, 'Dossiers illisibles')) })
    return () => { actif = false }
  }, [autre, profils])

  const profilChoisi = profils?.find(x => x.id === profilId)
  const pret = info !== null && (autre ? Boolean(profilId && dossier) : Boolean(info.dossier_propose))

  const archiver = async () => {
    setEnvoi(true)
    try {
      await mailApi.archiver(mail.id, autre ? { profil_id: profilId, dossier, nom: nom.trim() || undefined }
        : { nom: nom.trim() || undefined })
      toast.success('Archivage lancé : le mail sera écrit dans le dossier puis indexé dans la GED.')
      onDemande()
      onFermer()
    } catch (e) {
      toast.error(extractApiError(e, 'Archivage impossible'))
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <Fenetre titre="Archiver ce mail dans la GED" onFermer={onFermer}>
      <p className="text-xs text-gray-500 mb-3 break-words">
        Mail : <span className="text-gray-700">{mail.objet || '(sans objet)'}</span>
        {mail.expediteur_nom || mail.expediteur ? ` — ${mail.expediteur_nom || mail.expediteur}` : ''}
      </p>
      {!info && !erreur && (
        <p className="flex items-center gap-2 text-sm text-gray-500 py-6 justify-center">
          <Loader2 size={16} className="animate-spin" /> Lecture…
        </p>
      )}
      {erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-md p-3">{erreur}</p>}
      {info?.archive && info.archive.statut !== 'erreur' && (
        <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md p-3">
          {info.archive.statut === 'archive' ? 'Ce mail est déjà archivé dans la GED.' : 'L’archivage de ce mail est déjà en cours.'}
        </p>
      )}
      {info && (!info.archive || info.archive.statut === 'erreur') && (
        <form className="flex flex-col gap-3 text-sm" onSubmit={e => { e.preventDefault(); if (pret) void archiver() }}>
          {info.archive?.statut === 'erreur' && info.archive.erreur && (
            <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-md p-2">Dernier essai : {info.archive.erreur}</p>
          )}
          {info.dossier_propose ? (
            <label className="flex items-start gap-2">
              <input type="radio" name="archive-dossier" checked={!autre} onChange={() => setAutre(false)} className="mt-1" />
              <span className="min-w-0">
                <span className="font-medium">Dossier proposé</span>
                <span className="block text-xs text-gray-500">{ORIGINES[info.origine] ?? ''}</span>
                <span className="block text-xs font-mono break-all text-gray-700">{info.dossier_propose}</span>
              </span>
            </label>
          ) : (
            <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-md p-2">
              Aucun dossier proposé : ce mail n’a pas de pièce jointe rangée et aucune racine d’archivage n’est réglée
              (<Link to="/parametres#set-mails-auto" className="underline">Paramètres › Communication</Link>). Choisissez un dossier ci-dessous.
            </p>
          )}
          <label className="flex items-start gap-2">
            <input type="radio" name="archive-dossier" checked={autre} onChange={() => setAutre(true)} className="mt-1"
              disabled={!info.dossier_propose} />
            <span className="flex items-center gap-1 font-medium"><FolderInput size={12} /> Autre dossier…</span>
          </label>
          {autre && (
            <div className="ml-6 flex flex-col gap-2">
              {!profils && !erreur && <p className="text-xs text-gray-400 flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> Lecture des dossiers…</p>}
              {profils?.length === 0 && <p className="text-xs text-amber-800">Aucun profil de rangement : créez-en un (Paramètres › Scans).</p>}
              {profils && profils.length > 0 && (
                <>
                  <label className="flex flex-col gap-0.5 text-xs">
                    <span className="text-gray-600">Profil de rangement</span>
                    <select value={profilId} aria-label="Profil de rangement" className="border border-gray-200 rounded-md px-2 py-1.5 text-sm bg-white"
                      onChange={e => { setProfilId(e.target.value); setDossier(profils.find(x => x.id === e.target.value)?.dossiers[0] ?? '') }}>
                      {profils.map(x => <option key={x.id} value={x.id}>{x.nom}</option>)}
                    </select>
                  </label>
                  <label className="flex flex-col gap-0.5 text-xs">
                    <span className="text-gray-600">Dossier</span>
                    <select value={dossier} onChange={e => setDossier(e.target.value)} aria-label="Dossier"
                      className="border border-gray-200 rounded-md px-2 py-1.5 text-sm bg-white font-mono">
                      {(profilChoisi?.dossiers ?? []).map(d => <option key={d} value={d}>{d}</option>)}
                    </select>
                  </label>
                </>
              )}
            </div>
          )}
          <label className="flex flex-col gap-0.5 text-xs">
            <span className="text-gray-600">Nom du fichier</span>
            <input value={nom} onChange={e => setNom(e.target.value)} aria-label="Nom du fichier"
              className="border border-gray-200 rounded-md px-2 py-1.5 text-sm font-mono" />
          </label>
          <p className="text-[11px] text-gray-400">
            Le mail d’origine est relu sur la boîte, examiné par l’antivirus, écrit dans le dossier puis indexé : il se retrouve
            dans la GED par une recherche sur un mot du message. Rien n’est modifié dans la boîte. Annulable : le fichier part
            en quarantaine et la fiche est retirée.
          </p>
          <div className="flex gap-2">
            <button type="submit" disabled={envoi || !pret}
              className="flex items-center gap-1.5 text-sm px-4 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
              {envoi ? <Loader2 size={13} className="animate-spin" /> : <Archive size={13} />} Archiver
            </button>
            <button type="button" onClick={onFermer} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">Fermer</button>
          </div>
        </form>
      )}
    </Fenetre>
  )
}

/** L'état d'archivage sous le mail : en cours, archivé (fiche GED, Annuler), ou en erreur (motif). */
export function ArchiveDuMail({ archive, onChange }: { archive: MailArchive | null | undefined; onChange: () => void }) {
  const toast = useToast()
  const [occupe, setOccupe] = useState(false)
  if (!archive || archive.statut === 'annule') return null
  const annuler = async () => {
    if (!await confirmerTexte('Annuler l’archivage ? Le fichier part en quarantaine (DOUBLON-MATOTEQUE, à côté de son dossier) et la fiche est retirée de la GED.',
      'Annuler l’archivage', 'Garder')) return
    setOccupe(true)
    try {
      await mailApi.annulerArchive(archive.id)
      toast.success('Archivage annulé : fichier en quarantaine, fiche retirée.')
      onChange()
    } catch (e) {
      toast.error(extractApiError(e, 'Annulation impossible'))
    } finally {
      setOccupe(false)
    }
  }
  return (
    <div className="mx-4 my-2 flex flex-wrap items-center gap-2 text-xs rounded-md border border-sky-200 bg-sky-50 px-2.5 py-1.5 text-sky-900">
      <Archive size={12} className="shrink-0" />
      {archive.statut === 'en_cours' && <span className="flex items-center gap-1"><Loader2 size={11} className="animate-spin" /> Archivage dans la GED en cours…</span>}
      {archive.statut === 'archive' && (
        <>
          <span>Archivé dans la GED{archive.chemin ? <> — <span className="font-mono break-all">{archive.chemin}</span></> : null}</span>
          {archive.erreur && <span className="text-amber-800">({archive.erreur})</span>}
          {archive.document_id && <Link to={`/ged?doc=${archive.document_id}`} className="underline hover:text-sky-950">Voir la fiche</Link>}
          <button type="button" onClick={() => void annuler()} disabled={occupe}
            className="ml-auto inline-flex items-center gap-1 underline underline-offset-2 hover:text-sky-950 disabled:opacity-60">
            <Undo2 size={11} /> Annuler l’archivage
          </button>
        </>
      )}
      {archive.statut === 'erreur' && <span className="text-red-700">Archivage impossible : {archive.erreur ?? 'réessayez.'}</span>}
    </div>
  )
}
