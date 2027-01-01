from .models import Message


def unread_messages_count(request):
    """Provide the logged-in user's unread message count to all templates."""
    if not request.user.is_authenticated:
        return {'unread_messages_count': 0}

    provider = getattr(request.user, 'provider_profile', None)
    if provider is not None:
        count = (
            Message.objects.filter(conversation__provider=provider, is_read=False)
            .exclude(sender=request.user)
            .count()
        )
    else:
        count = (
            Message.objects.filter(conversation__customer=request.user, is_read=False)
            .exclude(sender=request.user)
            .count()
        )
    return {'unread_messages_count': count}
