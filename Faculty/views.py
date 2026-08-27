from django.shortcuts import render,redirect,get_object_or_404
from .models import Faculty, Departments
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from .forms import FacultyForm
from django.contrib import messages

# Create your views here.

# list of faculty
@permission_required("Faculty.view_faculty",raise_exception=True)
@login_required
def Faculty_list(request):
    search = request.GET.get('search','')
    faculties = Faculty.objects.all().order_by('-id')
    if search:
        faculties = faculties.filter(
            Q(name__icontains = search)|
            Q(code__icontains = search)|
            Q(Dean__name__icontains = search)
        )

    pagination = Paginator(faculties,5)
    page_number= request.GET.get("page")
    page_obj = pagination.get_page(page_number)



    context = {
        'search':search,
        'page_obj':page_obj
    }
    return render(request, 'faculty/faculty_list.html',context)

# view for adding new faculty 
@login_required
@permission_required('Faculty.add_faculty',raise_exception=True)
def Faculty_add(request):
    if request.method == "POST":
        form = FacultyForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'شما موفقانه یک دانشکده جدید اضافه کردید')
            return redirect('faculty_list')
    form = FacultyForm(request.POST)
    context = {
        'form':form
    }
    return render(request, 'faculty/faculty_add.html',context)


#  view for updating 
@login_required
@permission_required("Faculty.change_faculty",raise_exception=True)
def faculty_update(request,id):
    faculty = get_object_or_404(Faculty, id = id)
    if request.method == 'POST':
        form = FacultyForm(request.POST, instance = faculty)
        if form.is_valid():
            form.save()
            messages.success(request,"ویرایش موفقانه انجام شد!")
            return redirect("faculty_list")
    else:
        form = FacultyForm(instance =faculty)
    context = {
        'form':form
    }
    return render(request,'faculty/faculty_update.html',context)


#  view for deleting 
@login_required
@permission_required("Faculty.delete_faculty", raise_exception=True)
def Faculty_delete(request,id):
    faculty = get_object_or_404(Faculty, id =id)
    if request.method =="POST":
        faculty.delete()
        messages.success(request,'موفقانه حذف شد')
        return redirect('faculty_list')
    context ={
        'faculty':faculty
    }
    return render(request, 'faculty/faculty_delete.html',context)