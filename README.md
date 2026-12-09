# Recuperador W6-1500

**Versão 1.3.1 | 08/12/2026**

Ferramenta independente em Python para recuperar o firmware do Intelbras Wi-Force W6-1500 via TFTP. Não é um programa oficial da Intelbras.

## Distribuição

- [Baixar o pacote completo v1.3.1 (ZIP, documentação revisada em 09/12/2026)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/recuperador-w6-1500-distribuicao-v1.3.1.zip)
- [Pacote da revisão documental, conteúdo idêntico (ZIP)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/recuperador-w6-1500-distribuicao-v1.3.1-revisao-documentacao.zip)
- [Versão anterior 1.3.0 (ZIP)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/recuperador-w6-1500-distribuicao-v1.3.0.zip)
- [Versão anterior 1.2.0 (ZIP)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/recuperador-w6-1500-distribuicao-v1.2.0.zip)
- [Consultar o manual ilustrado em PDF](./Manual-de-Recuperacao-W6-1500.pdf).
- [Baixar o manual atualizado (PDF)](https://raw.githubusercontent.com/wiltonramon/recuperador-w6-1500/main/Manual-de-Recuperacao-W6-1500.pdf).
- [Instruções em texto](./LEIA-ME.txt) e [relatório de testes](./TESTES.txt).
- [Vídeo demonstrativo](https://www.youtube.com/watch?v=AyoVJ-dKQXk) (gravado com a edição anterior, o procedimento TFTP permanece o mesmo).

Extraia todos os arquivos do ZIP para uma pasta e execute `INICIAR.cmd` como administrador. O firmware proprietário **não acompanha** a ferramenta.

## Manutenção na versão 1.3.1

- Validação, resolução de caminhos, exemplos e versões centralizados em firmware_w61500.py.
- Identificação segura inclusive em caso de perfis com o mesmo tamanho.
- Simulador TFTP único, carregado somente no autoteste; testes permanecem ativos com Python -O.
- Limpeza de firewall, ARP e DHCP independente, com falha explícita e instruções de restauro se alguma etapa falhar.
- Registro resiliente a falhas de gravação, tratamento de JSON vazio/nulo e retorno correto do inicializador.
- Sem mudanças no protocolo de transferência, endereços, imagens válidas ou espera de segurança.

## Novidades da versão 1.3.0 (mantidas na 1.3.1)

- Preparador único para as duas versões conhecidas, com detecção automática pelo conteúdo, independentemente do nome do arquivo.
- Aceita firmwares originais encapsulados pela Intelbras e imagens Realtek de recuperação já extraídas.
- Valida SHA-256 do original (quando encapsulado) e da imagem, cabeçalhos Realtek, limites dos blocos, assinatura SquashFS e checksums de kernel e RootFS.
- Gera arquivos distintos para permitir coexistência, sem sobrescrever arquivos diferentes.
- Recuperador aceita as duas versões; na linha de comando também pode receber o firmware original diretamente, extraindo e validando em memória.
- Se as duas imagens preparadas estiverem presentes, o menu pede qual versão deve ser enviada. Não escolhe silenciosamente a mais recente.
- Mantida a lógica de diagnóstico WRQ/ACK 0, transferência TFTP, log, configuração de rede, firewall temporário, ARP opcional e restauração do DHCP.

## Firmwares suportados

| Versão completa | Original (bytes) | Offset de extração (bytes) | Imagem Realtek (bytes) | Saída padrão |
|---|---:|---:|---:|---|
| 1.25.4.175659 | 10.468.850 | 37.322 | 10.431.528 | `W61500.bin` |
| 1.33.19.377637 | 10.748.286 | 47.446 | 10.700.840 | `W61500-1.33.19.bin` |

**As duas imagens foram testadas com sucesso no roteador, conforme relato do autor.** As imagens de recuperação foram extraídas dos firmwares oficiais compatíveis. Isso não significa que a ferramenta ou o procedimento com a versão 1.33.19 tenham sido homologados pela Intelbras.

| Versão | SHA-256 do firmware original |
|---|---|
| 1.25.4 | `B489E5568E7C9E06ADADDAA4CD947D0F5F726763F466D06D19E3EFDAFDE7284D` |
| 1.33.19 | `3BDE018DED327CDF751627C069AB41CDB59CA5E9B9DCACA7B60867D90CEC1E89` |

| Versão | SHA-256 da imagem de recuperação |
|---|---|
| 1.25.4 | `D8FE808EFD5B5F3B6877D7D92B0D9C11A2EBC4A1D7B0591C73A8015AD5AE2F16` |
| 1.33.19 | `EA2EDFF5984D10CF4EF9FC12E3928B2D6731548A6A47DF500F58A04A760ACE38` |

Obtenha o firmware pela [página de firmwares da Intelbras](https://manual-bifrost.intelbras.com.br/index_ChangLogs.html). Apenas os arquivos que correspondem aos perfis acima são aceitos; nome de arquivo semelhante não é garantia de compatibilidade.

## Por que é necessário preparar o firmware?

O firmware disponibilizado para atualização pela interface administrativa da Intelbras contém um encapsulamento próprio, identificado pela assinatura itbs. Dentro dele está a imagem de recuperação Realtek, cujo início possui o cabeçalho de kernel cr6c e que também contém o bloco RootFS r6cr.

No modo de recuperação, a imagem a ser transmitida via TFTP deve começar no cabeçalho Realtek, não no encapsulamento Intelbras. Se o arquivo original for enviado a um cliente TFTP genérico sem preparação, os cabeçalhos ficam deslocados e o bootloader pode rejeitar a imagem. Um ACK de transferência TFTP não comprova que a imagem foi aceita para gravação ou que a memória flash foi gravada.

| Firmware | Tamanho original (bytes) | Prefixo removido (bytes) | Imagem de recuperação (bytes) |
|---|---:|---:|---:|
| 1.25.4.175659 | 10.468.850 | 37.322 | 10.431.528 |
| 1.33.19.377637 | 10.748.286 | 47.446 | 10.700.840 |

A preparação remove apenas o prefixo correspondente à versão identificada, preservando integralmente o kernel e o sistema de arquivos. A ferramenta verifica os hashes SHA-256 do original e da imagem extraída, os cabeçalhos e limites Realtek, a assinatura SquashFS e os checksums do kernel e do RootFS. O arquivo original não é alterado.

Pelo menu, use a opção 1 para gerar a imagem de recuperação antes de iniciar a opção 3. Pela linha de comando, é possível informar o arquivo original diretamente ao recuperador: ele executa a mesma preparação e validação em memória, antes de enviar os dados. Não envie o original sem essa etapa por outro cliente TFTP.

## Requisitos

- Windows 10 ou 11, Python 3.12 ou superior ([download oficial](https://www.python.org/downloads/windows/)).
- Roteador Intelbras Wi-Force W6-1500 e cabo Ethernet.
- Firmware compatível. Não são necessários Npcap, WinPcap, cliente TFTP do Windows ou bibliotecas Python adicionais.

O computador atua como cliente TFTP (IPv4 temporário 192.168.1.2/24). O bootloader do roteador atua como servidor TFTP (192.168.1.6, porta UDP inicial 69). O nome transmitido pelo protocolo é `firmware.bin`, independentemente do nome local.

## Passo a passo

1. Extraia o pacote. Coloque o firmware oficial baixado na mesma pasta da ferramenta, execute `INICIAR.cmd` como administrador e escolha a opção 1. Informe, por exemplo, `w6-1500-1.25.4.175659.bin` ou `W6-1500-1.33.19.377637.bin`. Também pode informar um caminho completo ou uma imagem já preparada.
2. Desconecte o roteador principal, a WAN e os demais cabos. Desative o Wi-Fi do computador. Conecte o cabo diretamente à **LAN 1**, não à WAN/Internet. Ordem das portas: WAN/Internet | LAN 1 | LAN 2 | LAN 3.
3. Escolha 2 (diagnóstico), selecione a Ethernet física correta e digite `DIAGNOSTICAR`.
4. Desligue a fonte, mantenha o botão **Reset** pressionado, religue a fonte e aguarde 10 segundos após o LED Power acender. Solte Reset e pressione Enter. Aguarde `ACK 0 confirmado`. O diagnóstico não envia blocos DATA.
5. Escolha 3 (recuperar). Se as duas imagens estiverem na pasta, selecione a versão desejada e confira a versão e o SHA-256 exibidos. Selecione a Ethernet e confirme `RECUPERAR`. Reinicie o modo de recuperação antes da transferência.
6. Aguarde 100% e os 180 segundos de segurança. Não desligue a fonte, desconecte o cabo nem encerre o programa. O último ACK confirma recebimento dos dados, não a gravação na memória flash.
7. Aguarde a inicialização normal. **A recuperação não restaura automaticamente os padrões de fábrica**, conforme os testes realizados. Com o roteador inicializado, pressione Reset por 20 segundos, solte e aguarde a reinicialização. Isso apaga as configurações.
8. Em DHCP, acesse `http://10.0.0.1` e configure o roteador. Só depois reconecte a rede principal e reative o Wi-Fi. Se necessário, atualize normalmente pela interface administrativa, seguindo as orientações da Intelbras.

## Uso por linha de comando

Execute na pasta da ferramenta. Para diagnosticar e recuperar, use PowerShell como administrador.

```powershell
py -3 preparar-firmware.py
py -3 preparar-firmware.py W6-1500-1.33.19.377637.bin
py -3 recuperador-w6-1500.py W61500-1.33.19.bin --validar
py -3 recuperador-w6-1500.py --diagnostico
py -3 recuperador-w6-1500.py W61500.bin
py -3 recuperador-w6-1500.py W61500-1.33.19.bin
py -3 recuperador-w6-1500.py W6-1500-1.33.19.377637.bin --validar
py -3 recuperador-w6-1500.py --autoteste
py -3 recuperador-w6-1500.py --help
```

O preparador aceita `-o` / `--saida` para um caminho personalizado. Para recuperar uma imagem em caminho personalizado, informe esse caminho diretamente ao recuperador. As opções avançadas existentes foram preservadas: `--interface`, `--manual`, `--bind-local`, `--mac`, `--sem-regra-firewall` e `--verbose`. Veja LEIA-ME.txt.

## Segurança e testes

Use exclusivamente no modelo compatível e em equipamento próprio ou autorizado. Não desative o firewall; o programa cria e remove uma regra limitada ao Python, à interface e aos IPs da recuperação. As alterações automáticas de rede só são aplicadas se a Ethernet estiver em DHCP. Um IP estático diferente não será alterado.

A restauração dos padrões de fábrica apaga as configurações, inclusive do provedor. Se houver envio de dados interrompido, mantenha a fonte ligada por pelo menos três minutos. Consulte o log e o suporte. Uma falha de limpeza retorna erro, mesmo após transferência bem-sucedida; siga as instruções do log. Não repita a gravação apenas por causa de uma falha no restauro da rede.

Os testes de regressão e o autoteste local não enviam dados ao equipamento:
```powershell
py -3 -m unittest discover -v
py -3 recuperador-w6-1500.py --autoteste
py -3 test_recuperador.py --firmware W61500-1.33.19.bin
py -3 test_firmwares_reais.py w6-1500-1.25.4.175659.bin W6-1500-1.33.19.377637.bin
```

Consulte [TESTES.txt](./TESTES.txt) para distinguir os testes em hardware anteriores dos testes de software desta versão.

## Licença

Código distribuído sob a [licença MIT](./LICENSE), Ramon Machado. Sem vínculo com a Intelbras.
