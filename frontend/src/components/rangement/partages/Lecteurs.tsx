/**
 * Partages & droits › Lecteurs réseau — par personne (donc par groupe), la lettre et le chemin à monter, et ce qui doit
 * disparaître (`homes` ne se monte plus). DÉCLARÉS à la main (D3), jamais relevés : le dire à l'écran. Rien n'est exécuté
 * d'ici ; le script `net use` par personne viendra à l'étape 6, à lancer soi-même.
 */
import { useMemo, useState } from 'react'
import { HardDrive, Pencil, User } from 'lucide-react'
import { clsx } from 'clsx'
import type { ActionLecteur, LecteurCible } from '../../../api/partages'
import { BadgeStatut, Decision, Origine, personneDe, type ActionsCible } from './commun'

export const LIBELLE_ACTION_LECTEUR: Record<ActionLecteur, string> = { garder: 'garder', monter: 'à monter', retirer: 'à retirer' }
const ACTIONS: ActionLecteur[] = ['garder', 'monter', 'retirer']

/** Les lecteurs groupés par personne, lettres triées ; les personnes dans l'ordre reçu (alphabétique côté serveur). PURE. */
export function parPersonne(lecteurs: readonly LecteurCible[]): [string, LecteurCible[]][] {
  const m = new Map<string, LecteurCible[]>()
  for (const l of lecteurs) m.set(l.personne, [...(m.get(l.personne) ?? []), l])
  return [...m.entries()].map(([p, ls]) => [p, [...ls].sort((a, b) => a.lettre.localeCompare(b.lettre))])
}

function Formulaire({ l, actions, fermer }: { l: LecteurCible; actions: ActionsCible; fermer: () => void }) {
  const [v, setV] = useState({ lettre: l.lettre, chemin: l.chemin ?? '', action: l.action, poste: l.poste ?? '' })
  const champ = 'px-1.5 py-1 border border-gray-300 rounded text-xs'
  const change = v.lettre !== l.lettre || v.chemin !== (l.chemin ?? '') || v.action !== l.action || v.poste !== (l.poste ?? '')
  const envoyer = async () => {
    const champs: Record<string, unknown> = {}
    if (v.lettre !== l.lettre) champs.lettre = v.lettre
    if (v.chemin !== (l.chemin ?? '')) champs.chemin = v.chemin || null
    if (v.action !== l.action) champs.action = v.action
    if (v.poste !== (l.poste ?? '')) champs.poste = v.poste || null
    await actions.corriger('lecteurs', l.id, champs)
    fermer()
  }
  return (
    <form className="flex flex-wrap items-end gap-2 text-xs" onSubmit={e => { e.preventDefault(); void envoyer() }}>
      <label className="flex flex-col gap-0.5">Lettre<input value={v.lettre} onChange={e => setV({ ...v, lettre: e.target.value })} className={clsx(champ, 'w-12 font-mono')} aria-label="Lettre du lecteur" /></label>
      <label className="flex flex-col gap-0.5">Chemin<input value={v.chemin} onChange={e => setV({ ...v, chemin: e.target.value })} className={clsx(champ, 'w-64 font-mono')} placeholder="\\\\NAS\\partage" /></label>
      <label className="flex flex-col gap-0.5">Action<select value={v.action} onChange={e => setV({ ...v, action: e.target.value as ActionLecteur })} className={champ}>
        {ACTIONS.map(a => <option key={a} value={a}>{LIBELLE_ACTION_LECTEUR[a]}</option>)}</select></label>
      <label className="flex flex-col gap-0.5">Poste<input value={v.poste} onChange={e => setV({ ...v, poste: e.target.value })} className={clsx(champ, 'w-28')} placeholder="PC-…" /></label>
      <button type="submit" disabled={actions.occupe || !change || !v.lettre.trim()}
        className="px-2 py-1 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50">Corriger et valider</button>
      <button type="button" onClick={fermer} className="px-2 py-1 border border-gray-300 rounded hover:bg-gray-50">Annuler</button>
    </form>
  )
}

export default function Lecteurs({ lecteurs, personnes, actions }: {
  lecteurs: readonly LecteurCible[]; personnes: ReadonlyMap<string, string>; actions: ActionsCible
}) {
  const groupes = useMemo(() => parPersonne(lecteurs), [lecteurs])
  const [corrige, setCorrige] = useState<number | null>(null)
  if (lecteurs.length === 0) {
    return <p className="text-sm text-gray-500">Aucun lecteur réseau décrit : le gabarit du 13/11 apporte ceux du poste de Thomas ; « Proposer » retire ceux qui pointent sur `homes`.</p>
  }
  return (
    <div className="space-y-4">
      <p className="text-xs text-gray-500">
        Lecteurs <strong>déclarés</strong>, pas relevés : lettre et chemin viennent du plan du 13/11 et de tes corrections, pas d'un poste.
        Rien n'est exécuté d'ici ; le script <code>net use</code> par personne viendra avec les sorties.
      </p>
      {groupes.map(([personne, ls]) => (
        <section key={personne} className="border border-gray-200 rounded-lg overflow-hidden">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-gray-700 bg-gray-50 px-3 py-2">
            <User size={14} className="text-gray-400" /> {personneDe(personne, personnes)}
            <span className="text-xs font-normal text-gray-500">{ls.length} lecteur{ls.length > 1 ? 's' : ''}</span>
          </h3>
          <ul className="divide-y divide-gray-100">
            {ls.map(l => (
              <li key={l.id} className={clsx('px-3 py-2 space-y-1.5', l.statut === 'refusee' && 'opacity-60')}>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <HardDrive size={14} className="text-gray-400" />
                  <span className={clsx('font-mono font-semibold', l.statut === 'refusee' && 'line-through')}>{l.lettre}</span>
                  <span className={clsx('font-mono text-xs', l.action === 'retirer' ? 'text-gray-400 line-through' : 'text-gray-800')}>{l.chemin ?? (l.action === 'retirer' ? 'plus de lecteur' : '—')}</span>
                  <span className={clsx('text-[10px] px-1.5 py-0.5 rounded border',
                    l.action === 'retirer' ? 'bg-amber-50 text-amber-800 border-amber-300'
                      : l.action === 'monter' ? 'bg-blue-50 text-blue-800 border-blue-300' : 'bg-gray-50 text-gray-600 border-gray-300')}>
                    {LIBELLE_ACTION_LECTEUR[l.action] ?? l.action}</span>
                  {l.poste && <span className="text-xs text-gray-500">poste {l.poste}</span>}
                  <BadgeStatut statut={l.statut} />
                </div>
                <Origine ligne={l} />
                {corrige === l.id ? <Formulaire l={l} actions={actions} fermer={() => setCorrige(null)} /> : (
                  <Decision volet="lecteurs" ligne={l} actions={actions}>
                    <button type="button" disabled={actions.occupe} onClick={() => setCorrige(l.id)}
                      className="flex items-center gap-1 text-xs px-2 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50"><Pencil size={12} /> Corriger</button>
                  </Decision>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
