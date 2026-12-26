/**
 * L'intervenant et le carnet de contacts — fin de D4 (04/12/2026)
 * ===============================================================
 * Sur la fiche d'un intervenant Nounou : « Dans vos contacts » mène à SA fiche contact (même e-mail ou
 * même téléphone) ; sinon « Ajouter aux contacts » ouvre une fiche nouvelle pré-remplie — elle sera écrite
 * sur le serveur CardDAV, donc sur le téléphone. Rien n'est créé sans ce clic. Si la question échoue
 * (pas connecté), rien n'est affiché.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BookUser, UserPlus } from 'lucide-react'
import { contactsApi } from '../../api'
import { lienNouveauContact } from '../../utils/contacts'
import { useModuleOuvert } from '../../hooks/useModuleOuvert'

export default function ContactIntervenant({ nom, email, telephone }: {
  nom: string; email: string | null; telephone: string | null
}) {
  const [trouves, setTrouves] = useState<{ id: string; nom_affiche: string }[] | null>(null)
  // Contacts fermés à la personne (plan menus par personne) : le lien mènerait à une page fermée.
  const contactsOuverts = useModuleOuvert('contacts')
  useEffect(() => {
    if (!contactsOuverts) { setTrouves(null); return }
    if (!email && !telephone) { setTrouves([]); return }
    let vivant = true
    contactsApi.correspondance({ email, telephone })
      .then(cs => { if (vivant) setTrouves(cs) })
      .catch(() => { if (vivant) setTrouves(null) })
    return () => { vivant = false }
  }, [email, telephone, contactsOuverts])

  if (trouves === null || (!email && !telephone)) return null
  const classe = 'flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md border border-violet-200 bg-violet-50 text-violet-700 hover:bg-violet-100'
  if (trouves.length > 0) {
    const c = trouves[0]
    return (
      <Link to={`/contacts?id=${c.id}&q=${encodeURIComponent(c.nom_affiche)}`} className={classe}
        title={trouves.length > 1 ? `${trouves.length} fiches correspondent` : 'Ouvrir sa fiche contact'}>
        <BookUser size={14} /> Dans vos contacts{trouves.length > 1 ? ` (${trouves.length})` : ''}
      </Link>
    )
  }
  return (
    <Link to={lienNouveauContact({ nom, email, telephone })} className={classe}
      title="Créer sa fiche contact (pré-remplie), visible aussi sur le téléphone">
      <UserPlus size={14} /> Ajouter aux contacts
    </Link>
  )
}
