/**
 * Briefing lu par Home Assistant (plan mails/agenda, D8, 27/11/2026)
 * ==================================================================
 * Un jeton PERSONNEL (il n'ouvre que VOTRE briefing, montré une seule fois), puis trois morceaux à
 * coller dans Home Assistant : la ligne du jeton (secrets.yaml), la commande qui va chercher le texte
 * (configuration.yaml) et l'automatisation — au premier mouvement du matin ou à heure fixe, seulement si
 * vous êtes à la maison (c'est HA qui le sait, comme pour les rappels vocaux).
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Copy, KeyRound, Loader2 } from 'lucide-react'
import { briefingApi, extractApiError, rappelsApi, type BriefingHA, type EntiteHA } from '../../api'
import { useToast } from '../common/Toast'
import { copierTexte } from '../../utils/clipboard'
import { confirmerTexte } from '../common/Confirmation'

function Bloc({ titre, texte }: { titre: string; texte: string }) {
  const toast = useToast()
  const copier = async () => {
    if (await copierTexte(texte)) toast.success('Copié')
    else toast.error('Copie impossible : sélectionnez le texte à la main.')
  }
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[11px] text-gray-600">{titre}</span>
      <div className="relative">
        <textarea readOnly value={texte} rows={Math.min(14, texte.split('\n').length + 1)} aria-label={titre}
          className="w-full font-mono text-[10.5px] border border-gray-200 rounded p-1.5 bg-gray-50" />
        <button type="button" onClick={copier} aria-label={`Copier : ${titre}`}
          className="absolute top-1 right-1 flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded border border-gray-200 bg-white hover:bg-gray-50">
          <Copy size={11} /> Copier
        </button>
      </div>
    </div>
  )
}

export default function BriefingHomeAssistant() {
  const toast = useToast()
  const [actif, setActif] = useState<boolean | null>(null)
  const [jeton, setJeton] = useState<string | null>(null)
  const [heure, setHeure] = useState('07:30')
  const [capteur, setCapteur] = useState<string>('')
  const [capteurs, setCapteurs] = useState<EntiteHA[]>([])
  const [conf, setConf] = useState<BriefingHA | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [occupe, setOccupe] = useState(false)

  useEffect(() => {
    briefingApi.acces().then(a => setActif(a.actif)).catch(() => setActif(false))
    rappelsApi.entites().then(e => setCapteurs(e.capteurs ?? [])).catch(() => setCapteurs([]))
  }, [])

  const nouveauJeton = async () => {
    if (actif && !(await confirmerTexte('Remplacer le jeton ? L’ancien cessera aussitôt de marcher dans Home Assistant.', 'Remplacer'))) return
    try {
      const r = await briefingApi.creerAcces()
      setJeton(r.jeton)
      setActif(true)
      setConf(c => c && { ...c, secrets: `${c.commande}: "Bearer ${r.jeton}"\n` })
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  const revoquer = async () => {
    if (!(await confirmerTexte('Révoquer le jeton ? Home Assistant ne pourra plus lire votre briefing.', 'Révoquer'))) return
    try {
      await briefingApi.revoquerAcces()
      setActif(false)
      setJeton(null)
    } catch (e) {
      toast.error(extractApiError(e))
    }
  }

  const generer = async () => {
    setOccupe(true)
    setErreur(null)
    try {
      const r = await briefingApi.homeAssistant(window.location.origin, heure, capteur || null)
      setConf(jeton ? { ...r, secrets: r.secrets.replace('COLLEZ_ICI_LE_JETON', jeton) } : r)
    } catch (e) {
      setConf(null)
      setErreur(extractApiError(e))
    } finally {
      setOccupe(false)
    }
  }

  return (
    <div className="flex flex-col gap-2 text-xs text-gray-600">
      <p className="leading-relaxed">
        Home Assistant peut vous lire ce briefing le matin, <strong>seulement si vous êtes à la maison</strong>. Il
        utilise la personne et le haut-parleur choisis dans{' '}
        <Link to="/agenda" className="text-blue-600 hover:underline">Agenda › Rappels vocaux</Link>.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <KeyRound size={13} className="text-gray-400" />
        {actif === null ? <Loader2 size={12} className="animate-spin" /> : (
          <span>{actif ? 'Jeton personnel actif.' : 'Aucun jeton : Home Assistant ne peut rien lire.'}</span>
        )}
        <button type="button" onClick={nouveauJeton}
          className="px-2 py-0.5 rounded border border-gray-200 hover:bg-gray-50">{actif ? 'Remplacer le jeton' : 'Créer le jeton'}</button>
        {actif && (
          <button type="button" onClick={revoquer} className="px-2 py-0.5 rounded text-red-600 hover:bg-red-50">Révoquer</button>
        )}
      </div>
      {jeton && (
        // Le jeton est montré TOUT DE SUITE, dans son propre cadre : avant, il n'apparaissait que dans les
        // blocs générés — invisible tant que la génération échouait (réglages des rappels vocaux incomplets).
        <div className="flex flex-col gap-1 text-amber-800 bg-amber-50 border border-amber-200 rounded p-1.5">
          <p>
            <strong>Votre jeton, à copier MAINTENANT</strong> : il ne sera plus jamais affiché (recharger la page le
            fait disparaître ; il faudra alors le remplacer). Il est aussi repris dans le bloc « secrets.yaml » de la
            configuration générée.
          </p>
          <Bloc titre="Jeton du briefing" texte={jeton} />
        </div>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-0.5">Lire au premier passage devant
          <select value={capteur} onChange={e => { setCapteur(e.target.value); setConf(null) }} aria-label="Capteur de mouvement"
            className="text-xs border border-gray-200 rounded px-1.5 py-1 bg-white max-w-[14rem]">
            <option value="">— aucun capteur : à heure fixe —</option>
            {capteurs.map(c => <option key={c.entity_id} value={c.entity_id}>{c.nom}</option>)}
          </select>
        </label>
        {!capteur && (
          <label className="flex flex-col gap-0.5">à
            <input type="time" value={heure} onChange={e => { setHeure(e.target.value || '07:30'); setConf(null) }}
              aria-label="Heure du briefing" className="text-xs border border-gray-200 rounded px-1.5 py-1" />
          </label>
        )}
        <button type="button" onClick={generer} disabled={occupe}
          className="flex items-center gap-1 px-2.5 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
          {occupe && <Loader2 size={12} className="animate-spin" />} Générer la configuration
        </button>
      </div>
      {erreur && <p className="text-red-600">{erreur}</p>}
      {conf && (
        <div className="flex flex-col gap-2">
          <Bloc titre="1. secrets.yaml (le jeton)" texte={conf.secrets} />
          <Bloc titre="2. configuration.yaml (puis redémarrer Home Assistant)" texte={conf.configuration} />
          <Bloc titre="3. Nouvelle automatisation › ⋮ › Modifier en YAML" texte={conf.automatisation} />
        </div>
      )}
    </div>
  )
}
