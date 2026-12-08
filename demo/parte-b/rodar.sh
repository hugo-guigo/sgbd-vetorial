#!/usr/bin/env bash
# Roda os scripts SQL da parte B no psql do contêiner e guarda a saída (comandos + resultados) em saidas/.
# Uso:  ./rodar.sh          # todos
#       ./rodar.sh 03       # só o que começa com 03
set -euo pipefail
cd "$(dirname "$0")"
COMPOSE="docker compose -f ../parte-a/docker-compose.yml"
mkdir -p saidas
for arquivo in sql/${1:-}*.sql; do
    nome=$(basename "$arquivo" .sql)
    echo "== $arquivo -> saidas/$nome.txt"
    # -a ecoa o script inteiro (comentários inclusive); erros esperados aparecem como ERROR no meio da saída
    $COMPOSE exec -T db psql -U sgbd -d vetorial -X -a < "$arquivo" > "saidas/$nome.txt" 2>&1
done
