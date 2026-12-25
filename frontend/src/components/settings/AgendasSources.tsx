/**
 * Paramètres › Agendas et contacts › « Agendas affichés » (plan mails/agenda, D5, 26/11/2026)
 * ==========================================================================================
 * Les agendas de la vue unique : ceux des comptes DAV (Synology Calendar, réseau local) et les
 * abonnements iCal par adresse (agenda Gmail : « adresse secrète au format iCal »). Un abonnement
 * iCal est une SORTIE INTERNET : confirmée avant le premier appel ; l'adresse est chiffrée et n'est
 * jamais réaffichée. L'« agenda Matothèque » reçoit les rendez-vous créés dans Matothèque. Un agenda CalDAV trop
 * lent à relire (PRO-MIS, 30/11/2026) peut être RELU par son lien iCal ; l'écriture reste en CalDAV.
 */
import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Check, Link2, Loader2, Pencil, RefreshCw, Trash2, X } from 'lucide-react'
import { agendaApi, extractApiError, type AgendaDossier, type AgendaSource } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import Interrupteur from '../common/Interrupteur'

function hote(url: string): string {
  try {
    return new URL(url.replace(/^webcal:/i, 'https:')).host
  } catch {
    return 'ce fournisseur'
  }
}

export default function AgendasSources({ version = 0, apresChangement }: {
  /** Change quand un interrupteur d'un compte (au-dessus) a bougé : la liste se relit. */
  version?: number
  apresChangement?: () => void
} = {}) {
  const toast = useToast()
  const [sources, setSources] = useState<AgendaSource[]>([])
  const [dossiers, setDossiers] = useState<AgendaDossier[]>([])
  const [occupe, setOccupe] = useState<string | null>(null)
  const [ics, setIcs] = useState({ libelle: '', url: '', intervalle: '60' })
  // Lien iCal de relecture saisi, par agenda CalDAV.
  const [lecture, setLecture] = useState<Record<string, string>>({})

  const charger = useCallback(() => agendaApi.sources().then(r => {
    setSources(r.sources)
    setDossiers(r.dossiers ?? [])
  }).catch(e => toast.error(extractApiError(e))), [toast])

  useEffect(() => { charger() }, [charger, version])

  const agir = async (cle: string, action: () => Promise<unknown>, succes?: string) => {
    setOccupe(cle)
    try {
      await action()
      if (succes) toast.success(succes)
      await charger()
      apresChangement?.()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(null)
    }
  }

  /** Coche / décoche un dossier, puis resynchronise : la publication des jalons se fait à la synchro. */
  const basculerDossier = (s: AgendaSource, id: string, coche: boolean) => {
    const voulus = coche ? [...s.jalons_dossiers, id] : s.jalons_dossiers.filter(x => x !== id)
    return agir(s.id, async () => {
      await agendaApi.modifier(s.id, { jalons_dossiers: voulus })
      const r = await agendaApi.synchroniserSource(s.id)
      if (r.erreur) toast.error(r.erreur)
    }, coche ? 'Jalons publiés dans votre agenda' : 'Jalons retirés de votre agenda')
  }

  const ajouterIcs = async () => {
    if (!await confirmerTexte(
      `Matothèque va lire cet agenda sur Internet (${hote(ics.url)}), maintenant puis régulièrement. `
      + "Seule l'adresse est contactée, en lecture : aucun document ni donnée de Matothèque n'est envoyé.", 'Continuer')) return
    await agir('ics', async () => {
      const r = await agendaApi.ajouterIcs(ics.libelle.trim(), ics.url.trim(), Number(ics.intervalle))
      if (r.erreur) toast.error(r.erreur)
      setIcs({ libelle: '', url: '', intervalle: '60' })
    }, 'Agenda ajouté')
  }

  /** Renommer un agenda DANS MATOTHÈQUE (02/12/2026) : « tclement » → « PRO-MIS ». Rien n'est renommé chez le
   *  fournisseur ; le nom sert à la vue Agenda et aux réglages. */
  const [renommage, setRenommage] = useState<{ id: string; valeur: string } | null>(null)
  const renommer = async (s: AgendaSource) => {
    const nom = (renommage?.valeur ?? '').trim()
    if (!nom || nom === s.libelle) { setRenommage(null); return }
    await agir(s.id, () => agendaApi.modifier(s.id, { libelle: nom }), `« ${s.libelle} » s'appelle maintenant « ${nom} »`)
    setRenommage(null)
  }

  const reglerLecture = async (s: AgendaSource, url: string) => {
    if (url && !await confirmerTexte(
      `Matothèque va relire « ${s.libelle} » sur Internet par ce lien iCal (${hote(url)}), maintenant puis régulièrement. `
      + "Seule l'adresse est contactée, en lecture : les rendez-vous créés ici et les jalons continuent de s'écrire en CalDAV.",
      'Continuer')) return
    await agir(s.id, async () => {
      const r = await agendaApi.lectureIcal(s.id, url)
      if (r.erreur) toast.error(r.erreur)
      setLecture(l => ({ ...l, [s.id]: '' }))
    }, url ? 'Agenda relu par son lien iCal' : 'Agenda relu en CalDAV')
  }

  return (
    <div className="flex flex-col gap-3 border-t border-gray-100 pt-3 mt-2">
      <h3 className="text-sm font-semibold text-gray-800">Agendas affichés dans « Agenda »</h3>

      {sources.length === 0 && (
        <p className="text-xs text-gray-500">Aucun agenda pour l'instant : activez l'interrupteur d'un agenda de vos comptes (au-dessus), ou abonnez-vous à une adresse iCal (ci-dessous).</p>
      )}
      <ul className="flex flex-col gap-1.5">
        {sources.map(s => (
          <li key={s.id} className="flex flex-wrap items-center gap-2 text-sm border border-gray-100 rounded-md px-2 py-1.5">
            <input type="color" value={s.couleur} aria-label={`Couleur de ${s.libelle}`}
              onChange={e => agir(s.id, () => agendaApi.modifier(s.id, { couleur: e.target.value }))}
              className="w-6 h-6 p-0 border-0 bg-transparent cursor-pointer" />
            {renommage?.id === s.id ? (
              <form className="flex items-center gap-1" onSubmit={e => { e.preventDefault(); void renommer(s) }}>
                <input autoFocus value={renommage.valeur} maxLength={100} aria-label={`Nouveau nom de ${s.libelle}`}
                  onChange={e => setRenommage({ id: s.id, valeur: e.target.value })}
                  onKeyDown={e => { if (e.key === 'Escape') setRenommage(null) }}
                  className="text-sm border border-gray-300 rounded px-1.5 py-0.5 w-44" />
                <button type="submit" disabled={!renommage.valeur.trim() || occupe === s.id} aria-label="Enregistrer le nom"
                  className="p-1 text-green-700 hover:text-green-800 disabled:opacity-40"><Check size={13} /></button>
                <button type="button" onClick={() => setRenommage(null)} aria-label="Annuler le renommage"
                  className="p-1 text-gray-400 hover:text-gray-700"><X size={13} /></button>
              </form>
            ) : (
              <span className="flex items-center gap-1">
                <span className="font-medium text-gray-800">{s.libelle}</span>
                <button type="button" onClick={() => setRenommage({ id: s.id, valeur: s.libelle })}
                  aria-label={`Renommer ${s.libelle}`} title="Renommer dans Matothèque (rien n'est renommé chez le fournisseur)"
                  className="p-0.5 text-gray-300 hover:text-blue-600"><Pencil size={12} /></button>
              </span>
            )}
            <span className="text-[10px] uppercase text-gray-400">{s.type === 'ics' ? 'iCal · Internet' : s.lecture_ical ? 'CalDAV · relu par iCal' : 'CalDAV'}</span>
            {s.type === 'caldav' && (
              <label className="flex items-center gap-1 text-xs text-gray-600" title="Les rendez-vous créés dans Matothèque s'y écrivent">
                <input type="radio" name="agenda-ecriture" checked={s.ecriture}
                  onChange={() => agir(s.id, () => agendaApi.modifier(s.id, { ecriture: true }), 'Agenda Matothèque choisi')} />
                Agenda Matothèque
              </label>
            )}
            {s.type === 'caldav' && !s.ecriture && (
              <label className="flex items-center gap-1 text-xs text-gray-600"
                title="On peut aussi y poser des rendez-vous depuis Matothèque, en le choisissant à la création. Ses rendez-vous deviennent modifiables ici.">
                <input type="checkbox" checked={!!s.inscriptible} disabled={occupe === s.id}
                  onChange={e => agir(s.id, () => agendaApi.modifier(s.id, { inscriptible: e.target.checked }),
                    e.target.checked ? `On peut poser des rendez-vous dans « ${s.libelle} »` : `« ${s.libelle} » repasse en lecture seule`)} />
                Rendez-vous possibles
              </label>
            )}
            <span className="flex items-center gap-1.5 text-xs text-gray-600">
              <Interrupteur actif={s.actif} occupe={occupe === `actif-${s.id}`}
                libelle={`${s.actif ? 'Masquer' : 'Afficher'} « ${s.libelle} » dans Agenda`}
                onChange={v => agir(`actif-${s.id}`, async () => {
                  await agendaApi.modifier(s.id, { actif: v })
                  if (v) await agendaApi.synchroniserSource(s.id)   // masqué, il n'était plus relu
                }, v ? `« ${s.libelle} » est affiché dans Agenda` : `« ${s.libelle} » est masqué dans Agenda`)} />
              {s.actif ? 'Affiché' : 'Masqué'}
            </span>
            {s.erreur ? (
              <span className="text-xs text-red-600 flex items-center gap-1"><AlertTriangle size={12} /> {s.erreur}</span>
            ) : s.derniere_synchro ? (
              <span className="text-[11px] text-gray-400">
                relu le {new Date(s.derniere_synchro).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
              </span>
            ) : null}
            <span className="ml-auto flex items-center gap-1">
              <button type="button" disabled={occupe === s.id} aria-label={`Synchroniser ${s.libelle}`}
                onClick={() => agir(s.id, async () => {
                  const r = await agendaApi.synchroniserSource(s.id)
                  if (r.erreur) toast.error(r.erreur)
                })}
                className="p-1 text-gray-500 hover:text-blue-600 disabled:opacity-50">
                {occupe === s.id ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />}
              </button>
              <button type="button" aria-label={`Retirer ${s.libelle}`}
                onClick={async () => {
                  if (!await confirmerTexte(`Retirer « ${s.libelle} » de l'agenda de Matothèque ? Rien n'est effacé chez le fournisseur.`)) return
                  await agir(s.id, () => agendaApi.retirer(s.id), 'Agenda retiré')
                }}
                className="p-1 text-gray-400 hover:text-red-600"><Trash2 size={13} /></button>
            </span>
            {s.type === 'caldav' && (
              <div className="basis-full pl-8 text-xs text-gray-600">
                {s.lecture_ical ? (
                  <span className="flex items-center gap-2">
                    Relu par son lien iCal (plus rapide) ; l'écriture reste en CalDAV.
                    <button type="button" disabled={occupe === s.id} onClick={() => reglerLecture(s, '')}
                      className="text-blue-600 hover:underline disabled:opacity-50">Revenir à la relecture CalDAV</button>
                  </span>
                ) : (
                  <details>
                    <summary className="cursor-pointer text-gray-500">
                      Relire par un lien iCal… <span className="text-gray-400">(si le serveur met trop de temps à envoyer l'agenda)</span>
                    </summary>
                    <form className="mt-1 flex flex-wrap items-center gap-2"
                      onSubmit={e => { e.preventDefault(); const u = (lecture[s.id] ?? '').trim(); if (u) reglerLecture(s, u) }}>
                      <input value={lecture[s.id] ?? ''} onChange={e => setLecture(l => ({ ...l, [s.id]: e.target.value }))}
                        placeholder="https://…/ics.php?token=… (le lien « Complet » de PRO-MIS par exemple)"
                        aria-label={`Lien iCal de relecture de ${s.libelle}`}
                        className="flex-1 min-w-[16rem] text-xs border border-gray-200 rounded-md px-2 py-1" />
                      <button type="submit" disabled={occupe === s.id || !(lecture[s.id] ?? '').trim()}
                        className="text-xs px-2.5 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
                        Utiliser ce lien
                      </button>
                    </form>
                    <p className="mt-1 text-[11px] text-gray-400">
                      Le lien est chiffré et n'est jamais réaffiché. Si un abonnement iCal du même agenda existe déjà
                      ci-dessous, retirez-le : sinon ses rendez-vous s'affichent en double.
                    </p>
                  </details>
                )}
              </div>
            )}
            {s.ecriture && s.type === 'caldav' && dossiers.length > 0 && (
              <div className="basis-full flex flex-col gap-1 pl-8 pt-1">
                <p className="text-[11px] text-gray-500">
                  Jalons des dossiers publiés dans cet agenda (donc sur le téléphone) — seulement ceux à date précise :
                </p>
                <div className="flex flex-wrap gap-x-3 gap-y-1">
                  {dossiers.map(d => (
                    <label key={d.id} className="flex items-center gap-1 text-xs text-gray-700">
                      <input type="checkbox" disabled={occupe === s.id} checked={s.jalons_dossiers.includes(d.id)}
                        onChange={e => basculerDossier(s, d.id, e.target.checked)} />
                      {d.titre} <span className="text-gray-400">({d.jalons_dates} daté{d.jalons_dates > 1 ? 's' : ''})</span>
                    </label>
                  ))}
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>


      <form className="flex flex-col gap-2 border border-gray-100 rounded-md p-2"
        onSubmit={e => { e.preventDefault(); if (ics.libelle.trim() && ics.url.trim()) ajouterIcs() }}>
        <p className="text-xs text-gray-600 flex items-center gap-1"><Link2 size={12} /> S'abonner à un agenda par son adresse iCal</p>
        <p className="text-[11px] text-gray-400 leading-relaxed">
          Agenda Google : dans Google Agenda (sur ordinateur), ⚙ Paramètres › choisir l'agenda › « Intégrer l'agenda » ›
          copier l'<strong>adresse secrète au format iCal</strong>. Elle reste chiffrée dans Matothèque et n'est jamais
          réaffichée. Lecture seule : les rendez-vous se modifient dans Google.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-[1fr_2fr_auto] gap-2">
          <input value={ics.libelle} onChange={e => setIcs(x => ({ ...x, libelle: e.target.value }))}
            placeholder="Nom (ex. Gmail famille)" aria-label="Nom de l'agenda"
            className="border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
          <input value={ics.url} onChange={e => setIcs(x => ({ ...x, url: e.target.value }))}
            placeholder="https://calendar.google.com/calendar/ical/…/basic.ics" aria-label="Adresse iCal"
            autoComplete="off" className="border border-gray-200 rounded-md px-2 py-1.5 text-sm" />
          <select value={ics.intervalle} onChange={e => setIcs(x => ({ ...x, intervalle: e.target.value }))}
            aria-label="Relire toutes les" className="border border-gray-200 rounded-md px-2 py-1.5 text-sm">
            <option value="30">toutes les 30 min</option>
            <option value="60">toutes les heures</option>
            <option value="240">toutes les 4 h</option>
            <option value="1440">une fois par jour</option>
          </select>
        </div>
        <button type="submit" disabled={occupe === 'ics' || !ics.libelle.trim() || !ics.url.trim()}
          className="self-start flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
          {occupe === 'ics' && <Loader2 size={12} className="animate-spin" />} Vérifier et ajouter
        </button>
      </form>
    </div>
  )
}
