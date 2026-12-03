from django.db import models

class Employee(models.Model):
    name = models.CharField(max_length = 100, null = False , blank = False)
    last_name = models.CharField(max_length = 100, null = False , blank = False)
    old_address= models.CharField(max_length = 100, null = False , blank = False)
    current_address = models.CharField(max_length = 100, null = False , blank = False)
    DOB = models.DateField(null = False , blank = False)
    phone = models.CharField(max_length = 10, null = False , blank = False, unique= True)
    salary = models.PositiveIntegerField('معاش', default=0)
    email = models.EmailField(max_length = 100, null = True , blank = True, unique= True)
    photo = models.ImageField(upload_to='employee_images/',null= True, blank = True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField('فعال', default=True)

    def __str__(self):
        return f"{self.name} {self.last_name}"

    class Meta:
        ordering = ['-created_at']
        unique_together = ['name', 'last_name', 'phone']

