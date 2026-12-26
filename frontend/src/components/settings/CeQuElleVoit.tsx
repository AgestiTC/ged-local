/**
 * Paramètres › Utilisateurs › « Ce qu'elle voit » — plan accès par dossier, étape 2 (administrateur).
 *
 * Liste blanche : rien d'ouvert = rien de visible. On ouvre un DOSSIER (explorateur commun, maquette A, avec
 * les dossiers de la GED) ou une CATÉGORIE ; un document est visible si l'un OU l'autre l'est. En haut, ce que
 * ces ouvertures donnent vraiment, en nombre de documents : une catégorie de l'IA ouvre parfois plus qu'on ne croit.
 * Chaque clic s'applique tout de suite et s'inscrit au journal d'activité.
 *
 * Deux onglets (plan menus par personne, D6) : « Documents » (ci-dessus) et « Menus et outils » (MenusEtOutils).
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Eye, FileText, Folder, Tag, X } from 'lucide-react'
import { clsx } from 'clsx'
import { authApi, documentsApi, extractApiError, searchApi, type AccesPersonne, type OuvertureAcces, type TypeOuverture } from '../../api'
import { nombre } from '../../utils/formatInventaire'
import LoadingSpinner from '../common/LoadingSpinner'
import Modale from '../common/Modale'
import { useToast } from '../common/Toast'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import type { Colonne, LigneDossier, SourceExplorateur } from '../explorateur/types'
import { useNiveaux } from '../explorateur/useNiveaux'
import MenusEtOutils from './MenusEtOutils'

type Ligne = LigneDossier

/** Les dossiers de la GED (les fichiers s'ouvrent un par un depuis leur fiche) ; `''` = les emplacements. */
const SOURCE: SourceExplorateur<Ligne> = {
  racine: { libelle: 'Emplacements', chemin: '' },
  enfants: async chemin => chemin
    ? (await documentsApi.dossierGed(chemin)).dossiers.map(d => ({ chemin: d.chemin, nom: d.nom, est_dossier: true, poids: d.documents }))
    : (await documentsApi.emplacementsGed()).emplacements.map(e => ({ chemin: e.chemin, nom: e.libelle, est_dossier: true, poids: e.documents })),
}

const sansBarre = (chemin: string) => chemin.replace(/\/+$/, '')

/** L'ouverture de dossier qui donne `chemin` : lui-même d'abord, sinon un dossier au-dessus. Même règle que le serveur. PURE. */
export function ouvertureDuDossier(chemin: string, ouvertures: readonly OuvertureAcces[]): { ouverture: OuvertureAcces; directe: boolean } | null {
  const c = sansBarre(chemin)
  const dossiers = ouvertures.filter(o => o.type === 'dossier')
  const directe = dossiers.find(o => o.valeur === c)
  if (directe) return { ouverture: directe, directe: true }
  const parent = dossiers.find(o => c.startsWith(`${o.valeur}/`))
  return parent ? { ouverture: parent, directe: false } : null
}

/** Un serveur entier (« smb://nas ») ne s'ouvre pas d'un coup : le serveur le refuse, on ne le propose pas. PURE. */
export const serveurEntier = (chemin: string) => /^smb:\/\/[^/]*\/?$/.test(chemin)

