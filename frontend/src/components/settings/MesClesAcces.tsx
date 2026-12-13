/**
 * Mes clés d'accès (passkeys) — chacun gère les siennes : liste, ajout, nom, retrait.
 * Servi à tous sur `/cles-acces` (menu utilisateur) et, pour les administrateurs, dans Paramètres › Sécurité.
 * Ajouter exige une session ouverte par le compte du NAS il y a moins de 15 minutes (le serveur le vérifie).
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Fingerprint, LogIn, Pencil, Plus, Trash2 } from 'lucide-react'
import { authApi } from '../../api'
import { clesAccesApi, type CleAcces, type MesCles } from '../../api/clesAcces'
import { useAuthStore } from '../../stores/authStore'
import { urlConnexion } from '../../utils/acces'
import { clesPossibles, creerCle, messageEchecCle } from '../../utils/clesAcces'
import { saisirTexte, useConfirmation } from '../common/Confirmation'
import LoadingSpinner from '../common/LoadingSpinner'
import { useToast } from '../common/Toast'
import MonAdresseConnexion from './MonAdresseConnexion'
import { extractApiError } from './parametresUtils'

const NOM_MAX = 60

function date(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : 'jamais'
}

export default function MesClesAcces() {
  const toast = useToast()
  const confirmer = useConfirmation()
  const adresseConnexion = useAuthStore(s => s.adresseConnexion)
  const connecte = useAuthStore(s => s.authActive && s.utilisateur !== null)
  const [etat, setEtat] = useState<MesCles | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [nom, setNom] = useState('')
  const [enCours, setEnCours] = useState(false)
  const possible = clesPossibles(adresseConnexion)

  const charger = useCallback(async () => {
    try {
      setEtat(await clesAccesApi.lister())
      setErreur(null)
    } catch (e) {
      setErreur(extractApiError(e))
    }
  }, [])

  useEffect(() => { if (connecte) void charger() }, [charger, connecte])

  if (!connecte) return <p className="text-sm text-gray-500">Connectez-vous pour gérer vos clés d'accès.</p>

  const ajouter = async (e: FormEvent) => {
    e.preventDefault()
    const propre = nom.trim()
    if (!propre || enCours) return
    setEnCours(true)
    try {
      const credential = await creerCle(await clesAccesApi.optionsAjout())
      await clesAccesApi.ajouter(propre, credential)
      setNom('')
      toast.success(`Clé d'accès « ${propre} » ajoutée.`)
    } catch (err) {
      const message = messageEchecCle(err)
      if (message) toast.error(message)
    } finally {
      setEnCours(false)
      void charger()
    }
  }

  const renommer = async (cle: CleAcces) => {
    const saisi = (await saisirTexte('Nouveau nom de la clé', cle.nom))?.trim().slice(0, NOM_MAX)
    if (!saisi || saisi === cle.nom) return
    try {
      await clesAccesApi.renommer(cle.id, saisi)
    } catch (err) {
      toast.error(extractApiError(err))
    }
    void charger()
  }

  const retirer = async (cle: CleAcces) => {
    if (!(await confirmer({
      titre: `Retirer la clé « ${cle.nom} » ?`, confirmer: 'Retirer',
      contenu: <p>Elle ne permettra plus de se connecter à Matothèque. Pensez à l'effacer aussi dans les réglages de
        l'appareil (gestionnaire de mots de passe) : il continuerait sinon à la proposer.</p>,
    }))) return
    try {
      await clesAccesApi.retirer(cle.id)
      toast.success(`Clé d'accès « ${cle.nom} » retirée.`)
    } catch (err) {
      toast.error(extractApiError(err))
    }
    void charger()
  }

  const { pathname, search, protocol } = window.location
  const lienNas = urlConnexion({ baseApi: authApi.urlBase(), adresseConnexion, protocole: protocol, pathname, search }).url

  const zoneAjout = () => {
    if (!etat) return null
    if (!possible) {
      return (
        <p className="text-sm text-gray-600 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
          Pour ajouter une clé, ouvrez Matothèque par son adresse sécurisée
          {adresseConnexion && <> <strong>{adresseConnexion}</strong></>}, avec un navigateur récent.
        </p>
      )
    }
    if (etat.cles.length >= etat.maximum) {
      return <p className="text-sm text-gray-600">Vous avez {etat.maximum} clés, le maximum : retirez-en une pour en ajouter.</p>
    }
    if (!etat.ajout_possible) {
      return (
        <div className="text-sm text-amber-900 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 space-y-2">
          <p>Par sécurité, ajouter une clé demande de s'être connecté avec le compte du NAS il y a moins de 15 minutes.</p>
          <a href={lienNas} className="inline-flex items-center gap-1.5 font-medium underline">
            <LogIn size={14} /> Se reconnecter avec le compte du NAS
          </a>
        </div>
      )
    }
    return (
      <form onSubmit={e => void ajouter(e)} className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col text-xs text-gray-600">
          Nom de la clé
          <input value={nom} onChange={e => setNom(e.target.value)} maxLength={NOM_MAX} required
            placeholder="ex. Mon téléphone"
            className="mt-0.5 w-64 px-2 py-1.5 text-sm border border-gray-300 rounded-lg" />
        </label>
        <button type="submit" disabled={enCours || !nom.trim()}
          className="inline-flex items-center gap-1 px-3 py-1.5 text-sm text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-50">
          <Plus size={14} /> Ajouter une clé d'accès
        </button>
      </form>
    )
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        Une clé d'accès permet de se connecter avec l'empreinte, le visage ou le code de l'appareil, sans mot de passe.
        Le compte du NAS reste nécessaire une fois tous les 30 jours.
      </p>
      {erreur && <p role="alert" className="text-sm text-red-700">{erreur}</p>}
      {!etat && !erreur && <LoadingSpinner label="Chargement…" />}
      {zoneAjout()}
      {etat && etat.cles.length === 0 && <p className="text-sm text-gray-500">Aucune clé d'accès pour l'instant.</p>}
      {etat && etat.cles.length > 0 && (
        <ul className="divide-y divide-gray-100 border border-gray-200 rounded-lg" aria-label="Mes clés d'accès">
          {etat.cles.map(c => (
            <li key={c.id} className="flex items-center gap-3 px-3 py-2">
              <Fingerprint size={18} className="shrink-0 text-indigo-600" />
              <div className="flex-1 min-w-0">
                <div className="text-sm font-medium text-gray-800 truncate">{c.nom}</div>
                <div className="text-xs text-gray-500">
                  Ajoutée le {date(c.creee)} · dernière connexion : {date(c.derniere_utilisation)}
                </div>
              </div>
              <button type="button" onClick={() => void renommer(c)} title="Renommer" aria-label={`Renommer ${c.nom}`}
                className="p-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-md"><Pencil size={15} /></button>
              <button type="button" onClick={() => void retirer(c)} title="Retirer" aria-label={`Retirer ${c.nom}`}
                className="p-1.5 text-gray-400 hover:text-red-700 hover:bg-red-50 rounded-md"><Trash2 size={15} /></button>
            </li>
          ))}
        </ul>
      )}
      <MonAdresseConnexion lienNas={lienNas} />
    </div>
  )
}
