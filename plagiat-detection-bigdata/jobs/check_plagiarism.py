#!/usr/bin/env python3
"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║              🔍 PLAGIARISM CHECKER - SPARK JOB                                 ║
║              Compare un fichier contre la base de référence                    ║
╚═══════════════════════════════════════════════════════════════════════════════╝

Ce script Spark:
1. Prend un fichier uploadé par l'utilisateur
2. Le compare contre TOUS les fichiers dans raw-code (base de référence)
3. Utilise MinHash/LSH pour trouver les top-N fichiers les plus similaires
4. Sauvegarde les résultats en JSON dans MinIO

Usage:
    spark-submit --master spark://spark-master:7077 \
        check_plagiarism.py \
        --input-file "uploads/user_file.py" \
        --top-n 5

Résultats sauvegardés dans: s3a://results/checks/<timestamp>/
"""

import os
import sys
import json
import re
import argparse
import hashlib
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, asdict

from pyspark.sql import SparkSession, DataFrame
from pyspark.sql.functions import (
    col, udf, lit, explode, collect_list, 
    size, array_intersect, array_union, desc
)
from pyspark.sql.types import (
    StructType, StructField, StringType, FloatType, 
    ArrayType, IntegerType, LongType
)
from pyspark.ml.feature import HashingTF, MinHashLSH
from pyspark.ml.linalg import Vectors, VectorUDT
import boto3
from botocore.client import Config


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")

# Paramètres MinHash/LSH
NUM_HASH_TABLES = 5
SHINGLE_SIZE = 3  # n-grams de tokens
SIMILARITY_THRESHOLD = 0.3  # Seuil minimum pour être considéré


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class CheckResult:
    """Résultat d'une vérification de plagiat"""
    input_file: str
    input_hash: str
    match_file: str
    match_repo: str
    similarity: float
    classification: str
    match_content: str
    input_content: str
    timestamp: str
    
    def to_dict(self) -> Dict:
        return asdict(self)


# ═══════════════════════════════════════════════════════════════════════════════
# CODE PREPROCESSOR
# ═══════════════════════════════════════════════════════════════════════════════

class CodePreprocessor:
    """Prétraitement du code pour normalisation"""
    
    # Patterns de normalisation
    COMMENT_PATTERNS = [
        (r'#.*$', ''),                    # Commentaires Python
        (r'"""[\s\S]*?"""', ''),           # Docstrings triple quotes
        (r"'''[\s\S]*?'''", ''),           # Docstrings single quotes
        (r'//.*$', ''),                    # Commentaires C++/Java
        (r'/\*[\s\S]*?\*/', ''),           # Commentaires bloc
    ]
    
    STRING_PATTERN = r'(["\'])(?:(?!\1|\\).|\\.)*\1'
    
    @classmethod
    def normalize(cls, code: str) -> str:
        """Normalise le code source"""
        if not code:
            return ""
        
        # Supprimer les commentaires
        for pattern, replacement in cls.COMMENT_PATTERNS:
            code = re.sub(pattern, replacement, code, flags=re.MULTILINE)
        
        # Remplacer les strings par un placeholder
        code = re.sub(cls.STRING_PATTERN, '"STR"', code)
        
        # Normaliser les espaces
        code = re.sub(r'[ \t]+', ' ', code)
        
        # Supprimer les lignes vides
        lines = [line.strip() for line in code.split('\n') if line.strip()]
        
        # Normaliser les identifiants (optionnel - version légère)
        # On garde les noms mais on normalise la casse
        code = '\n'.join(lines).lower()
        
        return code
    
    @classmethod
    def tokenize(cls, code: str) -> List[str]:
        """Tokenise le code en mots/symboles"""
        # Pattern pour extraire les tokens
        pattern = r'[a-zA-Z_][a-zA-Z0-9_]*|[0-9]+|[^\s\w]'
        tokens = re.findall(pattern, code)
        return tokens
    
    @classmethod
    def get_shingles(cls, tokens: List[str], n: int = 3) -> List[str]:
        """Génère des n-grams (shingles) de tokens"""
        if len(tokens) < n:
            return [' '.join(tokens)]
        return [' '.join(tokens[i:i+n]) for i in range(len(tokens) - n + 1)]
    
    @classmethod
    def process(cls, code: str, shingle_size: int = 3) -> List[str]:
        """Pipeline complet: normalize -> tokenize -> shingles"""
        normalized = cls.normalize(code)
        tokens = cls.tokenize(normalized)
        shingles = cls.get_shingles(tokens, shingle_size)
        return shingles


