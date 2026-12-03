from django.urls import path

from . import painel, views

app_name = 'blog'

urlpatterns = [
    path('blog', views.lista, name='lista'),
    path('blog/comentarios/<int:pk>/apagar', views.comentario_remover, name='comentario_remover'),
    path('blog/<slug:slug>', views.post, name='post'),
    path('blog/<slug:slug>/curtir', views.curtir, name='curtir'),
    path('blog/<slug:slug>/comentar', views.comentar, name='comentar'),

    path('admin-painel/blog', painel.posts, name='painel_posts'),
    path('admin-painel/blog/novo', painel.editar, name='painel_novo'),
    path('admin-painel/blog/imagem', painel.imagem, name='painel_imagem'),
    path('admin-painel/blog/<int:pk>', painel.editar, name='painel_editar'),
    path('admin-painel/blog/<int:pk>/apagar', painel.remover, name='painel_remover'),
]
