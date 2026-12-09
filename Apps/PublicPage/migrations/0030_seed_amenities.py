from django.db import migrations


AMENITIES = [
    ('road_connectivity', 'Road Connectivity', 'bi-signpost-2', 1),
    ('water_availability', 'Water Availability', 'bi-droplet-fill', 2),
    ('electricity_available', 'Electricity Available', 'bi-lightning-charge', 3),
    ('boundary_wall_fencing', 'Boundary Wall / Fencing', 'bi-bricks', 4),
    ('fertile_soil', 'Fertile Soil', 'bi-flower1', 5),
    ('peaceful_location', 'Peaceful Location', 'bi-tree', 6),
    ('suitable_for_crops', 'Suitable for Crops', 'bi-basket', 7),
    ('high_appreciation_potential', 'High Appreciation Potential', 'bi-graph-up-arrow', 8),
    ('legal_documents_available', 'Legal Documents Available', 'bi-file-earmark-text', 9),
    ('clear_title', 'Clear Title', 'bi-patch-check', 10),
    ('nearby_market', 'Nearby Market', 'bi-shop', 11),
    ('nearby_school', 'Nearby School', 'bi-mortarboard', 12),
    ('nearby_hospital', 'Nearby Hospital', 'bi-hospital', 13),
    ('nearby_transport', 'Nearby Transport', 'bi-bus-front', 14),
    ('irrigation_facility', 'Irrigation Facility', 'bi-water', 15),
]


def seed_amenities(apps, schema_editor):
    Amenity = apps.get_model('PublicPage', 'Amenity')
    for name, _label, _icon, position in AMENITIES:
        Amenity.objects.get_or_create(name=name, defaults={'position': position})


def unseed_amenities(apps, schema_editor):
    Amenity = apps.get_model('PublicPage', 'Amenity')
    Amenity.objects.filter(name__in=[a[0] for a in AMENITIES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('PublicPage', '0029_amenity_property_fertility_status_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_amenities, unseed_amenities),
    ]
