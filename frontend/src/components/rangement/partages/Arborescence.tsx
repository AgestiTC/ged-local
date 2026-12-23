/**
 * Partages & droits › Arborescence — les partages, dans l'explorateur commun (cartes à gauche, détail à droite), sous
 * deux angles : la CIBLE (ce qui devrait exister : domaine, action, propriétaire, description, dossiers de premier
 * niveau, et ce que chaque partage REPREND de l'actuel) et l'ACTUEL (le relevé NetSight : chaque partage du NAS, ses ACL
 * de racine, et ce qu'il devient). Rien n'est renommé ni déplacé d'ici : on décide, les sorties viendront à l'étape 6.
 */
import { useMemo, useState } from 'react'
import { Folder, FolderTree, HardDrive, Pencil, Users, User, Globe } from 'lucide-react'
import { clsx } from 'clsx'
import type { AceActuelle, ActionPartage, Domaine, DossierCible, PartageActuel, PartageCible, ReleveDonnees } from '../../../api/partages'
import { extractApiError } from '../../../api'
import { partagesApi } from '../../../api/partages'
import ExplorateurDossiers from '../../explorateur/ExplorateurDossiers'
import type { CarteEmplacement, Colonne, LigneDossier } from '../../explorateur/types'
import { useToast } from '../../common/Toast'
import ArbreCible from './ArbreCible'
import { BadgeStatut, Decision, DOMAINES, ICONE_DOMAINE as ICONE, LIBELLE_ACTION, LIBELLE_DOMAINE, Origine, libelleReprise, personneDe, type ActionsCible } from './commun'
import { nomFichier } from './Sorties'

export { LIBELLE_ACTION, LIBELLE_DOMAINE, libelleReprise }
const ACTIONS: ActionPartage[] = ['garder', 'renommer', 'deplacer', 'creer', 'trier']

/** Les partages cibles qui reprennent (tout ou partie de) ce partage actuel. PURE. */
export function reprisesDe(partages: readonly PartageCible[], nomActuel: string): PartageCible[] {
  return partages.filter(p => p.reprend.some(r => r.partage === nomActuel) || p.dossiers.some(d => d.reprend.some(r => r.partage === nomActuel)))
}

interface LigneDossierCible extends LigneDossier { dossier: DossierCible }

function Ace({ a, personnes }: { a: AceActuelle; personnes: ReadonlyMap<string, string> }) {
  const Icone = a.titulaire === 'group' ? Users : a.titulaire === 'everyone' ? Globe : User
  const droit = a.ecriture ? 'É' : a.lecture ? 'L' : '—'
  return (
    <tr className={clsx(a.effet === 'deny' && 'text-red-700', a.titulaire === 'everyone' && 'bg-amber-50')}>
      <td className="px-2 py-1"><Icone size={12} className="inline text-gray-400 mr-1" />{a.titulaire === 'user' ? personneDe(a.nom, personnes) : a.nom}</td>
      <td className="px-2 py-1 text-xs text-gray-500">{a.titulaire}</td>
      <td className="px-2 py-1 text-xs">{a.effet === 'deny' ? 'refus' : 'accès'}</td>
      <td className="px-2 py-1 font-semibold text-center">{droit}</td>
    </tr>
  )
}

