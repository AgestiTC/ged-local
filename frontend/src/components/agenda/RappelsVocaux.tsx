/**
 * Agenda › Rappels vocaux (plan mails/agenda, D7, 27/11/2026)
 * ===========================================================
 * Les rendez-vous annoncés par Home Assistant, SEULEMENT quand vous êtes à la maison. C'est Home
 * Assistant qui décide (présence de votre téléphone, appli compagnon) : Matothèque ne connaît ni ne
 * suit votre position. Ici : vos choix (agenda, personne, où annoncer, délai, plage silencieuse),
 * une annonce d'essai, et l'automatisation prête à coller dans Home Assistant.
 */
import { useEffect, useState } from 'react'
import { AlertTriangle, Copy, Loader2, Volume2, X } from 'lucide-react'
import { extractApiError, rappelsApi, type EntiteHA, type EntitesHA, type RappelsReglages } from '../../api'
import { useToast } from '../common/Toast'
import { copierTexte } from '../../utils/clipboard'

function Choix({ libelle, valeur, options, onChange, vide }: {
  libelle: string; valeur: string | null; options: EntiteHA[]; onChange: (v: string | null) => void; vide: string
}) {
  const connue = !valeur || options.some(o => o.entity_id === valeur)
  return (
    <label className="flex flex-col gap-0.5 text-xs text-gray-600">
      {libelle}
      <select value={valeur ?? ''} onChange={e => onChange(e.target.value || null)} aria-label={libelle}
        className="text-sm border border-gray-200 rounded px-2 py-1 bg-white">
        <option value="">{options.length ? '— choisir —' : vide}</option>
        {!connue && <option value={valeur!}>{valeur} (introuvable dans Home Assistant)</option>}
        {options.map(o => (
          <option key={o.entity_id} value={o.entity_id}>
            {o.nom}{o.nom !== o.entity_id ? ` — ${o.entity_id}` : ''}
          </option>
        ))}
      </select>
    </label>
  )
}

