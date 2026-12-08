"""
Recalcule les règlements net-metering en attente (Rôle 2, Semaine 4).

L'agent (Rôle 4) crée le règlement en PENDING sur la période prouvée, qui est la fenêtre de pompage
planifiée : à ce moment-là, aucune mesure n'existe encore et les montants valent 0. Cette commande,
lancée plus tard (après l'arrivée des mesures), recalcule les montants avec billing.settlement_amounts
et passe le règlement en SETTLED quand toutes les mesures de la période sont là.

    python manage.py refresh_settlements              # recalcule et enregistre
    python manage.py refresh_settlements --dry-run    # affiche sans rien écrire

Règles :
- ne CRÉE jamais de règlement (seul le Rôle 4 en crée) : elle met à jour des lignes existantes ;
- ne touche qu'aux règlements PENDING dont la période est terminée ;
- période incomplète : montants mis à jour, statut laissé en PENDING (on réessaiera) ;
- aucun tarif applicable (BillingError) : règlement laissé en PENDING, erreur affichée.
Idempotente : la relancer ne change rien si aucune nouvelle mesure n'est arrivée.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from tunisovereign_core.billing import BillingError, period_is_complete, settlement_amounts
from tunisovereign_core.models import NetMeteringSettlement


class Command(BaseCommand):
    help = "Recalcule les règlements PENDING dont la période est terminée, puis SETTLED si les mesures sont complètes."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Affiche le résultat sans rien écrire.")

    def handle(self, *args, dry_run=False, **options):
        en_attente = (
            NetMeteringSettlement.objects.filter(status=NetMeteringSettlement.Status.PENDING,
                                                 period_end__lte=timezone.now())
            .select_related("node")
            .order_by("period_start", "id")
        )
        regles = incomplets = erreurs = 0
        for reglement in en_attente:
            noeud, debut, fin = reglement.node, reglement.period_start, reglement.period_end
            try:
                montants = settlement_amounts(noeud, debut, fin)
            except BillingError as erreur:
                erreurs += 1
                self.stderr.write(f"Règlement {reglement.pk} ({noeud.node_code}) : {erreur}")
                continue
            complet = period_is_complete(noeud, debut, fin)
            statut = NetMeteringSettlement.Status.SETTLED if complet else NetMeteringSettlement.Status.PENDING
            if complet:
                regles += 1
            else:
                incomplets += 1
            self.stdout.write(
                f"Règlement {reglement.pk} {noeud.node_code} {debut:%Y-%m-%d %H:%M}–{fin:%H:%M} UTC : "
                f"net {montants['net_amount_millimes']} millimes -> {statut}"
            )
            if not dry_run:
                with transaction.atomic():
                    NetMeteringSettlement.objects.filter(pk=reglement.pk, status=NetMeteringSettlement.Status.PENDING) \
                        .update(**montants, status=statut)

        prefixe = "[essai, rien n'est écrit] " if dry_run else ""
        self.stdout.write(self.style.SUCCESS(
            f"{prefixe}{regles} réglé(s), {incomplets} encore incomplet(s), {erreurs} en erreur."
        ))
