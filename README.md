# Meu Desk

Controle remoto de um PC com Windows, hospedado por você mesmo e sem limite de tempo.
Acesse por outro computador (app Windows), pelo Android (app) ou pelo Chrome ou Edge.

- Vídeo H.264 feito para atraso baixo, com qualidade que se ajusta à rede, e som do PC
- Mouse, teclado, atalhos, escolha de monitor, terminal, arquivos e texto copiado
- No Android, a tela inteira funciona como trackpad
- Uma pessoa no PC e um aparelho remoto por vez

A conexão passa pela sua rede privada do [Tailscale](https://tailscale.com), cifrada de ponta a ponta; nenhuma porta fica aberta na internet.

## Requisitos

- **PC controlado:** Windows 10 ou 11, [uv](https://docs.astral.sh/uv/) e Tailscale conectado, com MagicDNS e HTTPS ativados na conta.
  Com placa NVIDIA o vídeo usa NVENC; sem ela, o processador (libx264).
- **Para montar os apps (opcional):** Node.js 22 ou mais novo. O navegador funciona sem app nenhum.

## Instalar (uma vez)

1. No PC que será controlado, baixe e extraia o `MeuDesk-host.zip` das [versões](../../releases/latest), abra o PowerShell na pasta dele e rode:
   `powershell -ExecutionPolicy Bypass -File .\instalar.ps1`
2. Aceite o pedido de administrador e crie a senha. No fim aparece o endereço.
3. No outro aparelho, abra o endereço no Chrome ou Edge, ou baixe o app das [versões](../../releases/latest):
   - **Windows:** `MeuDesk-Setup.exe`. Já instala o Tailscale se faltar.
   - **Android 11 ou mais novo:** `MeuDesk.apk`. Se faltar o Tailscale, o app leva à Play Store.
4. Entre no Tailscale **com a mesma conta** do PC, abra o Meu Desk e digite o endereço.

A senha é pedida sempre que o app abre e não é pedida de novo até fechar.
No celular, **Lembrar a senha neste celular** deixa o campo preenchido; desmarcar apaga.

## Android

| Gesto | Efeito |
|---|---|
| Arrastar em qualquer lugar | Move o cursor a partir de onde ele está |
| Tocar | Clique |
| Tocar com dois dedos, ou segurar e soltar | Clique direito |
| Segurar e arrastar | Arrasta (janela, seleção) |
| Dois dedos arrastando | Rolagem |
| Pinça | Zoom |
| Tocar com três dedos | Clique do meio |

O botão redondo abre o menu circular; arraste-o para mudar de lugar. Com um teclado aberto, o toque nele fecha o teclado. São dois:

- **Teclado**: no celular, o do aparelho com uma fileira de Ctrl, Alt, Shift, Win, setas e F1 a F12. No PC, um teclado ABNT2 desenhado na tela.
- **Atalhos**: Print, Ctrl+C, Ctrl+V, Ctrl+S, Alt+V, Shift+Tab, Alt+Tab e outros. A lista fica em `ATALHOS`, em `web/paineis.js`.

## PC

Mouse e teclado do computador de onde você acessa são usados direto. Em **Tela cheia**, Alt+Tab e a tecla
Windows também vão para o PC remoto. Para jogos, ligue **Prender o mouse** e **Teclado por posição** em Opções.

## Ajustes e manutenção

- Qualidade, portas e pasta de arquivos: `config.toml` (reinicie depois).
- Trocar a senha: `uv run python -m meudesk senha`, depois reinicie.
- Reiniciar (PowerShell de administrador): `Stop-ScheduledTask 'Meu Desk'; Start-ScheduledTask 'Meu Desk'`
- Registro de erros: `%LOCALAPPDATA%\MeuDesk\meudesk.log`
- Remover: `desinstalar.ps1`

## PC bloqueado

> **Experimental:** testado só com bloqueio simulado. Teste com o PC ao seu lado antes de depender disto.

Com o PC bloqueado ou num aviso de administrador, a tela aparece normalmente: digite o PIN ou a senha do Windows.
Digital e rosto não funcionam de longe. Depois de reiniciar, alguém ainda precisa entrar no Windows uma vez no PC.

Quem faz isso é um ajudante em `C:\Program Files\MeuDesk`, com registros em `ajudante.log` e `lancador.log`.
Ele é uma cópia: ao mudar `meudesk/`, rode `instalar.ps1` de novo.

## Montar os apps

Para o app já vir com o seu endereço, copie `apps/endereco.exemplo.json` para `apps/endereco.json` e edite
(o Git ignora esse arquivo). Sem ele, o app pergunta na primeira abertura.

A interface vem do host, então mudar algo em
`web/` não exige remontar: basta fechar e abrir o app. Cores e botões ficam em
`web/sistema.css`, com as regras em [DESIGN-SYSTEM.md](DESIGN-SYSTEM.md).

Os apps montados saem em `apps/windows/saida` e `apps/android/saida`.

- Windows: em `apps/windows`, `npm install` e `npm run dist`
- Android: `node apps/android/montar.mjs`. Guarde `%LOCALAPPDATA%\MeuDesk\android.p12` e `android.senha`: sem eles
  não dá para atualizar o app por cima do instalado.

## Segurança

- O host só escuta em `127.0.0.1`; quem publica é o `tailscale serve`, com HTTPS e só para a sua rede.
- A senha fica como scrypt em `%LOCALAPPDATA%\MeuDesk`, fora do projeto. Erros seguidos bloqueiam novas tentativas por um tempo.
- **Quem tem a senha controla o PC inteiro:** o host roda como administrador e oferece terminal. Use uma senha longa.
- O ajudante da tela de bloqueio roda como SYSTEM e só aceita conexão local de administradores.
- Não publique o host com `tailscale funnel` nem abra a porta no roteador.

## Limites conhecidos

- Depois de **reiniciar**, é preciso entrar no Windows pessoalmente uma vez.
- Com a instalação padrão, o terminal remoto abre como administrador.
- Só texto é sincronizado ao copiar e colar; imagens vão por Arquivos.
- Controle de videogame não é repassado.

## Testes

| Comando | Prova | Não prova |
|---|---|---|
| `uv run python -m unittest testes.teste_unitario` | Senha, bloqueio e nomes de arquivo | Rede, vídeo, Windows |
| `uv run python -m unittest testes.teste_visual` | Contrastes, e tokens iguais no código, no documento e nos apps | A aparência na tela |
| `uv run python -m unittest testes.teste_bloqueio` | A troca entre host e ajudante quando o PC bloqueia, com bloqueio simulado | A tela de bloqueio real: bloqueie o PC e teste |
| `uv run python -m testes.teste_injecao` | O Windows aceita mouse e teclado injetados (pega o foco por 2 s) | Navegador |
| `python -m testes.servidor_de_teste` | Serve para testar o cliente sem mexer no PC | Injeção real |
