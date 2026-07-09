# Como fazemos a gestão de versões de serviços

Esta skill formaliza um padrão simples de governança de versões para ambientes GitOps: a versão desejada fica no Git, a auditoria compara esse estado com fontes upstream e o acompanhamento acontece por um registro vivo de versões.

## O modelo

Trabalhamos com quatro camadas:

1. **Estado desejado no Git**  
   As versões que queremos rodar ficam declaradas nos arquivos de infraestrutura: templates Nomad, manifests, playbooks Ansible, variáveis de deploy ou arquivos equivalentes.

2. **Motor de auditoria**  
   Um script ou job de CI lê esses arquivos, extrai imagens e versões, consulta fontes upstream e identifica drift.

3. **Registro vivo de versões**  
   O resultado da auditoria é salvo em um arquivo legível, como `SERVICES_VERSIONS.md`, com serviço, runtime, imagem/repositório, versão local, versão upstream e status.

4. **Documentação publicada**  
   Runbooks, wiki, whitepapers e posts precisam refletir o que o registro e o código realmente mostram.

## Onde a versão fica

Para containers, a versão normalmente fica na imagem:

```hcl
image = "ghcr.io/org/service:v1.2.3"
```

Para serviços construídos localmente, a versão deve aparecer no nome/tag da imagem gerada:

```yaml
docker_image_name: "app-example-service:0.1.0"
```

Para serviços que não têm deploy totalmente declarativo, como alguns LXC ou binários instalados no host, o repositório deve deixar claro se está registrando:

- a **versão desejada**, definida no Git;
- a **versão observada**, lida por endpoint, CLI ou probe;
- ou uma exceção documentada.

## O que evitamos

Em produção, evitamos tags móveis porque elas quebram reprodutibilidade:

- `latest`
- `main`
- `stable`
- `nightly`
- `canary`
- `main-stable`

Tags muito abertas, como `2`, `3.7` ou `v3`, são tratadas como pinagem fraca. Elas podem ser aceitáveis em alguns projetos, mas precisam estar justificadas.

O padrão preferido é usar:

- versão semântica completa, como `v1.2.3`;
- versão com build/data, quando o upstream usa esse modelo;
- digest imutável, quando precisamos de máxima reprodutibilidade.

## Como acompanhamos

O acompanhamento acontece por um registro vivo, normalmente com colunas como:

| Serviço | Runtime | Imagem/Repositório | Local/Ativa | Upstream | Status |
|---|---|---|---|---|---|
| api | Nomad | `ghcr.io/org/api` | `v1.2.3` | `v1.2.4` | Atualização disponível |
| worker | Nomad | `ghcr.io/org/worker` | `v1.2.3` | `v1.2.3` | Atualizado |
| legacy | LXC | `vendor/tool` | `1.8.0` | `Unknown` | Upstream desconhecido |

O status deve diferenciar claramente:

- atualizado;
- atualização disponível;
- usando tag móvel;
- upstream desconhecido;
- probe falhou;
- versão local desconhecida.

Um ponto importante: **upstream desconhecido não é "atualizado"**. Se não conseguimos consultar a versão upstream, o registro precisa mostrar essa incerteza.

Esta skill inclui uma versão genérica do script de checagem em `scripts/check-service-versions.py`. Ele pode ser usado como ponto de partida para gerar `SERVICES_VERSIONS.md` em repositórios que ainda não têm auditoria própria.

## Como usar o script incluído

Para gerar o registro no repositório atual:

```bash
python3 skills/engineering/gitops-service-versioning/scripts/check-service-versions.py \
  --root . \
  --output SERVICES_VERSIONS.md
```

Para fazer apenas inventário local, sem consultar Docker Hub ou GHCR:

```bash
python3 skills/engineering/gitops-service-versioning/scripts/check-service-versions.py \
  --root . \
  --output SERVICES_VERSIONS.md \
  --no-upstream
```

Para auditar outro repositório a partir de fora dele:

```bash
python3 skills/engineering/gitops-service-versioning/scripts/check-service-versions.py \
  --root /caminho/do/repositorio \
  --output /tmp/SERVICES_VERSIONS.md \
  --no-upstream
```

O script procura declarações de imagem em arquivos comuns de deploy, como templates Nomad, manifests e playbooks. A saída é uma tabela Markdown com:

- serviço;
- runtime;
- imagem ou repositório;
- versão local/desejada;
- versão upstream;
- status;
- arquivo de origem.

Quando um serviço tem múltiplas imagens, o script registra cada imagem separadamente. Quando encontra uma tag por digest (`@sha256`), marca como pinada por digest. Quando não consegue consultar upstream, usa status de upstream desconhecido em vez de assumir que o serviço está atualizado.

## O que a auditoria precisa verificar

A auditoria deve responder:

- Todos os serviços têm versão visível no Git?
- Existem tags móveis em produção?
- Jobs com múltiplas imagens registram todas as imagens?
- Imagens geradas localmente têm tag versionada?
- Variáveis de imagem são resolvidas ou marcadas como desconhecidas?
- O registro distingue versão desejada de versão observada?
- O upstream foi consultado corretamente?
- Data stores e dependências críticas estão mapeados?
- A documentação está alinhada com o estado real?

## Dependências e impacto operacional

Além das imagens, acompanhamos dependências de persistência:

- PostgreSQL;
- MySQL/MariaDB;
- Redis/Valkey;
- SQLite;
- filas;
- object storage.

Esse registro ajuda a responder perguntas de incidente:

- Quais serviços dependem de determinado banco?
- Qual cache é compartilhado por múltiplos workloads?
- Quais serviços seriam afetados em uma manutenção?
- Quais versões ativas existem nos data stores?

## Ciclo de atualização

O fluxo recomendado é:

1. Identificar atualização upstream.
2. Alterar a versão desejada no Git.
3. Rodar a auditoria.
4. Revisar o diff do registro de versões.
5. Executar deploy controlado.
6. Validar runtime e health checks.
7. Atualizar documentação e comunicado, quando aplicável.

Rollback deve ser feito pelo mecanismo do orquestrador, por uma versão anterior do job ou por reexecução de um commit anterior, mantendo dados persistentes fora do artefato versionado.

## Critério de maturidade

Consideramos o processo maduro quando:

- o Git mostra claramente o que deve rodar;
- a auditoria mostra o que está desatualizado;
- o registro cobre todos os artefatos implantáveis;
- serviços multi-container não escondem imagens secundárias;
- incertezas aparecem como incertezas;
- a documentação não promete mais do que a automação entrega.
