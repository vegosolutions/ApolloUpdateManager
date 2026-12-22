> Documento histórico do Kit 06. Para uso da versão atual, consulte o README principal e o guia de comandos.

# Linx DMS Apollo Update Manager — v1.0.0 (Kit 06 — preparação de instalação)

Aplicativo Python/Windows para verificar o ZIP de atualização do Apollo Desktop na origem, baixar **somente quando o pacote mudou**, retomar uma transferência interrompida, extrair em uma pasta temporária e publicar na pasta local `C:\Apollo\Atualiza`.

> **A versão 1.0.0 ainda requer compilação e homologação do instalador no Windows.** O download, a extração e a detecção do pacote atualizado foram testados pelo usuário com um pacote real do fornecedor; as novas funcionalidades de integridade e rollback ainda dependem de validação em Windows. Não houve homologação de publicação/rollback com o Apollo em uso.

**Aplicando o kit incremental:** consulte [guia de comandos](../comandos/README.md). O ZIP do Kit 06 altera somente o necessário sobre a v0.5.0, diretamente na raiz do projeto.

## 1. Instalar

Requer Python 3.11+ no Windows, com Tkinter (incluído nos instaladores padrão do Python para Windows).

```powershell
cd "C:\Caminho\apollo-update-manager"
py -m pip install -r requirements.txt
py -m apollo_manager --gui
```

Ou use `iniciar-gui.bat` quando `python` estiver no PATH. A interface é independente de Laravel, banco de dados ou servidor de arquivos.

Em computadores novos, `config.json` fica em `%LOCALAPPDATA%\ApolloUpdateManager\config.json`; o assistente inicial solicita a pasta do Apollo e o JSON central. Para preservar o computador piloto, uma configuração **já existente** em `%PROGRAMDATA%\ApolloUpdateManager\config.json` continua sendo usada sem migração forçada. Para caminhos especiais use `--config "C:\outro\caminho\config.json"`.

## 2. Configuração na GUI

- **Pasta de atualização utilizada pelo Apollo:** exemplo `C:\Apollo\Atualiza` (deve ser exclusiva para atualização).
- **Endereço do JSON central:** opcional; aceita HTTPS (`https://.../versao.json`) ou compartilhamento Windows UNC (`\\servidor\compartilhamento\versao.json`). Se indisponível, utiliza o último endereço central válido em cache e, caso inexista, o fallback local. Para acesso pela VPN, prefira HTTPS por ser mais fácil de controlar o tempo de resposta; caminhos UNC podem demorar a falhar se a VPN estiver desconectada.
- **Link de fallback do ZIP:** URL da Linx/fornecedor, já preenchida com v5.19.
- **Intervalo de verificação:** aplicado ao Agendador do Windows ao clicar em **Automação > Ativar / Atualizar**. Mudanças posteriores de intervalo exigem ativar/atualizar novamente.
- **Confirmação de pasta exclusiva:** desmarcada por padrão. **Sem marcar, não é possível executar publicação**, preservando arquivos já existentes.

**Importante:** nesta versão a publicação troca a pasta de destino inteira por uma nova pasta extraída. Isso pode eliminar arquivos particulares que não constem no ZIP. Confirme que a pasta é exclusiva e faça backup/teste em uma cópia, antes de ativar.

O arquivo de exemplo para hospedar no servidor está em `config.central.exemplo.json`:

```json
{
  "versao": "5.19",
  "url": "https://ob-wzsp05.winov.com.br/wz01-linx01/dms/DVI/Versoes/v5.19/Pacote_Evolutivo/DVI_Pacote_Evolutivo_LINXDMS_v5.19.zip",
  "ativo": true
}
```

Hospede-o em um servidor HTTPS ou em uma pasta de rede que seja acessível aos usuários. Se `ativo` for `false`, o aplicativo **interrompe a atualização** (não recua automaticamente para o fallback). Quando mudar para v5.20, altere ambos os campos. O computador não transfere pacotes pela VPN: somente o JSON remoto; o ZIP é obtido do host definido na URL.

Por segurança, o host de download fica restrito em `hosts_download_permitidos` no JSON local. Se o fornecedor mudar o **domínio**, um administrador deverá atualizar também a lista local. Redirecionamentos para outros domínios são bloqueados.

## 3. Comandos

