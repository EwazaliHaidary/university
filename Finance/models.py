from django.db import models
from teacher.models import Teacher
from Employee.models import Employee
from datetime import datetime
from students.models import Student
import jdatetime
current_year = jdatetime.date.today().year
# Create your models here.
class TeacherSalaries(models.Model):
    select_month = [
        ("حمل",'حمل'),
        ("ثور",'ثور'),
        ("جوزا",'جوزا'),
        ("سرطان",'سرطان'),
        ("اسد",'اسد'),
        ("سنبله",'سنبله'),
        ("میزان",'میزان'),
        ("عقرب",'عقرب'),
        ("قوس",'قوس'),
        ("جدی",'جدی'),
        ("دلو",'دلو'),
        ("حوت",'حوت'),
        
    ]
    year_choices = [
        (year,year)
        for year in range(current_year-1, current_year+6)
    ]
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE,  null= False)
    amount= models.DecimalField(max_digits=10,decimal_places=2, null= False, blank=False)
    month = models.CharField(max_length=20, choices =select_month,null= False, blank=False )
    year = models.IntegerField( choices = year_choices)
    pay_date = models.DateField(auto_now_add=True, auto_now=False)


    def __str__(self):
        return f"{self.teacher} {self.year}-{self.month}"

    class Meta:
        constraints =  [
            models.UniqueConstraint(fields = ['teacher','month','year'],
            name = 'unique_teacher_salary',
            violation_error_message = 'برای این استاد قبلا در این ماه و سال معاش ثبت شده است'

                )
        ] 
      

# class for paing fee from students
class fee(models.Model):
    select_month = [
            ("حمل",'حمل'),
            ("ثور",'ثور'),
            ("جوزا",'جوزا'),
            ("سرطان",'سرطان'),
            ("اسد",'اسد'),
            ("سنبله",'سنبله'),
            ("میزان",'میزان'),
            ("عقرب",'عقرب'),
            ("قوس",'قوس'),
            ("جدی",'جدی'),
            ("دلو",'دلو'),
            ("حوت",'حوت'),
            
        ]
    year_choices = [
            (year,year)
            for year in range(current_year-1, current_year+6)
        ]
    student = models.ForeignKey(Student,on_delete=models.DO_NOTHING)
    fees = models.PositiveIntegerField()
    month = models.CharField(max_length=20, choices=select_month, default="حمل")
    year = models.IntegerField(choices=year_choices, default=current_year)
    pay_date = models.DateTimeField()
    total_fee = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.student}  {self.student.last_name}"

    class Meta:
        unique_together = ("student","month", "year")
        


        # fee paing
class paingFee(models.Model):
    student_fee = models.ForeignKey(fee, on_delete=models.CASCADE,
                                    related_name="payments")
    amount = models.PositiveIntegerField()
    payment_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.amount}"