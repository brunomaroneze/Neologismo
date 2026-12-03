from django.contrib import admin

from .models import Comentario, CurtidaAnonima, Post


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'autor', 'situacao', 'publicado_em', 'visualizacoes')
    list_filter = ('situacao',)
    search_fields = ('titulo', 'resumo')
    readonly_fields = ('slug', 'resumo', 'visualizacoes', 'criado_em', 'atualizado_em')


@admin.register(CurtidaAnonima)
class CurtidaAnonimaAdmin(admin.ModelAdmin):
    list_display = ('post', 'visitante', 'criado_em')


@admin.register(Comentario)
class ComentarioAdmin(admin.ModelAdmin):
    list_display = ('post', 'autor', 'criado_em')
    search_fields = ('texto',)
