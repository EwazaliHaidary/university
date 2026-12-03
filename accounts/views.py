from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import SchoolUserForm


@login_required
@permission_required("auth.add_user", raise_exception=True)
def create_user(request):
    form = SchoolUserForm(request.POST or None, actor=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
        if user.groups.filter(name="Teachers").exists() and request.user.has_perms(
            ("teacher.add_teacher", "teacher.link_teacher_account")
        ):
            messages.success(
                request, "حساب استاد ساخته شد؛ اکنون پروفایل استاد را تکمیل کنید."
            )
            return redirect(f"{reverse('add_teacher')}?user={user.pk}")
        messages.success(request, "حساب کاربری ساخته شد.")
        return redirect(
            "user_list" if request.user.has_perm("auth.view_user") else "create_user"
        )
    return render(request, "create_user.html", {"form": form})


@login_required
@permission_required("auth.view_user", raise_exception=True)
def user_list(request):
    users = (
        get_user_model()
        .objects.prefetch_related("groups")
        .select_related("teacher_profile")
        .order_by("username")
    )
    for account in users:
        account.is_teacher_role = any(
            group.name == "Teachers" for group in account.groups.all()
        )
    return render(request, "users_list.html", {"users": users})
