/**
 * Les liens d'une fiche contact — plan mails/agenda, fin de D4 (04/12/2026)
 * ========================================================================
 * Ce qui porte l'e-mail ou le téléphone de la fiche : l'intervenant du module Nounou (et son dossier),
 * les derniers mails reçus. Calculé à chaque ouverture (GET /contacts/{id}/liens) : rien ne se périme.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Baby, Mail } from 'lucide-react'
import { contactsApi, type ContactLiens } from '../../api'

const PROFILS: Record<string, string> = {
  assmat: 'Assistante maternelle', garde_domicile: 'Garde à domicile', aide_domicile: 'Aide à domicile',
  autre_sap: 'Service à la personne',
}

/**
 * Fin de D4 : ce qui porte l'e-mail ou le téléphone de la fiche — l'intervenant du module Nounou (et son
 * dossier), les derniers mails reçus. Calculé à chaque ouverture : rien ne se périme. Rien d'affiché s'il n'y a rien.
 */
export default function LiensDuContact({ contactId }: { contactId: string }) {
  const [r, setR] = useState<ContactLiens | null>(null)
  useEffect(() => {
    let vivant = true
    contactsApi.liens(contactId).then(x => { if (vivant) setR(x) }).catch(() => { if (vivant) setR(null) })
    return () => { vivant = false }
  }, [contactId])
  if (!r || (r.intervenants.length === 0 && r.mails.length === 0)) return null
  return (
    <div className="border-t border-gray-100 pt-3 flex flex-col gap-3">
      {r.intervenants.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-xs text-gray-500 flex items-center gap-1.5"><Baby size={13} /> Emploi à domicile</p>
          <ul className="flex flex-col gap-1">
            {r.intervenants.map(i => (
              <li key={i.id}>
                <Link to={`/dossiers/${i.dossier.slug}?onglet=visites&personne=${i.id}`}
                  className="flex items-baseline gap-2 text-sm hover:underline">
                  <span className="text-gray-800">{[i.prenom, i.nom].filter(Boolean).join(' ')}</span>
                  <span className="text-xs text-gray-500">{PROFILS[i.profil] ?? i.profil} · {i.dossier.titre}</span>
                  <span className="text-[11px] text-gray-400 ml-auto shrink-0">même {i.raisons.join(' et ')}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      {r.mails.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-xs text-gray-500 flex items-center gap-1.5">
            <Mail size={13} /> Mails reçus{r.nb_mails > r.mails.length ? ` (${r.mails.length} derniers sur ${r.nb_mails})` : ''}
          </p>
          <ul className="flex flex-col gap-1">
            {r.mails.map(m => (
              <li key={m.id}>
                <Link to={`/mails?mail=${m.id}`} className="flex items-baseline gap-2 text-sm hover:underline">
                  <span className="text-xs text-gray-500 shrink-0 w-20">
                    {m.date ? new Date(m.date).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '—'}
                  </span>
                  <span className="text-gray-800 truncate">{m.objet || '(sans objet)'}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
