# Kit 02 — Confiabilidade (v0.2.0)

**Tipo:** patch incremental para o projeto `apollo-update-manager` v0.1.0.
**Objetivo:** consolidar a validação local, o rollback e a recuperação do download antes de criar o instalador e de distribuir o aplicativo aos usuários.

## Como aplicar

1. **Feche a interface** Apollo Update Manager e encerre qualquer comando Python que esteja atualizando/verificando a pasta. Não aplique este patch durante o download ou a extração.
2. **Faça uma cópia de segurança da pasta do projeto** (código-fonte). O patch não inclui os pacotes de 1 GB nem altera deliberadamente sua configuração.
3. Abra `Apollo_Update_Manager_KIT_02_v0.2.0_PATCH.zip` e **extraia diretamente sobre a raiz do projeto v0.1.0**. Habilite a substituição dos arquivos existentes.
4. Não extraia dentro de uma pasta adicional `Apollo_Update_Manager_KIT_02...`: o ZIP já contém `apollo_manager/`, `tests/` e os documentos nas posições corretas.
5. Execute `py -m unittest discover -s tests -v` e abra `iniciar-gui.bat` como antes.

**Não é preciso reinstalar dependências:** `requirements.txt` não foi modificado. As configurações em `%PROGRAMDATA%\ApolloUpdateManager` e a pasta `C:\Apollo\Atualiza` não são empacotadas e não são apagadas pelo patch.

## Melhorias entregues

### Verificação da pasta local

- Após extração bem-sucedida, cria `manifesto_local.json` **fora da pasta de atualização** (no diretório de dados do aplicativo), com lista de arquivos, tamanhos e CRC32 previstos no ZIP.
- Toda verificação rotineira consulta, sem baixar o ZIP, se os arquivos esperados existem e possuem o tamanho correto. Se houver uma inconsistência, a execução `--atualizar` corrige a pasta: **reaproveita o ZIP cacheado** quando os metadados coincidem e o SHA-256 confere.
- A ação **Auditar arquivos** faz inspeção profunda, comparando CRC32 do conteúdo de cada arquivo local. Isso demanda leitura do disco, mas não usa internet e detecta alterações que preservem o tamanho.
- O primeiro uso após o patch migra o registro v0.1.0: se o ZIP completo ainda estiver no cache local com hash compatível, gera o manifesto sem um novo download. Se o cache não estiver disponível, a verificação avisará `VALIDACAO_LOCAL_PENDENTE` e a próxima atualização precisará obter um ZIP para estabelecer a referência.

### Restauração da versão anterior

- Se houver uma atualização nova sobre uma instalação validada, preserva **um** backup completo da pasta anterior.
- Adiciona botão **Restaurar versão anterior** e o comando `--restaurar`.
- Valida os arquivos do backup antes da troca e bloqueia a restauração quando houver inconsistências.
- Após restaurar, **o pacote que foi revertido não será instalado novamente de modo automático** enquanto o fornecedor não publicar outro pacote (novo identificador HTTP). O comando `--forcar` pode substituir esse bloqueio, se a equipe decidir conscientemente.
- A atualização seguinte substitui o backup anterior por outro: não há histórico de múltiplas gerações.

**Importante:** não use o rollback com o Apollo lendo/escrevendo arquivos da pasta. Uma sequência de renomeações não é uma operação atômica única no Windows; quedas de energia podem exigir intervenção manual, motivo pelo qual o recurso permanece em **piloto**, antes da distribuição geral.

### Recuperação e manutenção

- Até **3 tentativas** de transferência quando ocorrer falha de rede, mantendo o download parcial. Confere novamente os metadados antes de continuar; se o fornecedor substituiu o ZIP, não mistura bytes de versões diferentes.
- Logs rotacionados em aproximadamente 5 MiB, preservando até 3 arquivos anteriores.
- Limpeza de pastas temporárias de extração do próprio aplicativo que foram abandonadas há mais de **48 horas**, durante uma execução de atualização; não apaga backups, pacotes completos cacheados ou downloads parciais válidos.

## Comandos para testar no computador piloto

Execute a partir da raiz do projeto:

```powershell
# Checar servidor e presença/tamanho dos arquivos sem baixar o pacote
py -m apollo_manager --verificar

# Conferir profundamente os arquivos locais, lendo CRC32 (sem internet)
py -m apollo_manager --auditar

# Corrigir pasta, se necessário, ou baixar uma nova revisão da Linx
py -m apollo_manager --atualizar

# Exibe interface: botões Verificar, Baixar, Auditar e Restaurar
py -m apollo_manager --gui

# SOMENTE se for necessário reverter a atualização, com o Apollo fechado
py -m apollo_manager --restaurar
```

### Roteiro de validação para este kit

1. `--verificar` deverá mostrar `SEM_ALTERACAO` se o ZIP cacheado da v0.1 ainda existir e a pasta estiver íntegra.
2. `--auditar` deverá mostrar `INTEGRIDADE_OK` e a quantidade de arquivos conferidos.
3. Remova ou altere **um arquivo de uma pasta de teste**, nunca da instalação real, e execute `--verificar`; deverá indicar `ARQUIVOS_LOCAIS_INVALIDOS` no caso de remoção ou alteração de tamanho. Após `--auditar`, alterações de conteúdo com o mesmo tamanho também serão consideradas inconsistentes.
4. `--atualizar` deverá reparar os arquivos a partir do ZIP cacheado, sem download novo, se o ZIP mantiver a assinatura esperada.
5. Teste **Restaurar versão anterior** somente depois de instalar duas revisões diferentes em ambiente de teste e com os arquivos fora de uso.

## Limites desta versão

- Ainda **não cria a tarefa agendada automaticamente** no Windows.
- Ainda **não tem instalador `.exe`** ou assistente de implantação.
- Testes automatizados usam ZIPs pequenos/servidor local; a confirmação de compatibilidade com o Apollo real e operações de rollback em Windows precisa acontecer no piloto.
- CRC32 é adequado para conferir alterações acidentais em arquivos, mas **não substitui assinatura digital do fornecedor** para verificação de autenticidade.

**Próximo kit proposto: Kit 03 — Automação Windows**: criação, atualização e remoção da tarefa agendada (com permissões e intervalos), execução independente da interface, e testes de execução com usuário desconectado. Depois: Kit 04 (instalador, acabamento e homologação final).
