/**
 * CongesNaissance — simuler les congés, puis les valider dans l'agenda
 * =====================================================================
 * Ouvert depuis le planning, à côté de « Ajouter un événement ». Deux gestes, dans cet ordre,
 * et l'écran ne les confond jamais :
 *
 * - **Simuler** : on change un paramètre, les dates se recalculent. **Rien n'est écrit dans le
 *   planning.** On peut essayer un mois puis deux, fractionner puis non, sans remplir l'agenda
 *   d'hypothèses abandonnées.
 * - **Valider** : on pose un congé dans le planning — **par parent et par type**. Les décisions
 *   ne se prennent pas en même temps : le congé de maternité se déclare au 6ᵉ mois, le congé
 *   supplémentaire du co-parent se décide souvent après la naissance.
 *
 * Chaque groupe affiche son état, parce qu'un calendrier qui diverge en silence est celui
 * qu'on croit : *simulé*, *validé*, *modifié depuis* ou *devenu sans objet*.
 *
 * ## Les dates ne sont pas une promesse
 *
 * Tant que la naissance n'a pas eu lieu, tout est calculé depuis le terme et annoncé comme
 * prévisionnel. Les règles affichent leur **date de vérification** et leurs **sources** : une
 * durée de congé change (celle du congé de paternité a plus que doublé en 2021), et une date
 * fausse ici coûte un droit, pas une correction.
 */
import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle, CalendarCheck, CalendarClock, Check, ExternalLink, Globe, Info, Loader2,
  RotateCcw, X,
} from 'lucide-react'
import { clsx } from 'clsx'
import {
  congesApi, dossiersApi, type Conges, type ControleReglesConges, type EcheanceConge, type GroupeConge,
  type PlanParentConges,
} from '../../api'
import { useToast } from '../common/Toast'
import FriseConges from './FriseConges'
import Modale from '../common/Modale'
import { confirmerTexte } from '../common/Confirmation'

const ETATS: Record<GroupeConge['etat'], { label: string; classe: string; aide: string }> = {
  simule: { label: 'simulé', classe: 'bg-gray-100 text-gray-600 border-gray-200',
    aide: "Pas encore dans l'agenda." },
  valide: { label: 'validé', classe: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    aide: "Posé dans le planning et à jour." },
  modifie: { label: 'à revalider', classe: 'bg-amber-50 text-amber-800 border-amber-200',
    aide: "Posé dans le planning, mais les dates ont changé depuis." },
  obsolete: { label: 'à retirer', classe: 'bg-rose-50 text-rose-700 border-rose-200',
    aide: "Encore dans le planning alors qu'il ne fait plus partie du plan." },
}

const jolie = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR')

/** Le prénom renseigné pour un parent, sinon son rôle — la règle des titres du serveur. */
export function prenomOuRole(valeurs: Record<string, unknown>, role: string): string {
  const prenom = typeof valeurs.prenom === 'string' ? valeurs.prenom.trim() : ''
  return prenom || role
}

