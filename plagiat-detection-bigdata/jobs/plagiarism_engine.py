#!/usr/bin/env python3
"""
=============================================================================
                    PLAGIARISM DETECTION ENGINE
                    Using MinHash LSH with PySpark
=============================================================================

Ce module implémente un système de détection de plagiat de code basé sur:
- Tokenisation et normalisation du code source
- MinHash pour générer des signatures compactes
- LSH (Locality Sensitive Hashing) pour la recherche de similarité efficace
- Calcul de la similarité Jaccard entre les documents

Auteur: Plagiat Detection Team
Version: 1.0.0
"""

import re
import hashlib
from typing import List, Tuple, Set
from pyspark.sql import SparkSession, DataFrame
from pyspark.sql.functions import (
    col, udf, lit, array, explode, collect_list, 
    size, array_intersect, array_union, when
)
from pyspark.sql.types import (
    StringType, ArrayType, IntegerType, FloatType, 
    StructType, StructField
)
from pyspark.ml.feature import (
    Tokenizer, NGram, HashingTF, MinHashLSH, 
    CountVectorizer, RegexTokenizer
)
from pyspark.ml.linalg import Vectors, SparseVector
from pyspark.ml import Pipeline


class CodePreprocessor:
    """
    Préprocesseur de code source pour normalisation avant analyse.
    """
    
    # Mots-clés Python à conserver
    PYTHON_KEYWORDS = {
        'def', 'class', 'if', 'elif', 'else', 'for', 'while', 'try',
        'except', 'finally', 'with', 'return', 'yield', 'import', 'from',
        'as', 'global', 'nonlocal', 'assert', 'pass', 'break', 'continue',
        'lambda', 'and', 'or', 'not', 'in', 'is', 'True', 'False', 'None'
    }
    
    @staticmethod
    def remove_comments(code: str) -> str:
        """Supprime les commentaires du code."""
        # Supprimer les commentaires multi-lignes
        code = re.sub(r'"""[\s\S]*?"""', '', code)
        code = re.sub(r"'''[\s\S]*?'''", '', code)
        # Supprimer les commentaires single-line
        code = re.sub(r'#.*$', '', code, flags=re.MULTILINE)
        return code
    
    @staticmethod
    def normalize_whitespace(code: str) -> str:
        """Normalise les espaces et indentations."""
        lines = code.split('\n')
        normalized = []
        for line in lines:
            stripped = line.strip()
            if stripped:
                normalized.append(stripped)
        return ' '.join(normalized)
    
    @staticmethod
    def normalize_identifiers(code: str) -> str:
        """
        Remplace les identifiants personnalisés par des tokens génériques.
        Garde les mots-clés du langage intacts.
        """
        # Pattern pour les identifiants
        pattern = r'\b([a-zA-Z_][a-zA-Z0-9_]*)\b'
        
        identifier_map = {}
        counter = [0]  # Utiliser une liste pour mutabilité dans la closure
        
        def replace_identifier(match):
            identifier = match.group(1)
            # Ne pas remplacer les mots-clés Python
            if identifier in CodePreprocessor.PYTHON_KEYWORDS:
                return identifier
            # Ne pas remplacer les built-ins communs
            if identifier in {'print', 'len', 'range', 'int', 'str', 'list', 
                            'dict', 'set', 'tuple', 'float', 'bool', 'type',
                            'self', 'cls', '__init__', '__main__', '__name__'}:
                return identifier
            
            if identifier not in identifier_map:
                identifier_map[identifier] = f'VAR{counter[0]}'
                counter[0] += 1
            return identifier_map[identifier]
        
        return re.sub(pattern, replace_identifier, code)
    
    @staticmethod
    def extract_structural_tokens(code: str) -> List[str]:
        """
        Extrait les tokens structurels du code.
        Focus sur la structure plutôt que les noms.
        """
        # Supprimer les strings
        code = re.sub(r'"[^"]*"', 'STRING', code)
        code = re.sub(r"'[^']*'", 'STRING', code)
        
        # Supprimer les nombres
        code = re.sub(r'\b\d+\.?\d*\b', 'NUM', code)
        
        # Tokenizer sur les opérateurs et ponctuations
        tokens = re.findall(r'\b\w+\b|[+\-*/%=<>!&|^~]+|[()[\]{}:;,.]', code)
        
        return tokens
    
    @classmethod
    def preprocess(cls, code: str, normalize_vars: bool = True) -> str:
        """
        Pipeline complet de préprocessing.
        """
        code = cls.remove_comments(code)
        code = cls.normalize_whitespace(code)
        if normalize_vars:
            code = cls.normalize_identifiers(code)
        return code


