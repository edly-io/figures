"""Provides permissions for Figures views

"""
from __future__ import absolute_import
from rest_framework.permissions import BasePermission

from django.conf import settings
import django.contrib.sites.shortcuts
from django.conf import settings

try:
    from organizations.models import UserOrganizationMapping
except ImportError:
    pass

from eox_tenant.auth import TenantAwareAuthBackend
import figures.helpers
import figures.sites


def is_active_staff_or_superuser(request):
    """
    Standalone mode authorization check
    """
    return request.user and request.user.is_active and (
        request.user.is_staff or request.user.is_superuser)


def has_insights_access(request):
    """
    Validate request User has Insights access.
    """
    return request.user.is_active and request.user.edly_multisite_user.filter(
        tenant__tenant_config__external_key=settings.EDNX_TENANT_KEY,
        groups__name__in=[
            settings.EDLY_INSIGHTS_GROUP,
            settings.EDLY_PANEL_ADMIN_USERS_GROUP
        ]
    ).exists()


def edly_panel_user_has_edly_org_access(request):
    """
    Check if requesting user is an Edly panel user.
    """
    return request.user.edly_multisite_user.filter(
        tenant__tenant_config__external_key=settings.EDNX_TENANT_KEY,
        groups__name__in=[
            settings.EDLY_PANEL_ADMIN_USERS_GROUP,
            settings.EDLY_PANEL_USERS_GROUP,
        ]
    ).exists()


def is_site_admin_user(request):
    """
    Determines if the requesting user has access to site admin data

    * If Figures is running in standalone mode, then the user needs to be staff
      or superuser.
    * If figures is running in multisite mode, then the user needs to belong to
      an organizations mapped to the specified site and have `is_amc_admin` set
      to `True`

    ## What this function does

    1. Get the current site (matching the request)
    2. Get the orgs for the site. We assume only one org
    3. Get the user org mappings for the orgs and user in the request
    4. Check the uom record if user is admin and active
    """
    if figures.helpers.is_multisite():
        if request.user.is_active:
            has_permission = is_active_staff_or_superuser(request) or edly_panel_user_has_edly_org_access(request)
        else:
            has_permission = False
    else:
        has_permission = is_active_staff_or_superuser(request)
    return has_permission


def is_staff_user_on_default_site(request):
    """Allow access to only global staff or superusers accessing the default site
    """
    default_site = figures.sites.default_site()
    if default_site and is_active_staff_or_superuser(request):
        current_site = django.contrib.sites.shortcuts.get_current_site(request)
        return current_site == default_site
    return False


class IsSiteAdminUser(BasePermission):
    """
    Allow access to only site admins if in multisite mode or staff or superuser
    if in standalone mode

    Would `has_object_permission` help simplify filtering by site?
    """

    def has_permission(self, request, view):
        return is_site_admin_user(request) or has_insights_access(request)


class IsStaffUserOnDefaultSite(BasePermission):
    """Allow access to only global staff or superusers accessing the default site
    """

    def has_permission(self, request, view):
        return is_staff_user_on_default_site(request) or has_insights_access(request)


class CanAccessEdlyInsights(BasePermission):
    """
    Allow access to edly panel admin or insights users.
    """

    def has_permission(self, request, view):
        tenant_key = figures.helpers.get_tenant_external_keys(request)[0]
        is_edly_access_user = request.user.edly_multisite_user.filter(
            tenant__tenant_config__external_key=tenant_key,
            groups__name__in=[
                settings.EDLY_INSIGHTS_GROUP,
                settings.EDLY_PANEL_ADMIN_USERS_GROUP,
                settings.EDLY_PANEL_SUPER_ADMIN,
            ]
        ).exists()
        # EDLYCUSTOM: sub_org may name a sibling tenant, so the host tenant must be authorised too.
        return (
            is_edly_access_user
            and IsSiteAdminUser().has_permission(request, view)
            and TenantAwareAuthBackend().user_can_authenticate_on_tenant(request.user)
        )
