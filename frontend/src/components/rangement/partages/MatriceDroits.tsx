/**
 * Partages & droits › Droits — la matrice GROUPE × PARTAGE (É / L / —). Les groupes en lignes (puis les comptes de service
 * qui ont un droit en propre), les partages cibles en colonnes. Une case VALIDÉE est pleine, une PROPOSÉE en pointillé,
 * une REFUSÉE grisée et barrée. Un clic sur une case l'ouvre dessous : origine, raison, Valider / Refuser, et
 * « Plutôt : É L — » (correction = décision). Chaque groupe se déplie : ses membres, avec la personne Matothèque en face
 * du compte DSM (« Tom — Thomas »), et ses propres boutons.
 * Les ACL de la cible citent des groupes, jamais des personnes : les groupes d'application (`dans_acl` faux) sont listés
 * à part, hors matrice.
 */
import { useMemo, useState } from 'react'
import { ChevronDown, ChevronRight, Globe, User, Users } from 'lucide-react'
import { clsx } from 'clsx'
import type { Droit, DroitCible, GroupeCible, PartageCible } from '../../../api/partages'
import { BadgeStatut, Decision, Origine, personneDe, type ActionsCible } from './commun'

export const LIBELLE_DROIT: Record<Droit, string> = { E: 'É', L: 'L', '-': '—' }
const DROITS: Droit[] = ['E', 'L', '-']

/** Une ligne de la matrice : un groupe cible qui doit figurer dans les ACL, ou un compte de service nommé dans un droit. */
export interface LigneMatrice { cle: string; libelle: string; groupe?: GroupeCible; compte?: string }

/** Les lignes : les groupes `dans_acl` dans l'ordre reçu (rôles puis système), puis les comptes de service par nom. PURE. */
export function lignesMatrice(groupes: readonly GroupeCible[], droits: readonly DroitCible[]): LigneMatrice[] {
  const lignes: LigneMatrice[] = groupes.filter(g => g.dans_acl).map(g => ({ cle: `g${g.id}`, libelle: g.nom, groupe: g }))
  const comptes = [...new Set(droits.map(d => d.compte).filter((c): c is string => !!c))].sort((a, b) => a.localeCompare(b))
  return [...lignes, ...comptes.map(c => ({ cle: `c:${c}`, libelle: c, compte: c }))]
}

/** La case (partage × ligne), s'il y a un droit posé. PURE. */
export function caseDe(droits: readonly DroitCible[], partageId: number, ligne: LigneMatrice): DroitCible | undefined {
  return droits.find(d => d.partage_id === partageId
    && (ligne.groupe ? d.groupe_id === ligne.groupe.id : (d.groupe_id === null && d.compte === ligne.compte)))
}

/** Classes d'une case : pleine quand validée, pointillée quand proposée, grisée-barrée quand refusée. PURE. */
export function classeCase(d: DroitCible | undefined): string {
  if (!d) return 'text-gray-300 border-transparent'
  if (d.statut === 'refusee') return 'border-solid border-gray-300 text-gray-400 opacity-50 line-through'
  if (d.statut === 'validee') {
    return d.droit === 'E' ? 'border-solid bg-green-600 border-green-600 text-white'
      : d.droit === 'L' ? 'border-solid bg-blue-600 border-blue-600 text-white' : 'border-solid bg-gray-200 border-gray-300 text-gray-600'
  }
  return d.droit === 'E' ? 'border-dashed border-green-600 text-green-700'
    : d.droit === 'L' ? 'border-dashed border-blue-600 text-blue-700' : 'border-dashed border-gray-400 text-gray-500'
}

