#!/bin/sh
# Valide CSP_IMG_SRC avant que 20-envsubst-on-templates.sh ne l'injecte dans la CSP (l'image nginx exécute
# /docker-entrypoint.d/*.sh dans l'ordre alphabétique). Une valeur inattendue (guillemet double, point-virgule,
# retour à la ligne, accolade…) casserait la directive, voire ajouterait des directives : on refuse de démarrer.
# Caractères permis : lettres, chiffres, : / . ' * - et espace.
set -eu
valeur="${CSP_IMG_SRC-}"
if [ -z "$valeur" ]; then
    echo "05-verifier-csp: CSP_IMG_SRC est vide ou absente." >&2
    exit 1
fi
# `case` (et non grep) : grep juge ligne par ligne, un retour à la ligne passerait inaperçu.
case "$valeur" in
    *[!A-Za-z0-9:/.\'*\ -]*)
        echo "05-verifier-csp: CSP_IMG_SRC contient un caractere interdit (permis : A-Za-z0-9 : / . ' * - et espace)." >&2
        exit 1
        ;;
esac
exit 0
