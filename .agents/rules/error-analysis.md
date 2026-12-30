---
description: Análise completa de erros e avisos com foco em ganho real de confiabilidade, desempenho e qualidade.
trigger: always_on
---

# Regra de Análise de Erros e Melhorias

Sempre que encontrar erros, falhas de teste, avisos de linter (`ruff`, etc.) ou gargalos no projeto:

1. **Faça uma análise completa antes de agir:** inspecione a causa raiz e classifique cada ocorrência entre:
   - **Alto impacto (corrigir):** bugs reais, exceções amplas (`except Exception`) que mascaram falhas internas, regressões de API/compatibilidade, problemas de segurança ou gargalos mensuráveis de desempenho.
   - **Fronteira intencional (documentar):** capturas genéricas necessárias em boundaries de protocolo/subprocesso (ex.: JSON-RPC MCP, entrypoint de worker CLI) para devolver erro estruturado sem derrubar o processo.
   - **Cosmético / baixo impacto (não priorizar sem necessidade):** formatação ou estilo que não alteram comportamento, desempenho nem confiabilidade.
2. **Estude o ganho real:** para todo item com potencial de melhoria em desempenho, qualidade ou manutenibilidade, explique brevemente:
   - O que acontece hoje (risco ou custo real).
   - Qual é o ganho esperado com a mudança.
   - A correção mínima, segura e compatível com a arquitetura (ex.: sem quebrar o isolamento `bpy`/`Apache-2.0`).
3. **Proponha antes de refatorações amplas:** quando uma correção exigir mudança estrutural ou de comportamento, apresente o estudo e a proposta de forma objetiva antes de aplicar.
4. **Valide após corrigir:** execute os testes relevantes e verifique se nenhum aviso de alto impacto permaneceu.
