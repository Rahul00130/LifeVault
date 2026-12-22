"""Emergency review timing shared by input, approval and delivery."""

from datetime import timedelta

MIN_WAIT_SECONDS = 3600


def valid_window(grant, request):
    return (
        grant.wait_seconds >= MIN_WAIT_SECONDS
        and request.eligible_at >= request.created_at + timedelta(seconds=grant.wait_seconds)
    )
