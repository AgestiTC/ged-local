/**
 * ChoixLivres — choisir les livres BookStack autorisés d'un projet publieur
 * ==========================================================================
 * Les livres proposés sont ceux que le wiki contient RÉELLEMENT (lus par Matothèque) : on coche au
 * lieu de retaper un nom, donc plus de faute de frappe qui fabrique un livre fantôme. Un nom absent
 * du wiki reste possible (« Autre livre ») : la passerelle le crée à la première publication.
 */
import { useState } from 'react'
import { Check, Plus, X } from 'lucide-react'

/** Même nom de livre, à la casse et aux espaces près. */
function memeLivre(a: string, b: string): boolean {
  return a.trim().toLocaleLowerCase('fr') === b.trim().toLocaleLowerCase('fr')
}

/** Coche ou décoche un livre (sans doublon, comparaison insensible à la casse). */
export function basculerLivre(valeur: string[], livre: string): string[] {
  const nom = livre.trim()
  if (!nom) return valeur
  return valeur.some(v => memeLivre(v, nom)) ? valeur.filter(v => !memeLivre(v, nom)) : [...valeur, nom]
}

/** Livres choisis que le wiki ne contient pas (encore) : ils seront créés à la première publication. */
export function livresHorsWiki(valeur: string[], livresWiki: string[]): string[] {
  return valeur.filter(v => !livresWiki.some(w => memeLivre(w, v)))
}

/**
 * Nom à retenir pour une saisie libre : celui du wiki s'il existe déjà (« netsight » → « NetSight »),
 * pour ne pas autoriser un quasi-homonyme du livre voulu.
 */
export function nomCanonique(saisie: string, livresWiki: string[]): string {
  const nom = saisie.trim()
  return livresWiki.find(w => memeLivre(w, nom)) ?? nom
}

interface Props {
  valeur: string[]
  onChange: (livres: string[]) => void
  /** Livres du wiki ; `null` = wiki illisible (non configuré ou injoignable) → saisie libre seule. */
  livresWiki: string[] | null
}

export default function ChoixLivres({ valeur, onChange, livresWiki }: Props) {
  const [autre, setAutre] = useState('')
  const wiki = livresWiki ?? []
  const horsWiki = livresHorsWiki(valeur, wiki)

  const ajouterAutre = () => {
    const nom = nomCanonique(autre, wiki)
    if (!nom) return
    if (!valeur.some(v => memeLivre(v, nom))) onChange([...valeur, nom])
    setAutre('')
  }

  const puce = 'flex items-center gap-1 text-xs px-2 py-1 rounded-full border transition-colors'

  return (
    <div className="space-y-2">
      {livresWiki === null ? (
        <p className="text-[11px] text-amber-600">
          Livres du wiki illisibles (BookStack non configuré ou injoignable) : saisissez le nom à la main.
        </p>
      ) : wiki.length === 0 ? (
        <p className="text-[11px] text-gray-400">Le wiki ne contient encore aucun livre.</p>
      ) : (
        <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto" role="group" aria-label="Livres du wiki">
          {wiki.map(livre => {
            const coche = valeur.some(v => memeLivre(v, livre))
            return (
              <button key={livre} type="button" aria-pressed={coche}
                onClick={() => onChange(basculerLivre(valeur, livre))}
                className={`${puce} ${coche
                  ? 'bg-purple-600 border-purple-600 text-white'
                  : 'bg-white border-gray-200 text-gray-600 hover:border-purple-300'}`}>
                {coche && <Check size={12} />} {livre}
              </button>
            )
          })}
        </div>
      )}

      {horsWiki.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {horsWiki.map(livre => (
            <button key={livre} type="button" onClick={() => onChange(basculerLivre(valeur, livre))}
              title="Absent du wiki : créé à la première publication. Cliquer pour le retirer."
              className={`${puce} bg-amber-50 border-amber-200 text-amber-700 hover:bg-amber-100`}>
              {livre} <span className="text-[10px] opacity-75">(sera créé)</span> <X size={12} />
            </button>
          ))}
        </div>
      )}

      <div className="flex items-center gap-1.5">
        <input value={autre} onChange={e => setAutre(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); ajouterAutre() } }}
          placeholder="Autre livre (sera créé s'il n'existe pas)"
          aria-label="Autre livre"
          className="text-xs border border-gray-200 rounded-md px-2 py-1 w-64 max-w-full focus:outline-none focus:ring-1 focus:ring-purple-400" />
        <button type="button" onClick={ajouterAutre} disabled={!autre.trim()}
          className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-gray-200 text-gray-600 hover:bg-gray-50 disabled:opacity-40">
          <Plus size={12} /> Ajouter
        </button>
      </div>
    </div>
  )
}
