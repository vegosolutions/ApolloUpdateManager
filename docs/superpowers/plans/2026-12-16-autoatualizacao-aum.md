# Autoatualização AUM Implementation Plan

**Objetivo** Implementar atualização assinada do AUM e os comandos de release.

**Arquitetura** Metadados assinados e cache independente alimentam um auxiliar Windows externo à instalação. Scripts geram a distribuição, instalador, ZIP e bloco JSON.

**Spec** `docs/superpowers/specs/2026-12-16-autoatualizacao-aum.md`

## Tarefas

- [x] 1. Testar e implementar validação Ed25519, comparação e cache de metadados.
- [x] 2. Integrar descoberta ao JSON central, preservar cache DMS e pausa central.
- [x] 3. Implementar download verificado, extração e auxiliar com rollback em falhas de execução.
- [x] 4. Integrar execução Windows e estado à interface e ao agendamento.
- [x] 5. Criar os quatro comandos de release, provisionamento de chave e documentação.
- [x] 6. Executar testes, validar scripts e empacotamento disponível.

## Decisões e limites

O instalador novo usa a pasta de programas do usuário para permitir autoatualização sem elevação. Instalações protegidas precisam ser migradas ou executadas com permissão adequada. A recuperação após interrupção abrupta pode exigir o comando manual documentado em `comandos/README.md`.

O fluxo de release foi validado com chave temporária de teste, incluindo compilação, instalador, ZIP e assinatura. A equipe deve provisionar sua chave definitiva antes da primeira release distribuída.
