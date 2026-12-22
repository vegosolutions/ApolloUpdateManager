# Interface — Linx DMS Apollo Update Manager

## Diretrizes

Aplicativo Windows compacto, visual limpo, botões de altura padrão (não exagerados), textos em português, uso de `ttk` nativo e painel simples para técnicos e usuários comuns. A interface não precisa permanecer aberta para a tarefa do Agendador do Windows funcionar.

## Aba Status (implementada)

| Campo | Fonte | Observações |
|---|---|---|
| Versão instalada | `estado.json > ultimo_sucesso.remoto.versao` | Mostra `—` antes da primeira atualização |
| Última verificação | `estado.json > ultima_verificacao.em` | Exibido no fuso do Windows |
| Última instalação | `estado.json > ultimo_sucesso.concluido_em` | Diferente da última verificação |
| ETag remoto | `estado.json > ultima_verificacao.etag` | Identifica o objeto encontrado, não é hash SHA-256 |
| Fonte do endereço | `servidor`, `cache local`, `fallback da instalação` | Fonte da URL usada |
| Situação | Resultado da operação | Atualizado, novo pacote, erro, bloqueado |
| Progresso | Download/extração | Percentual transmitido ou entradas extraídas |

Ações: **Verificar agora** (somente HEAD + verificação rápida dos arquivos locais, sem baixar), **Baixar e preparar** (download, extração e publicação), **Auditar arquivos** (conferência completa por CRC32, sem internet) e **Restaurar versão anterior** (após confirmação e verificação do backup). Todas usam thread para manter a janela responsiva.

Dois novos campos: **Versão disponível p/ restaurar** e **Última auditoria**. O rollback bloqueia a reinstalação automática do mesmo pacote remoto revertido até que uma nova revisão seja publicada.

## Aba Configurações (implementada)

| Campo | Padrão | Efeito |
|---|---|---|
| Pasta local | `C:\Apollo\Atualiza` | Diretório em que o Apollo procura a atualização |
| Endereço do JSON central | Vazio | URL HTTPS ou caminho `\\servidor\pasta\versao.json` |
| URL de fallback | URL fornecida v5.19 | Utilizada somente se não existe configuração central em cache |
| Intervalo de verificação | `60` minutos | Valor de referência para criar a tarefa Windows |
| Confirmar exclusividade | Desmarcado | Habilita a publicação e substituição da pasta inteira |

Ação: **Salvar configurações**. Ao trocar a pasta, solicita confirmação adicional caso o usuário mantenha a exclusividade ativada. A lista de domínios de download permitidos é uma configuração administrativa de `config.json` e não está exposta na interface simples.

## Aba Histórico (implementada)

Leitura dos últimos eventos do arquivo de log local, botão **Atualizar histórico**.

## Etapas posteriores sugeridas (não implementadas)

- Instalador `.exe` com assistente de primeira configuração.
- Criação/alteração automática da tarefa agendada no Windows, pedindo autorização.
- Ícone na bandeja do Windows e notificações discretas em caso de falha.
- Operação de restauração com o Apollo ainda aberto: permanece **responsabilidade do operador fechar o Apollo**, pois a interface mostra apenas um aviso/confirmação e não consegue assegurar que nenhum outro processo esteja usando a pasta.
- Tratamento específico da estrutura de pastas do ZIP, após inspeção de uma versão real.
- Rotação de logs e política de remoção automática de cache e backup conforme armazenamento disponível.
- Configuração de jitter (horário aleatório) na verificação para distribuir downloads entre usuários.


## Kit 03 — aba Automação

A interface agora inclui **Automação** entre Configurações e Histórico. Mostra status da tarefa do Windows, próxima execução, última execução e resultado da última rotina silenciosa. Os botões compactos **Ativar / Atualizar**, **Executar agora** e **Desativar** usam o Agendador do Windows. A criação exige confirmação explícita, e salvar Configurações não ativa a tarefa sozinho. A sessão Windows do usuário que ativou a automação deve estar conectada no piloto; consulte [guia de comandos](comandos/README.md).

## Kit 04 — interface revisada (v0.4.0)

A aba **Status** exibe o estado principal e a barra de progresso no primeiro painel, seguido das informações da atualização em um quadro compacto. As quatro operações anteriores permanecem presentes. Um novo botão **Copiar diagnóstico** gera um resumo local para suporte (sem incluir URLs ou ETag). **Configurações** e **Automação** receberam campos organizados e mensagens de cautela mais legíveis; **Histórico** mantém os logs locais. A interface continua usando apenas `tkinter/ttk`.

O Kit 04 também traz os arquivos para criar um executável `onedir` com PyInstaller e um instalador com Inno Setup. Esses produtos precisam ser compilados e testados no Windows antes da distribuição. Veja [guia de comandos](comandos/README.md).

## Kit 05 — Bandeja do Windows

A aba **Automação** tem a seção **Ícone na bandeja do Windows**, contendo:
- **Abrir ícone agora:** inicia um processo leve, sem executar o download.
- **Iniciar com Windows:** registra o ícone no início da sessão do usuário (HKCU/Run).
- **Desativar início:** remove somente a inicialização da bandeja; a tarefa Windows continua.

Menu (clique direito no ícone): **Status local**, **Abrir gerenciador**, **Verificar atualizações (sem baixar)**, **Visualizar histórico**, **Configurações**, **Sair da bandeja**. Clique duplo abre a interface (comportamento do menu padrão). A janela utiliza o mesmo ícone visual em tamanho reduzido. O ícone pode estar na seta de ícones ocultos da bandeja, dependendo do Windows.