export default function CongesNaissance({ slug, onFerme, onChange }:
  { slug: string; onFerme: () => void; onChange: () => void }) {
  const toast = useToast()
  const [data, setData] = useState<Conges | null>(null)
  const [occupe, setOccupe] = useState<string | null>(null)

  const charger = useCallback(async () => {
    try { setData(await congesApi.lire(slug)) } catch { toast.error('Congés indisponibles') }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug])
  useEffect(() => { charger() }, [charger])

  /** SIMULER : n'écrit que les paramètres. Le serveur fusionne — on n'envoie que ce qui change. */
  const simuler = async (patch: Parameters<typeof congesApi.simuler>[1]) => {
    setOccupe('simulation')
    try { setData(await congesApi.simuler(slug, patch)) }
    catch { toast.error('Paramètre non enregistré') } finally { setOccupe(null) }
  }

  /** « Employeur prévenu » = cocher le jalon du préavis : la même case que dans le planning. */
  const marquerPrevenu = async (e: EcheanceConge, prevenu: boolean) => {
    if (!e.jalon_id) return
    setOccupe(`prevenu:${e.cle}`)
    try {
      await dossiersApi.updateJalon(e.jalon_id, { fait: prevenu })
      await charger()
      onChange()
    } catch { toast.error('Non enregistré') } finally { setOccupe(null) }
  }

  const valider = async (portee?: { parents?: string[]; types?: string[] }) => {
    setOccupe(JSON.stringify(portee ?? {}))
    try {
      const r = await congesApi.valider(slug, portee)
      setData(r)
      onChange()
      toast.success(r.crees || r.retires
        ? `Agenda mis à jour : ${r.crees} ajouté(s), ${r.retires} retiré(s)`
        : 'Agenda déjà à jour')
    } catch { toast.error('Validation impossible') } finally { setOccupe(null) }
  }

  const retirer = async (parent: string, type: string) => {
    setOccupe(`retirer-${parent}-${type}`)
    try { setData(await congesApi.retirer(slug, { parent, type })); onChange() }
    catch { toast.error('Retrait impossible') } finally { setOccupe(null) }
  }

  const p = data?.parametres ?? {}
  const mere = (p.mere ?? {}) as Record<string, never>
  const coparent = (p.coparent ?? {}) as Record<string, never>
  const groupe = (parent: string, type: string) =>
    data?.agenda.groupes.find(g => g.parent === parent && g.type === type)

  return (
    <Modale titre="Congés de naissance" onFermer={onFerme} largeur="5xl" corpsNu
      icone={<CalendarCheck size={17} className="text-blue-600" />}
      extraEnTete={data?.agenda && (
        <span className={clsx('text-[11px] px-2 py-0.5 rounded-full border',
          data.agenda.a_jour ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                             : 'bg-gray-100 text-gray-500 border-gray-200')}>
          {data.agenda.a_jour ? 'agenda à jour' : 'agenda non synchronisé'}
        </span>
      )}>
        {!data ? (
          <p className="flex items-center gap-2 text-sm text-gray-400 p-6 justify-center">
            <Loader2 size={15} className="animate-spin" /> Chargement…
          </p>
        ) : !data.plan ? (
          <p className="flex items-start gap-2 text-sm text-amber-800 bg-amber-50 m-3 p-3 rounded-lg border border-amber-200">
            <AlertTriangle size={15} className="shrink-0 mt-0.5" /> {data.message}
          </p>
        ) : <>

          {/* Le cadre commun aux deux parents : la situation et la date réelle. */}
          <div className="p-3 flex flex-wrap items-end gap-3 border-b border-gray-100">
            <label className="flex flex-col gap-0.5">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Situation</span>
              <select value={String(p.situation ?? 'rang_1_2')}
                onChange={e => simuler({ situation: e.target.value })}
                className="text-sm border border-gray-300 rounded-md px-2 py-1.5 bg-white">
                {data.situations.map(s => <option key={s.cle} value={s.cle}>{s.libelle}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-0.5">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">
                Date réelle de naissance
              </span>
              <input type="date" defaultValue={p.naissance_reelle ?? ''}
                onBlur={e => simuler({ naissance_reelle: e.target.value || null })}
                className="text-sm border border-gray-300 rounded-md px-2 py-1.5" />
            </label>
            <QuiEstQui role="Mère" valeurs={mere} personnes={data.personnes} onChange={v => simuler({ mere: v })} />
            <QuiEstQui role="Co-parent" valeurs={coparent} personnes={data.personnes}
              onChange={v => simuler({ coparent: v })} />
            <p className="text-[11px] text-gray-400 flex-1 min-w-[16rem] leading-relaxed">
              Terme : <strong>{data.terme ? jolie(data.terme) : '—'}</strong>.{' '}
              {data.plan.previsionnel
                ? "Tant que la naissance n'a pas eu lieu, toutes les dates sont prévisionnelles : "
                  + 'saisissez la date réelle dès qu’elle est connue, tout sera recalculé.'
                : 'Les dates sont calculées depuis la naissance réelle.'}{' '}
              Le prénom remplace « Mère » et « Co-parent » dans le planning et dans l'agenda Synology, où chaque
              congé validé est posé sur toute sa durée.
            </p>
          </div>

          {/* Qui est à la maison quand : les deux parents sur le même axe. */}
          <FriseConges mere={data.plan.mere} coparent={data.plan.coparent}
            naissance={data.plan.naissance} terme={data.terme} />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 p-3">
            {/* ── La mère ───────────────────────────────────────────────────────── */}
            <Colonne titre={prenomOuRole(mere, 'Mère')} plan={data.plan.mere}
              groupes={['pathologique', 'maternite', 'csn']} groupeDe={g => groupe('mere', g)}
              occupe={occupe} onValider={t => valider({ parents: ['mere'], types: [t] })}
              onRetirer={t => retirer('mere', t)} onPrevenu={marquerPrevenu}>
              <Champ label="Report du prénatal sur le postnatal">
                <select value={String(mere.report_prenatal_semaines ?? 0)}
                  onChange={e => simuler({ mere: { report_prenatal_semaines: Number(e.target.value) } })}
                  className="text-sm border border-gray-300 rounded-md px-2 py-1 bg-white">
                  {[0, 1, 2, 3].map(n => (
                    <option key={n} value={n}>{n === 0 ? 'aucun' : `${n} semaine${n > 1 ? 's' : ''}`}</option>
                  ))}
                </select>
              </Champ>
              {/* Sur prescription médicale seulement : « aucun » par défaut, jamais supposé. */}
              <Champ label="Congé pathologique prénatal (prescrit)">
                <select value={String(mere.patho_prenatal_jours ?? 0)}
                  onChange={e => simuler({ mere: { patho_prenatal_jours: Number(e.target.value) } })}
                  className="text-sm border border-gray-300 rounded-md px-2 py-1 bg-white">
                  {[0, 7, 14].map(n => (
                    <option key={n} value={n}>{n === 0 ? 'aucun' : `${n / 7} semaine${n > 7 ? 's' : ''}`}</option>
                  ))}
                </select>
              </Champ>
              <Champ label="Congé pathologique postnatal (prescrit)">
                <select value={String(mere.patho_postnatal_jours ?? 0)}
                  onChange={e => simuler({ mere: { patho_postnatal_jours: Number(e.target.value) } })}
                  className="text-sm border border-gray-300 rounded-md px-2 py-1 bg-white">
                  {[0, 7, 14, 21, 28].map(n => (
                    <option key={n} value={n}>{n === 0 ? 'aucun' : `${n / 7} semaine${n > 7 ? 's' : ''}`}</option>
                  ))}
                </select>
              </Champ>
              <ChampsCsn prefixe="mere" valeurs={mere} onChange={v => simuler({ mere: v })} />
            </Colonne>

            {/* ── Le co-parent ──────────────────────────────────────────────────── */}
            <Colonne titre={prenomOuRole(coparent, 'Co-parent')} plan={data.plan.coparent}
              groupes={['naissance', 'paternite', 'csn']} groupeDe={g => groupe('coparent', g)}
              occupe={occupe} onValider={t => valider({ parents: ['coparent'], types: [t] })}
              onRetirer={t => retirer('coparent', t)} onPrevenu={marquerPrevenu}>
              <Champ label="Solde du congé de paternité (facultatif)">
                <label className="flex items-center gap-1.5 text-xs text-gray-600">
                  <input type="checkbox" checked={coparent.solde_pris !== false}
                    onChange={e => simuler({ coparent: { solde_pris: e.target.checked } })} />
                  je le prends
                </label>
              </Champ>
              {coparent.solde_pris !== false && <>
                <Champ label="Début du solde">
                  <input type="date" defaultValue={String(coparent.solde_debut ?? '')}
                    onBlur={e => simuler({ coparent: { solde_debut: e.target.value || null } })}
                    className="text-sm border border-gray-300 rounded-md px-2 py-1" />
                </Champ>
                <Champ label="Fractionner le solde (2 périodes de 5 jours minimum)">
                  <label className="flex items-center gap-1.5 text-xs text-gray-600">
                    <input type="checkbox" checked={Boolean(coparent.solde_fractionne)}
                      onChange={e => simuler({ coparent: { solde_fractionne: e.target.checked } })} />
                    oui
                  </label>
                </Champ>
                {Boolean(coparent.solde_fractionne) && <>
                  <Champ label="Jours de la 1ʳᵉ période">
                    <input type="number" min={5} defaultValue={String(coparent.solde_jours_1 ?? '')}
                      onBlur={e => simuler({ coparent: { solde_jours_1: Number(e.target.value) || null } })}
                      className="w-20 text-sm border border-gray-300 rounded-md px-2 py-1" />
                  </Champ>
                  <Champ label="Début de la 2ᵉ période">
                    <input type="date" defaultValue={String(coparent.solde_debut_2 ?? '')}
                      onBlur={e => simuler({ coparent: { solde_debut_2: e.target.value || null } })}
                      className="text-sm border border-gray-300 rounded-md px-2 py-1" />
                  </Champ>
                </>}
              </>}
              <ChampsCsn prefixe="coparent" valeurs={coparent}
                onChange={v => simuler({ coparent: v })} />
            </Colonne>
          </div>

          {/* Pied : tout valider, puis d'où viennent ces règles. */}
          <footer className="border-t border-gray-200 p-3 flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" disabled={occupe !== null} onClick={() => valider()}
                className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
                {occupe === '{}' ? <Loader2 size={14} className="animate-spin" /> : <CalendarCheck size={14} />}
                Tout valider dans l'agenda
              </button>
              <button type="button" disabled={occupe !== null}
                onClick={async () => {
                  if (!await confirmerTexte("Retirer du planning tous les congés posés ?\n\nCeux que vous avez "
                    + 'cochés faits sont conservés.')) return
                  setOccupe('retirer-tout')
                  try { setData(await congesApi.retirer(slug)); onChange() } finally { setOccupe(null) }
                }}
                className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-50">
                <RotateCcw size={13} /> Tout retirer
              </button>
              <span className="text-[11px] text-gray-400 ml-auto">
                Règles vérifiées le {jolie(data.regles.verifie_le)}
              </span>
            </div>
            <ControleEnLigne controle={data.regles.controle_en_ligne}
              onVerifie={c => setData(d => d && { ...d, regles: { ...d.regles, controle_en_ligne: c } })} />
            <p className="text-[11px] text-gray-500 leading-relaxed">{data.regles.avertissement}</p>
            <div className="flex flex-wrap gap-x-3 gap-y-1">
              {data.regles.sources.map(s => (
                <a key={s.url} href={s.url} target="_blank" rel="noopener noreferrer"
                  className="flex items-center gap-1 text-[11px] text-blue-600 hover:underline">
                  {s.libelle} <ExternalLink size={10} />
                </a>
              ))}
            </div>
          </footer>
        </>}
    </Modale>
  )
}


/** Au-delà, un contrôle conforme ne rassure plus : la loi a eu le temps de changer. */
const CONTROLE_PERIME_JOURS = 90

/**
 * Les règles du code face aux pages officielles. Le contrôle est automatique — 23 phrases
 * témoins cherchées sans intervention — mais il ne part que sur un clic confirmé : rien ne
 * sort sur Internet tout seul. Il CONSTATE ; il ne corrige jamais une durée.
 */
function ControleEnLigne({ controle, onVerifie }: {
  controle: ControleReglesConges | null
  onVerifie: (c: ControleReglesConges) => void
}) {
  const toast = useToast()
  const [enCours, setEnCours] = useState(false)

  const verifier = async () => {
    if (!await confirmerTexte('Vérifier les règles sur les sites officiels ?\n\n'
      + 'Matothèque va lire 5 pages publiques de service-public.gouv.fr et ameli.fr '
      + '(simple téléchargement).\n\nRien n\'est envoyé : ni vos dates, ni vos réglages, '
      + 'ni aucun document.')) return
    setEnCours(true)
    try { onVerifie(await congesApi.verifierRegles()) }
    catch { toast.error('Vérification en ligne impossible') } finally { setEnCours(false) }
  }

  const age = controle ? (Date.now() - Date.parse(controle.le)) / 86_400_000 : Infinity
  const quand = controle ? new Date(controle.le).toLocaleDateString('fr-FR') : null
  const [ton, texte] = !controle
    ? ['bg-gray-50 text-gray-600 border-gray-200', 'Jamais contrôlées en ligne.']
    : !controle.conforme
      ? ['bg-rose-50 text-rose-800 border-rose-200', `Contrôle du ${quand} : à relire.`]
      : age > CONTROLE_PERIME_JOURS
        ? ['bg-amber-50 text-amber-800 border-amber-200',
           `Conformes au contrôle du ${quand} — plus de ${CONTROLE_PERIME_JOURS} jours : à refaire.`]
        : ['bg-emerald-50 text-emerald-700 border-emerald-200',
           `Conformes aux pages officielles (${controle.controles.length} points contrôlés le ${quand}).`]

  return (
    <div className={clsx('rounded-md border p-2 text-[11px] leading-relaxed', ton)}>
      <div className="flex flex-wrap items-center gap-2">
        <Globe size={12} className="shrink-0" />
        <span className="flex-1 min-w-[12rem]">{texte}</span>
        <button type="button" disabled={enCours} onClick={verifier}
          title="Accès Internet, sur confirmation : lit les pages officielles, n'envoie rien"
          className="flex items-center gap-1 px-2 py-1 rounded-md border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50">
          {enCours ? <Loader2 size={11} className="animate-spin" /> : <Globe size={11} />}
          Vérifier en ligne
        </button>
      </div>
      {controle && !controle.conforme && (
        <ul className="mt-1.5 flex flex-col gap-0.5 pl-5 list-disc">
          {controle.controles.filter(c => c.ok === false).map(c => (
            <li key={c.cle}>
              Introuvable sur la page : <strong>{c.libelle}</strong>{' '}
              <a href={c.url} target="_blank" rel="noopener noreferrer" className="underline">relire</a>
            </li>
          ))}
          {controle.pages.filter(p => !p.joignable).map(p => (
            <li key={p.url}>Page injoignable, non vérifiée : {p.libelle}</li>
          ))}
          {controle.pages.filter(p => p.revue_depuis).map(p => (
            <li key={p.url}>
              Page revue par l'administration le {p.verifie_le_page && jolie(p.verifie_le_page)},
              après nos règles ({jolie(controle.regles_verifiees_le)}) :{' '}
              <a href={p.url} target="_blank" rel="noopener noreferrer" className="underline">relire</a>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}


function Champ({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex items-center justify-between gap-2 py-1 border-b border-gray-50">
      <span className="text-[11px] text-gray-500">{label}</span>
      {children}
    </label>
  )
}


/** Les mêmes quatre réglages pour les deux parents : le congé est identique pour chacun. */
function ChampsCsn({ prefixe, valeurs, onChange }:
  { prefixe: string; valeurs: Record<string, never>; onChange: (v: Record<string, unknown>) => void }) {
  const mois = Number(valeurs.csn_mois ?? 0)
  return <>
    <Champ label="Congé supplémentaire de naissance">
      <select value={String(mois)} onChange={e => onChange({ csn_mois: Number(e.target.value) })}
        className="text-sm border border-gray-300 rounded-md px-2 py-1 bg-white">
        <option value={0}>ne pas le prendre</option>
        <option value={1}>1 mois</option>
        <option value={2}>2 mois</option>
      </select>
    </Champ>
    {mois > 0 && <>
      <Champ label="Début (par défaut : à la suite)">
        <input type="date" defaultValue={String(valeurs.csn_debut ?? '')}
          key={`${prefixe}-csn-debut`}
          onBlur={e => onChange({ csn_debut: e.target.value || null })}
          className="text-sm border border-gray-300 rounded-md px-2 py-1" />
      </Champ>
      {mois === 2 && (
        <Champ label="Fractionner en 2 × 1 mois">
          <label className="flex items-center gap-1.5 text-xs text-gray-600">
            <input type="checkbox" checked={Boolean(valeurs.csn_fractionne)}
              onChange={e => onChange({ csn_fractionne: e.target.checked })} />
            oui
          </label>
        </Champ>
      )}
      {mois === 2 && Boolean(valeurs.csn_fractionne) && (
        <Champ label="Début de la 2ᵉ période">
          <input type="date" defaultValue={String(valeurs.csn_debut_2 ?? '')}
            onBlur={e => onChange({ csn_debut_2: e.target.value || null })}
            className="text-sm border border-gray-300 rounded-md px-2 py-1" />
        </Champ>
      )}
    </>}
  </>
}


function Colonne({ titre, plan, groupes, groupeDe, occupe, onValider, onRetirer, onPrevenu, children }: {
  onPrevenu: (e: EcheanceConge, prevenu: boolean) => void
  titre: string
  plan: PlanParentConges
  groupes: string[]
  groupeDe: (type: string) => GroupeConge | undefined
  occupe: string | null
  onValider: (type: string) => void
  onRetirer: (type: string) => void
  children: React.ReactNode
}) {
  return (
    <section className="border border-gray-200 rounded-lg flex flex-col">
      <h3 className="text-sm font-semibold text-gray-800 px-3 py-2 border-b border-gray-100 bg-gray-50/60 rounded-t-lg">
        {titre}
      </h3>

      <div className="px-3 py-1">{children}</div>

      {/* Les périodes calculées, dans l'ordre du temps. */}
      <div className="px-3 py-2 flex flex-col gap-1.5">
        {plan.periodes.map(x => (
          <div key={x.cle} className="text-xs border-l-2 border-blue-200 pl-2">
            <p className="text-gray-800">
              {x.libelle}
              {x.obligatoire && (
                <span className="ml-1 text-[10px] text-rose-700 bg-rose-50 border border-rose-200 rounded px-1">
                  obligatoire
                </span>
              )}
            </p>
            <p className="text-gray-500">
              du <strong>{jolie(x.debut)}</strong> au <strong>{jolie(x.fin)}</strong> ({x.jours} j)
              · {x.paye_par}
            </p>
            {x.note && <p className="text-[10px] text-gray-400 leading-snug">{x.note}</p>}
          </div>
        ))}
        {plan.reprise && (
          <p className="text-xs text-gray-600 border-l-2 border-emerald-300 pl-2">
            Reprise du travail : <strong>{jolie(plan.reprise)}</strong>
          </p>
        )}
      </div>

      {/* Les préavis : le seul endroit où un oubli coûte le congé lui-même. */}
      {plan.echeances.length > 0 && (
        <div className="px-3 pb-2 flex flex-col gap-1">
          {plan.echeances.map(e => (
            <div key={e.cle} className={clsx('flex items-start gap-1.5 text-[11px] leading-snug',
              e.prevenu ? 'text-emerald-700' : e.depassee ? 'text-rose-700' : 'text-gray-500')}>
              {e.prevenu
                ? <Check size={12} className="shrink-0 mt-0.5" />
                : <CalendarClock size={12} className="shrink-0 mt-0.5" />}
              <span className="flex-1">
                <strong>{jolie(e.date)}</strong> — {e.libelle}
                {e.depassee && !e.prevenu && ' (date passée)'}
                {e.note && <span className="block text-gray-400">{e.note}</span>}
                {e.jalon_id ? (
                  <label className="mt-0.5 inline-flex items-center gap-1 text-gray-600 cursor-pointer">
                    <input type="checkbox" checked={Boolean(e.prevenu)}
                      disabled={occupe === `prevenu:${e.cle}`}
                      onChange={ev => onPrevenu(e, ev.target.checked)} />
                    Employeur prévenu{e.prevenu && e.prevenu_le ? ` (le ${jolie(e.prevenu_le)})` : ''}
                  </label>
                ) : (
                  <span className="block text-gray-400 italic">
                    Validez ce congé dans le planning pour pouvoir cocher « Employeur prévenu ».
                  </span>
                )}
              </span>
            </div>
          ))}
        </div>
      )}

      {plan.alertes.map((a, i) => (
        <p key={i} className={clsx('mx-3 mb-2 flex items-start gap-1.5 text-[11px] rounded-md p-2 border leading-relaxed',
          a.niveau === 'bloquant' ? 'bg-rose-50 text-rose-800 border-rose-200'
            : a.niveau === 'attention' ? 'bg-amber-50 text-amber-800 border-amber-200'
            : 'bg-gray-50 text-gray-600 border-gray-200')}>
          {a.niveau === 'info' ? <Info size={12} className="shrink-0 mt-0.5" />
            : <AlertTriangle size={12} className="shrink-0 mt-0.5" />}
          {a.message}
        </p>
      ))}

      {/* Valider, type par type : les décisions ne se prennent pas en même temps. */}
      <div className="mt-auto border-t border-gray-100 p-2 flex flex-col gap-1">
        {groupes.map(type => {
          const g = groupeDe(type)
          if (!g) return null
          const etat = ETATS[g.etat]
          return (
            <div key={type} className="flex items-center gap-2">
              <span className="text-[11px] text-gray-600 flex-1 truncate" title={g.libelle}>
                {g.libelle}
              </span>
              <span title={etat.aide}
                className={clsx('text-[10px] px-1.5 py-0.5 rounded-full border cursor-help', etat.classe)}>
                {etat.label}
              </span>
              <button type="button" disabled={occupe !== null} onClick={() => onValider(type)}
                className="flex items-center gap-1 text-[11px] px-2 py-1 rounded-md border border-blue-200 text-blue-700 hover:bg-blue-50 disabled:opacity-50">
                <Check size={11} /> {g.etat === 'simule' ? 'Valider' : 'Revalider'}
              </button>
              {g.nb_poses > 0 && (
                <button type="button" disabled={occupe !== null} onClick={() => onRetirer(type)}
                  title="Retirer du planning" className="text-gray-300 hover:text-rose-600">
                  <X size={13} />
                </button>
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}

/**
 * Qui est la mère, qui est le co-parent (25/12/2026) : un compte Matothèque (le prénom est alors le premier
 * mot de son nom) et/ou un prénom saisi, qui l'emporte. Vide = le rôle. C'est ce prénom qui titre les
 * jalons du planning et les événements de l'agenda Synology, et que le briefing vocal prononce.
 */
function QuiEstQui({ role, valeurs, personnes, onChange }: {
  role: string
  valeurs: Record<string, unknown>
  personnes: { id: string; nom: string }[]
  onChange: (v: { utilisateur_id?: string | null; prenom?: string | null }) => void
}) {
  const compte = typeof valeurs.utilisateur_id === 'string' ? valeurs.utilisateur_id : ''
  const prenom = typeof valeurs.prenom === 'string' ? valeurs.prenom : ''
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">{role}</span>
      <span className="flex items-center gap-1">
        <select value={compte} aria-label={`Compte : ${role}`}
          onChange={e => onChange({ utilisateur_id: e.target.value || null })}
          className="text-sm border border-gray-300 rounded-md px-2 py-1.5 bg-white max-w-[11rem]">
          <option value="">— compte —</option>
          {personnes.map(p => <option key={p.id} value={p.id}>{p.nom}</option>)}
        </select>
        {/* `key` : le prénom déduit du compte arrive du serveur, le champ non contrôlé doit le reprendre. */}
        <input key={prenom} type="text" defaultValue={prenom} placeholder={role} maxLength={40}
          aria-label={`Prénom : ${role}`}
          onBlur={e => { if (e.target.value.trim() !== prenom) onChange({ prenom: e.target.value.trim() || null }) }}
          className="text-sm border border-gray-300 rounded-md px-2 py-1.5 w-28" />
      </span>
    </div>
  )
}