# ═══════════════════════════════════════════════════════════════════════════════
# MINIO CLIENT
# ═══════════════════════════════════════════════════════════════════════════════

class MinIOClient:
    """Client MinIO pour lecture/écriture"""
    
    def __init__(self):
        self.client = boto3.client(
            's3',
            endpoint_url=f"http://{MINIO_ENDPOINT}",
            aws_access_key_id=MINIO_ACCESS_KEY,
            aws_secret_access_key=MINIO_SECRET_KEY,
            config=Config(signature_version='s3v4'),
            region_name='us-east-1'
        )
    
    def get_file_content(self, bucket: str, key: str) -> Optional[str]:
        """Lit le contenu d'un fichier"""
        try:
            response = self.client.get_object(Bucket=bucket, Key=key)
            return response['Body'].read().decode('utf-8', errors='replace')
        except Exception as e:
            print(f"Erreur lecture {bucket}/{key}: {e}")
            return None
    
    def list_files(self, bucket: str, prefix: str = "") -> List[str]:
        """Liste les fichiers d'un bucket"""
        try:
            files = []
            paginator = self.client.get_paginator('list_objects_v2')
            
            for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                if 'Contents' in page:
                    for obj in page['Contents']:
                        if obj['Key'].endswith('.py'):
                            files.append(obj['Key'])
            
            return files
        except Exception as e:
            print(f"Erreur listing {bucket}: {e}")
            return []
    
    def save_json(self, bucket: str, key: str, data: Dict) -> bool:
        """Sauvegarde un JSON dans MinIO"""
        try:
            self.client.put_object(
                Bucket=bucket,
                Key=key,
                Body=json.dumps(data, indent=2, ensure_ascii=False),
                ContentType='application/json'
            )
            return True
        except Exception as e:
            print(f"Erreur écriture {bucket}/{key}: {e}")
            return False
    
    def ensure_bucket(self, bucket: str):
        """Crée le bucket s'il n'existe pas"""
        try:
            self.client.head_bucket(Bucket=bucket)
        except:
            try:
                self.client.create_bucket(Bucket=bucket)
            except:
                pass


# ═══════════════════════════════════════════════════════════════════════════════
# PLAGIARISM CHECKER
# ═══════════════════════════════════════════════════════════════════════════════

