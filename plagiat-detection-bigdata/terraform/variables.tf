# ═══════════════════════════════════════════════════════════════════════════════
#                    PLAGIAT DETECTION - TERRAFORM VARIABLES
# ═══════════════════════════════════════════════════════════════════════════════

variable "do_token" {
  description = "DigitalOcean API Token"
  type        = string
  sensitive   = true
}

variable "ssh_key_name" {
  description = "Nom de la clé SSH enregistrée sur DigitalOcean"
  type        = string
  default     = "my-ssh-key"
}

variable "region" {
  description = "DigitalOcean Region"
  type        = string
  default     = "fra1"  # Francfort, Europe
}

variable "droplet_size" {
  description = "Taille de la Droplet (4 vCPU, 8GB RAM pour Spark)"
  type        = string
  default     = "s-4vcpu-8gb"
}

variable "droplet_name" {
  description = "Nom de la Droplet"
  type        = string
  default     = "plagiat-detection-server"
}

variable "git_repo_url" {
  description = "URL du repository GitHub à cloner"
  type        = string
  default     = "https://github.com/YOUR_USERNAME/plagiat-detection-bigdata.git"  # ⚠️ REMPLACER
}

variable "git_branch" {
  description = "Branche Git à utiliser"
  type        = string
  default     = "main"
}
