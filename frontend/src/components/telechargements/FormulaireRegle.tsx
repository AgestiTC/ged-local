/**
 * Créer ou modifier une règle de récupération de SeedMover (étape 4, D5). La destination se choisit dans le
 * plan de classement du Rangement, jamais à la main : seuls les dossiers visibles depuis la connexion choisie
 * sont proposés. Une nouvelle règle est créée arrêtée.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, Trash2 } from 'lucide-react'
import { extractApiError } from '../../api'
import { seedmoverRegles, type OptionsRegle, type RegleEnvoi, type RegleRecuperation } from '../../api/telechargements'
import Modale from '../common/Modale'
import { confirmerTexte } from '../common/Confirmation'
import { useToast } from '../common/Toast'

const SI_EXISTE: { id: RegleEnvoi['si_existe']; libelle: string }[] = [
  { id: 'skip', libelle: 'Ne pas toucher (recommandé)' },
  { id: 'newer', libelle: 'Remplacer si plus récent' },
  { id: 'rename', libelle: 'Garder les deux (renommer)' },
  { id: 'overwrite', libelle: 'Remplacer toujours' },
]

interface Props {
  /** null = nouvelle règle. */
  regle: RegleRecuperation | null
  onFermer: () => void
  onFait: () => void
}

export default function FormulaireRegle({ regle, onFermer, onFait }: Props) {
  const toast = useToast()
  const [o, setO] = useState<OptionsRegle | null>(null)
  const [echec, setEchec] = useState<string | null>(null)
  const [occupe, setOccupe] = useState(false)
  const [f, setF] = useState<Omit<RegleEnvoi, 'noeud_id'> & { noeud_id: number | null }>({
    nom: regle?.nom ?? '', source_conn: regle?.source_conn ?? '', sous_dossier: regle?.sous_dossier ?? '',
    filtre: regle?.filtre && regle.filtre !== '.*' ? regle.filtre : '', dest_conn: regle?.dest_conn ?? '',
    noeud_id: null, strategie: regle?.strategie ?? 'flat', si_existe: (regle?.si_existe as RegleEnvoi['si_existe']) ?? 'skip',
  })

  useEffect(() => {
    seedmoverRegles.options().then(x => {
      setO(x)
      setF(v => {
        const source = v.source_conn || x.connexions.find(c => c.lecture_seule)?.id || ''
        const dest = v.dest_conn || x.destinations[0]?.connexion || ''
        // Modification : retrouver le dossier du plan qui donne la destination actuelle.
        const actuel = regle ? x.destinations.find(d => d.connexion === dest && d.chemin === regle.dest_root) : undefined
        return { ...v, source_conn: source, dest_conn: dest, noeud_id: actuel?.noeud_id ?? null }
      })
    }).catch(e => setEchec(extractApiError(e, 'SeedMover ne répond pas')))
  }, [regle])

  // Le formulaire n'apparaît qu'une fois les options lues : sans ceci, le focus resterait sur « Supprimer ».
  const nom = useRef<HTMLInputElement>(null)
  const pret = !!o
  useEffect(() => { if (pret) nom.current?.focus() }, [pret])

  const destinations = useMemo(() => o?.destinations.filter(d => d.connexion === f.dest_conn) ?? [], [o, f.dest_conn])
  const choisie = destinations.find(d => d.noeud_id === f.noeud_id)
  const sansCorrespondance = !!regle && !!o && f.noeud_id === null && f.dest_conn === regle.dest_conn
  const complet = !!f.nom.trim() && !!f.source_conn && !!f.dest_conn && f.noeud_id !== null && !occupe

  const enregistrer = async () => {
    if (f.noeud_id === null) return
    setOccupe(true)
    try {
      const corps = { ...f, noeud_id: f.noeud_id, nom: f.nom.trim() }
      if (regle) { await seedmoverRegles.modifier(regle.id, corps); toast.success('Règle modifiée') }
      else { await seedmoverRegles.creer(corps); toast.success('Règle créée, arrêtée : faites un essai à blanc, puis mettez-la en marche.') }
      onFait()
    } catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }
  const supprimer = async () => {
    if (!regle) return
    if (!await confirmerTexte(`Supprimer la règle « ${regle.nom} » ?\nSeedMover oublie aussi ce qu'elle a déjà récupéré. Rien n'est effacé sur le NAS.`, 'Supprimer', 'Garder')) return
    setOccupe(true)
    try { await seedmoverRegles.supprimer(regle.id); toast.success('Règle supprimée'); onFait() }
    catch (e) { toast.error(extractApiError(e)) } finally { setOccupe(false) }
  }

  const champ = 'border border-gray-200 rounded-md px-2 py-1.5 text-sm min-w-0 bg-white'
  const etiquette = 'text-xs font-medium text-gray-600'
  return (
    <Modale titre={regle ? `Modifier « ${regle.nom} »` : 'Nouvelle règle de récupération'} onFermer={onFermer} occupe={occupe} largeur="lg"
      actions={<>
        {regle && <button type="button" onClick={() => void supprimer()} disabled={occupe}
          className="mr-auto flex items-center gap-1 text-sm px-3 py-1.5 rounded-lg border border-gray-200 text-red-700 hover:bg-red-50 disabled:opacity-50"><Trash2 size={14} /> Supprimer</button>}
        <button type="button" onClick={onFermer} disabled={occupe} className="text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50">Annuler</button>
        <button type="button" onClick={() => void enregistrer()} disabled={!complet}
          className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
          {occupe && <Loader2 size={14} className="animate-spin" />}{regle ? 'Enregistrer' : 'Créer la règle'}</button>
      </>}>
      {echec && <p className="text-sm text-red-700">{echec}</p>}
      {!o && !echec && <div className="flex justify-center py-8 text-gray-400"><Loader2 className="animate-spin" /></div>}
      {o && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <label className="flex flex-col gap-0.5 sm:col-span-2"><span className={etiquette}>Nom</span>
            <input ref={nom} value={f.nom} onChange={e => setF({ ...f, nom: e.target.value })} placeholder="Films" className={champ} /></label>
          <label className="flex flex-col gap-0.5"><span className={etiquette}>Prendre sur</span>
            <select value={f.source_conn} onChange={e => setF({ ...f, source_conn: e.target.value })} className={champ}>
              <option value="" disabled>Choisir…</option>
              {o.connexions.map(c => <option key={c.id} value={c.id ?? ''}>{c.nom}</option>)}
            </select></label>
          <label className="flex flex-col gap-0.5"><span className={etiquette}>Dans le dossier</span>
            <input value={f.sous_dossier} onChange={e => setF({ ...f, sous_dossier: e.target.value })} placeholder="films (vide = tout)" className={champ} /></label>
          <label className="flex flex-col gap-0.5 sm:col-span-2"><span className={etiquette}>Seulement les noms qui correspondent à <span className="font-normal text-gray-400">(expression régulière, vide = tout)</span></span>
            <input value={f.filtre} onChange={e => setF({ ...f, filtre: e.target.value })} placeholder="S\d{2}E\d{2}" className={`${champ} font-mono`} /></label>
          <label className="flex flex-col gap-0.5"><span className={etiquette}>Copier vers</span>
            <select value={f.dest_conn} onChange={e => setF({ ...f, dest_conn: e.target.value, noeud_id: null })} className={champ}>
              <option value="" disabled>Choisir…</option>
              {o.connexions.filter(c => !c.lecture_seule).map(c => <option key={c.id} value={c.id ?? ''}>{c.nom}</option>)}
            </select></label>
          <label className="flex flex-col gap-0.5"><span className={etiquette}>Dossier du plan de classement</span>
            <select value={f.noeud_id ?? ''} onChange={e => setF({ ...f, noeud_id: e.target.value ? Number(e.target.value) : null })}
              disabled={!destinations.length} className={champ}>
              <option value="">{destinations.length ? 'Choisir…' : 'Aucun dossier visible'}</option>
              {destinations.map(d => <option key={d.noeud_id} value={d.noeud_id}>{d.libelle}</option>)}
            </select></label>
          <div className="sm:col-span-2 text-xs -mt-1">
            {o.plan_vide && <p className="text-amber-700">Le plan de classement est vide. <Link to="/rangement" className="underline">Le préparer dans Rangement</Link>.</p>}
            {!o.plan_vide && f.dest_conn && !destinations.length && <p className="text-amber-700">
              Aucun dossier du plan n'est visible depuis cette connexion de SeedMover : sa racine ne correspond à aucun partage du NAS.</p>}
            {choisie && <p className="text-gray-500">SeedMover copiera dans <code>{choisie.chemin}</code>{choisie.description ? ` — ${choisie.description}` : ''}.</p>}
            {sansCorrespondance && <p className="text-amber-700">La destination actuelle (<code>{regle.dest_root}</code>) n'est pas un dossier du plan : choisissez-en un.</p>}
          </div>
          <label className="flex flex-col gap-0.5"><span className={etiquette}>Rangement à l'arrivée</span>
            <select value={f.strategie} onChange={e => setF({ ...f, strategie: e.target.value })} className={champ}>
              {o.strategies.map(s => <option key={s.id} value={s.id}>{s.libelle}</option>)}
            </select></label>
          <label className="flex flex-col gap-0.5"><span className={etiquette}>Si le fichier existe déjà</span>
            <select value={f.si_existe} onChange={e => setF({ ...f, si_existe: e.target.value as RegleEnvoi['si_existe'] })} className={champ}>
              {SI_EXISTE.map(s => <option key={s.id} value={s.id}>{s.libelle}</option>)}
            </select></label>
          {!regle && <p className="sm:col-span-2 text-xs text-gray-500">La règle est créée arrêtée : faites un essai à blanc avant de la mettre en marche.</p>}
        </div>
      )}
    </Modale>
  )
}
