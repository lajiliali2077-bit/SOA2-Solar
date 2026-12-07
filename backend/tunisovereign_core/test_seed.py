"""Tests de la commande seed_solarsouk (Rôle 1) : données de référence et comptes de test."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from tunisovereign_core.models import CooperativeUnit, Feeder, ResourceNodePlot, StakeholderUser, Tariff

Role = StakeholderUser.Role


def seed():
    call_command("seed_solarsouk", stdout=StringIO())


class SeedTests(TestCase):
    def test_reference_data(self):
        seed()
        self.assertEqual(Feeder.objects.count(), 4)
        self.assertEqual(CooperativeUnit.objects.count(), 4)
        self.assertEqual(Tariff.objects.count(), 3)
        self.assertEqual(ResourceNodePlot.objects.count(), 10)
        self.assertEqual(StakeholderUser.objects.count(), 7)

    def test_is_idempotent(self):
        seed()
        seed()
        self.assertEqual(ResourceNodePlot.objects.count(), 10)
        self.assertEqual(StakeholderUser.objects.count(), 7)

    def test_only_admin_national_is_staff(self):
        seed()
        staff = set(StakeholderUser.objects.filter(is_staff=True).values_list("username", flat=True))
        self.assertEqual(staff, {"admin_national"})
        self.assertTrue(StakeholderUser.objects.get(username="admin_national").is_superuser)

    def test_existing_accounts_are_repaired_but_keep_their_password(self):
        seed()
        user = StakeholderUser.objects.get(username="auditeur_tozeur")
        user.is_staff = True
        user.role = Role.COOP_MEMBER
        user.set_password("mot-de-passe-perso")
        user.save()

        seed()
        user.refresh_from_db()
        self.assertFalse(user.is_staff)
        self.assertEqual(user.role, Role.REGIONAL_AUDITOR)
        self.assertTrue(user.check_password("mot-de-passe-perso"))
