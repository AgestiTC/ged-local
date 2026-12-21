/**
 * Partages & droits › Écarts — l'ACTUEL (relevé NetSight) face à la CIBLE (lignes non refusées), compteur par volet :
 * partages à créer ou renommer et partages actuels repris par aucune cible ; groupes à créer et membres à ajouter ou
 * retirer ; ACE à ajouter (un titulaire attendu absent, ou trop bas) et à retirer (un titulaire présent que la cible ne
 * cite pas : personne nommée, `everyone`, groupe d'application) ; lecteurs à monter ou retirer.
 * C'est un aperçu : la feuille de route ORDONNÉE (étape 6) dira dans quel ordre faire les gestes.
 */
import { useMemo, useState, type ReactNode } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { clsx } from 'clsx'
import type { CiblePartages, Droit, ReleveDonnees } from '../../../api/partages'
import { reprisesDe } from './Arborescence'

export interface EcartDroit { partage: string; titulaire: string; type: string; droit?: Droit; actuel?: Droit }
export interface Ecarts {
  partages: { aCreer: string[]; sansCible: string[] }
  groupes: { aCreer: string[]; membres: { groupe: string; ajouter: string[]; retirer: string[] }[] }
  droits: { aAjouter: EcartDroit[]; aRetirer: EcartDroit[] }
  lecteurs: { monter: string[]; retirer: string[] }
  total: number
}

const niveau = (a: { lecture: boolean; ecriture: boolean }): Droit => (a.ecriture ? 'E' : a.lecture ? 'L' : '-')
const rang: Record<Droit, number> = { '-': 0, L: 1, E: 2 }

/** Les écarts actuel → cible. Sans relevé, seuls les lecteurs (déclarés) comptent. PURE. */
export function calculerEcarts(cible: Pick<CiblePartages, 'partages' | 'groupes' | 'droits' | 'lecteurs'>, actuel: ReleveDonnees | null): Ecarts {
  const vivants = <T extends { statut: string }>(l: readonly T[]) => l.filter(x => x.statut !== 'refusee')
  const partages = vivants(cible.partages)
  const groupes = vivants(cible.groupes)
  const droits = vivants(cible.droits)
  const lecteurs = vivants(cible.lecteurs)
  const e: Ecarts = {
    partages: { aCreer: [], sansCible: [] }, groupes: { aCreer: [], membres: [] }, droits: { aAjouter: [], aRetirer: [] },
    lecteurs: { monter: lecteurs.filter(l => l.action === 'monter').map(l => `${l.personne} ${l.lettre}`),
      retirer: lecteurs.filter(l => l.action === 'retirer').map(l => `${l.personne} ${l.lettre}`) },
    total: 0,
  }
  if (actuel) {
    const partageActuel = new Map(actuel.shares.map(s => [s.name, s]))
    e.partages.aCreer = partages.filter(p => !partageActuel.has(p.nom)).map(p => p.nom)
    e.partages.sansCible = actuel.shares.filter(s => reprisesDe(partages, s.name).length === 0 && !partages.some(p => p.nom === s.name)).map(s => s.name)
    const groupeActuel = new Map((actuel.groupes ?? []).map(g => [g.nom, g]))
    for (const g of groupes) {
      const a = groupeActuel.get(g.nom)
      if (!a) { e.groupes.aCreer.push(g.nom); continue }
      const actuels = new Set(a.membres ?? [])
      const voulus = new Set(g.membres)
      const ajouter = g.membres.filter(m => !actuels.has(m))
      const retirer = [...actuels].filter(m => !voulus.has(m))
      if (ajouter.length || retirer.length) e.groupes.membres.push({ groupe: g.nom, ajouter, retirer })
    }
    const horsAcl = new Set(cible.groupes.filter(g => !g.dans_acl).map(g => g.nom))
    for (const p of partages) {
      // Le partage actuel qui porte aujourd'hui ces droits : même nom, sinon celui que la cible reprend en entier.
      const a = partageActuel.get(p.nom) ?? p.reprend.filter(r => r.dossier === null).map(r => partageActuel.get(r.partage)).find(Boolean)
      if (!a || !a.acl) continue
      const attendus = new Map(droits.filter(d => d.partage_id === p.id && d.droit !== '-').map(d => [d.groupe ?? d.compte ?? '?', d.droit]))
      const presents = new Map(a.acl.filter(x => x.effet === 'allow' && x.titulaire !== 'owner').map(x => [x.nom, x]))
      for (const [titulaire, droit] of attendus) {
        const ace = presents.get(titulaire)
        if (!ace) e.droits.aAjouter.push({ partage: a.name, titulaire, type: 'attendu', droit })
        else if (rang[niveau(ace)] < rang[droit]) e.droits.aAjouter.push({ partage: a.name, titulaire, type: 'à relever', droit, actuel: niveau(ace) })
      }
      for (const [nom, ace] of presents) {
        if (!attendus.has(nom)) e.droits.aRetirer.push({ partage: a.name, titulaire: nom, type: horsAcl.has(nom) ? 'application' : ace.titulaire, actuel: niveau(ace) })
      }
    }
  }
  e.total = e.partages.aCreer.length + e.partages.sansCible.length + e.groupes.aCreer.length + e.groupes.membres.length
    + e.droits.aAjouter.length + e.droits.aRetirer.length + e.lecteurs.monter.length + e.lecteurs.retirer.length
  return e
}

