# Kit 06 — Apollo Update Manager v1.0.0 (código e preparação de instalador)

Este é um **patch incremental sobre a v0.5.0**, não um pacote completo. Extraia diretamente na **raiz do projeto** e permita a substituição dos arquivos. Não exclua a pasta do projeto anterior, nem o diretório de dados e nem `C:\Apollo\Atualiza`.

## Entregue neste kit

- Interface v1.0.0, incluindo **assistente de primeira configuração** (pasta local + URL JSON central), sem download ou agendamento automático na primeira abertura.
- Identificação da **origem da tarefa agendada** (piloto Python, executável anterior, executável atual ou origem não reconhecida).
- Migração **com confirmação explícita** pela aba **Automação > Ativar / Atualizar**, apenas quando o aplicativo já estiver empacotado. Uma tarefa desconhecida bloqueia a migração e exige intervenção manual.
- Preservação do JSON, cache, histórico e demais dados do piloto. **Novas instalações** armazenam dados no `%LOCALAPPDATA%\ApolloUpdateManager`; pilotos que já possuem `%PROGRAMDATA%\ApolloUpdateManager\config.json` continuam no diretório legado.
- Ícone aprovado usado na GUI, no `.exe` e no instalador. Bandeja segue opcional e independente da tarefa Windows.
- Build isolado com `.venv-build`, PyInstaller **onedir** e script Inno Setup 6 para instalador Windows x64.
- 47 testes automatizados no ambiente de desenvolvimento, mais teste gráfico básico do assistente. **O executável Windows não foi compilado nem testado neste ambiente Linux.**

## Aplicação do patch na máquina de desenvolvimento

1. Feche a interface e a bandeja. Para evitar execução durante a substituição, desative temporariamente a tarefa na aba Automação se necessário.
2. Faça backup do projeto v0.5.0.
3. Extraia este ZIP na raiz do projeto, confirmando substituições.
4. Execute `py -m unittest discover -s tests -v` e `py -m apollo_manager --gui`.
5. Confirme a versão **1.0.0**, o status atualizado, a auditoria e o agendamento do piloto.
6. **Não remova a tarefa Python nem o projeto antigo antes de testar a migração para o executável.**

## Como gerar o executável e instalador no Windows (computador piloto)

Pré-requisitos: Windows 10/11 **64 bits**, Python 3.11+ com venv e pip, internet para instalar dependências de build e **Inno Setup 6 recente** (instalado no PATH ou `Program Files`).

1. Abra `empacotamento\GERAR_INSTALADOR_WINDOWS.cmd` (duplo clique) ou execute, na raiz do projeto:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\empacotamento\gerar-instalador.ps1
   ```

2. O script cria `.venv-build` e instala ali as dependências, executa os testes, compila em `dist\ApolloUpdateManager\` e, se encontrar o Inno Setup, compila também:

   ```text
   dist\instalador\ApolloUpdateManager_Setup_v1.0.0.exe
   ```

3. Se não encontrar Inno Setup, apenas o executável **onedir** é gerado. **Não** mova somente `ApolloUpdateManager.exe`: a pasta `_internal` é necessária.

4. Execute o setup em **uma máquina piloto**, confirme que o ícone aparece, que a GUI abre sem Python e que os caminhos/configurações anteriores foram preservados.

O ZIP entregue **não** contém `.exe` compilado; compilação e homologação devem acontecer em Windows. O binário gerado não terá assinatura digital por padrão e poderá exibir aviso do SmartScreen; considerar certificado de assinatura de código antes de implantar em muitos computadores.

## Migração do computador piloto, com agendamento antigo

1. Faça backup do JSON, estado e cache (por exemplo `%PROGRAMDATA%\ApolloUpdateManager`).
2. Com o Apollo fora do processo de atualização, compile e instale a v1.0.0 no Windows.
3. Abra a versão instalada. A aba Automação identificará **Projeto Python anterior — migração pendente** se o agendamento apontar para o script antigo.
4. Clique **Ativar / Atualizar** e confirme a substituição. A tarefa passará a apontar para `ApolloUpdateManager.exe --agendado`; a pasta de atualizações não é alterada apenas por migrar a tarefa.
5. Confira o estado, use **Executar agora** e verifique `agendamento_ultimo.json` e o histórico. O sistema precisa da sessão da conta conectada, assim como o piloto.
6. Em **Automação**, use **Iniciar com Windows** para atualizar também o registro de inicialização da bandeja, caso ainda aponte para `pythonw.exe`.
7. Somente após a migração e os testes, descontinue o projeto Python anterior. Não remova os dados da versão antiga.

Se a tarefa existente não for reconhecida, o aplicativo não deve substituí-la automaticamente. Revise o comando e suas permissões no Agendador de Tarefas.

## Instalação nas demais máquinas

O instalador é destinado à instalação do aplicativo, **não** à distribuição de ZIPs. Na primeira abertura o assistente solicitará:

- Pasta exclusiva utilizada pelo Apollo (exemplo `C:\Apollo\Atualiza`);
- URL HTTPS ou UNC do JSON central (opcional, fallback local permanece disponível).

O administrador deve validar o destino, o acesso ao fornecedor, e só depois permitir o agendamento. **Nenhuma atualização é aplicada durante a instalação do executável.**

## Critérios para declarar a implantação homologada

- [ ] Instalador compilou no Windows e o aplicativo abriu em uma máquina sem Python instalado.
- [ ] Os ícones na GUI, executável e bandeja aparecem corretamente.
- [ ] Wizard inicial validado; sem autorização de pasta exclusiva, publicação fica bloqueada.
- [ ] Máquina piloto preservou configurações e cache.
- [ ] A tarefa foi migrada para o caminho do novo `.exe` e teve execução manual bem-sucedida.
- [ ] Ícone na bandeja voltou a aparecer após relogar no Windows.
- [ ] HEAD/ETag sem alteração não baixou 1 GB desnecessariamente.
- [ ] Novo ZIP foi preparado e auditar arquivos retornou integridade.
- [ ] Queda de rede, espaço insuficiente e recuperação/rollback testados no computador piloto.
- [ ] Publicação na pasta foi testada com Apollo fechado e com arquivos em uso.
- [ ] Instalação e desinstalação testadas, inclusive com usuário comum.
- [ ] Agendamento e bandeja desativados antes de desinstalar, se desejado.

**Limitações intencionais:** execução agendada na conta logada (não é serviço SYSTEM), sem painel de controle centralizado, sem atualização automática do próprio gerenciador e sem assinatura digital do executável. A tarefa agendada e as entradas de inicialização da bandeja não são removidas automaticamente pelo desinstalador; desative-as pela interface antes de desinstalar.
