# Apollo Update Manager — Kit 03: Automação Windows (v0.3.0)

Este ZIP é **incremental** para quem já aplicou os kits 01 e 02. Extraia os arquivos **diretamente na raiz do projeto** e aceite a substituição dos existentes. Não apague `config.json`, cache, manifests ou pasta do Apollo.

## Novidades

- Nova aba **Automação** na interface: ativar/atualizar a tarefa, executar sob demanda, desativar e consultar estado.
- O intervalo já existente em `config.json` (de 5 a 1440 minutos) passa a ser utilizado pela tarefa real do **Agendador de Tarefas do Windows**.
- O Windows executa `pythonw.exe` apontando para `executar_agendado.py` por **caminho absoluto**, sem console e sem precisar manter a GUI aberta.
- Usa conta e permissões do usuário que ativou o agendamento (`Interactive`, `Limited`); **neste piloto, a conta precisa estar conectada**. Execução em contas de serviço/sem login será avaliada para o instalador final, com ACL e permissões corretas.
- Impede múltiplas tarefas simultâneas (`IgnoreNew` no Agendador) e mantém o lock do aplicativo mesmo quando o usuário dispara execução manual.
- Limite de **4 horas por execução**, incluindo download e extração. Ajustável em versões futuras.
- Registra data, situação e resultado em `%PROGRAMDATA%\ApolloUpdateManager\agendamento_ultimo.json` ou junto ao `--config` personalizado. Os erros também são registrados no `historico.log`.
- Randomização de até 2 minutos em cada disparo para evitar que estações consultem/baixem simultaneamente.
- Configuração do Windows é criada **somente após confirmação explícita** na interface ou execução de `--agendar`. Não é habilitada ao aplicar o patch.

## Como aplicar

1. Feche a interface do Apollo Update Manager no computador piloto.
2. Extraia este ZIP sobre o diretório do projeto v0.2.0, substituindo arquivos quando solicitado. O ZIP não contém uma pasta envoltória extra.
3. Abra novamente com `py -m apollo_manager --gui` (use o mesmo Python das versões anteriores).
4. Revise **Configurações** (pasta destino confirmada, URL central e intervalo). Salve se alterar algo.
5. Abra a aba **Automação**. Clique **Ativar / Atualizar** e confirme. Se não quiser agendar ainda, você pode apenas consultar o estado e executar testes via `--agendado`.
6. Clique **Executar agora**. O resultado aparece no `historico.log` e em **Último resultado do aplicativo**. Use **Atualizar status** após a tarefa terminar.
7. Para desligar: botão **Desativar**. Isso remove a tarefa do Windows, mas não exclui dados nem o pacote do Apollo.

## Comandos de suporte (PowerShell na raiz do projeto)

```powershell
py -m apollo_manager --status-agendamento
py -m apollo_manager --agendar
py -m apollo_manager --executar-tarefa
py -m apollo_manager --desagendar
py -m apollo_manager --agendado
py -m unittest discover -s tests -v
```

`--agendado` é o modo não interativo; executa a checagem e, quando necessário, instala atualização. Ele **pode alterar o conteúdo da pasta do Apollo**, desde que a pasta exclusiva tenha sido confirmada. Para testar apenas detecção sem publicação, use `--verificar`.

## Observações de segurança e limitações

- Agendamentos são limitados à conta logada neste piloto, deliberadamente. **Não prometemos execução sem login** nem elevamos tarefas para SYSTEM a partir de código armazenado em pasta editável.
- Ative a tarefa com a conta habitual do Windows, sem abrir a interface como outro usuário (por exemplo, uma conta administrativa diferente).
- As permissões precisam permitir leitura/gravação do `config.json`, pasta de cache/log e `C:\Apollo\Atualiza`. Se houver erro de acesso, o aplicativo grava o erro quando possível.
- Para mudar o intervalo depois de agendado, **salve as Configurações e clique Ativar / Atualizar**. Salvar o JSON sozinho não altera uma tarefa existente.
- O Agendador pode iniciar verificações mesmo com o Apollo aberto. Se o ZIP remoto mudou, o aplicativo tentará publicar: confirme separadamente se o Apollo pode consumir essa pasta durante o uso. Por segurança, **não habilite a rotina automática no ambiente de produção antes dessa validação**.
- Uma tarefa rodando após desligamento/hibernação poderá ser iniciada ao voltar a sessão, se permitido pelo Windows.
- O disparo ocorre em torno do intervalo e não em um minuto exato por causa do atraso aleatório.
- O prazo programado foi definido com duração de 10 anos na tarefa atual; o instalador estável poderá recriá-la periodicamente.
- A automação não envia telemetria a nenhum servidor. Só consulta o JSON central configurado e o ZIP do fornecedor.

## Validação

29 testes locais automatizados aprovados (21 anteriores + 8 novos). Eles verificam geração de comandos PowerShell, permissões lógicas, agendamento, estado gravado e execução silenciosa simulada. **Criação real da tarefa no Agendador do Windows ainda precisa ser validada no computador piloto**; este ambiente de desenvolvimento não executa o Agendador Windows.

## Próxima etapa

Kit 04: revisão da UI, instalador Windows e homologação completa, incluindo permissões da conta de execução e política de uso da pasta enquanto o Apollo estiver aberto. Não instalar em outros computadores até a conclusão da homologação.