function Membres({ groupe, personnes, actions }: { groupe: GroupeCible; personnes: ReadonlyMap<string, string>; actions: ActionsCible }) {
  const [saisie, setSaisie] = useState(groupe.membres.join(', '))
  const membres = saisie.split(',').map(s => s.trim()).filter(Boolean)
  const change = membres.join('\u0000') !== groupe.membres.join('\u0000')
  return (
    <div className="space-y-2 text-xs">
      <div className="flex flex-wrap items-start gap-x-6 gap-y-1">
        <div>
          <p className="font-medium text-gray-700 mb-0.5">Membres</p>
          {groupe.membres.length === 0 ? <p className="text-gray-500">aucun</p> : (
            <ul className="space-y-0.5">
              {groupe.membres.map(m => <li key={m} className="flex items-center gap-1"><User size={11} className="text-gray-400" /> {personneDe(m, personnes)}</li>)}
            </ul>
          )}
        </div>
        <div className="space-y-0.5 text-gray-600 max-w-md">
          {groupe.description && <p>{groupe.description}</p>}
          {groupe.remplace && <p>Remplace : {groupe.remplace}</p>}
          <Origine ligne={groupe} />
        </div>
      </div>
      <Decision volet="groupes" ligne={groupe} actions={actions}>
        <label className="flex items-center gap-1">
          <span className="text-gray-600">Membres :</span>
          <input value={saisie} onChange={e => setSaisie(e.target.value)} aria-label={`Membres de ${groupe.nom}`}
            className="px-1.5 py-1 border border-gray-300 rounded min-w-[16rem]" placeholder="comptes DSM, séparés par des virgules" />
        </label>
        <button type="button" disabled={actions.occupe || !change}
          onClick={() => void actions.corriger('groupes', groupe.id, { membres })}
          className="text-xs px-2 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">Corriger les membres</button>
      </Decision>
    </div>
  )
}

function MatriceLigne({ ligne, colonnes, droits, depliee, basculer, choisie, choisir, personnes, actions }: {
  ligne: LigneMatrice; colonnes: readonly PartageCible[]; droits: readonly DroitCible[]
  depliee: boolean; basculer: () => void; choisie: number | null; choisir: (id: number | null) => void
  personnes: ReadonlyMap<string, string>; actions: ActionsCible
}) {
  const g = ligne.groupe
  return (
    <>
      <tr className={clsx('hover:bg-gray-50', g?.statut === 'refusee' && 'opacity-60')}>
        <td className="px-3 py-1.5 sticky left-0 bg-white whitespace-nowrap">
          {g ? (
            <button type="button" onClick={basculer} aria-expanded={depliee}
              className={clsx('flex items-center gap-1.5 hover:underline', g.statut === 'refusee' && 'line-through text-gray-400')}>
              {depliee ? <ChevronDown size={13} className="text-gray-400" /> : <ChevronRight size={13} className="text-gray-400" />}
              <Users size={13} className="text-gray-400" /><span className="font-mono text-xs">{g.nom}</span>
              <span className="text-[10px] text-gray-400">{g.membres.length}</span>
            </button>
          ) : ligne.compte === 'everyone' ? (
            // R2 : « everyone » n'a sa ligne que pour dire « — », retiré partout.
            <span className="flex items-center gap-1.5 pl-[1.1rem]"><Globe size={13} className="text-amber-600" /><span className="font-mono text-xs">everyone</span>
              <span className="text-[10px] text-amber-700">tout le monde — à retirer</span></span>
          ) : (
            <span className="flex items-center gap-1.5 pl-[1.1rem]"><User size={13} className="text-gray-400" /><span className="font-mono text-xs">{ligne.libelle}</span>
              <span className="text-[10px] text-gray-400">service</span></span>
          )}
        </td>
        {colonnes.map(p => {
          const d = caseDe(droits, p.id, ligne)
          return (
            <td key={p.id} className="px-1 py-1 text-center">
              {d ? (
                <button type="button" onClick={() => choisir(d.id === choisie ? null : d.id)}
                  aria-label={`${p.nom} × ${ligne.libelle} : ${LIBELLE_DROIT[d.droit]}, ${d.statut}`}
                  aria-pressed={d.id === choisie}
                  title={`${d.raison ?? ''}${d.portee ? ` (${d.portee})` : ''}`.trim() || undefined}
                  className={clsx('w-8 h-7 rounded border-2 text-xs font-semibold', classeCase(d), d.id === choisie && 'ring-2 ring-offset-1 ring-blue-400')}>
                  {LIBELLE_DROIT[d.droit]}
                </button>
              ) : <span className="text-gray-300 text-xs" aria-hidden="true">·</span>}
            </td>
          )
        })}
      </tr>
      {g && depliee && (
        <tr className="bg-gray-50/70">
          <td colSpan={colonnes.length + 1} className="px-6 py-2">
            <Membres groupe={g} personnes={personnes} actions={actions} />
          </td>
        </tr>
      )}
    </>
  )
}

