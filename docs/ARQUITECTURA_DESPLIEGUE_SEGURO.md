# Arquitectura de despliegue seguro y almacenamiento S3

Gestor Documental Dinámico (GDD) · BitConsulting · noviembre 2026

Este documento describe cómo desplegar el GDD en hosting con los documentos en
un almacenamiento S3 cifrado, y qué controles de seguridad protegen cada capa.
Hay dos variantes con el mismo código:

| Variante | Cuándo usarla | Almacenamiento |
|---|---|---|
| **A. Nube AWS** (referencia) | El cliente acepta datos en la nube y la región elegida | Amazon S3 + KMS |
| **B. On‑premise / nube privada** | Banca u organismos que exigen que los documentos no salgan de su centro de datos | MinIO (S3 compatible) + KES/KMS |

> **Cumplimiento antes de elegir:** valide con el área de cumplimiento del
> cliente (y, en banca, con los lineamientos de SUDEBAN sobre tercerización y
> ubicación de datos) si los documentos pueden residir fuera del país, y con el
> área legal las condiciones de contratación del proveedor cloud. La variante B
> existe precisamente para cuando la respuesta es «no».

---

## 1. Vista general (variante A · AWS)

```mermaid
flowchart LR
    U[Usuarios / operadores] -->|HTTPS TLS 1.2+| CF[CloudFront + AWS WAF]
    CF -->|/ estático| S3W[(S3 frontend<br/>privado + OAC)]
    CF -->|/api/*| ALB[ALB interno<br/>TLS · ACM]
    subgraph VPC privada (3 AZ)
      ALB --> API[ECS Fargate<br/>gdd-backend]
      API --> RDS[(RDS PostgreSQL 16<br/>Multi-AZ · KMS · RLS)]
      API --> RED[(ElastiCache Redis<br/>TLS + AUTH)]
      API -->|Gateway endpoint| S3D[(S3 documentos<br/>SSE-KMS · versionado · Object Lock)]
      API --> AV[ClamAV<br/>clamd interno]
    end
    S3D --> GD[GuardDuty Malware<br/>Protection for S3]
    S3D --> LOG[(S3 logs de acceso)]
    API --> CW[CloudWatch Logs]
    CT[CloudTrail data events] -.-> S3D
    KMS[[KMS CMK<br/>rotación anual]] -.-> S3D
    KMS -.-> RDS
    SM[[Secrets Manager]] -.-> API
```

**Flujo de un documento**

1. El navegador envía el archivo a `POST /api/v1/cases/{id}/categories/{id}/documents`.
2. La API valida permisos (RBAC) y aísla por tenant (RLS en PostgreSQL).
3. `app/core/file_security.py` inspecciona el archivo **antes** de guardarlo:
   tamaño máximo, SHA‑256, tipo real por firma binaria (un `.pdf` que es un
   `.exe` se rechaza), PDF con `/Launch` bloqueado y antivirus ClamAV.
4. `app/core/storage.py` sube el objeto a S3 por el **endpoint VPC** (no sale a
   Internet) con `SSE-KMS`, el checksum SHA‑256 (S3 rechaza el objeto si llega
   alterado) y la etiqueta `tenant`.
5. Opcionalmente se ejecuta el OCR local (cédula/RIF) y se guarda la fecha de
   vencimiento.
6. Todo queda en la bitácora de auditoría **en la misma transacción**.
7. Las descargas pasan siempre por la API (`STORAGE_DOWNLOAD_MODE=stream`): se
   autoriza, se registra quién descargó y se entrega con `Cache-Control: no-store`.

---

## 2. Almacenamiento S3 de documentos

Implementado como código en `infra/terraform/aws-s3-documentos/` (validado con
`tofu validate`; ver §8 para aplicarlo).

| Control | Cómo se aplica | Riesgo que mitiga |
|---|---|---|
| Bucket privado | *Block Public Access* (las 4 opciones) + ACL desactivadas (`BucketOwnerEnforced`) | Exposición pública accidental |
| Cifrado en reposo | SSE‑KMS con CMK dedicada, rotación anual, *bucket key* | Robo de medios / acceso al almacenamiento |
| Llave restringida | La CMK solo la usa el rol del backend y **solo vía S3** (`kms:ViaService`) | Uso de la llave fuera del sistema |
| Cifrado obligatorio | La política del bucket **deniega** `PutObject` sin `aws:kms` o con otra llave | Objetos sin cifrar por error de código |
| Cifrado en tránsito | Política deniega sin TLS (`aws:SecureTransport`) y TLS < 1.2 | Interceptación |
| Integridad | SHA‑256 calculado al recibir, enviado como `ChecksumSHA256` y guardado en BD; endpoint `POST /documents/{id}/verify-integrity` | Alteración del archivo |
| Red | Gateway endpoint VPC; la política del bucket deniega acceso a objetos fuera del endpoint (salvo roles *break‑glass*) | Exfiltración con credenciales robadas |
| Mínimo privilegio | Rol de tarea con `Put/Get/Delete/PutObjectTagging` sobre el bucket y nada más; **sin llaves estáticas** | Escalamiento de privilegios |
| Versionado | Activo; un borrado crea un *delete marker* y la versión sigue recuperable | Borrado accidental o malicioso, ransomware |
| WORM | Object Lock (GOVERNANCE por defecto, COMPLIANCE si la norma lo exige) 365 días | Borrado/alteración antes del plazo de retención |
| Ciclo de vida | IA a 90 días, Glacier IR a 365, versiones antiguas purgadas a ~7 años, multipart incompleto a 7 días | Costos y retención excesiva |
| Trazabilidad | Logs de acceso S3 en bucket aparte + CloudTrail *data events* + auditoría de la aplicación | Accesos no explicados |
| Malware | ClamAV en la carga (fail‑closed con `ANTIVIRUS_REQUIRED=true`) + GuardDuty Malware Protection for S3 | Archivos maliciosos |
| Claves de objeto | `{tenant}/{caso}/{categoría}/{uuid}.ext`: sin nombres originales ni datos personales en la ruta | Fuga de información por nombres |

