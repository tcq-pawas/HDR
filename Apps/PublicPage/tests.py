from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from Apps.Agent.models import AgentProfile
from Apps.Customer.models import SavedProperty
from .models import Property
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


class PublicHomePropertyCardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='home_buyer', password='password123')
        self.property = Property.objects.create(
            title='Home Farmland',
            price=5000000,
            location='Farm District',
            property_type='sale',
            category='Agricultural Land',
            status='approved',
            total_area=5,
            area_unit='acre',
        )

    def test_latest_property_card_shows_fixed_wishlist_and_share_icons(self):
        response = self.client.get(reverse('public:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="property-card-actions"')
        self.assertContains(response, 'class="share-btn home-property-action"')
        self.assertContains(response, 'flex: 0 0 32px !important;', html=False)
        self.assertContains(response, '5 Acre')
        self.assertNotContains(response, 'None sqft')

    def test_saved_home_property_shows_remove_wishlist_action(self):
        self.client.login(username='home_buyer', password='password123')
        SavedProperty.objects.create(customer=self.user, property=self.property)

        response = self.client.get(reverse('public:home'))

        self.assertContains(
            response,
            reverse('buy:remove_saved_property', args=[self.property.pk]),
        )
        self.assertContains(response, 'Remove from Wishlist')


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
        self.high_experience_user = User.objects.create_user(
            username='agent_high_exp', first_name='Jordan'
        )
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

    def test_agent_search_matches_username(self):
        response = self.client.get(
            reverse('public:agents'), {'search': 'agent_high_exp'}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['page_obj'].object_list),
            [self.high_experience],
        )

    def test_agent_search_does_not_match_display_name(self):
        response = self.client.get(
            reverse('public:agents'), {'search': 'Jordan'}
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(self.high_experience, response.context['page_obj'].object_list)

    def test_replaying_review_submission_does_not_create_duplicate(self):
        from Apps.Agent.models import AgentReview

        profile_response = self.client.get(
            reverse('public:agent_profile', args=[self.high_experience.pk])
        )
        submission_token = profile_response.context['review_submission_token']
        review_data = {
            'reviewer_name': 'Repeat Reviewer',
            'reviewer_email': 'repeat@example.com',
            'rating': '5',
            'review_text': 'Excellent service',
            'submission_token': str(submission_token),
        }
        refreshed_profile_response = self.client.get(
            reverse('public:agent_profile', args=[self.high_experience.pk])
        )
        review_data['submission_token'] = str(
            refreshed_profile_response.context['review_submission_token']
        )
        submit_url = reverse(
            'public:submit_agent_review', args=[self.high_experience.pk]
        )

        first_response = self.client.post(submit_url, review_data)
        replay_response = self.client.post(submit_url, review_data)

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(replay_response.status_code, 302)
        self.assertEqual(
            AgentReview.objects.filter(
                agent=self.high_experience,
                reviewer_name='Repeat Reviewer',
            ).count(),
            1,
        )

    def test_new_review_updates_agent_profile_and_directory_rating(self):
        from Apps.Agent.models import AgentReview

        AgentReview.objects.create(
            agent=self.high_experience,
            reviewer_name='Existing Reviewer',
            rating=4,
            review_text='Good service',
        )
        review_response = self.client.post(
            reverse('public:submit_agent_review', args=[self.high_experience.pk]),
            {
                'reviewer_name': 'New Reviewer',
                'rating': '2',
                'review_text': 'Needs improvement',
            },
        )
        self.assertRedirects(
            review_response,
            reverse('public:agent_profile', args=[self.high_experience.pk]),
        )

        profile_response = self.client.get(
            reverse('public:agent_profile', args=[self.high_experience.pk])
        )
        directory_response = self.client.get(reverse('public:agents'))

        self.assertContains(profile_response, '<span class="rating-value">3.0</span>', html=True)
        self.assertContains(profile_response, '(2 Reviews)')
        self.assertContains(directory_response, '<span style="font-size: 12px !important;">3.0</span>', html=True)
        self.assertContains(directory_response, '<span class="rating-count">(2)</span>', html=True)
        self.assertEqual(directory_response['Cache-Control'], 'max-age=0, no-cache, no-store, must-revalidate, private')
