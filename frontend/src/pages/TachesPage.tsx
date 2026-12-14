/**
 * Page Tâches (plan mails/agenda, D6, 27/11/2026)
 * ===============================================
 * Les listes de tâches de vos comptes Synology (« Maison », personnelles…) dans un seul écran,
 * groupées par échéance. Ajouter, cocher, modifier, supprimer ÉCRIT SUR LE SERVEUR : Home Assistant
 * (intégration CalDAV) et le téléphone (DAVx⁵) voient la même liste ; ce qui y est coché revient ici
 * à la synchro (toutes les 15 min, ou « Synchroniser »).
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { clsx } from 'clsx'
import {
  AlertTriangle, Check, CheckSquare, Flag, ListPlus, Loader2, Mail, Plus, RefreshCw, Repeat, Settings2, Trash2, X,
} from 'lucide-react'
import { extractApiError, tachesApi, type Tache, type TacheListe, type TacheListeDisponible } from '../api'
import { useToast } from '../components/common/Toast'
import { confirmerTexte } from '../components/common/Confirmation'
import LienVersMail from '../components/mails/LienVersMail'
import { GuideBranchementHA, RepriseHomeAssistant } from '../components/taches/HomeAssistantTaches'
import {
  echeanceVersApi, echeanceVersFormulaire, grouper, jourIso, libelleEcheance, niveauPriorite,
} from '../utils/taches'

const PRIORITES = [
  { valeur: 0, libelle: 'Aucune' }, { valeur: 1, libelle: 'Haute' }, { valeur: 5, libelle: 'Moyenne' },
  { valeur: 9, libelle: 'Basse' },
]
const COULEUR_PRIORITE = { haute: 'text-red-600', moyenne: 'text-amber-500', basse: 'text-blue-400' } as const

export default function TachesPage() {
  const toast = useToast()
  const [listes, setListes] = useState<TacheListe[] | null>(null)
  const [disponibles, setDisponibles] = useState<TacheListeDisponible[]>([])
  const [taches, setTaches] = useState<Tache[]>([])
  const [filtre, setFiltre] = useState<string | null>(null)
  const [ouverte, setOuverte] = useState<string | null>(null)
  const [reglages, setReglages] = useState(false)
  const [synchro, setSynchro] = useState(false)
  const [occupe, setOccupe] = useState<string | null>(null)
  const [nouvelle, setNouvelle] = useState({ titre: '', jour: '', heure: '', priorite: 0, liste: '' })
  const aujourdhui = jourIso(new Date())

  const chargerListes = useCallback(() => tachesApi.listes().then(r => {
    setListes(r.listes)
    setDisponibles(r.disponibles)
  }).catch(e => toast.error(extractApiError(e))), [toast])
  const chargerTaches = useCallback(() => tachesApi.taches().then(setTaches)
    .catch(e => toast.error(extractApiError(e))), [toast])

  useEffect(() => { chargerListes(); chargerTaches() }, [chargerListes, chargerTaches])

  const actives = useMemo(() => (listes ?? []).filter(l => l.actif), [listes])
  const parDefaut = actives.find(l => l.defaut) ?? actives[0]
  const visibles = useMemo(() => (filtre ? taches.filter(t => t.liste_id === filtre) : taches), [taches, filtre])
  const groupes = useMemo(() => grouper(visibles, aujourdhui), [visibles, aujourdhui])
  const aFaire = taches.filter(t => !t.fait).length

  const remplacer = (t: Tache) => setTaches(xs => xs.map(x => (x.id === t.id ? t : x)))

  const synchroniser = async () => {
    setSynchro(true)
    try {
      const r = await tachesApi.synchroniser()
      r.filter(x => x.erreur).forEach(x => toast.error(`${x.liste} : ${x.erreur}`))
      await Promise.all([chargerListes(), chargerTaches()])
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setSynchro(false)
    }
  }

  /** Coche tout de suite à l'écran, puis sur le serveur ; en cas de refus, l'écran revient en arrière. */
  const cocher = async (t: Tache) => {
    remplacer({ ...t, fait: !t.fait })
    try {
      remplacer(await tachesApi.modifier(t.id, { fait: !t.fait }))
    } catch (e) {
      remplacer(t)
      toast.error(extractApiError(e))
    }
  }

  const ajouter = async () => {
    const titre = nouvelle.titre.trim()
    if (!titre) return
    setOccupe('nouvelle')
    try {
      const t = await tachesApi.creer({
        titre, echeance: echeanceVersApi(nouvelle.jour, nouvelle.heure), priorite: nouvelle.priorite,
        liste_id: nouvelle.liste || filtre || parDefaut?.id || null,
      })
      setNouvelle(n => ({ ...n, titre: '', jour: '', heure: '', priorite: 0 }))
      setTaches(xs => [t, ...xs])
      chargerTaches()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(null)
    }
  }

  if (listes === null) {
    return <div className="p-6 text-sm text-gray-500 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Chargement…</div>
  }

  return (
    <div className="max-w-4xl mx-auto p-4 sm:p-6 flex flex-col gap-4">
      <header className="flex flex-wrap items-center gap-2">
        <CheckSquare size={20} className="text-blue-600" />
        <h1 className="text-lg font-semibold text-gray-900">Tâches</h1>
        {aFaire > 0 && <span className="text-xs text-gray-500">{aFaire} à faire</span>}
        <span className="ml-auto flex items-center gap-1.5">
          <button type="button" onClick={() => setReglages(r => !r)} aria-expanded={reglages}
            className="flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50">
            <Settings2 size={13} /> Listes
          </button>
          <button type="button" onClick={synchroniser} disabled={synchro || actives.length === 0}
            className="flex items-center gap-1 text-xs px-2 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
            {synchro ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} Synchroniser
          </button>
        </span>
      </header>

      {(reglages || listes.length === 0) && (
        <GestionListes listes={listes} disponibles={disponibles} occupe={occupe} setOccupe={setOccupe}
          recharger={async () => { await chargerListes(); await chargerTaches() }} />
      )}

      {actives.length > 0 && (
        <>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtrer par liste">
            <Puce actif={filtre === null} onClick={() => setFiltre(null)}>Toutes</Puce>
            {actives.map(l => (
              <Puce key={l.id} actif={filtre === l.id} couleur={l.couleur} onClick={() => setFiltre(l.id)}>{l.libelle}</Puce>
            ))}
          </div>

          <form className="flex flex-wrap items-center gap-2 border border-gray-200 rounded-lg p-2 bg-white"
            onSubmit={e => { e.preventDefault(); ajouter() }}>
            <Plus size={16} className="text-gray-400 shrink-0" />
            <input value={nouvelle.titre} onChange={e => setNouvelle(n => ({ ...n, titre: e.target.value }))}
              placeholder="Ajouter une tâche…" aria-label="Nouvelle tâche" maxLength={300}
              className="flex-1 min-w-[12rem] text-sm px-1 py-1 outline-none" />
            <input type="date" value={nouvelle.jour} onChange={e => setNouvelle(n => ({ ...n, jour: e.target.value }))}
              aria-label="Échéance" className="text-xs border border-gray-200 rounded px-1.5 py-1" />
            {nouvelle.jour && (
              <input type="time" value={nouvelle.heure} onChange={e => setNouvelle(n => ({ ...n, heure: e.target.value }))}
                aria-label="Heure" className="text-xs border border-gray-200 rounded px-1.5 py-1" />
            )}
            <select value={nouvelle.priorite} onChange={e => setNouvelle(n => ({ ...n, priorite: Number(e.target.value) }))}
              aria-label="Priorité" className="text-xs border border-gray-200 rounded px-1.5 py-1">
              {PRIORITES.map(p => <option key={p.valeur} value={p.valeur}>{p.valeur ? p.libelle : 'Priorité'}</option>)}
            </select>
            {actives.length > 1 && !filtre && (
              <select value={nouvelle.liste || parDefaut?.id || ''} onChange={e => setNouvelle(n => ({ ...n, liste: e.target.value }))}
                aria-label="Liste" className="text-xs border border-gray-200 rounded px-1.5 py-1">
                {actives.map(l => <option key={l.id} value={l.id}>{l.libelle}</option>)}
              </select>
            )}
            <button type="submit" disabled={!nouvelle.titre.trim() || occupe === 'nouvelle'}
              className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
              {occupe === 'nouvelle' && <Loader2 size={12} className="animate-spin" />} Ajouter
            </button>
          </form>

          {groupes.length === 0 && (
            <p className="text-sm text-gray-500 text-center py-8">Rien à faire pour l'instant.</p>
          )}
          {groupes.map(g => (
            <section key={g.cle} className="flex flex-col gap-1">
              <h2 className={clsx('text-xs font-semibold uppercase tracking-wide',
                g.cle === 'retard' ? 'text-red-600' : 'text-gray-500')}>
                {g.libelle} <span className="font-normal text-gray-400">({g.taches.length})</span>
              </h2>
              <ul className="flex flex-col divide-y divide-gray-100 border border-gray-100 rounded-lg bg-white">
                {g.taches.map(t => (
                  <LigneTache key={t.id} t={t} aujourdhui={aujourdhui} retard={g.cle === 'retard'}
                    plusieursListes={actives.length > 1 && !filtre} ouverte={ouverte === t.id}
                    ouvrir={() => setOuverte(o => (o === t.id ? null : t.id))}
                    cocher={() => cocher(t)} remplacer={remplacer}
                    retirer={() => { setTaches(xs => xs.filter(x => x.id !== t.id)); setOuverte(null) }} />
                ))}
              </ul>
            </section>
          ))}
        </>
      )}
    </div>
  )
}

