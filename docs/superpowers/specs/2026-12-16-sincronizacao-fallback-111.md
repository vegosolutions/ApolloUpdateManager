# AUM 1.1.1 — Sincronização do fallback

Ao consultar o JSON central, o AUM deve persistir a última URL válida do DMS em `url_fallback` da configuração local. O cache de versão e URL continua separado. A URL do AUM permanece no cache de metadados assinados.

Na abertura da interface, consultar o JSON em segundo plano e atualizar o campo de fallback quando a consulta terminar. Preservar edições ainda não salvas na tela. Verificações manuais e agendadas também sincronizam a configuração.

Falhas de rede, URL inválida, versão inválida, pausa central ou versão anterior ao cache preservam o último endereço válido. Se só houver cache válido, ele pode restaurar o fallback local. Não alterar os demais campos de configuração.

Critérios de aceitação incluem troca de URL central, persistência após reinício, uso offline e preservação de edições na interface. A versão do programa e dos comandos de release passa a 1.1.1.
