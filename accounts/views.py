from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required

# Create your views here.
@login_required
@permission_required('accounts.add_account',raise_exception=True)
def create_user(request):
    groups = Group.objects.all()

    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")
        email = request.POST.get("email")

        group_id = request.POST.get("group")
        if User.objects.filter(username = username).exists():
            messages.error(request,'this username is already existed please insert another username')
            return redirect('create_user')
        user = User.objects.create_user(
            username=username,
            password=password,
            first_name= first_name,
            last_name= last_name,
            email= email
        )

        group = Group.objects.get(id = group_id)
        user.groups.add(group)
        messages.success(request,f"you have added successfully the {username} user ")
        if user:
            return redirect("user_list") 
    

    return render(request, 'create_user.html' ,context={"groups":groups } )



# list of users in this section or view
@login_required
@permission_required('accounts.view_account',raise_exception=True)
def user_list(request):
    users = User.objects.all()
    context = {
        "users":users
    }
    return render(request, 'users_list.html',context)