from django.urls import path
from .views import Student_list,add_student, student_delete, studnet_update
student_delete

urlpatterns = [
    path("students/", Student_list, name = 'student_list'),
    path("student_add/",add_student, name = 'student_add'),
    path("student_update/<int:id>",studnet_update, name ='student_update'),
    path('student_delete/<int:pk>', student_delete, name = "student_delete"),
]
