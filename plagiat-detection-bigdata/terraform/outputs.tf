# ═══════════════════════════════════════════════════════════════════════════════
#                    PLAGIAT DETECTION - TERRAFORM OUTPUTS
# ═══════════════════════════════════════════════════════════════════════════════

output "droplet_ip" {
  description = "Adresse IP publique du serveur"
  value       = digitalocean_droplet.plagiat_server.ipv4_address
}

output "droplet_id" {
  description = "ID de la Droplet"
  value       = digitalocean_droplet.plagiat_server.id
}

output "droplet_urn" {
  description = "URN de la Droplet (pour référence DigitalOcean)"
  value       = digitalocean_droplet.plagiat_server.urn
}

output "streamlit_url" {
  description = "URL de l'interface Streamlit"
  value       = "http://${digitalocean_droplet.plagiat_server.ipv4_address}:8501"
}

output "minio_console_url" {
  description = "URL de la console MinIO"
  value       = "http://${digitalocean_droplet.plagiat_server.ipv4_address}:9001"
}

output "spark_master_url" {
  description = "URL du Spark Master UI"
  value       = "http://${digitalocean_droplet.plagiat_server.ipv4_address}:8085"
}

output "ssh_command" {
  description = "Commande SSH pour se connecter au serveur"
  value       = "ssh root@${digitalocean_droplet.plagiat_server.ipv4_address}"
}

output "setup_log_command" {
  description = "Commande pour voir les logs d'installation"
  value       = "ssh root@${digitalocean_droplet.plagiat_server.ipv4_address} 'tail -f /var/log/user-data.log'"
}