class PlagiarismDetector:
    """
    Moteur de détection de plagiat utilisant MinHash LSH.
    """
    
    def __init__(self, spark: SparkSession, 
                 num_hash_tables: int = 5,
                 shingle_size: int = 3,
                 similarity_threshold: float = 0.5):
        """
        Initialise le détecteur.
        
        Args:
            spark: Session Spark active
            num_hash_tables: Nombre de tables de hachage pour LSH
            shingle_size: Taille des n-grams (shingles)
            similarity_threshold: Seuil de similarité pour considérer un plagiat
        """
        self.spark = spark
        self.num_hash_tables = num_hash_tables
        self.shingle_size = shingle_size
        self.similarity_threshold = similarity_threshold
        self.model = None
        
    def _create_shingles(self, tokens: List[str]) -> Set[str]:
        """Crée des shingles (n-grams) à partir des tokens."""
        if len(tokens) < self.shingle_size:
            return set([' '.join(tokens)])
        
        shingles = set()
        for i in range(len(tokens) - self.shingle_size + 1):
            shingle = ' '.join(tokens[i:i + self.shingle_size])
            shingles.add(shingle)
        return shingles
    
    def prepare_documents(self, df: DataFrame, 
                         id_col: str = "id",
                         code_col: str = "code") -> DataFrame:
        """
        Prépare les documents pour l'analyse.
        
        Args:
            df: DataFrame avec colonnes id et code
            id_col: Nom de la colonne ID
            code_col: Nom de la colonne contenant le code
        """
        # UDF pour le préprocessing
        preprocess_udf = udf(
            lambda code: CodePreprocessor.preprocess(code) if code else "",
            StringType()
        )
        
        # Appliquer le preprocessing
        df = df.withColumn("preprocessed", preprocess_udf(col(code_col)))
        
        # Tokenizer
        tokenizer = RegexTokenizer(
            inputCol="preprocessed",
            outputCol="tokens",
            pattern="\\s+",
            minTokenLength=1
        )
        df = tokenizer.transform(df)
        
        # N-grams (shingles)
        ngram = NGram(n=self.shingle_size, inputCol="tokens", outputCol="shingles")
        df = ngram.transform(df)
        
        # HashingTF pour créer des vecteurs de features
        hashingTF = HashingTF(
            inputCol="shingles",
            outputCol="features",
            numFeatures=1 << 18  # 262144 features
        )
        df = hashingTF.transform(df)
        
        return df
    
    def fit(self, df: DataFrame) -> 'PlagiarismDetector':
        """
        Entraîne le modèle MinHash LSH sur les documents.
        """
        # Créer le modèle MinHash LSH
        mh = MinHashLSH(
            inputCol="features",
            outputCol="hashes",
            numHashTables=self.num_hash_tables
        )
        
        self.model = mh.fit(df)
        return self
    
    def find_similar_pairs(self, df: DataFrame) -> DataFrame:
        """
        Trouve toutes les paires de documents similaires.
        """
        if self.model is None:
            raise ValueError("Le modèle doit être entraîné avec fit() d'abord")
        
        # Transformation pour ajouter les hashes
        df_with_hashes = self.model.transform(df)
        
        # Approximate similarity join
        similar_pairs = self.model.approxSimilarityJoin(
            df_with_hashes, 
            df_with_hashes,
            self.similarity_threshold,
            distCol="distance"
        )
        
        # Filtrer les auto-comparaisons et doublons
        similar_pairs = similar_pairs.filter(
            col("datasetA.id") < col("datasetB.id")
        )
        
        # Calculer le score de similarité (1 - distance Jaccard)
        similar_pairs = similar_pairs.withColumn(
            "similarity",
            lit(1.0) - col("distance")
        )
        
        # Sélectionner les colonnes pertinentes
        result = similar_pairs.select(
            col("datasetA.id").alias("doc1_id"),
            col("datasetA.filename").alias("doc1_name"),
            col("datasetB.id").alias("doc2_id"),
            col("datasetB.filename").alias("doc2_name"),
            col("similarity"),
            col("distance")
        )
        
        return result.orderBy(col("similarity").desc())
    
    def check_similarity(self, df: DataFrame, 
                        new_code: str,
                        new_id: str = "query") -> DataFrame:
        """
        Vérifie la similarité d'un nouveau code avec la base existante.
        """
        if self.model is None:
            raise ValueError("Le modèle doit être entraîné avec fit() d'abord")
        
        # Créer un DataFrame pour le nouveau code
        query_df = self.spark.createDataFrame(
            [(new_id, "query.py", new_code)],
            ["id", "filename", "code"]
        )
        
        # Préparer le document
        query_prepared = self.prepare_documents(query_df)
        
        # Transformer avec le modèle
        query_with_hashes = self.model.transform(query_prepared)
        
        # Transformer les documents existants
        df_with_hashes = self.model.transform(df)
        
        # Trouver les documents similaires
        similar = self.model.approxNearestNeighbors(
            df_with_hashes,
            query_with_hashes.first()["features"],
            numNearestNeighbors=10,
            distCol="distance"
        )
        
        # Ajouter le score de similarité
        result = similar.withColumn(
            "similarity",
            lit(1.0) - col("distance")
        ).filter(
            col("similarity") >= self.similarity_threshold
        )
        
        return result.select("id", "filename", "similarity", "distance")


def calculate_jaccard_similarity(set1: Set[str], set2: Set[str]) -> float:
    """
    Calcule la similarité de Jaccard entre deux ensembles.
    """
    if not set1 or not set2:
        return 0.0
    
    intersection = len(set1 & set2)
    union = len(set1 | set2)
    
    return intersection / union if union > 0 else 0.0


def classify_plagiarism(similarity: float) -> Tuple[str, str]:
    """
    Classifie le niveau de plagiat basé sur la similarité.
    
    Returns:
        Tuple (niveau, description)
    """
    if similarity >= 0.9:
        return ("CRITICAL", "Plagiat quasi-identique détecté")
    elif similarity >= 0.7:
        return ("HIGH", "Forte similarité - Plagiat probable")
    elif similarity >= 0.5:
        return ("MEDIUM", "Similarité modérée - À vérifier")
    elif similarity >= 0.3:
        return ("LOW", "Faible similarité - Probablement OK")
    else:
        return ("NONE", "Pas de plagiat détecté")
