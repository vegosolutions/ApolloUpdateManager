# Plano de implementação 1.1.1

**Spec** `docs/superpowers/specs/2026-12-16-sincronizacao-fallback-111.md`

- [x] Adicionar testes de sincronização, reinício e falhas.
- [x] Persistir a URL validada na configuração local sem alterar outros campos.
- [x] Consultar em segundo plano na abertura e atualizar o campo sem perder edições.
- [x] Atualizar versão e comandos de release para 1.1.1.
- [x] Executar testes e gerar artefatos Windows disponíveis.

## Verificação

58 testes passaram. A consulta real ao JSON central retornou a URL Azure e a configuração temporária persistiu o endereço. Executável, instalador e ZIP foram gerados em `dist/releases/1.1.1`. A assinatura do JSON da nova release depende da URL pública final e da senha da chave privada.
