from django.db import models

# Create your models here.
class Teacher(models.Model):
    name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    subject = models.CharField(max_length=100)
    address = models.CharField(max_length=255)
    current_address = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, unique=True)
    salary = models.PositiveIntegerField()  
    photo = models.ImageField(upload_to='teacher_photos/', blank=True, null=True) 

    def __str__(self):
        return self.name
    