/**
 * Clés d'accès (passkeys) — échanges avec `navigator.credentials` (API native, aucun paquet).
 * Le serveur parle JSON (octets en base64url) ; le navigateur veut des tampons : ce module convertit.
 */

/**
 * Peut-on utiliser une clé d'accès ICI ? Contexte sécurisé (https, ou localhost), API présente, et page ouverte par
 * l'adresse de connexion réglée : une clé est liée à cette adresse, ailleurs le navigateur la refuserait.
 * Sur la route http du LAN, c'est toujours non : l'écran garde son comportement habituel.
 */
export function clesPossibles(adresseConnexion: string | null): boolean {
  return window.isSecureContext === true
    && typeof window.PublicKeyCredential === 'function'
    && !!navigator.credentials
    && adresseConnexion === window.location.origin
}

export function versOctets(b64url: string): Uint8Array<ArrayBuffer> {
  const b64 = b64url.replace(/-/g, '+').replace(/_/g, '/')
  const brut = atob(b64 + '='.repeat((4 - (b64.length % 4)) % 4))
  const octets = new Uint8Array(brut.length)
  for (let i = 0; i < brut.length; i++) octets[i] = brut.charCodeAt(i)
  return octets
}

export function versB64url(tampon: ArrayBuffer): string {
  let brut = ''
  for (const o of new Uint8Array(tampon)) brut += String.fromCharCode(o)
  return btoa(brut).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

interface DescripteurJson { id: string; type: 'public-key'; transports?: AuthenticatorTransport[] }

/** Options telles que le serveur les envoie (octets en base64url). */
export type OptionsCreation = Omit<PublicKeyCredentialCreationOptions, 'challenge' | 'user' | 'excludeCredentials'> & {
  challenge: string
  user: { id: string; name: string; displayName: string }
  excludeCredentials?: DescripteurJson[]
}
export type OptionsConnexion = Omit<PublicKeyCredentialRequestOptions, 'challenge' | 'allowCredentials'> & {
  challenge: string
}

/** Réponse de la clé, prête à partir en JSON vers le serveur. */
export interface ReponseCle {
  id: string
  rawId: string
  type: string
  response: Record<string, string>
}

/** Crée une clé d'accès sur l'appareil (empreinte, visage ou code demandés par le système). */
export async function creerCle(options: OptionsCreation): Promise<ReponseCle> {
  const cle = await navigator.credentials.create({
    publicKey: {
      ...options,
      challenge: versOctets(options.challenge),
      user: { ...options.user, id: versOctets(options.user.id) },
      excludeCredentials: (options.excludeCredentials ?? []).map(d => ({ ...d, id: versOctets(d.id) })),
    },
  }) as PublicKeyCredential | null
  if (!cle) throw new DOMException('Aucune clé créée', 'NotAllowedError')
  const r = cle.response as AuthenticatorAttestationResponse
  return {
    id: cle.id, rawId: versB64url(cle.rawId), type: cle.type,
    response: { clientDataJSON: versB64url(r.clientDataJSON), attestationObject: versB64url(r.attestationObject) },
  }
}

/** Demande une clé d'accès de ce site à l'appareil (aucun identifiant à saisir). */
export async function presenterCle(options: OptionsConnexion): Promise<ReponseCle> {
  const cle = await navigator.credentials.get({
    publicKey: { ...options, challenge: versOctets(options.challenge), allowCredentials: [] },
  }) as PublicKeyCredential | null
  if (!cle) throw new DOMException('Aucune clé présentée', 'NotAllowedError')
  const r = cle.response as AuthenticatorAssertionResponse
  const response: Record<string, string> = {
    clientDataJSON: versB64url(r.clientDataJSON),
    authenticatorData: versB64url(r.authenticatorData),
    signature: versB64url(r.signature),
  }
  if (r.userHandle) response.userHandle = versB64url(r.userHandle)
  return { id: cle.id, rawId: versB64url(cle.rawId), type: cle.type, response }
}

/**
 * Message à montrer après un échec ; null = rien à dire (la personne a fermé la fenêtre du système : le navigateur
 * rend la même erreur pour une annulation, un délai dépassé ou aucune clé sur l'appareil).
 */
export function messageEchecCle(e: unknown): string | null {
  const nom = (e as { name?: unknown } | null)?.name
  if (nom === 'NotAllowedError' || nom === 'AbortError') return null
  if (nom === 'InvalidStateError') return "Cet appareil a déjà une clé d'accès pour votre compte."
  const reponse = (e as { response?: { data?: { detail?: unknown } } } | null)?.response
  if (typeof reponse?.data?.detail === 'string') return reponse.data.detail
  return "La clé d'accès n'a pas pu être utilisée. Réessayez, ou passez par le compte du NAS."
}