```powershell
py -m apollo_manager --verificar  # somente cabeçalhos; não baixa
py -m apollo_manager --atualizar  # baixa e publica se houver mudança
py -m apollo_manager --forcar     # reinstala; pode permitir downgrade
py -m apollo_manager --gui       # interface Tkinter/ttk
py -m apollo_manager --tray      # ícone na bandeja; não faz downloads automáticos
py -m apollo_manager --iniciar-bandeja  # solicita abertura da bandeja
py -m apollo_manager --ativar-bandeja   # iniciar no próximo logon do usuário
py -m apollo_manager --desativar-bandeja # retirar inicialização, mantendo Agendador
py -m apollo_manager --status-bandeja   # consultar inicialização da bandeja
py -m apollo_manager --auditar   # verifica arquivos locais (tamanho + CRC32), sem internet
py -m apollo_manager --restaurar # restaura a versão anterior, se houver backup validado
py -m apollo_manager --agendar   # cria/atualiza tarefa automática do Windows
py -m apollo_manager --status-agendamento # consulta status da tarefa
py -m apollo_manager --executar-tarefa    # dispara tarefa já cadastrada
py -m apollo_manager --desagendar # remove tarefa do Windows
py -m apollo_manager --agendado  # modo sem interface (altera arquivos quando necessário)
```

Use `--config C:\...\config.json` para uma configuração separada em testes.

Para verificar o comportamento **sem instalar no Apollo**, deixe a confirmação de pasta exclusiva desmarcada e execute somente `--verificar`.

## 4. Fluxo técnico

1. Lê o JSON central. Se falhar, usa o último JSON válido salvo localmente, senão o endereço padrão do instalador.
2. Usa `HEAD` para ler `ETag`, `Last-Modified`, `Content-Length` e `Accept-Ranges` sem baixar o ZIP (GET de 1 byte como fallback para servidores sem HEAD).
3. Bloqueia versão numérica inferior à instalada e objetos com data `Last-Modified` anterior na mesma URL, a menos que `--forcar` seja usado.
4. Se a assinatura remota permanecer igual à do último pacote **publicado com sucesso**, verifica os arquivos locais pelo manifesto (existência/tamanho); se estiverem íntegros, não transfere nada. Uma auditoria completa verifica CRC32 do conteúdo mediante solicitação.
5. Caso tenha mudado, baixa com streaming para `cache\pacote.zip.part`. Se existir parte anterior da **mesma** assinatura HTTP, usa `Range` + `If-Range` para retomar, validando o `Content-Range`/`206`.
6. Compara bytes recebidos com `Content-Length`, calcula SHA-256 **local** (não é um hash oficial do fornecedor) e extrai com verificação de CRC pelo `zipfile`.
7. Extrai numa pasta *stage* ao lado do destino, rejeitando caminhos perigosos e arquivos tipo symlink, e limitando o volume extraído (15 GB por padrão).
8. Renomeia a pasta antiga como `.Atualiza.apollo-backup` e renomeia a *stage* para `Atualiza`. Em caso de erro na segunda operação, tenta restaurar a anterior.
9. Somente depois de publicar atualiza o estado, gera o manifesto da versão atual, preserva as referências de um backup anterior quando possível e registra a operação no `historico.log`.
10. Se houver falha de rede durante a transferência, tenta até 3 vezes, revalidando os metadados remotos antes de retomar. A recuperação de versões anteriores pode ser feita pelo botão da GUI ou `--restaurar`. O pacote revertido não é reinstalado automaticamente até o fornecedor publicar uma revisão diferente.

**Limitações de segurança operacional:** a troca de diretórios não é uma transação atômica de múltiplas pastas no Windows; se arquivos estiverem sendo usados, a publicação pode falhar. Um fechamento inesperado no instante exato de renomeação também pode exigir recuperação; o código tenta restaurar backups órfãos na execução seguinte. Antes do piloto, confirmar se o Apollo lê uma pasta simultaneamente e se exige preservação de alguma subpasta/arquivo.

Se houver um ZIP inválido após download completo, será necessário fazer um novo download. Downloads parciais válidos são preservados; a retomada depende do comportamento real do servidor, que anuncia `Accept-Ranges: bytes`.

## 5. Windows — execução automática (Kit 03)

A aba **Automação** permite criar, consultar, executar e remover a tarefa automática diretamente no Windows. É utilizado `pythonw.exe` da instalação atual do Python, executando o script `executar_agendado.py` pelo caminho absoluto. Não é necessário manter a GUI aberta. O agendamento é opt-in: aplicar o patch não o ativa.

A tarefa roda com permissões limitadas da **conta logada que ativou o recurso**. Portanto, **a conta deve permanecer conectada**, ainda que a GUI esteja fechada. A opção de operar sem usuário conectado será abordada na fase do instalador final, após validar caminho de instalação protegido e permissões para a pasta do Apollo. Nunca rode como SYSTEM a partir de um projeto que usuários comuns possam modificar.

