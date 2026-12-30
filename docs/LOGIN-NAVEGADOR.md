# Login do instalador pelo navegador: o que falta no site

O instalador do Phantasie Translate já tem o botão **Continuar com a conta Phantasie**, para quem entra com Google ou Discord e não tem senha. Ele abre o site no navegador, a pessoa entra e o site devolve o login ao instalador.

O botão fica escondido até o site ter as rotas abaixo. Assim que elas forem publicadas, ele aparece sozinho, sem precisar lançar outra versão do instalador.

## Como funciona

1. O instalador abre uma porta temporária no próprio computador (`127.0.0.1`) e abre no navegador `/api/auth/installer/authorize`.
2. Se a pessoa não estiver logada, o site mostra Google e Discord, e depois do login volta para essa mesma página.
3. O site pergunta "Conectar o instalador à conta Fulano?". A pessoa confirma.
4. O site cria um código de uso único e redireciona para `http://127.0.0.1:<porta>/callback`.
5. O instalador troca o código por uma sessão, direto com o site.

## Rotas

### `GET /api/auth/installer`

Responde `200` com `{"available": true}`. É o que faz o botão aparecer, então publique esta por último.

### `GET /api/auth/installer/authorize`

| Parâmetro | Formato |
|---|---|
| `port` | número de 1024 a 65535 |
| `state` | 43 caracteres `A-Z a-z 0-9 _ -` |
| `code_challenge` | 43 caracteres `A-Z a-z 0-9 _ -` |

- Parâmetro fora do formato: `400`.
- Sem sessão: página com os botões Google e Discord. Quem usa e-mail e senha já entra direto pelo instalador.
- Com sessão: página de confirmação com o nome da conta e os botões Conectar e Cancelar.

### `POST /api/auth/installer/authorize`

Recebe o formulário da confirmação, com os mesmos três parâmetros e `action`.

- Conectar: `303` para `http://127.0.0.1:<port>/callback?code=<código>&state=<state>`
- Cancelar: `303` para `http://127.0.0.1:<port>/callback?error=cancelled&state=<state>`

### `POST /api/auth/installer/token`

Recebe `{"code": "...", "code_verifier": "..."}` em JSON.

- Certo: `200` com `{"ok": true}` e o **mesmo `Set-Cookie` de sessão** que `/api/auth/login` envia.
- Código inválido, usado ou vencido: `400` com `{"error": "Este login expirou. Tente de novo."}`. O instalador mostra esse texto.

## Mudança no callback do Google e do Discord

Hoje `/api/auth/callback/<provedor>` termina no site. Ele precisa voltar para a página do instalador quando o login começou lá. No exemplo, `authorize` guarda os parâmetros no cookie `pt_installer`. No fim do callback, depois de criar a sessão:

```js
const back = installerReturn(request);   // null em um login normal
if (back) {
  // use back.location no lugar do redirecionamento de sempre
  // e envie também back.clearCookie, além do cookie de sessão
}
```

## Código de exemplo

Não conheço o código do servidor, então `deps` reúne o que você precisa ligar às funções que já existem:

- `getUser(request)`: usuário da sessão atual, ou `null`.
- `sessionCookie(userId)`: cria uma sessão **nova** e devolve o texto do `Set-Cookie`. Sendo nova, sair no instalador não desconecta o navegador.
- `saveCode(hash, dados)`: guarda o código no banco.
- `takeCode(hash)`: lê **e apaga** em uma única operação, para o código não valer duas vezes. Em SQL: `DELETE FROM installer_codes WHERE hash = ? RETURNING *`. Evite Cloudflare KV aqui, porque ele não garante isso.

