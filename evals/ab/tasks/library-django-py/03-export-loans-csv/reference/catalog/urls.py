from catalog import views
from minidjango.urls import path

urlpatterns = [
    path("books/", views.book_list, name="book-list"),
    path("books/export/", views.book_export, name="book-export"),
    path("books/<int:pk>/", views.book_detail, name="book-detail"),
    path("members/", views.member_list, name="member-list"),
    path("members/export/", views.member_export, name="member-export"),
    path("members/<int:pk>/", views.member_detail, name="member-detail"),
    path("members/<int:pk>/loans/", views.member_loans, name="member-loans"),
    path("loans/", views.loan_list, name="loan-list"),
    path("loans/export/", views.loan_export, name="loan-export"),
    path("loans/<int:pk>/", views.loan_detail, name="loan-detail"),
    path("loans/<int:pk>/return/", views.loan_return, name="loan-return"),
    path("loans/<int:pk>/renew/", views.loan_renew, name="loan-renew"),
]
