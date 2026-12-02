from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    AlertListView,
    AlertRuleViewSet,
    DeviceAggregateView,
    DeviceCompareView,
    DeviceSummaryView,
)

router = DefaultRouter()
router.register("alert-rules", AlertRuleViewSet, basename="alert-rule")

urlpatterns = [
    path("devices/<int:device_id>/summary/", DeviceSummaryView.as_view(), name="device-summary"),
    path("devices/<int:device_id>/aggregate/", DeviceAggregateView.as_view(), name="device-aggregate"),
    path("compare/", DeviceCompareView.as_view(), name="device-compare"),
    path("alerts/", AlertListView.as_view(), name="alert-list"),
    *router.urls,
]
