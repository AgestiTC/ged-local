/**
 * Réponse de GET /system/config → état éditable des Paramètres (`ConfigUpdate`).
 * Extrait du hook pour être testé : une clé absente d'ici est ENREGISTRÉE mais jamais RELUE, et son
 * écran apparaît vide après rechargement (cas des coordonnées `profil_*` et du barème `bareme_*`).
 * Les secrets sont masqués côté backend : leur champ reste vide, l'état « défini » (`secretsDefinis`) le dit.
 */
import type { SystemConfig, ConfigUpdate } from '../../api'

export function configDepuisReponse(c: SystemConfig): ConfigUpdate {
  return {
    tika_url: c.tika_url.valeur, ollama_url: c.ollama_url.valeur,
    ollama_direct_url: c.ollama_direct_url?.valeur ?? '',
    aiguilleur_url: c.aiguilleur_url?.valeur ?? '',
    modeles_externes_url: c.modeles_externes_url?.valeur ?? '',
    default_model: c.default_model.valeur,
    bookstack_url: c.bookstack_url?.valeur ?? '',
    bookstack_token_id: c.bookstack_token_id?.valeur ?? '',
    // Les secrets sont masqués côté backend ; on laisse le champ vide (placeholder « défini »).
    bookstack_token_secret: '',
    huggingface_user: c.huggingface_user?.valeur ?? '',
    huggingface_token: '',
    huggingface_password: '',
    // Connecteurs cloud : client_id en clair (repris), secrets masqués → champ vide.
    gdrive_client_id: c.gdrive_client_id?.valeur ?? '',
    gdrive_client_secret: '',
    dropbox_app_key: c.dropbox_app_key?.valeur ?? '',
    dropbox_app_secret: '',
    transcription_url: c.transcription_url?.valeur ?? '',
    transcription_model: c.transcription_model?.valeur ?? '',
    transcription_langue: c.transcription_langue?.valeur ?? '',
    transcription_api_key: '',   // secret masqué → champ vide
    usage_models: c.usage_models?.valeur ?? '{}',
    admin_links: c.admin_links?.valeur ?? '[]',
    parents_date_terme: c.parents_date_terme?.valeur ?? '',
    ha_url: c.ha_url?.valeur ?? '',
    ha_token: '',   // secret masqué côté backend → champ vide, l'état « défini » le dit
    plex_url: c.plex_url?.valeur ?? '',
    plex_token: '',   // secret masqué : l'état « défini » le dit
    // Vos coordonnées : en clair, relues au chargement.
    profil_nom: c.profil_nom?.valeur ?? '',
    profil_adresse: c.profil_adresse?.valeur ?? '',
    profil_code_postal: c.profil_code_postal?.valeur ?? '',
    profil_ville: c.profil_ville?.valeur ?? '',
    profil_telephone: c.profil_telephone?.valeur ?? '',
    profil_email: c.profil_email?.valeur ?? '',
    // Barème emploi à domicile : saisi et daté par l'utilisateur, jamais livré en dur.
    bareme_smic_horaire: c.bareme_smic_horaire?.valeur ?? '',
    bareme_minimum_garanti: c.bareme_minimum_garanti?.valeur ?? '',
    bareme_verifie_le: c.bareme_verifie_le?.valeur ?? '',
  }
}
