# Especificação de atualização automática do AUM

## Decisão de implementação

Novas instalações usam a pasta de programas do usuário para permitir atualização sem elevação. Para instalações protegidas, a versão atual adia a troca e registra a necessidade de permissão. A migração para a pasta do usuário é manual. A recuperação de uma troca interrompida abruptamente pode exigir o auxiliar com `-Recover`, conforme `comandos/README.md`.

## Objetivo

O Linx DMS Apollo Update Manager (AUM) consulta o JSON central para descobrir uma versão mais recente de si mesmo, baixa o pacote e aplica a atualização no Windows. A atualização do AUM é independente da atualização do Linx DMS Desktop.

## Contrato do JSON central

Adicionar o objeto opcional `aum` ao documento existente. A URL definitiva do ZIP do AUM é definida no JSON central e pode ser trocada a qualquer momento. Não fixar essa URL no código. O exemplo usa endereço ilustrativo.

```json
{
  "versao": "5.19",
  "url": "https://exemplo.com/dms.zip",
  "ativo": true,
  "aum": {
    "versao": "1.1.0",
    "url": "https://exemplo.com/ApolloUpdateManager-1.1.0.zip",
    "sha256": "<64 caracteres hexadecimais>",
    "assinatura": "<assinatura Ed25519 em Base64>"
  }
}
```

Os campos existentes mantêm o significado atual. Ausência de `aum` ou campos vazios desativa a atualização do AUM. Dados incompletos ou inválidos são registrados e ignorados para o AUM, preservando a verificação do DMS. O campo `ativo: false` pausa ambos. A URL aceita HTTP e HTTPS de qualquer domínio, conforme a política atual de download. A assinatura é obrigatória para aplicar o pacote.

Assinar os bytes UTF-8 do JSON compacto com chaves ordenadas de `versao`, `url` e `sha256`, sem espaços e com `ensure_ascii=False` em Python. A assinatura usa Ed25519. A chave pública fica embutida no AUM e a privada permanece sob controle da equipe de publicação. O SHA-256 cobre o ZIP completo. O endereço e o hash assinados impedem que um JSON alterado autorize código arbitrário.

## Pacote e descoberta

Publicar um ZIP da distribuição Windows `onedir`, contendo `ApolloUpdateManager.exe` e todas as dependências na raiz. Gerar o ZIP, calcular o hash e assinar os metadados no processo de release. O ZIP deve conter um identificador de versão verificável no manifesto interno do pacote.

Consultar o objeto junto à leitura do JSON central na verificação manual e agendada, usando cache válido quando disponível. Comparar versões numéricas com `version_key` e atualizar somente quando a versão remota for maior. Nunca fazer downgrade automático. Registrar a última tentativa e aplicar espera progressiva em falhas de rede. Não bloquear a atualização do DMS por falha na atualização do AUM.

## Fallback local dos dois endereços

Guardar localmente os últimos dados válidos recebidos do JSON central para cada produto de forma independente. Para o DMS, preservar `versao` e `url`. Para o AUM, preservar `versao`, `url`, `sha256` e `assinatura`. Usar gravação atômica no diretório de dados existente e manter compatibilidade com o cache atual do DMS.

Quando o JSON estiver indisponível ou inválido, usar o último registro válido de cada produto. Validar novamente os metadados do AUM e sua assinatura antes de usar o cache. Uma seção inválida não substitui o último registro válido nem impede a atualização do cache da outra seção. A URL só entra no cache após validação dos dados correspondentes. Falhas no download do ZIP preservam o último registro válido para nova tentativa.

Na primeira execução sem cache, o DMS mantém o fallback já configurado na instalação. O AUM aguarda um JSON central válido e não tenta baixar de uma URL fixa. O estado central `ativo: false` pausa ambos e não aciona fallback para contornar a pausa.

Uma nova URL válida no JSON substitui o registro local correspondente na próxima consulta. O cache contém os últimos dados válidos recebidos, mesmo quando a versão já está instalada. Comparação de versões continua impedindo downgrade automático.

## Fluxo no Windows

1. Adquirir um bloqueio exclusivo de atualização do AUM. Se houver atualização do DMS em andamento, adiar a troca até ela terminar.
2. Baixar para uma área temporária fora da pasta de instalação. Verificar assinatura dos metadados e SHA-256 antes de extrair. Rejeitar caminhos fora da área temporária, links e arquivos acima dos limites configurados.
3. Validar estrutura e versão do pacote. Preparar um auxiliar independente da pasta que será substituída. Solicitar encerramento da interface e da bandeja e aguardar processos e tarefas em execução terminarem.
4. O auxiliar aguarda a saída do processo principal, preserva a distribuição anterior e troca a pasta completa. Se necessário, solicitar elevação do Windows para instalações em Program Files. Sem autorização, cancelar e manter a instalação anterior.
5. Reiniciar o AUM com os mesmos caminhos de configuração. Verificar a inicialização e a versão esperada por confirmação local com tempo limite. Em falha, restaurar a pasta anterior e registrar o motivo. Manter uma cópia anterior até confirmação de sucesso.
6. Preservar configurações, cache, histórico e arquivos do usuário em LocalAppData ou ProgramData. Reconciliar caminhos da tarefa agendada e da inicialização da bandeja quando necessário, respeitando a conta e as permissões existentes.

## Componentes previstos

