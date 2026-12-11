"""
Déchiffrer une sauvegarde chiffrée de Matothèque (format MATOSAV1) → dump pg_dump restaurable.

La phrase est demandée au clavier, et seulement ainsi : en argument, elle resterait dans l'historique
du shell ; en variable d'environnement (`docker exec -e`), dans la liste des processus.

Depuis le LXC (le fichier et la phrase suffisent — la base peut être perdue) :

    docker compose exec -it backend python -m outils.dechiffrer_sauvegarde \\
        /app/storage/backups/matotheque-AAAAMMJJ-HHMMSS-chiffree.dump \\
        -o /app/storage/restauration.dump

puis restaurer `restauration.dump` comme une sauvegarde ordinaire (voir services/backup.py),
et SUPPRIMER le fichier en clair une fois la restauration faite. ⚠️ Pas dans storage/backups/ :
il y serait pris pour une sauvegarde (listé, compté dans la rétention, en clair).
"""
import argparse
import getpass
import os
import sys
from pathlib import Path

from services.backup_chiffrement import PhraseIncorrecte, SauvegardeIllisible, dechiffrer


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Déchiffre une sauvegarde chiffrée de Matothèque.")
    p.add_argument("fichier", type=Path, help="sauvegarde chiffrée (…-chiffree.dump)")
    p.add_argument("-o", "--sortie", type=Path, required=True, help="dump en clair à écrire")
    args = p.parse_args(argv)
    if args.sortie.exists():
        print(f"Refus : {args.sortie} existe déjà.", file=sys.stderr)
        return 2
    phrase = getpass.getpass("Phrase de protection des sauvegardes : ")
    partiel = args.sortie.with_name(args.sortie.name + ".partial")
    try:
        with open(args.fichier, "rb") as entree, open(partiel, "wb") as sortie:
            total = dechiffrer(entree, sortie, phrase)
    except (PhraseIncorrecte, SauvegardeIllisible) as exc:
        partiel.unlink(missing_ok=True)
        print(f"Échec : {exc}", file=sys.stderr)
        return 1
    except BaseException:
        partiel.unlink(missing_ok=True)
        raise
    os.replace(partiel, args.sortie)
    print(f"Déchiffré : {args.sortie} ({total} octets). Pensez à le supprimer après restauration.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
