from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.shortcuts import redirect, render

from .forms import SchoolUserForm


@login_required
@permission_required("auth.add_user", raise_exception=True)
def create_user(request):
    form = SchoolUserForm(request.POST or None, actor=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, "حساب کاربری ساخته شد.")
        return redirect("user_list" if request.user.has_perm("auth.view_user") else "create_user")
    return render(request, "create_user.html", {"form": form})


@login_required
@permission_required("auth.view_user", raise_exception=True)
def user_list(request):
    users = get_user_model().objects.prefetch_related("groups").order_by("username")
    return render(request, "users_list.html", {"users": users})
