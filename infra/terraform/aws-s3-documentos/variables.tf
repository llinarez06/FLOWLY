variable "project" {
  description = "Prefijo de nombres (p. ej. gdd)."
  type        = string
  default     = "gdd"
}

variable "environment" {
  description = "Entorno: prod, staging…"
  type        = string
}

variable "region" {
  description = "Región AWS del bucket (validar residencia de datos con cumplimiento)."
  type        = string
  default     = "us-east-1"
}

variable "vpc_id" {
  description = "VPC donde corren el backend y el worker."
  type        = string
}

variable "private_route_table_ids" {
  description = "Tablas de ruteo de las subredes privadas: el tráfico a S3 sale por el endpoint, no por Internet."
  type        = list(string)
}

variable "backend_task_role_name" {
  description = "Nombre del rol IAM de las tareas ECS/EKS del backend (sin llaves estáticas)."
  type        = string
}

variable "break_glass_role_arns" {
  description = "Roles de administración que pueden operar el bucket fuera del endpoint VPC (consola, soporte)."
  type        = list(string)
  default     = []
}

variable "object_lock_days" {
  description = "Retención WORM (Object Lock) de cada versión. 0 desactiva la retención por defecto."
  type        = number
  default     = 365
}

variable "object_lock_mode" {
  description = "GOVERNANCE (roles autorizados pueden levantarla) o COMPLIANCE (nadie, ni root)."
  type        = string
  default     = "GOVERNANCE"

  validation {
    condition     = contains(["GOVERNANCE", "COMPLIANCE"], var.object_lock_mode)
    error_message = "object_lock_mode debe ser GOVERNANCE o COMPLIANCE."
  }
}

variable "noncurrent_version_days" {
  description = "Días que se conservan las versiones reemplazadas o eliminadas antes de purgarlas."
  type        = number
  default     = 2555 # ~7 años
}

variable "log_retention_days" {
  description = "Retención de los logs de acceso del bucket."
  type        = number
  default     = 730
}
