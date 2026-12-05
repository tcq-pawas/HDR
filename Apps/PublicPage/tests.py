from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from Apps.Agent.models import AgentProfile
from .models import ContactInquiry


class ContactFormTests(TestCase):
    def test_contact_accepts_10_digit_phone(self):
        response = self.client.post(reverse('public:contact'), {
            'full_name': 'Test User',
            'phone_number': '9876543210',
            'email': 'test@example.com',
            'budget': 'below_5lakh',
            'message': 'Interested in farmland',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(ContactInquiry.objects.filter(phone='9876543210').exists())

    def test_contact_rejects_invalid_phone(self):
        for bad_phone in ['986456464545645655', '12345', '98765abcde']:
            response = self.client.post(reverse('public:contact'), {
                'full_name': 'Bad Phone User',
                'phone_number': bad_phone,
                'email': 'bad@example.com',
                'budget': 'below_5lakh',
                'message': 'Testing invalid phone',
            })
            self.assertEqual(response.status_code, 302)
            self.assertFalse(ContactInquiry.objects.filter(phone=bad_phone).exists())


class AgentProfileContactButtonsTests(TestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(username='viewer1', password='password123')
        self.agent_user = User.objects.create_user(username='agent_pub', password='password123')
        self.agent_profile = AgentProfile.objects.create(user=self.agent_user, phone='9988776655')

    def test_agent_profile_contact_buttons_require_login(self):
        url = reverse('public:agent_profile', args=[self.agent_profile.pk])

        # Anonymous user sees login redirect links without tel:/wa.me links
        anon_resp = self.client.get(url)
        self.assertEqual(anon_resp.status_code, 200)
        self.assertContains(anon_resp, 'title="Login to call agent"')
        self.assertNotContains(anon_resp, 'tel:9988776655')
        self.assertNotContains(anon_resp, 'wa.me/9988776655')

        # Logged-in user sees active tel:/wa.me links
        self.client.login(username='viewer1', password='password123')
        auth_resp = self.client.get(url)
        self.assertEqual(auth_resp.status_code, 200)
        self.assertNotContains(auth_resp, 'title="Login to call agent"')
        self.assertContains(auth_resp, 'tel:9988776655')
        self.assertContains(auth_resp, 'wa.me/9988776655')


class AgentDirectorySortTests(TestCase):
    def setUp(self):
        self.low_experience_user = User.objects.create_user(username='agent_low_exp')
        self.high_experience_user = User.objects.create_user(username='agent_high_exp')
        self.middle_experience_user = User.objects.create_user(username='agent_mid_exp')
        self.low_experience = AgentProfile.objects.create(
            user=self.low_experience_user, experience_years=2
        )
        self.high_experience = AgentProfile.objects.create(
            user=self.high_experience_user, experience_years=15
        )
        self.middle_experience = AgentProfile.objects.create(
            user=self.middle_experience_user, experience_years=8
        )

    def test_experience_sort_orders_agents_high_to_low(self):
        response = self.client.get(
            reverse('public:agents'), {'sort_by': 'experience_high'}
        )

        self.assertEqual(response.status_code, 200)
        agents = list(response.context['page_obj'].object_list)
        self.assertEqual(
            agents[:3],
            [self.high_experience, self.middle_experience, self.low_experience],
        )
        self.assertContains(response, 'value="experience_high" selected')
