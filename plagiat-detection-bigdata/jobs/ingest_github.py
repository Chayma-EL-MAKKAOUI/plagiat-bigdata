#!/usr/bin/env python3
"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║              📥 GITHUB CODE INGESTION PIPELINE                                 ║
║              Télécharge du vrai code Python depuis GitHub                      ║
╚═══════════════════════════════════════════════════════════════════════════════╝

Ce script télécharge des fichiers Python depuis des repos GitHub d'algorithmes
et les upload dans le bucket MinIO 'raw-code' pour servir de base de référence.

Repos sources:
- TheAlgorithms/Python : Algorithmes classiques en Python
- keon/algorithms : Implémentations d'algorithmes

Usage:
    python ingest_github.py [--max-files 200] [--repos "owner/repo,owner/repo2"]
"""

import os
import io
import sys
import zipfile
import argparse
import logging
from datetime import datetime
from typing import List, Dict, Optional
import requests
import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

# Configuration logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

DEFAULT_REPOS = [
    "TheAlgorithms/Python",
    "keon/algorithms",
]

# Dossiers à ignorer (tests, docs, etc.)
IGNORED_PATHS = [
    "__pycache__",
    ".git",
    "test",
    "tests",
    "docs",
    "examples",
    "venv",
    ".venv",
    "node_modules",
]

# Taille minimale d'un fichier (éviter les __init__.py vides)
MIN_FILE_SIZE = 100  # bytes


# ═══════════════════════════════════════════════════════════════════════════════
# CLIENT MINIO
# ═══════════════════════════════════════════════════════════════════════════════

class MinIOClient:
    """Client MinIO pour upload des fichiers"""
    
    def __init__(self):
        self.endpoint = os.getenv("MINIO_ENDPOINT", "localhost:9000")
        self.access_key = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
        self.secret_key = os.getenv("MINIO_SECRET_KEY", "minioadmin")
        self.bucket = "raw-code"
        
        self.client = boto3.client(
            's3',
            endpoint_url=f"http://{self.endpoint}",
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            config=Config(signature_version='s3v4'),
            region_name='us-east-1'
        )
        
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self):
        """Crée le bucket s'il n'existe pas"""
        try:
            self.client.head_bucket(Bucket=self.bucket)
            logger.info(f"✓ Bucket '{self.bucket}' existe")
        except ClientError:
            try:
                self.client.create_bucket(Bucket=self.bucket)
                logger.info(f"✓ Bucket '{self.bucket}' créé")
            except Exception as e:
                logger.error(f"✗ Impossible de créer le bucket: {e}")
                raise
    
    def upload_file(self, key: str, content: bytes) -> bool:
        """Upload un fichier dans MinIO"""
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=content,
                ContentType='text/x-python'
            )
            return True
        except Exception as e:
            logger.error(f"✗ Erreur upload {key}: {e}")
            return False
    
    def list_files(self) -> List[str]:
        """Liste tous les fichiers dans le bucket"""
        try:
            response = self.client.list_objects_v2(Bucket=self.bucket)
            if 'Contents' in response:
                return [obj['Key'] for obj in response['Contents']]
            return []
        except:
            return []
    
    def get_stats(self) -> Dict:
        """Retourne les stats du bucket"""
        files = self.list_files()
        return {
            'total_files': len(files),
            'repos': list(set(f.split('/')[0] for f in files if '/' in f))
        }


# ═══════════════════════════════════════════════════════════════════════════════
# GITHUB DOWNLOADER
# ═══════════════════════════════════════════════════════════════════════════════

class GitHubDownloader:
    """Télécharge les fichiers Python depuis GitHub"""
    
    def __init__(self, token: Optional[str] = None):
        self.token = token or os.getenv("GITHUB_TOKEN")
        self.session = requests.Session()
        
        if self.token:
            self.session.headers['Authorization'] = f'token {self.token}'
            logger.info("✓ Token GitHub configuré")
        else:
            logger.warning("⚠ Pas de token GitHub - limite de 60 requêtes/heure")
    
    def download_repo_zip(self, repo: str, branch: str = "main") -> Optional[bytes]:
        """Télécharge le ZIP d'un repo GitHub"""
        
        # Essayer main puis master
        branches_to_try = [branch, "master"] if branch == "main" else [branch]
        
        for b in branches_to_try:
            url = f"https://github.com/{repo}/archive/refs/heads/{b}.zip"
            logger.info(f"📦 Téléchargement {repo} (branche: {b})...")
            
            try:
                response = self.session.get(url, timeout=60, stream=True)
                
                if response.status_code == 200:
                    # Télécharger avec progress
                    total = int(response.headers.get('content-length', 0))
                    content = b""
                    downloaded = 0
                    
                    for chunk in response.iter_content(chunk_size=8192):
                        content += chunk
                        downloaded += len(chunk)
                        if total > 0:
                            pct = (downloaded / total) * 100
                            print(f"\r   Progression: {pct:.1f}%", end="", flush=True)
                    
                    print()  # Nouvelle ligne
                    logger.info(f"✓ Téléchargé {len(content) / 1024 / 1024:.1f} MB")
                    return content
                    
            except Exception as e:
                logger.warning(f"⚠ Erreur avec branche {b}: {e}")
                continue
        
        logger.error(f"✗ Impossible de télécharger {repo}")
        return None
    
    def extract_python_files(
        self, 
        zip_content: bytes, 
        repo_name: str,
        max_files: int = 100
    ) -> List[Dict]:
        """Extrait les fichiers .py du ZIP"""
        
        files = []
        
        try:
            with zipfile.ZipFile(io.BytesIO(zip_content)) as zf:
                # Filtrer les fichiers Python
                python_files = [
                    f for f in zf.namelist() 
                    if f.endswith('.py') and not self._should_ignore(f)
                ]
                
                logger.info(f"📂 {len(python_files)} fichiers Python trouvés")
                
                # Limiter le nombre de fichiers
                python_files = python_files[:max_files]
                
                for filepath in python_files:
                    try:
                        content = zf.read(filepath)
                        
                        # Vérifier la taille minimale
                        if len(content) < MIN_FILE_SIZE:
                            continue
                        
                        # Nettoyer le chemin (enlever le préfixe du ZIP)
                        # Ex: "Python-main/algorithms/sort.py" -> "algorithms/sort.py"
                        parts = filepath.split('/', 1)
                        clean_path = parts[1] if len(parts) > 1 else parts[0]
                        
                        # Créer le nom de fichier final
                        # Format: repo_name/chemin/fichier.py
                        repo_short = repo_name.replace('/', '_')
                        final_key = f"{repo_short}/{clean_path}"
                        
                        files.append({
                            'key': final_key,
                            'content': content,
                            'size': len(content),
                            'original_path': filepath
                        })
                        
                    except Exception as e:
                        logger.warning(f"⚠ Erreur extraction {filepath}: {e}")
                        continue
                        
        except zipfile.BadZipFile:
            logger.error("✗ Archive ZIP invalide")
            return []
        
        return files
    
    def _should_ignore(self, filepath: str) -> bool:
        """Vérifie si un fichier doit être ignoré"""
        path_lower = filepath.lower()
        
        for ignored in IGNORED_PATHS:
            if f"/{ignored}/" in path_lower or path_lower.startswith(f"{ignored}/"):
                return True
        
        # Ignorer les fichiers de config/setup
        filename = filepath.split('/')[-1]
        if filename in ['setup.py', 'conftest.py', '__init__.py']:
            return True
        
        return False


