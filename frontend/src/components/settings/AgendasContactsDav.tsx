/**
 * AgendasContactsDav — Paramètres › Agendas et contacts (plan mails/agenda, étape D1, 25/11/2026).
 *
 * La base commune de l'agenda, des tâches et des contacts est le Synology de la maison (Synology
 * Calendar en CalDAV, Synology Contacts en CardDAV — décision D0). Chaque personne y branche SES
 * comptes : ils sont personnels, comme une boîte mail. « Tester » découvre ses agendas (événements,
 * tâches) et ses carnets d'adresses. Le guide DAVx⁵ dit comment les voir dans Business Calendar.
 */
import { useCallback, useEffect, useState } from 'react'
import { CalendarDays, CheckSquare, Contact, Copy, Loader2, Pencil, Plus, Trash2, Wifi } from 'lucide-react'
import { agendaApi, davApi, extractApiError, type AgendaSource, type DavCollection, type DavCompte } from '../../api'
import { useToast } from '../common/Toast'
import { confirmerTexte } from '../common/Confirmation'
import Interrupteur from '../common/Interrupteur'
import { copierTexte } from '../../utils/clipboard'

const VIDE = { libelle: 'Synology', url_caldav: '', url_carddav: '', identifiant: '', secret: '', tls_verifier: true }

/** Un agenda d'ÉVÉNEMENTS (affichable dans « Agenda ») — pas une liste de tâches seule, pas un carnet. PURE. */
export function estAgendaEvenements(col: DavCollection): boolean {
  return col.type === 'agenda' && (col.composants.length === 0 || col.composants.includes('VEVENT'))
}

/** L'agenda de la vue « Agenda » qui correspond à cette collection du compte, s'il a déjà été ajouté. PURE. */
export function sourceDeCollection(sources: AgendaSource[], compteId: string, url: string): AgendaSource | undefined {
  return sources.find(s => s.type === 'caldav' && s.dav_compte_id === compteId && s.url === url)
}

