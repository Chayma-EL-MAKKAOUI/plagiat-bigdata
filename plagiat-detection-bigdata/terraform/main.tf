# ═══════════════════════════════════════════════════════════════════════════════
#                    PLAGIAT DETECTION - MAIN TERRAFORM CONFIG
#                         DigitalOcean Droplet Deployment
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# DATA SOURCE - Récupérer la clé SSH existante sur DigitalOcean
# ═══════════════════════════════════════════════════════════════════════════════

data "digitalocean_ssh_key" "main" {
  name = var.ssh_key_name
}

# ═══════════════════════════════════════════════════════════════════════════════
# DROPLET - Machine Virtuelle principale
# ═══════════════════════════════════════════════════════════════════════════════

resource "digitalocean_droplet" "plagiat_server" {
  name     = var.droplet_name
  region   = var.region
  size     = var.droplet_size
  image    = "ubuntu-24-04-x64"
  
  ssh_keys = [data.digitalocean_ssh_key.main.id]
  
  # Monitoring DigitalOcean intégré (gratuit)
  monitoring = true
  
  # ═══════════════════════════════════════════════════════════════════════════
  # CLOUD-INIT - Provisioning automatique au premier boot
  # ═══════════════════════════════════════════════════════════════════════════
  
  user_data = <<-EOF
    #!/bin/bash
    set -e
    
    # ═══════════════════════════════════════════════════════════════════════════
    # LOGGING
    # ═══════════════════════════════════════════════════════════════════════════
    exec > >(tee /var/log/user-data.log) 2>&1
    echo "🚀 [$(date)] Starting Plagiat Detection Server Setup..."
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 1. SYSTEM UPDATE
    # ═══════════════════════════════════════════════════════════════════════════
    echo "📦 [$(date)] Updating system packages..."
    apt-get update -y
    apt-get upgrade -y
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 2. INSTALL DOCKER
    # ═══════════════════════════════════════════════════════════════════════════
    echo "🐳 [$(date)] Installing Docker..."
    
    # Install prerequisites
    apt-get install -y \
        apt-transport-https \
        ca-certificates \
        curl \
        gnupg \
        lsb-release \
        git
    
    # Add Docker's official GPG key
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    
    # Add Docker repository
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
      $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
      tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    # Install Docker
    apt-get update -y
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    
    # Enable and start Docker
    systemctl enable docker
    systemctl start docker
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 3. INSTALL DOCKER COMPOSE (standalone)
    # ═══════════════════════════════════════════════════════════════════════════
    echo "🔧 [$(date)] Installing Docker Compose..."
    curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 4. CLONE REPOSITORY
    # ═══════════════════════════════════════════════════════════════════════════
    echo "📥 [$(date)] Cloning repository..."
    cd /opt
    git clone --branch ${var.git_branch} ${var.git_repo_url} plagiat-detection
    cd plagiat-detection
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 5. CONFIGURE FIREWALL
    # ═══════════════════════════════════════════════════════════════════════════
    echo "🔒 [$(date)] Configuring firewall..."
    ufw allow 22/tcp      # SSH
    ufw allow 8501/tcp    # Streamlit
    ufw allow 9000/tcp    # MinIO API
    ufw allow 9001/tcp    # MinIO Console
    ufw allow 8085/tcp    # Spark Master UI
    ufw --force enable
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 6. LAUNCH APPLICATION
    # ═══════════════════════════════════════════════════════════════════════════
    echo "🚀 [$(date)] Starting Docker Compose..."
    cd /opt/plagiat-detection/infra
    docker-compose up -d --build
    
    # ═══════════════════════════════════════════════════════════════════════════
    # 7. DONE
    # ═══════════════════════════════════════════════════════════════════════════
    echo "✅ [$(date)] Setup complete!"
    echo "📊 Streamlit UI: http://$(curl -s ifconfig.me):8501"
    echo "📦 MinIO Console: http://$(curl -s ifconfig.me):9001"
    echo "⚡ Spark Master: http://$(curl -s ifconfig.me):8085"
  EOF

  tags = ["plagiat-detection", "bigdata", "spark", "terraform"]
}

# ═══════════════════════════════════════════════════════════════════════════════
# FIREWALL - Règles de sécurité DigitalOcean Cloud Firewall
# ═══════════════════════════════════════════════════════════════════════════════

resource "digitalocean_firewall" "plagiat_firewall" {
  name = "plagiat-detection-firewall"

  droplet_ids = [digitalocean_droplet.plagiat_server.id]

  # SSH
  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  # Streamlit UI
  inbound_rule {
    protocol         = "tcp"
    port_range       = "8501"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  # MinIO API
  inbound_rule {
    protocol         = "tcp"
    port_range       = "9000"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  # MinIO Console
  inbound_rule {
    protocol         = "tcp"
    port_range       = "9001"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  # Spark Master UI
  inbound_rule {
    protocol         = "tcp"
    port_range       = "8085"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  # Allow all outbound traffic
  outbound_rule {
    protocol              = "tcp"
    port_range            = "1-65535"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = "1-65535"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }

  outbound_rule {
    protocol              = "icmp"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }
}