Variables de la aplicación (`.env`):

```dotenv
STORAGE_DRIVER=s3
S3_BUCKET=<salida bucket_name>
S3_REGION=us-east-1
S3_SSE=aws:kms
S3_KMS_KEY_ID=<salida kms_key_arn>
S3_ENDPOINT_URL=            # vacío en AWS
S3_ACCESS_KEY_ID=           # vacío: se usa el rol IAM de la tarea
S3_SECRET_ACCESS_KEY=
STORAGE_DOWNLOAD_MODE=stream
ANTIVIRUS_REQUIRED=true
CLAMAV_HOST=clamav.gdd.internal
```

---

## 3. Componentes de hosting (variante A)

| Capa | Servicio | Configuración de seguridad |
|---|---|---|
| DNS y borde | Route 53 + CloudFront | Solo HTTPS, TLS 1.2+, HSTS, certificado ACM |
| Firewall de aplicación | AWS WAF | Reglas administradas (OWASP Core, IP reputation, SQLi), *rate limit* en `/api/v1/auth/*`, bloqueo geográfico opcional |
| Frontend | S3 privado + Origin Access Control | Sin acceso directo al bucket; CSP estricta (ver `frontend/nginx.conf`) |
| Balanceo | ALB en subredes privadas | Solo acepta tráfico de CloudFront (prefix list + cabecera secreta) |
| API y worker | ECS Fargate, 2+ tareas en 2+ AZ | Imagen sin root (`USER gdd`), sistema de archivos de solo lectura salvo `/tmp`, secretos desde Secrets Manager, sin IP pública |
| OCR | Tesseract dentro de la imagen del backend | Los documentos de identidad **no** se envían a servicios externos |
| Antivirus | ClamAV (servicio ECS interno) | Firmas actualizadas por `freshclam`; acceso solo desde el backend (SG) |
| Base de datos | RDS PostgreSQL 16 Multi‑AZ | Cifrado KMS, TLS forzado (`rds.force_ssl`), RLS por tenant, backups PITR 35 días, usuario de app **no propietario** de las tablas |
| Caché | ElastiCache Redis | TLS en tránsito, AUTH, cifrado en reposo |
| Secretos | Secrets Manager | `SECRET_KEY`, credenciales BD/Redis con rotación |
| Observabilidad | CloudWatch Logs/Alarms, logs JSON con `request_id` | Alarmas: 5xx, latencia, intentos de login fallidos, cargas bloqueadas |
| Detección | GuardDuty, Security Hub, AWS Config | Reglas CIS / AWS Foundational; alertas a seguridad |
| Respaldo | AWS Backup | Copia cruzada a otra región y cuenta (bóveda con *vault lock*) |
| Acceso administrativo | SSM Session Manager | Sin bastión ni SSH; MFA obligatorio; cuentas separadas prod/no‑prod |

### Segmentación de red

- **Subredes públicas:** solo NAT Gateway (y ALB si no se usa CloudFront).
- **Subredes privadas de aplicación:** ECS (API, worker, ClamAV).
- **Subredes privadas de datos:** RDS y Redis, accesibles solo desde el SG de la API.
- Grupos de seguridad por rol; ningún recurso de datos tiene IP pública.
- Endpoints VPC para S3 (gateway), Secrets Manager, KMS, ECR, CloudWatch Logs (interface).

---

## 4. Variante B · On‑premise / nube privada (MinIO)

```mermaid
flowchart LR
    U[Usuarios intranet / VPN] -->|HTTPS| RP[Proxy inverso + WAF<br/>Nginx/ModSecurity o F5]
    subgraph DMZ
      RP
    end
    subgraph Red de aplicación
      RP --> FE[gdd-frontend<br/>Nginx]
      RP --> API[gdd-backend x2]
      API --> AV[ClamAV]
    end
    subgraph Red de datos
      API --> PG[(PostgreSQL 16<br/>réplica síncrona)]
      API --> RD[(Redis)]
      API --> MN[(MinIO distribuido<br/>4+ nodos · erasure coding)]
      MN --> KES[KES + Vault/HSM]
    end
    MN -.replicación.-> MN2[(MinIO sitio alterno)]
```

