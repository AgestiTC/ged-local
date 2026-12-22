/**
 * Rangement › Photos (docs/plan-photos-synology.md) : les photos qui ne sont pas dans Synology Photos, dossier par dossier,
 * avec leurs dates, leurs lieux et les doublons probables (étape 2) ; à qui elles sont, et leur rangement dans le dossier
 * `Photos` de chacun, par lots annulables (étape 3) — vers un autre compte ou le partage `photo`, le lot copie, contrôle
 * l'empreinte, puis met l'original en quarantaine (étape 4).
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Copy, Images, Loader2, RefreshCw } from 'lucide-react'
import { extractApiError } from '../../api'
import { photosApi, type DecisionPhotos as Decision, type PhotosARanger as Donnees } from '../../api/photosARanger'
import { useAuthStore } from '../../stores/authStore'
import { lienAideWiki } from '../../utils/aideWiki'
import { copierTexte } from '../../utils/clipboard'
import { nombre, tailleLisible } from '../../utils/formatInventaire'
import LienSynologyPhotos from '../common/LienSynologyPhotos'
import { useToast } from '../common/Toast'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import type { CarteEmplacement, Colonne } from '../explorateur/types'
import DecisionPhotos from './DecisionPhotos'
import {
  additionner, CHOIX_PHOTOS, decisionDe, filAriane, libelleEndroit, lieuxLisibles, niveau, periode, sous, type LignePhotos,
} from './niveauxPhotos'
import RangerPhotos from './RangerPhotos'

// Titre EXACT de la page d'aide du wiki (texte source : docs/aide/photos-dates-lieux.md, partie 6).
export const PAGE_AIDE_PHOTOS = 'Retrouver ses photos par date et par lieu'

const colonneDecision = (decisions: readonly Decision[]): Colonne<LignePhotos> => ({
  cle: 'decision', titre: 'À qui', alignement: 'gauche', info: 'La décision du dossier, ou celle d\'un dossier parent (en gris)',
  rendu: l => {
    const d = decisionDe(l.chemin, decisions)
    if (!d) return <span className="text-gray-400">—</span>
    const herite = d.chemin.toLowerCase() !== l.chemin.toLowerCase()
    return <span className={`whitespace-nowrap ${herite ? 'text-gray-500' : 'font-medium text-green-700'}`}>{CHOIX_PHOTOS[d.choix]}</span>
  },
})

const COLONNES: Colonne<LignePhotos>[] = [
  { cle: 'photos', titre: 'Photos', rendu: l => nombre(l.photos) },
  { cle: 'dates', titre: 'Dates', alignement: 'gauche', info: 'Première et dernière prise de vue, selon l\'appareil photo',
    rendu: l => <span className="whitespace-nowrap">{periode(l.de, l.a)}</span> },
  { cle: 'lieux', titre: 'Lieux', alignement: 'gauche', masquer: 'md', info: 'Communes connues par la position GPS, ou validées',
    rendu: l => <span title={lieuxLisibles(l.lieux, 30)}>{lieuxLisibles(l.lieux) || '—'}</span> },
  { cle: 'deja', titre: 'Déjà rangées', masquer: 'sm',
    info: 'Probablement déjà dans Synology Photos : même taille et même seconde de prise de vue',
    rendu: l => (l.deja ? nombre(l.deja) : '—'), classeCellule: l => (l.deja ? 'text-amber-700' : 'text-gray-400') },
  { cle: 'doubles', titre: 'En double', masquer: 'md',
    info: 'Probablement en plusieurs exemplaires, dont aucun dans Synology Photos',
    rendu: l => (l.doubles ? nombre(l.doubles) : '—'), classeCellule: l => (l.doubles ? 'text-amber-700' : 'text-gray-400') },
  { cle: 'autres', titre: 'Autres images', masquer: 'md',
    info: 'Images des mêmes dossiers sans date d\'appareil photo (logos, scans, images reçues), ou pas encore lues',
    rendu: l => (l.autres + l.a_lire ? nombre(l.autres + l.a_lire) : '—'), classeCellule: () => 'text-gray-500' },
]

export default function PhotosARanger() {
  const toast = useToast()
  const [donnees, setDonnees] = useState<Donnees | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [charge, setCharge] = useState(false)
  const [endroit, setEndroit] = useState<string | null>(null)
  const [chemin, setChemin] = useState('')
  const aide = lienAideWiki(useAuthStore(s => s.wikiUrl), PAGE_AIDE_PHOTOS)

  const charger = useCallback(async () => {
    setCharge(true)
    try {
      const r = await photosApi.lister()
      setDonnees(r)
      setErreur(null)
      setEndroit(e => {
        if (e && r.endroits.some(x => x.chemin === e)) return e
        setChemin(r.endroits[0]?.chemin ?? '')
        return r.endroits[0]?.chemin ?? null
      })
    } catch (err) { setErreur(extractApiError(err, 'Lecture des photos impossible')) }
    finally { setCharge(false) }
  }, [])
  useEffect(() => { void charger() }, [charger])

  const lignes = useMemo(() => (donnees && chemin ? niveau(donnees.dossiers, chemin) : []), [donnees, chemin])
  const total = useMemo(() => additionner(donnees && chemin ? sous(donnees.dossiers, chemin) : []), [donnees, chemin])
  const colonnes = useMemo(() => [COLONNES[0], colonneDecision(donnees?.decisions ?? []), ...COLONNES.slice(1)], [donnees])
  // L'emplacement du Rangement qui contient le compte affiché : c'est lui qui range (le plus profond).
  const emplacement = useMemo(() => {
    if (!donnees || !endroit) return null
    const e = endroit.toLowerCase()
    return donnees.emplacements.filter(x => e === x.racine.toLowerCase() || e.startsWith(`${x.racine.toLowerCase()}/`))
      .sort((a, b) => b.racine.length - a.racine.length)[0] ?? null
  }, [donnees, endroit])

  if (!donnees) {
    return erreur
      ? <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-3">{erreur}{' '}
          <button type="button" onClick={() => void charger()} className="underline">Réessayer</button></div>
      : <div className="text-center text-gray-500 py-16"><Loader2 size={28} className="animate-spin mx-auto" /></div>
  }

  const toutes = donnees.endroits.reduce((n, e) => n + e.photos, 0)
  const aLire = donnees.endroits.reduce((n, e) => n + e.a_lire, 0)
  const cartes: CarteEmplacement[] = donnees.endroits.map(e => ({
    id: e.chemin, libelle: libelleEndroit(e.chemin), adresse: e.chemin, Icone: Images, valeur: `${nombre(e.photos)} photos`,
    pourcent: toutes ? Math.round((e.photos * 100) / toutes) : null, libellePart: 'Part des photos à ranger',
    etat: e.a_lire ? `${nombre(e.a_lire)} images pas encore lues` : `sur ${nombre(e.images)} images`,
  }))
  const copier = async () => {
    if (await copierTexte(chemin)) toast.success('Chemin du dossier copié.')
    else toast.error('Copie impossible.')
  }

  return (
    <div className="space-y-3">
      <div className="text-sm text-gray-600 space-y-1">
        <p>Les photos du NAS qui ne sont pas dans Synology Photos. Une « photo » porte la date écrite par l'appareil.
          Choisis à qui sont les photos d'un dossier ; rien ne bouge avant un lot, que tu valides et qui s'annule d'un clic.{' '}
          <LienSynologyPhotos />
          {aide && <>{' '}<a href={aide} target="_blank" rel="noopener noreferrer" className="text-blue-600 underline">Comment ça marche ?</a></>}</p>
        {aLire > 0 && (
          <p className="text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
            {nombre(aLire)} images n'ont pas encore été lues : la liste est incomplète. La lecture se fait la nuit, en une ou
            plusieurs fois.
          </p>
        )}
      </div>
      {erreur && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2">{erreur}</p>}
      {donnees.endroits.length === 0
        ? <p className="text-sm text-gray-500 py-12 text-center">Toutes les images du NAS sont dans Synology Photos.</p>
        : <ExplorateurDossiers<LignePhotos>
            cartes={cartes}
            choisi={endroit}
            onChoisir={id => { setEndroit(String(id)); setChemin(String(id)) }}
            piedGauche={<div className="text-xs text-gray-500 space-y-1">
              <p>Total hors de Synology Photos : <strong>{nombre(toutes)} photos</strong></p>
              {donnees.telephone > 0 && <p>{nombre(donnees.telephone)} images de sauvegardes de téléphone, laissées de côté.</p>}
            </div>}
            fil={endroit ? filAriane(endroit, chemin) : null}
            onAller={setChemin}
            actions={<>
              <button type="button" onClick={() => void copier()}
                className="flex items-center gap-1 text-sm px-3 py-1.5 border border-gray-300 rounded hover:bg-gray-50">
                <Copy size={15} /> Copier le chemin
              </button>
              <button type="button" onClick={() => void charger()} disabled={charge} aria-label="Actualiser"
                className="px-2 py-1.5 border border-gray-300 rounded hover:bg-gray-50 disabled:opacity-50">
                <RefreshCw size={15} className={charge ? 'animate-spin' : undefined} />
              </button>
            </>}
            totaux={total.photos > 0 && <>
              <span><strong>{nombre(total.photos)}</strong> photos</span>
              <span>{tailleLisible(total.octets)}</span>
              <span>{periode(total.de, total.a)}</span>
              {total.deja > 0 && <span className="text-amber-700">{nombre(total.deja)} probablement déjà rangées</span>}
              {total.doubles > 0 && <span className="text-amber-700">{nombre(total.doubles)} probablement en double</span>}
            </>}
            tableau={{ lignes, colonnes, texteVide: 'Aucune photo trouvée ici pour l\'instant.' }}
          />}
      {endroit && chemin && (
        <DecisionPhotos chemin={chemin} endroit={endroit} decisions={donnees.decisions} apresChangement={() => void charger()} />
      )}
      {emplacement && (
        <RangerPhotos emplacement={emplacement} apresChangement={() => void charger()}
          sous={chemin.toLowerCase().startsWith(`${emplacement.racine.toLowerCase()}/`) ? chemin.slice(emplacement.racine.length + 1) : ''} />
      )}
    </div>
  )
}
