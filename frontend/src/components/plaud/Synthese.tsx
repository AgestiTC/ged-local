/** La synthèse d'une réunion : accroche, chiffres clés, thèmes, décisions — chaque point renvoie aux passages de la transcription. */
import { AlertTriangle } from 'lucide-react'
import type { SynthesePlaud } from '../../api/plaud'

function Renvois({ n, onAller }: { n: number[]; onAller: (n: number) => void }) {
  return <>{n.map(x => (
    <button key={x} type="button" onClick={() => onAller(x)} title={`Passage ${x} de la transcription`}
      className="ml-1 align-super text-[10px] px-1 rounded-full bg-teal-100 text-teal-800 hover:bg-teal-200">{x}</button>
  ))}</>
}

const Doute = ({ verifie }: { verifie?: boolean }) => verifie === false
  ? <span className="ml-1 inline-flex items-center gap-0.5 text-[10px] px-1 rounded bg-amber-100 text-amber-800" title="Ce chiffre ne se trouve pas tel quel dans la transcription : à réécouter."><AlertTriangle size={9} /> à vérifier</span>
  : null

export default function Synthese({ s, onAller }: { s: SynthesePlaud; onAller: (n: number) => void }) {
  return (
    <div className="space-y-3">
      {s.depassee && <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg p-2">La transcription a changé depuis cette synthèse : relance-la pour la mettre à jour.</p>}
      {s.accroche && <p className="text-sm bg-teal-50 border-l-4 border-teal-500 rounded-r-lg px-3 py-2">{s.accroche}<Doute verifie={s.accroche_verifiee} /></p>}
      {s.indicateurs.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
          {s.indicateurs.map((i, k) => (
            <div key={k} className="border border-gray-200 rounded-lg p-2.5 bg-white">
              <div className="text-[11px] uppercase tracking-wide text-gray-500 truncate" title={i.libelle}>{i.libelle}</div>
              <div className="text-xl font-bold text-teal-800 break-words">{i.valeur}</div>
              <div className="text-xs text-gray-600 break-words">{i.detail}<Renvois n={i.renvois} onAller={onAller} /><Doute verifie={i.verifie} /></div>
            </div>
          ))}
        </div>
      )}
      {s.sections.map((sec, k) => (
        <section key={k}>
          <h4 className="text-sm font-semibold text-teal-900 border-b border-teal-100 mb-1">{sec.titre}</h4>
          <ul className="list-disc pl-5 text-sm space-y-1">
            {sec.points.map((p, j) => <li key={j} className="break-words">{p.titre && <strong>{p.titre} : </strong>}{p.texte}<Renvois n={p.renvois} onAller={onAller} /><Doute verifie={p.verifie} /></li>)}
          </ul>
        </section>
      ))}
      {s.decisions.length > 0 && (
        <section>
          <h4 className="text-sm font-semibold text-teal-900 border-b border-teal-100 mb-1">Décisions et suites</h4>
          <ul className="list-disc pl-5 text-sm space-y-1">
            {s.decisions.map((d, j) => <li key={j} className="break-words">{d.texte}<Renvois n={d.renvois} onAller={onAller} /><Doute verifie={d.verifie} /></li>)}
          </ul>
        </section>
      )}
      <p className="text-[11px] text-gray-500">Synthèse par {s.modele}{s.faite_le ? ` le ${new Date(s.faite_le).toLocaleDateString('fr-FR')}` : ''}. Les numéros renvoient aux passages de la transcription ; l'IA peut se tromper : en cas de doute, réécoute.</p>
    </div>
  )
}
