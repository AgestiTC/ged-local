/**
 * Écran « Nouveautés » — le journal des versions (CHANGELOG), ouvert d'un clic sur le numéro de
 * version sous « Matothèque ». Dix versions à la fois, du plus récent au plus ancien ; la version
 * installée est signalée.
 */
import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { Sparkles } from 'lucide-react'
import Modale from './Modale'
import { systemApi, type NoteVersion } from '../../api'

const PAR_PAGE = 10

function dateFr(iso: string | null): string {
  if (!iso) return ''
  const [a, m, j] = iso.split('-')
  return `${j}/${m}/${a}`
}

export default function NouveautesModale({ versionInstallee, onFermer }: {
  versionInstallee?: string
  onFermer: () => void
}) {
  const [versions, setVersions] = useState<NoteVersion[]>([])
  const [total, setTotal] = useState(0)
  const [chargement, setChargement] = useState(true)
  const [erreur, setErreur] = useState(false)

  const charger = (depart: number) => {
    setChargement(true)
    setErreur(false)
    systemApi.nouveautes(depart, PAR_PAGE)
      .then(p => {
        setVersions(v => (depart === 0 ? p.versions : [...v, ...p.versions]))
        setTotal(p.total)
      })
      .catch(() => setErreur(true))
      .finally(() => setChargement(false))
  }

  useEffect(() => { charger(0) }, [])

  return (
    <Modale titre="Nouveautés" onFermer={onFermer} largeur="3xl" icone={<Sparkles className="w-5 h-5 text-blue-500" />}>
      <div className="max-h-[70vh] overflow-y-auto pr-1 space-y-6">
        {versions.map(v => {
          const installee = v.version === versionInstallee
          return (
            <section key={v.version} aria-label={`Version ${v.version}`}>
              <h3 className="flex flex-wrap items-baseline gap-x-2 text-base font-semibold text-gray-900 dark:text-gray-100">
                <span>v{v.version}</span>
                {v.date && <span className="text-xs font-normal text-gray-500">{dateFr(v.date)}</span>}
                {installee && (
                  <span className="rounded-full bg-green-100 px-2 py-0.5 text-[11px] font-medium text-green-800">installée</span>
                )}
              </h3>
              {v.titre && <p className="text-sm text-gray-700 dark:text-gray-300">{v.titre}</p>}
              <div className="prose prose-sm max-w-none mt-2 dark:prose-invert">
                <ReactMarkdown>{v.contenu}</ReactMarkdown>
              </div>
            </section>
          )
        })}
        {!chargement && !erreur && total === 0 && (
          <p className="text-sm text-gray-500">Aucune note de version n'est disponible sur ce serveur.</p>
        )}
        {erreur && <p className="text-sm text-red-600">Impossible de lire les notes de version.</p>}
        {chargement && <p className="text-sm text-gray-500">Chargement…</p>}
        {!chargement && versions.length < total && (
          <button type="button" onClick={() => charger(versions.length)}
            className="w-full rounded-md border border-gray-300 py-2 text-sm text-gray-700 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-gray-800">
            Voir les versions précédentes ({total - versions.length} restantes)
          </button>
        )}
      </div>
    </Modale>
  )
}
