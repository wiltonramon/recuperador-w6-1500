# Recuperador W6-1500

Ferramenta independente em Python para recuperar o firmware do roteador Intelbras Wi-Force W6-1500 via TFTP, com configuração temporária de rede, diagnóstico da conexão e validação da imagem de recuperação.

> **Status:** publicação da versão 1.2.0 em preparação. Os scripts, o pacote ZIP e o manual ilustrado ainda serão disponibilizados neste repositório.

## O que a ferramenta faz

- Prepara a imagem de recuperação compatível a partir do firmware oficial 1.25.4.175659, verificando o SHA-256.
- Diagnostica a comunicação com o modo de recuperação sem enviar blocos de firmware.
- Transfere a imagem validada via TFTP.
- Configura temporariamente a interface Ethernet e uma regra de firewall restrita à comunicação de recuperação, restaurando as alterações ao final.

A comunicação TFTP é implementada com a biblioteca padrão do Python. Não é necessário instalar um cliente TFTP separado, Npcap ou WinPcap.

## Requisitos

- Windows 10 ou 11.
- Python 3.12 ou superior ([download oficial](https://www.python.org/downloads/windows/)).
- Roteador Intelbras Wi-Force W6-1500 e cabo Ethernet.
- Firmware oficial compatível, obtido junto à Intelbras. O firmware não faz parte deste projeto.

## Resumo do procedimento

1. Prepare a imagem por meio da ferramenta.
2. Isole o roteador: desconecte os demais cabos e desative o Wi-Fi do computador. Conecte o cabo Ethernet diretamente à **LAN 1**, não à porta WAN/Internet.
3. Execute o inicializador como administrador e escolha o diagnóstico.
4. Entre no modo de recuperação: desligue a fonte, mantenha o botão Reset pressionado, religue a fonte e aguarde 10 segundos após o LED Power acender antes de soltá-lo.
5. Após o diagnóstico bem-sucedido, reinicie o modo de recuperação e execute a recuperação. Não interrompa a alimentação ou desconecte o cabo durante a transferência e os 180 segundos de espera de segurança.
6. Após a inicialização normal, restaure os padrões de fábrica usando o botão Reset. Nos testes, a recuperação não restaurou essas configurações automaticamente. Após a restauração, acesse `http://10.0.0.1` com o computador em DHCP.

## Validação

O núcleo v1.2.0 foi testado com sucesso em um W6-1500 real, usando a imagem de recuperação oficial 1.25.4. Foram enviados 10.431.528 bytes em 20.375 blocos, sem timeout de ACK registrado.

## Aviso

Ferramenta independente, sem vínculo com a Intelbras. Utilize exclusivamente no modelo compatível e em equipamentos próprios ou cuja manutenção tenha sido autorizada. A restauração dos padrões de fábrica apaga configurações, inclusive as do provedor. Consulte o suporte do fabricante em caso de dúvida.

