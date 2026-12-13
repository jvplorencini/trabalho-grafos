#!/usr/bin/env bash
# Gera relatorio/figuras/consolidado-gephi.png (Figura 2) com o Gephi, sem abrir a interface.
#
# Requisitos: Gephi 0.11 descompactado (GEPHI_HOME, padrão ~/gephi-0.11.4) e um JDK 17+
# com javac no PATH (o Java que vem com o Gephi só executa, não compila).
# Rode da raiz do repositório, depois de: python -m app.resultados
set -euo pipefail

GEPHI_HOME="${GEPHI_HOME:-$HOME/gephi-0.11.4}"
ENTRADA="saida/analise/consolidado-gephi.gexf"
SAIDA="relatorio/figuras/consolidado-gephi.png"
FONTE="relatorio/figuras/FiguraGephi.java"

[ -d "$GEPHI_HOME/gephi/modules" ] || { echo "Gephi não encontrado em $GEPHI_HOME (defina GEPHI_HOME)" >&2; exit 1; }
[ -f "$ENTRADA" ] || { echo "falta $ENTRADA: rode python -m app.resultados" >&2; exit 1; }

# todos os .jar do Gephi, exceto as traduções
CP=$(find "$GEPHI_HOME/gephi" "$GEPHI_HOME/platform" -name '*.jar' -not -path '*/locale/*' \
     -exec dirname {} \; | sort -u | sed 's#$#/*#' | paste -sd:)
JAVA=$(find "$GEPHI_HOME" -path '*/bin/java' -type f | head -1)
JAVA="${JAVA:-java}"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
javac -proc:none --release 17 -cp "$CP" -d "$TMP" "$FONTE"
# a exportação para PNG precisa de uma tela (DISPLAY), mesmo sem abrir janela
"$JAVA" -cp "$CP:$TMP" FiguraGephi "$ENTRADA" "$SAIDA" 2>"$TMP/log.txt" \
  || { cat "$TMP/log.txt" >&2; exit 1; }
echo "gravado $SAIDA"
