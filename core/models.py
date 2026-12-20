'''Data models for the Racha Aí MVP. Money is always integer cents.'''
import secrets

from django.core.validators import MinValueValidator
from django.db import models


def _new_token():
    '''Per-instance URL-safe token (default must be a callable, not a fixed string).'''
    return secrets.token_urlsafe(8)


class Group(models.Model):
    name = models.CharField(max_length=80)
    token = models.CharField(
        max_length=24, unique=True, db_index=True, default=_new_token
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Member(models.Model):
    group = models.ForeignKey(
        Group, related_name='members', on_delete=models.CASCADE
    )
    name = models.CharField(max_length=80)
    pix_key = models.CharField(max_length=120, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name


class Expense(models.Model):
    group = models.ForeignKey(
        Group, related_name='expenses', on_delete=models.CASCADE
    )
    description = models.CharField(max_length=200)
    amount_cents = models.BigIntegerField(validators=[MinValueValidator(1)])
    paid_by = models.ForeignKey(
        Member, related_name='expenses_paid', on_delete=models.CASCADE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.description} ({self.amount_cents} cents)'


class Payment(models.Model):
    group = models.ForeignKey(
        Group, related_name='payments', on_delete=models.CASCADE
    )
    from_member = models.ForeignKey(
        Member, related_name='payments_made', on_delete=models.CASCADE
    )
    to_member = models.ForeignKey(
        Member, related_name='payments_received', on_delete=models.CASCADE
    )
    amount_cents = models.BigIntegerField(validators=[MinValueValidator(1)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.from_member_id} -> {self.to_member_id}: {self.amount_cents} cents'
