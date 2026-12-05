import hashlib
import json

from django.db import migrations, models


def deduplicate_existing_reviews(apps, schema_editor):
    AgentReview = apps.get_model('Agent', 'AgentReview')
    database = schema_editor.connection.alias
    seen_fingerprints = set()

    reviews = AgentReview.objects.using(database).order_by(
        'agent_id', 'created_at', 'pk'
    )
    for review in reviews.iterator():
        normalized_review = [
            review.agent_id,
            review.reviewer_name.strip().casefold(),
            review.reviewer_email.strip().casefold(),
            review.reviewer_phone.strip(),
            review.rating,
            review.review_text.strip(),
        ]
        fingerprint_data = json.dumps(
            normalized_review, ensure_ascii=False, separators=(',', ':')
        )
        fingerprint = hashlib.sha256(fingerprint_data.encode('utf-8')).hexdigest()

        if fingerprint in seen_fingerprints:
            AgentReview.objects.using(database).filter(pk=review.pk).delete()
            continue

        seen_fingerprints.add(fingerprint)
        AgentReview.objects.using(database).filter(pk=review.pk).update(
            review_fingerprint=fingerprint
        )


class Migration(migrations.Migration):

    dependencies = [
        ('Agent', '0015_agentreview_submission_token'),
    ]

    operations = [
        migrations.AddField(
            model_name='agentreview',
            name='review_fingerprint',
            field=models.CharField(editable=False, max_length=64, null=True),
        ),
        migrations.RunPython(
            deduplicate_existing_reviews,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='agentreview',
            name='review_fingerprint',
            field=models.CharField(editable=False, max_length=64, unique=True),
        ),
    ]
