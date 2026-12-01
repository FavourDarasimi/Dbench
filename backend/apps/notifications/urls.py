from django.urls import path

from .views import EventPollView, PusherAuthView

urlpatterns = [
    path("pusher/auth/", PusherAuthView.as_view(), name="pusher-auth"),
    path("events/", EventPollView.as_view(), name="event-poll"),
]
