from django.urls import path
from django.views.generic import RedirectView

from . import painel, views

app_name = 'blog'

urlpatterns = [
    path('blog', views.lista, name='lista'),
    path('blog/comentarios/<int:pk>/apagar', views.comentario_remover, name='comentario_remover'),
    # Este texto saiu do blog e virou página do site: links antigos levam a ela.
    path('blog/o-que-e-um-neologismo',
         RedirectView.as_view(pattern_name='web:o_que_e_neologismo', permanent=True)),
    path('blog/<slug:slug>', views.post, name='post'),
    path('blog/<slug:slug>/curtir', views.curtir, name='curtir'),
    path('blog/<slug:slug>/comentar', views.comentar, name='comentar'),

    path('admin-painel/blog', painel.posts, name='painel_posts'),
    path('admin-painel/blog/novo', painel.editar, name='painel_novo'),
    path('admin-painel/blog/imagem', painel.imagem, name='painel_imagem'),
    path('admin-painel/blog/<int:pk>', painel.editar, name='painel_editar'),
    path('admin-painel/blog/<int:pk>/apagar', painel.remover, name='painel_remover'),
]