/** Adresse lisible d'une ouverture : sans le préfixe réseau, le wiki par son nom. PURE. */
export function libelleOuverture(o: Pick<OuvertureAcces, 'type' | 'valeur' | 'nom'>): string {
  if (o.type === 'document') return o.nom ?? 'Un document retiré de la GED'
  if (o.type === 'dossier' && o.valeur === 'wiki:') return 'Tout le wiki'
  return o.type === 'dossier' ? o.valeur.replace(/^smb:\/\/[^/]+\//, '') : o.valeur
}

const ICONES = { dossier: Folder, categorie: Tag, document: FileText }

export default function CeQuElleVoit({ personneId, nom, onFermer, onModifie, vueInitiale = 'documents' }: {
  personneId: string; nom: string; onFermer: () => void
  /** Un menu a été ouvert ou fermé : la liste des personnes recompte. */
  onModifie?: () => void
  vueInitiale?: 'documents' | 'menus'
}) {
  const toast = useToast()
  const [vue, setVue] = useState<'documents' | 'menus'>(vueInitiale)
  const [acces, setAcces] = useState<AccesPersonne | null>(null)
  const [categories, setCategories] = useState<{ categorie: string; nb_documents: number }[] | null>(null)
  const [onglet, setOnglet] = useState<'dossiers' | 'categories'>('dossiers')
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState(false)
  const niveaux = useNiveaux<Ligne>(SOURCE, { onErreur: e => toast.error(extractApiError(e, 'Dossier illisible')) })

  const charger = useCallback(async () => {
    try {
      setAcces(await authApi.acces(personneId))
      setErreur(null)
    } catch (e) {
      setErreur(extractApiError(e, 'Lecture des accès impossible'))
    }
  }, [personneId])
  useEffect(() => { void charger() }, [charger])
  useEffect(() => {
    if (onglet !== 'categories' || categories) return
    searchApi.getCategories().then(r => setCategories(r.categories))
      .catch(e => { setCategories([]); toast.error(extractApiError(e, 'Lecture des catégories impossible')) })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onglet])

  const agir = async (geste: () => Promise<unknown>) => {
    setOccupe(true)
    try {
      await geste()
    } catch (e) {
      toast.error(extractApiError(e, "L'action a échoué"))
    }
    await charger()      // l'écran montre toujours l'état du serveur, réussite ou non
    setOccupe(false)
  }
  const ouvrir = (type: TypeOuverture, valeur: string) => agir(() => authApi.ouvrirAcces(personneId, type, valeur))
  const fermer = (o: OuvertureAcces) => agir(() => authApi.fermerAcces(personneId, o.id))

  const ouvertures = useMemo(() => acces?.ouvertures ?? [], [acces])
  const nbDe = (o: OuvertureAcces) => acces?.apercu.detail.find(d => d.type === o.type && d.valeur === o.valeur)?.documents ?? 0

  const bouton = (ouverte: OuvertureAcces | undefined, type: TypeOuverture, valeur: string, libelle: string) => (
    <button type="button" disabled={occupe || !acces} aria-label={`${ouverte ? 'Fermer' : 'Ouvrir'} ${libelle}`}
      onClick={e => { e.stopPropagation(); void (ouverte ? fermer(ouverte) : ouvrir(type, valeur)) }}
      className={clsx('px-2 py-0.5 text-xs border rounded-lg disabled:opacity-50',
        ouverte ? 'border-green-300 bg-green-50 text-green-800 hover:bg-green-100' : 'border-gray-300 text-gray-700 hover:bg-gray-50')}>
      {ouverte ? 'Ouvert · fermer' : 'Ouvrir'}
    </button>
  )

  const colonnes: Colonne<Ligne>[] = [
    { cle: 'documents', titre: 'Documents', masquer: 'sm', rendu: l => nombre(l.poids) },
    { cle: 'acces', titre: 'Accès', rendu: l => {
      const o = ouvertureDuDossier(l.chemin, ouvertures)
      if (o && !o.directe) return <span className="text-xs text-green-800" title={`Ouvert par « ${libelleOuverture(o.ouverture)} »`}>ouvert au-dessus</span>
      if (serveurEntier(l.chemin)) return <span className="text-xs text-gray-500">choisir un dossier dedans</span>
      return bouton(o?.ouverture, 'dossier', l.chemin, l.nom)
    } },
  ]

  const classeOnglet = (actif: boolean) => clsx('px-3 py-2 text-sm border-b-2',
    actif ? 'border-blue-500 text-blue-600 font-medium' : 'border-transparent text-gray-500 hover:text-gray-700')

  return (
    <Modale titre={`Ce que voit ${nom}`} icone={<Eye size={16} className="text-blue-600" />} largeur="5xl" onFermer={onFermer}>
      <div role="tablist" aria-label="Réglages de la personne" className="flex border-b border-gray-200 mb-4">
        <button type="button" role="tab" aria-selected={vue === 'documents'} onClick={() => setVue('documents')}
          className={classeOnglet(vue === 'documents')}>Documents</button>
        <button type="button" role="tab" aria-selected={vue === 'menus'} onClick={() => setVue('menus')}
          className={classeOnglet(vue === 'menus')}>Menus et outils</button>
      </div>
      {vue === 'menus' && <MenusEtOutils personneId={personneId} nom={nom} onModifie={onModifie} />}
      {vue === 'documents' && <>
      {erreur && <p role="alert" className="text-sm text-red-700 mb-3">{erreur}</p>}
      {!acces && !erreur && <LoadingSpinner label="Chargement…" />}
      {acces?.voit_tout && <p className="text-sm text-gray-600">Administrateur : voit tous les documents.</p>}
      {acces && !acces.voit_tout && (
        <div className="space-y-4">
          <section aria-label="Accès ouverts">
            <p role="status" className="text-sm text-gray-700 mb-2">
              {ouvertures.length === 0
                ? <><strong>Aucun document</strong> : rien n'est ouvert. Choisissez un dossier ou une catégorie ci-dessous.</>
                : <><strong>{nombre(acces.apercu.documents)} document{acces.apercu.documents > 1 ? 's' : ''}</strong>, plus ses propres scans et pièces jointes de mails rangées.</>}
            </p>
            <ul className="flex flex-wrap gap-2">
              {ouvertures.map(o => {
                const Icone = ICONES[o.type]
                return (
                  <li key={o.id} title={o.valeur} className="inline-flex items-center gap-1.5 text-xs bg-green-50 border border-green-200 text-green-900 rounded-full pl-2.5 pr-1 py-1 max-w-full">
                    <Icone size={12} className="shrink-0" aria-hidden="true" />
                    <span className="truncate">{libelleOuverture(o)}</span>
                    {o.type !== 'document' && <span className="text-green-700 shrink-0">{nombre(nbDe(o))} doc.</span>}
                    <button type="button" disabled={occupe} onClick={() => void fermer(o)} aria-label={`Retirer ${libelleOuverture(o)}`}
                      className="p-0.5 rounded-full hover:bg-green-200 disabled:opacity-50"><X size={12} /></button>
                  </li>
                )
              })}
            </ul>
          </section>

          <div role="group" aria-label="Ouvrir par" className="flex border-b border-gray-200">
            <button type="button" aria-pressed={onglet === 'dossiers'} onClick={() => setOnglet('dossiers')} className={classeOnglet(onglet === 'dossiers')}>Dossiers</button>
            <button type="button" aria-pressed={onglet === 'categories'} onClick={() => setOnglet('categories')} className={classeOnglet(onglet === 'categories')}>Catégories</button>
          </div>

          {onglet === 'dossiers' && (
            <ExplorateurDossiers<Ligne>
              fil={niveaux.fil}
              onAller={niveaux.aller}
              avantTableau={niveaux.chargement && niveaux.lignes.length === 0 ? <LoadingSpinner label="Lecture des dossiers…" /> : null}
              tableau={niveaux.chargement && niveaux.lignes.length === 0 ? null : {
                lignes: niveaux.lignes, colonnes, onOuvrir: niveaux.ouvrir, titrePart: 'Part des documents',
                texteVide: 'Aucun sous-dossier ici.',
              }}
            />
          )}
          {onglet === 'categories' && (categories === null ? <LoadingSpinner label="Lecture des catégories…" /> : (
            <ul className="divide-y divide-gray-100">
              {categories.map(c => (
                <li key={c.categorie} className="flex items-center gap-3 py-1.5 text-sm">
                  <span className="flex-1 min-w-0 break-words">{c.categorie}</span>
                  <span className="text-xs text-gray-500">{nombre(c.nb_documents)} doc.</span>
                  {bouton(ouvertures.find(o => o.type === 'categorie' && o.valeur === c.categorie), 'categorie', c.categorie, c.categorie)}
                </li>
              ))}
              {categories.length === 0 && <li className="text-sm text-gray-500 py-2">Aucune catégorie.</li>}
            </ul>
          ))}
          <p className="text-xs text-gray-500">
            Un document est visible si son dossier <strong>ou</strong> sa catégorie est ouvert. La catégorie vient de l'IA,
            elle peut se tromper. Les changements s'appliquent tout de suite.
          </p>
        </div>
      )}
      </>}
    </Modale>
  )
}
