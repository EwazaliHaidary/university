from django.db import models
from teacher.models import Teacher


# Create your models here.
class Faculty(models.Model):
    name = models.CharField(max_length=100, null=False, blank=False, unique=True)
    code = models.CharField(max_length=10, null=False, blank=False, unique=True)
    description = models.TextField(null=True, blank=True)
    Established_year = models.DateField(auto_now=False, auto_now_add=False)
    Dean = models.ForeignKey(Teacher, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} -- {self.code}"


class Departments(models.Model):
    name = models.CharField(max_length=100, null=False, blank=False, unique=True)
    code = models.CharField(max_length=100, null=False, blank=False, unique=True)
    faculty = models.ForeignKey(Faculty, on_delete=models.CASCADE)
    head_department = models.ForeignKey(
        Teacher, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateField(auto_now=False, auto_now_add=True)
    status = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} -- {self.code}"

    class Meta:
        unique_together = ("name", "code")
