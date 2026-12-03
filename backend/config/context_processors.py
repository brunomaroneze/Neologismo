import re

from django.conf import settings

# Só uma tag de versão vira "Versão X.Y.Z" no rodapé; nome de branch
# (`main`, `develop`) ou `dev` é mostrado como versão de desenvolvimento.
_SEMVER = re.compile(r'^\d+\.\d+\.\d+$')


def versao(request):
    """Versão, commit e DOI do site, para o rodapé de todas as páginas."""
    return {
        'versao': {
            'numero': settings.VERSAO,
            'commit': settings.COMMIT,
            'oficial': bool(_SEMVER.match(settings.VERSAO)),
            'doi': settings.DOI,
        }
    }