function FormulairePartage({ p, actions, fermer }: { p: PartageCible; actions: ActionsCible; fermer: () => void }) {
  const [v, setV] = useState({ nom: p.nom, domaine: p.domaine, action: p.action, proprietaire: p.proprietaire ?? '', description: p.description ?? '' })
  const champ = 'px-1.5 py-1 border border-gray-300 rounded text-xs'
  const change = v.nom !== p.nom || v.domaine !== p.domaine || v.action !== p.action
    || v.proprietaire !== (p.proprietaire ?? '') || v.description !== (p.description ?? '')
  const envoyer = async () => {
    const champs: Record<string, unknown> = {}
    if (v.nom !== p.nom) champs.nom = v.nom
    if (v.domaine !== p.domaine) champs.domaine = v.domaine
    if (v.action !== p.action) champs.action = v.action
    if (v.proprietaire !== (p.proprietaire ?? '')) champs.proprietaire = v.proprietaire || null
    if (v.description !== (p.description ?? '')) champs.description = v.description || null
    await actions.corriger('partages', p.id, champs)
    fermer()
  }
  return (
    <form className="grid gap-2 sm:grid-cols-2 text-xs border border-gray-200 rounded p-2 bg-gray-50" onSubmit={e => { e.preventDefault(); void envoyer() }}>
      <label className="flex flex-col gap-0.5">Nom<input value={v.nom} onChange={e => setV({ ...v, nom: e.target.value })} className={clsx(champ, 'font-mono')} aria-label="Nom du partage" /></label>
      <label className="flex flex-col gap-0.5">Domaine<select value={v.domaine} onChange={e => setV({ ...v, domaine: e.target.value as Domaine })} className={champ}>
        {DOMAINES.map(d => <option key={d} value={d}>{d} — {LIBELLE_DOMAINE[d]}</option>)}</select></label>
      <label className="flex flex-col gap-0.5">Action<select value={v.action} onChange={e => setV({ ...v, action: e.target.value as ActionPartage })} className={champ}>
        {ACTIONS.map(a => <option key={a} value={a}>{LIBELLE_ACTION[a]}</option>)}</select></label>
      <label className="flex flex-col gap-0.5">Propriétaire<input value={v.proprietaire} onChange={e => setV({ ...v, proprietaire: e.target.value })} className={champ} /></label>
      <label className="flex flex-col gap-0.5 sm:col-span-2">Description<input value={v.description} onChange={e => setV({ ...v, description: e.target.value })} className={champ} /></label>
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={actions.occupe || !change || !v.nom.trim()}
          className="px-2 py-1 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50">Corriger et valider</button>
        <button type="button" onClick={fermer} className="px-2 py-1 border border-gray-300 rounded hover:bg-gray-50">Annuler</button>
      </div>
    </form>
  )
}

