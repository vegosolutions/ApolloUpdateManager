# Linx DMS Apollo Update Manager

![Linx DMS Apollo Update Manager](design/ApolloUpdateManager-github.png)

[English](README.en-US.md) · [Releases](https://github.com/vegosolutions/ApolloUpdateManager/releases)

Gerenciador Windows para baixar e preparar atualizações do Linx DMS Desktop a partir de uma URL central. Inclui interface, agendamento, histórico, auditoria local e autoatualização assinada.

## Instalação e uso

Baixe o instalador em Releases quando houver uma versão publicada. Abra o aplicativo, configure a pasta exclusiva de atualizações e informe a URL HTTPS do JSON central. Na aba Automação, ative o agendamento para o usuário atual.

**Atenção:** a publicação substitui a pasta de destino inteira. Use uma pasta exclusiva, faça backup e valide em uma máquina de teste antes de ativar o agendamento. A tarefa depende de uma sessão de usuário conectada e de permissões de escrita no destino.

O JSON central pode conter os campos abaixo. Substitua os endereços de exemplo pelos seus.

```json
{
  "versao": "5.19",
  "url": "https://example.com/dms.zip",
  "ativo": true
}
```

O último endereço válido é salvo localmente para uso quando o JSON estiver indisponível. A seção opcional `aum` contém versão, URL, SHA-256 e assinatura Ed25519 para autoatualização. A chave privada deve permanecer fora do repositório.

## Desenvolvimento

Requer Windows e Python 3.11+ com Tkinter. O Inno Setup 6 é necessário para gerar o instalador.

```powershell
py -m venv .venv-build
& .\.venv-build\Scripts\python.exe -m pip install -r requirements.txt -r empacotamento\requirements-build.txt
& .\.venv-build\Scripts\python.exe -m unittest discover -s tests
& .\.venv-build\Scripts\python.exe -m apollo_manager --gui
```

Os scripts em [comandos](comandos/README.md) compilam o programa, geram o instalador e o ZIP, e assinam os metadados da release. Configure uma chave própria antes de compilar uma release. A chave pública fica em `apollo_manager/release_key.py`. Nunca publique a chave privada.

## Estrutura e limitações

- `apollo_manager/` contém a interface, o atualizador e a automação Windows.
- `tests/` contém testes automatizados com pacotes pequenos e servidores locais.
- `empacotamento/` e `comandos/` contêm os recursos de distribuição.
- `docs/` contém especificações e planos técnicos.

O aplicativo acessa o JSON por HTTPS ou caminho UNC e baixa o ZIP por HTTP ou HTTPS. Prefira HTTPS. A atualização do AUM exige permissão de escrita no diretório de instalação. Interrupções abruptas podem exigir recuperação manual, descrita em [comandos/README.md](comandos/README.md).

Este projeto é independente do fornecedor do DMS. Marcas e pacotes de terceiros pertencem aos respectivos titulares e não são distribuídos por esta licença.

## Licença

[MIT](LICENSE)