export default function AgendasContactsDav({ version = 0, apresChangement }: {
  /** Change quand la liste « Agendas affichés » a bougé : les interrupteurs se relisent. */
  version?: number
  apresChangement?: () => void
} = {}) {
  const toast = useToast()
  const [comptes, setComptes] = useState<DavCompte[] | null>(null)
  const [indisponible, setIndisponible] = useState<string | null>(null)
  const [form, setForm] = useState<typeof VIDE | null>(null)
  const [enTest, setEnTest] = useState<string | null>(null)
  const [edition, setEdition] = useState<string | null>(null)   // id du compte en cours de modification
  const [sources, setSources] = useState<AgendaSource[]>([])
  const [bascule, setBascule] = useState<string | null>(null)   // « compte|url » en cours d'affichage / masquage

  const charger = useCallback(() => {
    davApi.lister().then(c => { setComptes(c); setIndisponible(null) })
      .catch(e => { setComptes([]); setIndisponible(extractApiError(e)) })
  }, [])
  useEffect(() => { charger() }, [charger])

  const chargerSources = useCallback(() => agendaApi.sources().then(r => setSources(r.sources)).catch(() => setSources([])), [])
  useEffect(() => { void chargerSources() }, [chargerSources, version])

  /** L'interrupteur « affiché dans Agenda » d'une collection : ajoute l'agenda la 1re fois, sinon l'active / le masque. */
  const basculerAffichage = async (c: DavCompte, col: DavCollection, voulu: boolean) => {
    const s = sourceDeCollection(sources, c.id, col.url)
    if (!voulu && s?.ecriture && !await confirmerTexte(
      `« ${col.nom} » est votre agenda Matothèque : les rendez-vous créés dans Matothèque continueront d'y être écrits, `
      + "mais ne seront plus affichés dans « Agenda ». Le masquer quand même ?", 'Masquer')) return
    setBascule(`${c.id}|${col.url}`)
    try {
      if (!s) {
        const r = await agendaApi.ajouterCaldav(c.id, col.url, col.nom)
        if (r.erreur) toast.error(r.erreur)
      } else {
        await agendaApi.modifier(s.id, { actif: voulu })
        if (voulu) {                       // masqué, il n'était plus relu : on le remet à jour tout de suite
          const r = await agendaApi.synchroniserSource(s.id)
          if (r.erreur) toast.error(r.erreur)
        }
      }
      toast.success(voulu ? `« ${col.nom} » est affiché dans Agenda` : `« ${col.nom} » est masqué dans Agenda`)
      await chargerSources()
      apresChangement?.()
    } catch (e) { toast.error(extractApiError(e)) } finally { setBascule(null) }
  }

  const tester = async (id: string) => {
    setEnTest(id)
    try {
      const r = await davApi.tester(id)
      if (r.ok) toast.success(`Connexion réussie — ${r.compte.collections.length} agenda(s) / carnet(s) trouvés`)
      else toast.error(r.erreur ?? 'Connexion impossible')
      charger()
    } catch (e) { toast.error(extractApiError(e)) } finally { setEnTest(null) }
  }

  const ajouter = async () => {
    if (!form) return
    try {
      const c = await davApi.creer({ ...form, url_caldav: form.url_caldav || null, url_carddav: form.url_carddav || null })
      setForm(null)
      charger()
      await tester(c.id)
    } catch (e) { toast.error(`Compte refusé : ${extractApiError(e)}`) }
  }

  // Modifier un compte : mêmes champs que l'ajout ; mot de passe VIDE = inchangé (il n'est jamais renvoyé).
  const ouvrirEdition = (c: DavCompte) => {
    setEdition(c.id)
    setForm({ libelle: c.libelle, url_caldav: c.url_caldav ?? '', url_carddav: c.url_carddav ?? '',
              identifiant: c.identifiant, secret: '', tls_verifier: c.tls_verifier })
  }
  const fermer = () => { setForm(null); setEdition(null) }

  const enregistrer = async () => {
    if (!form || !edition) return
    const id = edition
    try {
      await davApi.modifier(id, {
        libelle: form.libelle, identifiant: form.identifiant, tls_verifier: form.tls_verifier,
        url_caldav: form.url_caldav.trim() || null, url_carddav: form.url_carddav.trim() || null,
        ...(form.secret ? { secret: form.secret } : {}),
      })
      fermer()
      charger()
      await tester(id)
    } catch (e) { toast.error(`Modification refusée : ${extractApiError(e)}`) }
  }

  const formulaire = (f: typeof VIDE) => (
    <div className="border border-blue-200 bg-blue-50/40 rounded-lg p-3 grid grid-cols-1 sm:grid-cols-2 gap-2">
      {([
        ['libelle', 'Nom du compte', 'text', 'Synology'],
        ['identifiant', 'Identifiant', 'text', ''],
        ['url_caldav', 'Adresse CalDAV (agenda, tâches)', 'url', 'https://NAS:5001/caldav/'],
        ['url_carddav', 'Adresse CardDAV (contacts)', 'url', 'https://NAS:5001/carddav/'],
        ['secret', 'Mot de passe', 'password', edition ? 'inchangé si laissé vide' : ''],
      ] as const).map(([cle, label, type, aide]) => (
        <label key={cle} className="flex flex-col gap-0.5">
          <span className="text-xs text-gray-500">{label}</span>
          <input type={type} value={f[cle]} placeholder={aide} autoComplete={type === 'password' ? 'new-password' : 'off'}
            onChange={e => setForm(x => x && ({ ...x, [cle]: e.target.value }))}
            className="border border-gray-200 rounded-md px-2 py-1.5 bg-white" />
        </label>
      ))}
      <label className="flex items-center gap-1.5 text-xs text-gray-600 sm:col-span-2">
        <input type="checkbox" checked={!f.tls_verifier}
          onChange={e => setForm(x => x && ({ ...x, tls_verifier: !e.target.checked }))} />
        Certificat auto-signé accepté (NAS sur le réseau local)
      </label>
      <div className="flex gap-2 sm:col-span-2">
        <button type="button" onClick={edition ? enregistrer : ajouter}
          disabled={!f.libelle.trim() || !f.identifiant.trim() || !(f.url_caldav.trim() || f.url_carddav.trim())}
          className="text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400">
          {edition ? 'Enregistrer et tester' : 'Ajouter et tester'}
        </button>
        <button type="button" onClick={fermer} className="text-xs px-3 py-1.5 rounded-md border border-gray-200">Annuler</button>
      </div>
    </div>
  )

  if (indisponible) {
    return <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md p-2">{indisponible}</p>
  }
  if (comptes === null) return <p className="text-sm text-gray-400 flex items-center gap-1.5"><Loader2 size={14} className="animate-spin" /> Chargement…</p>

  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="text-xs text-gray-500 leading-relaxed">
        L'agenda, les tâches et les contacts vivent sur le <strong>Synology</strong> (Synology Calendar
        et Synology Contacts). Ajoutez <strong>vos</strong> identifiants DSM : ce compte n'est visible
        que par vous. Adresses habituelles : <code>https://NAS:5001/caldav/</code> et{' '}
        <code>https://NAS:5001/carddav/</code>.
      </p>

      {comptes.length === 0 && !form && <p className="text-gray-400 text-xs">Aucun compte branché.</p>}

      {comptes.map(c => edition === c.id && form ? <div key={c.id}>{formulaire(form)}</div> : (
        <div key={c.id} className="border border-gray-200 rounded-lg p-3 flex flex-col gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-medium text-gray-800 flex-1">{c.libelle}</span>
            <span className="text-xs text-gray-500">{c.identifiant}</span>
            <button type="button" onClick={() => tester(c.id)} disabled={enTest === c.id}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
              {enTest === c.id ? <Loader2 size={12} className="animate-spin" /> : <Wifi size={12} />} Tester
            </button>
            <button type="button" onClick={() => ouvrirEdition(c)} disabled={form !== null}
              className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
              <Pencil size={12} /> Modifier
            </button>
            <button type="button" aria-label={`Supprimer le compte ${c.libelle}`}
              onClick={async () => {
                if (!await confirmerTexte(`Retirer le compte « ${c.libelle} » de Matothèque ? Rien n'est effacé sur le serveur.`)) return
                try { await davApi.supprimer(c.id); charger() } catch (e) { toast.error(extractApiError(e)) }
              }}
              className="text-gray-400 hover:text-rose-600"><Trash2 size={14} /></button>
          </div>
          {c.erreur && <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-md px-2 py-1">{c.erreur}</p>}
          {c.collections.length > 0 && (
            <ul className="flex flex-col gap-1">
              {c.collections.map(col => {
                const affichable = estAgendaEvenements(col)
                const actif = !!sourceDeCollection(sources, c.id, col.url)?.actif
                return (
                <li key={col.url} className="flex items-center gap-1.5 text-xs text-gray-600 min-w-0">
                  {affichable ? (
                    <Interrupteur actif={actif} occupe={bascule === `${c.id}|${col.url}`}
                      desactive={bascule !== null && bascule !== `${c.id}|${col.url}`}
                      libelle={`${actif ? 'Masquer' : 'Afficher'} « ${col.nom} » dans Agenda`}
                      onChange={v => void basculerAffichage(c, col, v)} />
                  ) : <span className="w-9 shrink-0" aria-hidden />}
                  {col.type === 'carnet' ? <Contact size={12} className="text-violet-600" /> : <CalendarDays size={12} className="text-emerald-600" />}
                  <span className={affichable && !actif ? 'font-medium text-gray-400' : 'font-medium'}>{col.nom}</span>
                  {col.composants.includes('VEVENT') && <span className="px-1.5 rounded bg-emerald-50 text-emerald-700">agenda</span>}
                  {col.composants.includes('VTODO') && <span className="px-1.5 rounded bg-sky-50 text-sky-700 flex items-center gap-0.5"><CheckSquare size={10} /> tâches</span>}
                  {col.type === 'carnet' && <span className="px-1.5 rounded bg-violet-50 text-violet-700">contacts</span>}
                </li>
                )
              })}
            </ul>
          )}
          {c.collections.some(estAgendaEvenements) && (
            <p className="text-[11px] text-gray-400">Interrupteur bleu = agenda affiché dans « Agenda ».</p>
          )}
          {c.verifie_le && !c.erreur && (
            <p className="text-[11px] text-gray-400">Vérifié le {new Date(c.verifie_le).toLocaleString('fr-FR')}</p>
          )}
        </div>
      ))}

      {form && !edition ? formulaire(form) : !form && (
        <button type="button" onClick={() => setForm({ ...VIDE })}
          className="self-start flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
          <Plus size={13} /> Brancher un compte
        </button>
      )}

      <details className="text-xs text-gray-600 border-t border-gray-100 pt-2">
        <summary className="cursor-pointer font-medium text-gray-700">Voir cet agenda dans Business Calendar (Android)</summary>
        <ol className="list-decimal ml-5 mt-2 flex flex-col gap-1 leading-relaxed">
          <li>Installer <strong>DAVx⁵</strong> (F-Droid ou Play Store).</li>
          <li>DAVx⁵ › « + » › <em>Connexion avec une URL et un nom d'utilisateur</em> : l'adresse CalDAV ci-dessus, vos identifiants DSM.</li>
          <li>Cocher les agendas, les listes de tâches et le carnet d'adresses à synchroniser.</li>
          <li>Business Calendar › Paramètres › Agendas : activer les agendas « DAVx⁵ ». Les contacts arrivent dans l'appli Contacts.</li>
          <li>Hors de la maison, utiliser l'adresse HTTPS publique du NAS (route décidée en D0), jamais l'adresse du réseau local.</li>
        </ol>
        {comptes[0]?.url_caldav && (
          <button type="button" onClick={async () => {
              const ok = await copierTexte(comptes[0].url_caldav as string)
              toast[ok ? 'success' : 'error'](ok ? 'Adresse copiée' : 'Copie impossible')
            }}
            className="mt-2 flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 hover:bg-gray-50">
            <Copy size={12} /> Copier l'adresse CalDAV
          </button>
        )}
      </details>
    </div>
  )
}