function Puce({ actif, couleur, onClick, children }: {
  actif: boolean; couleur?: string; onClick: () => void; children: React.ReactNode
}) {
  return (
    <button type="button" onClick={onClick} aria-pressed={actif}
      className={clsx('flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border',
        actif ? 'bg-blue-600 border-blue-600 text-white' : 'border-gray-200 text-gray-700 hover:bg-gray-50')}>
      {couleur && <span className="w-2 h-2 rounded-full" style={{ background: couleur }} />}
      {children}
    </button>
  )
}

function LigneTache({ t, aujourdhui, retard, plusieursListes, ouverte, ouvrir, cocher, remplacer, retirer }: {
  t: Tache; aujourdhui: string; retard: boolean; plusieursListes: boolean; ouverte: boolean
  ouvrir: () => void; cocher: () => void; remplacer: (t: Tache) => void; retirer: () => void
}) {
  const echeance = libelleEcheance(t, aujourdhui)
  const niveau = niveauPriorite(t.priorite)
  return (
    <li className="flex flex-col">
      <div className="flex items-center gap-2 px-2 py-1.5">
        <button type="button" onClick={cocher} disabled={!t.modifiable}
          aria-label={t.fait ? `Décocher « ${t.titre} »` : `Cocher « ${t.titre} »`}
          title={t.modifiable ? undefined : 'Tâche répétée : cochez-la depuis votre appli de tâches'}
          className={clsx('cible-large w-5 h-5 max-md:w-6 max-md:h-6 shrink-0 rounded-full border-2 flex items-center justify-center disabled:opacity-40',
            t.fait ? 'bg-green-600 border-green-600 text-white' : 'border-gray-300 hover:border-green-600')}>
          {t.fait && <Check size={12} strokeWidth={3} />}
        </button>
        <button type="button" onClick={ouvrir} aria-expanded={ouverte}
          className="flex-1 min-w-0 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-left">
          <span className={clsx('text-sm truncate', t.fait ? 'line-through text-gray-400' : 'text-gray-800')}>{t.titre}</span>
          {echeance && !t.fait && (
            <span className={clsx('text-[11px]', retard ? 'text-red-600 font-medium' : 'text-gray-500')}>{echeance}</span>
          )}
          {t.recurrent && <Repeat size={11} className="text-gray-400" aria-label="Tâche répétée" />}
          {niveau && !t.fait && <Flag size={11} className={COULEUR_PRIORITE[niveau]} aria-label={`Priorité ${niveau}`} />}
          {t.mail && <Mail size={11} className="text-gray-400" aria-label="Créée depuis un mail" />}
          {t.description && <span className="text-[11px] text-gray-400 truncate max-w-[16rem]">{t.description}</span>}
        </button>
        {plusieursListes && (
          <span className="text-[10px] px-1.5 py-0.5 rounded-full text-white shrink-0" style={{ background: t.couleur }}>{t.liste}</span>
        )}
      </div>
      {ouverte && <EditionTache t={t} remplacer={remplacer} retirer={retirer} />}
    </li>
  )
}

