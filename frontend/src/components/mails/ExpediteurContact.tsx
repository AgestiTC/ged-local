/**
 * ExpediteurContact — à côté de « De : » dans le volet de lecture (plan mails/agenda, D2 + D4) :
 * l'expéditeur est-il dans MES contacts ? Oui → lien vers sa fiche ; non → « Créer le contact »,
 * fiche nouvelle pré-remplie (nom, e-mail), écrite sur le carnet CardDAV comme toute fiche.
 * Une seule lecture par mail ouvert (`/contacts/par-email`) ; muet si elle échoue.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { UserCheck, UserPlus } from 'lucide-react'
import { contactsApi, type Contact } from '../../api'
import { lienParticipant } from '../../utils/agenda'
import { useModuleOuvert } from '../../hooks/useModuleOuvert'

export default function ExpediteurContact({ email, nom }: { email: string | null; nom: string | null }) {
  // undefined : pas encore lu (ou lecture impossible) — rien n'est affiché.
  const [contact, setContact] = useState<Contact | null | undefined>(undefined)
  // Contacts fermés à la personne (plan menus par personne) : rien à proposer, pas de lecture vouée au 403.
  const contactsOuverts = useModuleOuvert('contacts')

  useEffect(() => {
    let actif = true
    setContact(undefined)
    if (!email || !contactsOuverts) return
    contactsApi.parEmail(email)
      .then(c => { if (actif) setContact(c) })
      .catch(() => { /* carnets injoignables, pas de compte DAV : on ne dit rien */ })
    return () => { actif = false }
  }, [email, contactsOuverts])

  if (!email || contact === undefined) return null
  const lien = lienParticipant({ nom, email, organisateur: false, reponse: null, contact_id: contact?.id ?? null })
  if (!lien) return null
  return contact ? (
    <Link to={lien} title="Ouvrir sa fiche contact"
      className="inline-flex items-center gap-1 ml-2 max-lg:py-2 text-[11px] text-emerald-700 hover:underline">
      <UserCheck size={11} /> {contact.nom_affiche || 'Contact'}
    </Link>
  ) : (
    <Link to={lien} title="Cet expéditeur n'est pas dans vos contacts : créer sa fiche (nom et e-mail pré-remplis)"
      className="inline-flex items-center gap-1 ml-2 max-lg:py-2 text-[11px] text-blue-700 hover:underline">
      <UserPlus size={11} /> Créer le contact
    </Link>
  )
}
