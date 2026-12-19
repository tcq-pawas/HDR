def customer_notifications_processor(request):
    """Expose persisted notifications targeted to the customer in the header bell."""
    if not request.user.is_authenticated:
        return {}

    try:
        from django.db.models import Q
        from Apps.Administration.models import Notification

        customer_groups = request.user.groups.all()
        notification_queryset = Notification.objects.filter(
            Q(target_users=request.user)
            | Q(target_groups__in=customer_groups)
            | Q(is_global=True),
            is_active=True,
        ).distinct().order_by('-created_at')
        notification_count = notification_queryset.count()
        notifications = list(notification_queryset[:5])

        # Show recent inquiry activity for customers who already have inquiries
        # from before customer-targeted notifications were introduced.
        if not notifications:
            from Apps.PublicPage.models import PropertyInquiry
            recent_inquiries = PropertyInquiry.objects.filter(customer=request.user)
            notifications = list(
                recent_inquiries
                .select_related('related_property')
                .order_by('-created_at')[:5]
        )
            notification_count = recent_inquiries.count()
    except Exception:
        notifications = []
        notification_count = 0

    return {
        'customer_recent_notifications': notifications,
        'customer_notification_count': notification_count,
    }