function Carte({ titre, n, children }: { titre: string; n: number; children: ReactNode }) {
  const [ouvert, setOuvert] = useState(false)
  return (
    <section className="border border-gray-200 rounded-lg p-3 min-w-0">
      <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert} disabled={n === 0}
        className="flex items-center justify-between w-full text-left disabled:cursor-default">
        <span className="text-sm font-semibold text-gray-700">{titre}</span>
        <span className={clsx('flex items-center gap-1 text-sm tabular-nums', n ? 'text-amber-700 font-semibold' : 'text-green-700')}>
          {n || 'aucun'} {n > 0 && (ouvert ? <ChevronDown size={14} /> : <ChevronRight size={14} />)}
        </span>
      </button>
      {ouvert && n > 0 && <div className="mt-2 text-xs text-gray-700 space-y-2">{children}</div>}
    </section>
  )
}

const Liste = ({ titre, items }: { titre: string; items: readonly string[] }) => items.length === 0 ? null : (
  <div><p className="font-medium text-gray-600">{titre} ({items.length})</p><p className="font-mono break-words">{items.join(', ')}</p></div>
)

const lisible = (d: Droit) => (d === 'E' ? 'É' : d === 'L' ? 'L' : '—')

export default function Ecarts({ cible, actuel }: { cible: Pick<CiblePartages, 'partages' | 'groupes' | 'droits' | 'lecteurs'>; actuel: ReleveDonnees | null }) {
  const e = useMemo(() => calculerEcarts(cible, actuel), [cible, actuel])
  const fmt = (x: EcartDroit) =>
    `${x.partage} : ${x.titulaire}${x.droit ? ` → ${lisible(x.droit)}` : ''}${x.actuel ? ` (aujourd'hui ${lisible(x.actuel)}${x.type === 'application' ? ', groupe d\'application' : x.type === 'everyone' ? ', everyone' : ''})` : ''}`
  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">
        {actuel
          ? <>Ce qui sépare le NAS relevé par NetSight de la cible (lignes refusées exclues) : <strong>{e.total}</strong> écart{e.total > 1 ? 's' : ''}. L'ordre des gestes viendra avec la feuille de route.</>
          : <>Sans relevé NetSight, seuls les lecteurs (déclarés) se comparent. « Relever (NetSight) » pour voir le reste.</>}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Carte titre="Partages" n={e.partages.aCreer.length + e.partages.sansCible.length}>
          <Liste titre="À créer ou à renommer (absents du NAS)" items={e.partages.aCreer} />
          <Liste titre="Actuels que la cible ne reprend pas" items={e.partages.sansCible} />
        </Carte>
        <Carte titre="Groupes" n={e.groupes.aCreer.length + e.groupes.membres.length}>
          <Liste titre="À créer" items={e.groupes.aCreer} />
          {e.groupes.membres.map(m => (
            <div key={m.groupe}><p className="font-medium text-gray-600 font-mono">{m.groupe}</p>
              {m.ajouter.length > 0 && <p>+ {m.ajouter.join(', ')}</p>}
              {m.retirer.length > 0 && <p>− {m.retirer.join(', ')}</p>}</div>
          ))}
        </Carte>
        <Carte titre="Droits (ACE de racine)" n={e.droits.aAjouter.length + e.droits.aRetirer.length}>
          <Liste titre="À ajouter ou relever" items={e.droits.aAjouter.map(fmt)} />
          <Liste titre="À retirer" items={e.droits.aRetirer.map(fmt)} />
        </Carte>
        <Carte titre="Lecteurs réseau" n={e.lecteurs.monter.length + e.lecteurs.retirer.length}>
          <Liste titre="À monter" items={e.lecteurs.monter} />
          <Liste titre="À retirer" items={e.lecteurs.retirer} />
        </Carte>
      </div>
    </div>
  )
}
