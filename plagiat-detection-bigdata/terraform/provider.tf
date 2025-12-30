# ═══════════════════════════════════════════════════════════════════════════════
#                    PLAGIAT DETECTION - TERRAFORM PROVIDER
#                         DigitalOcean Configuration
# ═══════════════════════════════════════════════════════════════════════════════

terraform {
  required_version = ">= 1.0.0"

  required_providers {
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.34"
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════════
# PROVIDER CONFIGURATION
# Le token est passé via variable d'environnement ou fichier terraform.tfvars
# ═══════════════════════════════════════════════════════════════════════════════

provider "digitalocean" {
  token = var.do_token
}
