from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    ADMIN = "admin", "Administrator"
    USER = "user", "Standard User"


class User(AbstractUser):
    """Custom user model so the role lives directly on auth.User.

    Password hashing is handled entirely by Django's built-in
    `AbstractUser` / `set_password()` machinery (PBKDF2 by default), so no
    passwords are ever stored or compared in plain text.
    """

    role = models.CharField(max_length=16, choices=Role.choices, default=Role.USER)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_admin_role(self) -> bool:
        return self.role == Role.ADMIN or self.is_superuser

    def __str__(self) -> str:
        return self.username
