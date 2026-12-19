#!/bin/sh
set -e

# Aguarda o Postgres ficar disponível antes de subir o Django.
if [ -n "$POSTGRES_HOST" ]; then
    echo "Aguardando o Postgres em $POSTGRES_HOST:${POSTGRES_PORT:-5432}..."
    tentativas=0
    until pg_isready -h "$POSTGRES_HOST" -p "${POSTGRES_PORT:-5432}" -q; do
        tentativas=$((tentativas + 1))
        if [ "$tentativas" -ge 60 ]; then
            echo "Postgres não respondeu em 60s. Abortando." >&2
            exit 1
        fi
        sleep 1
    done
    echo "Postgres disponível."
fi

# O worker da fila do extrator (PULAR_PREPARACAO=1) sobe depois do backend e
# não repete as migrações, o léxico nem os estáticos.
if [ "${PULAR_PREPARACAO:-0}" != "1" ]; then

# Aplica as migrações. Falhar aqui precisa derrubar o start: subir a aplicação
# com o schema defasado causa erros 500 difíceis de diagnosticar.
python manage.py migrate --noinput
# Léxico do detector de neologismos. A conferência leva ≈10–20 s, mas a
# primeira carga de uma lista nova (≈3,9 milhões de linhas) leva minutos, mais
# que a espera do deploy pelo healthcheck. Por isso roda em segundo plano e o
# site sobe já: cada tabela é trocada numa transação, então o extrator usa a
# lista antiga até a nova estar completa. O andamento sai no log do backend.
python manage.py importar_lexico --se-vazio &

# Tabela de cache usada pelo throttle do DRF. O comando é idempotente: se a
# tabela já existe, ele avisa e segue. Sem ela, cada worker do gunicorn
# contaria o rate limit por conta própria.
if [ "${DEBUG:-False}" != "True" ]; then
    python manage.py createcachetable

    # Coleta os estáticos do admin e do Swagger. Não é silenciado: se o
    # collectstatic quebrar, o admin sobe sem CSS e ninguém percebe.
    python manage.py collectstatic --noinput
fi

fi

exec "$@"