export default function MatriceDroits({ partages, groupes, droits, personnes, actions }: {
  partages: readonly PartageCible[]; groupes: readonly GroupeCible[]; droits: readonly DroitCible[]
  personnes: ReadonlyMap<string, string>; actions: ActionsCible
}) {
  const lignes = useMemo(() => lignesMatrice(groupes, droits), [groupes, droits])
  const colonnes = useMemo(() => [...partages].sort((a, b) => a.ordre - b.ordre || a.nom.localeCompare(b.nom)), [partages])
  const [deplies, setDeplies] = useState<Set<number>>(new Set())
  const [choisie, setChoisie] = useState<number | null>(null)
  const horsAcl = groupes.filter(g => !g.dans_acl)
  const ouverte = choisie !== null ? droits.find(d => d.id === choisie) : undefined
  const basculer = (id: number) => setDeplies(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })

  if (lignes.length === 0 && partages.length === 0) {
    return <p className="text-sm text-gray-500">Pas encore de cible : charge le gabarit du 13/11, ou « Proposer » après un relevé.</p>
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">
        <span className="inline-block w-3 h-3 align-middle rounded-sm bg-green-600 mr-1" />É écriture ·
        <span className="inline-block w-3 h-3 align-middle rounded-sm bg-blue-600 mx-1" />L lecture ·
        <span className="inline-block w-3 h-3 align-middle rounded-sm bg-gray-200 border border-gray-300 mx-1" />— rien ·
        plein = validé, pointillé = à décider, barré = refusé. Un clic sur une case l'ouvre ci-dessous ; un clic sur un groupe montre ses membres.
      </p>
      <div className="overflow-x-auto border border-gray-200 rounded-lg">
        <table className="text-sm w-full">
          <thead className="bg-gray-50 text-xs text-gray-500">
            <tr>
              <th className="text-left font-medium px-3 py-2 sticky left-0 bg-gray-50">Groupe · compte</th>
              {colonnes.map(p => (
                <th key={p.id} className={clsx('font-medium px-1 py-2 text-center align-bottom', p.statut === 'refusee' && 'line-through text-gray-400')}
                  title={`${p.nom}${p.description ? ` — ${p.description}` : ''}`}>
                  <span className="inline-block max-w-[5.5rem] truncate font-mono">{p.nom}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {lignes.map(l => (
              <MatriceLigne key={l.cle} ligne={l} colonnes={colonnes} droits={droits} personnes={personnes} actions={actions}
                depliee={l.groupe ? deplies.has(l.groupe.id) : false} basculer={() => { if (l.groupe) basculer(l.groupe.id) }}
                choisie={choisie} choisir={setChoisie} />
            ))}
          </tbody>
        </table>
      </div>
      {ouverte && (
        <div className="border border-gray-200 rounded-lg p-3 space-y-2 text-sm" role="region" aria-label="Case choisie">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold">{ouverte.partage}</span>
            <span className="text-gray-400">×</span>
            <span className="font-mono text-xs">{ouverte.groupe ?? ouverte.compte}</span>
            <span className="font-semibold">{LIBELLE_DROIT[ouverte.droit]}</span>
            <BadgeStatut statut={ouverte.statut} />
            {ouverte.portee && <span className="text-xs text-gray-500">({ouverte.portee})</span>}
          </div>
          <Origine ligne={ouverte} />
          <Decision volet="droits" ligne={ouverte} actions={actions}>
            <span className="text-xs text-gray-600 ml-2">Plutôt :</span>
            {DROITS.filter(d => d !== ouverte.droit).map(d => (
              <button key={d} type="button" disabled={actions.occupe} onClick={() => void actions.corriger('droits', ouverte.id, { droit: d })}
                title={d === 'E' ? 'Écriture' : d === 'L' ? 'Lecture seule' : 'Aucun droit'}
                className="text-xs px-2 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50 font-semibold">{LIBELLE_DROIT[d]}</button>
            ))}
          </Decision>
        </div>
      )}
      {horsAcl.length > 0 && (
        <div className="text-xs text-gray-600 border border-gray-200 rounded-lg p-3 space-y-2">
          <p className="font-medium text-gray-700">Groupes d'application — dans aucune ACL</p>
          {horsAcl.map(g => (
            <div key={g.id} className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" onClick={() => basculer(g.id)} className="flex items-center gap-1 font-mono hover:underline" aria-expanded={deplies.has(g.id)}>
                  {deplies.has(g.id) ? <ChevronDown size={12} /> : <ChevronRight size={12} />}{g.nom}
                </button>
                <BadgeStatut statut={g.statut} />
                {g.description && <span>{g.description}</span>}
              </div>
              {deplies.has(g.id) && <Membres groupe={g} personnes={personnes} actions={actions} />}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
