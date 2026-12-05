/**
 * Paramètres › Antivirus
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { ShieldAlert, ShieldCheck } from 'lucide-react'
import { clsx } from 'clsx'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresCtx, ParametresNav } from './useParametres'
import { formatOctets } from '../../utils/format'

export default function AntivirusSection({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { antivirus, antivirusErreur } = ctx
  const { secProps } = nav
  return (
    <CollapsibleSection {...secProps('set-antivirus')} id="set-antivirus" icon={<ShieldCheck size={16} className="text-emerald-600" />} title="Antivirus">
     <div className="pt-1">

    {/* ── Antivirus ──────────────────────────────────────
        Un tableau de bord antivirus qui n'affiche que « service : OK » ne dit rien d'utile.
        Ce qui compte n'est pas que clamd réponde, c'est COMBIEN de documents sont passés
        sans être regardés — et lesquels. */}
    <section className="space-y-3">
      <h2 className="text-base font-semibold text-gray-800 mb-1">ClamAV — ce qui a été examiné</h2>

      {!antivirus ? (
        antivirusErreur
          ? <p className="text-sm text-red-600">État de l'antivirus indisponible (serveur injoignable ?) — rechargez la page.</p>
          : <p className="text-sm text-gray-400">Chargement…</p>
      ) : (
        <>
          {/* État du service */}
          <div className="bg-white border border-gray-200 rounded-lg p-4 flex flex-wrap items-center gap-3">
            <span className={clsx('inline-block w-2.5 h-2.5 rounded-full',
              !antivirus.service.actif ? 'bg-gray-300'
                : antivirus.service.joignable ? 'bg-emerald-500' : 'bg-red-500')} />
            <span className="text-sm text-gray-700">
              {!antivirus.service.actif ? 'Antivirus désactivé dans la configuration'
                : antivirus.service.joignable ? 'Service joignable' : 'Service INJOIGNABLE'}
            </span>
            {antivirus.service.adresse && (
              <code className="text-xs text-gray-400">{antivirus.service.adresse}</code>
            )}
            <span className="ml-auto text-xs text-gray-500">
              {antivirus.total_documents.toLocaleString('fr-FR')} documents indexés
            </span>
          </div>

          {/* Ce qui n'a PAS été examiné — l'information qui manquait */}
          {antivirus.a_examiner > 0 && (
            <p className="flex items-start gap-2 text-sm px-3 py-2.5 rounded-lg bg-amber-50 text-amber-900 border border-amber-200">
              <ShieldAlert size={15} className="mt-0.5 shrink-0" />
              <span>
                <strong>{antivirus.a_examiner.toLocaleString('fr-FR')} documents</strong> sur
                lesquels l'antivirus n'affirme rien. Ils sont indexés et consultables — ce n'est
                pas une alerte, c'est une <strong>absence d'examen</strong>. Un fichier trop
                gros pour la limite de ClamAV, ou indexé pendant que le service était muet, ne
                doit pas être compté comme sain.
              </span>
            </p>
          )}

          {/* Ce que ClamAV ne PEUT PAS scanner — calculé sur la taille, sans rien relire. */}
          <p className="text-sm text-gray-600 px-3 py-2.5 rounded-lg bg-gray-50 border border-gray-200">
            Limite de ClamAV : <strong>{antivirus.limite.mo} Mo</strong> par fichier. Au-delà,
            il <strong>refuse</strong> de scanner —{' '}
            {antivirus.limite.documents_au_dessus === 0 ? (
              <>et aucun de tes documents ne dépasse cette taille.</>
            ) : (
              <><strong>{antivirus.limite.documents_au_dessus.toLocaleString('fr-FR')} documents</strong>{' '}
              dépassent ce seuil et ne peuvent donc pas être examinés en l'état, quelle que soit
              leur ligne ci-dessous.</>
            )}
          </p>

          {/* Répartition */}
          <div className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
            {([
              ['sain', 'Examiné, rien trouvé', 'bg-emerald-500'],
              ['infecte', 'Menace détectée — non indexé', 'bg-red-500'],
              ['non_scanne', 'NON examiné (trop gros, ou service muet)', 'bg-amber-500'],
              ['desactive', 'Antivirus éteint au moment de l’indexation', 'bg-gray-400'],
              ['inconnu', 'Indexé avant que l’état ne soit enregistré (< v1.79.0)', 'bg-gray-300'],
            ] as const).map(([cle, libelle, couleur]) => {
              const v = antivirus.repartition[cle]
              if (!v) return null
              const pct = antivirus.total_documents
                ? Math.round((v.documents / antivirus.total_documents) * 100) : 0
              const fichiers = antivirus.apercus[cle] ?? []
              return (
                <div key={cle}>
                  <div className="flex items-center gap-3 px-4 py-2.5">
                    <span className={clsx('inline-block w-2 h-2 rounded-full shrink-0', couleur)} />
                    <span className="text-sm text-gray-700 flex-1 min-w-0">{libelle}</span>
                    <span className="text-sm text-gray-800 tabular-nums">
                      {v.documents.toLocaleString('fr-FR')}
                    </span>
                    <span className="text-xs text-gray-400 w-10 text-right tabular-nums">{pct} %</span>
                  </div>
                  {/* Les fichiers concernés, nommés. Un compteur seul ne permet pas d'agir :
                      « 3 infectés » ne dit pas lesquels, ni où ils sont. */}
                  {fichiers.length > 0 && (
                    <ul className="px-4 pb-2.5 space-y-1">
                      {fichiers.map(f => (
                        <li key={f.id} className="flex items-baseline gap-2 text-xs">
                          <span className="text-gray-700 truncate max-w-md" title={f.chemin}>{f.nom}</span>
                          <span className="text-gray-400 tabular-nums shrink-0">
                            {formatOctets(f.taille_octets)}
                          </span>
                          {f.detail && cle === 'infecte' && (
                            <span className="text-red-600 truncate" title={f.detail}>{f.detail}</span>
                          )}
                        </li>
                      ))}
                      {v.documents > fichiers.length && (
                        <li className="text-xs text-gray-400">
                          … et {(v.documents - fichiers.length).toLocaleString('fr-FR')} autres
                        </li>
                      )}
                    </ul>
                  )}
                </div>
              )
            })}
          </div>

          <p className="text-xs text-gray-500 px-3 py-2 rounded-lg bg-gray-50 border border-gray-200">
            <strong>Aucun fichier n'est mis en quarantaine ni déplacé.</strong> Un document
            infecté est simplement <strong>refusé à l'indexation</strong> et marqué en erreur —
            le fichier, lui, reste où il est sur le partage. Et « antivirus éteint » décrit la
            configuration au moment de l'indexation, ce n'est pas un isolement. La seule
            quarantaine de Matothèque est celle des <strong>doublons</strong>, sans rapport.
          </p>
          <p className="text-xs text-gray-400">
            Il n'y a pas encore d'action « re-scanner » : elle demande de récupérer chaque
            fichier (y compris sur le NAS) et de le repasser dans le pipeline. La donnée est
            là, l'action viendra.
          </p>
        </>
      )}
    </section>

     </div>
    </CollapsibleSection>
  )
}
