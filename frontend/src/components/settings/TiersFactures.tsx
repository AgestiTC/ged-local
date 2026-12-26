/**
 * Paramètres › Intégrations › Tiers et factures (plan docs/plan-factures-tiers.md, étape 1).
 *
 * Le REGISTRE des émetteurs de factures du foyer (EDF, Foncia, Free, Veolia, Amazon…). Rien n'est encore
 * récupéré : les voies mail, dépôt et portail arrivent aux étapes suivantes et s'appuieront sur ces fiches.
 * Les six tiers préremplis sont désactivés : les compléter (expéditeurs, dossier) puis les activer.
 */
import { useEffect, useState } from 'react'
import { Pencil, Plus, Trash2 } from 'lucide-react'
import { authApi, extractApiError, type PersonneAuth } from '../../api'
import { tiersApi, type ListeTiers, type Tiers, type TiersIn, type VoieTiers } from '../../api/tiers'
import { confirmerTexte } from '../common/Confirmation'

export const LIBELLES_CATEGORIE: Record<string, string> = {
  energie: 'Énergie', eau: 'Eau', logement: 'Logement', telecom: 'Télécom', achats: 'Achats',
  banque_assurance: 'Banque et assurance', autre: 'Autre',
}
export const LIBELLES_VOIE: Record<VoieTiers, string> = { mail: 'Mail', depot: 'Dépôt', portail: 'Portail' }
export const LIBELLES_PERIODICITE: Record<string, string> = {
  mensuelle: 'Mensuelle', bimestrielle: 'Bimestrielle', trimestrielle: 'Trimestrielle',
  semestrielle: 'Semestrielle', annuelle: 'Annuelle', a_l_achat: 'À chaque achat',
}

const VIDE: TiersIn = {
  nom: '', categorie: 'autre', voies: ['mail'], expediteurs: [], dossier_cible: null,
  periodicite: null, proprietaire_id: null, actif: false,
}

/** « edf.fr, factures@free.fr » ou une adresse par ligne → liste. */
export function lireExpediteurs(texte: string): string[] {
  return texte.split(/[\s,;]+/).map(s => s.trim()).filter(Boolean)
}

type Edition = { id: string | null; t: TiersIn; expediteurs: string }

