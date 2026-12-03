"""Quem escreve e quem mexe em cada post (issue #52: tipos de usuário)."""


def e_administrador(usuario):
    return usuario.is_authenticated and (usuario.is_superuser or usuario.is_admin)


def pode_escrever(usuario):
    """Pesquisadores (is_staff) e administradores escrevem no blog."""
    return usuario.is_authenticated and usuario.is_staff


def pode_editar(usuario, post):
    """O autor edita o próprio post; o administrador edita qualquer um."""
    return pode_escrever(usuario) and (e_administrador(usuario) or post.autor_id == usuario.pk)


def pode_apagar_comentario(usuario, comentario):
    return usuario.is_authenticated and (usuario.is_staff or comentario.autor_id == usuario.pk)