```js
const TOKEN = /^[A-Za-z0-9_-]{43}$/;
const CODE_TTL = 60_000; // 1 minuto

const b64url = bytes => btoa(String.fromCharCode(...new Uint8Array(bytes)))
  .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const sha256 = async text =>
  b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const json = (data, status = 200, headers = {}) => new Response(JSON.stringify(data), {
  status, headers: { "content-type": "application/json", "cache-control": "no-store", ...headers },
});
const page = (body, headers = {}) => new Response(
  `<!doctype html><html lang="pt-BR"><meta charset="utf-8">
   <meta name="viewport" content="width=device-width"><title>Conectar instalador</title>
   <body>${body}</body></html>`, { headers: {
    "content-type": "text/html; charset=utf-8",
    "cache-control": "no-store",
    "referrer-policy": "same-origin",
    // impede que outro site mostre esta página escondida em um quadro
    "content-security-policy": "frame-ancestors 'none'",
    "x-frame-options": "DENY",
    ...headers,
  } });

function readParams(source) {
  const port = Number(source.get("port"));
  const state = source.get("state") || "";
  const challenge = source.get("code_challenge") || "";
  if (!Number.isInteger(port) || port < 1024 || port > 65535) return null;
  if (!TOKEN.test(state) || !TOKEN.test(challenge)) return null;
  return { port, state, challenge };
}

export function installerReturn(request) {
  const raw = /(?:^|;\s*)pt_installer=([^;]+)/.exec(request.headers.get("cookie") || "")?.[1];
  if (!raw) return null;
  let params = null;
  try { params = readParams(new URLSearchParams(decodeURIComponent(raw))); } catch {}
  if (!params) return null;
  const query = new URLSearchParams({
    port: params.port, state: params.state, code_challenge: params.challenge,
  });
  return {
    location: `/api/auth/installer/authorize?${query}`,
    clearCookie: "pt_installer=; Path=/api/auth; Max-Age=0; HttpOnly; Secure; SameSite=Lax",
  };
}

// Devolve uma Response, ou null se a rota não for do instalador.
export async function handleInstaller(request, deps) {
  const url = new URL(request.url);
  const route = `${request.method} ${url.pathname}`;

  if (route === "GET /api/auth/installer") return json({ available: true });

  if (route === "GET /api/auth/installer/authorize") {
    const p = readParams(url.searchParams);
    if (!p) return json({ error: "Pedido inválido." }, 400);
    const user = await deps.getUser(request);
    if (!user) {
      const keep = encodeURIComponent(url.searchParams.toString());
      return page(`<h1>Entrar no instalador</h1>
        <p><a href="/api/auth/oauth/google?intent=login">Continuar com Google</a></p>
        <p><a href="/api/auth/oauth/discord?intent=login">Continuar com Discord</a></p>
        <p>Usa e-mail e senha? Entre direto pelo instalador.</p>`,
        { "set-cookie": `pt_installer=${keep}; Path=/api/auth; Max-Age=600; HttpOnly; Secure; SameSite=Lax` });
    }
    return page(`<h1>Conectar o instalador?</h1>
      <p>O Phantasie Translate vai entrar na conta <b>${esc(user.username)}</b>.</p>
      <p>Só confirme se você acabou de clicar em entrar no instalador.</p>
      <form method="post" action="/api/auth/installer/authorize">
        <input type="hidden" name="port" value="${p.port}">
        <input type="hidden" name="state" value="${p.state}">
        <input type="hidden" name="code_challenge" value="${p.challenge}">
        <button name="action" value="connect">Conectar</button>
        <button name="action" value="cancel">Cancelar</button>
      </form>`);
  }

  if (route === "POST /api/auth/installer/authorize") {
    // só aceita o formulário vindo do próprio site
    if (request.headers.get("origin") !== url.origin) return json({ error: "Origem inválida." }, 403);
    const form = await request.formData();
    const p = readParams(form);
    const user = await deps.getUser(request);
    if (!p || !user) return json({ error: "Pedido inválido." }, 400);
    const query = new URLSearchParams({ state: p.state });
    if (form.get("action") === "connect") {
      const code = b64url(crypto.getRandomValues(new Uint8Array(32)));
      await deps.saveCode(await sha256(code), {
        userId: user.id, challenge: p.challenge, expires: Date.now() + CODE_TTL,
      });
      query.set("code", code);
    } else {
      query.set("error", "cancelled");
    }
    return new Response(null, { status: 303, headers: {
      location: `http://127.0.0.1:${p.port}/callback?${query}`,
      "cache-control": "no-store", "referrer-policy": "no-referrer",
    } });
  }

  if (route === "POST /api/auth/installer/token") {
    const body = await request.json().catch(() => null);
    const saved = typeof body?.code === "string" ? await deps.takeCode(await sha256(body.code)) : null;
    const valid = saved && saved.expires > Date.now()
      && typeof body.code_verifier === "string"
      && await sha256(body.code_verifier) === saved.challenge;
    if (!valid) return json({ error: "Este login expirou. Tente de novo." }, 400);
    return json({ ok: true }, 200, { "set-cookie": await deps.sessionCookie(saved.userId) });
  }

  return null;
}
```

O visual das páginas está cru de propósito; use o estilo do site.

## Cuidados

- O redirecionamento só pode ir para `http://127.0.0.1:<porta>/callback`. Nunca aceite um endereço completo vindo da URL.
- Não pule a página de confirmação, mesmo com a pessoa já logada.
- Se o site ganhar uma política CSP com `form-action`, inclua `http://127.0.0.1:*`, ou o navegador bloqueia a volta ao instalador.
- Não registre `code` nem `code_verifier` em logs.

## Como testar

1. Publique as rotas e abra a janela de login do instalador. O botão deve aparecer.
2. Entre com Google, saia da conta no instalador e repita com Discord.
3. Repita já logado no site: deve ir direto para a confirmação.
4. Clique em Cancelar no site: o instalador mostra "O login foi cancelado no site."
5. Saia da conta no instalador e confira que o navegador continua logado.
