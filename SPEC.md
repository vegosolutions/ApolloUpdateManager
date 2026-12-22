# Especificação técnica

O Linx DMS Apollo Update Manager consulta um JSON central, verifica o pacote DMS e prepara uma cópia local em uma pasta exclusiva. A publicação usa uma área temporária e preserva um backup da versão anterior.

## Requisitos

- Consultar JSON HTTPS ou UNC e preservar o último endereço válido localmente.
- Baixar o ZIP do fornecedor, verificar sua estrutura e publicar na pasta configurada.
- Registrar verificações, permitir auditoria local e restauração de backup.
- Oferecer interface Windows e agendamento por usuário.
- Atualizar o AUM usando metadados assinados com Ed25519 e SHA-256 do pacote.

## Histórico técnico

As especificações e os planos por mudança estão em [docs/superpowers](docs/superpowers/). Os documentos dos kits anteriores permanecem no projeto como histórico.
