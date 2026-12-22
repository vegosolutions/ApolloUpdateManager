# Comandos de release do AUM

Execute no PowerShell com o ambiente `.venv-build` preparado e Inno Setup 6 instalado para o comando 02.

Para abrir com dois cliques, use os arquivos `.bat` de mesmo nome. Eles mantêm a janela aberta após sucesso ou erro até você pressionar uma tecla. Os arquivos `.ps1` continuam disponíveis para uso no PowerShell.

## Preparação única

Instale as dependências no ambiente de build e gere a chave em um local seguro fora do projeto. O comando solicita uma senha para criptografar a chave privada. Guarde a chave e a senha com a equipe responsável pelas releases.

```powershell
& .\.venv-build\Scripts\python.exe -m pip install -r requirements.txt -r empacotamento\requirements-build.txt
.\comandos\04-gerar-dados-json.ps1 -GerarChaves -ChavePrivada 'D:\Segredos\aum-release.pem'
```

O comando 04 usa por padrão `../AUP Chave/Privada.pem`, fora do projeto. Se a chave já existe, reutilize-a. A geração de chaves novas é necessária apenas na configuração inicial. O comando grava somente a chave pública em `apollo_manager/release_key.py`. Distribua a mesma chave pública em todas as versões que devem aceitar essas releases.

## Release

Atualize `__version__` em `apollo_manager/__init__.py` antes de compilar. Informe a mesma versão nos quatro comandos.

```powershell
.\comandos\01-compilar-programa.ps1 -Versao '1.1.3'
.\comandos\02-gerar-instalador.ps1 -Versao '1.1.3'
.\comandos\03-gerar-zip-atualizacao.ps1 -Versao '1.1.3'
# Hospede o ZIP e informe o endereço público definitivo.
.\comandos\04-gerar-dados-json.ps1 -Versao '1.1.3'
```

O comando 04 solicita a senha da chave e gera `dist/releases/<versão>/aum-json.json`. A URL padrão é `https://gwpneus.com.br/AUM/ApolloUpdateManager-<versão>.zip`. Copie o objeto `aum` para o JSON central e preserve os campos do DMS. Se a URL mudar, execute 04 novamente para gerar uma assinatura correspondente. Nenhum comando publica arquivos no servidor.

Instalações novas usam a pasta de programas do usuário para permitir a troca sem elevação. Instalações antigas em Program Files exigem migração manual para uma pasta gravável pelo usuário ou execução com permissões adequadas. Confira o agendamento e a inicialização da bandeja após migrar.

O auxiliar registra cada tentativa em `aum_updates/<id>/swap.log` no diretório de dados. Se faltar energia durante a troca e a pasta original estiver ausente, execute o `update_swap.ps1` daquela tentativa com `-Work <diretório-da-tentativa> -Recover` para restaurar o backup registrado. Revise o estado antes de executar a recuperação.
