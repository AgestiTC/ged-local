<#
.SYNOPSIS
  Verrou de déploiement sur le LXC : un seul déploiement de Matothèque à la fois.

.DESCRIPTION
  Chargé par deployer.ps1 (dot-source). Né du 26/12/2026 : trois déploiements lancés depuis des arbres de
  travail différents se sont percutés en une matinée. Effets : conteneurs laissés en « Created » (prod coupée
  quelques minutes), conflit de nom de conteneur, et `latest` du registre pointant sur une AUTRE version que
  celle servie.

  Le verrou est un DOSSIER créé sur le LXC : `mkdir` est atomique, donc de deux déploiements simultanés un seul
  l'obtient. Il est pris AVANT la construction (les envois de `latest` se percutent aussi), et rendu dans un
  `finally`, par son seul propriétaire (jeton). Le fichier `proprietaire` dit qui déploie : poste, arbre,
  version, heure de début — c'est ce que lit le déploiement refusé.

  Transition : les arbres qui ont encore l'ancien deployer.ps1 ne prennent pas le verrou. On refuse donc aussi
  de démarrer si un `docker compose` tourne déjà sur le LXC.

  Un déploiement planté (poste éteint, fenêtre fermée) laisse son verrou : passé `$AgeMaxMinutes`, il est dit
  « abandonné » et `-ForcerVerrou` le reprend. Avant, on attend — un déploiement complet dure 10 à 20 minutes.
#>

$script:AgeMaxMinutes = 60

function Invoke-SshVerrou([string]$Hote, [string]$Cle, [string]$Commande) {
    # Sortie texte, une ligne par élément ; une erreur SSH (LXC injoignable) arrête le déploiement.
    # ⚠️ Une sortie d'UNE ligne revient déballée en chaîne : l'appelant écrit @(Invoke-SshVerrou …), sinon
    # $r[0] vaut « P » (1re lettre de « PRIS ») — vu à l'essai du 26/12.
    $sortie = ssh -i $Cle -o BatchMode=yes -o ConnectTimeout=15 $Hote $Commande
    if ($LASTEXITCODE -ne 0) { throw "LXC injoignable par SSH ($Hote) : impossible de vérifier qu'aucun autre déploiement ne tourne." }
    return @($sortie)
}

<#
  Prend le verrou, ou lève une erreur qui dit qui déploie. Rend le jeton à passer à Remove-VerrouDeploiement.
#>
function Get-VerrouDeploiement {
    param(
        [Parameter(Mandatory)][string]$Hote,
        [Parameter(Mandatory)][string]$Cle,
        [Parameter(Mandatory)][string]$Chemin,
        [Parameter(Mandatory)][string]$Version,
        [string]$Arbre = (Get-Location).Path,
        # Dossier du compose de Matothèque : seuls SES « docker compose » comptent (Foulée vit sur le même LXC).
        [string]$Dossier = '/opt/docflow',
        [switch]$Forcer
    )
    $jeton = [guid]::NewGuid().ToString('N')
    # Pas d'apostrophe ni de retour à la ligne : la valeur passe entre apostrophes dans le shell distant.
    $info = ("jeton=$jeton poste=$env:COMPUTERNAME arbre=$Arbre version=$Version debut=" +
             (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss')) -replace "['\r\n]", ' '

    # Un compose en cours, même sans verrou (ancien deployer.ps1, commande à la main) : on ne s'y ajoute pas.
    # Dossier courant lu dans /proc : un compose de Foulée (/opt/foulee) ne bloque pas Matothèque.
    $compose = @(Invoke-SshVerrou $Hote $Cle ("for p in `$(pgrep -f 'docker compose'); do " +
        "case `"`$(readlink /proc/`$p/cwd 2>/dev/null)`" in '$Dossier'|'$Dossier'/*) ps -o etimes=,args= -p `$p;; esac; done; true"))
    $compose = @($compose | Where-Object { $_ -and $_.Trim() })
    # Jamais contourné, même par -Forcer : ce n'est pas un verrou abandonné, c'est un déploiement vivant.
    if ($compose.Count -gt 0) {
        throw ("Un « docker compose » tourne déjà sur le LXC (autre déploiement ?) :`n  " + ($compose -join "`n  ") +
               "`nAttendez qu'il finisse, puis relancez.")
    }

    $prendre = "if mkdir '$Chemin' 2>/dev/null; then printf '%s\n' '$info' > '$Chemin/proprietaire'; echo PRIS; " +
               "else echo OCCUPE; echo `$(( `$(date +%s) - `$(stat -c %Y '$Chemin') )); cat '$Chemin/proprietaire' 2>/dev/null; fi"
    $r = @(Invoke-SshVerrou $Hote $Cle $prendre)
    if ($r[0] -eq 'PRIS') { return $jeton }

    $ageMin = [math]::Floor([double]$r[1] / 60)
    $qui = if ($r.Count -gt 2) { $r[2] -replace 'jeton=\S+ ', '' } else { '(propriétaire illisible)' }
    if ($Forcer -and $ageMin -ge $script:AgeMaxMinutes) {
        Write-Warning "Verrou abandonné depuis $ageMin min, repris : $qui"
        Invoke-SshVerrou $Hote $Cle "rm -rf '$Chemin'" | Out-Null
        return Get-VerrouDeploiement -Hote $Hote -Cle $Cle -Chemin $Chemin -Version $Version -Arbre $Arbre -Dossier $Dossier
    }
    $conseil = if ($ageMin -ge $script:AgeMaxMinutes) {
        "Posé il y a $ageMin min : sans doute un déploiement planté. Si aucun ne tourne, relancez avec -ForcerVerrou."
    } else {
        "Posé il y a $ageMin min. Attendez la fin de ce déploiement (et son verdict), puis relancez."
    }
    throw "Un autre déploiement est en cours — $qui`n$conseil"
}

<# Rend le verrou s'il est encore à nous (jeton). Ne lève jamais : appelé depuis un `finally`. #>
function Remove-VerrouDeploiement {
    param(
        [Parameter(Mandatory)][string]$Hote,
        [Parameter(Mandatory)][string]$Cle,
        [Parameter(Mandatory)][string]$Chemin,
        [Parameter(Mandatory)][string]$Jeton
    )
    try {
        $r = @(Invoke-SshVerrou $Hote $Cle ("if grep -q 'jeton=$Jeton ' '$Chemin/proprietaire' 2>/dev/null; " +
                                          "then rm -rf '$Chemin'; echo LIBERE; else echo PAS_A_NOUS; fi"))
        if ($r[0] -ne 'LIBERE') { Write-Warning "Verrou de déploiement : il n'était plus à ce déploiement, laissé en place." }
    } catch {
        Write-Warning "Verrou de déploiement NON rendu ($($_.Exception.Message)). À retirer à la main si aucun déploiement ne tourne : ssh $Hote rm -rf '$Chemin'"
    }
}
