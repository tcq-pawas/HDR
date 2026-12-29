from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from Apps.PublicPage.models import Property, PropertyInquiry
from Apps.Customer.models import SavedProperty

class BuyAppTests(TestCase):
    def setUp(self):
        # Create users
        self.user = User.objects.create_user(username='buyer1', password='password123')
        
        # Create approved & pending properties
        self.approved_prop = Property.objects.create(
            title="Approved Mansion",
            price=1200000,
            location="Beverly Hills",
            property_type="sale",
            category="Luxury",
            public_description="Beautiful luxury mansion",
            description="Luxury interior detailed description",
            bedrooms=6,
            bathrooms=5,
            area_sqft=8000,
            status='approved'
        )
        
        self.pending_prop = Property.objects.create(
            title="Pending Condo",
            price=250000,
            location="Chicago",
            property_type="rent",
            category="Apartments",
            public_description="Nice public condo",
            description="Detailed description",
            bedrooms=2,
            bathrooms=2,
            area_sqft=1200,
            status='pending'
        )
        
        self.client = Client()

    def test_property_search_shows_only_approved(self):
        response = self.client.get(reverse('buy:property_search'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Approved Mansion")
        self.assertNotContains(response, "Pending Condo")

    def test_property_search_filters(self):
        # Filter by location
        response = self.client.get(reverse('buy:property_search') + "?location=Beverly")
        self.assertContains(response, "Approved Mansion")
        
        # Filter by location with zero matches
        response = self.client.get(reverse('buy:property_search') + "?location=Texas")
        self.assertNotContains(response, "Approved Mansion")

    def test_property_search_pagination_preserves_location_filter(self):
        for number in range(15):
            Property.objects.create(
                title=f"Pagination Property {number}",
                price=900000,
                location="Beverly Hills",
                property_type="sale",
                category="Agricultural Land",
                status="approved",
            )

        first_page = self.client.get(reverse('buy:property_search'), {'location': 'Beverly'})
        filtered_properties = Property.objects.filter(
            location__icontains='Beverly',
            status='approved',
            is_active=True,
            show_to_public=True,
            is_admin_list=False,
        ).order_by('-created_at')
        expected_first_page = list(filtered_properties[:15])
        expected_second_page = list(filtered_properties[15:])
        self.assertEqual(list(first_page.context['properties']), expected_first_page)
        self.assertEqual(len(expected_first_page), 15)
        self.assertContains(first_page, 'aria-label="Property pages"')
        self.assertContains(first_page, 'aria-current="page">1</span>')
        self.assertContains(first_page, 'href="?location=Beverly&amp;page=2"')
        self.assertNotContains(first_page, 'infinite-sentinel')

        second_page = self.client.get(
            reverse('buy:property_search'), {'location': 'Beverly', 'page': 2}
        )
        self.assertEqual(list(second_page.context['properties']), expected_second_page)
        self.assertEqual(len(expected_second_page), 1)
        self.assertContains(second_page, 'aria-current="page">2</span>')
        self.assertContains(second_page, 'href="?location=Beverly&amp;page=1"')

        single_page = self.client.get(
            reverse('buy:property_search'), {'q': 'Pagination Property 14'}
        )
        self.assertNotContains(single_page, 'aria-label="Property pages"')

    def test_price_filter_uses_non_overlapping_ranges_for_farmland(self):
        under_ten_lac = Property.objects.create(
            title="Affordable Farmland",
            price=999999,
            location="Farm District",
            property_type="sale",
            category="Managed Farmland",
            public_description="Affordable farmland",
            description="Farmland listing",
            status="approved",
        )
        ten_lac = Property.objects.create(
            title="Ten Lac Farmland",
            price=1000000,
            location="Farm District",
            property_type="sale",
            category="Agricultural Land",
            public_description="Ten lac farmland",
            description="Farmland listing",
            status="approved",
        )
        over_ten_crore = Property.objects.create(
            title="Premium Farmland",
            price=100000001,
            location="Farm District",
            property_type="sale",
            category="Investment Farmland",
            public_description="Premium farmland",
            description="Farmland listing",
            status="approved",
        )

        under_response = self.client.get(
            reverse('buy:property_search'), {'price_range': 'under_10_lac'}
        )
        ten_response = self.client.get(
            reverse('buy:property_search'), {'price_range': '10_50_lac'}
        )
        above_response = self.client.get(
            reverse('buy:property_search'), {'price_range': 'above_10cr'}
        )

        self.assertIn(under_ten_lac, under_response.context['properties'])
        self.assertNotIn(ten_lac, under_response.context['properties'])
        self.assertIn(ten_lac, ten_response.context['properties'])
        self.assertNotIn(under_ten_lac, ten_response.context['properties'])
        self.assertIn(over_ten_crore, above_response.context['properties'])

    def test_property_card_displays_farmland_area_and_unit(self):
        farmland = Property.objects.create(
            title="Five Acre Farmland",
            price=5000000,
            location="Farm District",
            property_type="sale",
            category="Managed Farmland",
            public_description="Five acre farmland",
            description="Farmland listing",
            total_area=5,
            area_unit="acre",
            status="approved",
        )

        response = self.client.get(reverse('buy:property_search'))

        self.assertContains(response, "5 Acre")
        self.assertNotContains(response, "None sqft")

    def test_wishlist_button_reflects_saved_state_and_returns_to_search(self):
        self.client.login(username='buyer1', password='password123')
        search_url = reverse('buy:property_search') + '?location=Beverly'

        response = self.client.get(search_url)
        self.assertContains(response, reverse('buy:save_property', args=[self.approved_prop.pk]))
        self.assertContains(response, 'Add to Wishlist')

        saved_response = self.client.post(
            reverse('buy:save_property', args=[self.approved_prop.pk]),
            {'next': search_url},
        )
        self.assertRedirects(saved_response, search_url)
        response = self.client.get(search_url)
        self.assertContains(response, reverse('buy:remove_saved_property', args=[self.approved_prop.pk]))
        self.assertContains(response, 'Remove from Wishlist')

        removed_response = self.client.post(
            reverse('buy:remove_saved_property', args=[self.approved_prop.pk]),
            {'next': search_url},
        )
        self.assertRedirects(removed_response, search_url)
        self.assertFalse(
            SavedProperty.objects.filter(customer=self.user, property=self.approved_prop).exists()
        )

    def test_anonymous_wishlist_link_opens_login_page(self):
        response = self.client.get(reverse('buy:property_search'))

        self.assertContains(
            response,
            'grid-template-columns: repeat(2, minmax(0, 1fr));',
            html=False,
        )
        self.assertContains(
            response,
            f'href="{reverse("auth:login")}?next=/buy/"',
            html=False,
        )
        self.assertContains(
            response,
            'class="property-card-actions"',
            html=False,
        )
        self.assertContains(response, 'flex: 0 0 34px;', html=False)
        login_response = self.client.get(reverse('auth:login'))
        self.assertEqual(login_response.status_code, 200)

    def test_share_button_has_property_specific_url(self):
        response = self.client.get(reverse('buy:property_search'))

        self.assertContains(
            response,
            f'data-property-url="{reverse("buy:property_detail", args=[self.approved_prop.pk])}"',
        )
        self.assertContains(response, 'class="property-card-buttons"')
        self.assertContains(response, 'class="share-btn"')

    def test_save_and_unsave_property(self):
        self.client.login(username='buyer1', password='password123')
        
        # Save property
        response = self.client.post(reverse('buy:save_property', args=[self.approved_prop.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(SavedProperty.objects.filter(customer=self.user, property=self.approved_prop).exists())
        
        # Unsave property
        response = self.client.post(reverse('buy:remove_saved_property', args=[self.approved_prop.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(SavedProperty.objects.filter(customer=self.user, property=self.approved_prop).exists())

    def test_send_inquiry(self):
        response = self.client.post(reverse('buy:send_inquiry', args=[self.approved_prop.pk]), {
            'name': 'John Doe',
            'phone': '9876543210',
            'email': 'john@example.com',
            'message': 'Is this listing still available?'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            PropertyInquiry.objects.filter(
                related_property=self.approved_prop,
                email='john@example.com',
                phone_number='9876543210',
            ).exists()
        )

    def test_send_inquiry_rejects_invalid_phone(self):
        for bad_phone in ['986456464545645655', '12345', '98765abcde']:
            response = self.client.post(reverse('buy:send_inquiry', args=[self.approved_prop.pk]), {
                'name': 'Bad Phone',
                'phone': bad_phone,
                'email': 'bad@example.com',
                'message': 'Testing invalid phone'
            })
            self.assertEqual(response.status_code, 302)
            self.assertFalse(
                PropertyInquiry.objects.filter(related_property=self.approved_prop, email='bad@example.com').exists()
            )

    def test_contact_buttons_require_login(self):
        from Apps.Agent.models import AgentProfile
        seller = User.objects.create_user(username='seller1', password='password123')
        AgentProfile.objects.create(user=seller, phone='9988776655')
        self.approved_prop.seller = seller
        self.approved_prop.save()

        # Anonymous user sees login redirect links without tel:/wa.me links
        anon_resp = self.client.get(reverse('buy:property_detail', args=[self.approved_prop.pk]))
        self.assertEqual(anon_resp.status_code, 200)
        self.assertContains(anon_resp, 'title="Login to contact agent"')
        self.assertNotContains(anon_resp, 'tel:9988776655')
        self.assertNotContains(anon_resp, 'wa.me/9988776655')

        # Logged-in user sees active tel:/wa.me links
        self.client.login(username='buyer1', password='password123')
        auth_resp = self.client.get(reverse('buy:property_detail', args=[self.approved_prop.pk]))
        self.assertEqual(auth_resp.status_code, 200)
        self.assertNotContains(auth_resp, 'title="Login to contact agent"')
        self.assertContains(auth_resp, 'tel:9988776655')
        self.assertContains(auth_resp, 'wa.me/9988776655')

    def test_property_detail_map_uses_address_when_primary_location_is_blank(self):
        seller = User.objects.create_user(username='map_seller', password='password123')
        from Apps.Agent.models import AgentProfile
        AgentProfile.objects.create(user=seller)
        self.approved_prop.seller = seller
        self.approved_prop.location = ''
        self.approved_prop.city = 'Bengaluru'
        self.approved_prop.state = 'Karnataka'
        self.approved_prop.save()

        response = self.client.get(
            reverse('buy:property_detail', args=[self.approved_prop.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Bengaluru, Karnataka')
        self.assertContains(
            response,
            'https://maps.google.com/maps?q=Bengaluru%2C%20Karnataka&amp;output=embed',
        )
