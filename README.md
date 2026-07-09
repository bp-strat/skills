# BP STRAT Skills

Coleção pública de skills da BP STRAT para apoiar agentes de IA em fluxos técnicos repetíveis, com foco em engenharia, operação, governança e documentação.

## Skills

### Engineering

- [gitops-service-versioning](skills/engineering/gitops-service-versioning/SKILL.md) - Auditoria e melhoria de governança de versões de serviços em repositórios GitOps.

## Como usar

Cada skill fica em `skills/<categoria>/<nome>/SKILL.md`.

A skill principal deste repositório, `gitops-service-versioning`, orienta agentes a:

- auditar tags de imagens Docker/Nomad;
- identificar uso de tags móveis como `latest`, `main`, `stable` e equivalentes;
- verificar cobertura de inventários como `SERVICES_VERSIONS.md`;
- comparar versões locais contra upstream;
- revisar dependências de bancos/cache em registros operacionais;
- alinhar documentação técnica, press releases e whitepapers com a implementação real.

Para uma explicação em linguagem operacional, consulte [Como fazemos a gestão de versões de serviços](skills/engineering/gitops-service-versioning/explain.md).

A skill também inclui um script de referência em [scripts/check-service-versions.py](skills/engineering/gitops-service-versioning/scripts/check-service-versions.py) para gerar um registro Markdown de versões a partir dos arquivos de deploy.

## Repositório

Este repositório está publicado em:

https://github.com/bp-strat/skills
