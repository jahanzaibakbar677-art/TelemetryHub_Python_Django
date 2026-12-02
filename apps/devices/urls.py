from rest_framework.routers import DefaultRouter

from .views import DeviceViewSet, ProjectViewSet

router = DefaultRouter()
router.register("projects", ProjectViewSet, basename="project")
router.register("", DeviceViewSet, basename="device")

urlpatterns = router.urls
