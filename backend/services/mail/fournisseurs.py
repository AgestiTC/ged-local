"""
Préréglages des fournisseurs de mail courants (étape 13, 25/11/2026)
===================================================================
Choisir son fournisseur remplit serveurs, ports et chiffrement ; tout reste modifiable. Valeurs
publiques des fournisseurs, à revérifier si un test échoue (elles changent rarement).

- `mot_de_passe_application` : le fournisseur refuse le mot de passe habituel en IMAP (double
  authentification) — il faut en créer un dédié ; l'écran le dit et donne le lien d'aide.
- `oauth` : Microsoft (Exchange / Microsoft 365, Outlook.com) a coupé l'authentification par mot de
  passe en IMAP : connexion OAuth2 obligatoire, qui demande d'enregistrer une application Azure —
  pas encore branchée (étape 13 bis) : le préréglage est affiché, la création est refusée en clair.
"""
from __future__ import annotations

FOURNISSEURS: dict[str, dict] = {
    "gmail": {"nom": "Gmail", "imap": ("imap.gmail.com", 993, "ssl"), "smtp": ("smtp.gmail.com", 587, "starttls"),
              "mot_de_passe_application": True, "aide": "https://myaccount.google.com/apppasswords"},
    "microsoft365": {"nom": "Microsoft 365 / Exchange", "imap": ("outlook.office365.com", 993, "ssl"),
                     "smtp": ("smtp.office365.com", 587, "starttls"), "oauth": True},
    "outlook": {"nom": "Outlook.com / Hotmail", "imap": ("outlook.office365.com", 993, "ssl"),
                "smtp": ("smtp-mail.outlook.com", 587, "starttls"), "oauth": True},
    "yahoo": {"nom": "Yahoo Mail", "imap": ("imap.mail.yahoo.com", 993, "ssl"), "smtp": ("smtp.mail.yahoo.com", 465, "ssl"),
              "mot_de_passe_application": True, "aide": "https://login.yahoo.com/account/security"},
    "icloud": {"nom": "iCloud Mail", "imap": ("imap.mail.me.com", 993, "ssl"), "smtp": ("smtp.mail.me.com", 587, "starttls"),
               "mot_de_passe_application": True, "aide": "https://appleid.apple.com/account/manage"},
    "orange": {"nom": "Orange", "imap": ("imap.orange.fr", 993, "ssl"), "smtp": ("smtp.orange.fr", 465, "ssl")},
    "free": {"nom": "Free", "imap": ("imap.free.fr", 993, "ssl"), "smtp": ("smtp.free.fr", 465, "ssl")},
    "sfr": {"nom": "SFR", "imap": ("imap.sfr.fr", 993, "ssl"), "smtp": ("smtp.sfr.fr", 465, "ssl")},
    "laposte": {"nom": "La Poste", "imap": ("imap.laposte.net", 993, "ssl"), "smtp": ("smtp.laposte.net", 465, "ssl")},
    "ovh": {"nom": "OVH (domaine)", "imap": ("ssl0.ovh.net", 993, "ssl"), "smtp": ("ssl0.ovh.net", 465, "ssl")},
    "gandi": {"nom": "Gandi (domaine)", "imap": ("mail.gandi.net", 993, "ssl"), "smtp": ("mail.gandi.net", 465, "ssl")},
    "synology": {"nom": "Synology MailPlus (local)", "imap": ("", 993, "ssl"), "smtp": ("", 465, "ssl"), "local": True},
    "imap": {"nom": "Autre (IMAP)", "imap": ("", 993, "ssl"), "smtp": ("", 587, "starttls")},
}


def liste() -> list[dict]:
    """Les préréglages, sérialisés pour l'écran (ordre : courants d'abord)."""
    return [{"cle": cle, "nom": f["nom"],
             "imap_hote": f["imap"][0], "imap_port": f["imap"][1], "imap_chiffrement": f["imap"][2],
             "smtp_hote": f["smtp"][0], "smtp_port": f["smtp"][1], "smtp_chiffrement": f["smtp"][2],
             "oauth": bool(f.get("oauth")), "mot_de_passe_application": bool(f.get("mot_de_passe_application")),
             "local": bool(f.get("local")), "aide": f.get("aide")}
            for cle, f in FOURNISSEURS.items()]


def exige_oauth(cle: str) -> bool:
    return bool(FOURNISSEURS.get(cle, {}).get("oauth"))