export default function TiersFactures() {
  const [liste, setListe] = useState<ListeTiers | null>(null)
  const [personnes, setPersonnes] = useState<PersonneAuth[]>([])
  const [edition, setEdition] = useState<Edition | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  const charger = () => tiersApi.lister().then(setListe).catch(e => setErreur(extractApiError(e)))
  useEffect(() => {
    charger()
    authApi.utilisateurs().then(setPersonnes).catch(() => setPersonnes([]))   // authentification éteinte : pas de liste
  }, [])

  const nomPersonne = (id: string | null) => {
    if (!id) return null
    const p = personnes.find(x => x.id === id)
    return p ? (p.nom || p.identifiant || p.email || 'Personne') : 'Personne inconnue'
  }

  const enregistrer = async () => {
    if (!edition) return
    const t: TiersIn = { ...edition.t, expediteurs: lireExpediteurs(edition.expediteurs) }
    try {
      if (edition.id) await tiersApi.modifier(edition.id, t)
      else await tiersApi.creer(t)
      setEdition(null)
      setErreur(null)
      charger()
    } catch (e) {
      setErreur(extractApiError(e))
    }
  }

  const basculer = async (t: Tiers) => {
    const { id, ...reste } = t
    try { await tiersApi.modifier(id, { ...reste, actif: !t.actif }); charger() } catch (e) { setErreur(extractApiError(e)) }
  }

  const supprimer = async (t: Tiers) => {
    if (!(await confirmerTexte(
      `Supprimer le tiers « ${t.nom} » ? Les factures déjà rangées restent dans la GED.`, 'Supprimer'))) return
    try { await tiersApi.supprimer(t.id); charger() } catch (e) { setErreur(extractApiError(e)) }
  }

  const champ = <K extends keyof TiersIn>(k: K, v: TiersIn[K]) =>
    setEdition(ed => ed && { ...ed, t: { ...ed.t, [k]: v } })

  const basculerVoie = (v: VoieTiers) => setEdition(ed => {
    if (!ed) return ed
    const voies = ed.t.voies.includes(v) ? ed.t.voies.filter(x => x !== v) : [...ed.t.voies, v]
    return { ...ed, t: { ...ed.t, voies } }
  })

  if (!liste) return <p className="text-xs text-gray-500">{erreur ?? 'Chargement…'}</p>

  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">
        Les <strong>tiers</strong> sont les fournisseurs qui vous envoient des factures (énergie, eau, logement,
        télécom, achats…). Déclarez d'où partent leurs factures et le dossier de la GED où les ranger. La
        récupération elle-même (par mail, par dépôt, puis sur l'espace client) arrive dans les prochaines versions.
      </p>
      {erreur && <p className="text-xs text-red-600">{erreur}</p>}

      {liste.tiers.map(t => (
        <div key={t.id} className="flex items-start gap-2 text-sm border rounded px-3 py-2">
          <div className="flex-1 min-w-0">
            <div className="font-medium">
              {t.nom} <span className="text-xs font-normal text-gray-500">· {LIBELLES_CATEGORIE[t.categorie] ?? t.categorie}</span>
              {!t.actif && <span className="ml-1 text-xs text-gray-400">(désactivé)</span>}
            </div>
            <div className="text-xs text-gray-600">
              {t.voies.map(v => LIBELLES_VOIE[v]).join(', ') || 'aucune voie'}
              {' · '}{t.periodicite ? LIBELLES_PERIODICITE[t.periodicite] ?? t.periodicite : 'périodicité non précisée'}
              {nomPersonne(t.proprietaire_id) && <> · à {nomPersonne(t.proprietaire_id)}</>}
            </div>
            <div className="text-xs text-gray-500 truncate" title={t.expediteurs.join(', ')}>
              Expéditeurs : {t.expediteurs.join(', ') || <em>à compléter</em>}
            </div>
            <div className="text-xs text-gray-500 font-mono truncate" title={t.dossier_cible ?? ''}>
              {t.dossier_cible ?? <em className="font-sans">dossier à choisir</em>}
            </div>
          </div>
          <label className="flex items-center gap-1 text-xs text-gray-600" title="Activer ou désactiver ce tiers">
            <input type="checkbox" checked={t.actif} onChange={() => basculer(t)} aria-label={`Activer ${t.nom}`} /> Actif
          </label>
          <button type="button" title="Modifier" aria-label={`Modifier ${t.nom}`}
            onClick={() => setEdition({ id: t.id, t: { ...t }, expediteurs: t.expediteurs.join(', ') })}
            className="text-gray-500 hover:text-gray-800"><Pencil size={14} /></button>
          <button type="button" title="Supprimer" aria-label={`Supprimer ${t.nom}`} onClick={() => supprimer(t)}
            className="text-gray-500 hover:text-red-600"><Trash2 size={14} /></button>
        </div>
      ))}

      {!edition && (
        <button type="button" onClick={() => setEdition({ id: null, t: { ...VIDE }, expediteurs: '' })}
          className="text-sm text-blue-600 hover:underline flex items-center gap-1"><Plus size={14} /> Ajouter un tiers</button>
      )}

      {edition && (
        <div className="border rounded p-3 space-y-2 bg-gray-50 text-sm" aria-label="Fiche du tiers">
          <div className="flex gap-2">
            <label className="flex-1">Nom
              <input className="mt-0.5 w-full border rounded px-2 py-1" value={edition.t.nom}
                onChange={e => champ('nom', e.target.value)} placeholder="EDF" />
            </label>
            <label className="flex-1">Catégorie
              <select className="mt-0.5 w-full border rounded px-2 py-1" value={edition.t.categorie}
                onChange={e => champ('categorie', e.target.value)}>
                {liste.categories.map(c => <option key={c} value={c}>{LIBELLES_CATEGORIE[c] ?? c}</option>)}
              </select>
            </label>
          </div>
          <fieldset className="flex flex-wrap items-center gap-3">
            <legend className="sr-only">Voies de récupération</legend>
            <span>Voies :</span>
            {liste.voies.map(v => (
              <label key={v} className="flex items-center gap-1">
                <input type="checkbox" checked={edition.t.voies.includes(v)} onChange={() => basculerVoie(v)} />
                {LIBELLES_VOIE[v]}
              </label>
            ))}
          </fieldset>
          <label className="block">Expéditeurs (adresses ou domaines, séparés par des virgules)
            <input className="mt-0.5 w-full border rounded px-2 py-1" value={edition.expediteurs}
              onChange={e => setEdition(ed => ed && { ...ed, expediteurs: e.target.value })}
              placeholder="edf.fr, factures@free.fr" />
          </label>
          <label className="block">Dossier de la GED où ranger ses factures
            <input className="mt-0.5 w-full border rounded px-2 py-1 font-mono text-xs" value={edition.t.dossier_cible ?? ''}
              onChange={e => champ('dossier_cible', e.target.value || null)}
              placeholder="\\NAS-MATO\Partage-Nas-Mato\Factures\EDF" />
          </label>
          <div className="flex gap-2">
            <label className="flex-1">Périodicité
              <select className="mt-0.5 w-full border rounded px-2 py-1" value={edition.t.periodicite ?? ''}
                onChange={e => champ('periodicite', e.target.value || null)}>
                <option value="">Non précisée</option>
                {liste.periodicites.map(p => <option key={p} value={p}>{LIBELLES_PERIODICITE[p] ?? p}</option>)}
              </select>
            </label>
            <label className="flex-1">Propriétaire
              <select className="mt-0.5 w-full border rounded px-2 py-1" value={edition.t.proprietaire_id ?? ''}
                onChange={e => champ('proprietaire_id', e.target.value || null)}>
                <option value="">Personne (foyer)</option>
                {personnes.map(p => <option key={p.id} value={p.id}>{p.nom || p.identifiant || p.email}</option>)}
              </select>
            </label>
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={edition.t.actif} onChange={e => champ('actif', e.target.checked)} /> Actif
          </label>
          <div className="flex gap-2 pt-1">
            <button type="button" onClick={enregistrer} disabled={!edition.t.nom.trim()}
              className="px-3 py-1 rounded bg-blue-600 text-white disabled:opacity-50">Enregistrer</button>
            <button type="button" onClick={() => setEdition(null)} className="px-3 py-1 rounded border">Annuler</button>
          </div>
        </div>
      )}
    </div>
  )
}
