#!/usr/bin/env python3
"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║              📥 BULK INGESTION PIPELINE - TheAlgorithms/Python                 ║
║              Télécharge 500+ fichiers Python pour le Data Lake                 ║
╚═══════════════════════════════════════════════════════════════════════════════╝

Ce script télécharge le dépôt TheAlgorithms/Python complet et upload
tous les fichiers .py dans MinIO pour créer une base de référence massive.

Usage:
    python ingest_bulk.py [--min-files 500] [--dry-run]
    
    # Depuis Docker:
    docker exec spark-master python /opt/spark/jobs/ingest_bulk.py
"""

import os
import io
import sys
import zipfile
import argparse
import logging
import time
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

# URL du ZIP du repo TheAlgorithms/Python
REPO_ZIP_URL = "https://github.com/TheAlgorithms/Python/archive/refs/heads/master.zip"
REPO_NAME = "TheAlgorithms-Python"

# Fichiers/dossiers à ignorer
IGNORED_PATTERNS = [
    "__init__.py",
    "__pycache__",
    ".git",
    "test_",
    "_test.py",
    "tests/",
    "test/",
    ".github/",
    "docs/",
    "setup.py",
    "conftest.py",
    ".pyc",
    "requirements",
]

# Taille minimale d'un fichier (éviter les fichiers quasi-vides)
MIN_FILE_SIZE = 100  # bytes
MAX_FILE_SIZE = 100 * 1024  # 100 KB max

# Configuration logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s │ %(levelname)-8s │ %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# BANNIÈRE ASCII
# ═══════════════════════════════════════════════════════════════════════════════

BANNER = """
╔═══════════════════════════════════════════════════════════════════════════════╗
║                                                                               ║
║   ██████╗ ██╗   ██╗██╗     ██╗  ██╗    ██╗███╗   ██╗ ██████╗ ███████╗███████╗ ║
║   ██╔══██╗██║   ██║██║     ██║ ██╔╝    ██║████╗  ██║██╔════╝ ██╔════╝██╔════╝ ║
║   ██████╔╝██║   ██║██║     █████╔╝     ██║██╔██╗ ██║██║  ███╗█████╗  ███████╗ ║
║   ██╔══██╗██║   ██║██║     ██╔═██╗     ██║██║╚██╗██║██║   ██║██╔══╝  ╚════██║ ║
║   ██████╔╝╚██████╔╝███████╗██║  ██╗    ██║██║ ╚████║╚██████╔╝███████╗███████║ ║
║   ╚═════╝  ╚═════╝ ╚══════╝╚═╝  ╚═╝    ╚═╝╚═╝  ╚═══╝ ╚═════╝ ╚══════╝╚══════╝ ║
║                                                                               ║
║                    📥 TheAlgorithms/Python → MinIO                            ║
║                    🎯 Target: 500+ Python Files                               ║
║                                                                               ║
╚═══════════════════════════════════════════════════════════════════════════════╝
"""


# ═══════════════════════════════════════════════════════════════════════════════
# CLIENT MINIO
# ═══════════════════════════════════════════════════════════════════════════════

class MinIOClient:
    """Client MinIO optimisé pour upload massif"""
    
    def __init__(self):
        self.endpoint = os.getenv("MINIO_ENDPOINT", "minio:9000")
        self.access_key = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
        self.secret_key = os.getenv("MINIO_SECRET_KEY", "minioadmin")
        self.bucket = "raw-code"
        
        logger.info(f"🔌 Connexion à MinIO: {self.endpoint}")
        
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
            logger.info(f"✓ Bucket '{self.bucket}' accessible")
        except ClientError:
            try:
                self.client.create_bucket(Bucket=self.bucket)
                logger.info(f"✓ Bucket '{self.bucket}' créé")
            except Exception as e:
                logger.error(f"✗ Erreur création bucket: {e}")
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
    
    def upload_batch(self, files: List[Tuple[str, bytes]], max_workers: int = 10) -> Dict:
        """Upload un batch de fichiers en parallèle"""
        results = {'success': 0, 'failed': 0, 'errors': []}
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self.upload_file, key, content): key 
                for key, content in files
            }
            
            for future in as_completed(futures):
                key = futures[future]
                try:
                    if future.result():
                        results['success'] += 1
                    else:
                        results['failed'] += 1
                except Exception as e:
                    results['failed'] += 1
                    results['errors'].append(f"{key}: {e}")
        
        return results
    
    def count_files(self) -> int:
        """Compte les fichiers dans le bucket"""
        try:
            count = 0
            paginator = self.client.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=self.bucket):
                if 'Contents' in page:
                    count += len(page['Contents'])
            return count
        except:
            return 0
    
    def clear_bucket(self):
        """Vide le bucket (optionnel)"""
        try:
            paginator = self.client.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=self.bucket):
                if 'Contents' in page:
                    objects = [{'Key': obj['Key']} for obj in page['Contents']]
                    self.client.delete_objects(
                        Bucket=self.bucket,
                        Delete={'Objects': objects}
                    )
            logger.info("✓ Bucket vidé")
        except Exception as e:
            logger.error(f"✗ Erreur vidage bucket: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# TÉLÉCHARGEMENT ET EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

def should_ignore(path: str) -> bool:
    """Vérifie si un fichier/dossier doit être ignoré"""
    path_lower = path.lower()
    for pattern in IGNORED_PATTERNS:
        if pattern.lower() in path_lower:
            return True
    return False


def download_and_extract_repo(url: str) -> List[Tuple[str, bytes]]:
    """
    Télécharge le ZIP du repo et extrait les fichiers Python
    Retourne une liste de tuples (chemin, contenu)
    """
    logger.info(f"📥 Téléchargement de {url}...")
    
    start_time = time.time()
    
    try:
        response = requests.get(url, stream=True, timeout=120)
        response.raise_for_status()
        
        total_size = int(response.headers.get('content-length', 0))
        logger.info(f"   Taille: {total_size / (1024*1024):.1f} MB")
        
        # Télécharger en mémoire
        zip_buffer = io.BytesIO()
        downloaded = 0
        
        for chunk in response.iter_content(chunk_size=8192):
            zip_buffer.write(chunk)
            downloaded += len(chunk)
            
            # Progress bar simple
            if total_size > 0:
                progress = downloaded / total_size * 100
                if downloaded % (1024 * 1024) < 8192:  # Afficher tous les 1MB
                    logger.info(f"   Progression: {progress:.1f}%")
        
        download_time = time.time() - start_time
        logger.info(f"✓ Téléchargement terminé en {download_time:.1f}s")
        
    except requests.RequestException as e:
        logger.error(f"✗ Erreur téléchargement: {e}")
        raise
    
    # Extraire les fichiers Python
    logger.info("📂 Extraction des fichiers Python...")
    
    files = []
    zip_buffer.seek(0)
    
    try:
        with zipfile.ZipFile(zip_buffer, 'r') as zf:
            all_files = zf.namelist()
            logger.info(f"   Archive contient {len(all_files)} éléments")
            
            for file_path in all_files:
                # Ignorer les dossiers
                if file_path.endswith('/'):
                    continue
                
                # Filtrer uniquement les .py
                if not file_path.endswith('.py'):
                    continue
                
                # Ignorer les patterns non désirés
                if should_ignore(file_path):
                    continue
                
                try:
                    content = zf.read(file_path)
                    
                    # Vérifier la taille
                    if len(content) < MIN_FILE_SIZE:
                        continue
                    if len(content) > MAX_FILE_SIZE:
                        continue
                    
                    # Créer le chemin propre pour MinIO
                    # Enlever le préfixe "Python-master/" du ZIP
                    parts = file_path.split('/', 1)
                    if len(parts) > 1:
                        clean_path = f"{REPO_NAME}/{parts[1]}"
                    else:
                        clean_path = f"{REPO_NAME}/{file_path}"
                    
                    files.append((clean_path, content))
                    
                except Exception as e:
                    logger.warning(f"   ⚠ Erreur lecture {file_path}: {e}")
                    continue
        
        logger.info(f"✓ {len(files)} fichiers Python extraits")
        
    except zipfile.BadZipFile as e:
        logger.error(f"✗ Archive ZIP corrompue: {e}")
        raise
    
    return files


# ═══════════════════════════════════════════════════════════════════════════════
# STATISTIQUES
# ═══════════════════════════════════════════════════════════════════════════════

def analyze_files(files: List[Tuple[str, bytes]]) -> Dict:
    """Analyse les fichiers extraits"""
    stats = {
        'total': len(files),
        'total_size': 0,
        'by_category': {},
        'size_distribution': {'small': 0, 'medium': 0, 'large': 0}
    }
    
    for path, content in files:
        size = len(content)
        stats['total_size'] += size
        
        # Catégorie basée sur le dossier
        parts = path.split('/')
        if len(parts) > 2:
            category = parts[1]  # Premier sous-dossier après le repo
        else:
            category = 'root'
        
        if category not in stats['by_category']:
            stats['by_category'][category] = 0
        stats['by_category'][category] += 1
        
        # Distribution de taille
        if size < 1024:
            stats['size_distribution']['small'] += 1
        elif size < 10 * 1024:
            stats['size_distribution']['medium'] += 1
        else:
            stats['size_distribution']['large'] += 1
    
    return stats


def print_stats(stats: Dict):
    """Affiche les statistiques"""
    logger.info("")
    logger.info("╔═══════════════════════════════════════════════════════════════╗")
    logger.info("║                      📊 STATISTIQUES                          ║")
    logger.info("╠═══════════════════════════════════════════════════════════════╣")
    logger.info(f"║  Total fichiers     : {stats['total']:>6}                              ║")
    logger.info(f"║  Taille totale      : {stats['total_size'] / (1024*1024):>6.1f} MB                           ║")
    logger.info("╠═══════════════════════════════════════════════════════════════╣")
    logger.info("║  Distribution taille:                                         ║")
    logger.info(f"║    • < 1KB  (small)  : {stats['size_distribution']['small']:>5} fichiers                     ║")
    logger.info(f"║    • 1-10KB (medium) : {stats['size_distribution']['medium']:>5} fichiers                     ║")
    logger.info(f"║    • > 10KB (large)  : {stats['size_distribution']['large']:>5} fichiers                     ║")
    logger.info("╠═══════════════════════════════════════════════════════════════╣")
    logger.info("║  Top 10 catégories:                                           ║")
    
    sorted_cats = sorted(stats['by_category'].items(), key=lambda x: x[1], reverse=True)[:10]
    for cat, count in sorted_cats:
        cat_display = cat[:20].ljust(20)
        logger.info(f"║    • {cat_display}: {count:>5} fichiers                     ║")
    
    logger.info("╚═══════════════════════════════════════════════════════════════╝")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    print(BANNER)
    
    parser = argparse.ArgumentParser(description='Bulk ingestion from TheAlgorithms/Python')
    parser.add_argument('--min-files', type=int, default=500, 
                        help='Nombre minimum de fichiers à ingérer (default: 500)')
    parser.add_argument('--dry-run', action='store_true',
                        help='Simule sans uploader')
    parser.add_argument('--clear', action='store_true',
                        help='Vide le bucket avant ingestion')
    parser.add_argument('--workers', type=int, default=10,
                        help='Nombre de workers pour upload parallèle')
    
    args = parser.parse_args()
    
    start_time = time.time()
    
    # Initialiser le client MinIO
    try:
        minio = MinIOClient()
    except Exception as e:
        logger.error(f"❌ Impossible de se connecter à MinIO: {e}")
        logger.error("   Vérifiez que l'infrastructure Docker est démarrée.")
        sys.exit(1)
    
    # Afficher l'état initial
    initial_count = minio.count_files()
    logger.info(f"📊 État initial: {initial_count} fichiers dans le bucket")
    
    # Vider le bucket si demandé
    if args.clear:
        logger.info("🗑️  Vidage du bucket...")
        minio.clear_bucket()
    
    # Télécharger et extraire le repo
    try:
        files = download_and_extract_repo(REPO_ZIP_URL)
    except Exception as e:
        logger.error(f"❌ Échec du téléchargement: {e}")
        sys.exit(1)
    
    if len(files) < args.min_files:
        logger.warning(f"⚠️  Seulement {len(files)} fichiers trouvés (objectif: {args.min_files})")
    
    # Analyser et afficher les stats
    stats = analyze_files(files)
    print_stats(stats)
    
    # Mode dry-run
    if args.dry_run:
        logger.info("")
        logger.info("🔍 MODE DRY-RUN - Aucun upload effectué")
        logger.info(f"   {len(files)} fichiers seraient uploadés")
        return
    
    # Upload massif
    logger.info("")
    logger.info("🚀 Début de l'upload massif vers MinIO...")
    logger.info(f"   Workers parallèles: {args.workers}")
    
    upload_start = time.time()
    
    # Upload par batches pour afficher la progression
    batch_size = 50
    total_success = 0
    total_failed = 0
    
    for i in range(0, len(files), batch_size):
        batch = files[i:i + batch_size]
        results = minio.upload_batch(batch, max_workers=args.workers)
        
        total_success += results['success']
        total_failed += results['failed']
        
        progress = (i + len(batch)) / len(files) * 100
        logger.info(f"   📤 Progression: {progress:.0f}% ({total_success} uploadés)")
    
    upload_time = time.time() - upload_start
    total_time = time.time() - start_time
    
    # Résultat final
    final_count = minio.count_files()
    
    logger.info("")
    logger.info("╔═══════════════════════════════════════════════════════════════╗")
    logger.info("║                      ✅ INGESTION TERMINÉE                     ║")
    logger.info("╠═══════════════════════════════════════════════════════════════╣")
    logger.info(f"║  Fichiers uploadés   : {total_success:>6}                              ║")
    logger.info(f"║  Fichiers échoués    : {total_failed:>6}                              ║")
    logger.info(f"║  Total dans bucket   : {final_count:>6}                              ║")
    logger.info(f"║  Temps upload        : {upload_time:>6.1f}s                             ║")
    logger.info(f"║  Temps total         : {total_time:>6.1f}s                             ║")
    logger.info("╚═══════════════════════════════════════════════════════════════╝")
    
    if final_count >= args.min_files:
        logger.info("")
        logger.info(f"🎉 Objectif atteint! {final_count} fichiers dans le Data Lake")
        logger.info("   Votre base de référence est prête pour la détection de plagiat!")
    else:
        logger.warning(f"⚠️  Objectif de {args.min_files} fichiers non atteint ({final_count})")


if __name__ == "__main__":
    main()