function EditionTache({ t, remplacer, retirer }: { t: Tache; remplacer: (t: Tache) => void; retirer: () => void }) {
  const toast = useToast()
  const depart = echeanceVersFormulaire(t)
  const [f, setF] = useState({ titre: t.titre, description: t.description ?? '', ...depart, priorite: t.priorite })
  const [occupe, setOccupe] = useState(false)

  if (!t.modifiable) {
    return (
      <p className="px-9 pb-2 text-xs text-gray-500">
        Tâche répétée : elle se modifie depuis votre appli de tâches (téléphone ou Synology Calendar).
      </p>
    )
  }

  const enregistrer = async () => {
    const champs: Parameters<typeof tachesApi.modifier>[1] = {}
    if (f.titre.trim() !== t.titre) champs.titre = f.titre.trim()
    if (f.description.trim() !== (t.description ?? '')) champs.description = f.description.trim() || null
    if (f.jour !== depart.jour || f.heure !== depart.heure) champs.echeance = echeanceVersApi(f.jour, f.heure)
    if (f.priorite !== t.priorite) champs.priorite = f.priorite
    if (Object.keys(champs).length === 0) return
    setOccupe(true)
    try {
      remplacer(await tachesApi.modifier(t.id, champs))
      toast.success('Tâche enregistrée')
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(false)
    }
  }

  const supprimer = async () => {
    if (!await confirmerTexte(`Supprimer « ${t.titre} » ? Elle disparaît aussi de Home Assistant et du téléphone.`)) return
    setOccupe(true)
    try {
      await tachesApi.supprimer(t.id)
      retirer()
    } catch (e) {
      toast.error(extractApiError(e))
      setOccupe(false)
    }
  }

  return (
    <form className="flex flex-col gap-2 px-9 pb-3" onSubmit={e => { e.preventDefault(); enregistrer() }}>
      {t.mail && <LienVersMail lien={t.mail} compact />}
      <input value={f.titre} onChange={e => setF(x => ({ ...x, titre: e.target.value }))} aria-label="Titre" maxLength={300}
        className="text-sm border border-gray-200 rounded px-2 py-1" />
      <textarea value={f.description} onChange={e => setF(x => ({ ...x, description: e.target.value }))}
        aria-label="Note" placeholder="Note" rows={2} maxLength={5000}
        className="text-sm border border-gray-200 rounded px-2 py-1 resize-y" />
      <div className="flex flex-wrap items-center gap-2">
        <input type="date" value={f.jour} onChange={e => setF(x => ({ ...x, jour: e.target.value, heure: e.target.value ? x.heure : '' }))}
          aria-label="Échéance" className="text-xs border border-gray-200 rounded px-1.5 py-1" />
        {f.jour && (
          <input type="time" value={f.heure} onChange={e => setF(x => ({ ...x, heure: e.target.value }))}
            aria-label="Heure" className="text-xs border border-gray-200 rounded px-1.5 py-1" />
        )}
        {f.jour && (
          <button type="button" onClick={() => setF(x => ({ ...x, jour: '', heure: '' }))}
            className="text-xs text-gray-500 hover:text-gray-800 flex items-center gap-0.5"><X size={11} /> sans échéance</button>
        )}
        <select value={f.priorite} onChange={e => setF(x => ({ ...x, priorite: Number(e.target.value) }))}
          aria-label="Priorité" className="text-xs border border-gray-200 rounded px-1.5 py-1">
          {PRIORITES.some(p => p.valeur === f.priorite) ? null : <option value={f.priorite}>Priorité {f.priorite}</option>}
          {PRIORITES.map(p => <option key={p.valeur} value={p.valeur}>{p.libelle}</option>)}
        </select>
        <span className="ml-auto flex items-center gap-1.5">
          <button type="button" onClick={supprimer} disabled={occupe} aria-label="Supprimer la tâche"
            className="p-1.5 text-gray-400 hover:text-red-600 disabled:opacity-50"><Trash2 size={14} /></button>
          <button type="submit" disabled={occupe || !f.titre.trim()}
            className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
            {occupe && <Loader2 size={12} className="animate-spin" />} Enregistrer
          </button>
        </span>
      </div>
    </form>
  )
}

