# 🚀 Déploiement Terraform - DigitalOcean

## Prérequis

1. **Terraform** installé ([télécharger ici](https://developer.hashicorp.com/terraform/downloads))
2. **Compte DigitalOcean** avec crédits GitHub Student Developer Pack
3. **Clé SSH** ajoutée à votre compte DigitalOcean

---

## 📋 Étape 1 : Récupérer votre Token API DigitalOcean

1. Connectez-vous à [DigitalOcean](https://cloud.digitalocean.com/)
2. Allez dans **API** (menu de gauche)
3. Cliquez sur **Generate New Token**
4. Donnez un nom (ex: `terraform-plagiat`)
5. Cochez **Write** (obligatoire pour créer des ressources)
6. Copiez le token (⚠️ il ne sera affiché qu'une seule fois !)

---

## 📋 Étape 2 : Ajouter votre clé SSH à DigitalOcean

1. Allez dans **Settings** → **Security** → **SSH Keys**
2. Cliquez sur **Add SSH Key**
3. Collez votre clé publique (`~/.ssh/id_rsa.pub` ou `~/.ssh/id_ed25519.pub`)
4. Donnez un nom (ex: `my-ssh-key`)
5. **Notez ce nom**, vous en aurez besoin dans `terraform.tfvars`

---

## 📋 Étape 3 : Configurer Terraform

```bash
# Aller dans le dossier terraform
cd terraform

# Copier le fichier d'exemple
cp terraform.tfvars.example terraform.tfvars

# Éditer le fichier avec vos valeurs
# ⚠️ IMPORTANT: Remplacer do_token, ssh_key_name, et git_repo_url
```

---

## 📋 Étape 4 : Déployer

```bash
# Initialiser Terraform (télécharge le provider DigitalOcean)
terraform init

# Voir ce qui va être créé
terraform plan

# Déployer ! 🚀
terraform apply
```

Tapez `yes` quand demandé.

---

## 📊 Outputs

Après le déploiement, Terraform affiche :

```
droplet_ip       = "xxx.xxx.xxx.xxx"
streamlit_url    = "http://xxx.xxx.xxx.xxx:8501"
minio_console_url = "http://xxx.xxx.xxx.xxx:9001"
spark_master_url = "http://xxx.xxx.xxx.xxx:8085"
ssh_command      = "ssh root@xxx.xxx.xxx.xxx"
```

---

## ⏱️ Temps d'installation

Le serveur met environ **5-10 minutes** pour :
1. Installer Docker
2. Cloner le repo
3. Construire les images Docker
4. Lancer les containers

Pour suivre la progression :
```bash
ssh root@<IP> 'tail -f /var/log/user-data.log'
```

---

## 🗑️ Supprimer les ressources

```bash
terraform destroy
```

⚠️ Cela supprime la Droplet et toutes les données !

---

## 💰 Coût estimé

| Ressource | Prix/heure | Prix/mois |
|-----------|------------|-----------|
| s-4vcpu-8gb | $0.071 | ~$48 |

Avec 200$ de crédits GitHub Student → **~4 mois gratuits** 🎉

---

## 🔧 Troubleshooting

### L'application ne répond pas après 10 minutes
```bash
# Se connecter en SSH
ssh root@<IP>

# Vérifier les logs d'installation
cat /var/log/user-data.log

# Vérifier Docker
cd /opt/plagiat-detection/infra
docker-compose ps
docker-compose logs
```

### Erreur "SSH key not found"
- Vérifiez que le nom de la clé dans `terraform.tfvars` correspond exactement au nom sur DigitalOcean

### Erreur "Unauthorized"
- Vérifiez que votre token API a les permissions **Write**
- Régénérez un nouveau token si nécessaire