- `apollo_manager/self_update.py` concentra leitura dos metadados, comparação, assinatura, download e preparação.
- `apollo_manager/update_helper.py` executa a troca e a recuperação fora da instalação em uso.
- `core.py` integra a leitura do JSON sem alterar o contrato do DMS.
- `gui.py` mostra versão instalada, estado e resultado. A troca pode ser adiada enquanto houver trabalho em andamento.
- `__main__.py` e `empacotamento/entrada_exe.py` oferecem a entrada do auxiliar no pacote Windows.
- `empacotamento` gera o ZIP de release, manifesto e assinatura. A chave privada nunca entra no repositório ou no executável.

## Pasta de comandos de release

Criar a pasta `comandos/` na raiz do projeto com scripts PowerShell para a equipe executar cada etapa da release. Os scripts podem reutilizar o empacotamento existente em `empacotamento/`.

| Script | Responsabilidade |
| --- | --- |
| `01-compilar-programa.ps1` | Executar os testes e compilar a distribuição Windows `onedir` do AUM. Informar a pasta gerada. |
| `02-gerar-instalador.ps1` | Gerar o instalador Windows a partir da distribuição compilada, usando Inno Setup. Informar o caminho do instalador. |
| `03-gerar-zip-atualizacao.ps1` | Gerar o ZIP de autoatualização com a distribuição completa e o manifesto de versão. Informar o caminho e o SHA-256. |
| `04-gerar-dados-json.ps1` | Receber a versão, o ZIP e a URL pública final, calcular ou conferir o SHA-256, assinar os metadados e gerar o objeto `aum` pronto para copiar. Salvar também o JSON localmente. |

Cada script deve aceitar parâmetros explícitos para versão e caminhos quando aplicáveis, validar suas entradas e retornar código de saída diferente de zero em caso de erro. Documentar exemplos de execução em `comandos/README.md`. As etapas devem usar a mesma versão e distribuição. Se a URL pública ainda não estiver definida, a quarta etapa informa o que falta e preserva os dados já calculados para conclusão posterior.

Os scripts não devem publicar arquivos nem editar o JSON do servidor. A chave privada deve ser fornecida por um mecanismo local seguro e nunca armazenada na pasta `comandos/` ou no pacote.

## Entrega dos dados para publicação

## Entrega dos dados para publicação

Após gerar e validar o pacote de atualização, o processo de release deve entregar ao responsável os dados necessários para atualizar manualmente o JSON no servidor. Não publicar nem alterar o JSON remoto automaticamente.

1. Informar o caminho do ZIP gerado, a versão do AUM e o SHA-256 calculado.
2. Informar a URL pública do ZIP quando ela estiver definida e o pacote estiver disponível nesse endereço.
3. Gerar a assinatura com a chave privada de release e entregar o objeto `aum` completo, pronto para copiar para o JSON central. A assinatura deve corresponder à URL final, à versão e ao hash entregues.
4. Se a URL final ainda não estiver disponível, entregar os dados já calculados e indicar que falta informar a URL para gerar a assinatura e o trecho final. Nunca incluir a chave privada na entrega.
5. Preservar os campos do DMS ao fornecer o JSON completo de exemplo. O responsável publica o ZIP e atualiza o JSON no servidor após conferir os dados.

O processo deve salvar também um arquivo local com o objeto `aum` final para facilitar a cópia. O critério de conclusão da release inclui conferir que o hash do ZIP e a assinatura correspondem ao objeto entregue.

## Recuperação e segurança

Persistir o estado da troca fora da instalação, com caminhos controlados e fases identificáveis. Se houver interrupção, recuperar a versão anterior antes de nova tentativa. Evitar execuções simultâneas do auxiliar. Validar caminhos e permissões antes de trocar arquivos. Registrar versão, etapa e erro sem registrar tokens ou parâmetros sensíveis de URL.

Instalações de desenvolvimento executadas por Python não se substituem automaticamente. Versões antigas sem suporte a esta funcionalidade exigem uma primeira instalação manual de uma versão compatível. A atualização automática não altera a pasta de atualizações do DMS.

## Critérios de aceitação

- JSON antigo continua funcionando e JSON novo identifica uma versão superior do AUM.
- Com o servidor indisponível, cada produto usa seu último endereço válido salvo localmente. Sem cache do AUM, a autoatualização aguarda o servidor.
- Trocar a URL central atualiza o cache correspondente. JSON incompleto, assinatura inválida ou resposta de erro preservam o cache válido anterior.
- Versões iguais ou inferiores não iniciam instalação.
- Assinatura inválida, hash incorreto, ZIP inválido ou tentativa de extração fora da pasta impedem a troca.
- Falha de rede, falta de espaço ou falta de permissão preservam a versão instalada.
- Interface, bandeja e execução agendada não trocam arquivos em uso. Falha na inicialização restaura a versão anterior.
- Configurações e histórico permanecem disponíveis após a atualização.
- Testes automatizados cobrem o contrato, a verificação criptográfica e falhas de troca. Um teste Windows com duas versões reais valida instalação, reinício e rollback.

## Decisões para publicação

A primeira versão distribuída com autoatualização e a chave de assinatura da equipe ainda precisam ser definidas. A URL do ZIP permanece em aberto até a publicação e será informada no JSON central. O exemplo local mantém o objeto vazio até essa definição.