Controles equivalentes:

- **MinIO** en modo distribuido (≥ 4 nodos, *erasure coding*) con TLS entre nodos.
- **Cifrado:** SSE‑KMS con **KES** respaldado por Vault o HSM del banco
  (`MINIO_KMS_SECRET_KEY` solo para entornos de prueba).
- **Bucket privado, versionado y Object Lock** (crear el bucket con `--with-lock`).
- **Usuario de servicio** con política mínima (lo crea `infra/minio/init.sh`).
- **Replicación** a un sitio alterno (`mc replicate`) para continuidad.
- MinIO sin puertos publicados fuera de la red de datos.
- El resto (proxy con WAF, segmentación DMZ / aplicación / datos, respaldos
  cifrados fuera de línea) según los estándares del cliente.

Arranque local con MinIO y antivirus:

```bash
docker compose --profile s3 --profile antivirus up --build
# .env: STORAGE_DRIVER=s3, S3_ENDPOINT_URL=http://minio:9000, CLAMAV_HOST=clamav
```

---

## 5. Seguridad de la aplicación (ya implementada)

| Área | Control |
|---|---|
| Autenticación | JWT de 15 min + refresh rotativo con revocación en Redis; bloqueo tras 5 intentos; cambio de contraseña obligatorio en el primer acceso |
| Autorización | RBAC por módulo y acción (roles nacen vacíos); módulos nuevos: `tareas`, `workflows`, `alertas`, `reportes`, `auditoria` |
| Multi‑tenant | `tenant_id` en todas las tablas + **RLS** en PostgreSQL; el tenant se reaplica en cada transacción |
| Entrada de archivos | Lista blanca de extensiones, tipo real por firma, tamaño máximo, `/Launch` en PDF, antivirus |
| Reportes personalizados | Solo campos del catálogo; claves de metadata validadas y pasadas como parámetros (sin SQL libre) |
| Auditoría | Bitácora **append‑only** (un *trigger* bloquea UPDATE/DELETE/TRUNCATE) con **cadena de hashes** verificable (`GET /audit/verify`); IP, user‑agent y `request_id` por evento |
| Cabeceras | HSTS, `nosniff`, `X-Frame-Options: DENY`, CSP, `Cache-Control: no-store` en la API |
| Datos sensibles | El OCR corre local; el texto OCR se guarda recortado y no se expone en listados |

---

## 6. Continuidad y respaldo

| Objetivo | Propuesta |
|---|---|
| RPO | ≤ 5 min (PITR de RDS / WAL archiving + versionado S3) |
| RTO | ≤ 2 h (infraestructura como código + imágenes inmutables) |
| Respaldo de documentos | Versionado + Object Lock + replicación entre regiones/sitios |
| Respaldo de BD | Snapshots diarios cifrados, copia en otra cuenta/sitio, prueba de restauración trimestral |
| Bitácora | Exportación periódica de `auditoria_eventos` (CSV/Parquet) a almacenamiento WORM |

---

## 7. Lista de verificación antes de producción

- [ ] `APP_ENV=production` y `SECRET_KEY` aleatorio desde Secrets Manager.
- [ ] Usuario de BD de la aplicación **sin** ser propietario de las tablas (para que RLS aplique).
- [ ] `STORAGE_DRIVER=s3`, `S3_SSE=aws:kms`, `S3_KMS_KEY_ID` con la CMK del módulo Terraform.
- [ ] `ANTIVIRUS_REQUIRED=true` y ClamAV con firmas actualizadas.
- [ ] `APP_CORS_ORIGINS` solo con el dominio público.
- [ ] WAF activo, *rate limit* en autenticación y alarmas configuradas.
- [ ] CloudTrail *data events* sobre el bucket de documentos.
- [ ] Prueba de restauración de BD y de recuperación de una versión de documento.
- [ ] Prueba de penetración externa y revisión de dependencias (`pip-audit`, `npm audit`).
- [ ] Contraseña del administrador semilla cambiada y usuarios nominales creados.

---

## 8. Aplicar el módulo Terraform del bucket

```bash
cd infra/terraform/aws-s3-documentos
cp terraform.tfvars.example terraform.tfvars   # completar VPC, tablas de ruteo y rol del backend
terraform init      # o: tofu init
terraform plan
terraform apply
```

Notas:

- El rol del backend (`backend_task_role_name`) debe existir; el módulo le
  agrega la política mínima.
- Si usa AWS Backup o replicación, agregue sus roles a `break_glass_role_arns`
  (la política del bucket deniega el acceso a objetos fuera del endpoint VPC).
- `object_lock_mode = "COMPLIANCE"` es irreversible durante la retención:
  úselo solo si la norma lo exige.
- El bucket tiene `prevent_destroy`; no se puede borrar con `terraform destroy`.