# ═══════════════════════════════════════════════════════════════════════════════
# INGESTION PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

class IngestionPipeline:
    """Pipeline complet d'ingestion"""
    
    def __init__(self, max_files_per_repo: int = 100):
        self.downloader = GitHubDownloader()
        self.minio = MinIOClient()
        self.max_files_per_repo = max_files_per_repo
        self.stats = {
            'repos_processed': 0,
            'files_uploaded': 0,
            'files_failed': 0,
            'total_bytes': 0,
            'start_time': datetime.now()
        }
    
    def run(self, repos: List[str]) -> Dict:
        """Exécute le pipeline d'ingestion"""
        
        logger.info("=" * 60)
        logger.info("🚀 DÉMARRAGE INGESTION GITHUB → MINIO")
        logger.info("=" * 60)
        logger.info(f"   Repos: {repos}")
        logger.info(f"   Max fichiers/repo: {self.max_files_per_repo}")
        logger.info("=" * 60)
        
        for repo in repos:
            self._process_repo(repo)
        
        # Statistiques finales
        elapsed = (datetime.now() - self.stats['start_time']).total_seconds()
        
        logger.info("")
        logger.info("=" * 60)
        logger.info("📊 RÉSUMÉ INGESTION")
        logger.info("=" * 60)
        logger.info(f"   ✓ Repos traités: {self.stats['repos_processed']}")
        logger.info(f"   ✓ Fichiers uploadés: {self.stats['files_uploaded']}")
        logger.info(f"   ✗ Fichiers échoués: {self.stats['files_failed']}")
        logger.info(f"   📦 Volume total: {self.stats['total_bytes'] / 1024 / 1024:.2f} MB")
        logger.info(f"   ⏱ Durée: {elapsed:.1f} secondes")
        logger.info("=" * 60)
        
        # Stats MinIO
        minio_stats = self.minio.get_stats()
        logger.info(f"   📁 Total fichiers MinIO: {minio_stats['total_files']}")
        logger.info(f"   📂 Repos dans MinIO: {minio_stats['repos']}")
        logger.info("=" * 60)
        
        return self.stats
    
    def _process_repo(self, repo: str):
        """Traite un repo GitHub"""
        
        logger.info("")
        logger.info(f"{'─' * 50}")
        logger.info(f"📂 Traitement: {repo}")
        logger.info(f"{'─' * 50}")
        
        # Télécharger le ZIP
        zip_content = self.downloader.download_repo_zip(repo)
        
        if not zip_content:
            logger.error(f"✗ Échec téléchargement {repo}")
            return
        
        # Extraire les fichiers Python
        files = self.downloader.extract_python_files(
            zip_content, 
            repo,
            max_files=self.max_files_per_repo
        )
        
        if not files:
            logger.warning(f"⚠ Aucun fichier Python trouvé dans {repo}")
            return
        
        # Upload vers MinIO
        uploaded = 0
        for f in files:
            if self.minio.upload_file(f['key'], f['content']):
                uploaded += 1
                self.stats['total_bytes'] += f['size']
            else:
                self.stats['files_failed'] += 1
        
        logger.info(f"✓ {uploaded}/{len(files)} fichiers uploadés depuis {repo}")
        
        self.stats['files_uploaded'] += uploaded
        self.stats['repos_processed'] += 1


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Ingestion de code Python depuis GitHub vers MinIO"
    )
    
    parser.add_argument(
        '--max-files',
        type=int,
        default=100,
        help='Nombre max de fichiers par repo (défaut: 100)'
    )
    
    parser.add_argument(
        '--repos',
        type=str,
        default=None,
        help='Repos GitHub (séparés par virgule). Ex: "owner/repo1,owner/repo2"'
    )
    
    parser.add_argument(
        '--endpoint',
        type=str,
        default=None,
        help='Endpoint MinIO (défaut: localhost:9000)'
    )
    
    args = parser.parse_args()
    
    # Configurer l'endpoint MinIO si spécifié
    if args.endpoint:
        os.environ['MINIO_ENDPOINT'] = args.endpoint
    
    # Parser les repos
    if args.repos:
        repos = [r.strip() for r in args.repos.split(',')]
    else:
        repos = DEFAULT_REPOS
    
    # Lancer le pipeline
    try:
        pipeline = IngestionPipeline(max_files_per_repo=args.max_files)
        stats = pipeline.run(repos)
        
        if stats['files_uploaded'] > 0:
            logger.info("")
            logger.info("🎉 INGESTION TERMINÉE AVEC SUCCÈS!")
            sys.exit(0)
        else:
            logger.error("❌ Aucun fichier n'a été ingéré")
            sys.exit(1)
            
    except Exception as e:
        logger.error(f"❌ ERREUR FATALE: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
