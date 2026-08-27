from django.db import models

# Create your models here.
class Student(models.Model):
    name = models.CharField(max_length=100)
    father_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=100,blank=True)
    address = models.CharField(max_length=200, blank=True)
    fees = models.PositiveBigIntegerField()
    DOB = models.DateField(null=True, blank=True)
    enrollment_date = models.DateField(auto_now_add=True)
    
    class Meta:
        ordering = ['name']
        unique_together = ('name', 'father_name', 'last_name')

    def __str__(self):
        return self.name

    
