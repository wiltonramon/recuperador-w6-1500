# Recuperador W6-1500

Ferramenta independente em Python para recuperar o firmware do roteador Intelbras Wi-Force W6-1500 via TFTP, com configuração temporária de rede, diagnóstico da conexão e validação da imagem de recuperação.

## Download

**Versão 1.2.0 disponível.**

- [Baixar o pacote completo (ZIP)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/recuperador-w6-1500-distribuicao-v1.2.0.zip)
- [Consultar o manual ilustrado (PDF)](./Manual-de-Recuperacao-W6-1500.pdf)
- [Baixar o manual (PDF)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/Manual-de-Recuperacao-W6-1500.pdf)

Extraia todos os arquivos do ZIP para uma pasta. Execute `INICIAR.cmd` como administrador.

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
- Firmware oficial **1.25.4** (arquivo `w6-1500-1.25.4.175659.bin`), disponível na [página de firmwares da Intelbras](https://manual-bifrost.intelbras.com.br/index_ChangLogs.html), ou imagem oficial de recuperação `W61500.bin`. O firmware não faz parte deste projeto.

## Resumo do procedimento

1. Execute `INICIAR.cmd` como administrador. Escolha a opção 1 e prepare a imagem oficial 1.25.4.175659. A ferramenta aceita também o `W61500.bin` oficial de recuperação.
2. Isole o roteador: desconecte os demais cabos e desative o Wi-Fi do computador. Conecte o cabo Ethernet diretamente à **LAN 1**, não à porta WAN/Internet.
3. No menu, escolha a opção 2 (diagnóstico da conexão) e selecione a interface Ethernet correta.
4. Entre no modo de recuperação: desligue a fonte, mantenha o botão Reset pressionado, religue a fonte e aguarde 10 segundos após o LED Power acender antes de soltá-lo.
5. Após o diagnóstico bem-sucedido, escolha a opção 3 (recuperar firmware) e reinicie o modo de recuperação. Não interrompa a alimentação ou desconecte o cabo durante a transferência e os 180 segundos de espera de segurança.
6. Após a inicialização normal, mantenha o botão Reset pressionado por 20 segundos e aguarde a reinicialização. Nos testes, a recuperação não restaurou os padrões de fábrica automaticamente. Após a restauração, acesse `http://10.0.0.1` com o computador em DHCP.
7. Após concluir a recuperação e a configuração inicial, você poderá atualizar para a versão mais recente disponibilizada pela Intelbras, utilizando a interface administrativa normal do roteador. Não utilize a imagem de atualização mais recente diretamente no modo de recuperação.

## Validação

O núcleo v1.2.0 foi testado com sucesso em um W6-1500 real, usando a imagem de recuperação oficial 1.25.4. Foram enviados 10.431.528 bytes em 20.375 blocos, sem timeout de ACK registrado. Consulte o [relatório de validação](./TESTES.txt) e as [instruções em texto](./LEIA-ME.txt).

## Licença

Código distribuído sob a [licença MIT](./LICENSE).

## Aviso

Ferramenta independente, sem vínculo com a Intelbras. Utilize exclusivamente no modelo compatível e em equipamentos próprios ou cuja manutenção tenha sido autorizada. A restauração dos padrões de fábrica apaga configurações, inclusive as do provedor. Consulte o suporte do fabricante em caso de dúvida.

