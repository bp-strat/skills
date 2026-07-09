---
name: gitops-service-versioning
description: Audit, repair, and document GitOps service version management for repositories that use Nomad, Docker, LXC, Kubernetes-style manifests, or Ansible, including image tag pinning, generated service registries, upstream drift checks, data-store dependency inventories, and documentation alignment.
---

# GitOps Service Versioning

Use this skill when a user asks about service version governance, Docker image tags, pinned versions, service version registries, drift detection, deploy reproducibility, or documentation that must reflect the real version state of an infrastructure repository.

## Core Model

Treat service version governance as four layers:

1. Desired state: deploy specs stored in Git, such as Nomad HCL, container manifests, Ansible vars, or deployment playbooks.
2. Audit engine: scripts or CI jobs that extract configured versions and compare them with upstream release sources.
3. Living registry: generated Markdown, JSON, YAML, or dashboard output that summarizes local versions, upstream versions, and drift status.
4. Published documentation: runbooks, wiki pages, whitepapers, release notes, and customer-facing material that must match the implementation.

Do not confuse image tags with service discovery tags. Image tags control deploy reproducibility; service discovery tags often control routing, monitoring, or metadata.

## Audit Workflow

1. Locate version sources:
   - container image declarations in deploy specs;
   - local image names and binary versions in playbooks or build scripts;
   - runtime probe definitions for services that are not fully declarative;
   - generated service registries such as `SERVICES_VERSIONS.md`;
   - documentation that makes claims about version governance.
2. Check image pinning:
   - flag `:latest`, `:main`, `:stable`, `:nightly`, `:canary`, and branch tags such as `main-stable`;
   - treat major-only or minor-only tags (`:2`, `:3.7`, `:v3.7`) as weak pinning unless the repository documents them as an intentional compatibility channel;
   - prefer full semantic versions, date/build tags, or immutable digests for production workloads.
3. Check registry coverage:
   - multi-task jobs must record every deployable image, not only the first image in the file;
   - templated image variables must be resolved from variables, inputs, or build metadata when possible;
   - locally built images must still have explicit version tags.
4. Check drift status:
   - upstream `Unknown` is not "up to date";
   - use distinct statuses for current, update available, using moving tag, upstream unknown, and probe failed;
   - normalize suffixes such as `-alpine`, `-ubuntu`, and `-distroless` carefully so real upgrades are not hidden.
5. Check dependency inventories:
   - extract PostgreSQL, MySQL/MariaDB, Redis/Valkey, SQLite, object storage, and queue dependencies from specs, env vars, and provisioning scripts;
   - distinguish desired versions declared in Git from active versions observed by probes;
   - include service-to-data-store relationships when incident impact matters.
6. Check documentation:
   - verify whether "strict GitOps" claims are actually enforced by the code;
   - ensure generated examples in docs match current registry output;
   - update public-facing language when the implementation is aspirational rather than complete.

Useful search commands:

```bash
rg -n 'image\s*[:=]\s*["'\"'][^"'\"']+["'\"']' .
rg -n ':latest|:main|:stable|main-stable|nightly|canary' .
rg -n 'SERVICES_VERSIONS|service versions|version registry|drift|pin|latest|upstream' .
```

## Conformance Criteria

A repository conforms to this pattern when:

- production images avoid moving tags;
- every deployable artifact has a Git-visible desired version or an explicit runtime-observed exception;
- generated registries include every deployable image in multi-container services;
- upstream unknowns are not reported as current;
- dependency inventories are materially complete for incident and recovery analysis;
- public documentation describes the real implementation, not only the target architecture;
- secrets are not introduced into Git while adding version governance.

## Repair Guidance

When improving an implementation:

- replace single-match image scans with multi-match scanning or structured parsing;
- include task/image identity when one service has multiple deployable images;
- resolve simple templated image variables from repository-local vars;
- add an explicit `Upstream unknown` status;
- extend dependency extraction for JDBC URLs, app-specific database variables, and provisioning playbooks;
- keep registry generation, docs, and examples synchronized.

Prefer narrow, truthful improvements over broad rewrites. The first goal is to make the registry accurate enough for operational decisions.

## Bundled Script

This skill includes `scripts/check-service-versions.py`, a generic reference implementation for producing a Markdown service version registry from GitOps deployment files.

Use it when the repository does not already have a version audit script, or when a local implementation needs a small, dependency-free baseline:

```bash
python3 skills/engineering/gitops-service-versioning/scripts/check-service-versions.py --root . --output SERVICES_VERSIONS.md
```

For offline or fast local inventory only:

```bash
python3 skills/engineering/gitops-service-versioning/scripts/check-service-versions.py --root . --no-upstream
```
