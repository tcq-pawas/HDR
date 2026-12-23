from django.test import TestCase, Client
from django.contrib.auth.models import User
from Apps.Administration.auth_utils import assign_user_group
from Apps.Agent.models import AgentProfile
from Apps.PublicPage.models import Property
from .models import (
    SubscriptionPlan, PlanPricing, PlanFeature, SubscriptionPlanFeature,
    UserSubscription, PaymentTransaction, LedgerEntry,
)
from .utils import check_property_listing_eligibility, get_plan_listing_limit


class SubscriptionSecurityTests(TestCase):
    """Tests for subscription security and payment idempotency"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testagent',
            email='agent@example.com',
            password='password123'
        )
        assign_user_group(self.user, 'agent')
        self.agent_profile = AgentProfile.objects.create(
            user=self.user,
            phone='9876543210',
            verification_status='approved'
        )
        
        # Free Plan (Seed)
        self.free_plan = SubscriptionPlan.objects.create(
            name='Seed',
            slug='seed',
            is_active=True
        )
        self.free_pricing = PlanPricing.objects.create(
            plan=self.free_plan,
            billing_cycle='12M',
            price=0.00,
            cashfree_plan_id=''
        )

        # Paid Plan (Harvest)
        self.paid_plan = SubscriptionPlan.objects.create(
            name='Harvest',
            slug='harvest',
            is_active=True
        )
        self.paid_pricing = PlanPricing.objects.create(
            plan=self.paid_plan,
            billing_cycle='1M',
            price=499.00,
            cashfree_plan_id='HARVEST_1M'
        )

    def test_free_checkout_activates_free_plan(self):
        from django.urls import reverse
        self.client.login(username='testagent', password='password123')
        url = reverse('subscriptions:checkout-free', kwargs={'plan_id': self.free_plan.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        sub = UserSubscription.objects.get(user=self.user)
        self.assertEqual(sub.plan, self.free_plan)
        self.assertEqual(sub.status, 'active')

    def test_free_checkout_blocks_paid_plan(self):
        from django.urls import reverse
        self.client.login(username='testagent', password='password123')
        # Attempting to bypass paid plan via free checkout route
        free_url = reverse('subscriptions:checkout-free', kwargs={'plan_id': self.paid_plan.id})
        response = self.client.get(free_url)
        # Should block and redirect to paid checkout
        self.assertEqual(response.status_code, 302)
        paid_url = reverse('subscriptions:checkout-paid', kwargs={'plan_id': self.paid_plan.id})
        self.assertIn(paid_url, response.url)

    def test_ledger_creation_idempotency(self):
        # Create transaction
        tx = PaymentTransaction.objects.create(
            user=self.user,
            order_id='ORDER_TEST_123',
            amount=499.00,
            status='PENDING'
        )
        sub = UserSubscription.objects.create(
            user=self.user,
            plan=self.paid_plan,
            pricing=self.paid_pricing,
            status='active'
        )
        tx.subscription = sub
        tx.save()

        from .views import _create_ledger_entries_for_subscription

        # First call
        _create_ledger_entries_for_subscription(self.user, tx)
        initial_count = LedgerEntry.objects.filter(payment_transaction=tx).count()
        self.assertEqual(initial_count, 2)  # 1 Credit, 1 Debit

        # Duplicate call (simulating page refresh)
        _create_ledger_entries_for_subscription(self.user, tx)
        final_count = LedgerEntry.objects.filter(payment_transaction=tx).count()
        self.assertEqual(final_count, 2)  # Must remain 2, no duplicates!


class ActiveListingLimitTests(TestCase):
    """The 'Active Listing(s)' plan feature is the only listing-limit source."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='limited_agent', password='password123'
        )
        assign_user_group(self.user, 'agent')
        AgentProfile.objects.create(
            user=self.user, phone='9000000001', verification_status='approved'
        )
        self.plan = SubscriptionPlan.objects.create(
            name='Limited', slug='limited', is_active=True, property_limit=10
        )
        # Migration 0009 seeds this master feature; reuse it if present.
        self.active_feature, _ = PlanFeature.objects.get_or_create(
            name='Active Listings',
            defaults={'is_active': True, 'display_order': 1},
        )
        # Decoy: a "Property Listing" feature that must never affect limits.
        self.property_feature = PlanFeature.objects.create(
            name='Property Listing', is_active=True, display_order=2
        )
        SubscriptionPlanFeature.objects.create(
            plan=self.plan, feature=self.property_feature,
            feature_value='1', is_available=True,
        )
        self.subscription = UserSubscription.objects.create(
            user=self.user, plan=self.plan, status='active'
        )

    def _set_active_listing_value(self, value):
        SubscriptionPlanFeature.objects.update_or_create(
            plan=self.plan, feature=self.active_feature,
            defaults={'feature_value': value, 'is_available': True},
        )

    def _check(self):
        """Run the eligibility check against a freshly fetched subscription."""
        sub = (
            UserSubscription.objects
            .select_related('plan')
            .get(user=self.user)
        )
        return check_property_listing_eligibility(self.user, subscription=sub)

    def _add_property(self, title):
        return Property.objects.create(
            title=title, price=100000, location='Testville',
            public_description='Public desc', description='Full desc',
            seller=self.user,
        )

    def test_active_listing_feature_controls_limit(self):
        self._set_active_listing_value('2')
        self._add_property('One')
        check = self._check()
        self.assertTrue(check.allowed)
        self.assertEqual(check.used, 1)
        self.assertEqual(check.limit, 2)
        self.assertEqual(check.remaining, 1)

        self._add_property('Two')
        check = self._check()
        self.assertFalse(check.allowed)
        self.assertEqual(check.used, 2)
        self.assertIn('active listing limit', check.message.lower())
        self.assertIn('upgrade your plan', check.message.lower())

    def test_property_listing_feature_is_ignored(self):
        # Active Listing allows 3, "Property Listing" says 1 — limit stays 3.
        self._set_active_listing_value('3')
        for i in range(2):
            self._add_property(f'Prop {i}')
        check = self._check()
        self.assertTrue(check.allowed)
        self.assertEqual(check.limit, 3)

    def test_feature_value_overrides_legacy_property_limit(self):
        # property_limit=10 on the plan, but Active Listing says 1.
        self.plan.property_limit = 10
        self.plan.save()
        self._set_active_listing_value('1')
        self._add_property('Only One')
        check = self._check()
        self.assertFalse(check.allowed)
        self.assertEqual(check.limit, 1)

    def test_unlimited_values(self):
        for unlimited_value in ('Unlimited', '0', 'unlimited listings'):
            with self.subTest(value=unlimited_value):
                self._set_active_listing_value(unlimited_value)
                for i in range(12):
                    self._add_property(f'{unlimited_value}-{i}')
                check = self._check()
                self.assertTrue(check.allowed)
                self.assertTrue(check.unlimited)
                Property.objects.filter(seller=self.user).delete()

    def test_no_subscription_denied(self):
        self.subscription.delete()
        fresh_user = User.objects.get(pk=self.user.pk)
        check = check_property_listing_eligibility(fresh_user)
        self.assertFalse(check.allowed)
        self.assertTrue(check.redirect_to_plans)

    def test_expired_subscription_denied(self):
        self.subscription.status = 'expired'
        self.subscription.save()
        check = self._check()
        self.assertFalse(check.allowed)
        self.assertTrue(check.redirect_to_plans)

    def test_inactive_plan_denied(self):
        self.plan.is_active = False
        self.plan.save()
        check = self._check()
        self.assertFalse(check.allowed)

    def test_fallback_to_property_limit_without_feature(self):
        # Plan with no Active Listing row falls back to legacy property_limit.
        plan = SubscriptionPlan.objects.create(
            name='Legacy', slug='legacy-plan', is_active=True, property_limit=1
        )
        UserSubscription.objects.filter(user=self.user).update(plan=plan)
        limit = get_plan_listing_limit(plan)
        self.assertFalse(limit.configured)
        self.assertEqual(limit.limit, 1)
        self._add_property('One')
        check = self._check()
        self.assertFalse(check.allowed)

    def test_singular_active_listing_name_accepted(self):
        self.active_feature.name = 'Active Listing'
        self.active_feature.save()
        self._set_active_listing_value('4')
        limit = get_plan_listing_limit(self.plan)
        self.assertTrue(limit.configured)
        self.assertEqual(limit.limit, 4)