export default function Arborescence({ partages, actuel, personnes, actions }: {
  partages: readonly PartageCible[]; actuel: ReleveDonnees | null; personnes: ReadonlyMap<string, string>; actions: ActionsCible
}) {
  const [mode, setMode] = useState<'cible' | 'actuel'>('cible')
  const [choisi, setChoisi] = useState<number | null>(null)
  const [choisiActuel, setChoisiActuel] = useState<string | null>(null)
  const [dossierChoisi, setDossierChoisi] = useState<string | null>(null)
  const [corrige, setCorrige] = useState(false)
  const [grand, setGrand] = useState(false)          // la fenêtre « Voir l'arbre » (page floutée, ✕, PDF)
  const [pdfEnCours, setPdfEnCours] = useState(false)
  const toast = useToast()
  const hote = actuel?.hostname || 'NAS'
  const tries = useMemo(() => [...partages].sort((a, b) => a.ordre - b.ordre || a.nom.localeCompare(b.nom)), [partages])
  const actuels = useMemo(() => [...(actuel?.shares ?? [])].sort((a, b) => a.name.localeCompare(b.name)), [actuel])
  const actuelParNom = useMemo(() => new Map(actuels.map(s => [s.name, s])), [actuels])
  const p = tries.find(x => x.id === choisi) ?? tries[0] ?? null
  const s: PartageActuel | null = actuels.find(x => x.name === choisiActuel) ?? actuels[0] ?? null

  const genererPdf = async () => {
    setPdfEnCours(true)
    try {
      await partagesApi.telecharger(partagesApi.chemins.arborescence('pdf'), nomFichier('arborescence-cible-nas-mato', 'pdf'), 'application/pdf')
      toast.success("PDF de l'arborescence cible téléchargé.")
    } catch (err) { toast.error(extractApiError(err, 'PDF impossible')) }
    finally { setPdfEnCours(false) }
  }
  const fenetre = grand && <ArbreCible partages={tries} hote={hote} occupe={pdfEnCours} onFermer={() => setGrand(false)} onPdf={genererPdf} />
  const bascule = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex gap-1 text-xs" role="tablist" aria-label="Angle">
        {(['cible', 'actuel'] as const).map(m => (
          <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
            className={clsx('px-2.5 py-1 rounded-full border', mode === m ? 'bg-blue-600 text-white border-blue-600' : 'border-gray-300 text-gray-600 hover:bg-gray-50')}>
            {m === 'cible' ? `Cible (${partages.length})` : `Actuel (${actuels.length})`}
          </button>
        ))}
      </div>
      {tries.length > 0 && (
        <button type="button" onClick={() => setGrand(true)}
          className="flex items-center gap-1 text-xs px-2.5 py-1 border border-gray-300 rounded hover:bg-gray-50"
          title="L'arborescence cible en grand, avec le PDF"><FolderTree size={13} /> Voir l'arbre</button>
      )}
    </div>
  )

  if (mode === 'actuel') {
    if (!actuel) {
      return <div className="space-y-3">{bascule}<p className="text-sm text-gray-500">Pas de relevé NetSight : rien à montrer de l'actuel. « Relever (NetSight) », ou dépose un relevé JSON dans Paramètres › Intégrations.</p></div>
    }
    const cartes: CarteEmplacement[] = actuels.map(sh => {
      const devient = reprisesDe(partages, sh.name)
      return {
        id: sh.name, libelle: sh.name, adresse: `\\\\${hote}\\${sh.name}`, Icone: HardDrive, valeur: `${sh.acl?.length ?? 0} ACE`, pourcent: null,
        etat: devient.length
          ? <span>→ {devient.map(d => d.nom).join(', ')}</span>
          : <span className="text-amber-700">repris par aucune cible</span>,
      }
    })
    const devient = s ? reprisesDe(partages, s.name) : []
    return (
      <div className="space-y-3">
        {bascule}
        {fenetre}
        <ExplorateurDossiers<LigneDossier>
          cartes={cartes} choisi={s?.name ?? null} onChoisir={id => setChoisiActuel(String(id))}
          teteGauche={<p className="text-xs text-gray-500">Les partages du NAS tels que NetSight les a relevés.</p>}
          fil={s ? [{ libelle: s.name, chemin: s.name }] : null} onAller={() => undefined}
          avantTableau={s && (
            <div className="space-y-2 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-gray-600">Devient :</span>
                {devient.length === 0 ? <span className="text-amber-700">aucune cible ne le reprend — « Proposer » ou à décrire à la main</span>
                  : devient.map(d => <span key={d.id} className="flex items-center gap-1 font-mono text-xs">{d.nom} <BadgeStatut statut={d.statut} /></span>)}
              </div>
              {(s.comment || s.hidden) && <p className="text-xs text-gray-500">{s.comment}{s.hidden ? ' · partage caché' : ''}</p>}
              {s.acl_erreur ? <p className="text-xs text-amber-700">ACL non lues : {s.acl_erreur}</p> : (
                <div className="border border-gray-200 rounded-lg overflow-x-auto">
                  <table className="text-sm w-full">
                    <thead className="bg-gray-50 text-xs text-gray-500"><tr>
                      <th className="text-left font-medium px-2 py-1.5">Titulaire</th><th className="text-left font-medium px-2 py-1.5">Type</th>
                      <th className="text-left font-medium px-2 py-1.5">Effet</th><th className="font-medium px-2 py-1.5">Droit</th></tr></thead>
                    <tbody className="divide-y divide-gray-100">{(s.acl ?? []).map((a, i) => <Ace key={i} a={a} personnes={personnes} />)}</tbody>
                  </table>
                  {(s.acl ?? []).length === 0 && <p className="text-xs text-gray-500 px-2 py-2">Aucune ACE sur la racine.</p>}
                </div>
              )}
            </div>
          )}
          tableau={null}
        />
      </div>
    )
  }

  if (tries.length === 0) {
    return <div className="space-y-3">{bascule}<p className="text-sm text-gray-500">Pas encore de cible : charge le gabarit du 13/11, ou « Proposer » après un relevé.</p></div>
  }
  const cartes: CarteEmplacement[] = tries.map(x => ({
    id: x.id, libelle: x.nom, adresse: `\\\\${hote}\\${x.nom}`, Icone: ICONE[x.domaine] ?? Folder, valeur: LIBELLE_ACTION[x.action] ?? x.action,
    pourcent: null, inactif: x.statut === 'refusee',
    etat: <span className="flex items-center gap-1"><BadgeStatut statut={x.statut} />{x.reprend.length > 0 && <span className="truncate">← {x.reprend.map(libelleReprise).join(', ')}</span>}</span>,
  }))
  const lignes: LigneDossierCible[] = p ? p.dossiers.map(d => ({ chemin: `${p.nom}/${d.nom}`, nom: d.nom, est_dossier: true, poids: 0, pourcent: 0, dossier: d })) : []
  const colonnes: Colonne<LigneDossierCible>[] = [
    { cle: 'reprend', titre: 'Reprend', alignement: 'gauche', rendu: l => <span className="font-mono text-xs">{l.dossier.reprend.map(libelleReprise).join(', ') || '—'}</span> },
    { cle: 'statut', titre: 'Décision', alignement: 'gauche', rendu: l => <BadgeStatut statut={l.dossier.statut} /> },
  ]
  const dossier = lignes.find(l => l.chemin === dossierChoisi)?.dossier
  return (
    <div className="space-y-3">
      {bascule}
      {fenetre}
      <ExplorateurDossiers<LigneDossierCible>
        cartes={cartes} choisi={p?.id ?? null} onChoisir={id => { setChoisi(Number(id)); setDossierChoisi(null); setCorrige(false) }}
        teteGauche={<p className="text-xs text-gray-500">Les partages que le NAS devrait avoir, dans l'ordre de la feuille de route.</p>}
        fil={p ? [{ libelle: p.nom, chemin: p.nom }] : null} onAller={() => setDossierChoisi(null)}
        actions={p && !corrige && (
          <button type="button" onClick={() => setCorrige(true)} disabled={actions.occupe}
            className="flex items-center gap-1 text-sm px-3 py-1.5 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50"><Pencil size={14} /> Corriger</button>
        )}
        avantTableau={p && (
          <div className={clsx('border-2 rounded-lg p-3 space-y-2 text-sm', p.statut === 'validee' ? 'border-green-600' : p.statut === 'refusee' ? 'border-gray-300 opacity-70' : 'border-dashed border-blue-400')}>
            <div className="flex flex-wrap items-center gap-2">
              <span className={clsx('font-mono font-semibold', p.statut === 'refusee' && 'line-through')}>{p.nom}</span>
              <BadgeStatut statut={p.statut} />
              <span className="text-xs px-1.5 py-0.5 rounded bg-gray-100">{LIBELLE_DOMAINE[p.domaine] ?? p.domaine}</span>
              <span className="text-xs px-1.5 py-0.5 rounded bg-gray-100">{LIBELLE_ACTION[p.action] ?? p.action}</span>
              {p.proprietaire && <span className="text-xs text-gray-600">propriétaire : {p.proprietaire}</span>}
            </div>
            {p.description ? <p className="text-gray-700">{p.description}</p> : <p className="text-xs text-amber-700">Sans description : « Proposer » en écrit une d'après les grands dossiers de la Carte.</p>}
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <span className="text-gray-600">Reprend :</span>
              {p.reprend.length === 0 ? <span className="text-gray-500">rien de l'actuel (nouveau)</span>
                : p.reprend.map((r, i) => {
                  const a = actuelParNom.get(r.partage)
                  return <span key={i} className="font-mono px-1.5 py-0.5 rounded border border-gray-200 bg-white" title={a ? `${a.acl?.length ?? 0} ACE sur la racine actuelle` : actuel ? 'absent du relevé NetSight' : undefined}>
                    {libelleReprise(r)}{actuel && !a && <span className="text-amber-700 font-sans"> (absent du relevé)</span>}</span>
                })}
            </div>
            {p.dependances && <p className="text-xs text-gray-600">À vérifier avant le geste : {p.dependances}</p>}
            <Origine ligne={p} />
            {corrige ? <FormulairePartage p={p} actions={actions} fermer={() => setCorrige(false)} />
              : <Decision volet="partages" ligne={p} actions={actions} libelleRefus="Refuser ce partage" />}
          </div>
        )}
        tableau={p ? { lignes, colonnes, afficherPart: false, dossiersDabord: true, onOuvrir: l => setDossierChoisi(l.chemin === dossierChoisi ? null : l.chemin),
          texteVide: 'Aucun dossier de premier niveau décrit pour ce partage : la cible porte sur le partage entier.',
          classeLigne: l => (l.chemin === dossierChoisi ? 'bg-blue-50/60' : l.dossier.statut === 'refusee' ? 'opacity-50' : undefined) } : null}
        apresTableau={dossier && (
          <div className="border border-gray-200 rounded-lg p-3 space-y-2 text-sm" role="region" aria-label="Dossier choisi">
            <div className="flex flex-wrap items-center gap-2"><Folder size={14} className="text-gray-400" /><span className="font-mono text-xs font-semibold">{dossier.nom}</span><BadgeStatut statut={dossier.statut} /></div>
            {dossier.description && <p className="text-gray-700">{dossier.description}</p>}
            <Origine ligne={dossier} />
            <Decision volet="dossiers" ligne={dossier} actions={actions} />
          </div>
        )}
      />
    </div>
  )
}
