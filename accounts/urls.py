from django.urls import path
from . import views

urlpatterns = [
    path('create_user/', views.create_user, name="create_user"),
    path("user_list/",views.user_list, name="user_list"),
]