Ao salvar o intervalo nas configurações, clique **Automação > Ativar / Atualizar** para aplicar a alteração ao Windows. O lock do aplicativo e a configuração `IgnoreNew` impedem execuções simultâneas. A última execução fica registrada em `agendamento_ultimo.json` e no histórico.

Para comandos, instruções de aplicação e cuidados de produção, consulte [guia de comandos](../comandos/README.md).

## 6. Arquivos e histórico

- `config.json`: configurações escolhidas na máquina;
- `config_remota_cache.json`: última URL central válida (impede regredir para fallback antigo após indisponibilidade do servidor);
- `estado.json`: última verificação e último pacote publicado, `ETag`, hora e SHA-256 calculado;
- `cache\pacote.zip.part`: download incompleto que pode ser retomado;
- `cache\pacote.zip` e `cache\pacote.zip.json`: ZIP completo e hash local para reutilização após falha na publicação;
- `manifesto_local.json` e `manifesto_backup.json`: tamanho/CRC32 esperados dos arquivos da versão atual e do último backup validado;
- `historico.log`, `historico.log.1` etc.: eventos e erros relevantes, com rotação automática;
- `agendamento_ultimo.json`: última execução automática, estado e resultado;
- `.Atualiza.apollo-backup`: backup de uma geração, guardado ao lado da pasta `Atualiza` (não dentro dela).

## 7. Testes

```powershell
py -m unittest discover -s tests -v
```

Os testes usam um servidor HTTP local com ZIPs minúsculos, em vez de baixar o pacote da Linx. Em produção, as URLs exigem HTTPS; os testes isolam deliberadamente essa validação usando mocks.

## 8. Interface revisada e empacotamento (Kit 04)

A interface mostra o número da versão do aplicativo e os dados de Status, Configurações, Automação e Histórico em painéis compactos. O botão **Copiar diagnóstico** reúne referências locais para suporte, sem URL do fornecedor nem `ETag`.

O diretório `empacotamento/` contém uma entrada de PyInstaller, dependências de build, script PowerShell para executar testes/empacotar no Windows e script Inno Setup 6. O instalador não é produzido neste ZIP: **o build e sua homologação em Windows ainda estão pendentes**. Consulte [guia de comandos](../comandos/README.md) para o procedimento, limites e migração do agendamento existente.

## 9. Antes da implantação real

- [ ] Verificar o conteúdo real do ZIP da Linx e se ele deve ser extraído na raiz ou dentro de uma subpasta.
- [ ] Confirmar que `C:\Apollo\Atualiza` contém **somente** os arquivos extraídos do pacote e que é permitido trocar a pasta integralmente.
- [ ] Testar em uma máquina piloto fora do horário de utilização do Apollo.
- [ ] Verificar comportamento quando o Apollo está aberto, incluindo arquivos em uso.
- [ ] Testar interrupção de transferência e mudança de `ETag` durante o download.
- [ ] Definir hospedagem HTTPS do JSON central e permissões de edição.
- [ ] Conceder espaço em disco suficiente para ZIP + extração temporária + backup da versão anterior.
- [ ] Se desejado, empacotar como executável/instalador depois de validar o núcleo.

## 8. Bandeja do Windows (Kit 05)

O ícone da bandeja **não substitui** o Agendador de Tarefas. Usa `pystray` e `Pillow` e pode ser ativado pelo botão **Automação > Abrir ícone agora**. O usuário pode optar por ativar **Iniciar com Windows** (registro HKCU/Run da conta atual). Não exige privilégios de administrador. O ícone permanece enquanto a sessão do usuário existir e o processo estiver aberto; o Windows pode ocultá-lo na área de ícones extras.

O menu permite abrir a interface, verificar atualizações **sem baixar**, consultar histórico, entrar nas configurações e sair da bandeja. Sair **não interrompe nem desativa** o Agendador. Uma tentativa de abrir uma segunda bandeja da mesma configuração não cria outro ícone.

A criação futura de executável já prevê embutir `assets/icons/`, o `.ico` e os módulos pystray; consulte [guia de comandos](../comandos/README.md) antes de compilar. O instalador Windows ainda não foi homologado. O início junto ao Windows é opcional e **não** é ativado apenas por aplicar este patch.


## Kit 06 — v1.0.0: versão candidata a instalação Windows

Consulte [guia de comandos](../comandos/README.md) para instruções de compilação em Windows, migração voluntária da tarefa agendada Python para o executável, roteiro de testes e limitações de homologação. O script `empacotamento/GERAR_INSTALADOR_WINDOWS.cmd` cria o instalador apenas se PyInstaller e Inno Setup puderem ser executados em Windows. O ZIP incremental **não contém instalador `.exe` pré-compilado**.
