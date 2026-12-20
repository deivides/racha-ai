'''Admin registration for debugging via createsuperuser (no admin routes in v1).'''
from django.contrib import admin

from core.models import Expense, Group, Member, Payment


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'token', 'created_at')


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'group', 'pix_key', 'created_at')
    list_filter = ('group',)
    search_fields = ('name',)


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('id', 'description', 'amount_cents', 'group', 'paid_by', 'created_at')
    list_filter = ('group',)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'from_member', 'to_member', 'amount_cents', 'group', 'created_at')
    list_filter = ('group',)
