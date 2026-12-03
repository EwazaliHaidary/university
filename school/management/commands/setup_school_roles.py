from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Create or synchronize school role permissions; existing users are unchanged."
    )

    def handle(self, *args, **options):
        roles = {
            "School Management": {
                "school.manage_school",
                "school.publish_results",
                "school.view_results",
                "school.change_attendance",
                "school.view_timetableentry",
                "teacher.link_teacher_account",
                "auth.add_user",
                "auth.view_user",
                "Finance.change_fee",
                "Finance.change_paingfee",
                "Finance.change_teachersalaries",
            },
            "Academic Staff": {
                "school.manage_school",
                "school.view_results",
                "school.change_attendance",
                "school.view_timetableentry",
            },
            "Teachers": {"school.enter_grades"},
            "Finance Staff": set(),
        }
        for permission in Permission.objects.select_related("content_type"):
            app = permission.content_type.app_label
            label = f"{app}.{permission.codename}"
            immutable_finance = permission.codename in {
                "change_fee",
                "change_paingfee",
                "change_teachersalaries",
                "delete_fee",
                "delete_paingfee",
                "delete_teachersalaries",
            }
            if (
                app in {"students", "teacher", "Employee", "Finance"}
                and not permission.codename.startswith("delete_")
                and not immutable_finance
            ):
                roles["School Management"].add(label)
            if (
                app in {"students", "teacher"}
                and not permission.codename.startswith("delete_")
                and label != "teacher.link_teacher_account"
            ):
                roles["Academic Staff"].add(label)
            if (
                app == "Finance"
                and not permission.codename.startswith("delete_")
                and not immutable_finance
            ):
                roles["Finance Staff"].add(label)
        permissions = {
            f"{p.content_type.app_label}.{p.codename}": p
            for p in Permission.objects.select_related("content_type")
        }
        for name, labels in roles.items():
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.set(
                [permissions[label] for label in labels if label in permissions]
            )
            self.stdout.write(self.style.SUCCESS(name))
