from django.apps import AppConfig


class BlogConfig(AppConfig):
    """Blog do Neoscópio: textos da equipe, no lugar do grupo do site antigo."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'blog'
