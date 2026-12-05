/**
 * Paramètres › Demandes Mise à jour internet
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */
import { Download, Globe, RefreshCw } from 'lucide-react'
import { systemApi } from '../../api'
import DiagnosticIA from './DiagnosticIA'
import { useToast } from '../common/Toast'
import { EntreeInternetIaGeco } from '../ia/ReglageIaGeco'
import CollapsibleSection from '../common/CollapsibleSection'
import type { ParametresCtx, ParametresNav } from './useParametres'

export default function DemandesInternet({ ctx, nav }: { ctx: ParametresCtx; nav: ParametresNav }) {
  const { models, externesEtat, verifMaj, setNetConfirm, derniereVerif, pulls, setPulls, chargerModeles } = ctx
  const { secProps } = nav
  const toast = useToast()

  const mettreAJourModele = async (name: string) => {
    setPulls(p => ({ ...p, [name]: { status: 'démarrage…', pct: 0 } }))
    try {
      await systemApi.pullModel(name, prog => {
        if (prog.error) throw new Error(prog.error)
        const pct = prog.total ? Math.round(((prog.completed ?? 0) / prog.total) * 100) : 0
        setPulls(p => ({ ...p, [name]: { status: prog.status, pct } }))
      })
      toast.success(`${name} : à jour`)
      await chargerModeles(true)
    } catch {
      toast.error(`Échec mise à jour ${name}`)
    } finally {
      setPulls(p => { const n = { ...p }; delete n[name]; return n })
    }
  }

  // Résultat du DERNIER test par service (persistant) → badge « Testé le … » / « Liaison non vérifiée ».
  return (
    <CollapsibleSection {...secProps('set-internet')} id="set-internet" icon={<Globe size={16} className="text-blue-600" />} title="Demandes Mise à jour internet">
     <div className="pt-1">

    {/* ── Actions réseau centralisées (100% local ailleurs) ── */}
    <section>
      <div className="bg-blue-50 border border-blue-100 rounded-lg p-3 text-xs text-blue-800 mb-3">
        <strong>Matothèque travaille en local.</strong> Les actions ci-dessous sont les <strong>seules</strong> qui
        sortent sur Internet, et chacune demande <strong>ta confirmation</strong>. Aucune n'envoie de document
        — sauf l'<strong>IA GECO</strong>, quand tu l'actives : tes demandes interactives partent alors chez GECO.
        L'analyse de l'installation, elle, reste locale : elle prépare un prompt que <strong>tu</strong> copies.
      </div>
      <div className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">

        {/* Analyse de l'installation IA — locale ; fournit le prompt à copier pour une IA web. */}
        <DiagnosticIA />

        {/* IA GECO : seule entrée qui envoie des demandes (et documents joints) par internet — via le bouton, confirmé. */}
        <EntreeInternetIaGeco externesEtat={externesEtat} />

        {/* Vérifier les MAJ des modèles */}
        <div className="flex items-center justify-between px-4 py-3 gap-4">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <p className="text-sm font-medium text-gray-700">Vérifier les mises à jour des modèles IA</p>
              <span className={`text-[10px] px-1.5 py-0.5 rounded-full ${derniereVerif ? 'bg-green-50 text-green-600' : 'bg-gray-100 text-gray-400'}`}
                title={derniereVerif ? 'Date de la dernière vérification (locale)' : 'Aucune vérification effectuée'}>
                {derniereVerif
                  ? `Vérifié le ${new Date(derniereVerif).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}`
                  : 'Jamais vérifié'}
              </span>
            </div>
            <p className="text-xs text-gray-400 mt-0.5">
              Compare tes modèles au registre Ollama. <strong>Envoie uniquement le nom</strong> des
              modèles → <code>registry.ollama.ai</code>.
            </p>
          </div>
          <button type="button" disabled={verifMaj}
            onClick={() => setNetConfirm({
              titre: 'Vérifier les mises à jour',
              message: 'Contacte registry.ollama.ai pour comparer les versions. Seuls les NOMS des modèles sont envoyés — aucun document, tag, résumé ni nom de fichier.',
              action: () => chargerModeles(true),
            })}
            className="flex items-center gap-1.5 shrink-0 px-3 py-2 text-sm border border-blue-200 text-blue-600 rounded-lg hover:bg-blue-50 disabled:opacity-40 transition-colors">
            <RefreshCw size={14} className={verifMaj ? 'animate-spin' : ''} />
            {verifMaj ? 'Vérification…' : 'Vérifier'}
          </button>
        </div>

        {/* Modèles à mettre à jour (après vérif) */}
        <div className="px-4 py-3">
          <p className="text-sm font-medium text-gray-700 mb-0.5">Mettre à jour un modèle</p>
          {models.some(m => m.update === true) ? (
            <ul className="space-y-1.5 mt-2">
              {models.filter(m => m.update === true).map(m => {
                const pull = pulls[m.name]
                return (
                  <li key={m.name} className="flex items-center gap-2 text-sm">
                    <span className="flex-1 truncate">{m.name}</span>
                    {pull ? (
                      <span className="text-xs text-blue-600 shrink-0">{pull.status}{pull.pct ? ` ${pull.pct}%` : ''}</span>
                    ) : (
                      <button type="button"
                        onClick={() => setNetConfirm({
                          titre: 'Mettre à jour le modèle',
                          message: `Télécharge « ${m.name} » depuis Internet (ollama.com / Hugging Face). Téléchargement entrant — aucun document envoyé.`,
                          action: () => mettreAJourModele(m.name),
                        })}
                        className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-amber-300 text-amber-600 hover:bg-amber-50 shrink-0">
                        <Download size={13} /> Mettre à jour
                      </button>
                    )}
                  </li>
                )
              })}
            </ul>
          ) : (
            <p className="text-xs text-gray-400 mt-0.5">
              Lance d'abord « Vérifier » ci-dessus — les modèles avec une MAJ disponible apparaîtront ici.
            </p>
          )}
        </div>

        {/* Vérification des liens Administration (déclenchée depuis l'éditeur de liens) */}
        <div className="px-4 py-3">
          <p className="text-sm font-medium text-gray-700">Vérifier les liens Administration</p>
          <p className="text-xs text-gray-400 mt-0.5">
            Bouton <strong>« Vérifier les liens »</strong> dans <em>Administration — liens</em> ci-dessus :
            sonde chaque site pour repérer les <strong>redirections</strong> (service déplacé) et les
            adresses <strong>injoignables</strong>. <strong>Seules les URLs</strong> sont envoyées.
          </p>
        </div>

        {/* ClamAV info (auto, hors UI) */}
        <div className="px-4 py-3">
          <p className="text-sm font-medium text-gray-700">Antivirus (ClamAV) — base virale</p>
          <p className="text-xs text-gray-400 mt-0.5">
            Se met à jour <strong>automatiquement</strong> dans son conteneur (définitions antivirus,
            entrant). Aucune action manuelle, aucun document envoyé.
          </p>
        </div>

        {/* Veille RSS (déclenchée depuis la page Dossiers) */}
        <div className="px-4 py-3">
          <p className="text-sm font-medium text-gray-700">Veille RSS (page Dossiers)</p>
          <p className="text-xs text-gray-400 mt-0.5">
            Bouton <strong>« Rafraîchir la veille »</strong> dans un dossier : télécharge le contenu des
            <strong> flux RSS que tu as ajoutés</strong>, sur <strong>confirmation</strong>. Seules les
            <strong> URLs de ces flux</strong> sont contactées (téléchargement <strong>entrant</strong>) ;
            aucun document, tag, résumé, chemin ni nom de fichier n'est envoyé. Jamais de récupération automatique.
          </p>
        </div>

        {/* Règles des congés de naissance (déclenchée depuis le panneau Congés du planning) */}
        <div className="px-4 py-3">
          <p className="text-sm font-medium text-gray-700">Règles des congés de naissance</p>
          <p className="text-xs text-gray-400 mt-0.5">
            Bouton <strong>« Vérifier en ligne »</strong> dans <em>Devenir parent › Planning › Congés
            de naissance</em> : lit <strong>5 pages publiques</strong> de service-public.gouv.fr et
            ameli.fr, sur <strong>confirmation</strong>, et y cherche seul les durées utilisées par le
            calcul (et les jours fériés de l'année). Téléchargement <strong>entrant</strong> : ni vos dates, ni vos réglages, ni aucun
            document ne sont envoyés. Il signale un écart, il ne corrige jamais une règle.
          </p>
        </div>
      </div>
    </section>
     </div>
    </CollapsibleSection>
  )
}
