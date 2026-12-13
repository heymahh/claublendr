<img src="docs/icon.png" width="96" alt="Ícone do Claublendr">

# Claublendr

Converse com o Claude dentro do Blender e deixe ele mexer na sua cena: trocar materiais, ajustar medidas, criar móveis, conferir posições. Funciona com a sua assinatura do Claude (Pro ou Max), sem chave de API paga.

> O Claublendr é um projeto independente. Ele funciona com o Claude, mas não é feito, mantido nem endossado pela Anthropic. Claude é uma marca da Anthropic, e Blender é uma marca da Blender Foundation.

Por Mauricio Steiguer ([@heymahh](https://buymeacoffee.com/heymahh)).

![Janela do Claublendr por cima do Blender, corrigindo uma faixa de luz que atravessava um armário](docs/screenshot.png)

## Dois add-ons

| Add-on | Onde aparece | Como você escreve |
|---|---|---|
| **Claublendr** (`claude_janela`) | Aba "Claublendr" na barra lateral (N) do 3D Viewport | Abre uma janela própria, que fica por cima do Blender, com caixa de texto de verdade, balões de conversa, colar imagem (Ctrl+V) e anexos |
| **Claublendr Painel** (`claude_chat`) | Aba "Claublendr Painel" na barra lateral (N) | Tudo dentro do painel do Blender |

Os dois usam o mesmo motor. Você pode instalar um ou os dois.

## O que dá para fazer

- Pedir mudanças na cena em português, por exemplo "deixe o sofá cinza claro" ou "suba a prateleira 10 cm".
- Escolher o alvo: ambiente (coleção), móvel (objeto) e componente (material, modificador ou peça), ou usar o que estiver selecionado.
- Anexar imagens de referência (PNG, JPG, WebP), colar prints e mandar um print da vista.
- Mandar um link ou o nome de um produto: o Claude pesquisa na internet as medidas reais antes de modelar.
- Ver os passos que o Claude está fazendo enquanto responde.

## Requisitos

- **Blender 5.1 ou mais novo** (testado no 5.3).
- **Add-on oficial "MCP" da Blender Lab** ativado no Blender, e a extensão **Blender** instalada no app Claude Desktop. Veja <https://www.blender.org/lab/mcp-server/>.
- **Uma assinatura do Claude** (Pro ou Max) e o **Claude Code** instalado. Veja o passo a passo em [Entrar na sua conta](#entrar-na-sua-conta).
- Só para o Claublendr (janela): **Python 3 para Windows** com tkinter (o instalador do python.org já traz). O Pillow é opcional e serve para colar imagens e desenhar o ícone.

Por enquanto o plugin foi feito e testado só no **Windows**.

## Instalação

1. Baixe este repositório e compacte a pasta do add-on que quiser (`claude_janela` ou `claude_chat`) num `.zip`.
2. No Blender: **Edit › Preferences › Get Extensions › ▾ › Install from Disk...** e escolha o `.zip`.
3. No 3D Viewport, aperte **N** e abra a aba do add-on.
4. Na primeira vez, entre na sua conta do Claude (veja abaixo).

## Entrar na sua conta

O Claublendr não pede senha nem chave. Ele usa o login do Claude Code, o programa oficial da Anthropic que roda o Claude no seu computador.

1. **Instale o Claude Code.** Abra o PowerShell (menu Iniciar, digite "PowerShell") e cole este comando:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

   Espere terminar. A instalação fica um tempo sem mostrar nada, então não feche a janela. Quem já usa Node.js também pode instalar com `npm install -g @anthropic-ai/claude-code`.
2. **Reabra o Blender** e abra a aba **Claublendr** (tecla **N** no 3D Viewport).
3. Se você ainda não estiver conectado, a aba mostra o cartão "Conecte sua conta do Claude". Clique em **Entrar**.
4. Abre uma janela preta e, logo depois, o navegador, na página de login do Claude. Entre com a mesma conta da sua assinatura e autorize o acesso.
5. Volte ao Blender. O plugin confere sozinho a cada 3 segundos e, quando der certo, o cartão some. Se não sumir, clique em **Já entrei, verificar**.

Você só faz isso uma vez. O login fica guardado pelo próprio Claude Code no seu computador, nunca no plugin nem no arquivo do Blender. Se você já usa o Claude Code e está logado nele, o Claublendr já funciona sem nenhum passo.

Para sair da conta ou trocar de conta, abra a engrenagem ⚙ no topo da janela e clique em **Sair da conta**. Na barra lateral do Blender, a conta conectada aparece embaixo do botão da janela, com um botão **Sair**. Depois é só clicar em **Entrar** de novo.

Mais detalhes e solução de problemas na [documentação do Claude Code](https://code.claude.com/docs/en/setup).

## Como funciona

O add-on roda o Claude Code em segundo plano (`claude -p`), com o login da sua assinatura e acesso apenas às ferramentas do servidor MCP do Blender e à pesquisa na internet. O Blender continua funcionando enquanto o Claude responde.

No Claublendr, a janela é um programa separado (tkinter) que conversa com o Blender por um servidor local em `127.0.0.1`, protegido por um token gerado a cada abertura.

A conversa fica salva na pasta de configuração do Blender (`config/claude_chat` ou `config/claude_janela`), nunca no repositório.

## Apoie

Se o plugin te ajudou, você pode me pagar um café: <https://buymeacoffee.com/heymahh>

## Licença

GPL-3.0-or-later, como o Blender e o add-on MCP da Blender Lab.
