from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group


class SchoolUserForm(UserCreationForm):
    DELEGATED_GROUPS = ("Teachers", "Academic Staff", "Finance Staff")
    group = forms.ModelChoiceField(
        label="نقش", queryset=Group.objects.none(), required=False
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "first_name", "last_name", "email")
        labels = {
            "username": "نام کاربری",
            "first_name": "نام",
            "last_name": "تخلص",
            "email": "ایمیل",
        }

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "رمز عبور"
        self.fields["password2"].label = "تکرار رمز عبور"
        if actor.is_superuser:
            self.fields["group"].queryset = Group.objects.order_by("name")
        elif actor.groups.filter(name="School Management").exists():
            self.fields["group"].queryset = Group.objects.filter(
                name__in=self.DELEGATED_GROUPS
            ).order_by("name")
        else:
            self.fields.pop("group")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def save(self, commit=True):
        user = super().save(commit=commit)
        group = self.cleaned_data.get("group")
        if commit and group:
            user.groups.add(group)
        return user
