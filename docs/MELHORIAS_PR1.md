# Melhorias Necessárias — PR #1: checkout processing logic

> Documento elaborado com base na revisão do PR #1, aplicando o conceito de **Shift-Left**:
> antecipar a detecção de problemas para as fases mais iniciais do ciclo de desenvolvimento,
> reduzindo o custo de correção e aumentando a qualidade desde a origem.

---

## O que é Shift-Left?

Shift-Left é a prática de mover verificações de qualidade, segurança e conformidade para
**mais cedo no pipeline** (à esquerda da linha do tempo): do code review → para o CI →
para o pre-commit → para o editor. Quanto mais cedo um problema é detectado, menor o
custo de correção.

```
Desenvolvimento → Commit → PR/Review → CI → Deploy → Produção
◄─────────────────── Shift-Left (mover a detecção para cá)
```

---

## Melhoria 1 — Tipagem Estrita com Análise Estática (Shift-Left: Editor → Commit)

### Problema identificado no PR

`processar_tudo(cart_data, u_data)` não declara tipos. Acessos como `p['qtd']`,
`u_data['vip']` e `u_data['id']` falham silenciosamente em runtime com `KeyError` ou
`TypeError`, sem nenhuma indicação em tempo de desenvolvimento. O retorno da função pode
ser `str` ou `dict`, impossibilitando checagem estática.

O restante da codebase (`cart.py`, `models.py`) já utiliza Pydantic e type hints
consistentemente — o PR quebra esse contrato estabelecido.

### Melhoria proposta

**Adotar `mypy` com modo estrito no pre-commit hook**, bloqueando commits que não passem
na análise de tipos.

**1. Instalar e configurar mypy:**
```toml
# pyproject.toml
[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]
```

**2. Adicionar ao pre-commit:**
```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.10.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic]
```

**3. Reescrever o checkout com tipos e modelos Pydantic:**
```python
# src/models.py — adicionar
class CheckoutRequest(BaseModel):
    cart: ShoppingCart
    user_id: int
    is_vip: bool

class CheckoutResult(BaseModel):
    success: bool
    transaction_id: str | None = None
    error: str | None = None

# src/checkout.py — assinatura corrigida
def process_checkout(request: CheckoutRequest) -> CheckoutResult:
    ...
```

### Por que é Shift-Left?

Sem essa melhoria, o erro de tipo é descoberto **em produção** (runtime `KeyError`).
Com mypy no pre-commit, o erro é descoberto **antes do commit**, pelo próprio desenvolvedor,
sem custo de review ou rollback.

---

## Melhoria 2 — Varredura de Segredos no Pre-commit (Shift-Left: Editor → Commit)

### Problema identificado no PR

```python
# src/checkout.py, linha 58
"info_cartao": "XXXX-XXXX-XXXX-1234"  # dado sensível hardcoded
```

Dados de cartão e tokens hardcoded no código representam violação do **PRD §3 Segurança**
("todas as transações e dados do usuário devem ser criptografados") e de padrões PCI-DSS.
Uma vez commitado, o dado fica permanente no histórico git — mesmo após remoção no próximo
commit, permanece acessível via `git log`.

### Melhoria proposta

**Adotar `detect-secrets` ou `gitleaks` no pre-commit**, bloqueando qualquer commit que
contenha padrões de segredos (tokens, números de cartão, chaves de API, senhas).

**1. Adicionar ao pre-commit:**
```yaml
# .pre-commit-config.yaml
  - repo: https://github.com/Yelp/detect-secrets
    rev: v1.4.0
    hooks:
      - id: detect-secrets
        args: ['--baseline', '.secrets.baseline']
```

**2. Adicionar varredura de segredos ao GitHub Actions (segunda camada):**
```yaml
# .github/workflows/security.yml
- name: Secret Scanning
  uses: gitleaks/gitleaks-action@v2
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

**3. Substituir dados sensíveis hardcoded por injeção via variável de ambiente:**
```python
import os

PAYMENT_API_URL = os.environ["PAYMENT_API_URL"]
# Dados de cartão NUNCA trafegam como string — usar token do gateway (ex: Stripe Token)
```

### Por que é Shift-Left?

Sem essa melhoria, o segredo é detectado **na revisão humana do PR** (se for detectado).
Com `detect-secrets` no pre-commit, o commit é bloqueado **localmente**, antes de qualquer
push. O dado nunca chega ao repositório remoto.

---

## Melhoria 3 — Linting de Qualidade e Complexidade Ciclomática no CI (Shift-Left: Review → CI)

### Problema identificado no PR

`processar_tudo` concentra 7 responsabilidades em uma função de 60 linhas, com
aninhamento de 4 níveis de `if`, nomes de variáveis não descritivos (`val`, `x1`, `p`,
`temp`, `res`) e números mágicos (`15.50`, `0.85`, `200`, `9999`). Essas violações de
SRP e legibilidade foram detectadas apenas na revisão manual — um processo caro e sujeito
a lapsos.

### Melhoria proposta

**Adotar `ruff` (linting) + `radon` (complexidade ciclomática) no CI**, bloqueando PRs
que ultrapassem limites objetivos de qualidade antes da revisão humana.

**1. Configurar ruff:**
```toml
# pyproject.toml
[tool.ruff]
line-length = 88
select = [
    "E",   # erros PEP8
    "F",   # erros pyflakes
    "N",   # convenções de nomenclatura (N806 bloqueia variáveis como x1, val)
    "C90", # complexidade ciclomática
]

[tool.ruff.mccabe]
max-complexity = 5  # processar_tudo tem complexidade ~10 — seria bloqueada
```

**2. Adicionar ao GitHub Actions:**
```yaml
# .github/workflows/quality.yml
name: Quality Gate
on: [pull_request]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/ruff-action@v1
        with:
          args: "check src/"

  complexity:
    runs-on: ubuntu-latest
    steps:
      - run: pip install radon
      - run: radon cc src/ -n C --total-average
        # Falha se qualquer função tiver complexidade ciclomática > C (nota C = 6-10)
```

**3. Adicionar ao pre-commit (segunda camada local):**
```yaml
# .pre-commit-config.yaml
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.4.0
    hooks:
      - id: ruff
        args: [--fix]
```

### Por que é Shift-Left?

Sem essa melhoria, violações de SRP, nomes ruins e complexidade excessiva são detectados
**na revisão humana** — que é bloqueante, demorada e inconsistente entre revisores.
Com gates automáticos no CI, o PR é bloqueado **objetivamente e instantaneamente**, antes
de qualquer interação humana, com feedback preciso sobre qual regra foi violada e em qual
linha.

---

## Resumo — Pipeline Shift-Left Proposto

```
 EDITOR          PRE-COMMIT              CI (por PR)          REVISÃO HUMANA
─────────        ──────────              ───────────          ──────────────
mypy plugin  →  mypy (tipos)         →  ruff + radon      →  Foco em lógica
               detect-secrets        →  gitleaks           →  e arquitetura
               ruff --fix            →  testes unitários   →  (não em erros
                                                               óbvios)
```

Cada camada à esquerda elimina uma classe inteira de problemas antes que ela chegue à
próxima etapa, reduzindo o custo de correção e liberando a revisão humana para o que
importa: decisões de arquitetura e lógica de negócio.
