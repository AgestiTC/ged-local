/**
 * Page Contacts — la base commune (plan mails/agenda, D4, 25/11/2026)
 * ==================================================================
 * Les carnets CardDAV de vos comptes (Synology Contacts, réglés dans Paramètres › Agendas et contacts)
 * dans une seule liste. Créer, modifier, supprimer écrit SUR LE SERVEUR : la fiche apparaît sur
 * Android (DAVx⁵), et ce qui est fait sur le téléphone revient ici à la synchro (toutes les 15 min,
 * ou « Synchroniser »). Les doublons (même e-mail, même téléphone) sont PROPOSÉS à la fusion ;
 * c'est vous qui décidez laquelle garder.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { clsx } from 'clsx'
import BarreRetour from '../components/common/BarreRetour'
import { VOLET_PLEIN_ECRAN } from '../utils/voletPleinEcran'
import { useRetourFerme } from '../hooks/useRetourFerme'
import {
  AlertTriangle, BookUser, Building2, Cake, CalendarDays, Copy, Loader2, Mail, MapPin, Pencil, Phone, Plus, RefreshCw,
  Search, Trash2, Users, X,
} from 'lucide-react'
import {
  agendaApi, contactsApi, extractApiError, type AgendaEvenement, type Contact, type ContactChamps, type ContactsListe,
} from '../api'
import { useToast } from '../components/common/Toast'
import { confirmerTexte } from '../components/common/Confirmation'
import { champsDepuisInvitation, couleurAvatar, initiales, lienTel, lignes, sousTitre } from '../utils/contacts'
import { plage } from '../utils/agenda'
import LiensDuContact from '../components/contacts/LiensDuContact'
import { useModuleOuvert } from '../hooks/useModuleOuvert'

type Groupe = { raisons: string[]; contacts: Contact[] }

export default function ContactsPage() {
  const toast = useToast()
  // Liens depuis l'agenda, un mail ou un intervenant Nounou : « ?id=…&q=… » ouvre une fiche,
  // « ?nouveau=1&nom=…&email=…&telephone=… » en prépare une.
  const [params] = useSearchParams()
  const [liste, setListe] = useState<ContactsListe | null>(null)
  const [recherche, setRecherche] = useState(() => params.get('q') ?? '')
  const [choisi, setChoisi] = useState<string | null>(() => params.get('id'))
  const [edition, setEdition] = useState<'nouveau' | 'modifier' | null>(() => (params.get('nouveau') ? 'nouveau' : null))
  const [preRempli] = useState(() => (params.get('nouveau')
    ? champsDepuisInvitation(params.get('nom'), params.get('email'), params.get('telephone')) : undefined))
  const [groupes, setGroupes] = useState<Groupe[]>([])
  const [voirDoublons, setVoirDoublons] = useState(false)
  const [synchro, setSynchro] = useState(false)

  const charger = useCallback(async () => {
    try {
      setListe(await contactsApi.lister(recherche.trim() || undefined))
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }, [recherche, toast])

  const chargerDoublons = useCallback(() => contactsApi.doublons().then(setGroupes).catch(() => {}), [])

  useEffect(() => {
    const t = window.setTimeout(charger, recherche ? 250 : 0)
    return () => window.clearTimeout(t)
  }, [charger, recherche])
  useEffect(() => { chargerDoublons() }, [chargerDoublons])

  const carnets = useMemo(() => (liste?.comptes ?? []).flatMap(c => c.carnets.map(k => ({ ...k, compte: c.libelle }))),
    [liste])
  const contact = liste?.contacts.find(c => c.id === choisi) ?? null
  useRetourFerme(!!(edition || contact), () => { setEdition(null); setChoisi(null) })

  const synchroniser = async () => {
    setSynchro(true)
    try {
      const r = await contactsApi.synchroniser()
      const erreurs = r.filter(x => x.erreur)
      erreurs.forEach(x => toast.error(`${x.compte} : ${x.erreur}`))
      if (!erreurs.length) toast.success('Contacts synchronisés')
      await charger()
      await chargerDoublons()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSynchro(false)
    }
  }

  const apresEcriture = async (c: Contact) => {
    setEdition(null)
    setChoisi(c.id)
    await charger()
    await chargerDoublons()
  }

  const supprimer = async (c: Contact) => {
    if (!await confirmerTexte(`Supprimer « ${c.nom_affiche} » ? La fiche disparaît aussi du téléphone et des autres appareils.`,
      'Supprimer')) return
    try {
      await contactsApi.supprimer(c.id)
      setChoisi(null)
      toast.success('Contact supprimé')
      await charger()
      await chargerDoublons()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  const fusionner = async (garder: Contact, retirer: Contact) => {
    if (!await confirmerTexte(`Garder « ${garder.nom_affiche} » et y ajouter ce que « ${retirer.nom_affiche} » a en plus `
      + "(e-mails, téléphones, adresses, note) ? L'autre fiche sera supprimée.", 'Fusionner')) return
    try {
      const r = await contactsApi.fusionner(garder.id, retirer.id)
      toast.success('Fiches fusionnées')
      setChoisi(r.id)
      await charger()
      await chargerDoublons()
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  if (liste && carnets.length === 0) {
    return (
      <div className="max-w-xl mx-auto mt-16 text-center flex flex-col items-center gap-3">
        <BookUser size={40} className="text-gray-300" />
        <h1 className="text-lg font-semibold text-gray-800">Aucun carnet d'adresses</h1>
        <p className="text-sm text-gray-500">
          Connectez votre serveur de contacts (Synology Contacts…) et cliquez « Tester » : ses carnets apparaîtront ici,
          et ce que vous y faites se retrouvera sur votre téléphone.
        </p>
        <Link to="/settings?section=set-dav" className="mt-2 px-4 py-2 rounded-md bg-blue-600 text-white text-sm hover:bg-blue-700">
          Paramètres › Agendas et contacts
        </Link>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3 p-3 lg:p-4 lg:h-[calc(100vh-5rem)] lg:min-h-[480px]">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold text-gray-800 flex items-center gap-2 mr-2"><BookUser size={20} /> Contacts</h1>
        <label className="relative flex-1 min-w-[180px] max-w-sm">
          <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={recherche} onChange={e => setRecherche(e.target.value)} placeholder="Nom, organisation, e-mail, téléphone…"
            className="w-full text-sm border border-gray-200 rounded-md pl-7 pr-2 py-1.5" />
        </label>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {groupes.length > 0 && (
            <button type="button" onClick={() => setVoirDoublons(v => !v)}
              className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100">
              <Copy size={13} /> {groupes.length} doublon{groupes.length > 1 ? 's' : ''} possible{groupes.length > 1 ? 's' : ''}
            </button>
          )}
          <button type="button" onClick={synchroniser} disabled={synchro}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-60">
            <RefreshCw size={13} className={clsx(synchro && 'animate-spin')} /> Synchroniser
          </button>
          <button type="button" onClick={() => { setEdition('nouveau'); setChoisi(null) }}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700">
            <Plus size={13} /> Nouveau contact
          </button>
        </div>
      </div>

      {(liste?.comptes ?? []).filter(c => c.erreur).map(c => (
        <p key={c.id} className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-1.5 flex items-center gap-2">
          <AlertTriangle size={13} /> <strong>{c.libelle}</strong> : {c.erreur}
        </p>
      ))}

      {voirDoublons && groupes.length > 0 && (
        <PanneauDoublons groupes={groupes} onFusionner={fusionner} onFermer={() => setVoirDoublons(false)} />
      )}

      <div className="lg:flex-1 lg:min-h-0 grid grid-cols-1 lg:grid-cols-[minmax(300px,2fr)_3fr] gap-3">
        <section className="min-h-0 flex flex-col border border-gray-200 rounded-lg bg-white overflow-hidden">
          <div className="px-3 py-2 border-b border-gray-100 text-xs text-gray-500">
            {liste ? `${liste.total} contact${liste.total > 1 ? 's' : ''}` : 'Chargement…'}
          </div>
          <ul className="lg:flex-1 lg:overflow-y-auto divide-y divide-gray-100">
            {!liste && <li className="p-4 text-sm text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Chargement…</li>}
            {liste && liste.contacts.length === 0 && (
              <li className="p-6 text-sm text-gray-400 text-center">Aucun contact{recherche ? ' pour cette recherche' : ''}.</li>
            )}
            {liste?.contacts.map(c => (
              <li key={c.id}>
                <button type="button" onClick={() => { setChoisi(c.id); setEdition(null) }}
                  className={clsx('w-full text-left px-3 py-2 flex items-center gap-3 hover:bg-gray-50',
                    choisi === c.id && 'bg-blue-50 hover:bg-blue-50')}>
                  <span className={clsx('w-8 h-8 rounded-full flex items-center justify-center text-xs font-semibold shrink-0',
                    couleurAvatar(c.nom_affiche))}>{initiales(c.nom_affiche)}</span>
                  <span className="min-w-0">
                    <span className="block text-sm text-gray-900 truncate">{c.nom_affiche}</span>
                    <span className="block text-xs text-gray-500 truncate">{sousTitre(c)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        {/* Sous `lg`, la fiche ou le formulaire couvre l'écran ; la liste reste dessous, à la même hauteur. */}
        <section className={clsx('min-h-0 overflow-y-auto lg:block lg:static lg:z-auto border-gray-200 lg:border lg:rounded-lg bg-white',
          edition || contact ? VOLET_PLEIN_ECRAN : 'hidden')}>
          {(edition || contact) && (
            <BarreRetour libelle="Contacts" onRetour={() => { setEdition(null); setChoisi(null) }} className="sticky top-0 z-10 lg:hidden" />
          )}
          {/* Attendre les carnets : ouvert depuis un lien (« Créer le contact »), le formulaire choisirait sinon un carnet vide. */}
          {edition === 'nouveau' && carnets.length > 0 && (
            <FormulaireContact carnets={carnets} initial={preRempli} onAnnuler={() => setEdition(null)}
              onEnregistre={apresEcriture} />
          )}
          {edition === 'modifier' && contact && (
            <FormulaireContact key={contact.id} contact={contact} carnets={carnets} onAnnuler={() => setEdition(null)}
              onEnregistre={apresEcriture} />
          )}
          {!edition && contact && (
            <FicheContact c={contact} onModifier={() => setEdition('modifier')} onSupprimer={() => supprimer(contact)} />
          )}
          {!edition && !contact && (
            <div className="h-full flex flex-col items-center justify-center text-sm text-gray-400 gap-2 p-8">
              <Users size={28} className="text-gray-300" /> Choisissez un contact.
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

function FicheContact({ c, onModifier, onSupprimer }: { c: Contact; onModifier: () => void; onSupprimer: () => void }) {
  return (
    <div className="p-4 flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <span className={clsx('w-12 h-12 shrink-0 rounded-full flex items-center justify-center text-base font-semibold',
          couleurAvatar(c.nom_affiche))}>{initiales(c.nom_affiche)}</span>
        <div className="min-w-0">
          <h2 className="text-base font-semibold text-gray-900 break-words">{c.nom_affiche}</h2>
          {c.organisation && <p className="text-xs text-gray-500 flex items-center gap-1"><Building2 size={11} /> {c.organisation}</p>}
          <p className="text-[11px] text-gray-400">Carnet : {c.carnet_nom || c.carnet_url}</p>
        </div>
        <div className="ml-auto flex gap-1.5">
          <button type="button" onClick={onModifier}
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50">
            <Pencil size={12} /> Modifier
          </button>
          <button type="button" onClick={onSupprimer} aria-label="Supprimer"
            className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-red-600 hover:bg-red-50">
            <Trash2 size={12} />
          </button>
        </div>
      </div>
      <dl className="flex flex-col gap-2 text-sm">
        {c.emails.map(e => (
          <div key={e} className="flex items-center gap-2"><Mail size={13} className="text-gray-400" />
            <a href={`mailto:${e}`} className="text-blue-700 hover:underline break-all max-lg:py-2.5">{e}</a></div>
        ))}
        {c.telephones.map(t => (
          <div key={t} className="flex items-center gap-2"><Phone size={13} className="text-gray-400" />
            <a href={lienTel(t)} className="text-blue-700 hover:underline max-lg:py-2.5">{t}</a></div>
        ))}
        {c.adresses.map(a => (
          <div key={a} className="flex items-center gap-2 text-gray-700"><MapPin size={13} className="text-gray-400" /> {a}</div>
        ))}
        {c.anniversaire && (
          <div className="flex items-center gap-2 text-gray-700"><Cake size={13} className="text-gray-400" />
            {new Date(`${c.anniversaire}T12:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}</div>
        )}
      </dl>
      {c.note && <p className="text-sm text-gray-600 whitespace-pre-wrap border-t border-gray-100 pt-3">{c.note}</p>}
      {c.emails.length > 0 && <RendezVousDuContact key={c.id} contactId={c.id} />}
      {(c.emails.length > 0 || c.telephones.length > 0) && <LiensDuContact key={`l-${c.id}`} contactId={c.id} />}
    </div>
  )
}

/** Les RDV de mes agendas où ce contact figure (par e-mail) ; rien affiché s'il n'y en a aucun. */
function RendezVousDuContact({ contactId }: { contactId: string }) {
  const [r, setR] = useState<{ a_venir: AgendaEvenement[]; passes: AgendaEvenement[] } | null>(null)
  // Agenda fermé à la personne (plan menus par personne) : pas de rendez-vous à montrer.
  const agendaOuvert = useModuleOuvert('agenda')
  useEffect(() => {
    if (!agendaOuvert) { setR(null); return }
    let vivant = true
    agendaApi.duContact(contactId).then(x => { if (vivant) setR(x) }).catch(() => { if (vivant) setR(null) })
    return () => { vivant = false }
  }, [contactId, agendaOuvert])
  if (!r || (r.a_venir.length === 0 && r.passes.length === 0)) return null
  const ligne = (e: AgendaEvenement) => {
    const jour = new Date(e.journee ? `${e.debut.slice(0, 10)}T12:00:00` : e.debut)
    const cle = e.journee ? e.debut.slice(0, 10)
      : `${jour.getFullYear()}-${String(jour.getMonth() + 1).padStart(2, '0')}-${String(jour.getDate()).padStart(2, '0')}`
    return (
      <li key={e.id}>
        <Link to={`/agenda?jour=${cle}`} className="flex items-baseline gap-2 text-sm hover:underline">
          <span className="text-xs text-gray-500 shrink-0 w-28">
            {jour.toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })} · {plage(e)}
          </span>
          <span className="text-gray-800 truncate">{e.titre}</span>
        </Link>
      </li>
    )
  }
  return (
    <div className="border-t border-gray-100 pt-3 flex flex-col gap-2">
      <p className="text-xs text-gray-500 flex items-center gap-1.5"><CalendarDays size={13} /> Rendez-vous</p>
      {r.a_venir.length > 0 && <ul className="flex flex-col gap-1">{r.a_venir.map(ligne)}</ul>}
      {r.passes.length > 0 && (
        <>
          <p className="text-[11px] text-gray-400">Derniers</p>
          <ul className="flex flex-col gap-1 opacity-70">{r.passes.map(ligne)}</ul>
        </>
      )}
    </div>
  )
}

function FormulaireContact({ contact, carnets, initial, onAnnuler, onEnregistre }: {
  contact?: Contact; carnets: { url: string; nom: string | null; compte: string }[]
  initial?: { prenom: string; nom: string; emails: string; telephones?: string }
  onAnnuler: () => void; onEnregistre: (c: Contact) => void
}) {
  const toast = useToast()
  const [carnet, setCarnet] = useState(carnets[0]?.url ?? '')
  const [v, setV] = useState({
    prenom: contact?.prenom ?? initial?.prenom ?? '', nom: contact?.nom ?? initial?.nom ?? '',
    organisation: contact?.organisation ?? '',
    emails: contact ? contact.emails.join('\n') : initial?.emails ?? '', telephones: contact ? contact.telephones.join('\n') : initial?.telephones ?? '',
    adresses: (contact?.adresses ?? []).join('\n'), anniversaire: contact?.anniversaire ?? '', note: contact?.note ?? '',
  })
  const [envoi, setEnvoi] = useState(false)
  const champ = (cle: keyof typeof v) => ({
    value: v[cle], onChange: (e: { target: { value: string } }) => setV(x => ({ ...x, [cle]: e.target.value })),
  })

  const enregistrer = async () => {
    const champs: ContactChamps = {
      prenom: v.prenom.trim() || null, nom: v.nom.trim() || null, organisation: v.organisation.trim() || null,
      emails: lignes(v.emails), telephones: lignes(v.telephones), adresses: lignes(v.adresses),
      anniversaire: v.anniversaire || null, note: v.note.trim() || null,
    }
    setEnvoi(true)
    try {
      const r = contact ? await contactsApi.modifier(contact.id, champs) : await contactsApi.creer(carnet, champs)
      toast.success(contact ? 'Contact modifié' : 'Contact créé')
      onEnregistre(r)
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setEnvoi(false)
    }
  }

  const cls = 'w-full border border-gray-200 rounded-md px-2 py-1.5 text-sm'
  return (
    <form className="p-4 flex flex-col gap-3" onSubmit={e => { e.preventDefault(); enregistrer() }}>
      <h2 className="text-base font-semibold text-gray-900">{contact ? `Modifier « ${contact.nom_affiche} »` : 'Nouveau contact'}</h2>
      {!contact && (
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Carnet
          <select value={carnet} onChange={e => setCarnet(e.target.value)} className={cls}>
            {carnets.map(k => <option key={k.url} value={k.url}>{k.nom || k.url} — {k.compte}</option>)}
          </select>
        </label>
      )}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Prénom<input {...champ('prenom')} className={cls} /></label>
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Nom<input {...champ('nom')} className={cls} /></label>
      </div>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Organisation<input {...champ('organisation')} className={cls} /></label>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">E-mails (un par ligne)
          <textarea rows={2} {...champ('emails')} className={cls} /></label>
        <label className="text-xs text-gray-500 flex flex-col gap-0.5">Téléphones (un par ligne)
          <textarea rows={2} {...champ('telephones')} className={cls} /></label>
      </div>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Adresses (une par ligne)
        <textarea rows={2} {...champ('adresses')} className={cls} /></label>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5 sm:w-1/2">Anniversaire
        <input type="date" {...champ('anniversaire')} className={cls} /></label>
      <label className="text-xs text-gray-500 flex flex-col gap-0.5">Note<textarea rows={3} {...champ('note')} className={cls} /></label>
      {contact && (
        <p className="text-[11px] text-gray-400">La photo et les champs que Matothèque n'affiche pas sont conservés.</p>
      )}
      <div className="flex gap-2">
        <button type="submit" disabled={envoi || (!contact && !carnet)}
          className="flex items-center gap-1.5 text-sm px-4 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60">
          {envoi && <Loader2 size={13} className="animate-spin" />} Enregistrer
        </button>
        <button type="button" onClick={onAnnuler} className="text-sm px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
          Annuler
        </button>
      </div>
    </form>
  )
}

function PanneauDoublons({ groupes, onFusionner, onFermer }: {
  groupes: Groupe[]; onFusionner: (garder: Contact, retirer: Contact) => void; onFermer: () => void
}) {
  return (
    <div className="border border-amber-200 bg-amber-50/50 rounded-lg p-3 flex flex-col gap-3 max-h-72 overflow-y-auto">
      <div className="flex items-center gap-2 text-sm text-amber-900">
        <Copy size={14} /> <strong>Doublons possibles</strong>
        <span className="text-xs text-amber-800">— rien n'est fusionné sans votre clic.</span>
        <button type="button" onClick={onFermer} aria-label="Fermer" className="ml-auto text-amber-700 hover:text-amber-900"><X size={14} /></button>
      </div>
      {groupes.map(g => (
        <div key={g.contacts.map(c => c.id).join('|')} className="bg-white border border-amber-100 rounded-md p-2 flex flex-col gap-1.5">
          <p className="text-[11px] text-gray-500">{g.raisons.join(' · ')}</p>
          {g.contacts.map(garder => (
            <div key={garder.id} className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium text-gray-800">{garder.nom_affiche}</span>
              <span className="text-xs text-gray-400 truncate">{[...garder.emails, ...garder.telephones].join(', ')}</span>
              <span className="ml-auto flex gap-1">
                {g.contacts.filter(x => x.id !== garder.id).map(retirer => (
                  <button key={retirer.id} type="button" onClick={() => onFusionner(garder, retirer)}
                    className="text-xs px-2 py-0.5 rounded-md border border-gray-200 hover:bg-gray-50">
                    Garder celle-ci, y fusionner « {retirer.nom_affiche} »
                  </button>
                ))}
              </span>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}