function GestionListes({ listes, disponibles, occupe, setOccupe, recharger }: {
  listes: TacheListe[]; disponibles: TacheListeDisponible[]; occupe: string | null
  setOccupe: (v: string | null) => void; recharger: () => Promise<void>
}) {
  const toast = useToast()
  const agir = async (cle: string, action: () => Promise<unknown>, succes?: string) => {
    setOccupe(cle)
    try {
      await action()
      if (succes) toast.success(succes)
      await recharger()
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(null)
    }
  }

  return (
    <section className="flex flex-col gap-2 border border-gray-200 rounded-lg p-3 bg-gray-50/50">
      <h2 className="text-sm font-semibold text-gray-800">Mes listes de tâches</h2>
      {listes.length === 0 && disponibles.length === 0 && (
        <p className="text-xs text-gray-500 leading-relaxed">
          Aucune liste de tâches trouvée. Créez une liste de tâches dans Synology Calendar (par exemple « Maison »),
          puis dans Paramètres › Agendas et contacts, cliquez « Tester » sur votre compte Synology : elle apparaîtra ici.
        </p>
      )}
      <ul className="flex flex-col gap-1.5">
        {listes.map(l => (
          <li key={l.id} className="flex flex-wrap items-center gap-2 text-sm bg-white border border-gray-100 rounded-md px-2 py-1.5">
            <input type="color" value={l.couleur} aria-label={`Couleur de ${l.libelle}`}
              onChange={e => agir(l.id, () => tachesApi.modifierListe(l.id, { couleur: e.target.value }))}
              className="w-6 h-6 p-0 border-0 bg-transparent cursor-pointer" />
            <span className="font-medium text-gray-800">{l.libelle}</span>
            {l.compte && <span className="text-[11px] text-gray-400">{l.compte}</span>}
            <label className="flex items-center gap-1 text-xs text-gray-600" title="Les tâches ajoutées sans liste précisée y tombent">
              <input type="radio" name="liste-defaut" checked={l.defaut}
                onChange={() => agir(l.id, () => tachesApi.modifierListe(l.id, { defaut: true }), 'Liste par défaut choisie')} />
              Par défaut
            </label>
            <label className="flex items-center gap-1 text-xs text-gray-600">
              <input type="checkbox" checked={l.actif}
                onChange={e => agir(l.id, () => tachesApi.modifierListe(l.id, { actif: e.target.checked }))} />
              Affichée
            </label>
            {l.erreur && <span className="text-xs text-red-600 flex items-center gap-1"><AlertTriangle size={12} /> {l.erreur}</span>}
            <button type="button" aria-label={`Retirer ${l.libelle}`}
              onClick={async () => {
                if (!await confirmerTexte(`Retirer « ${l.libelle} » de Matothèque ? Rien n'est effacé sur le Synology.`)) return
                await agir(l.id, () => tachesApi.retirerListe(l.id), 'Liste retirée')
              }}
              className="ml-auto p-1 text-gray-400 hover:text-red-600"><Trash2 size={13} /></button>
          </li>
        ))}
      </ul>
      {disponibles.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-xs text-gray-500">Listes de vos comptes (réseau local) :</p>
          <div className="flex flex-wrap gap-1.5">
            {disponibles.map(d => (
              <button key={d.url} type="button" disabled={occupe === d.url}
                onClick={() => agir(d.url, async () => {
                  const r = await tachesApi.ajouterListe(d.dav_compte_id, d.url)
                  if (r.erreur) toast.error(r.erreur)
                }, 'Liste ajoutée')}
                className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 bg-white hover:bg-gray-50 disabled:opacity-50">
                {occupe === d.url ? <Loader2 size={12} className="animate-spin" /> : <ListPlus size={12} />}
                {d.nom || d.url} <span className="text-gray-400">— {d.compte}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      {listes.length > 0 && (
        <>
          <RepriseHomeAssistant listes={listes} apres={recharger} />
          <GuideBranchementHA listes={listes} />
        </>
      )}
    </section>
  )
}
