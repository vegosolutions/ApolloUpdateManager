# Kit 04 — Interface final e preparação do instalador (v0.4.0)

**Patch incremental** para aplicar diretamente sobre o **Kit 03 (v0.3.0)**. O ZIP contém apenas arquivos adicionados ou alterados, já nos caminhos correspondentes ao projeto. **Não extraia em uma subpasta adicional.**

## 1. Objetivo do kit

- Revisar o desenho da interface Windows mantendo botões compactos, textos em português e uso de `ttk`, sem novas dependências de interface.
- Agrupar status de publicação, verificação, origem da URL, auditoria e backup na aba **Status**.
- Facilitar o suporte técnico com o botão **Copiar diagnóstico**. O texto **não** inclui URL central, URL de download, ETag, hash nem credenciais; inclui os caminhos locais, portanto revise-o antes de compartilhá-lo.
- Preparar uma entrada específica para empacotamento **PyInstaller (onedir)** e um projeto de instalador **Inno Setup 6**.
- Preservar os mecanismos já homologados de download, extração, detecção de mudanças, integridade e agendamento: **`core.py` e `scheduler.py` não são modificados neste kit**.

## 2. Como aplicar o patch no computador piloto

1. **Feche o Apollo Update Manager**. O agendamento do Kit 03 pode continuar funcionando; este patch não altera o código da tarefa silenciosa.
2. Faça uma cópia do projeto atual (opcional, recomendada).
3. Extraia o ZIP diretamente na **raiz da pasta do projeto v0.3.0**, aceitando a substituição dos arquivos existentes.
4. Não apague `%PROGRAMDATA%\ApolloUpdateManager\`, `config.json`, `estado.json`, cache, manifestos, logs ou `C:\Apollo\Atualiza`.
5. Abra `iniciar-gui.bat` ou execute:

   ```powershell
   py -m apollo_manager --gui
   ```

6. Confira a versão `0.4.0` no topo da janela, as quatro abas, o funcionamento de **Verificar agora** e **Copiar diagnóstico**. A ação **Verificar agora** consulta metadados, sem baixar o pacote.
7. Confira se o agendamento já habilitado no Kit 03 continua ativo e se o resultado automático ainda aparece. **Aplicar este ZIP não cria nem remove tarefas.**

## 3. Preparação do executável e instalador

O arquivo `empacotamento/gerar-instalador.ps1` foi criado para execução **no Windows**, com Python 3.11+ (64 bits). A compilação não é feita neste ambiente de entrega. Para gerar o executável e, opcionalmente, o instalador:

```powershell
# Abra PowerShell na raiz do projeto
powershell -ExecutionPolicy Bypass -File .\empacotamento\gerar-instalador.ps1
```

O script instala dependências de build, executa os testes e gera o aplicativo com PyInstaller em:

```text
dist\ApolloUpdateManager\ApolloUpdateManager.exe
```

Este é um executável no formato **onedir**: não mova apenas o `.exe`, porque a pasta `_internal` e os demais arquivos gerados são necessários.

Se **Inno Setup 6** estiver instalado, o mesmo comando também compila:

```text
dist\instalador\ApolloUpdateManager_Setup_v0.4.0.exe
```

Se não estiver, o script avisa e mantém a pasta executável pronta para teste. Para criar **somente o aplicativo**, sem tentar o instalador:

```powershell
powershell -ExecutionPolicy Bypass -File .\empacotamento\gerar-instalador.ps1 -SomenteExecutavel
```

> **Importante:** são arquivos de preparação do empacotamento. Nem o executável nem o instalador foram compilados, executados ou homologados no Windows por esta entrega. **Não distribuir nas demais máquinas ainda.**

## 4. Como o instalador foi projetado

- Executável e bibliotecas no `Program Files`, sem código de execução em pasta gravável por usuários comuns.
- Configuração e cache permanecem em `%PROGRAMDATA%\ApolloUpdateManager`; o instalador cria o diretório de dados para gravação pelos usuários locais. **Revise a política de permissões e o cenário de várias contas no computador** antes da instalação corporativa.
- O instalador não baixa ZIPs, não altera `C:\Apollo\Atualiza`, não define servidor central e **não ativa** a tarefa automática sem consentimento.
- Configurações anteriores do piloto são preservadas, porque não fazem parte dos arquivos instalados em `Program Files`.
- A opção de abrir o aplicativo após a instalação é oferecida ao final do assistente.

### Migração da tarefa agendada do projeto Python para o `.exe`

A tarefa atualmente ativa no piloto foi criada para chamar `pythonw.exe` e `executar_agendado.py` na pasta de desenvolvimento. **Ela não é migrada automaticamente** pelo instalador experimental. Antes de testar o novo instalador no piloto:

1. Abra a versão Python atual, vá à aba **Automação** e clique **Desativar**.
2. Instale o aplicativo empacotado (após gerar o instalador no Windows).
3. Abra o executável instalado, verifique e salve as configurações existentes.
4. Na aba **Automação**, clique **Ativar / Atualizar**. A nova tarefa apontará para `ApolloUpdateManager.exe --agendado`.
5. Execute a tarefa manualmente, confira o histórico e feche a janela. Confirme no Agendador que não sobraram tarefas antigas apontando para Python.

Não exclua o projeto Python antes de concluir essa migração. O desinstalador experimental **não** faz gerenciamento das tarefas do Windows nem limpeza forçada dos dados do usuário; para desinstalar, desative o agendamento antes.

## 5. Validação recomendada

- [ ] GUI v0.4.0 abre e mostra as quatro abas em Windows com DPI 100%, 125% e 150%.
- [ ] **Verificar agora** reconhece o mesmo pacote como sem alteração.
- [ ] **Auditar arquivos** continua informando integridade válida.
- [ ] **Copiar diagnóstico** copia somente dados locais não sensíveis (inspecionar os caminhos antes de enviar).
- [ ] A tarefa antiga do Kit 03 mantém sua execução até a migração voluntária.
- [ ] Gerar executável no Windows e abrir a GUI sem Python instalado no ambiente de teste.
- [ ] Testar permissões em ProgramData e em `C:\Apollo\Atualiza` com usuário padrão.
- [ ] Desativar tarefa Python, instalar `.exe` e reativar agendamento apontando para o `.exe`.
- [ ] Testar atualização automática com a GUI fechada (na conta Windows conectada).
- [ ] Confirmar operação com Apollo aberto/fechado, permissões, atualização interrompida e recuperação antes da homologação final.

## 6. O que fica para o próximo kit

**Kit 05 — Homologação e distribuição:** ajustes encontrados no executável real, instalação por assistente, migração segura de agendamentos, teste de execução em diferentes contas Windows e pacote completo v1.0 para instalação final. A execução sem usuário logado é uma decisão separada: requer definição de conta/permissões e não foi ativada nesta versão.
