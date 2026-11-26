import hashlib

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import EmptyResultSet
from django.core.paginator import Paginator
from django.utils.functional import cached_property

from apps.common.pagination import StandardPagination


class CachedCountPaginator(Paginator):
    """COUNT(*) sobre ~48k productos es lo más caro del listado; se cachea unos segundos por combinación de filtros.
    Trade-off: `count` puede desfasarse hasta CATALOG_COUNT_CACHE_SECONDS (los resultados de la página no)."""

    @cached_property
    def count(self):
        ttl = settings.CATALOG_COUNT_CACHE_SECONDS
        if not ttl:
            return super().count
        try:
            key = "catalog:count:" + hashlib.sha1(str(self.object_list.query).encode()).hexdigest()
        except EmptyResultSet:
            return 0
        value = cache.get(key)
        if value is None:
            value = super().count
            cache.set(key, value, ttl)
        return value


class CatalogPagination(StandardPagination):
    django_paginator_class = CachedCountPaginator
