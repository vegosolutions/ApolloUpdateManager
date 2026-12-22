# Kit 05 — Bandeja Windows (Apollo Update Manager v0.5.0)

## Objetivo

Adicionar o ícone aprovado à janela e disponibilizar um **processo opcional de bandeja** que continua aberto enquanto o usuário estiver logado. **Não transformar a bandeja em agendador de downloads**: as atualizações automáticas continuam sob controle da tarefa do Windows (Kit 03).

## Aplicação incremental

1. **Feche a janela e saia de eventual bandeja antiga** (se existir).
2. Extraia `Apollo_Update_Manager_KIT_05_v0.5.0_PATCH.zip` **diretamente na raiz do projeto v0.4.0** e permita a substituição dos arquivos modificados.
3. Instale as novas dependências na mesma instalação Python já usada:

   ```powershell
   py -m pip install -r requirements.txt
   ```

4. Inicie a interface:

   ```powershell
   py -m apollo_manager --gui
   ```

5. Abra **Automação > Abrir ícone agora**, depois consulte a bandeja perto do relógio (ou a seta de ícones ocultos).
6. Se desejar que o ícone reapareça após entrar no Windows, clique **Iniciar com Windows**. Ative essa opção **somente após validar** que o caminho do projeto e o ambiente Python são permanentes.

## Menu da bandeja

- **Status local** (versão publicada / eventual erro da última tarefa)
- **Abrir gerenciador**: abre a aba Status em outra janela
- **Verificar atualizações (sem baixar)**: faz consulta de metadados, com notificação quando suportada
- **Visualizar histórico**: abre a aba Histórico
- **Configurações**: abre a aba Configurações
- **Sair da bandeja**: fecha o ícone; não desativa a tarefa Windows nem desabilita a inicialização no login

**Importante:** a verificação manual pela bandeja **não** baixa nem descompacta um pacote. O procedimento automático continua sob o controle do Agendador. O menu não inclui pausa do Agendador para evitar confusão com o recurso de desligar o ícone.

## Comandos

```powershell
py -m apollo_manager --tray
py -m apollo_manager --iniciar-bandeja
py -m apollo_manager --ativar-bandeja
py -m apollo_manager --status-bandeja
py -m apollo_manager --desativar-bandeja
py -m apollo_manager --gui --aba historico
```

`--ativar-bandeja` grava a entrada **HKCU\Software\Microsoft\Windows\CurrentVersion\Run / ApolloUpdateManagerTray** sob o usuário logado. Não solicita administração e não altera configuração do Agendador. Se o projeto/Python mudar de pasta, atualize o registro com **Iniciar com Windows** novamente.

## Ícones utilizados

- `assets/icons/apollo_update_manager_icon_transparent.png`: bandeja e ícone da janela
- `assets/icons/apollo_update_manager_icon.png`: fonte de arte com fundo
- `assets/icons/apollo_update_manager_icon.ico`: múltiplas resoluções para executável e instalador Windows

O build do PyInstaller foi preparado para incorporar os assets e dependências do pystray. O arquivo Inno Setup referencia o `.ico`. **O `.exe`/instalador não foi compilado ou homologado neste ambiente**; validar no Windows antes de distribuir.

## Homologação no computador piloto

- [ ] Abrir GUI v0.5.0 e confirmar o novo ícone na janela
- [ ] Abrir a bandeja sem duplicar ícones em duas execuções
- [ ] Confirmar status local e ícone visível (inclusive nos ícones ocultos)
- [ ] Testar clique para abrir Status, Histórico e Configurações
- [ ] Testar verificação *sem download* e eventual notificação
- [ ] Ativar início com Windows e verificar que o registro é reconhecido
- [ ] Fechar GUI e conferir que a bandeja permanece
- [ ] Sair da bandeja e conferir que a tarefa automática segue ativa
- [ ] Testar login/logout no computador piloto; conferir que o ícone reaparece
- [ ] Desativar início e confirmar remoção
- [ ] Testar novamente auditoria e verificação de pacote no Kit 04

## Limites conhecidos

- No piloto, o ícone exige usuário logado; a tarefa programada segue separada.
- Não há garantia de notificação visual em todo Windows; a capacidade é informada pelo backend pystray.
- Se a tarefa automática ou a GUI estiver usando o lock de atualização, a verificação do ícone pode retornar “outra execução em andamento”.
- A abertura pelo ícone pode iniciar mais de uma janela se o usuário selecionar repetidas vezes; isso não gera downloads simultâneos porque o núcleo utiliza lock.
- A presença do ícone na área visível ou na seta de ocultos é definida pelo Windows, não pelo aplicativo.