export default function RappelsVocaux({ fermer }: { fermer: () => void }) {
  const toast = useToast()
  const [r, setR] = useState<RappelsReglages | null>(null)
  const [haConfigure, setHaConfigure] = useState(true)
  const [ent, setEnt] = useState<EntitesHA | null>(null)
  const [erreurHA, setErreurHA] = useState<string | null>(null)
  const [occupe, setOccupe] = useState<string | null>(null)
  const [yaml, setYaml] = useState<string | null>(null)

  useEffect(() => {
    rappelsApi.reglages().then(x => {
      setR(x.reglages)
      setHaConfigure(x.ha_configure)
      if (x.ha_configure) {
        rappelsApi.entites().then(setEnt).catch(e => setErreurHA(extractApiError(e)))
      }
    }).catch(e => toast.error(extractApiError(e)))
  }, [toast])

  if (!r) return <div className="p-3 text-sm text-gray-500"><Loader2 size={14} className="animate-spin inline" /> Chargement…</div>

  const changer = (champs: Partial<RappelsReglages>) => { setR({ ...r, ...champs }); setYaml(null) }

  const enregistrer = async () => {
    setOccupe('enregistrer')
    try {
      const x = await rappelsApi.enregistrer(r)
      setR(x.reglages)
      if (x.manques.length) toast.error(`Enregistré, mais il manque : ${x.manques.join(', ')}.`)
      else {
        toast.success('Réglages enregistrés')
        setYaml(await rappelsApi.automatisation())
      }
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(null)
    }
  }

  const tester = async () => {
    setOccupe('tester')
    try {
      const x = await rappelsApi.tester(r)
      if (x.ok) toast.success('Annonce envoyée : vous devriez l’entendre.')
      else toast.error(x.erreur ?? 'Annonce impossible')
    } catch (e) {
      toast.error(extractApiError(e))
    } finally {
      setOccupe(null)
    }
  }

  const copier = async () => {
    if (yaml && await copierTexte(yaml)) toast.success('Automatisation copiée')
    else toast.error('Copie impossible : sélectionnez le texte à la main.')
  }

  return (
    <section className="flex flex-col gap-3 border border-gray-200 rounded-lg p-3 bg-white max-h-[55vh] overflow-y-auto shrink-0">
      <div className="flex items-start gap-2">
        <Volume2 size={18} className="text-blue-600 mt-0.5" />
        <div className="flex-1">
          <h2 className="text-sm font-semibold text-gray-800">Rappels vocaux, seulement quand vous êtes à la maison</h2>
          <p className="text-xs text-gray-500 leading-relaxed">
            Home Assistant annonce vos rendez-vous avant qu'ils commencent, si votre téléphone est à la maison. C'est lui qui
            le sait (appli compagnon) : Matothèque ne connaît pas votre position.
          </p>
        </div>
        <button type="button" onClick={fermer} aria-label="Fermer les rappels vocaux" className="p-1 text-gray-400 hover:text-gray-700">
          <X size={14} />
        </button>
      </div>

      {!haConfigure ? (
        <p className="text-xs text-amber-700 flex items-center gap-1"><AlertTriangle size={12} />
          Home Assistant n'est pas relié à Matothèque : un administrateur renseigne son adresse et un jeton dans
          Paramètres › Maison — diffusion.</p>
      ) : (
        <>
          {erreurHA && <p className="text-xs text-red-600 flex items-center gap-1"><AlertTriangle size={12} /> {erreurHA}</p>}
          {!ent && !erreurHA && <p className="text-xs text-gray-500"><Loader2 size={12} className="animate-spin inline" /> Lecture de Home Assistant…</p>}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Choix libelle="Agenda à surveiller (dans Home Assistant)" valeur={r.calendrier} options={ent?.calendriers ?? []}
              onChange={v => changer({ calendrier: v })}
              vide="Aucun agenda : branchez le Synology par l'intégration CalDAV de Home Assistant" />
            <Choix libelle="Vous, dans Home Assistant (présence)" valeur={r.personne} options={ent?.personnes ?? []}
              onChange={v => changer({ personne: v })} vide="Aucune personne dans Home Assistant" />
          </div>
          <fieldset className="flex flex-col gap-2">
            <legend className="text-xs text-gray-600 mb-1">Annoncer par</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-1.5">
                <input type="radio" name="mode-rappel" checked={r.mode === 'satellite'}
                  onChange={() => changer({ mode: 'satellite', cible: null })} /> l'assistant vocal
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" name="mode-rappel" checked={r.mode === 'tts'}
                  onChange={() => changer({ mode: 'tts', cible: null })} /> une enceinte (voix de synthèse)
              </label>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {r.mode === 'satellite' ? (
                <Choix libelle="Assistant vocal" valeur={r.cible} options={ent?.satellites ?? []}
                  onChange={v => changer({ cible: v })} vide="Aucun assistant vocal dans Home Assistant" />
              ) : (
                <>
                  <Choix libelle="Enceinte" valeur={r.cible} options={ent?.lecteurs ?? []}
                    onChange={v => changer({ cible: v })} vide="Aucune enceinte" />
                  <Choix libelle="Voix" valeur={r.tts} options={ent?.voix ?? []}
                    onChange={v => changer({ tts: v })} vide="Aucun moteur de voix (tts)" />
                </>
              )}
            </div>
          </fieldset>
          <div className="flex flex-wrap items-end gap-3 text-xs text-gray-600">
            <label className="flex flex-col gap-0.5">Prévenir
              <span className="flex items-center gap-1">
                <input type="number" min={0} max={240} value={r.delai_minutes} aria-label="Minutes avant le rendez-vous"
                  onChange={e => changer({ delai_minutes: Math.max(0, Math.min(240, Number(e.target.value) || 0)) })}
                  className="w-16 text-sm border border-gray-200 rounded px-2 py-1" /> min avant
              </span>
            </label>
            <label className="flex flex-col gap-0.5">Silence de
              <input type="time" value={r.silence_debut} aria-label="Début du silence"
                onChange={e => changer({ silence_debut: e.target.value || '22:00' })}
                className="text-sm border border-gray-200 rounded px-2 py-1" />
            </label>
            <label className="flex flex-col gap-0.5">à
              <input type="time" value={r.silence_fin} aria-label="Fin du silence"
                onChange={e => changer({ silence_fin: e.target.value || '07:30' })}
                className="text-sm border border-gray-200 rounded px-2 py-1" />
            </label>
            <span className="text-[11px] text-gray-400 pb-1.5">(mêmes heures = jamais de silence)</span>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={tester} disabled={occupe !== null}
              className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md border border-gray-200 hover:bg-gray-50 disabled:opacity-50">
              {occupe === 'tester' ? <Loader2 size={12} className="animate-spin" /> : <Volume2 size={12} />} Tester (annonce d'essai)
            </button>
            <button type="button" onClick={enregistrer} disabled={occupe !== null}
              className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
              {occupe === 'enregistrer' && <Loader2 size={12} className="animate-spin" />} Enregistrer et générer l'automatisation
            </button>
          </div>
          {yaml && (
            <div className="flex flex-col gap-1.5">
              <ol className="list-decimal pl-5 text-xs text-gray-600 leading-relaxed">
                <li>Dans Home Assistant : <strong>Paramètres › Automatisations et scènes › Créer une automatisation</strong>.</li>
                <li>Menu ⋮ en haut à droite › <strong>Modifier en YAML</strong>, remplacez tout par le texte ci-dessous, puis Enregistrer.</li>
                <li>Pour l'essayer : un rendez-vous dans {r.delai_minutes + 2} minutes, téléphone à la maison… puis téléphone absent : rien.</li>
              </ol>
              <div className="relative">
                <textarea readOnly value={yaml} rows={Math.min(24, yaml.split('\n').length + 1)} aria-label="Automatisation Home Assistant"
                  className="w-full font-mono text-[11px] border border-gray-200 rounded p-2 bg-gray-50" />
                <button type="button" onClick={copier}
                  className="absolute top-1.5 right-1.5 flex items-center gap-1 text-xs px-2 py-1 rounded border border-gray-200 bg-white hover:bg-gray-50">
                  <Copy size={12} /> Copier
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  )
}