class PlagiarismChecker:
    """Moteur de vérification de plagiat avec Spark"""
    
    def __init__(self, spark: SparkSession, top_n: int = 5):
        self.spark = spark
        self.top_n = top_n
        self.minio = MinIOClient()
        self.preprocessor = CodePreprocessor()
    
    def load_reference_files(self) -> List[Dict]:
        """Charge tous les fichiers de référence depuis raw-code"""
        print("\n📂 Chargement des fichiers de référence...")
        
        files = self.minio.list_files('raw-code')
        print(f"   Trouvé {len(files)} fichiers .py")
        
        if not files:
            print("   ⚠ Aucun fichier de référence! Lancez d'abord ingest_github.py")
            return []
        
        documents = []
        for key in files:
            content = self.minio.get_file_content('raw-code', key)
            if content:
                repo = key.split('/')[0] if '/' in key else 'unknown'
                documents.append({
                    'path': key,
                    'repo': repo,
                    'content': content,
                    'shingles': self.preprocessor.process(content, SHINGLE_SIZE)
                })
        
        print(f"   ✓ {len(documents)} fichiers chargés avec succès")
        return documents
    
    def load_input_file(self, input_path: str) -> Optional[Dict]:
        """Charge le fichier à vérifier"""
        print(f"\n📄 Chargement du fichier input: {input_path}")
        
        # Essayer de charger depuis raw-code d'abord
        content = self.minio.get_file_content('raw-code', input_path)
        
        if not content:
            print(f"   ⚠ Fichier non trouvé dans raw-code, essai local...")
            # Essayer un chemin local
            if os.path.exists(input_path):
                with open(input_path, 'r', encoding='utf-8', errors='replace') as f:
                    content = f.read()
            else:
                print(f"   ✗ Fichier introuvable: {input_path}")
                return None
        
        file_hash = hashlib.md5(content.encode()).hexdigest()[:8]
        
        document = {
            'path': input_path,
            'content': content,
            'hash': file_hash,
            'shingles': self.preprocessor.process(content, SHINGLE_SIZE)
        }
        
        print(f"   ✓ Fichier chargé ({len(content)} bytes, hash: {file_hash})")
        return document
    
    def compute_jaccard_similarity(
        self, 
        shingles1: List[str], 
        shingles2: List[str]
    ) -> float:
        """Calcule la similarité de Jaccard entre deux ensembles de shingles"""
        set1 = set(shingles1)
        set2 = set(shingles2)
        
        if not set1 or not set2:
            return 0.0
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        return intersection / union if union > 0 else 0.0
    
    def classify_similarity(self, score: float) -> str:
        """Classifie le niveau de similarité"""
        if score >= 0.8:
            return "CRITICAL"
        elif score >= 0.6:
            return "HIGH"
        elif score >= 0.4:
            return "MEDIUM"
        elif score >= 0.2:
            return "LOW"
        else:
            return "MINIMAL"
    
    def check_file(self, input_path: str) -> List[CheckResult]:
        """
        Vérifie un fichier contre toute la base de référence.
        Retourne les top-N fichiers les plus similaires.
        """
        print("\n" + "=" * 60)
        print("🔍 VÉRIFICATION DE PLAGIAT")
        print("=" * 60)
        
        # Charger le fichier input
        input_doc = self.load_input_file(input_path)
        if not input_doc:
            return []
        
        # Charger les fichiers de référence
        reference_docs = self.load_reference_files()
        if not reference_docs:
            return []
        
        # Calculer les similarités
        print("\n🔄 Calcul des similarités...")
        similarities = []
        
        for i, ref_doc in enumerate(reference_docs):
            # Ignorer si c'est le même fichier
            if ref_doc['path'] == input_path:
                continue
            
            sim = self.compute_jaccard_similarity(
                input_doc['shingles'],
                ref_doc['shingles']
            )
            
            if sim >= SIMILARITY_THRESHOLD:
                similarities.append({
                    'ref_doc': ref_doc,
                    'similarity': sim
                })
            
            # Progress
            if (i + 1) % 50 == 0:
                print(f"   Traité: {i + 1}/{len(reference_docs)}")
        
        # Trier par similarité décroissante
        similarities.sort(key=lambda x: x['similarity'], reverse=True)
        
        # Prendre les top-N
        top_matches = similarities[:self.top_n]
        
        print(f"\n✓ {len(similarities)} fichiers avec similarité > {SIMILARITY_THRESHOLD}")
        print(f"✓ Top {len(top_matches)} résultats:")
        
        # Créer les résultats
        results = []
        timestamp = datetime.now().isoformat()
        
        for match in top_matches:
            ref = match['ref_doc']
            sim = match['similarity']
            classification = self.classify_similarity(sim)
            
            result = CheckResult(
                input_file=input_path,
                input_hash=input_doc['hash'],
                match_file=ref['path'],
                match_repo=ref['repo'],
                similarity=round(sim, 4),
                classification=classification,
                match_content=ref['content'][:5000],  # Limiter la taille
                input_content=input_doc['content'][:5000],
                timestamp=timestamp
            )
            results.append(result)
            
            # Afficher
            emoji = "🔴" if sim >= 0.6 else "🟠" if sim >= 0.4 else "🟢"
            print(f"   {emoji} {sim*100:.1f}% - {ref['path']}")
        
        return results
    
    def save_results(self, results: List[CheckResult], input_path: str) -> str:
        """Sauvegarde les résultats dans MinIO"""
        if not results:
            print("\n⚠ Aucun résultat à sauvegarder")
            return ""
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        input_name = input_path.split('/')[-1].replace('.py', '')
        
        output_key = f"checks/{timestamp}_{input_name}/results.json"
        
        # Préparer le rapport
        report = {
            'metadata': {
                'input_file': input_path,
                'input_hash': results[0].input_hash,
                'timestamp': timestamp,
                'total_matches': len(results),
                'threshold': SIMILARITY_THRESHOLD
            },
            'matches': [r.to_dict() for r in results]
        }
        
        # Sauvegarder
        self.minio.ensure_bucket('results')
        
        if self.minio.save_json('results', output_key, report):
            print(f"\n✓ Résultats sauvegardés: s3://results/{output_key}")
            return output_key
        else:
            print("\n✗ Erreur sauvegarde des résultats")
            return ""


