/**
 * Partages & droits › Sorties (étape 6) — ce que la cible VALIDÉE devient, à télécharger et à appliquer soi-même :
 * la feuille de route DSM ordonnée (§ 10 du plan NAS : ajouter les groupes aux ACL avant de retirer quiconque, la GED
 * avant l'ACE Tom de homes, les renommages branchés en dernier), la référence au format de NetSight (D5), et un script
 * `net use` par personne. Rien n'est exécuté d'ici ; une ligne encore à décider ou refusée n'y figure pas.
 */
import { useEffect, useState } from 'react'
import { ChevronDown, ChevronRight, Download, FileText, HardDrive, Loader2, ShieldCheck } from 'lucide-react'
import { clsx } from 'clsx'
import { extractApiError } from '../../../api'
import { partagesApi, type CiblePartages, type PhaseSortie, type SortiesPartages } from '../../../api/partages'
import { useToast } from '../../common/Toast'
import { personneDe } from './commun'

/** Nom de fichier horodaté, lisible, sans caractère interdit. PURE. */
export function nomFichier(base: string, extension: string, quand = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${base}-${quand.getFullYear()}${p(quand.getMonth() + 1)}${p(quand.getDate())}-${p(quand.getHours())}${p(quand.getMinutes())}.${extension}`
}

function Phase({ phase, ouverte, basculer }: { phase: PhaseSortie; ouverte: boolean; basculer: () => void }) {
  return (
    <div className="border border-gray-200 rounded">
      <button type="button" onClick={basculer} aria-expanded={ouverte}
        className="w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50">
        {ouverte ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span className="font-medium">Phase {phase.numero} — {phase.titre}</span>
        <span className="ml-auto text-xs text-gray-500">{phase.gestes.length} geste{phase.gestes.length > 1 ? 's' : ''}</span>
      </button>
      {ouverte && (
        <table className="w-full text-xs border-t border-gray-200">
          <thead className="bg-gray-50 text-gray-600"><tr><th className="text-left px-3 py-1 w-8">#</th><th className="text-left px-3 py-1">Geste</th>
            <th className="text-left px-3 py-1">Détail</th><th className="text-left px-3 py-1">Pourquoi (ligne validée)</th><th className="px-2 py-1">Réversible</th></tr></thead>
          <tbody>
            {phase.gestes.map((g, i) => (
              <tr key={i} className="border-t border-gray-100 align-top">
                <td className="px-3 py-1.5 text-gray-400">{i + 1}</td>
                <td className="px-3 py-1.5 font-medium">{g.titre}</td>
                <td className="px-3 py-1.5 text-gray-600">{g.detail}{g.dependances ? <span className="block text-amber-800">Dépendances : {g.dependances}</span> : null}</td>
                <td className="px-3 py-1.5 text-gray-500">{g.justification}</td>
                <td className="px-2 py-1.5 text-center">{g.reversible ? 'oui' : <span className="text-red-700 font-medium">non</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default function Sorties({ cible, personnes }: { cible: CiblePartages; personnes: ReadonlyMap<string, string> }) {
  const toast = useToast()
  const [sorties, setSorties] = useState<SortiesPartages | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [ouvertes, setOuvertes] = useState<Set<number>>(new Set([1]))
  const [occupe, setOccupe] = useState(false)
  // Relu à chaque changement de décision (les compteurs bougent) : les sorties ne portent que le validé.
  const cle = `${cible.compte.proposee}/${cible.compte.validee}/${cible.compte.refusee}/${cible.releve?.id ?? ''}`
  useEffect(() => {
    let vivant = true
    partagesApi.sorties().then(s => { if (vivant) { setSorties(s); setErreur(null) } })
      .catch(err => { if (vivant) setErreur(extractApiError(err, 'Lecture des sorties impossible')) })
    return () => { vivant = false }
  }, [cle])

  const telecharger = async (chemin: string, nom: string, type: string) => {
    setOccupe(true)
    try { await partagesApi.telecharger(chemin, nom, type); toast.success(`${nom} téléchargé. Rien n'est exécuté : relire, puis appliquer soi-même.`) }
    catch (err) { toast.error(extractApiError(err, 'Téléchargement impossible')) }
    finally { setOccupe(false) }
  }
  const bouton = 'flex items-center gap-1 text-xs px-2.5 py-1 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50'

  if (erreur) return <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-3">{erreur}</div>
  if (!sorties) return <div className="text-center text-gray-500 py-10"><Loader2 size={22} className="animate-spin mx-auto" /></div>
  const rien = sorties.compte.validee === 0

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        Les sorties ne prennent que les lignes <strong>validées</strong> ({sorties.compte.validee}). Matothèque n'exécute rien : tu télécharges,
        tu relis, tu appliques dans DSM, dans NetSight et sur les postes.
      </p>
      {sorties.compte.proposee > 0 && (
        <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2" role="status">
          {sorties.compte.proposee} ligne{sorties.compte.proposee > 1 ? 's' : ''} encore à décider ne figure{sorties.compte.proposee > 1 ? 'nt' : ''} pas ici :
          décide-les (ou refuse-les) d'abord, les sorties se mettent à jour toutes seules.
        </p>
      )}
      {!sorties.releve && (
        <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
          Sans relevé NetSight, la feuille ne peut pas comparer à l'actuel : les retraits d'ACL, de membres et d'everyone manquent.
        </p>
      )}
      {rien && <p className="text-sm text-gray-500 italic">Rien de validé pour l'instant : les sorties attendent tes décisions.</p>}

      {/* Feuille de route */}
      <section className="border border-gray-200 rounded-lg p-3 space-y-2" aria-label="Feuille de route DSM">
        <div className="flex flex-wrap items-center gap-2">
          <FileText size={16} className="text-blue-600" />
          <h3 className="font-medium text-sm">Feuille de route DSM <span className="text-gray-500 font-normal">— {sorties.feuille.total} geste{sorties.feuille.total > 1 ? 's' : ''}, dans l'ordre du plan NAS</span></h3>
          <div className="ml-auto flex gap-2">
            <button type="button" disabled={occupe || rien} className={bouton}
              onClick={() => void telecharger(partagesApi.chemins.feuille('md'), nomFichier('feuille-de-route-nas-mato', 'md'), 'text/markdown')}>
              <Download size={13} /> Télécharger .md</button>
            <button type="button" disabled={occupe || rien} className={bouton}
              onClick={() => void telecharger(partagesApi.chemins.feuille('pdf'), nomFichier('feuille-de-route-nas-mato', 'pdf'), 'application/pdf')}>
              <Download size={13} /> Télécharger .pdf</button>
          </div>
        </div>
        <p className="text-xs text-gray-500">Les groupes sont <strong>ajoutés</strong> aux ACL avant qu'une personne en soit retirée ; la GED bascule sur svc-ged
          <strong> avant</strong> l'ACE Tom de homes ; les renommages branchés à un service viennent en dernier.</p>
        <div className="space-y-1">
          {sorties.feuille.phases.map(ph => (
            <Phase key={ph.numero} phase={ph} ouverte={ouvertes.has(ph.numero)}
              basculer={() => setOuvertes(s => { const n = new Set(s); if (n.has(ph.numero)) n.delete(ph.numero); else n.add(ph.numero); return n })} />
          ))}
        </div>
      </section>

      {/* Référence NetSight */}
      <section className="border border-gray-200 rounded-lg p-3 space-y-2" aria-label="Référence NetSight">
        <div className="flex flex-wrap items-center gap-2">
          <ShieldCheck size={16} className="text-blue-600" />
          <h3 className="font-medium text-sm">Référence NetSight <span className="text-gray-500 font-normal">— {sorties.reference.partages} partage{sorties.reference.partages > 1 ? 's' : ''}, {sorties.reference.groupes} groupes, {sorties.reference.comptes} comptes</span></h3>
          <button type="button" disabled={occupe || rien} className={clsx(bouton, 'ml-auto')}
            onClick={() => void telecharger(partagesApi.chemins.reference(), nomFichier('reference-netsight-nas-mato', 'json'), 'application/json')}>
            <Download size={13} /> Télécharger .json</button>
        </div>
        <p className="text-xs text-gray-500">
          La cible validée au format de la référence approuvée de NetSight (comptes, groupes, droits et ACL par partage, partages nommés
          comme la cible). À charger dans NetSight <strong>une fois les gestes faits</strong> : il signale ensuite tout écart (D5). Seuls les
          partages dont la matrice est décidée y figurent.
        </p>
      </section>

      {/* Lecteurs réseau */}
      <section className="border border-gray-200 rounded-lg p-3 space-y-2" aria-label="Scripts des lecteurs réseau">
        <div className="flex items-center gap-2">
          <HardDrive size={16} className="text-blue-600" />
          <h3 className="font-medium text-sm">Lecteurs réseau <span className="text-gray-500 font-normal">— un script net use par personne, à lancer sur son poste</span></h3>
        </div>
        {sorties.lecteurs.length === 0
          ? <p className="text-xs text-gray-500 italic">Aucun lecteur validé.</p>
          : (
            <ul className="space-y-1">
              {sorties.lecteurs.map(l => (
                <li key={l.personne} className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-medium">{personneDe(l.personne, personnes)}</span>
                  <span className="text-xs text-gray-500">
                    {l.monter.length ? `à (re)monter : ${l.monter.join(' ')}` : ''}{l.monter.length && l.retirer.length ? ' · ' : ''}
                    {l.retirer.length ? `à retirer : ${l.retirer.join(' ')}` : ''}{l.poste ? ` · poste ${l.poste}` : ''}
                  </span>
                  <button type="button" disabled={occupe} className={clsx(bouton, 'ml-auto')}
                    onClick={() => void telecharger(partagesApi.chemins.lecteurs(l.personne), `lecteurs-reseau-${l.personne}.cmd`, 'text/plain')}>
                    <Download size={13} /> Script net use (.cmd)</button>
                </li>
              ))}
            </ul>
          )}
        <p className="text-xs text-gray-500">Le script ne contient que des <code>net use</code> : il détache la lettre puis la remonte sur le nouveau chemin, ou la détache seulement.
          Session ouverte avec le compte de la personne.</p>
      </section>
    </div>
  )
}
