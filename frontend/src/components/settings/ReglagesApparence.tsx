/**
 * Réglages Apparence — Système › Apparence et /apparence (plan thèmes des saisons, étape 6, décisions T1 à T6)
 * ===========================================================================================================
 * Chacun règle SON apparence (gardée en base, suit d'un appareil à l'autre) : barre en haut ou menu latéral,
 * « Laisser Matothèque suivre le calendrier » ou un thème fixe, périodes des fêtes, frise, neige/confettis.
 * L'administrateur peut faire de ses réglages le défaut de la maison. Le catalogue montre chaque thème avec
 * SES couleurs (valeurs de palettes.js, pas les variables du thème en cours) et sa frise.
 */
import { useState } from 'react'
import { Check, RotateCcw, Sparkles } from 'lucide-react'
import { THEMES } from '../../themes/palettes.js'
import { DECORS, Frise } from '../../themes/Frise'
import { PLAGES_PAR_DEFAUT, libelleBorne, plagesEffectives, type Borne, type Plage } from '../../themes/calendrier'
import { jourIso, themeAffiche, useApparenceStore, type PreferencesApparence } from '../../stores/apparenceStore'

const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']

function EditeurBorne({ borne, onChange, libelle }: { borne: Borne; onChange: (b: Borne) => void; libelle: string }) {
  if (borne.type === 'paques') {
    return (
      <label className="flex items-center gap-1.5 text-xs text-gray-600">
        {libelle} Pâques
        <input type="number" min={-120} max={120} value={borne.decalage} aria-label={`${libelle} : jours après Pâques`}
          onChange={e => onChange({ type: 'paques', decalage: Math.max(-120, Math.min(120, Math.round(Number(e.target.value) || 0))) })}
          className="w-16 px-1.5 py-1 border border-gray-300 rounded text-xs" /> j
      </label>
    )
  }
  return (
    <span className="flex items-center gap-1.5 text-xs text-gray-600">
      {libelle}
      <select aria-label={`${libelle} : jour`} value={borne.jour}
        onChange={e => onChange({ ...borne, jour: Number(e.target.value) })}
        className="px-1 py-1 border border-gray-300 rounded text-xs">
        {Array.from({ length: 31 }, (_, i) => i + 1).map(j => <option key={j} value={j}>{j}</option>)}
      </select>
      <select aria-label={`${libelle} : mois`} value={borne.mois}
        onChange={e => onChange({ ...borne, mois: Number(e.target.value) })}
        className="px-1 py-1 border border-gray-300 rounded text-xs">
        {MOIS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
      </select>
    </span>
  )
}

export default function ReglagesApparence() {
  const s = useApparenceStore()
  const [edition, setEdition] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const prefs: PreferencesApparence = {
    disposition: s.disposition, mode: s.mode, themeFixe: s.themeFixe, plages: s.plages, frise: s.frise, animations: s.animations, scenes: s.scenes,
  }
  const plages = plagesEffectives(s.plages)
  const duJour = themeAffiche(prefs, s.choixIa)
  const nomDuJour = THEMES.find(t => t.id === duJour)?.nom ?? duJour
  // « Choisi par l'IA » seulement si elle a vraiment tranché, pour aujourd'hui, et que c'est ce thème qui s'affiche.
  const iaAujourdhui = s.mode === 'calendrier' && s.choixIa?.par === 'ia' && s.choixIa.jour === jourIso(new Date())
    && s.choixIa.theme === duJour

  const changerPlage = (id: string, p: Plage) => void s.changer({ plages: { ...s.plages, [id]: p } })
  const retablirPlage = (id: string) => {
    const { [id]: _retiree, ...reste } = s.plages
    void s.changer({ plages: reste })
  }

  const carte = 'bg-white border border-gray-200 rounded-lg p-4 space-y-3'
  const radio = 'flex items-start gap-2 text-sm text-gray-700 cursor-pointer'

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        Aujourd'hui : <strong className="text-gray-800">{nomDuJour}</strong>
        {s.mode === 'fixe' ? ' (thème choisi)' : iaAujourdhui
          ? <> — choisi cette nuit par l'IA locale{s.choixIa?.raison ? ` : « ${s.choixIa.raison} »` : ''}</>
          : ' (d\'après le calendrier)'}.
        {s.suitDefaut && <span className="ml-1 text-gray-500">Vous suivez l'apparence par défaut de la maison.</span>}
      </p>

      <section className={carte} aria-labelledby="app-menu">
        <h3 id="app-menu" className="text-sm font-semibold text-gray-800">Menu</h3>
        <label className={radio}>
          <input type="radio" name="disposition" checked={s.disposition === 'haut'} onChange={() => void s.changer({ disposition: 'haut' })} className="mt-0.5" />
          <span>Barre en haut <span className="text-gray-500">— un menu déroulant par groupe, comme Dolibarr</span></span>
        </label>
        <label className={radio}>
          <input type="radio" name="disposition" checked={s.disposition === 'lateral'} onChange={() => void s.changer({ disposition: 'lateral' })} className="mt-0.5" />
          <span>Menu latéral <span className="text-gray-500">— la colonne à gauche</span></span>
        </label>
        <p className="text-xs text-gray-500">Sur téléphone, le menu reste dans le tiroir (bouton ☰).</p>
      </section>

      <section className={carte} aria-labelledby="app-theme">
        <h3 id="app-theme" className="text-sm font-semibold text-gray-800">Thème des saisons et des fêtes</h3>
        <label className={radio}>
          <input type="radio" name="mode" checked={s.mode === 'calendrier'} onChange={() => void s.changer({ mode: 'calendrier' })} className="mt-0.5" />
          <span className="flex items-center gap-1.5">Laisser Matothèque suivre le calendrier <Sparkles size={14} className="text-blue-600" aria-hidden="true" /></span>
        </label>
        <p className="ml-6 text-xs text-gray-500">
          Les dates des fêtes sont calculées (Pâques, Mardi gras…). Chaque nuit, l'IA locale choisit le thème du
          lendemain dans la liste ; si elle ne répond pas, le calendrier décide seul.
        </p>
        <label className={radio}>
          <input type="radio" name="mode" checked={s.mode === 'fixe'} onChange={() => void s.changer({ mode: 'fixe' })} className="mt-0.5" />
          <span>Toujours le même thème : cliquez-le dans la liste ci-dessous</span>
        </label>

        <ul className="grid gap-2 sm:grid-cols-2">
          {THEMES.map(t => {
            const choisi = s.mode === 'fixe' ? s.themeFixe === t.id : duJour === t.id
            const plage = plages[t.id]
            const modifiee = t.id in (s.plages ?? {})
            return (
              <li key={t.id} className={`rounded-lg border ${choisi ? 'border-blue-500 ring-1 ring-blue-500' : 'border-gray-200'} overflow-hidden`}>
                <button type="button" onClick={() => void s.changer({ mode: 'fixe', themeFixe: t.id })}
                  aria-pressed={s.mode === 'fixe' && s.themeFixe === t.id}
                  className="w-full flex items-center gap-3 p-2.5 text-left hover:bg-gray-50">
                  <span className="flex shrink-0 rounded overflow-hidden" aria-hidden="true">
                    {(['100', '400', '600', '800'] as const).map(n => (
                      <span key={n} className="w-4 h-8" style={{ background: t.accent[n] }} />
                    ))}
                  </span>
                  <span className="flex-1 min-w-0">
                    <span className="flex items-center gap-1.5 text-sm font-medium text-gray-800">
                      {t.nom} {choisi && <Check size={14} className="text-blue-600" aria-label="en cours" />}
                    </span>
                    <span className="block text-xs text-gray-500 truncate">
                      {t.couleurs}{DECORS[t.id] ? ` · ${DECORS[t.id].libelle}` : ''}
                    </span>
                    <span className="block text-xs text-gray-500">
                      {plage ? `${libelleBorne(plage.debut)} → ${libelleBorne(plage.fin)}${modifiee ? ' (modifiée)' : ''}` : 'hors des fêtes'}
                    </span>
                  </span>
                </button>
                {/* Aperçu : la frise pend (conteneur de 0 px) ; on lui réserve ici une bande pour la voir en entier. */}
                {DECORS[t.id] && (
                  <div className="hidden sm:block relative h-8 pt-2 bg-gray-100 border-t border-gray-200 overflow-hidden">
                    <Frise theme={t.id} />
                  </div>
                )}
                {plage && (
                  <div className="px-2.5 py-1.5 border-t border-gray-100 bg-gray-50 text-xs">
                    {edition === t.id ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <EditeurBorne libelle="Du" borne={plage.debut} onChange={b => changerPlage(t.id, { ...plage, debut: b })} />
                        <EditeurBorne libelle="au" borne={plage.fin} onChange={b => changerPlage(t.id, { ...plage, fin: b })} />
                        <button type="button" onClick={() => setEdition(null)} className="px-2 py-1 rounded text-blue-700 hover:bg-blue-50">Fermer</button>
                      </div>
                    ) : (
                      <span className="flex items-center gap-3">
                        <button type="button" onClick={() => setEdition(t.id)} className="text-blue-700 hover:underline">Modifier la période</button>
                        {modifiee && (
                          <button type="button" onClick={() => retablirPlage(t.id)} className="flex items-center gap-1 text-gray-600 hover:underline">
                            <RotateCcw size={12} aria-hidden="true" /> Rétablir ({libelleBorne(PLAGES_PAR_DEFAUT[t.id].debut)} → {libelleBorne(PLAGES_PAR_DEFAUT[t.id].fin)})
                          </button>
                        )}
                      </span>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      </section>

      <section className={carte} aria-labelledby="app-decor">
        <h3 id="app-decor" className="text-sm font-semibold text-gray-800">Décor</h3>
        <label className={radio}>
          <input type="checkbox" checked={s.frise} onChange={e => void s.changer({ frise: e.target.checked })} className="mt-0.5" />
          <span>Frise sous la barre <span className="text-gray-500">(guirlande, citrouilles, œufs…)</span></span>
        </label>
        <label className={radio}>
          <input type="checkbox" checked={s.animations} onChange={e => void s.changer({ animations: e.target.checked })} className="mt-0.5" />
          <span>Neige à Noël, confettis au Jour de l'an et à Mardi gras, dans la barre du haut
            <span className="block text-xs text-gray-500">Jamais si votre appareil demande de réduire les animations.</span>
          </span>
        </label>
        <label className={radio}>
          <input type="checkbox" checked={s.scenes} onChange={e => void s.changer({ scenes: e.target.checked })} className="mt-0.5" />
          <span>Scènes animées dans la barre
            <span className="block text-xs text-gray-500">De temps en temps, le Père Noël, une chauve-souris… traversent la barre. Jamais si votre appareil demande de réduire les animations ; absent sur téléphone.</span>
          </span>
        </label>
      </section>

      <div className="flex flex-wrap items-center gap-2">
        {!s.suitDefaut && (
          <button type="button" onClick={() => { void s.revenirAuDefaut(); setMessage('Vous suivez de nouveau l\'apparence par défaut de la maison.') }}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50">
            <RotateCcw size={14} aria-hidden="true" /> Revenir à l'apparence par défaut
          </button>
        )}
        {s.peutAdmin && (
          <button type="button"
            onClick={() => s.fixerDefautMaison(prefs)
              .then(() => setMessage('Ces réglages sont désormais l\'apparence par défaut de la maison.'))
              .catch(() => setMessage('Le défaut de la maison n\'a pas pu être enregistré.'))}
            className="px-3 py-1.5 text-sm rounded-md bg-blue-600 text-white hover:bg-blue-700">
            Faire de ces réglages le défaut de la maison
          </button>
        )}
        {message && <p role="status" className="text-sm text-gray-600">{message}</p>}
      </div>
    </div>
  )
}
