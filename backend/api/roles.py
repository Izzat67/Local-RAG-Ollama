from enum import StrEnum

from django.conf import settings


class Role(StrEnum):
    ADMIN = "admin"
    USER = "user"


def role_for(groups):
    return Role.ADMIN if settings.ADMIN_GROUPS.intersection(groups) else Role.USER