# ═══════════════════════════════════════════════════════════════════════════════
# SPARK SESSION
# ═══════════════════════════════════════════════════════════════════════════════

def create_spark_session() -> SparkSession:
    """Crée une session Spark configurée pour S3/MinIO"""
    
    print("\n🔧 Configuration Spark...")
    
    spark = SparkSession.builder \
        .appName("PlagiarismChecker") \
        .config("spark.hadoop.fs.s3a.endpoint", f"http://{MINIO_ENDPOINT}") \
        .config("spark.hadoop.fs.s3a.access.key", MINIO_ACCESS_KEY) \
        .config("spark.hadoop.fs.s3a.secret.key", MINIO_SECRET_KEY) \
        .config("spark.hadoop.fs.s3a.path.style.access", "true") \
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem") \
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false") \
        .config("spark.sql.adaptive.enabled", "true") \
        .getOrCreate()
    
    spark.sparkContext.setLogLevel("WARN")
    
    print("   ✓ Session Spark créée")
    return spark


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Vérification de plagiat contre la base de référence"
    )
    
    parser.add_argument(
        '--input-file',
        type=str,
        required=True,
        help='Chemin du fichier à vérifier (dans raw-code ou local)'
    )
    
    parser.add_argument(
        '--top-n',
        type=int,
        default=5,
        help='Nombre de résultats à retourner (défaut: 5)'
    )
    
    parser.add_argument(
        '--threshold',
        type=float,
        default=0.3,
        help='Seuil minimum de similarité (défaut: 0.3)'
    )
    
    args = parser.parse_args()
    
    # Mettre à jour le seuil global
    global SIMILARITY_THRESHOLD
    SIMILARITY_THRESHOLD = args.threshold
    
    # Créer la session Spark
    spark = create_spark_session()
    
    try:
        # Créer le checker
        checker = PlagiarismChecker(spark, top_n=args.top_n)
        
        # Vérifier le fichier
        results = checker.check_file(args.input_file)
        
        if results:
            # Sauvegarder les résultats
            output_path = checker.save_results(results, args.input_file)
            
            print("\n" + "=" * 60)
            print("🎉 VÉRIFICATION TERMINÉE")
            print("=" * 60)
            
            max_sim = max(r.similarity for r in results)
            if max_sim >= 0.6:
                print(f"⚠️  ALERTE: Similarité élevée détectée ({max_sim*100:.1f}%)")
            else:
                print(f"✓ Similarité maximale: {max_sim*100:.1f}%")
            
            print(f"📁 Résultats: s3://results/{output_path}")
            print("=" * 60)
            
            sys.exit(0)
        else:
            print("\n⚠ Aucune correspondance trouvée")
            sys.exit(0)
            
    except Exception as e:
        print(f"\n❌ ERREUR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
