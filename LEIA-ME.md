# Monitor de Ports · Switch Na Mão

Bot que roda sozinho no GitHub, de hora em hora, e posta no grupo do Telegram quando:

- sai **versão nova** de um port da lista (inclusive builds automáticos como `ci-dev-build`);
- você **adiciona um port** à lista;
- você marca um port como **testado** (selo "Testado pelo Caio").

Não precisa de site nem de servidor. Custo: zero (GitHub Actions grátis).

---

## Configuração (uma vez só, ~15 min)

### 1. Criar o bot no Telegram
1. No Telegram, abra o **@BotFather** e mande `/newbot`.
2. Nome: ex. `Switch Na Mão Ports`. Usuário: precisa terminar em `bot`, ex. `switchnamao_ports_bot`.
3. O BotFather responde com um **token** (algo como `123456:ABC-...`). **Não mande esse token para ninguém**, nem em print. Ele vai só no passo 4.

### 2. Colocar o bot no grupo público
1. Adicione o bot ao grupo.
2. Torne o bot **administrador** só com a permissão de enviar mensagens (o resto pode ficar desligado). Isso evita que a Rose ou as restrições do grupo bloqueiem os avisos.
3. Mande no grupo: `/start@usuario_do_seu_bot` (pode apagar depois).

### 3. Criar o repositório no GitHub
1. Em github.com → **New repository** → nome `monitor-ports` → marque **Private** → Create.
2. Clique em **uploading an existing file** e **arraste a pasta inteira** descompactada (precisa ir junto a pasta `.github`). Commit.
   - Se a pasta `.github` não subir (o Windows esconde pastas com ponto), crie os dois arquivos na mão: **Add file → Create new file**, nome `.github/workflows/monitor.yml`, cole o conteúdo; repita para `descobrir-chat-id.yml`.

### 4. Guardar o token no GitHub
**Settings → Secrets and variables → Actions → New repository secret**
- Name: `TELEGRAM_BOT_TOKEN`
- Secret: o token do BotFather

### 5. Descobrir o ID do grupo
1. Aba **Actions → Descobrir ID do grupo → Run workflow**.
2. Abra a execução → passo "Listar grupos" → aparece `Nome do grupo -> ID: -100...`.
3. Crie outro segredo: Name `TELEGRAM_CHAT_ID`, Secret: esse número (com o sinal de menos).

### 6. Ligar o monitor
**Actions → Monitor de ports → Run workflow.**
A primeira execução só **registra** as versões atuais e não posta nada (para não encher o grupo). A partir daí, só novidades viram aviso.

---

## Uso no dia a dia (atualização manual)

Tudo é feito editando o arquivo **`ports.yml`**, pelo site do GitHub (ícone de lápis) ou pelo app **GitHub** no celular.
Ao salvar (Commit), o monitor roda **na hora**, sem esperar a próxima hora.

| Quero… | Faço… |
|---|---|
| Adicionar um port | Copio um bloco, colo no fim e troco os dados → bot posta "🆕 Novo port no monitor" |
| Dar o selo | `testado: sim` + firmware, console, nota, vídeo → bot posta "🏅 Acabei de testar" |
| Parar de monitorar sem apagar | `ativo: nao` |
| Remover | Apago o bloco |
| Port fora do GitHub | Deixo `repo:` vazio e preencho `link:` |

## Bom saber
- Para testar sem postar no grupo, rode localmente com `DRY_RUN=1 python monitor.py`.
- No máximo 15 mensagens por rodada; o que passar disso vira um resumo "E mais X atualizações".
- Se o Telegram recusar uma mensagem, a execução fica vermelha no Actions e o GitHub te avisa por e-mail.
- O arquivo `state.json` é criado e atualizado pelo próprio bot. Não precisa mexer nele.
