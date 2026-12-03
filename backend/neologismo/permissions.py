from rest_framework import permissions


class EhAdministrador(permissions.BasePermission):
    """Só administradores do projeto (is_admin) ou superusuários.

    `IsAdminUser` do DRF olha `is_staff`, que os pesquisadores também têm. A
    validação de verbetes (aprovar, rejeitar, reativar) é dos administradores.
    """

    message = 'Só administradores aprovam, rejeitam ou reativam verbetes.'

    def has_permission(self, request, view):
        usuario = request.user
        if not (usuario and usuario.is_authenticated):
            return False
        return bool(usuario.is_superuser or usuario.is_admin)


class DonoOuStaff(permissions.BasePermission):
    """Escrita só para o autor do verbete ou para a equipe.

    Sem isto, `IsAuthenticatedOrReadOnly` deixaria qualquer usuário logado
    editar ou apagar o verbete de outra pessoa — basta um PUT/DELETE em
    /api/neologismos/<id>/.

    Regras:
    - leitura: liberada (o queryset já esconde o que não é público);
    - staff: pode tudo;
    - autor: pode editar/apagar enquanto o verbete não foi aprovado. Depois de
      aprovado o conteúdo é público e passa a ser editado só pela moderação.
    """

    message = 'Você só pode alterar verbetes seus que ainda não foram aprovados.'

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True

        if request.user.is_staff:
            return True

        if obj.autor_id != request.user.id:
            return False

        return obj.status != 'aprovado'
